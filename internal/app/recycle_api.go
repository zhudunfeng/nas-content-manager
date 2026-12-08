package app

import (
	"database/sql"
	"errors"
	"net/http"
	"strconv"
)

var (
	errRecycleExpired      = errors.New("该内容已到期或正在永久删除，无法恢复")
	errRecycleUnregistered = errors.New("原媒体库已移除，无法恢复此内容")
)

// recycleRoutes 沿用管理员会话与同源保护，成员不会获准管理回收站。
func (a *App) recycleRoutes(mux *http.ServeMux) {
	mux.HandleFunc("DELETE /api/items/{id}", a.auth(a.deleteContent))
	mux.HandleFunc("GET /api/recycle-bin", a.auth(a.listRecycleBin))
	mux.HandleFunc("GET /api/recycle-bin/settings", a.auth(a.getRecycleSettings))
	mux.HandleFunc("PUT /api/recycle-bin/settings", a.auth(a.putRecycleSettings))
	mux.HandleFunc("POST /api/recycle-bin/{id}/restore", a.auth(a.restoreContent))
	mux.HandleFunc("POST /api/recycle-bin/clear", a.auth(a.clearRecycleBin))
}

// deleteContent 将指定索引对应的文件加入回收站。
func (a *App) deleteContent(w http.ResponseWriter, r *http.Request) {
	id, ok := requestID(w, r)
	if !ok {
		return
	}
	if !a.recycleMu.TryLock() {
		fail(w, 409, "媒体库正在扫描或回收站正在处理，请稍后重试")
		return
	}
	defer a.recycleMu.Unlock()
	if err := a.recycleMove(r.Context(), currentUser(r).ID, id); err != nil {
		a.recycleResponseError(w, err)
		return
	}
	respond(w, 200, map[string]bool{"ok": true})
}

// listRecycleBin 以有限分页返回管理视图，不返回服务端绝对路径或文件身份。
func (a *App) listRecycleBin(w http.ResponseWriter, r *http.Request) {
	page, err := strconv.Atoi(r.URL.Query().Get("page"))
	if r.URL.Query().Get("page") == "" {
		page, err = 1, nil
	}
	if err != nil || page < 1 || page > 1000000 {
		fail(w, 400, "回收站页码无效")
		return
	}
	const pageSize = 50 // 每页回收记录上限。
	settings, err := a.readRecycleSettings(r.Context())
	if err != nil {
		a.recycleResponseError(w, err)
		return
	}
	var total int64
	if err = a.db.QueryRowContext(r.Context(), "SELECT count(*) FROM recycle_entries").Scan(&total); err != nil {
		a.recycleResponseError(w, err)
		return
	}
	rows, err := a.db.QueryContext(r.Context(), "SELECT "+recycleColumns+" FROM recycle_entries ORDER BY id DESC LIMIT ? OFFSET ?",
		pageSize, (page-1)*pageSize)
	if err != nil {
		a.recycleResponseError(w, err)
		return
	}
	defer rows.Close()
	entries := []recycleEntry{}
	for rows.Next() {
		entry, scanErr := scanRecycleEntry(rows)
		if scanErr != nil {
			a.recycleResponseError(w, scanErr)
			return
		}
		entries = append(entries, entry)
	}
	if err = rows.Err(); err != nil {
		a.recycleResponseError(w, err)
		return
	}
	respond(w, 200, map[string]any{"entries": entries, "total": total, "page": page, "pageSize": pageSize, "retentionDays": settings.RetentionDays})
}

// restoreContent 将回收站记录对应的原文件和索引恢复到原位置。
func (a *App) restoreContent(w http.ResponseWriter, r *http.Request) {
	id, ok := requestID(w, r)
	if !ok {
		return
	}
	if !a.recycleMu.TryLock() {
		fail(w, 409, "媒体库正在扫描或回收站正在处理，请稍后重试")
		return
	}
	defer a.recycleMu.Unlock()
	if err := a.recycleRestore(r.Context(), currentUser(r).ID, id); err != nil {
		a.recycleResponseError(w, err)
		return
	}
	respond(w, 200, map[string]bool{"ok": true})
}

// clearRecycleBin 在收到显式确认后尝试永久删除每个现有回收记录。
func (a *App) clearRecycleBin(w http.ResponseWriter, r *http.Request) {
	var input struct {
		Confirm bool `json:"confirm"` // 管理员明确确认永久清空。
	}
	if !decodeJSON(w, r, &input) {
		return
	}
	if !input.Confirm {
		fail(w, 400, "请确认永久清空回收站")
		return
	}
	removed, failed, err := a.recycleSweep(r.Context(), true)
	if err != nil {
		a.recycleResponseError(w, err)
		return
	}
	a.logger.Info("管理员清空系统回收站", "userId", currentUser(r).ID, "removed", removed, "failed", failed)
	respond(w, 200, map[string]int{"removed": removed, "failed": failed})
}

// recycleResponseError 将预期冲突转成中文提示，未知错误只记内部日志。
func (a *App) recycleResponseError(w http.ResponseWriter, err error) {
	switch {
	case errors.Is(err, sql.ErrNoRows):
		fail(w, 404, "内容或回收站记录不存在")
	case errors.Is(err, errRecycleUnsafe), errors.Is(err, errRecycleManaged), errors.Is(err, errRecycleOverlap),
		errors.Is(err, errRecycleConflict), errors.Is(err, errRecycleChanged), errors.Is(err, errRecycleStorage),
		errors.Is(err, errRecyclePending), errors.Is(err, errRecycleExpired), errors.Is(err, errRecycleUnregistered):
		fail(w, 409, err.Error())
	default:
		a.logger.Error("系统回收站操作失败", "error", err)
		fail(w, 500, "系统回收站操作失败，请稍后重试")
	}
}
