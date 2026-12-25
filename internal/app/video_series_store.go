package app

import (
	"context"
	"database/sql"
	"errors"
	"fmt"
	"math"
	"path/filepath"
	"runtime"
	"strconv"
	"strings"
)

// videoSQLPath 统一账本与索引的路径分隔符，Windows路径沿用发布门禁的不区分大小写语义。
func videoSQLPath(expression string) string {
	value := "rtrim(replace(" + expression + ",char(92),'/'),'/')"
	if runtime.GOOS == "windows" {
		return "lower(" + value + ")"
	}
	return value
}

// managedPublicationRoots 汇集当前和历史托管根，配置路径只作为转义后的 SQL 字面量。
func (a *App) managedPublicationRoots() string {
	roots := []string{"SELECT local_root AS root FROM downloads WHERE local_root<>''", "SELECT local_root AS root FROM collection_tasks WHERE local_root<>'' AND kind<>'bt'", "SELECT root FROM uploads WHERE root<>''", "SELECT root FROM upload_targets WHERE root<>''"}
	for _, root := range []string{a.config.Downloads.Root, a.config.Collection.ReadRoot, a.config.Uploads.Root} {
		if root != "" {
			// 配置路径只作为转义后的SQL文字量；不能拼接未转义路径或引入分页参数顺序差异。
			roots = append(roots, "SELECT '"+strings.ReplaceAll(root, "'", "''")+"' AS root")
		}
	}
	return strings.Join(roots, " UNION ")
}

// normalizedPublicationRoots 对当前和历史托管根统一分隔符和大小写后去重。
func (a *App) normalizedPublicationRoots() string {
	return "SELECT DISTINCT " + videoSQLPath("root") + " AS root FROM (" + a.managedPublicationRoots() + ")"
}

// sqlPathContains 按完整路径边界预筛父目录或根，避免同名前缀串入结果。
func sqlPathContains(path string, parent string) string {
	return "(" + path + "=" + parent + " OR substr(" + path + ",1,length(" + parent + ")+1)=" + parent + "||'/')"
}

// videoPublishedItemCondition 在分页前精确过滤持久发布事实，不持有游标调用需要再次查库的物理门禁。
func (a *App) videoPublishedItemCondition() string {
	path, root := videoSQLPath("l.path||'/'||i.relative_path"), videoSQLPath("vr.root")
	collection := `EXISTS(SELECT 1 FROM collection_tasks vc JOIN json_each(vc.files) vf WHERE vc.kind<>'bt' AND vc.ready=1 AND coalesce(json_extract(vf.value,'$.removed'),0)=0 AND json_extract(vf.value,'$.modTime')>0 AND json_extract(vf.value,'$.size')=i.size AND json_extract(vf.value,'$.modTime')=i.mod_time AND ` + videoSQLPath("vc.local_root") + `=` + root + ` AND ` + videoSQLPath("vc.final_path||'/'||json_extract(vf.value,'$.path')") + `=` + path + `)`
	return filePublishedCondition(path, root, "("+a.managedPublicationRoots()+")", collection)
}

// filePublishedCondition 以相同的尺寸、时间及根路径规则校验单个媒体文件，允许调用方复用采集清单投影。
func filePublishedCondition(path string, root string, roots string, collection string) string {
	download := `EXISTS(SELECT 1 FROM downloads vd JOIN download_files vf ON vf.download_id=vd.id AND vf.version=vd.manifest_version WHERE vd.ready=1 AND vf.selected=1 AND NOT ` + removedDownloadFile("vf") + ` AND vf.mod_time>0 AND vf.size_bytes=i.size AND vf.mod_time=i.mod_time AND ` + videoSQLPath("vd.local_root") + `=` + root + ` AND ` + videoSQLPath("vd.final_path||'/'||vf.relative_path") + `=` + path + `)`
	upload := `EXISTS(SELECT 1 FROM uploads vu JOIN upload_files vf ON vf.upload_id=vu.id WHERE vu.state='published' AND vf.mod_time>0 AND vf.size_bytes=i.size AND vf.mod_time=i.mod_time AND ` + videoSQLPath("vu.root") + `=` + root + ` AND ` + videoSQLPath("vu.root||'/complete/'||vu.content_type||'/'||vu.id||'/'||vf.relative_path") + `=` + path + `)`
	// 同一受管根可以包含多个任务；必须匹配其中一个精确发布文件，不能被无关任务错误拒绝。
	return `NOT EXISTS(SELECT 1 FROM ` + roots + ` vr WHERE ` + sqlPathContains(path, root) + ` AND NOT (` + download + ` OR ` + upload + ` OR ` + collection + `))`
}

