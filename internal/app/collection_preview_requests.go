package app

import (
	"context"
	"encoding/json"
	"net/http"
	"sync"
	"time"

	"nas-content-manager/internal/collectioncontract"
	"nas-content-manager/internal/servicelog"
)

const (
	collectionPreviewIdle       = 90 * time.Second // 浏览器停止查询后释放执行端并发名额的等待时间。
	collectionPreviewResultTTL  = 2 * time.Minute  // 完成结果可重复查询的保留时间。
	collectionPreviewRequestMax = 64               // 临时请求总数上限，预览正文仍只保存在原有数据库中。
)

// collectionPreviewRequests 只在短临界区维护请求归属、完成结果与取消句柄。
type collectionPreviewRequests struct {
	mu    sync.Mutex                           // 保护临时请求及其字段。
	items map[string]*collectionPreviewRequest // 主服务重启后丢弃的浏览器预览。
}

// collectionPreviewRequest 只保存请求所属会话和最终预览编号，不重复持有漫画目录。
type collectionPreviewRequest struct {
	owner     string             // 已认证会话令牌的哈希。
	cancel    context.CancelFunc // 取消本次预览及其执行端调用。
	timer     *time.Timer        // 无轮询时停止本次预览。
	seen      time.Time          // 最近一次有效查询时间。
	finished  time.Time          // 完成时间，零值表示执行仍在退出或运行。
	abandoned bool               // 取消后不再交付结果，实际退出前保留并发名额。
	previewID string             // 原有已持久化预览编号。
	failure   error              // 由收集错误映射处理的失败结果。
}

// collectionStartPreview 快速应答并在服务生命周期内读取完整漫画目录。
func (a *App) collectionStartPreview(w http.ResponseWriter, r *http.Request, input collectionPreviewInput) {
	if !collectioncontract.ValidJMComicAlbumID(input.AlbumID) {
		fail(w, 400, "漫画插件只接受正整数漫画编号")
		return
	}
	cookie, err := r.Cookie("nas_session")
	if err != nil {
		fail(w, 401, "请先登录")
		return
	}
	id, err := newDownloadUUID()
	if err != nil {
		collectionFail(w, err)
		return
	}
	requests := &a.collections.previewRequests
	limit := min(8, a.collectionSettings().Values.Value("queryConcurrent"))
	now := time.Now()
	requests.mu.Lock()
	active := int64(0)
	for key, entry := range requests.items {
		if entry.finished.IsZero() {
			active++
		} else if now.Sub(entry.finished) >= collectionPreviewResultTTL {
			delete(requests.items, key)
		}
	}
	if active >= limit || len(requests.items) >= collectionPreviewRequestMax {
		requests.mu.Unlock()
		fail(w, 429, "漫画预览正在繁忙，请稍后重试")
		return
	}
	// 只传递已验证的追踪标识；提交连接结束不能取消预览，服务退出仍会取消。
	ctx, cancel := context.WithCancel(servicelog.WithTrace(a.ctx, servicelog.TraceID(r.Context())))
	entry := &collectionPreviewRequest{owner: tokenHash(cookie.Value), cancel: cancel, seen: now}
	if requests.items == nil {
		requests.items = make(map[string]*collectionPreviewRequest)
	}
	requests.items[id] = entry
	entry.timer = time.AfterFunc(collectionPreviewIdle, func() { requests.cancelIdle(id, entry) })
	requests.mu.Unlock()
	a.wg.Add(1)
	go a.collectionRunPreview(ctx, id, entry, input)
	w.Header().Set("Preference-Applied", "respond-async")
	respond(w, http.StatusAccepted, map[string]string{"requestId": id})
}

// cancelIdle 检查最后一次查询；健康轮询延长占用，失联请求最终释放进程。
func (requests *collectionPreviewRequests) cancelIdle(id string, entry *collectionPreviewRequest) {
	requests.mu.Lock()
	defer requests.mu.Unlock()
	if requests.items[id] != entry || entry.abandoned || !entry.finished.IsZero() {
		return
	}
	if left := collectionPreviewIdle - time.Since(entry.seen); left > 0 {
		entry.timer.Reset(left)
		return
	}
	entry.abandoned = true
	entry.cancel()
}

// collectionRunPreview 交付与同步接口一致的预览，只用原创建 trace 记录执行结果。
func (a *App) collectionRunPreview(ctx context.Context, id string, entry *collectionPreviewRequest, input collectionPreviewInput) {
	defer a.wg.Done()
	defer entry.cancel()
	var preview CollectionPreview
	var err error
	defer func() {
		if recover() != nil {
			err = collectionProblem(500, "漫画预览发生异常，请稍后重试")
		}
		if err != nil {
			a.logger.WarnContext(ctx, "漫画异步预览未完成", "albumId", input.AlbumID, "requestId", id)
		}
		requests := &a.collections.previewRequests
		requests.mu.Lock()
		defer requests.mu.Unlock()
		entry.timer.Stop()
		if entry.abandoned {
			delete(requests.items, id)
			return
		}
		entry.previewID, entry.failure, entry.finished = preview.ID, err, time.Now()
	}()
	preview, err = a.collectionBuildPreview(ctx, input)
}

// collectionPollPreview 只允许创建预览的有效会话读取产物或继续等待。
func (a *App) collectionPollPreview(w http.ResponseWriter, r *http.Request) {
	id := r.PathValue("id")
	cookie, _ := r.Cookie("nas_session")
	requests := &a.collections.previewRequests
	requests.mu.Lock()
	entry := requests.items[id]
	if entry == nil || cookie == nil || entry.owner != tokenHash(cookie.Value) || entry.abandoned ||
		!entry.finished.IsZero() && time.Since(entry.finished) >= collectionPreviewResultTTL {
		requests.mu.Unlock()
		fail(w, 404, "预览请求不存在或已过期，请重新预览")
		return
	}
	entry.seen = time.Now()
	pending, previewID, failure := entry.finished.IsZero(), entry.previewID, entry.failure
	requests.mu.Unlock()
	if pending {
		respond(w, http.StatusAccepted, map[string]string{"requestId": id})
		return
	}
	if failure != nil {
		collectionFail(w, failure)
		return
	}
	var body string
	if err := a.db.QueryRowContext(r.Context(), "SELECT body FROM collection_previews WHERE id=?", previewID).Scan(&body); err != nil {
		fail(w, 404, "预览不存在，请重新预览")
		return
	}
	var preview CollectionPreview
	if json.Unmarshal([]byte(body), &preview) != nil || collectionExpired(preview.ExpiresAt) {
		fail(w, 409, "预览无效或已过期，请重新预览")
		return
	}
	respond(w, http.StatusOK, map[string]any{"preview": preview})
}

// collectionCancelPreview 丢弃本会话的临时结果，并通知同一个在途预览退出。
func (a *App) collectionCancelPreview(w http.ResponseWriter, r *http.Request) {
	id := r.PathValue("id")
	cookie, _ := r.Cookie("nas_session")
	requests := &a.collections.previewRequests
	requests.mu.Lock()
	if entry := requests.items[id]; entry != nil && cookie != nil && entry.owner == tokenHash(cookie.Value) {
		if entry.finished.IsZero() {
			entry.abandoned = true
			entry.cancel()
		} else {
			delete(requests.items, id)
		}
	}
	requests.mu.Unlock()
	w.WriteHeader(http.StatusNoContent)
}
