package app

import (
	"context"
	"database/sql"
	"errors"
	"net/http"
	"strings"

	"nas-content-manager/internal/collectioncontract"
)

// comicSeriesRoutes 注册漫集浏览、原章节阅读与管理员手工归属。
func (a *App) comicSeriesRoutes(mux *http.ServeMux) {
	mux.HandleFunc("GET /api/comic-entries", a.auth(a.listComicEntries))
	mux.HandleFunc("GET /api/comic-series/{id}", a.auth(a.getComicSeries))
	mux.HandleFunc("GET /api/comic-series/{id}/chapters/{chapterId}/versions", a.auth(a.getComicChapterVersions))
	mux.HandleFunc("GET /api/items/{id}/chapter", a.auth(a.getComicChapter))
	mux.HandleFunc("GET /api/items/{id}/comic-series-targets", a.auth(a.listComicSeriesTargets))
	mux.HandleFunc("PUT /api/items/{id}/comic-series", a.auth(a.putComicSeriesMembership))
}

// comicSeriesError 保持统一不存在语义与脱敏中文错误，不把无权作品编号暴露给调用方。
func (a *App) comicSeriesError(w http.ResponseWriter, r *http.Request, err error) {
	// 只有原请求和实际读取错误均为取消时，才结束已被调用方废弃的读取。
	if errors.Is(r.Context().Err(), context.Canceled) && comicReadCancellation(err) {
		a.logger.Debug("漫画漫集读取请求已取消")
		return
	}

	if errors.Is(err, sql.ErrNoRows) {
		fail(w, 404, "漫画或漫集不存在或暂不可读")
		return
	}
	a.logger.Error("漫画漫集读取失败", "error", err)
	fail(w, 500, "漫画漫集暂时无法读取")
}

// comicReadCancellation 只认可全部叶子均为取消的错误链，不能掩盖Join中的真实故障。
func comicReadCancellation(err error) bool {
	if err == context.Canceled {
		return true
	}
	switch wrapped := err.(type) {
	case interface{ Unwrap() []error }:
		children := wrapped.Unwrap()
		if len(children) == 0 {
			return false
		}
		for _, child := range children {
			if !comicReadCancellation(child) {
				return false
			}
		}
		return true
	case interface{ Unwrap() error }:
		return comicReadCancellation(wrapped.Unwrap())
	default:
		return false
	}
}

// comicQueryValues 校验搜索及媒体库筛选，搜索模式由参数绑定而非SQL拼接构造。
func comicQueryValues(w http.ResponseWriter, r *http.Request) (string, int64, bool) {
	search := strings.TrimSpace(r.URL.Query().Get("q"))
	if len(search) > 300 {
		fail(w, 400, "搜索内容过长")
		return "", 0, false
	}
	var libraryID int64
	if values, present := r.URL.Query()["libraryId"]; present {
		var valid bool
		libraryID, valid = mediaAlbumID(w, values[0], "媒体库")
		if !valid {
			return "", 0, false
		}
	}
	if search != "" {
		search = "%" + search + "%"
	}
	return search, libraryID, true
}

// listComicEntries 在可读章节聚合之后统一搜索计数与分页，不折叠前端当前页。
func (a *App) listComicEntries(w http.ResponseWriter, r *http.Request) {
	if !videoQuery(w, r, "libraryId", "q", "sort", "page", "pageSize") {
		return
	}
	page, size, ok := videoPagination(w, r)
	if !ok {
		return
	}
	pattern, libraryID, ok := comicQueryValues(w, r)
	if !ok {
		return
	}
	order := "e.latest_added DESC,e.kind,e.entry_id DESC"
	progressCondition := ""
	switch r.URL.Query().Get("sort") {
	case "", "recent":
	case "title":
		order = "e.entry_title COLLATE NOCASE,e.kind,e.entry_id"
	case "progress":
		order = "e.latest_progress DESC,e.kind,e.entry_id DESC"
		progressCondition = " AND latest_progress<>''"
	default:
		fail(w, 400, "漫画排序方式无效")
		return
	}
	userID := currentUser(r).ID
	entries, total, err := a.readComicEntryPage(r.Context(), userID, pattern, libraryID, order, progressCondition, page, size)
	if err != nil {
		a.comicSeriesError(w, r, err)
		return
	}
	a.logger.DebugContext(r.Context(), "漫画列表分页已读取", "page", page, "entries", len(entries), "total", total)
	respond(w, 200, map[string]any{"entries": entries, "total": total, "page": page, "pageSize": size})
}

