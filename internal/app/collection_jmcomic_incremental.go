package app

import (
	"context"
	"database/sql"
	"errors"
	"net/http"
	"path/filepath"
	"runtime"
	"slices"
	"strings"

	"nas-content-manager/internal/collectioncontract"
)

// collectionJMComicIncremental 描述本次目标中应跳过的章节，保留全本目录供预览展示。
type collectionJMComicIncremental struct {
	LibraryID          int64    `json:"libraryId"`                   // 已有目标库编号，零为默认收集漫画库。
	ExcludedChapterIDs []string `json:"excludedChapterIds"`          // 当前目录中已完整入库或已有收集任务的章节编号。
	PendingChapterIDs  []string `json:"pendingChapterIds,omitempty"` // 已有任务但尚未完整入库的章节编号。
	NoNewChapters      bool     `json:"noNewChapters"`               // 实际选择为空，不能创建下载任务。
}

// jmcomicTargetKey 统一同一目标路径的跨平台指纹表示。
func jmcomicTargetKey(path string) string {
	value := filepath.ToSlash(filepath.Clean(path))
	if runtime.GOOS == "windows" {
		value = strings.ToLower(value)
	}
	return value
}

// jmcomicIncrementalTargetPath 解析和校验当前目标，缺省建库与真实发布使用同一个 complete 根。
func (a *App) jmcomicIncrementalTargetPath(ctx context.Context, libraryID int64) (string, error) {
	if !filepath.IsAbs(a.config.Collection.ReadRoot) {
		return "", collectionProblem(503, "漫画收集入库路径未配置")
	}
	root := filepath.Join(a.config.Collection.ReadRoot, "complete")
	if libraryID == 0 {
		return root, nil
	}
	var kind, path string
	err := a.db.QueryRowContext(ctx, "SELECT type,path FROM libraries WHERE id=?", libraryID).Scan(&kind, &path)
	if errors.Is(err, sql.ErrNoRows) || err == nil && (kind != "comic" || !within(path, root)) {
		return "", collectionProblem(409, "目标漫画库已删除或与收集目录不兼容，请重新选择")
	}
	return path, err
}

// jmcomicIncrementalCoverage 按原收集任务的冻结章节和发布清单核对目标，不以展示标题或手动漫集关系猜测来源。
func (a *App) jmcomicIncrementalCoverage(ctx context.Context, sourceID, albumID, targetPath, excludedTaskID string, chapterIDs []string) (map[string]bool, error) {
	const wanted = `WITH wanted AS (SELECT value FROM json_each(?1)), mapped AS (
 SELECT tc.chapter_id,tc.relative_prefix,tc.page_count,t.id,t.state,t.import_state,t.ready,t.files,t.final_path,t.local_root,t.library_id,t.create_library,l.path AS library_path
 FROM collection_tasks t JOIN comic_task_chapters tc ON tc.task_id=t.id
 LEFT JOIN libraries l ON l.id=t.library_id AND l.type='comic'
 WHERE t.kind='jmcomic' AND t.content_type='comic' AND t.source_id=?2 AND tc.album_id=?3 AND tc.chapter_id IN (SELECT value FROM wanted) AND t.id<>?5
 AND (`
	target := videoSQLPath("?4")
	library := videoSQLPath("l.path")
	defaultLibrary := videoSQLPath("t.local_root||'/complete'")
	itemPath := videoSQLPath("m.library_path||'/'||i.relative_path")
	chapterPath := videoSQLPath("m.final_path||'/'||m.relative_prefix")
	pagePath := "json_extract(f.value,'$.path')"
	// 布尔值区分已发布和占位，以便前端在等入库时展示真实状态。
	query := wanted + library + `=` + target + ` OR (t.library_id=0 AND t.create_library=1 AND ` + defaultLibrary + `=` + target + `))
 ) SELECT chapter_id,max(published) FROM (
   SELECT m.chapter_id,1 AS published FROM mapped m
   JOIN items i ON i.library_id=m.library_id AND ` + itemPath + `=` + chapterPath + `
   JOIN json_each(m.files) f ON substr(` + pagePath + `,1,length(m.relative_prefix)+1)=m.relative_prefix||'/' AND instr(substr(` + pagePath + `,length(m.relative_prefix)+2),'/')=0
   WHERE m.ready=1 AND m.state='completed' AND m.import_state='imported' AND i.type='comic' AND i.is_dir=1 AND i.missing=0
   AND ` + activeRecycleItem("i") + ` AND coalesce(json_extract(f.value,'$.removed'),0)=0 AND json_extract(f.value,'$.modTime')>0 AND ` + comicSQLImage(pagePath) + `
   GROUP BY m.id,m.chapter_id,i.id HAVING count(*)=m.page_count AND sum(json_extract(f.value,'$.size'))=i.size AND max(json_extract(f.value,'$.modTime'))=i.mod_time
   UNION ALL
   SELECT chapter_id,0 AS published FROM mapped WHERE state NOT IN('completed','failed','canceled')
 ) GROUP BY chapter_id`
	rows, err := a.db.QueryContext(ctx, query, collectionJSON(chapterIDs), sourceID, albumID, targetPath, excludedTaskID)
	if err != nil {
		return nil, err
	}
	defer rows.Close()
	result := make(map[string]bool)
	for rows.Next() {
		var chapterID string
		var published bool
		if err = rows.Scan(&chapterID, &published); err != nil {
			return nil, err
		}
		result[chapterID] = published
	}
	return result, rows.Err()
}

