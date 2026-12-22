package app

import (
	"database/sql"
	"errors"
	"math"
	"net/http"
	"net/url"
	"path/filepath"
	"strconv"
	"strings"
	"time"
	"unicode/utf8"
)

// videoEpisodeInput 是管理员修改分集归属的完整资料，不改变原文件与个人观看进度。
type videoEpisodeInput struct {
	SeriesTitle   string `json:"seriesTitle"`   // 同库剧集名称，1至160字。
	SeasonNumber  int    `json:"seasonNumber"`  // 季号0至999。
	EpisodeNumber int    `json:"episodeNumber"` // 集号1至9999。
	EpisodeTitle  string `json:"episodeTitle"`  // 可选补充标题，最多240字。
}

// videoSeriesRoutes 注册剧集消费与管理接口，管理写入继续使用默认管理员准入。
func (a *App) videoSeriesRoutes(mux *http.ServeMux) {
	mux.HandleFunc("GET /api/video-series", a.auth(a.listVideoSeries))
	mux.HandleFunc("GET /api/video-series/{id}", a.auth(a.getVideoSeries))
	mux.HandleFunc("PATCH /api/video-series/{id}", a.auth(a.renameVideoSeries))
	mux.HandleFunc("GET /api/items/{id}/episode", a.auth(a.getVideoEpisode))
	mux.HandleFunc("PUT /api/items/{id}/episode", a.auth(a.putVideoEpisode))
	mux.HandleFunc("DELETE /api/items/{id}/episode", a.auth(a.clearVideoEpisode))
}

// videoQuery 拒绝未知及重复参数，使分页与筛选具有唯一含义。
func videoQuery(w http.ResponseWriter, r *http.Request, allowed ...string) bool {
	query, err := url.ParseQuery(r.URL.RawQuery)
	if err != nil {
		fail(w, 400, "剧集查询参数格式无效")
		return false
	}
	keys := map[string]bool{}
	for _, key := range allowed {
		keys[key] = true
	}
	for key, values := range query {
		if !keys[key] || len(values) != 1 {
			fail(w, 400, "剧集查询参数无效")
			return false
		}
	}
	return true
}

// videoPagination 校验规范整数分页，保留48项默认与96项最大输出。
func videoPagination(w http.ResponseWriter, r *http.Request) (int, int, bool) {
	page, size := 1, 48
	for key, target := range map[string]*int{"page": &page, "pageSize": &size} {
		if values, exists := r.URL.Query()[key]; exists {
			value, err := strconv.Atoi(values[0])
			if err != nil || value < 1 || strconv.Itoa(value) != values[0] || key == "page" && value > 1000000 {
				fail(w, 400, "剧集页码或分页大小无效")
				return 0, 0, false
			}
			*target = value
		}
	}
	if size > 96 {
		fail(w, 400, "剧集分页大小不能超过96")
		return 0, 0, false
	}
	return page, size, true
}

// listVideoSeries 返回按实时库授权过滤的剧集分页，不暴露空剧集或其他库的封面与计数。
func (a *App) listVideoSeries(w http.ResponseWriter, r *http.Request) {
	if !videoQuery(w, r, "libraryId", "q", "page", "pageSize") {
		return
	}
	page, size, ok := videoPagination(w, r)
	if !ok {
		return
	}
	conditions := []string{libraryAccessCondition("l.id"), "EXISTS(SELECT 1" + a.videoVisibleMembers() + ")"}
	args := []any{currentUser(r).ID}
	if values, exists := r.URL.Query()["libraryId"]; exists {
		id, valid := mediaAlbumID(w, values[0], "媒体库")
		if !valid {
			return
		}
		conditions = append(conditions, "s.library_id=?")
		args = append(args, id)
	}
	if search := strings.TrimSpace(r.URL.Query().Get("q")); search != "" {
		if len(search) > 300 {
			fail(w, 400, "搜索内容过长")
			return
		}
		conditions = append(conditions, "s.title LIKE ?")
		args = append(args, "%"+search+"%")
	}
	where := " WHERE " + strings.Join(conditions, " AND ")
	var total int64
	if err := a.db.QueryRowContext(r.Context(), "SELECT count(*) FROM video_series s JOIN libraries l ON l.id=s.library_id"+where, args...).Scan(&total); err != nil {
		a.videoSeriesError(w, err)
		return
	}
	args = append(args, size, (page-1)*size)
	rows, err := a.db.QueryContext(r.Context(), a.videoSeriesSelect()+where+" ORDER BY s.updated_at DESC,s.id DESC LIMIT ? OFFSET ?", args...)
	if err != nil {
		a.videoSeriesError(w, err)
		return
	}
	series := []VideoSeries{}
	for rows.Next() {
		var value VideoSeries
		value, err = scanVideoSeries(rows)
		if err != nil {
			break
		}
		series = append(series, value)
	}
	readErr, closeErr := rows.Err(), rows.Close()
	if err = errors.Join(err, readErr, closeErr); err != nil {
		a.videoSeriesError(w, err)
		return
	}
	respond(w, 200, map[string]any{"series": series, "total": total, "page": page, "pageSize": size})
}

