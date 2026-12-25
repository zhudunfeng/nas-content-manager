package app

import (
	"context"
	"database/sql"
	"errors"
)

// readComicVersionPage 只校验所选章节，在同一快照中读取总数、页内版本和个人状态。
func (a *App) readComicVersionPage(ctx context.Context, userID int64, seriesID int64, chapterID string, page int, size int) ([]Item, int64, error) {
	tx, err := a.db.BeginTx(ctx, &sql.TxOptions{ReadOnly: true})
	if err != nil {
		return nil, 0, err
	}
	defer tx.Rollback()
	// 有可见版本但分页越界时仍须返回总数和空数组。
	query := a.comicScopedVisibleCTE(comicSeriesCandidates, " AND s.id=?4 AND c.chapter_id=?5") + `, version_page AS (
 SELECT id,preference FROM ranked ORDER BY preference LIMIT ?6 OFFSET ?7
 ) SELECT totals.total,coalesce(p.id,0) FROM (SELECT count(*) AS total FROM visible) totals
 LEFT JOIN version_page p ON 1 ORDER BY p.preference`
	rows, err := tx.QueryContext(ctx, query, userID, "", 0, seriesID, chapterID, size, (page-1)*size)
	if err != nil {
		return nil, 0, err
	}
	var total int64
	ids := make([]int64, 0, size)
	for rows.Next() {
		var id int64
		if err = rows.Scan(&total, &id); err != nil {
			break
		}
		if id > 0 {
			ids = append(ids, id)
		}
	}
	if err = errors.Join(err, rows.Err(), rows.Close()); err != nil {
		return nil, 0, err
	}
	if total == 0 {
		return nil, 0, sql.ErrNoRows
	}
	byID, err := readPageItemsByID(ctx, tx, userID, ids)
	if err != nil {
		return nil, 0, err
	}
	items := make([]Item, 0, len(ids))
	for _, id := range ids {
		item, ok := byID[id]
		if !ok {
			return nil, 0, sql.ErrNoRows
		}
		items = append(items, item)
	}
	if err := tx.Commit(); err != nil {
		return nil, 0, err
	}
	return items, total, nil
}

// comicNeighborBatchSize 限制每个方向一轮核验的原始版本数。
const comicNeighborBatchSize = 24

// comicNeighborSide 记录单方向已扫描的位置与已通过物理校验的结果。
type comicNeighborSide struct {
	offset int    // 下一轮在原始候选顺序中的偏移。
	id     *int64 // 最近的、可真实打开的原章节，边界处为空。
	done   bool   // 已找到目标或当前方向没有更多候选。
}

// comicNeighborRows 先按章序索引读取一小批候选，然后共用一次发布和媒体库授权投影。
func (a *App) comicNeighborRows(ctx context.Context, userID int64, libraryID int64, current ComicChapterContext, sides [2]comicNeighborSide) (*sql.Rows, error) {
	const candidates = `SELECT i.id,c.chapter_order,c.chapter_id,coalesce(p.updated_at,'') AS progress_at,i.added_at
 FROM comic_chapter_items c CROSS JOIN items i ON i.id=c.item_id
 LEFT JOIN progress p ON p.item_id=i.id AND p.user_id=?1
 WHERE c.series_id=?4 AND c.chapter_id<>?5 AND i.library_id=?3 AND i.type='comic' AND i.missing=0 AND `
	const source = `FROM neighbor_candidates n CROSS JOIN comic_chapter_items c ON c.item_id=n.id
 JOIN comic_series s ON s.id=c.series_id CROSS JOIN items i ON i.id=c.item_id AND i.library_id=s.library_id
 JOIN libraries l ON l.id=i.library_id`
	// 原始候选数独立于发布结果，用于判断是否继续读取；已完成的方向用零条查询。
	eligible := candidates + activeRecycleItem("i")
	query := `WITH previous_candidates AS MATERIALIZED (` + eligible + `
 AND (c.chapter_order,c.chapter_id)<(?6,?5) ORDER BY c.chapter_order DESC,c.chapter_id DESC,` + comicVersionOrder + ` LIMIT ?7 OFFSET ?8
 ), next_candidates AS MATERIALIZED (` + eligible + `
 AND (c.chapter_order,c.chapter_id)>(?6,?5) ORDER BY c.chapter_order,c.chapter_id,` + comicVersionOrder + ` LIMIT ?9 OFFSET ?10
 ), neighbor_candidates AS MATERIALIZED (
 SELECT *,0 AS direction FROM previous_candidates UNION ALL SELECT *,1 AS direction FROM next_candidates
 ), ` + a.comicVisibilityCTEs(source, "") + `
 SELECT n.direction,coalesce(v.id,0),coalesce(i.relative_path,''),coalesce(l.path,''),coalesce(i.is_dir,0)
 FROM neighbor_candidates n LEFT JOIN visible v ON v.id=n.id
 LEFT JOIN items i ON i.id=v.id LEFT JOIN libraries l ON l.id=i.library_id
 ORDER BY n.direction,
 CASE WHEN n.direction=0 THEN n.chapter_order END DESC,CASE WHEN n.direction=0 THEN n.chapter_id END DESC,
 CASE WHEN n.direction=1 THEN n.chapter_order END,CASE WHEN n.direction=1 THEN n.chapter_id END,
 CASE WHEN n.progress_at<>'' THEN 0 ELSE 1 END,n.progress_at DESC,n.added_at,n.id`
	limits := [2]int{comicNeighborBatchSize, comicNeighborBatchSize}
	for index, side := range sides {
		if side.done {
			limits[index] = 0
		}
	}
	return a.db.QueryContext(ctx, query, userID, "", libraryID, current.SeriesID, current.ChapterID, current.ChapterOrder, limits[0], sides[0].offset, limits[1], sides[1].offset)
}

// comicNeighbors 沿整部作品查找上下章，跳过失效副本并复用本次读取的物理门禁。
func (a *App) comicNeighbors(ctx context.Context, userID int64, libraryID int64, current ComicChapterContext, gate *downloadGate) (*int64, *int64, error) {
	var sides [2]comicNeighborSide
	for !sides[0].done || !sides[1].done {
		rows, err := a.comicNeighborRows(ctx, userID, libraryID, current, sides)
		if err != nil {
			return nil, nil, err
		}
		var counts [2]int
		var candidates [2][]Item
		for rows.Next() {
			var direction int
			var item Item
			if err = rows.Scan(&direction, &item.ID, &item.RelativePath, &item.LibraryPath, &item.IsDir); err != nil {
				break
			}
			counts[direction]++
			if item.ID > 0 {
				candidates[direction] = append(candidates[direction], item)
			}
		}
		if err = errors.Join(err, rows.Err(), rows.Close()); err != nil {
			return nil, nil, err
		}
		// 先释放唯一 SQLite 连接，再打开候选文件，门禁可按需读取清单。
		for index := range sides {
			side := &sides[index]
			if side.done {
				continue
			}
			for _, item := range candidates[index] {
				if err := ctx.Err(); err != nil {
					return nil, nil, err
				}
				file, openErr := a.openSourceWithGate(item, gate)
				if openErr == nil {
					_ = file.Close()
					side.id = &item.ID
					break
				}
				if errors.Is(openErr, context.Canceled) || errors.Is(openErr, context.DeadlineExceeded) {
					return nil, nil, openErr
				}
			}
			side.offset += counts[index]
			side.done = side.id != nil || counts[index] < comicNeighborBatchSize
		}
	}
	return sides[0].id, sides[1].id, ctx.Err()
}
