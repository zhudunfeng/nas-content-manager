package app

import (
	"context"
	"database/sql"
	"encoding/json"
	"errors"
	"strings"
)

// videoSeriesTargetCTEs 先限定获授权的目标剧集，并共享当前和历史发布根。
func (a *App) videoSeriesTargetCTEs(targetCondition string) string {
	return `WITH roots AS MATERIALIZED (` + a.normalizedPublicationRoots() + `), target AS MATERIALIZED (
 SELECT s.id,s.library_id,s.title,s.revision,s.updated_at,l.path AS library_path
 FROM video_series s JOIN libraries l ON l.id=s.library_id
 WHERE ` + targetCondition + `
 ) `
}

// videoEpisodeMemberCondition 保留同库、有效视频及实时回收边界。
func videoEpisodeMemberCondition() string {
	return "i.library_id=s.library_id AND i.type='video' AND i.missing=0 AND " + activeRecycleItem("i")
}

// videoVisibleEpisodesCTEs 从调用方指定的剧集集合展开可见分集，复用相交任务的发布清单。
func videoVisibleEpisodesCTEs(seriesSource string) string {
	path := videoSQLPath("s.library_path||'/'||i.relative_path")
	filePath := videoSQLPath("vc.final_path||'/'||json_extract(vf.value,'$.path')")
	collection := `EXISTS(SELECT 1 FROM collection_files cf WHERE cf.root=vr.root AND cf.path=i.path AND cf.size=i.size AND cf.mod_time=i.mod_time)`
	return `, candidates AS MATERIALIZED (
 SELECT s.id AS series_id,i.id,i.title,i.relative_path,i.size,i.mod_time,` + path + ` AS path,ve.season_number,ve.episode_number,ve.episode_title
 FROM ` + seriesSource + ` s CROSS JOIN video_episodes ve ON ve.series_id=s.id CROSS JOIN items i ON i.id=ve.item_id
 WHERE ` + videoEpisodeMemberCondition() + `
), collection_owners AS MATERIALIZED (
 SELECT vc.id FROM collection_tasks vc WHERE vc.kind<>'bt' AND vc.ready=1 AND EXISTS (
 SELECT 1 FROM candidates i WHERE ` + sqlPathContains("i.path", videoSQLPath("vc.final_path")) + `)
), collection_files AS MATERIALIZED (
 SELECT ` + videoSQLPath("vc.local_root") + ` AS root,` + filePath + ` AS path,
 json_extract(vf.value,'$.size') AS size,json_extract(vf.value,'$.modTime') AS mod_time
 FROM collection_owners o CROSS JOIN collection_tasks vc ON vc.id=o.id CROSS JOIN jsonb_each(vc.files) vf
 WHERE coalesce(json_extract(vf.value,'$.removed'),0)=0 AND json_extract(vf.value,'$.modTime')>0
), visible AS MATERIALIZED (
 SELECT i.series_id,i.id,i.title,i.relative_path,i.season_number,i.episode_number,i.episode_title FROM candidates i
 WHERE ` + filePublishedCondition("i.path", "vr.root", "roots", collection) + `
) `
}

// readVideoSeriesPage 使用同一只读快照生成季统计和分集页，只读取当前页完整原条目。
func (a *App) readVideoSeriesPage(ctx context.Context, userID int64, id int64, season int, keyword string, page int, size int) (VideoSeries, []VideoSeason, []Item, int64, error) {
	var series VideoSeries
	tx, err := a.db.BeginTx(ctx, &sql.TxOptions{ReadOnly: true})
	if err != nil {
		return series, nil, nil, 0, err
	}
	defer tx.Rollback()
	args := []any{id, userID}
	filters := []string{}
	if season >= 0 {
		filters = append(filters, "season_number=?")
		args = append(args, season)
	}
	if keyword != "" {
		condition, searchArgs := videoEpisodeSearchCondition(keyword)
		filters = append(filters, "("+condition+")")
		args = append(args, searchArgs...)
	}
	// 写入 SQL 的只有固定筛选结构，编号、搜索词和分页均使用绑定参数。
	query := a.videoSeriesTargetCTEs("s.id=? AND "+libraryAccessCondition("l.id")) + videoVisibleEpisodesCTEs("target")
	matched := "visible"
	if len(filters) > 0 {
		matched = "matched_episodes"
		query += ", matched_episodes AS MATERIALIZED (SELECT id,season_number,episode_number FROM visible WHERE " + strings.Join(filters, " AND ") + ")"
	}
	query += `, seasons AS MATERIALIZED (SELECT season_number,count(*) AS count FROM visible GROUP BY season_number),
 episode_page AS (SELECT id,season_number,episode_number FROM ` + matched + ` ORDER BY season_number,episode_number,id LIMIT ? OFFSET ?)
 SELECT s.id,s.library_id,s.title,s.revision,s.updated_at,(SELECT sum(count) FROM seasons),(SELECT count(*) FROM seasons),
 (SELECT id FROM visible ORDER BY season_number,episode_number,id LIMIT 1),
 (SELECT json_group_array(json_object('seasonNumber',season_number,'episodeCount',count) ORDER BY season_number) FROM seasons),
 (SELECT json_group_array(id ORDER BY season_number,episode_number,id) FROM episode_page),
 (SELECT count(*) FROM ` + matched + `) FROM target s WHERE EXISTS(SELECT 1 FROM seasons)`
	args = append(args, size, (page-1)*size)
	var seasonsJSON, idsJSON []byte
	var total int64
	series, err = scanVideoSeries(tx.QueryRowContext(ctx, query, args...), &seasonsJSON, &idsJSON, &total)
	if err != nil {
		return series, nil, nil, 0, err
	}
	var seasons []VideoSeason
	var ids []int64
	if err = errors.Join(json.Unmarshal(seasonsJSON, &seasons), json.Unmarshal(idsJSON, &ids)); err != nil {
		return series, nil, nil, 0, err
	}
	pageItems, err := readPageItemsByID(ctx, tx, userID, ids)
	if err != nil {
		return series, nil, nil, 0, err
	}
	items := make([]Item, 0, len(ids))
	for _, itemID := range ids {
		item, found := pageItems[itemID]
		if !found {
			return series, nil, nil, 0, sql.ErrNoRows
		}
		items = append(items, item)
	}
	if err = tx.Commit(); err != nil {
		return series, nil, nil, 0, err
	}
	return series, seasons, items, total, nil
}
