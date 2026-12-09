package app

import (
	"database/sql"
	"errors"
	"math"
	"net/http"
	"strconv"
)

// mediaAlbumCreateInput 是创建个人合集所需的完整资料。
type mediaAlbumCreateInput struct {
	Name string `json:"name"` // 合集名称，裁剪后为1至80个字符。
	Type string `json:"type"` // 固定漫画、视频或图片类型。
}

// mediaAlbumRenameInput 固定原修订，避免迟到的改名覆盖其他页面。
type mediaAlbumRenameInput struct {
	Name     string `json:"name"`     // 修改后的合集名称。
	Revision int64  `json:"revision"` // 打开表单时的合集修订。
}

// mediaAlbumRoutes 注册所有账号均可管理本人合集的受保护路由。
func (a *App) mediaAlbumRoutes(mux *http.ServeMux) {
	mux.HandleFunc("GET /api/albums", a.auth(a.listMediaAlbums))
	mux.HandleFunc("POST /api/albums", a.auth(a.createMediaAlbum))
	mux.HandleFunc("PATCH /api/albums/{id}", a.auth(a.renameMediaAlbum))
	mux.HandleFunc("DELETE /api/albums/{id}", a.auth(a.deleteMediaAlbum))
	mux.HandleFunc("PUT /api/albums/{id}/items/{itemId}", a.auth(a.addMediaAlbumItem))
	mux.HandleFunc("DELETE /api/albums/{id}/items/{itemId}", a.auth(a.removeMediaAlbumItem))
}

// mediaAlbumID 严格读取规范正整数，拒绝有符号、前导零与溢出的资源编号。
func mediaAlbumID(w http.ResponseWriter, value string, label string) (int64, bool) {
	id, err := strconv.ParseInt(value, 10, 64)
	if err != nil || id < 1 || strconv.FormatInt(id, 10) != value {
		fail(w, 400, label+"编号无效")
		return 0, false
	}
	return id, true
}

// listMediaAlbums 返回本人有界列表，并按实时媒体权限计算成员关系、数量和封面。
func (a *App) listMediaAlbums(w http.ResponseWriter, r *http.Request) {
	query := r.URL.Query()
	kind := query.Get("type")
	if values, exists := query["type"]; exists && (len(values) != 1 || !validMediaAlbumType(kind)) {
		fail(w, 400, "合集类型无效")
		return
	}
	userID := currentUser(r).ID
	var itemID int64
	if values, exists := query["itemId"]; exists {
		if len(values) != 1 {
			fail(w, 400, "内容编号无效")
			return
		}
		var valid bool
		if itemID, valid = mediaAlbumID(w, values[0], "内容"); !valid {
			return
		}
		if _, err := a.itemByID(r.Context(), itemID, userID); err != nil {
			if errors.Is(err, sql.ErrNoRows) {
				err = errMediaAlbumItem
			}
			a.mediaAlbumError(w, err)
			return
		}
	}
	statement := mediaAlbumSelect() + " WHERE a.user_id=?"
	args := []any{userID, userID, userID, itemID, userID}
	if kind != "" {
		statement += " AND a.type=?"
		args = append(args, kind)
	}
	statement += " ORDER BY a.updated_at DESC,a.id DESC LIMIT ?"
	args = append(args, maxMediaAlbumsPerUser)
	rows, err := a.db.QueryContext(r.Context(), statement, args...)
	if err != nil {
		a.mediaAlbumError(w, err)
		return
	}
	albums := []MediaAlbum{}
	for rows.Next() {
		album, scanErr := scanMediaAlbum(rows)
		if scanErr != nil {
			err = scanErr
			break
		}
		albums = append(albums, album)
	}
	readErr, closeErr := rows.Err(), rows.Close()
	if err = errors.Join(err, readErr, closeErr); err != nil {
		a.mediaAlbumError(w, err)
		return
	}
	respond(w, 200, map[string]any{"albums": albums})
}

