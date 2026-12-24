package app

import (
	"context"
	"database/sql"
	"encoding/json"
	"errors"
	"fmt"
	"path"
	"path/filepath"

	"nas-content-manager/internal/collectioncontract"
)

// comicTaskChapter 是与接受任务一同冻结的目录映射，序号不充当原始章节身份。
type comicTaskChapter struct {
	ID      string // 上游章节编号。
	AlbumID string // 原作品编号。
	Order   int    // 全本目录中的一基序号。
	Prefix  string // 任务内固定数字目录。
	Title   string // 冻结的纯文本章节名。
	Pages   int    // 预期完整页面数。
}

// frozenComicMetadataIdentity 按原执行端的稳定序列化核对历史目录，防止同页数调序被错误绑定。
func frozenComicMetadataIdentity(metadata *collectioncontract.JMComicMetadata, explicitSelection bool) string {
	ids := []string{}
	chapters := []collectioncontract.JMComicChapter{}
	pages := 0
	for _, chapter := range metadata.Chapters {
		ids = append(ids, chapter.ID)
		pages += chapter.PageCount
		chapter.Title = ""
		chapters = append(chapters, chapter)
	}
	// 字段和顺序必须与jmcomicIdentity的旧全本身份一致；展示名称不参与身份。
	legacy := struct {
		AlbumID   string   `json:"albumId"`   // 原作品编号。
		Title     string   `json:"title"`     // 历史协议的空展示标题。
		PageCount int      `json:"pageCount"` // 完整目录页数，不能使用选章合计。
		Chapters  []string `json:"chapters"`  // 完整有序章节编号。
		Files     int      `json:"files"`     // 历史预览固定零文件。
	}{AlbumID: metadata.AlbumID, PageCount: pages, Chapters: ids}
	if !explicitSelection {
		return collectionDigest(collectionJSON(legacy))
	}
	return collectionDigest(collectionJSON(struct {
		Legacy    any                                 `json:"album"`              // 原全本身份对象。
		Chapters  []collectioncontract.JMComicChapter `json:"chapters"`           // 绑定各章完整页数。
		Selection []string                            `json:"selectedChapterIds"` // 原规范化选择顺序。
	}{legacy, chapters, metadata.SelectedChapterIDs}))
}

// frozenComicTaskChapters 只从原任务绑定的本地冻结预览恢复目录，不使用新上游目录猜测旧路径。
func (a *App) frozenComicTaskChapters(ctx context.Context, t collectionTaskRecord) ([]comicTaskChapter, error) {
	if t.Kind != "jmcomic" || t.ContentType != "comic" {
		return nil, nil
	}
	var plan collectionPlan
	if json.Unmarshal([]byte(t.Plan), &plan) != nil || plan.PrivateID == "" {
		return nil, nil
	}
	var body string
	err := a.db.QueryRowContext(ctx, "SELECT body FROM collection_previews WHERE private_ref=? AND source_id=? ORDER BY id LIMIT 1", plan.PrivateID, t.SourceID).Scan(&body)
	if errors.Is(err, sql.ErrNoRows) {
		return nil, nil
	}
	if err != nil {
		return nil, err
	}
	var preview CollectionPreview
	if json.Unmarshal([]byte(body), &preview) != nil || preview.Kind != "jmcomic" || preview.SourceID != t.SourceID || preview.JMComic == nil {
		return nil, nil
	}
	private, err := a.readCollectionPrivate(plan.PrivateID)
	if err != nil {
		return nil, nil
	}
	metadata := preview.JMComic
	if !collectioncontract.ValidJMComicAlbumID(metadata.AlbumID) || metadata.AlbumID != private.Request.AlbumID || len(metadata.Chapters) == 0 || len(metadata.Chapters) > 100000 {
		return nil, nil
	}
	selected := map[string]bool{}
	for _, id := range metadata.SelectedChapterIDs {
		if selected[id] {
			return nil, nil
		}
		selected[id] = true
	}
	if len(selected) == 0 {
		return nil, nil
	}
	if len(private.Request.ChapterIDs) > 0 {
		if len(private.Request.ChapterIDs) != len(selected) {
			return nil, nil
		}
		for _, id := range private.Request.ChapterIDs {
			if !selected[id] {
				return nil, nil
			}
		}
	} else if len(selected) != len(metadata.Chapters) {
		return nil, nil
	}
	chapters := []comicTaskChapter{}
	seen := map[string]bool{}
	pages := 0
	for index, chapter := range metadata.Chapters {
		if !collectioncontract.ValidJMComicAlbumID(chapter.ID) || seen[chapter.ID] || chapter.PageCount <= 0 {
			return nil, nil
		}
		seen[chapter.ID] = true
		if !selected[chapter.ID] {
			continue
		}
		pages += chapter.PageCount
		chapters = append(chapters, comicTaskChapter{ID: chapter.ID, AlbumID: metadata.AlbumID, Order: index + 1, Prefix: fmt.Sprintf("%05d", index+1), Title: collectionSafeMessage(chapter.Title), Pages: chapter.PageCount})
	}
	if len(chapters) != len(selected) || pages != metadata.PageCount {
		return nil, nil
	}
	for index, chapter := range chapters {
		if chapter.ID != metadata.SelectedChapterIDs[index] {
			return nil, nil
		}
	}
	// 引用存在还不足以证明目录属于原接受身份；历史修复必须拒绝同总页数的章节调序或替换。
	if frozenComicMetadataIdentity(metadata, len(private.Request.ChapterIDs) > 0) != private.Identity {
		return nil, nil
	}
	return chapters, nil
}

