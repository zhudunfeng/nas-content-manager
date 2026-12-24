package app

import (
	"context"
	"database/sql"
	"errors"
	"net/http"
	"strconv"
	"strings"
	"time"
)

// comicSeriesMembership 保存详情中展示的当前漫集或写入结果。
type comicSeriesMembership struct {
	ID    int64  `json:"id"`    // 漫集编号。
	Title string `json:"title"` // 漫集名称。
}

// comicSeriesTarget 表示同一漫画库中当前可选的现有漫集。
type comicSeriesTarget struct {
	comicSeriesMembership     // 漫集基本标识。
	ChapterCount          int `json:"chapterCount"` // 当前可读章节数。
}

var (
	errComicAlreadyAssigned = errors.New("当前漫画已属于其他漫集")
	errComicUnreadable      = errors.New("当前漫画没有可读页面")
	errComicChanged         = errors.New("漫画文件或索引已变化")
)

// validManualComicChapterID 核对稳定的本地编号格式，使手工章节也可走统一版本路由。
func validManualComicChapterID(value string) bool {
	suffix, found := strings.CutPrefix(value, "local-")
	id, err := strconv.ParseInt(suffix, 10, 64)
	return found && err == nil && id > 0 && strconv.FormatInt(id, 10) == suffix
}

// currentComicSeries 读取同库的既有归属，自动与手工章节使用完全相同的关系表。
func currentComicSeries(ctx context.Context, reader recycleSchemaReader, item Item) (*comicSeriesMembership, error) {
	var series comicSeriesMembership
	err := reader.QueryRowContext(ctx, `SELECT s.id,s.title FROM comic_chapter_items c
 JOIN comic_series s ON s.id=c.series_id AND s.library_id=? WHERE c.item_id=?`, item.LibraryID, item.ID).Scan(&series.ID, &series.Title)
	if errors.Is(err, sql.ErrNoRows) {
		return nil, nil
	}
	if err != nil {
		return nil, err
	}
	return &series, nil
}