// getVideoSeries 返回季汇总与有界分集页，原Item继续携带当前用户的进度和收藏。
func (a *App) getVideoSeries(w http.ResponseWriter, r *http.Request) {
	if !videoQuery(w, r, "seasonNumber", "q", "page", "pageSize") {
		return
	}
	id, ok := mediaAlbumID(w, r.PathValue("id"), "剧集")
	if !ok {
		return
	}
	page, size, ok := videoPagination(w, r)
	if !ok {
		return
	}
	// 限制单个搜索词的 UTF-8 大小，不接受畸形编码也不记录原词。
	keyword := strings.TrimSpace(r.URL.Query().Get("q"))
	if len(keyword) > 300 || !utf8.ValidString(keyword) {
		fail(w, 400, "搜索内容须为有效文本且最多300字节")
		return
	}
	userID := currentUser(r).ID
	ctx := r.Context()
	// 本次响应从同一份实时授权及发布快照读取，避免统计与分页之间的状态变更造成错配。
	tx, err := a.db.BeginTx(ctx, &sql.TxOptions{ReadOnly: true})
	if err != nil {
		a.videoSeriesError(w, err)
		return
	}
	defer tx.Rollback()
	series, err := a.readVideoSeries(ctx, tx, userID, id)
	if err != nil {
		a.videoSeriesError(w, err)
		return
	}
	season := -1
	if values, exists := r.URL.Query()["seasonNumber"]; exists {
		season, err = strconv.Atoi(values[0])
		if err != nil || season < 0 || season > maxVideoSeason || strconv.Itoa(season) != values[0] {
			fail(w, 400, "季号需为0至999的整数")
			return
		}
	}
	const members = " FROM video_episodes ve JOIN items i ON i.id=ve.item_id JOIN libraries l ON l.id=i.library_id"
	// 季汇总、命中总数和分页共用权限及发布条件，搜索不能先分页再筛选。
	where := " WHERE ve.series_id=? AND i.library_id=? AND i.type='video' AND i.missing=0 AND " + activeRecycleItem("i") + " AND " + libraryAccessCondition("i.library_id") + " AND " + a.videoPublishedItemCondition()
	args := []any{id, series.LibraryID, userID}
	rows, err := tx.QueryContext(ctx, "SELECT ve.season_number,count(*)"+members+where+" GROUP BY ve.season_number ORDER BY ve.season_number", args...)
	if err != nil {
		a.videoSeriesError(w, err)
		return
	}
	seasons := []VideoSeason{}
	for rows.Next() {
		var value VideoSeason
		if err = rows.Scan(&value.SeasonNumber, &value.EpisodeCount); err != nil {
			break
		}
		seasons = append(seasons, value)
	}
	readErr, closeErr := rows.Err(), rows.Close()
	if err = errors.Join(err, readErr, closeErr); err != nil {
		a.videoSeriesError(w, err)
		return
	}
	total := series.EpisodeCount
	if season >= 0 {
		where += " AND ve.season_number=?"
		args = append(args, season)
		total = 0
		for _, value := range seasons {
			if value.SeasonNumber == season {
				total = value.EpisodeCount
				break
			}
		}
	}
	if keyword != "" {
		condition, searchArgs := videoEpisodeSearchCondition(keyword)
		where += " AND (" + condition + ")"
		args = append(args, searchArgs...)
		if err = tx.QueryRowContext(ctx, "SELECT count(*)"+members+where, args...).Scan(&total); err != nil {
			a.videoSeriesError(w, err)
			return
		}
	}
	itemArgs := append([]any{userID, userID}, args...)
	itemArgs = append(itemArgs, size, (page-1)*size)
	rows, err = tx.QueryContext(ctx, itemSelect+where+" ORDER BY ve.season_number,ve.episode_number,i.id LIMIT ? OFFSET ?", itemArgs...)
	if err != nil {
		a.videoSeriesError(w, err)
		return
	}
	items := []Item{}
	for rows.Next() {
		var item Item
		item, err = scanItem(rows)
		if err != nil {
			break
		}
		items = append(items, item)
	}
	readErr, closeErr = rows.Err(), rows.Close()
	if err = errors.Join(err, readErr, closeErr); err != nil {
		a.videoSeriesError(w, err)
		return
	}
	if err = tx.Commit(); err != nil {
		a.videoSeriesError(w, err)
		return
	}
	if keyword != "" {
		a.logger.Info("视频分集搜索完成", "seriesId", id, "page", page, "matches", total)
	}
	respond(w, 200, map[string]any{"series": series, "seasons": seasons, "items": items, "total": total, "page": page, "pageSize": size})
}

