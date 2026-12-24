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
	itemPath := videoSQLPath("l.path||'/'||i.relative_path")
	collectionPath := videoSQLPath("ct.final_path||'/'||json_extract(cf.value,'$.path')")
	// 单条读取先限定拥有目录的任务，再核对该任务直属的页面。
	direct := `substr(` + collectionPath + `,1,length(` + itemPath + `)+1)=` + itemPath + `||'/' AND instr(substr(` + collectionPath + `,length(` + itemPath + `)+2),'/')=0`
	collection := `EXISTS(SELECT 1 FROM collection_tasks ct JOIN json_each(ct.files) cf WHERE ` + comicCollectionDirectoryTask + ` AND ct.library_id=i.library_id AND ` + comicSQLTaskContainsItem(itemPath, videoSQLPath("ct.final_path")) + ` AND ` + comicCollectionDirectoryPage() + ` AND ` + videoSQLPath("ct.local_root") + `=` + videoSQLPath("vr.root") + ` AND ` + direct + ` GROUP BY ct.id HAVING sum(json_extract(cf.value,'$.size'))=i.size AND max(json_extract(cf.value,'$.modTime'))=i.mod_time)`
	return a.comicPublishedItemConditionWithCollection(collection)
}

// comicCollectionDirectoryTask 限定已发布的非 BT 漫画任务。
const comicCollectionDirectoryTask = `ct.ready=1 AND ct.kind<>'bt' AND ct.content_type='comic'`

// comicCollectionDirectoryPage 统一单条和列表查询可计入目录版本的页面条件。
func comicCollectionDirectoryPage() string {
	return `coalesce(json_extract(cf.value,'$.removed'),0)=0 AND json_extract(cf.value,'$.modTime')>0 AND ` + comicSQLImage("json_extract(cf.value,'$.path')")
}

// comicPublishedItemConditionWithCollection 在单条和批量目录校验中共享受管根与其他发布来源门禁。
func (a *App) comicPublishedItemConditionWithCollection(collection string) string {
	roots := []string{"SELECT local_root AS root FROM downloads WHERE local_root<>''", "SELECT local_root AS root FROM collection_tasks WHERE local_root<>'' AND kind<>'bt'", "SELECT root FROM uploads WHERE root<>''", "SELECT root FROM upload_targets WHERE root<>''"}
	for _, configured := range []string{a.config.Downloads.Root, a.config.Collection.ReadRoot, a.config.Uploads.Root} {
		if configured != "" {
			roots = append(roots, "SELECT '"+strings.ReplaceAll(configured, "'", "''")+"' AS root")
		}
	}
	itemPath, root := videoSQLPath("l.path||'/'||i.relative_path"), videoSQLPath("vr.root")
	downloadPath := videoSQLPath("dt.final_path||'/'||df.relative_path")
	downloadDirect := `substr(` + downloadPath + `,1,length(` + itemPath + `)+1)=` + itemPath + `||'/' AND instr(substr(` + downloadPath + `,length(` + itemPath + `)+2),'/')=0`
	downloadOwner := comicSQLTaskContainsItem(itemPath, videoSQLPath("dt.final_path"))
	download := `EXISTS(SELECT 1 FROM downloads dt JOIN download_files df ON df.download_id=dt.id AND df.version=dt.manifest_version WHERE dt.ready=1 AND dt.content_type='comic' AND ` + downloadOwner + ` AND df.selected=1 AND NOT ` + removedDownloadFile("df") + ` AND df.mod_time>0 AND ` + comicSQLImage("df.relative_path") + ` AND ` + videoSQLPath("dt.local_root") + `=` + root + ` AND ` + downloadDirect + ` GROUP BY dt.id HAVING sum(df.size_bytes)=i.size AND max(df.mod_time)=i.mod_time)`
	// 本地上传的散图漫画也使用精确的直属图片清单；上传根中的未发布内容无法加入漫集。
	uploadFinal := "cu.root||'/complete/comic/'||cu.id"
	uploadPath := videoSQLPath(uploadFinal + "||'/'||uf.relative_path")
	uploadDirect := `substr(` + uploadPath + `,1,length(` + itemPath + `)+1)=` + itemPath + `||'/' AND instr(substr(` + uploadPath + `,length(` + itemPath + `)+2),'/')=0`
	uploadOwner := comicSQLTaskContainsItem(itemPath, videoSQLPath(uploadFinal))
	upload := `EXISTS(SELECT 1 FROM uploads cu JOIN upload_files uf ON uf.upload_id=cu.id WHERE cu.state='published' AND cu.content_type='comic' AND ` + uploadOwner + ` AND uf.mod_time>0 AND ` + comicSQLImage("uf.relative_path") + ` AND ` + videoSQLPath("cu.root") + `=` + root + ` AND ` + uploadDirect + ` GROUP BY cu.id HAVING sum(uf.size_bytes)=i.size AND max(uf.mod_time)=i.mod_time)`
	directory := `NOT EXISTS(SELECT 1 FROM (` + strings.Join(roots, " UNION ") + `) vr WHERE (` + itemPath + `=` + root + ` OR substr(` + itemPath + `,1,length(` + root + `)+1)=` + root + `||'/') AND NOT (` + collection + ` OR ` + download + ` OR ` + upload + `))`
	return `((i.is_dir=0 AND (` + a.videoPublishedItemCondition() + `)) OR (i.is_dir=1 AND (` + directory + `)))`
}