// listComicSeriesTargets 分页查询同库现有漫集，已有归属时只显示当前漫集入口。
func (a *App) listComicSeriesTargets(w http.ResponseWriter, r *http.Request) {
	if !videoQuery(w, r, "q", "page", "pageSize") {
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
	id, ok := mediaAlbumID(w, r.PathValue("id"), "漫画")
	if !ok {
		return
	}
	ctx := r.Context()
	userID := currentUser(r).ID
	item, err := a.comicReadItem(ctx, userID, id)
	if err != nil {
		a.comicSeriesError(w, r, err)
		return
	}
	current, err := currentComicSeries(ctx, a.db, item)
	if err != nil {
		a.comicSeriesError(w, r, err)
		return
	}
	var total int64
	series := []comicSeriesTarget{}
	if current == nil {
		series, total, err = a.readComicSeriesTargets(ctx, userID, item.LibraryID, pattern, page, size)
		if err != nil {
			a.comicSeriesError(w, r, err)
			return
		}
	}
	respond(w, 200, map[string]any{"current": current, "series": series, "total": total, "page": page, "pageSize": size})
}

// readComicSeriesTargets 仅在可读章节投影中匹配作品标题，搜索不会改变实际可读章数。
func (a *App) readComicSeriesTargets(ctx context.Context, userID int64, libraryID int64, pattern string, page int, size int) ([]comicSeriesTarget, int64, error) {
	query := a.comicVisibleCTE()
	filter := ` FROM comic_series s JOIN stats st ON st.series_id=s.id WHERE s.library_id=?3 AND (?4='' OR s.title LIKE ?4)`
	args := []any{userID, "", libraryID, pattern}
	var total int64
	if err := a.db.QueryRowContext(ctx, query+"SELECT count(*)"+filter, args...).Scan(&total); err != nil {
		return nil, 0, err
	}
	rows, err := a.db.QueryContext(ctx, query+"SELECT s.id,s.title,st.chapter_count"+filter+" ORDER BY s.title COLLATE NOCASE,s.id LIMIT ?5 OFFSET ?6", append(args, size, (page-1)*size)...)
	if err != nil {
		return nil, 0, err
	}
	series := []comicSeriesTarget{}
	for rows.Next() {
		var entry comicSeriesTarget
		if err = rows.Scan(&entry.ID, &entry.Title, &entry.ChapterCount); err != nil {
			break
		}
		series = append(series, entry)
	}
	return series, total, errors.Join(err, rows.Err(), rows.Close())
}

// putComicSeriesMembership 解析手工归属请求，完成成功提交后才返回真实归属。
func (a *App) putComicSeriesMembership(w http.ResponseWriter, r *http.Request) {
	id, ok := mediaAlbumID(w, r.PathValue("id"), "漫画")
	if !ok {
		return
	}
	var input struct {
		SeriesID int64 `json:"seriesId"` // 所选同库现有漫集编号。
	}
	if !decodeFamilyJSON(w, r, &input, "seriesId") {
		return
	}
	if input.SeriesID < 1 {
		fail(w, 400, "漫集编号无效")
		return
	}
	actor, ok := a.familyActor(w, r)
	if !ok || !a.acquireReader(w) {
		return
	}
	defer func() { <-a.readerSlots }()
	// 回收操作会移动原文件；从读取原页面到写入归属期间保持同一媒体边界。
	a.recycleMu.RLock()
	defer a.recycleMu.RUnlock()
	ctx := r.Context()
	item, err := a.comicReadItem(ctx, actor.expected.account.user.ID, id)
	if err != nil {
		a.comicMembershipError(w, r, err)
		return
	}
	// 已有关联时只核对幂等性。尚未归属时在短写事务外读取真实页数，避免持有数据库连接扫描文件。
	current, err := currentComicSeries(ctx, a.db, item)
	pages := 0
	if err == nil && current == nil {
		pages, err = a.comicMembershipPageCount(ctx, item)
	}
	if err == nil {
		var created bool
		current, created, err = a.saveComicMembership(ctx, actor, item, input.SeriesID, pages)
		if err == nil && created {
			a.logger.InfoContext(ctx, "漫画已手工加入漫集", "itemId", item.ID, "seriesId", input.SeriesID, "userId", actor.expected.account.user.ID)
		}
	}
	if err != nil {
		a.comicMembershipError(w, r, err)
		return
	}
	respond(w, 200, map[string]any{"series": current})
}

// comicMembershipPageCount 用原阅读器的有界目录或归档索引获得页数，并核对本次索引版本。
func (a *App) comicMembershipPageCount(ctx context.Context, item Item) (int, error) {
	file, err := a.openSource(item)
	if err != nil {
		return 0, sql.ErrNoRows
	}
	defer file.Close()
	var count int
	if item.IsDir {
		names, size, modTime, readErr := a.comicDirectoryIndex(ctx, file, item)
		if readErr == nil && (size != item.Size || modTime != item.ModTime) {
			return 0, errComicChanged
		}
		count, err = len(names), readErr
	} else {
		info, statErr := file.Stat()
		if statErr != nil || !info.Mode().IsRegular() {
			return 0, sql.ErrNoRows
		}
		if info.Size() != item.Size || info.ModTime().UnixNano() != item.ModTime {
			return 0, errComicChanged
		}
		pages, readErr := archivePages(file)
		count, err = len(pages), readErr
	}
	if ctx.Err() != nil {
		return 0, ctx.Err()
	}
	if err != nil || count == 0 {
		return 0, errComicUnreadable
	}
	return count, nil
}

// saveComicMembership 串行核对会话、媒体、目标和既有归属，再追加一个手工章节。
func (a *App) saveComicMembership(ctx context.Context, actor accountMutationActor, snapshot Item, seriesID int64, pages int) (*comicSeriesMembership, bool, error) {
	tx, err := a.db.BeginTx(ctx, nil)
	if err != nil {
		return nil, false, err
	}
	defer tx.Rollback()
	session, err := validateFamilyActor(ctx, tx, actor)
	if err != nil {
		return nil, false, err
	}
	userID := session.account.user.ID
	item, err := a.comicReadItemWith(ctx, tx, userID, snapshot.ID)
	if err != nil {
		return nil, false, err
	}
	current, err := currentComicSeries(ctx, tx, item)
	if err != nil {
		return nil, false, err
	}
	if current != nil {
		if current.ID != seriesID {
			return nil, false, errComicAlreadyAssigned
		}
		return current, false, validateAccountCommit(ctx, session, time.Now())
	}
	if pages < 1 || item.LibraryID != snapshot.LibraryID || item.LibraryPath != snapshot.LibraryPath || item.RelativePath != snapshot.RelativePath ||
		item.IsDir != snapshot.IsDir || item.Size != snapshot.Size || item.ModTime != snapshot.ModTime {
		return nil, false, errComicChanged
	}
	// 从相同的可读事实验证目标，调用方不能把任意其他库或不可用漫集设为目标。
	series := &comicSeriesMembership{ID: seriesID}
	err = tx.QueryRowContext(ctx, a.comicVisibleCTE()+`SELECT s.title FROM comic_series s JOIN stats st ON st.series_id=s.id WHERE s.id=?4 AND s.library_id=?3`, userID, "", item.LibraryID, seriesID).Scan(&series.Title)
	if err != nil {
		return nil, false, err
	}
	chapterID := "local-" + strconv.FormatInt(item.ID, 10)
	_, err = tx.ExecContext(ctx, `INSERT INTO comic_chapter_items(item_id,series_id,chapter_id,chapter_order,chapter_title,page_count)
 SELECT ?,?,?,coalesce(max(chapter_order),0)+1,?,? FROM comic_chapter_items WHERE series_id=?`, item.ID, seriesID, chapterID, collectionSafeMessage(item.Title), pages, seriesID)
	if err == nil {
		_, err = tx.ExecContext(ctx, "UPDATE comic_series SET updated_at=? WHERE id=?", now(), seriesID)
	}
	if err == nil {
		err = validateAccountCommit(ctx, session, time.Now())
	}
	if err == nil {
		err = tx.Commit()
	}
	return series, err == nil, err
}

// comicMembershipError 将写入失败映射为可操作的中文结果并记录未知存储异常。
func (a *App) comicMembershipError(w http.ResponseWriter, r *http.Request, err error) {
	switch {
	case errors.Is(err, errComicAlreadyAssigned):
		fail(w, 409, "当前漫画已属于其他漫集，请刷新详情")
	case errors.Is(err, errComicChanged):
		fail(w, 409, "漫画文件或索引已变化，请扫描媒体库后重试")
	case errors.Is(err, errComicUnreadable):
		fail(w, 422, "当前漫画没有可读页面，无法加入漫集")
	case errors.Is(err, errAccountChanged), errors.Is(err, errAccountSessionInvalid), errors.Is(err, errFamilyForbidden):
		familyOperationError(w, err)
	case errors.Is(err, sql.ErrNoRows), errors.Is(r.Context().Err(), context.Canceled) && comicReadCancellation(err):
		a.comicSeriesError(w, r, err)
	default:
		a.logger.ErrorContext(r.Context(), "漫画手工加入漫集失败", "error", err)
		fail(w, 500, "暂时无法加入漫集，请刷新后重试")
	}
}
