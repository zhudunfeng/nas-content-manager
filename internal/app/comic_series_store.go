package app

import (
	"context"
	"database/sql"
	"errors"
	"fmt"
	"strings"
)

// comicSQLImage 限定与扫描器一致的直接光栅图片扩展名，不将说明文件计入目录版本。
func comicSQLImage(expression string) string {
	value := "lower(" + expression + ")"
	return "(substr(" + value + ",-4) IN('.jpg','.png','.gif') OR substr(" + value + ",-5) IN('.jpeg','.webp'))"
}

// comicPublishedItemCondition 在分页之前验证持久发布事实，目录漫画按直接图片合计版本匹配。
func (a *App) comicPublishedItemCondition() string {
	roots := []string{"SELECT local_root AS root FROM downloads WHERE local_root<>''", "SELECT local_root AS root FROM collection_tasks WHERE local_root<>'' AND kind<>'bt'", "SELECT root FROM uploads WHERE root<>''", "SELECT root FROM upload_targets WHERE root<>''"}
	for _, configured := range []string{a.config.Downloads.Root, a.config.Collection.ReadRoot, a.config.Uploads.Root} {
		if configured != "" {
			roots = append(roots, "SELECT '"+strings.ReplaceAll(configured, "'", "''")+"' AS root")
		}
	}
	itemPath, root := videoSQLPath("l.path||'/'||i.relative_path"), videoSQLPath("vr.root")
	collectionPath := videoSQLPath("ct.final_path||'/'||json_extract(cf.value,'$.path')")
	// 只匹配当前目录直接图片，父作品目录不能将其他章节清单一并借用。
	direct := `substr(` + collectionPath + `,1,length(` + itemPath + `)+1)=` + itemPath + `||'/' AND instr(substr(` + collectionPath + `,length(` + itemPath + `)+2),'/')=0`
	// 先限定可能拥有该目录的任务，再展开其页面清单，避免为每个漫画遍历所有历史页面。
	collectionOwner := comicSQLTaskContainsItem(itemPath, videoSQLPath("ct.final_path"))
	collection := `EXISTS(SELECT 1 FROM collection_tasks ct JOIN json_each(ct.files) cf WHERE ct.ready=1 AND ct.kind<>'bt' AND ct.content_type='comic' AND ct.library_id=i.library_id AND ` + collectionOwner + ` AND coalesce(json_extract(cf.value,'$.removed'),0)=0 AND json_extract(cf.value,'$.modTime')>0 AND ` + comicSQLImage("json_extract(cf.value,'$.path')") + ` AND ` + videoSQLPath("ct.local_root") + `=` + root + ` AND ` + direct + ` GROUP BY ct.id HAVING sum(json_extract(cf.value,'$.size'))=i.size AND max(json_extract(cf.value,'$.modTime'))=i.mod_time)`
	downloadPath := videoSQLPath("dt.final_path||'/'||df.relative_path")
	downloadDirect := `substr(` + downloadPath + `,1,length(` + itemPath + `)+1)=` + itemPath + `||'/' AND instr(substr(` + downloadPath + `,length(` + itemPath + `)+2),'/')=0`
	downloadOwner := comicSQLTaskContainsItem(itemPath, videoSQLPath("dt.final_path"))
	download := `EXISTS(SELECT 1 FROM downloads dt JOIN download_files df ON df.download_id=dt.id AND df.version=dt.manifest_version WHERE dt.ready=1 AND dt.content_type='comic' AND ` + downloadOwner + ` AND df.selected=1 AND NOT ` + removedDownloadFile("df") + ` AND df.mod_time>0 AND ` + comicSQLImage("df.relative_path") + ` AND ` + videoSQLPath("dt.local_root") + `=` + root + ` AND ` + downloadDirect + ` GROUP BY dt.id HAVING sum(df.size_bytes)=i.size AND max(df.mod_time)=i.mod_time)`
	directory := `NOT EXISTS(SELECT 1 FROM (` + strings.Join(roots, " UNION ") + `) vr WHERE (` + itemPath + `=` + root + ` OR substr(` + itemPath + `,1,length(` + root + `)+1)=` + root + `||'/') AND NOT (` + collection + ` OR ` + download + `))`
	return `((i.is_dir=0 AND (` + a.videoPublishedItemCondition() + `)) OR (i.is_dir=1 AND (` + directory + `)))`
}

