package app

import (
	"context"
	"errors"
)

// videoSeriesListQuery 生成列表、总数和当前页分集摘要共享的查询。
func (a *App) videoSeriesListQuery(condition string) string {
	// 与受管根互不相交的库只查找是否存在有效分集，并在确定页码后读取该页成员。
	// 固定从剧集到分集、再到条目主键的连接顺序，避免为每部剧集遍历整个库的条目。
	libraryPath := videoSQLPath("s.library_path")
	return a.videoSeriesTargetCTEs(condition) + `, classified AS MATERIALIZED (
 SELECT s.*,EXISTS(SELECT 1 FROM roots vr WHERE ` + sqlPathContains(libraryPath, "vr.root") + ` OR ` + sqlPathContains("vr.root", libraryPath) + `) AS managed
 FROM target s
), managed_series AS (SELECT * FROM classified WHERE managed)` + videoVisibleEpisodesCTEs("managed_series") + `,
 visible_series AS MATERIALIZED (
 SELECT DISTINCT series_id FROM visible
 UNION ALL
 SELECT s.id FROM classified s WHERE NOT s.managed AND EXISTS (
 SELECT 1 FROM video_episodes ve CROSS JOIN items i ON i.id=ve.item_id WHERE ve.series_id=s.id AND ` + videoEpisodeMemberCondition() + `)
), series_page AS MATERIALIZED (
 SELECT s.id,s.library_id,s.title,s.revision,s.updated_at,s.managed FROM classified s JOIN visible_series v ON v.series_id=s.id
 ORDER BY s.updated_at DESC,s.id DESC LIMIT ? OFFSET ?
), page_items AS (
 SELECT v.series_id,v.id,v.season_number,v.episode_number FROM visible v JOIN series_page p ON p.id=v.series_id
 UNION ALL
 SELECT s.id,i.id,ve.season_number,ve.episode_number FROM series_page s CROSS JOIN video_episodes ve ON ve.series_id=s.id CROSS JOIN items i ON i.id=ve.item_id
 WHERE NOT s.managed AND ` + videoEpisodeMemberCondition() + `
), page_members AS (
 SELECT series_id,season_number,id,row_number() OVER(PARTITION BY series_id ORDER BY season_number,episode_number,id) AS cover_rank
 FROM page_items
), page_summaries AS (
 SELECT series_id,count(*) AS episodes,count(DISTINCT season_number) AS seasons,max(CASE WHEN cover_rank=1 THEN id END) AS cover_id
 FROM page_members GROUP BY series_id
), total AS (SELECT count(*) AS count FROM visible_series)
 SELECT coalesce(p.id,0),coalesce(p.library_id,0),coalesce(p.title,''),coalesce(p.revision,0),coalesce(p.updated_at,''),
 coalesce(s.episodes,0),coalesce(s.seasons,0),coalesce(s.cover_id,0),t.count,p.id IS NOT NULL
 FROM total t LEFT JOIN series_page p ON true LEFT JOIN page_summaries s ON s.series_id=p.id
 ORDER BY p.updated_at DESC,p.id DESC`
}

// readVideoSeriesList 在同一查询中读取剧集总数、当前页及该页的分集统计和封面。
func (a *App) readVideoSeriesList(ctx context.Context, userID int64, libraryID int64, search string, page int, size int) ([]VideoSeries, int64, error) {
	condition := libraryAccessCondition("l.id")
	args := []any{userID}
	if libraryID != 0 {
		condition += " AND s.library_id=?"
		args = append(args, libraryID)
	}
	if search != "" {
		condition += " AND s.title LIKE ?"
		args = append(args, "%"+search+"%")
	}
	args = append(args, size, (page-1)*size)
	rows, err := a.db.QueryContext(ctx, a.videoSeriesListQuery(condition), args...)
	if err != nil {
		return nil, 0, err
	}
	series := []VideoSeries{}
	var total int64
	for rows.Next() {
		var found bool
		var value VideoSeries
		value, err = scanVideoSeries(rows, &total, &found)
		if err != nil {
			break
		}
		// 以总数为锚的左连接在空页也返回总数，跳过其中的空摘要。
		if found {
			series = append(series, value)
		}
	}
	if err = errors.Join(err, rows.Err(), rows.Close()); err != nil {
		return nil, 0, err
	}
	return series, total, nil
}