// readComicEntryPage 在同一只读快照读取漫画卡片与总数，普通漫画详情仅补齐当前页。
func (a *App) readComicEntryPage(ctx context.Context, userID int64, pattern string, libraryID int64, order string, progressCondition string, page int, size int) ([]ComicEntry, int64, error) {
	tx, err := a.db.BeginTx(ctx, &sql.TxOptions{ReadOnly: true})
	if err != nil {
		return nil, 0, err
	}
	defer tx.Rollback()

	// 在同一 SQL 语句中复用可读章节投影。空页仍从左连接得到匹配总数。
	cte := a.comicVisibleCTE() + `, entries AS (
 SELECT 'series' AS kind,st.series_id AS entry_id,0 AS item_id,s.title AS entry_title,st.latest_added,st.latest_progress,st.matching_count AS matches
 FROM stats st JOIN comic_series s ON s.id=st.series_id WHERE st.chapter_count>=2
 UNION ALL
 SELECT 'item',c.id,c.id,c.title,c.added_at,c.progress_at,c.chapter_match FROM chapters c LEFT JOIN stats st ON st.series_id=c.series_id WHERE c.series_id IS NULL OR st.chapter_count<2
 ), matching_entries AS MATERIALIZED (SELECT * FROM entries WHERE matches>0` + progressCondition + `), card_page AS (
 SELECT * FROM matching_entries e ORDER BY ` + order + ` LIMIT ?4 OFFSET ?5
 ) `
	query := cte + `SELECT totals.total,coalesce(e.kind,''),coalesce(e.item_id,0),` + comicSeriesSummaryFields + `
 FROM (SELECT count(*) AS total FROM matching_entries) totals LEFT JOIN card_page e ON 1
 LEFT JOIN comic_series s ON e.kind='series' AND s.id=e.entry_id LEFT JOIN stats st ON st.series_id=s.id
 ORDER BY ` + order
	rows, err := tx.QueryContext(ctx, query, userID, pattern, libraryID, size, (page-1)*size)
	if err != nil {
		return nil, 0, err
	}
	var total int64
	entries := []ComicEntry{}
	itemIDs := []int64{}
	for rows.Next() {
		var kind string
		var itemID int64
		var series ComicSeriesSummary
		series, err = scanComicSeriesSummary(rows, &total, &kind, &itemID)
		if err != nil {
			break
		}
		switch kind {
		case "series":
			entries = append(entries, ComicEntry{Kind: kind, Series: &series})
		case "item":
			itemIDs = append(itemIDs, itemID)
			entries = append(entries, ComicEntry{Kind: kind})
		}
	}
	if err = errors.Join(err, rows.Err(), rows.Close()); err != nil {
		return nil, 0, err
	}
	items, err := readPageItemsByID(ctx, tx, userID, itemIDs)
	if err != nil {
		return nil, 0, err
	}
	itemIndex := 0
	for index := range entries {
		if entries[index].Kind != "item" {
			continue
		}
		item, present := items[itemIDs[itemIndex]]
		if !present {
			return nil, 0, sql.ErrNoRows
		}
		entries[index].Item = &item
		itemIndex++
	}
	if err = tx.Commit(); err != nil {
		return nil, 0, err
	}
	return entries, total, nil
}

// getComicSeries 返回有界章目录，搜索只作用于目录而不改变作品有效总章数。
func (a *App) getComicSeries(w http.ResponseWriter, r *http.Request) {
	if !videoQuery(w, r, "q", "page", "pageSize") {
		return
	}
	id, ok := mediaAlbumID(w, r.PathValue("id"), "漫集")
	if !ok {
		return
	}
	page, size, ok := videoPagination(w, r)
	if !ok {
		return
	}
	pattern, _, ok := comicQueryValues(w, r)
	if !ok {
		return
	}
	series, chapters, total, err := a.readComicSeriesPage(r.Context(), currentUser(r).ID, id, pattern, page, size)
	if err != nil {
		a.comicSeriesError(w, r, err)
		return
	}
	respond(w, 200, map[string]any{"series": series, "chapters": chapters, "total": total, "page": page, "pageSize": size})
}

// getComicChapterVersions 分页保留同章全部原始媒体版本，不合并各版本个人进度。
func (a *App) getComicChapterVersions(w http.ResponseWriter, r *http.Request) {
	if !videoQuery(w, r, "page", "pageSize") {
		return
	}
	id, ok := mediaAlbumID(w, r.PathValue("id"), "漫集")
	if !ok {
		return
	}
	chapterID := r.PathValue("chapterId")
	if !collectioncontract.ValidJMComicAlbumID(chapterID) && !validManualComicChapterID(chapterID) {
		fail(w, 400, "章节编号无效")
		return
	}
	page, size, ok := videoPagination(w, r)
	if !ok {
		return
	}
	userID := currentUser(r).ID
	cte := a.comicSeriesVisibleCTE()
	var total int64
	args := []any{userID, "", 0, id, chapterID}
	if err := a.db.QueryRowContext(r.Context(), cte+"SELECT count(*) FROM visible WHERE series_id=?4 AND chapter_id=?5", args...).Scan(&total); err != nil {
		a.comicSeriesError(w, r, err)
		return
	}
	if total == 0 {
		a.comicSeriesError(w, r, sql.ErrNoRows)
		return
	}
	rows, err := a.db.QueryContext(r.Context(), cte+"SELECT id FROM ranked WHERE series_id=?4 AND chapter_id=?5 ORDER BY preference LIMIT ?6 OFFSET ?7", append(args, size, (page-1)*size)...)
	if err != nil {
		a.comicSeriesError(w, r, err)
		return
	}
	ids := []int64{}
	for rows.Next() {
		var itemID int64
		if err = rows.Scan(&itemID); err != nil {
			break
		}
		ids = append(ids, itemID)
	}
	readErr, closeErr := rows.Err(), rows.Close()
	if err = errors.Join(err, readErr, closeErr); err != nil {
		a.comicSeriesError(w, r, err)
		return
	}
	items := []Item{}
	for _, itemID := range ids {
		item, readErr := a.comicReadItem(r.Context(), userID, itemID)
		if readErr != nil {
			a.comicSeriesError(w, r, readErr)
			return
		}
		items = append(items, item)
	}
	respond(w, 200, map[string]any{"items": items, "total": total, "page": page, "pageSize": size})
}

