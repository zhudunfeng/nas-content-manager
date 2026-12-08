package app

import (
	"context"
	"errors"
	"math"
	"net/http"
)

// recycleSettings 保存供管理员页面维护的系统级回收站参数。
type recycleSettings struct {
	RetentionDays int   `json:"retentionDays"` // 新移入内容的保留天数，默认30天，可配置1至3650天。
	Revision      int64 `json:"revision"`      // 页面读取的配置修订，用于拒绝覆盖其他管理员的更新。
}

// readRecycleSettings 读取持久配置，异常时拒绝删除而不猜测默认期限。
func (a *App) readRecycleSettings(ctx context.Context) (recycleSettings, error) {
	var settings recycleSettings
	err := a.db.QueryRowContext(ctx, "SELECT retention_days,revision FROM recycle_settings WHERE id=1").Scan(&settings.RetentionDays, &settings.Revision)
	if err == nil && (settings.RetentionDays < 1 || settings.RetentionDays > 3650 || settings.Revision < 1) {
		err = errors.New("回收站配置无效")
	}
	return settings, err
}

// getRecycleSettings 返回当前已保存参数，普通成员由路由鉴权统一拒绝。
func (a *App) getRecycleSettings(w http.ResponseWriter, r *http.Request) {
	settings, err := a.readRecycleSettings(r.Context())
	if err != nil {
		a.recycleResponseError(w, err)
		return
	}
	respond(w, 200, settings)
}

// putRecycleSettings 按修订原子保存保留天数，只影响后续移入内容且无需重启。
func (a *App) putRecycleSettings(w http.ResponseWriter, r *http.Request) {
	var input recycleSettings
	if !decodeFamilyJSON(w, r, &input, "retentionDays", "revision") {
		return
	}
	if input.RetentionDays < 1 || input.RetentionDays > 3650 || input.Revision < 1 || input.Revision == math.MaxInt64 {
		fail(w, 400, "保留天数必须是1至3650的整数，配置修订必须有效")
		return
	}
	// 条件更新是唯一写入点，旧页面不得覆盖另一管理员已经保存的配置。
	result, err := a.db.ExecContext(r.Context(), "UPDATE recycle_settings SET retention_days=?,revision=revision+1 WHERE id=1 AND revision=?", input.RetentionDays, input.Revision)
	if err != nil {
		a.recycleResponseError(w, err)
		return
	}
	count, err := result.RowsAffected()
	if err != nil {
		a.recycleResponseError(w, err)
		return
	}
	if count != 1 {
		fail(w, 409, "回收站设置已更新，请重新读取后保存")
		return
	}
	input.Revision++
	a.logger.Info("管理员已更新回收站保留期限", "userId", currentUser(r).ID, "retentionDays", input.RetentionDays, "revision", input.Revision)
	respond(w, 200, input)
}