// videoVisibleMembers 返回同库有效分集SQL，计数、封面和列表共用缺失、回收及持久发布边界。
func (a *App) videoVisibleMembers() string {
	return " FROM video_episodes ev JOIN items i ON i.id=ev.item_id WHERE ev.series_id=s.id AND i.library_id=s.library_id AND i.type='video' AND i.missing=0 AND " + activeRecycleItem("i") + " AND " + a.videoPublishedItemCondition()
}

// videoEpisodeSearchCondition 生成分集搜索条件，始终由调用方叠加到已授权的分集集合。
func videoEpisodeSearchCondition(keyword string) (string, []any) {
	coordinate := keyword
	if strings.HasPrefix(coordinate, "第") || strings.HasPrefix(coordinate, "特别篇") {
		// 支持粘贴界面中文坐标，特别篇是第0季；保留原词用于标题检索。
		coordinate = strings.ReplaceAll(strings.Join(strings.Fields(coordinate), ""), "·", "")
		if episode, ok := strings.CutPrefix(coordinate, "特别篇第"); ok {
			coordinate = "第0季第" + episode
		}
	}
	if match := videoEpisodeMarker.FindStringSubmatch(coordinate); len(match) != 0 && match[0] == coordinate {
		for i := 1; i < len(match); i += 2 {
			if match[i] == "" {
				continue
			}
			season, validSeason := parseVideoOrdinal(match[i])
			episode, validEpisode := parseVideoOrdinal(match[i+1])
			if validSeason && validEpisode && season <= maxVideoSeason && episode >= 1 && episode <= maxVideoEpisode {
				return "season_number=? AND episode_number=?", []any{season, episode}
			}
		}
	}
	if match := videoSeasonDirectory.FindStringSubmatch(coordinate); len(match) != 0 {
		if season, ok := parseVideoOrdinal(match[1] + match[2]); ok && season <= maxVideoSeason {
			return "season_number=?", []any{season}
		}
	}
	if match := videoSingleEpisodeMarker.FindStringSubmatch(coordinate); len(match) != 0 && match[0] == coordinate {
		if episode, ok := parseVideoOrdinal(match[1] + match[2]); ok && episode >= 1 && episode <= maxVideoEpisode {
			return "episode_number=?", []any{episode}
		}
	}
	// 扫描路径使用正斜杠，先转义成 JSON 字符串，再按路径段取末尾文件名；父目录不参与检索。
	const fileName = `json_extract('[' || replace(json_quote(relative_path), '/', '","') || ']', '$[#-1]')`
	// instr 按字面子串匹配，百分号和下划线不会变成通配符。
	condition := `instr(lower(episode_title),lower(?))>0 OR instr(lower(title),lower(?))>0 OR instr(lower(` + fileName + `),lower(?))>0`
	args := []any{keyword, keyword, keyword}
	// 单搜特别篇时既保留字面文字命中，也找到没有同名标题的第0季视频。
	if keyword == "特别篇" {
		condition += " OR season_number=0"
	}
	if episode, err := strconv.Atoi(keyword); err == nil && episode >= 1 && episode <= maxVideoEpisode {
		condition += " OR episode_number=?"
		args = append(args, episode)
	}
	return condition, args
}

// videoSeriesSelect 在一次查询内投影剧集统计和封面，不在占用单连接游标时再查询分集。
func (a *App) videoSeriesSelect() string {
	visible := a.videoVisibleMembers()
	return `SELECT s.id,s.library_id,s.title,s.revision,s.updated_at,(SELECT count(*)` + visible + `),(SELECT count(DISTINCT ev.season_number)` + visible + `),coalesce((SELECT i.id` + visible + ` ORDER BY ev.season_number,ev.episode_number,i.id LIMIT 1),0) FROM video_series s JOIN libraries l ON l.id=s.library_id`
}

// scanVideoSeries 读取公开剧集摘要，封面仍经过原始媒体鉴权。
func scanVideoSeries(row rowScanner, trailing ...any) (VideoSeries, error) {
	var series VideoSeries
	var coverID int64
	fields := []any{&series.ID, &series.LibraryID, &series.Title, &series.Revision, &series.UpdatedAt, &series.EpisodeCount, &series.SeasonCount, &coverID}
	err := row.Scan(append(fields, trailing...)...)
	if err == nil && coverID > 0 {
		series.CoverURL = fmt.Sprintf("/api/items/%d/cover", coverID)
	}
	return series, err
}

// readVideoSeries 只返回当前账号实时可见且至少有一个有效分集的剧集。
func (a *App) readVideoSeries(ctx context.Context, reader recycleSchemaReader, userID int64, id int64) (VideoSeries, error) {
	return scanVideoSeries(reader.QueryRowContext(ctx, a.videoSeriesSelect()+" WHERE s.id=? AND "+libraryAccessCondition("l.id")+" AND EXISTS(SELECT 1"+a.videoVisibleMembers()+")", id, userID))
}