// comicNeighbor 按作品章序跨分页查找不同章节，重新核验实际读取门禁并跳过失效副本。
func (a *App) comicNeighbor(ctx context.Context, userID int64, current ComicChapterContext, next bool) (*int64, error) {
	operator, order := ">", "ASC"
	if !next {
		operator, order = "<", "DESC"
	}
	var offset int
	for ctx.Err() == nil {
		query := a.comicSeriesVisibleCTE() + `SELECT id FROM ranked WHERE chapter_id<>?5 AND (chapter_order ` + operator + ` ?6 OR (chapter_order=?6 AND chapter_id ` + operator + ` ?5)) ORDER BY chapter_order ` + order + `,chapter_id ` + order + `,preference LIMIT 96 OFFSET ?7`
		rows, err := a.db.QueryContext(ctx, query, userID, "", 0, current.SeriesID, current.ChapterID, current.ChapterOrder, offset)
		if err != nil {
			return nil, err
		}
		ids := []int64{}
		for rows.Next() {
			var id int64
			if err = rows.Scan(&id); err != nil {
				break
			}
			ids = append(ids, id)
		}
		readErr, closeErr := rows.Err(), rows.Close()
		if err = errors.Join(err, readErr, closeErr); err != nil {
			return nil, err
		}
		for _, id := range ids {
			item, readErr := a.comicReadItem(ctx, userID, id)
			if readErr != nil {
				if errors.Is(readErr, sql.ErrNoRows) {
					continue
				}
				return nil, readErr
			}
			file, openErr := a.openSource(item)
			if openErr == nil {
				_ = file.Close()
				return &id, nil
			}
		}
		if len(ids) < 96 {
			return nil, nil
		}
		offset += 96
	}
	return nil, ctx.Err()
}

// getComicChapter 返回原章节及实时相邻章，独立漫画仍可获得明确空上下文。
func (a *App) getComicChapter(w http.ResponseWriter, r *http.Request) {
	if !videoQuery(w, r) {
		return
	}
	id, ok := mediaAlbumID(w, r.PathValue("id"), "漫画")
	if !ok {
		return
	}
	userID := currentUser(r).ID
	item, err := a.comicReadItem(r.Context(), userID, id)
	if err != nil {
		a.comicSeriesError(w, r, err)
		return
	}
	file, err := a.openSource(item)
	if err != nil {
		a.comicSeriesError(w, r, sql.ErrNoRows)
		return
	}
	_ = file.Close()
	var chapter ComicChapterContext
	err = a.db.QueryRowContext(r.Context(), `SELECT c.series_id,s.title,c.chapter_id,c.chapter_order,c.chapter_title,c.page_count FROM comic_chapter_items c JOIN comic_series s ON s.id=c.series_id WHERE c.item_id=? AND s.library_id=?`, id, item.LibraryID).Scan(&chapter.SeriesID, &chapter.SeriesTitle, &chapter.ChapterID, &chapter.ChapterOrder, &chapter.ChapterTitle, &chapter.PageCount)
	if errors.Is(err, sql.ErrNoRows) {
		respond(w, 200, map[string]any{"chapter": nil, "previousItemId": nil, "nextItemId": nil})
		return
	}
	if err != nil {
		a.comicSeriesError(w, r, err)
		return
	}
	previous, err := a.comicNeighbor(r.Context(), userID, chapter, false)
	var next *int64
	if err == nil {
		next, err = a.comicNeighbor(r.Context(), userID, chapter, true)
	}
	if err != nil {
		a.comicSeriesError(w, r, err)
		return
	}
	respond(w, 200, map[string]any{"chapter": chapter, "previousItemId": previous, "nextItemId": next})
}

// collectionAttachComicSeries 仅在任务对应唯一可读多章作品时暴露安全跳转编号。
func (a *App) collectionAttachComicSeries(ctx context.Context, t *collectionTaskRecord, userID int64) {
	if t.Kind != "jmcomic" || t.ContentType != "comic" {
		return
	}
	var id int64
	err := a.db.QueryRowContext(ctx, a.comicVisibleCTE()+`SELECT min(c.series_id) FROM comic_chapter_items c JOIN stats st ON st.series_id=c.series_id WHERE c.task_id=?4 AND st.chapter_count>=2 HAVING count(DISTINCT c.series_id)=1`, userID, "", 0, t.ID).Scan(&id)
	if err == nil && id > 0 {
		t.ComicSeriesID = &id
	}
}