// comicSQLTaskContainsItem 用完整路径边界预筛拥有目录的任务，不以同名前缀替代逐页发布校验。
func comicSQLTaskContainsItem(itemPath string, taskPath string) string {
	return "(" + itemPath + "=" + taskPath + " OR substr(" + itemPath + ",1,length(" + taskPath + ")+1)=" + taskPath + "||'/')"
}

// comicVisibleCTE 为所有列表、统计、版本与导航提供一致的实时授权集合，参数固定为账号、搜索、媒体库。
func (a *App) comicVisibleCTE() string {
	access := strings.ReplaceAll(libraryAccessCondition("i.library_id"), "?", "?1")
	return `WITH visible AS (
 SELECT i.id,i.library_id,i.title,i.added_at,i.updated_at,c.chapter_id,c.chapter_order,c.chapter_title,c.page_count,s.id AS series_id,s.title AS series_title,
 coalesce(p.updated_at,'') AS progress_at,p.position,p.total,
 CASE WHEN ?2='' OR i.title LIKE ?2 OR coalesce(s.title,'') LIKE ?2 OR coalesce(c.chapter_title,'') LIKE ?2 OR coalesce(u.tags,'[]') LIKE ?2 THEN 1 ELSE 0 END AS matched
 FROM items i JOIN libraries l ON l.id=i.library_id
 LEFT JOIN comic_chapter_items c ON c.item_id=i.id
 LEFT JOIN comic_series s ON s.id=c.series_id AND s.library_id=i.library_id
 LEFT JOIN progress p ON p.item_id=i.id AND p.user_id=?1
 LEFT JOIN user_items u ON u.item_id=i.id AND u.user_id=?1
 WHERE i.type='comic' AND i.missing=0 AND ` + activeRecycleItem("i") + ` AND ` + access + ` AND (?3=0 OR i.library_id=?3) AND ` + a.comicPublishedItemCondition() + `
), ranked AS (
 SELECT *,row_number() OVER(PARTITION BY coalesce(series_id,-id),coalesce(chapter_id,cast(id AS TEXT)) ORDER BY CASE WHEN progress_at<>'' THEN 0 ELSE 1 END,progress_at DESC,added_at,id) AS preference,
 count(*) OVER(PARTITION BY coalesce(series_id,-id),coalesce(chapter_id,cast(id AS TEXT))) AS version_count,
 max(matched) OVER(PARTITION BY coalesce(series_id,-id),coalesce(chapter_id,cast(id AS TEXT))) AS chapter_match
 FROM visible
), chapters AS (SELECT * FROM ranked WHERE preference=1),
 stats AS (SELECT series_id,count(*) AS chapter_count,sum(chapter_match) AS matching_count,max(added_at) AS latest_added,max(progress_at) AS latest_progress,
 min(CASE WHEN total>0 AND position>=total-1 THEN 1 ELSE 0 END) AS all_read
 FROM chapters WHERE series_id IS NOT NULL GROUP BY series_id)
 `
}

// comicSeriesSelect 共享单本和批量摘要的实际授权投影，避免页内逐部重新聚合全库。
func (a *App) comicSeriesSelect() string {
	return a.comicVisibleCTE() + `SELECT s.id,s.library_id,s.title,st.chapter_count,st.matching_count,st.latest_added,st.all_read,
 (SELECT id FROM chapters WHERE series_id=s.id ORDER BY chapter_order,chapter_id,id LIMIT 1),
 (SELECT id FROM visible WHERE series_id=s.id AND progress_at<>'' ORDER BY progress_at DESC,id LIMIT 1),
 coalesce((SELECT CASE WHEN EXISTS(SELECT 1 FROM visible cv WHERE cv.id=hp.item_id) THEN 0 ELSE 1 END FROM progress hp JOIN comic_chapter_items hc ON hc.item_id=hp.item_id JOIN items hi ON hi.id=hc.item_id WHERE hc.series_id=s.id AND hi.library_id=s.library_id AND hp.user_id=?1 ORDER BY hp.updated_at DESC,hp.item_id LIMIT 1),0)
 FROM comic_series s JOIN stats st ON st.series_id=s.id `
}