// ensureVideoSeries 在已持有的短事务中创建或复用同库规范名称，不覆盖管理员已确认的名称。
func ensureVideoSeries(ctx context.Context, tx *sql.Tx, libraryID int64, title string) (int64, error) {
	key := strings.ToLower(title)
	if _, err := tx.ExecContext(ctx, "INSERT INTO video_series(library_id,title,normalized_title,created_at,updated_at) VALUES(?,?,?,?,?) ON CONFLICT(library_id,normalized_title) DO NOTHING", libraryID, title, key, now(), now()); err != nil {
		return 0, err
	}
	var id int64
	err := tx.QueryRowContext(ctx, "SELECT id FROM video_series WHERE library_id=? AND normalized_title=?", libraryID, key).Scan(&id)
	return id, err
}

// videoDownloadBinding 仅从已发布且绑定当前库的下载任务读取冻结意图，不将UUID目录自行视为可信归属。
func (a *App) videoDownloadBinding(ctx context.Context, libraryID int64, relative string) (*DownloadSeries, error) {
	id := strings.SplitN(relative, "/", 2)[0]
	if !validDownloadUUID(id) {
		return nil, nil
	}
	var binding DownloadSeries
	err := a.db.QueryRowContext(ctx, "SELECT s.title,s.season_number FROM video_download_series s JOIN downloads d ON d.id=s.download_id WHERE d.id=? AND d.target_library_id=? AND d.ready=1 AND d.content_type='video'", id, libraryID).Scan(&binding.Title, &binding.SeasonNumber)
	if errors.Is(err, sql.ErrNoRows) {
		return nil, nil
	}
	if err != nil {
		return nil, err
	}
	return &binding, nil
}

// syncIndexedVideoEpisode 将确定命名关联到稳定item，人工纠错和人工排除始终优先于重新扫描。
func (a *App) syncIndexedVideoEpisode(ctx context.Context, libraryID int64, itemID int64, relative string, sourceTitle string) error {
	binding, err := a.videoDownloadBinding(ctx, libraryID, relative)
	if err != nil {
		return err
	}
	parsed, found := identifyVideoEpisode(relative, sourceTitle, binding)
	tx, err := a.db.BeginTx(ctx, nil)
	if err != nil {
		return err
	}
	defer tx.Rollback()
	var source string
	err = tx.QueryRowContext(ctx, "SELECT metadata_source FROM video_episodes WHERE item_id=?", itemID).Scan(&source)
	if err != nil && !errors.Is(err, sql.ErrNoRows) {
		return err
	}
	if source == "manual" {
		return nil
	}
	// 重新核对原条目，避免回收/删除或库变化之后仍写入旧识别结果。
	var currentLibrary int64
	err = tx.QueryRowContext(ctx, "SELECT library_id FROM items WHERE id=? AND type='video' AND relative_path=? AND missing=0 AND "+activeRecycleItem("items"), itemID, relative).Scan(&currentLibrary)
	if errors.Is(err, sql.ErrNoRows) {
		return nil
	}
	if err != nil {
		return err
	}
	if currentLibrary != libraryID {
		return nil
	}
	if !found {
		if _, err = tx.ExecContext(ctx, "DELETE FROM video_episodes WHERE item_id=? AND metadata_source='auto'", itemID); err != nil {
			return err
		}
		return tx.Commit()
	}
	seriesID, err := ensureVideoSeries(ctx, tx, libraryID, parsed.Title)
	if err != nil {
		return err
	}
	result, err := tx.ExecContext(ctx, `INSERT INTO video_episodes(item_id,series_id,season_number,episode_number,episode_title,metadata_source) VALUES(?,?,?,?,'','auto') ON CONFLICT(item_id) DO UPDATE SET series_id=excluded.series_id,season_number=excluded.season_number,episode_number=excluded.episode_number,episode_title='',metadata_source='auto' WHERE video_episodes.metadata_source='auto' AND (video_episodes.series_id<>excluded.series_id OR video_episodes.season_number<>excluded.season_number OR video_episodes.episode_number<>excluded.episode_number)`, itemID, seriesID, parsed.Season, parsed.Episode)
	if err != nil {
		return err
	}
	changed, err := result.RowsAffected()
	if err != nil {
		return err
	}
	if changed > 0 {
		if _, err = tx.ExecContext(ctx, "UPDATE video_series SET updated_at=? WHERE id=?", now(), seriesID); err != nil {
			return err
		}
	}
	if err = tx.Commit(); err != nil {
		return err
	}
	if changed > 0 {
		a.logger.Info("视频分集已自动关联", "itemId", itemID, "seriesId", seriesID, "seasonNumber", parsed.Season, "episodeNumber", parsed.Episode)
	}
	return nil
}