// getVideoEpisode 查询当前视频与跨季跨页相邻集，独立视频返回明确的空上下文。
func (a *App) getVideoEpisode(w http.ResponseWriter, r *http.Request) {
	if !videoQuery(w, r) {
		return
	}
	item, ok := a.requestItem(w, r)
	if !ok {
		return
	}
	if item.Type != "video" {
		fail(w, 400, "仅视频支持分集信息")
		return
	}
	if item.Missing {
		fail(w, 404, "视频文件已缺失")
		return
	}
	gate, err := a.loadDownloadGate(r.Context())
	if err != nil {
		a.videoSeriesError(w, err)
		return
	}
	allowed, err := gate.allow(filepath.Join(item.LibraryPath, filepath.FromSlash(item.RelativePath)), false)
	if err != nil || !allowed {
		fail(w, 404, "视频尚未发布或文件版本已变化")
		return
	}
	var previous, next *int64
	if item.Episode != nil {
		previous, err = a.videoNeighborItemID(r.Context(), currentUser(r).ID, *item.Episode, false, gate)
		if err == nil {
			next, err = a.videoNeighborItemID(r.Context(), currentUser(r).ID, *item.Episode, true, gate)
		}
	}
	if err != nil {
		a.videoSeriesError(w, err)
		return
	}
	respond(w, 200, map[string]any{"episode": item.Episode, "previousItemId": previous, "nextItemId": next})
}

// putVideoEpisode 使用完整严格JSON保存人工归属，后续自动扫描不得覆盖。
func (a *App) putVideoEpisode(w http.ResponseWriter, r *http.Request) {
	var input videoEpisodeInput
	if !decodeFamilyJSON(w, r, &input, "seriesTitle", "seasonNumber", "episodeNumber", "episodeTitle") {
		return
	}
	var valid bool
	input.SeriesTitle, valid = cleanVideoTitle(input.SeriesTitle, maxVideoSeriesTitle, false)
	if !valid {
		fail(w, 400, "剧集名称需为1至160字且不能包含控制字符")
		return
	}
	input.EpisodeTitle, valid = cleanVideoTitle(input.EpisodeTitle, maxVideoEpisodeTitle, true)
	if !valid || input.SeasonNumber < 0 || input.SeasonNumber > maxVideoSeason || input.EpisodeNumber < 1 || input.EpisodeNumber > maxVideoEpisode {
		fail(w, 400, "单集标题最多240字，季号需为0至999，集号需为1至9999")
		return
	}
	a.mutateVideoEpisode(w, r, &input)
}

// clearVideoEpisode 持久保存人工排除，不删除媒体、原文件、收藏或个人进度。
func (a *App) clearVideoEpisode(w http.ResponseWriter, r *http.Request) {
	a.mutateVideoEpisode(w, r, nil)
}

// mutateVideoEpisode 在同一短事务内核对真实管理员、原媒体与归组，提交后才输出成功日志。
func (a *App) mutateVideoEpisode(w http.ResponseWriter, r *http.Request, input *videoEpisodeInput) {
	id, ok := mediaAlbumID(w, r.PathValue("id"), "内容")
	if !ok {
		return
	}
	actor, ok := a.familyActor(w, r)
	if !ok {
		return
	}
	tx, err := a.db.BeginTx(r.Context(), nil)
	if err != nil {
		a.videoSeriesError(w, err)
		return
	}
	defer tx.Rollback()
	session, err := validateFamilyActor(r.Context(), tx, actor)
	if err != nil {
		a.videoSeriesError(w, err)
		return
	}
	var libraryID int64
	err = tx.QueryRowContext(r.Context(), "SELECT i.library_id FROM items i WHERE i.id=? AND i.type='video' AND i.missing=0 AND "+activeRecycleItem("i")+" AND "+libraryAccessCondition("i.library_id"), id, session.account.user.ID).Scan(&libraryID)
	if err != nil {
		a.videoSeriesError(w, err)
		return
	}
	var seriesID any
	season, episode, title := 1, 1, ""
	if input != nil {
		var selected int64
		selected, err = ensureVideoSeries(r.Context(), tx, libraryID, input.SeriesTitle)
		if err != nil {
			a.videoSeriesError(w, err)
			return
		}
		seriesID = selected
		season, episode, title = input.SeasonNumber, input.EpisodeNumber, input.EpisodeTitle
	}
	_, err = tx.ExecContext(r.Context(), `INSERT INTO video_episodes(item_id,series_id,season_number,episode_number,episode_title,metadata_source) VALUES(?,?,?,?,?,'manual') ON CONFLICT(item_id) DO UPDATE SET series_id=excluded.series_id,season_number=excluded.season_number,episode_number=excluded.episode_number,episode_title=excluded.episode_title,metadata_source='manual'`, id, seriesID, season, episode, title)
	if err == nil && seriesID != nil {
		_, err = tx.ExecContext(r.Context(), "UPDATE video_series SET updated_at=? WHERE id=?", now(), seriesID)
	}
	if err == nil {
		err = validateAccountCommit(r.Context(), session, time.Now())
	}
	if err == nil {
		err = tx.Commit()
	}
	if err != nil {
		a.videoSeriesError(w, err)
		return
	}
	a.logger.Info("视频人工分集归属已保存", "itemId", id, "excluded", input == nil)
	item, err := a.itemByID(r.Context(), id, currentUser(r).ID)
	if err != nil {
		a.videoSeriesError(w, err)
		return
	}
	respond(w, 200, map[string]any{"item": item})
}