// scanComicSeriesSummary 统一读取摘要与当前账号继续阅读位置，保持同一本和批量响应字段一致。
func scanComicSeriesSummary(row rowScanner) (ComicSeriesSummary, error) {
	var value ComicSeriesSummary
	var resume sql.NullInt64
	err := row.Scan(&value.ID, &value.LibraryID, &value.Title, &value.ChapterCount, &value.MatchingChapterCount, &value.UpdatedAt, &value.AllRead, &value.FirstItemID, &resume, &value.ResumeUnavailable)
	if err != nil {
		return value, err
	}
	if resume.Valid && !value.ResumeUnavailable {
		value.ResumeItemID = &resume.Int64
	}
	value.CoverURL = fmt.Sprintf("/api/items/%d/cover", value.FirstItemID)
	return value, nil
}

// comicSeriesSummary 在SQL投影中选择当前账号阅读版本，不加载整部作品到内存。
func (a *App) comicSeriesSummary(ctx context.Context, userID int64, seriesID int64, pattern string) (ComicSeriesSummary, error) {
	return scanComicSeriesSummary(a.db.QueryRowContext(ctx, a.comicSeriesSelect()+" WHERE s.id=?4", userID, pattern, 0, seriesID))
}

// comicSeriesSummaries 只批量读取当前有界页面的作品摘要，每次请求实时校验而不跨请求缓存。
func (a *App) comicSeriesSummaries(ctx context.Context, userID int64, ids []int64, pattern string) (map[int64]ComicSeriesSummary, error) {
	result := make(map[int64]ComicSeriesSummary, len(ids))
	if len(ids) == 0 {
		return result, nil
	}
	if len(ids) > 96 {
		return nil, fmt.Errorf("漫集摘要批量超过分页限制")
	}
	placeholders := make([]string, 0, len(ids))
	args := []any{userID, pattern, 0}
	for _, id := range ids {
		placeholders = append(placeholders, fmt.Sprintf("?%d", len(args)+1))
		args = append(args, id)
	}
	rows, err := a.db.QueryContext(ctx, a.comicSeriesSelect()+" WHERE s.id IN ("+strings.Join(placeholders, ",")+")", args...)
	if err != nil {
		return nil, err
	}
	for rows.Next() {
		var summary ComicSeriesSummary
		summary, err = scanComicSeriesSummary(rows)
		if err != nil {
			break
		}
		result[summary.ID] = summary
	}
	if err = errors.Join(err, rows.Err(), rows.Close()); err != nil {
		return nil, err
	}
	return result, nil
}

// comicReadItem 继续通过原Item模型返回个人状态，并在SQL中重新检查漫集发布资格。
func (a *App) comicReadItem(ctx context.Context, userID int64, id int64) (Item, error) {
	return scanItem(a.db.QueryRowContext(ctx, itemSelect+` WHERE i.id=? AND i.type='comic' AND i.missing=0 AND `+activeRecycleItem("i")+` AND `+libraryAccessCondition("i.library_id")+` AND `+a.comicPublishedItemCondition(), userID, userID, id, userID))
}

// readComicChapterRows 先关闭单连接游标，再补齐有界章节页中的原Item。
func (a *App) readComicChapterRows(ctx context.Context, userID int64, query string, args ...any) ([]ComicChapter, error) {
	rows, err := a.db.QueryContext(ctx, query, args...)
	if err != nil {
		return nil, err
	}
	chapters := []ComicChapter{}
	for rows.Next() {
		var chapter ComicChapter
		if err = rows.Scan(&chapter.ChapterID, &chapter.ChapterOrder, &chapter.ChapterTitle, &chapter.PageCount, &chapter.VersionCount, &chapter.PreferredItemID); err != nil {
			break
		}
		chapters = append(chapters, chapter)
	}
	readErr, closeErr := rows.Err(), rows.Close()
	if err = errors.Join(err, readErr, closeErr); err != nil {
		return nil, err
	}
	for index := range chapters {
		chapters[index].Item, err = a.comicReadItem(ctx, userID, chapters[index].PreferredItemID)
		if err != nil {
			return nil, err
		}
	}
	return chapters, nil
}