// applyJMComicIncrementalPreview 先核对现有章节，再通过原执行端选章协议冻结真实差集。
func (a *App) applyJMComicIncrementalPreview(ctx context.Context, sourceID string, libraryID int64, request *collectioncontract.PreviewRequest, preview *collectioncontract.Preview, public *CollectionPreview, private *collectionPrivate) error {
	limits := a.collectionSettings().Values
	if !collectionValidJMComicMetadataWithLimits(preview.JMComic, *request, limits) {
		return collectionProblem(502, "执行端漫画章节目录无效")
	}
	targetPath, err := a.jmcomicIncrementalTargetPath(ctx, libraryID)
	if err != nil {
		return err
	}
	catalogue := preview.JMComic.Chapters
	ids := make([]string, 0, len(catalogue))
	for _, chapter := range catalogue {
		ids = append(ids, chapter.ID)
	}
	coverage, err := a.jmcomicIncrementalCoverage(ctx, sourceID, request.AlbumID, targetPath, "", ids)
	if err != nil {
		return err
	}
	info := &collectionJMComicIncremental{LibraryID: libraryID, ExcludedChapterIDs: []string{}}
	for _, id := range ids {
		if published, covered := coverage[id]; covered {
			info.ExcludedChapterIDs = append(info.ExcludedChapterIDs, id)
			if !published {
				info.PendingChapterIDs = append(info.PendingChapterIDs, id)
			}
		}
	}
	remaining := make([]string, 0, len(preview.JMComic.SelectedChapterIDs))
	for _, id := range preview.JMComic.SelectedChapterIDs {
		if _, covered := coverage[id]; !covered {
			remaining = append(remaining, id)
		}
	}
	info.NoNewChapters = len(remaining) == 0
	if !info.NoNewChapters && len(remaining) != len(preview.JMComic.SelectedChapterIDs) {
		// 仅第二次确有差集时重新绑定，期间来源章节发生变化须由用户重新预览。
		request.ChapterIDs = remaining
		var selected collectioncontract.Preview
		if _, err = a.collectionWorkerCall(ctx, http.MethodPost, "/v1/previews", *request, &selected); err != nil {
			return err
		}
		if !collectionValidJMComicMetadataWithLimits(selected.JMComic, *request, limits) || !slices.EqualFunc(catalogue, selected.JMComic.Chapters, func(left, right collectioncontract.JMComicChapter) bool {
			return left.ID == right.ID && left.PageCount == right.PageCount
		}) {
			return collectionProblem(409, "漫画章节目录已变化，请重新预览")
		}
		*preview = selected
	}
	if preview.Identity != frozenComicMetadataIdentity(preview.JMComic, len(request.ChapterIDs) != 0) {
		return collectionProblem(502, "执行端漫画章节身份与目录不一致")
	}
	public.JMComicIncremental, private.JMComicTargetPath = info, targetPath
	if len(info.ExcludedChapterIDs) > 0 {
		a.logger.InfoContext(ctx, "漫画增量预览已核对目标章节", "sourceId", sourceID, "albumId", request.AlbumID, "libraryId", libraryID, "skipped", len(info.ExcludedChapterIDs), "selected", len(remaining))
	}
	return nil
}

// validateJMComicIncrementalTask 在受理锁内重审目标及选章，防止旧预览覆盖已排队的新章节。
func (a *App) validateJMComicIncrementalTask(ctx context.Context, preview CollectionPreview, private collectionPrivate, libraryID int64) error {
	if preview.JMComic == nil || preview.JMComicIncremental.NoNewChapters || len(preview.JMComic.SelectedChapterIDs) == 0 {
		return collectionProblem(409, "当前选择没有需要下载的章节，请重新预览")
	}
	targetPath, err := a.jmcomicIncrementalTargetPath(ctx, libraryID)
	if err != nil {
		return err
	}
	if libraryID != preview.JMComicIncremental.LibraryID || !within(targetPath, private.JMComicTargetPath) || !within(private.JMComicTargetPath, targetPath) {
		return collectionProblem(409, "漫画入库目标已变化，请重新预览")
	}
	covered, err := a.jmcomicIncrementalCoverage(ctx, preview.SourceID, preview.JMComic.AlbumID, targetPath, "", preview.JMComic.SelectedChapterIDs)
	if err == nil && len(covered) != 0 {
		return collectionProblem(409, "所选漫画章节已有任务或已经入库，请重新预览")
	}
	return err
}

// validateJMComicRetryCoverage 维持原重试章节快照，避免与后来受理的同目标章节重叠执行。
func (a *App) validateJMComicRetryCoverage(ctx context.Context, task collectionTaskRecord) error {
	if task.Kind != "jmcomic" {
		return nil
	}
	chapters, err := a.comicTaskChapters(ctx, task)
	if err != nil || len(chapters) == 0 {
		return err
	}
	targetPath, err := a.jmcomicIncrementalTargetPath(ctx, task.LibraryID)
	if err != nil {
		return err
	}
	ids := make([]string, 0, len(chapters))
	for _, chapter := range chapters {
		ids = append(ids, chapter.ID)
	}
	covered, err := a.jmcomicIncrementalCoverage(ctx, task.SourceID, chapters[0].AlbumID, targetPath, task.ID, ids)
	if err == nil && len(covered) != 0 {
		return collectionProblem(409, "原任务部分章节已有其他任务或已经入库，请重新预览待下载章节")
	}
	return err
}
