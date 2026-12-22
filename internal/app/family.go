package app

import (
	"bytes"
	"encoding/json"
	"errors"
	"io"
	"mime"
	"net/http"
	"strings"
	"unicode"
	"unicode/utf8"

	"golang.org/x/crypto/bcrypt"
)

// maxFamilyUsers 限制家庭账号总数，包含主管理员和已停用账号，避免无限列表与口令成本。
const maxFamilyUsers = 64

// maxFamilyLibraryGrants 限制单账号显式媒体库授权数量，不限制管理员隐式全库访问。
const maxFamilyLibraryGrants = 256

// ManagedUser 仅向管理员公开家庭账号设置，不包含密码摘要或会话令牌。
type ManagedUser struct {
	User               // 对外公开的账号标识、用户名和角色。
	Disabled   bool    `json:"disabled"`   // 账号停用开关，停用后不能登录。
	LibraryIDs []int64 `json:"libraryIds"` // 显式授予的媒体库编号，空数组为无授权。
	Revision   int64   `json:"revision"`   // 资料和凭据共用的乐观并发修订。
}

// familyCreateInput 是管理员创建家庭账号的完整请求。
type familyCreateInput struct {
	Username   string  `json:"username"`   // 2–40 字且无控制字符的登录名。
	Password   string  `json:"password"`   // 遵循统一新密码规则，仅在请求内处理。
	Role       string  `json:"role"`       // admin 或 viewer。
	LibraryIDs []int64 `json:"libraryIds"` // 去重的已有媒体库授权编号。
}

// familyUpdateInput 是管理员编辑账号的完整快照，缺失字段不能默认为撤权。
type familyUpdateInput struct {
	Username   string  `json:"username"`   // 修改后的登录名。
	Role       string  `json:"role"`       // 修改后的角色。
	Disabled   bool    `json:"disabled"`   // 修改后的停用状态。
	LibraryIDs []int64 `json:"libraryIds"` // 修改后的完整显式库授权集合。
	Revision   int64   `json:"revision"`   // 打开表单时的修订，过期时拒绝写入。
}

// familyPasswordInput 是管理员重置密码时的完整请求，不替代本人改密接口。
type familyPasswordInput struct {
	NewPassword string `json:"newPassword"` // 新密码原文，不裁剪、不记录日志。
	Revision    int64  `json:"revision"`    // 目标账号的预期修订。
}

// familyRoutes 注册仅管理员可访问的家庭账号管理端点。
func (a *App) familyRoutes(mux *http.ServeMux) {
	mux.HandleFunc("GET /api/users", a.auth(a.listFamilyUsers))
	mux.HandleFunc("POST /api/users", a.auth(a.createFamilyUser))
	mux.HandleFunc("PATCH /api/users/{id}", a.auth(a.updateFamilyUser))
	mux.HandleFunc("POST /api/users/{id}/password", a.auth(a.resetFamilyPassword))
}

// decodeFamilyJSON 拒绝缺失、空值、重复键和大小写别名，避免完整权限表单被误解为默认值。
func decodeFamilyJSON[T any](w http.ResponseWriter, r *http.Request, target *T, keys ...string) bool {
	mediaType, _, err := mime.ParseMediaType(r.Header.Get("Content-Type"))
	if err != nil || mediaType != "application/json" {
		fail(w, 415, "请使用 JSON 请求")
		return false
	}
	if r.ContentLength > 64<<10 {
		discardOversizedAccountBody(w, r)
		fail(w, 413, "请求内容超过大小限制")
		return false
	}
	decoder := json.NewDecoder(r.Body)
	token, err := decoder.Token()
	if err != nil || token != json.Delim('{') {
		return accountJSONError(w, err)
	}
	allowed := make(map[string]bool, len(keys))
	for _, key := range keys {
		allowed[key] = true
	}
	values := make(map[string]json.RawMessage, len(keys))
	for decoder.More() {
		token, err = decoder.Token()
		if err != nil {
			return accountJSONError(w, err)
		}
		key, valid := token.(string)
		_, duplicate := values[key]
		if !valid || !allowed[key] || duplicate {
			return accountJSONError(w, nil)
		}
		var value json.RawMessage
		if err = decoder.Decode(&value); err != nil {
			return accountJSONError(w, err)
		}
		if bytes.Equal(bytes.TrimSpace(value), []byte("null")) {
			return accountJSONError(w, nil)
		}
		values[key] = value
	}
	if token, err = decoder.Token(); err != nil || token != json.Delim('}') {
		return accountJSONError(w, err)
	}
	if _, err = decoder.Token(); err != io.EOF {
		return accountJSONError(w, err)
	}
	if len(values) != len(keys) {
		return accountJSONError(w, nil)
	}
	data, err := json.Marshal(values)
	if err != nil || json.Unmarshal(data, target) != nil {
		return accountJSONError(w, nil)
	}
	return true
}

// validFamilySettings 统一检查账号名、角色和有界不重复授权，绝不把未知角色解释为管理员。
func validFamilySettings(username string, role string, libraryIDs []int64) bool {
	length := utf8.RuneCountInString(username)
	if !utf8.ValidString(username) || length < 2 || length > 40 || strings.TrimSpace(username) != username || (role != "admin" && role != "viewer") || len(libraryIDs) > maxFamilyLibraryGrants {
		return false
	}
	for _, value := range username {
		if unicode.IsControl(value) {
			return false
		}
	}
	seen := make(map[int64]bool, len(libraryIDs))
	for _, id := range libraryIDs {
		if id < 1 || seen[id] {
			return false
		}
		seen[id] = true
	}
	return true
}