// saveComicTaskChapters 在原任务接受事务中保存不可变映射，避免已受理任务缺少章节事实。
func saveComicTaskChapters(ctx context.Context, tx *sql.Tx, taskID string, chapters []comicTaskChapter) error {
	for _, chapter := range chapters {
		if _, err := tx.ExecContext(ctx, `INSERT INTO comic_task_chapters(task_id,chapter_id,album_id,chapter_order,relative_prefix,chapter_title,page_count,mapping_version) VALUES(?,?,?,?,?,?,?,1) ON CONFLICT(task_id,chapter_id) DO NOTHING`, taskID, chapter.ID, chapter.AlbumID, chapter.Order, chapter.Prefix, chapter.Title, chapter.Pages); err != nil {
			return err
		}
	}
	return nil
}

// comicTaskChapters 先读取已冻结映射，旧任务缺失时尝试从本地原预览有界补齐。
func (a *App) comicTaskChapters(ctx context.Context, t collectionTaskRecord) ([]comicTaskChapter, error) {
	rows, err := a.db.QueryContext(ctx, "SELECT chapter_id,album_id,chapter_order,relative_prefix,chapter_title,page_count FROM comic_task_chapters WHERE task_id=? ORDER BY chapter_order", t.ID)
	if err != nil {
		return nil, err
	}
	chapters := []comicTaskChapter{}
	for rows.Next() {
		var chapter comicTaskChapter
		if err = rows.Scan(&chapter.ID, &chapter.AlbumID, &chapter.Order, &chapter.Prefix, &chapter.Title, &chapter.Pages); err != nil {
			break
		}
		chapters = append(chapters, chapter)
	}
	readErr, closeErr := rows.Err(), rows.Close()
	if err = errors.Join(err, readErr, closeErr); err != nil || len(chapters) > 0 {
		return chapters, err
	}
	chapters, err = a.frozenComicTaskChapters(ctx, t)
	if err != nil || len(chapters) == 0 {
		return chapters, err
	}
	tx, err := a.db.BeginTx(ctx, nil)
	if err != nil {
		return nil, err
	}
	defer tx.Rollback()
	if err = saveComicTaskChapters(ctx, tx, t.ID, chapters); err != nil {
		return nil, err
	}
	if err = tx.Commit(); err != nil {
		return nil, err
	}
	a.logger.Info("历史漫画冻结目录已恢复", "taskId", t.ID, "chapters", len(chapters))
	return chapters, nil
}

