package app

import (
	"context"
	"errors"
	"path/filepath"
)

// videoNeighborBatch 每个方向先取一小批原文件，遇到失效版本才继续读取。
const videoNeighborBatch = 12

// videoNeighborCandidate 保存经实时授权的原条目坐标及待核对的文件路径。
type videoNeighborCandidate struct {
	id      int64  // 同一季集坐标内按原条目编号递增。
	season  int    // 当前文件的季号。
	episode int    // 当前文件的集号。
	path    string // 媒体库内相对路径。
	library string // 媒体库原根目录。
}

// videoNeighborQuery 用现有剧集坐标索引寻找单方向下一批候选，保留同集多个文件。
func videoNeighborQuery(userID int64, seriesID int64, next bool, cursor videoNeighborCandidate) (string, []any) {
	operator, order := "<", "DESC"
	if next {
		operator, order = ">", "ASC"
	}
	coordinate := `(e.season_number,e.episode_number)`
	bound := coordinate + operator + `(?,?)`
	args := []any{seriesID, userID, cursor.season, cursor.episode}
	if cursor.id > 0 {
		// 已检查的那一集可能还有其他版本，继续按编号查完再越过该坐标。
		bound += " OR (" + coordinate + `=(?,?) AND e.item_id>?)`
		args = append(args, cursor.season, cursor.episode, cursor.id)
	}
	query := `SELECT e.item_id AS id,e.season_number AS season,e.episode_number AS episode,i.relative_path AS path,l.path AS library
 FROM video_episodes e JOIN video_series s ON s.id=e.series_id
 CROSS JOIN items i ON i.id=e.item_id AND i.library_id=s.library_id JOIN libraries l ON l.id=s.library_id
 WHERE e.series_id=? AND i.type='video' AND i.missing=0 AND ` + activeRecycleItem("i") + " AND " + libraryAccessCondition("l.id") +
		" AND (" + bound + ") ORDER BY e.season_number " + order + ",e.episode_number " + order + ",e.item_id LIMIT ?"
	return query, append(args, videoNeighborBatch)
}

// readVideoNeighborCandidates 先取有界候选并释放 SQLite 游标，再交给物理发布校验。
func (a *App) readVideoNeighborCandidates(ctx context.Context, query string, args []any) ([2][]videoNeighborCandidate, error) {
	var candidates [2][]videoNeighborCandidate
	rows, err := a.db.QueryContext(ctx, query, args...)
	if err != nil {
		return candidates, err
	}
	for rows.Next() {
		var direction int
		var candidate videoNeighborCandidate
		if err = rows.Scan(&direction, &candidate.id, &candidate.season, &candidate.episode, &candidate.path, &candidate.library); err != nil {
			break
		}
		candidates[direction] = append(candidates[direction], candidate)
	}
	return candidates, errors.Join(err, rows.Err(), rows.Close())
}

// videoSourceReady 通过受约束目录检查真实普通文件，跳过扫描尚未发现的缺失原件。
func (a *App) videoSourceReady(item Item, gate *downloadGate) (bool, error) {
	root, err := a.mediaSourceRoot(item, gate)
	if err != nil {
		var failure *publicationGateError
		if errors.As(err, &failure) {
			return false, err
		}
		return false, nil
	}
	defer root.Close()
	info, err := root.Stat(filepath.FromSlash(item.RelativePath))
	return err == nil && info.Mode().IsRegular(), nil
}

// videoNeighborItemIDs 共用一次首轮候选读取和一个请求门禁，保持前后方向独立的回退位置。
func (a *App) videoNeighborItemIDs(ctx context.Context, userID int64, episode VideoEpisode, gate *downloadGate) (*int64, *int64, error) {
	const orderedBatch = ` ORDER BY direction,CASE WHEN direction=0 THEN -season ELSE season END,CASE WHEN direction=0 THEN -episode ELSE episode END,id`
	cursor := videoNeighborCandidate{season: episode.SeasonNumber, episode: episode.EpisodeNumber}
	previousSQL, previousArgs := videoNeighborQuery(userID, episode.SeriesID, false, cursor)
	nextSQL, nextArgs := videoNeighborQuery(userID, episode.SeriesID, true, cursor)
	query := `SELECT * FROM (SELECT 0 AS direction,p.* FROM (` + previousSQL + `) p UNION ALL SELECT 1 AS direction,n.* FROM (` + nextSQL + `) n)` + orderedBatch
	batches, err := a.readVideoNeighborCandidates(ctx, query, append(previousArgs, nextArgs...))
	if err != nil {
		return nil, nil, err
	}
	var result [2]*int64
	for direction, candidates := range batches {
		for len(candidates) > 0 {
			for _, item := range candidates {
				if err := ctx.Err(); err != nil {
					return nil, nil, err
				}
				ready, err := a.videoSourceReady(Item{RelativePath: item.path, LibraryPath: item.library}, gate)
				if err != nil {
					return nil, nil, err
				}
				if ready {
					result[direction] = &item.id
					break
				}
			}
			if result[direction] != nil || len(candidates) < videoNeighborBatch {
				break
			}
			retrySQL, retryArgs := videoNeighborQuery(userID, episode.SeriesID, direction == 1, candidates[len(candidates)-1])
			batch, err := a.readVideoNeighborCandidates(ctx, `SELECT ? AS direction,n.* FROM (`+retrySQL+`) n`+orderedBatch, append([]any{direction}, retryArgs...))
			if err != nil {
				return nil, nil, err
			}
			candidates = batch[direction]
		}
	}
	return result[0], result[1], ctx.Err()
}