// startVideoSeriesBackfill 分页补齐历史视频索引的分集元数据，关闭游标后才逐项写入且不读取媒体正文。
func (a *App) startVideoSeriesBackfill() {
	a.wg.Add(1)
	go func() {
		defer a.wg.Done()
		var after int64
		for a.ctx.Err() == nil {
			rows, err := a.db.QueryContext(a.ctx, "SELECT i.id,i.library_id,i.relative_path,i.title,l.path FROM items i JOIN libraries l ON l.id=i.library_id LEFT JOIN video_episodes e ON e.item_id=i.id WHERE i.id>? AND i.type='video' AND i.missing=0 AND e.item_id IS NULL AND "+activeRecycleItem("i")+" ORDER BY i.id LIMIT 100", after)
			if err != nil {
				a.logger.Warn("历史视频分集回填暂未完成")
				return
			}
			items := []Item{}
			for rows.Next() {
				var item Item
				if err = rows.Scan(&item.ID, &item.LibraryID, &item.RelativePath, &item.Title, &item.LibraryPath); err != nil {
					break
				}
				items = append(items, item)
			}
			readErr, closeErr := rows.Err(), rows.Close()
			if errors.Join(err, readErr, closeErr) != nil {
				a.logger.Warn("历史视频分集读取中断")
				return
			}
			for _, item := range items {
				after = item.ID
				// 历史已冻结或尚未发布文件不能由回填间接获得新的可见归组。
				if a.checkDownloadPath(filepath.Join(item.LibraryPath, filepath.FromSlash(item.RelativePath)), false) != nil {
					continue
				}
				if err = a.syncIndexedVideoEpisode(a.ctx, item.LibraryID, item.ID, item.RelativePath, item.Title); err != nil {
					if a.ctx.Err() == nil {
						a.logger.Warn("历史视频分集回填失败", "itemId", item.ID)
					}
					return
				}
			}
			if len(items) < 100 {
				return
			}
		}
	}()
}

// videoNeighborItemID 按不同季集坐标分页找相邻可播放条目，跳过被冻结版本且不受当前前端页限制。
func (a *App) videoNeighborItemID(ctx context.Context, userID int64, episode VideoEpisode, next bool, gate *downloadGate) (*int64, error) {
	operator, order := ">", "ASC"
	if !next {
		operator, order = "<", "DESC"
	}
	statement := `SELECT i.id,e.season_number,e.episode_number,i.relative_path,l.path FROM video_episodes e JOIN items i ON i.id=e.item_id JOIN video_series s ON s.id=e.series_id JOIN libraries l ON l.id=i.library_id WHERE e.series_id=? AND i.library_id=s.library_id AND i.type='video' AND i.missing=0 AND ` + activeRecycleItem("i") + " AND " + libraryAccessCondition("i.library_id") + " AND (e.season_number " + operator + " ? OR (e.season_number=? AND e.episode_number " + operator + " ?) OR (e.season_number=? AND e.episode_number=? AND i.id>?)) ORDER BY e.season_number " + order + ",e.episode_number " + order + ",i.id ASC LIMIT 100"
	season, number, afterID := episode.SeasonNumber, episode.EpisodeNumber, int64(math.MaxInt64)
	for ctx.Err() == nil {
		rows, err := a.db.QueryContext(ctx, statement, episode.SeriesID, userID, season, season, number, season, number, afterID)
		if err != nil {
			return nil, err
		}
		candidates := []Item{}
		for rows.Next() {
			var item Item
			item.Episode = &VideoEpisode{}
			if err = rows.Scan(&item.ID, &item.Episode.SeasonNumber, &item.Episode.EpisodeNumber, &item.RelativePath, &item.LibraryPath); err != nil {
				break
			}
			candidates = append(candidates, item)
		}
		readErr, closeErr := rows.Err(), rows.Close()
		if err = errors.Join(err, readErr, closeErr); err != nil {
			return nil, err
		}
		// 先释放单连接游标，再按统一发布门禁确认候选；冻结版本不阻断同坐标的其他有效版本。
		for _, item := range candidates {
			allowed, gateErr := gate.allow(filepath.Join(item.LibraryPath, filepath.FromSlash(item.RelativePath)), false)
			if gateErr != nil {
				return nil, gateErr
			}
			if allowed {
				return &item.ID, nil
			}
			season, number, afterID = item.Episode.SeasonNumber, item.Episode.EpisodeNumber, item.ID
		}
		if len(candidates) < 100 {
			return nil, nil
		}
	}
	return nil, ctx.Err()
}