// syncCollectionComicChapters 仅关联已发布清单精确覆盖的稳定目录Item，保留所有个人状态和副本。
func (a *App) syncCollectionComicChapters(ctx context.Context, t collectionTaskRecord) error {
	if t.Kind != "jmcomic" || t.ContentType != "comic" || !t.Ready || t.LibraryID <= 0 || t.FinalPath != filepath.Join(t.LocalRoot, "complete", t.ID) {
		return nil
	}
	if collectionAcquiredTitle(t.Kind, t.ContentType, t.Title) == "" {
		a.logger.Warn("漫画漫集回填跳过，历史作品标题无效", "taskId", t.ID)
		return nil
	}
	chapters, err := a.comicTaskChapters(ctx, t)
	if err != nil {
		return err
	}
	if len(chapters) == 0 {
		a.logger.Warn("漫画漫集回填跳过，原冻结章节映射不可恢复", "taskId", t.ID)
		return nil
	}
	a.recycleMu.RLock()
	defer a.recycleMu.RUnlock()
	library, err := a.libraryByID(t.LibraryID)
	if err != nil || library.Type != "comic" || !within(library.Path, t.FinalPath) {
		return err
	}
	type aggregate struct {
		size    int64 // 清单直接图片总大小。
		modTime int64 // 最新图片修改时间。
		pages   int   // 实际有效图片页数。
	}
	groups := map[string]aggregate{}
	for _, file := range t.Files {
		if file.Removed || !isImage(file.Path) {
			continue
		}
		prefix := path.Dir(file.Path)
		value := groups[prefix]
		value.size += file.Size
		value.modTime = max(value.modTime, file.ModTime)
		value.pages++
		groups[prefix] = value
	}
	tx, err := a.db.BeginTx(ctx, nil)
	if err != nil {
		return err
	}
	defer tx.Rollback()
	var valid int
	if err = tx.QueryRowContext(ctx, "SELECT count(*) FROM collection_tasks WHERE id=? AND revision=? AND ready=1 AND library_id=?", t.ID, t.Revision, library.ID).Scan(&valid); err != nil || valid != 1 {
		return err
	}
	var seriesID int64
	changed := int64(0)
	for _, chapter := range chapters {
		value, present := groups[chapter.Prefix]
		if !present || value.pages != chapter.Pages || value.modTime <= 0 {
			continue
		}
		relative, relErr := filepath.Rel(library.Path, filepath.Join(t.FinalPath, filepath.FromSlash(chapter.Prefix)))
		if relErr != nil {
			return relErr
		}
		var itemID int64
		err = tx.QueryRowContext(ctx, "SELECT id FROM items WHERE library_id=? AND relative_path=? AND type='comic' AND is_dir=1 AND missing=0 AND size=? AND mod_time=? AND "+activeRecycleItem("items"), library.ID, filepath.ToSlash(relative), value.size, value.modTime).Scan(&itemID)
		if errors.Is(err, sql.ErrNoRows) {
			continue
		}
		if err != nil {
			return err
		}
		if seriesID == 0 {
			if _, err = tx.ExecContext(ctx, "INSERT INTO comic_series(library_id,provider,source_id,album_id,title,created_at,updated_at) VALUES(?,'jmcomic',?,?,?,?,?) ON CONFLICT(library_id,provider,source_id,album_id) DO NOTHING", library.ID, t.SourceID, chapter.AlbumID, t.Title, now(), now()); err != nil {
				return err
			}
			if err = tx.QueryRowContext(ctx, "SELECT id FROM comic_series WHERE library_id=? AND provider='jmcomic' AND source_id=? AND album_id=?", library.ID, t.SourceID, chapter.AlbumID).Scan(&seriesID); err != nil {
				return err
			}
		}
		// 同章先前建立的顺序优先；新章占用相同坐标时保留普通条目，不能擅自猜测插章顺序。
		order := chapter.Order
		var previous int
		err = tx.QueryRowContext(ctx, "SELECT chapter_order FROM comic_chapter_items WHERE series_id=? AND chapter_id=? ORDER BY item_id LIMIT 1", seriesID, chapter.ID).Scan(&previous)
		if err == nil {
			order = previous
		} else if !errors.Is(err, sql.ErrNoRows) {
			return err
		} else {
			var conflict int
			if err = tx.QueryRowContext(ctx, "SELECT count(*) FROM comic_chapter_items WHERE series_id=? AND chapter_order=? AND chapter_id<>? AND task_id IS NOT NULL", seriesID, order, chapter.ID).Scan(&conflict); err != nil {
				return err
			}
			if conflict > 0 {
				a.logger.Warn("漫画新增章节顺序冲突，保留原条目", "taskId", t.ID, "chapterId", chapter.ID)
				continue
			}
		}
		result, insertErr := tx.ExecContext(ctx, `INSERT INTO comic_chapter_items(item_id,series_id,chapter_id,chapter_order,chapter_title,page_count,task_id) VALUES(?,?,?,?,?,?,?) ON CONFLICT(item_id) DO NOTHING`, itemID, seriesID, chapter.ID, order, chapter.Title, chapter.Pages, t.ID)
		if insertErr != nil {
			return insertErr
		}
		count, countErr := result.RowsAffected()
		if countErr != nil {
			return countErr
		}
		changed += count
	}
	if changed > 0 {
		// 更新章节可以占用原手工章的序号；只后移手工章节，保持两组内的相对顺序。
		if _, err = tx.ExecContext(ctx, `WITH delta AS MATERIALIZED (
 SELECT coalesce(max(CASE WHEN task_id IS NOT NULL THEN chapter_order END)+1-min(CASE WHEN task_id IS NULL THEN chapter_order END),0) AS shift
 FROM comic_chapter_items WHERE series_id=?
) UPDATE comic_chapter_items SET chapter_order=chapter_order+(SELECT shift FROM delta)
 WHERE series_id=? AND task_id IS NULL AND (SELECT shift FROM delta)>0`, seriesID, seriesID); err != nil {
			return err
		}
		if _, err = tx.ExecContext(ctx, "UPDATE comic_series SET updated_at=? WHERE id=?", now(), seriesID); err != nil {
			return err
		}
	}
	if err = tx.Commit(); err != nil {
		return err
	}
	if changed > 0 {
		a.logger.Info("漫画章节已自动归入漫集", "taskId", t.ID, "seriesId", seriesID, "count", changed)
	}
	return nil
}