// familyActor 取得真实管理员会话快照，敏感存储事务仍会再次核对。
func (a *App) familyActor(w http.ResponseWriter, r *http.Request) (accountMutationActor, bool) {
	actor, ok := a.accountActor(w, r)
	if !ok {
		return actor, false
	}
	if actor.expected.account.user.Role != "admin" {
		fail(w, 403, "此操作需要管理员权限")
		return actor, false
	}
	return actor, true
}

// familyOperationError 将存储失败映射为固定错误，不向浏览器公开 SQL、凭据或服务器路径。
func familyOperationError(w http.ResponseWriter, err error) {
	switch {
	case errors.Is(err, errFamilyForbidden):
		fail(w, 403, "此操作需要管理员权限")
	case errors.Is(err, errFamilyProtected):
		fail(w, 409, "主管理员必须保持启用和管理员角色，不能停用或降级最后一名管理员")
	case errors.Is(err, errFamilyConflict):
		fail(w, 409, "账号已被更新，请刷新后重新操作")
	case errors.Is(err, errFamilyUsername):
		fail(w, 409, "该用户名已被使用")
	case errors.Is(err, errFamilyLibrary):
		fail(w, 400, "授权媒体库不存在，请刷新媒体库列表")
	case errors.Is(err, errFamilyLimit):
		fail(w, 409, "家庭账号最多 64 个，已达到上限")
	case errors.Is(err, errFamilyMissing):
		fail(w, 404, "家庭账号不存在")
	default:
		accountOperationError(w, err)
	}
}

// listFamilyUsers 返回有界账号和显式库权限，不公开其他账号的个人状态或会话数据。
func (a *App) listFamilyUsers(w http.ResponseWriter, r *http.Request) {
	actor, ok := a.familyActor(w, r)
	if !ok {
		return
	}
	users, err := readFamilyUsers(r.Context(), a.db, actor)
	if err != nil {
		familyOperationError(w, err)
		return
	}
	respond(w, 200, map[string]any{"users": users})
}

// createFamilyUser 创建家庭账号和库授权，口令摘要计算不占用数据库写事务。
func (a *App) createFamilyUser(w http.ResponseWriter, r *http.Request) {
	actor, ok := a.familyActor(w, r)
	if !ok {
		return
	}
	var input familyCreateInput
	if !decodeFamilyJSON(w, r, &input, "username", "password", "role", "libraryIds") {
		return
	}
	input.Username = strings.TrimSpace(input.Username)
	if !validFamilySettings(input.Username, input.Role, input.LibraryIDs) {
		fail(w, 400, "请填写有效用户名、角色及不重复的媒体库授权（最多 256 个）")
		return
	}
	if !validNewPassword(input.Password) {
		fail(w, 400, newPasswordHint)
		return
	}
	hash, err := bcrypt.GenerateFromPassword([]byte(input.Password), bcrypt.DefaultCost)
	if err != nil {
		fail(w, 500, "密码保护失败")
		return
	}
	user, err := insertFamilyUser(r.Context(), a.db, actor, input, string(hash))
	if err != nil {
		familyOperationError(w, err)
		return
	}
	a.logger.InfoContext(r.Context(), "家庭账号已创建并分配媒体库", "actorId", actor.expected.account.user.ID, "userId", user.ID, "role", user.Role, "libraryCount", len(user.LibraryIDs))
	respond(w, 201, map[string]any{"user": user})
}

// updateFamilyUser 原子替换账号设置和授权，并撤销目标账号的旧会话。
func (a *App) updateFamilyUser(w http.ResponseWriter, r *http.Request) {
	actor, ok := a.familyActor(w, r)
	if !ok {
		return
	}
	id, ok := requestID(w, r)
	if !ok {
		return
	}
	var input familyUpdateInput
	if !decodeFamilyJSON(w, r, &input, "username", "role", "disabled", "libraryIds", "revision") {
		return
	}
	input.Username = strings.TrimSpace(input.Username)
	if input.Revision < 0 || !validFamilySettings(input.Username, input.Role, input.LibraryIDs) {
		fail(w, 400, "账号设置或媒体库授权无效")
		return
	}
	user, err := replaceFamilyUser(r.Context(), a.db, actor, id, input)
	if err != nil {
		familyOperationError(w, err)
		return
	}
	a.logger.InfoContext(r.Context(), "家庭账号设置已更新并撤销旧会话", "actorId", actor.expected.account.user.ID, "userId", user.ID, "role", user.Role, "disabled", user.Disabled, "libraryCount", len(user.LibraryIDs))
	respond(w, 200, map[string]any{"user": user})
}

// resetFamilyPassword 更换指定家庭账号密码，修订变化时拒绝陈旧表单的重置请求。
func (a *App) resetFamilyPassword(w http.ResponseWriter, r *http.Request) {
	actor, ok := a.familyActor(w, r)
	if !ok {
		return
	}
	id, ok := requestID(w, r)
	if !ok {
		return
	}
	var input familyPasswordInput
	if !decodeFamilyJSON(w, r, &input, "newPassword", "revision") {
		return
	}
	if input.Revision < 0 {
		fail(w, 400, "账号修订无效")
		return
	}
	if !validNewPassword(input.NewPassword) {
		fail(w, 400, newPasswordHint)
		return
	}
	hash, err := bcrypt.GenerateFromPassword([]byte(input.NewPassword), bcrypt.DefaultCost)
	if err != nil {
		fail(w, 500, "密码保护失败")
		return
	}
	user, err := changeFamilyPassword(r.Context(), a.db, actor, id, input.Revision, string(hash))
	if err != nil {
		familyOperationError(w, err)
		return
	}
	a.logger.InfoContext(r.Context(), "家庭账号密码已重置并撤销全部会话", "actorId", actor.expected.account.user.ID, "userId", user.ID)
	respond(w, 200, map[string]any{"user": user})
}