// comicCollectionDirectoryCTEs 从候选目录所属任务一次性计算每个直属图片目录的发布版本。
func comicCollectionDirectoryCTEs() string {
	path := videoSQLPath("ct.final_path||'/'||json_extract(cf.value,'$.path')")
	// 按规范路径的最后一个斜杠分组，保留逐任务语义，父目录不继承子目录的图片。
	fileName := `json_extract('['||replace(json_quote(path),'/', '","')||']','$[#-1]')`
	return `, comic_collection_owners AS MATERIALIZED (
 SELECT ct.id,ct.library_id,` + videoSQLPath("ct.local_root") + ` AS root,` + videoSQLPath("ct.final_path") + ` AS owner_path
 FROM collection_tasks ct WHERE ` + comicCollectionDirectoryTask + ` AND EXISTS (
 SELECT 1 FROM candidates d WHERE d.is_dir=1 AND d.library_id=ct.library_id AND ` + comicSQLTaskContainsItem("d.path", videoSQLPath("ct.final_path")) + `)
), comic_collection_pages AS (
 SELECT o.id,o.library_id,o.root,o.owner_path,` + path + ` AS path,json_extract(cf.value,'$.size') AS size,json_extract(cf.value,'$.modTime') AS mod_time
 FROM comic_collection_owners o JOIN collection_tasks ct ON ct.id=o.id CROSS JOIN json_each(ct.files) cf
 WHERE ` + comicCollectionDirectoryPage() + `
), comic_collection_versions AS MATERIALIZED (
 SELECT library_id,root,owner_path,substr(path,1,length(path)-length(` + fileName + `)-1) AS directory_path,sum(size) AS size,max(mod_time) AS mod_time
 FROM comic_collection_pages GROUP BY id,directory_path
) `
}

// comicSQLTaskContainsItem 用完整路径边界预筛拥有目录的任务，不以同名前缀替代逐页发布校验。
func comicSQLTaskContainsItem(itemPath string, taskPath string) string {
	return "(" + itemPath + "=" + taskPath + " OR substr(" + itemPath + ",1,length(" + taskPath + ")+1)=" + taskPath + "||'/')"
}

// comicVisibleCTE 为所有列表、统计、版本与导航提供一致的实时授权集合，参数固定为账号、搜索、媒体库。
func (a *App) comicVisibleCTE() string {
	return a.comicScopedVisibleCTE("")
}

// comicSeriesVisibleCTE 只投影指定漫集的候选条目，第四个参数固定为漫集编号。
func (a *App) comicSeriesVisibleCTE() string {
	return a.comicScopedVisibleCTE(" AND s.id=?4")
}