// renameVideoSeries 按原修订修改共享剧名，并将现有成员归属确认为人工避免重扫恢复旧名称。
func (a *App) renameVideoSeries(w http.ResponseWriter, r *http.Request) {
	id, ok := mediaAlbumID(w, r.PathValue("id"), "剧集")
	if !ok {
		return
	}
	var input struct {
		Title    string `json:"title"`    /* 修改后的共享剧名。 */
		Revision int64  `json:"revision"` /* 表单读取的原修订。 */
	}
	if !decodeFamilyJSON(w, r, &input, "title", "revision") {
		return
	}
	title, valid := cleanVideoTitle(input.Title, maxVideoSeriesTitle, false)
	if !valid || input.Revision < 1 || input.Revision == math.MaxInt64 {
		fail(w, 400, "剧名或修订无效")
		return
	}
	actor, ok := a.familyActor(w, r)
	if !ok {
		return
	}
	tx, err := a.db.BeginTx(r.Context(), nil)
	if err != nil {
		a.videoSeriesError(w, err)
		return
	}
	defer tx.Rollback()
	session, err := validateFamilyActor(r.Context(), tx, actor)
	if err != nil {
		a.videoSeriesError(w, err)
		return
	}
	series, err := a.readVideoSeries(r.Context(), tx, session.account.user.ID, id)
	if err != nil {
		a.videoSeriesError(w, err)
		return
	}
	if series.Revision != input.Revision {
		fail(w, 409, "剧集已被修改，请刷新后重试")
		return
	}
	var duplicate int64
	if err = tx.QueryRowContext(r.Context(), "SELECT count(*) FROM video_series WHERE library_id=? AND normalized_title=? AND id<>?", series.LibraryID, strings.ToLower(title), id).Scan(&duplicate); err != nil {
		a.videoSeriesError(w, err)
		return
	}
	if duplicate > 0 {
		fail(w, 409, "该媒体库已存在同名剧集，请在分集详情中调整归属")
		return
	}
	_, err = tx.ExecContext(r.Context(), "UPDATE video_series SET title=?,normalized_title=?,revision=revision+1,updated_at=? WHERE id=? AND revision=?", title, strings.ToLower(title), now(), id, input.Revision)
	if err == nil {
		_, err = tx.ExecContext(r.Context(), "UPDATE video_episodes SET metadata_source='manual' WHERE series_id=?", id)
	}
	if err == nil {
		err = validateAccountCommit(r.Context(), session, time.Now())
	}
	if err == nil {
		err = tx.Commit()
	}
	if err != nil {
		a.videoSeriesError(w, err)
		return
	}
	a.logger.Info("视频剧集名称已更新并保留人工归属", "seriesId", id)
	series, err = a.readVideoSeries(r.Context(), a.db, currentUser(r).ID, id)
	if err != nil {
		a.videoSeriesError(w, err)
		return
	}
	respond(w, 200, map[string]any{"series": series})
}

// videoSeriesError 将已知权限和不存在结果转为固定中文提示，未知存储错误不暴露SQL或路径。
func (a *App) videoSeriesError(w http.ResponseWriter, err error) {
	switch {
	case errors.Is(err, sql.ErrNoRows):
		fail(w, 404, "剧集或视频不存在或无权访问")
	case errors.Is(err, errAccountChanged), errors.Is(err, errAccountSessionInvalid), errors.Is(err, errFamilyForbidden):
		familyOperationError(w, err)
	default:
		a.logger.Error("视频剧集存储操作失败")
		fail(w, 500, "剧集暂时不可用，请刷新后重试")
	}
}