// createMediaAlbum 验证完整输入并创建当前账号的空合集。
func (a *App) createMediaAlbum(w http.ResponseWriter, r *http.Request) {
	var input mediaAlbumCreateInput
	if !decodeFamilyJSON(w, r, &input, "name", "type") {
		return
	}
	name, valid := cleanMediaAlbumName(input.Name)
	if !valid || !validMediaAlbumType(input.Type) {
		fail(w, 400, "合集名称需为1至80个字符，类型需为漫画、视频或图片")
		return
	}
	actor, ok := a.accountActor(w, r)
	if !ok {
		return
	}
	album, err := mutateMediaAlbum(r.Context(), a.db, actor, "create", 0, 0, name, input.Type, 0)
	if err != nil {
		a.mediaAlbumError(w, err)
		return
	}
	a.logger.Info("个人合集创建完成", "userId", currentUser(r).ID, "albumId", album.ID, "type", album.Type)
	respond(w, 201, map[string]any{"album": album})
}

// renameMediaAlbum 使用原修订修改本人合集名称，不允许修改媒体类型。
func (a *App) renameMediaAlbum(w http.ResponseWriter, r *http.Request) {
	id, ok := mediaAlbumID(w, r.PathValue("id"), "合集")
	if !ok {
		return
	}
	var input mediaAlbumRenameInput
	if !decodeFamilyJSON(w, r, &input, "name", "revision") {
		return
	}
	name, valid := cleanMediaAlbumName(input.Name)
	if !valid || input.Revision < 1 || input.Revision == math.MaxInt64 {
		fail(w, 400, "合集名称或修订无效")
		return
	}
	actor, ok := a.accountActor(w, r)
	if !ok {
		return
	}
	album, err := mutateMediaAlbum(r.Context(), a.db, actor, "rename", id, 0, name, "", input.Revision)
	if err != nil {
		a.mediaAlbumError(w, err)
		return
	}
	a.logger.Info("个人合集名称更新完成", "userId", currentUser(r).ID, "albumId", id)
	respond(w, 200, map[string]any{"album": album})
}

// deleteMediaAlbum 仅解除本人合集及成员关系，原媒体与个人进度保持不变。
func (a *App) deleteMediaAlbum(w http.ResponseWriter, r *http.Request) {
	a.mediaAlbumMutation(w, r, "delete")
}

// addMediaAlbumItem 幂等加入一项已授权的同类型媒体。
func (a *App) addMediaAlbumItem(w http.ResponseWriter, r *http.Request) {
	a.mediaAlbumMutation(w, r, "add")
}

// removeMediaAlbumItem 幂等移除一项已授权成员，不删除媒体文件或索引。
func (a *App) removeMediaAlbumItem(w http.ResponseWriter, r *http.Request) {
	a.mediaAlbumMutation(w, r, "remove")
}

// mediaAlbumMutation 统一编号、真实会话及事务写入结果，成员接口没有请求正文。
func (a *App) mediaAlbumMutation(w http.ResponseWriter, r *http.Request, action string) {
	id, ok := mediaAlbumID(w, r.PathValue("id"), "合集")
	if !ok {
		return
	}
	var itemID int64
	if action != "delete" {
		if itemID, ok = mediaAlbumID(w, r.PathValue("itemId"), "内容"); !ok {
			return
		}
	}
	actor, ok := a.accountActor(w, r)
	if !ok {
		return
	}
	if _, err := mutateMediaAlbum(r.Context(), a.db, actor, action, id, itemID, "", "", 0); err != nil {
		a.mediaAlbumError(w, err)
		return
	}
	a.logger.Info("个人合集维护完成", "userId", currentUser(r).ID, "albumId", id, "itemId", itemID, "action", action)
	respond(w, 200, map[string]bool{"ok": true})
}

// mediaAlbumError 将预期业务结果转为固定中文提示，未知存储错误只输出中文内部日志。
func (a *App) mediaAlbumError(w http.ResponseWriter, err error) {
	switch {
	case errors.Is(err, errMediaAlbumMissing), errors.Is(err, errMediaAlbumItem):
		fail(w, 404, err.Error())
	case errors.Is(err, errMediaAlbumType):
		fail(w, 400, errMediaAlbumType.Error())
	case errors.Is(err, errMediaAlbumConflict), errors.Is(err, errMediaAlbumLimit):
		fail(w, 409, err.Error())
	case errors.Is(err, errAccountChanged), errors.Is(err, errAccountSessionInvalid):
		accountOperationError(w, err)
	default:
		a.logger.Error("个人合集存储操作失败")
		fail(w, 500, "合集暂时不可用，请刷新后重试")
	}
}