// comicScopedVisibleCTE 在本次查询内共享发布校验结果，避免按章节反复解析同一个任务清单。
func (a *App) comicScopedVisibleCTE(scope string) string {
	access := strings.ReplaceAll(libraryAccessCondition("i.library_id"), "?", "?1")
	path := videoSQLPath("l.path||'/'||i.relative_path")
	collection := `EXISTS(SELECT 1 FROM comic_collection_versions cv WHERE cv.library_id=i.library_id AND cv.root=` + videoSQLPath("vr.root") + ` AND cv.directory_path=d.path AND ` + comicSQLTaskContainsItem("d.path", "cv.owner_path") + ` AND cv.size=i.size AND cv.mod_time=i.mod_time)`
	return `WITH candidates AS MATERIALIZED (
 SELECT i.id,i.library_id,i.is_dir,` + path + ` AS path,c.chapter_id,c.chapter_order,c.chapter_title,c.page_count,s.id AS series_id,s.title AS series_title
 FROM items i JOIN libraries l ON l.id=i.library_id
 LEFT JOIN comic_chapter_items c ON c.item_id=i.id
 LEFT JOIN comic_series s ON s.id=c.series_id AND s.library_id=i.library_id
 WHERE i.type='comic' AND i.missing=0 AND ` + activeRecycleItem("i") + ` AND ` + access + ` AND (?3=0 OR i.library_id=?3)` + scope + `
) ` + comicCollectionDirectoryCTEs() + `, visible AS MATERIALIZED (
 SELECT i.id,i.title,i.added_at,d.chapter_id,d.chapter_order,d.chapter_title,d.page_count,d.series_id,
 coalesce(p.updated_at,'') AS progress_at,p.position,p.total,
 CASE WHEN ?2='' OR i.title LIKE ?2 OR coalesce(d.series_title,'') LIKE ?2 OR coalesce(d.chapter_title,'') LIKE ?2 OR coalesce(u.tags,'[]') LIKE ?2 THEN 1 ELSE 0 END AS matched
 FROM candidates d JOIN items i ON i.id=d.id JOIN libraries l ON l.id=i.library_id
 LEFT JOIN progress p ON p.item_id=i.id AND p.user_id=?1
 LEFT JOIN user_items u ON u.item_id=i.id AND u.user_id=?1
 WHERE ` + a.comicPublishedItemConditionWithCollection(collection) + `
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

// comicSeriesSummaryFields 在列表和目录中共享实时摘要，左连接的普通条目用空值占位。
const comicSeriesSummaryFields = `coalesce(s.id,0),coalesce(s.library_id,0),coalesce(s.title,''),coalesce(st.chapter_count,0),coalesce(st.matching_count,0),coalesce(st.latest_added,''),coalesce(st.all_read,0),
 coalesce((SELECT id FROM chapters WHERE series_id=s.id ORDER BY chapter_order,chapter_id,id LIMIT 1),0),
 (SELECT id FROM visible WHERE series_id=s.id AND progress_at<>'' ORDER BY progress_at DESC,id LIMIT 1),
 coalesce((SELECT CASE WHEN EXISTS(SELECT 1 FROM visible cv WHERE cv.id=hp.item_id) THEN 0 ELSE 1 END FROM progress hp JOIN comic_chapter_items hc ON hc.item_id=hp.item_id JOIN items hi ON hi.id=hc.item_id WHERE hc.series_id=s.id AND hi.library_id=s.library_id AND hp.user_id=?1 ORDER BY hp.updated_at DESC,hp.item_id LIMIT 1),0)`

// scanComicSeriesSummary 统一读取摘要与当前账号继续阅读位置，保持同一本和批量响应字段一致。
func scanComicSeriesSummary(row rowScanner, leading ...any) (ComicSeriesSummary, error) {
	var value ComicSeriesSummary
	var resume sql.NullInt64
	err := row.Scan(append(leading, &value.ID, &value.LibraryID, &value.Title, &value.ChapterCount, &value.MatchingChapterCount, &value.UpdatedAt, &value.AllRead, &value.FirstItemID, &resume, &value.ResumeUnavailable)...)
	if err != nil {
		return value, err
	}
	if resume.Valid && !value.ResumeUnavailable {
		value.ResumeItemID = &resume.Int64
	}
	if value.FirstItemID > 0 {
		value.CoverURL = fmt.Sprintf("/api/items/%d/cover", value.FirstItemID)
	}
	return value, nil
}

// comicPageItems 在同一只读快照批量读取已通过门禁的页内条目，保留个人状态。
func comicPageItems(ctx context.Context, reader recycleSchemaReader, userID int64, ids []int64) (map[int64]Item, error) {
	result := make(map[int64]Item, len(ids))
	if len(ids) == 0 {
		return result, nil
	}
	placeholders := make([]string, 0, len(ids))
	args := []any{userID, userID}
	for _, id := range ids {
		placeholders = append(placeholders, "?")
		args = append(args, id)
	}
	rows, err := reader.QueryContext(ctx, itemSelect+" WHERE i.id IN ("+strings.Join(placeholders, ",")+")", args...)
	if err != nil {
		return nil, err
	}
	for rows.Next() {
		var item Item
		item, err = scanItem(rows)
		if err != nil {
			break
		}
		result[item.ID] = item
	}
	if err = errors.Join(err, rows.Err(), rows.Close()); err != nil {
		return nil, err
	}
	return result, nil
}

// comicReadItem 继续通过原Item模型返回个人状态，并在SQL中重新检查漫集发布资格。
func (a *App) comicReadItem(ctx context.Context, userID int64, id int64) (Item, error) {
	return a.comicReadItemWith(ctx, a.db, userID, id)
}

// comicReadItemWith 在读取或写入事务中使用同一份原漫画可见条件。
func (a *App) comicReadItemWith(ctx context.Context, reader recycleSchemaReader, userID int64, id int64) (Item, error) {
	return scanItem(reader.QueryRowContext(ctx, itemSelect+` WHERE i.id=? AND i.type='comic' AND i.missing=0 AND `+activeRecycleItem("i")+` AND `+libraryAccessCondition("i.library_id")+` AND `+a.comicPublishedItemCondition(), userID, userID, id, userID))
}

// readComicSeriesPage 共用一次目标漫集的发布校验与章节聚合，再批量补齐当前页的原条目。
func (a *App) readComicSeriesPage(ctx context.Context, userID int64, id int64, pattern string, page int, size int) (ComicSeriesSummary, []ComicChapter, int64, error) {
	var series ComicSeriesSummary
	tx, err := a.db.BeginTx(ctx, &sql.TxOptions{ReadOnly: true})
	if err != nil {
		return series, nil, 0, err
	}
	defer tx.Rollback()
	// 匹配数和章节页来自同一投影，空页仍返回已授权的摘要和匹配总数。
	query := a.comicSeriesVisibleCTE() + `, summary AS MATERIALIZED (
 SELECT ` + comicSeriesSummaryFields + ` FROM comic_series s JOIN stats st ON st.series_id=s.id WHERE s.id=?4
 ), matched_chapters AS MATERIALIZED (SELECT * FROM chapters WHERE chapter_match=1), chapter_page AS (
 SELECT * FROM matched_chapters ORDER BY chapter_order,chapter_id,id LIMIT ?5 OFFSET ?6
 ) SELECT totals.total,coalesce(c.chapter_id,''),coalesce(c.chapter_order,0),coalesce(c.chapter_title,''),
 coalesce(c.page_count,0),coalesce(c.version_count,0),coalesce(c.id,0),summary.*
 FROM summary CROSS JOIN (SELECT count(*) AS total FROM matched_chapters) totals LEFT JOIN chapter_page c ON 1
 ORDER BY c.chapter_order,c.chapter_id,c.id`
	rows, err := tx.QueryContext(ctx, query, userID, pattern, 0, id, size, (page-1)*size)
	if err != nil {
		return series, nil, 0, err
	}
	var total int64
	chapters := []ComicChapter{}
	ids := []int64{}
	for rows.Next() {
		var chapter ComicChapter
		series, err = scanComicSeriesSummary(rows, &total, &chapter.ChapterID, &chapter.ChapterOrder, &chapter.ChapterTitle, &chapter.PageCount, &chapter.VersionCount, &chapter.PreferredItemID)
		if err != nil {
			break
		}
		if chapter.PreferredItemID > 0 {
			chapters = append(chapters, chapter)
			ids = append(ids, chapter.PreferredItemID)
		}
	}
	if err = errors.Join(err, rows.Err(), rows.Close()); err != nil {
		return series, nil, 0, err
	}
	if series.ID == 0 {
		return series, nil, 0, sql.ErrNoRows
	}
	items, err := comicPageItems(ctx, tx, userID, ids)
	if err != nil {
		return series, nil, 0, err
	}
	for index := range chapters {
		item, present := items[chapters[index].PreferredItemID]
		if !present {
			return series, nil, 0, sql.ErrNoRows
		}
		chapters[index].Item = item
	}
	if err = tx.Commit(); err != nil {
		return series, nil, 0, err
	}
	return series, chapters, total, nil
}
