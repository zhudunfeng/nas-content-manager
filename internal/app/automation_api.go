package app

import (
	"encoding/json"
	"net/http"
	"time"
)

// automationRoutes 将自动化配置与待处理接口注册在统一管理员鉴权内。
func (a *App) automationRoutes(mux *http.ServeMux) {
	for route, handler := range map[string]http.HandlerFunc{
		"GET /api/automation/target-preferences":          a.getTargetPreference,
		"PUT /api/automation/target-preferences":          a.putTargetPreference,
		"GET /api/automation/attention":                   a.listAutomationAttention,
		"POST /api/automation/attention/{id}/acknowledge": a.ackAutomationAttention,
		"GET /api/automation/import-mappings":             a.listImportMappings,
		"POST /api/automation/import-mappings":            a.saveImportMapping,
		"PATCH /api/automation/import-mappings/{id}":      a.saveImportMapping,
		"POST /api/automation/import-mappings/{id}/run":   a.runImportMapping,
	} {
		mux.HandleFunc(route, a.auth(handler))
	}
}

// getTargetPreference 读取当前账号建议，预览绑定的具体路径在服务器重新校验。
func (a *App) getTargetPreference(w http.ResponseWriter, r *http.Request) {
	input := targetPreferenceInput{SourceID: r.URL.Query().Get("sourceId"), Mode: r.URL.Query().Get("mode"), ContentType: r.URL.Query().Get("contentType"), PreviewID: r.URL.Query().Get("previewId")}
	if input.SourceID == "" || !validType(input.ContentType) || (input.Mode != "register" && input.Mode != "copy" && input.Mode != "acquire" && input.Mode != "bt") {
		fail(w, 400, "请指定来源、获取模式和媒体类型")
		return
	}
	p, err := a.targetPreference(r.Context(), currentUser(r).ID, input)
	if err != nil {
		collectionFail(w, err)
		return
	}
	respond(w, 200, map[string]any{"preference": p})
}

// putTargetPreference 显式保存目标前验证完整授权并执行偏好修订CAS。
func (a *App) putTargetPreference(w http.ResponseWriter, r *http.Request) {
	var input targetPreferenceInput
	if !decodeJSON(w, r, &input) {
		return
	}
	a.automation.mu.Lock()
	defer a.automation.mu.Unlock()
	root, err := a.acquisitionTargetPath(r.Context(), input)
	if err != nil {
		collectionFail(w, err)
		return
	}
	p, err := a.saveTargetPreference(r.Context(), currentUser(r).ID, input, "", true, root)
	if err != nil {
		collectionFail(w, err)
		return
	}
	a.logger.Info("入库目标偏好已保存", "sourceId", input.SourceID, "mode", input.Mode, "contentType", input.ContentType)
	respond(w, 200, map[string]any{"preference": p})
}

// listAutomationAttention 每次先完整投影，再分页读取持久记录，失败时保留旧快照并标为过期。
func (a *App) listAutomationAttention(w http.ResponseWriter, r *http.Request) {
	page, size, err := downloadPage(r, 50, 100)
	if err != nil {
		fail(w, 400, err.Error())
		return
	}
	state := r.URL.Query().Get("state")
	if state == "" {
		state = "open"
	}
	if state != "open" && state != "resolved" && state != "all" {
		fail(w, 400, "待处理筛选无效")
		return
	}
	a.automation.mu.Lock()
	defer a.automation.mu.Unlock()
	if err = a.refreshAutomationAttention(r.Context()); err != nil {
		a.automation.stale = true
	}
	where := ""
	args := []any{}
	if state != "all" {
		where = " WHERE state=?"
		args = append(args, state)
	}
	var total int
	if a.db.QueryRowContext(r.Context(), "SELECT count(*) FROM attention_items"+where, args...).Scan(&total) != nil {
		fail(w, 500, "待处理列表不可读取")
		return
	}
	args = append(args, size, (page-1)*size)
	rows, err := a.db.QueryContext(r.Context(), "SELECT body FROM attention_items"+where+" ORDER BY state,id LIMIT ? OFFSET ?", args...)
	if err != nil {
		collectionFail(w, err)
		return
	}
	defer rows.Close()
	items := []AttentionItem{}
	for rows.Next() {
		var body string
		var item AttentionItem
		if rows.Scan(&body) != nil || json.Unmarshal([]byte(body), &item) != nil {
			fail(w, 500, "待处理记录不可读取")
			return
		}
		items = append(items, item)
	}
	if rows.Err() != nil {
		fail(w, 500, "待处理列表未完整读取")
		return
	}
	respond(w, 200, map[string]any{"items": items, "total": total, "lastRefreshedAt": a.automation.lastRefreshedAt, "stale": a.automation.stale})
}

// ackAutomationAttention 知悉只改变本地标记，不重试原任务或解决事实。
func (a *App) ackAutomationAttention(w http.ResponseWriter, r *http.Request) {
	var input struct {
		Revision int64 `json:"revision"` /* 当前事项修订。 */
	}
	if !decodeJSON(w, r, &input) {
		return
	}
	a.automation.mu.Lock()
	defer a.automation.mu.Unlock()
	item, err := a.acknowledgeAttention(r.Context(), r.PathValue("id"), input.Revision)
	if err != nil {
		collectionFail(w, err)
		return
	}
	respond(w, 200, map[string]any{"item": item})
}

// listImportMappings 返回真实已保存映射，不在打开页面时自动扫描目录。
func (a *App) listImportMappings(w http.ResponseWriter, r *http.Request) {
	records, err := a.importMappingRecords(r.Context())
	if err != nil {
		collectionFail(w, err)
		return
	}
	out := []ImportMapping{}
	for _, m := range records {
		out = append(out, m.ImportMapping)
	}
	respond(w, 200, map[string]any{"mappings": out})
}

// saveImportMapping 原子保存明确完成目录授权，编辑重建基线但保留历史已接受任务。
func (a *App) saveImportMapping(w http.ResponseWriter, r *http.Request) {
	var input ImportMappingInput
	if !decodeJSON(w, r, &input) {
		return
	}
	a.automation.mu.Lock()
	defer a.automation.mu.Unlock()
	records, err := a.importMappingRecords(r.Context())
	if err != nil {
		collectionFail(w, err)
		return
	}
	id := r.PathValue("id")
	status := 201
	m := importMappingRecord{}
	if id != "" {
		status = 200
		found := false
		for _, old := range records {
			if old.ID == id {
				m = old
				found = true
				break
			}
		}
		if !found {
			fail(w, 404, "自动入库映射不存在")
			return
		}
		if m.Revision != input.Revision {
			fail(w, 409, "映射已变化，请刷新后确认")
			return
		}
	} else {
		if len(records) >= 64 {
			fail(w, 409, "最多可配置64项自动入库映射")
			return
		}
		if input.Revision != 0 {
			fail(w, 409, "新映射修订必须为零")
			return
		}
		id, err = newDownloadUUID()
		if err != nil {
			collectionFail(w, err)
			return
		}
	}
	// 单纯停用已保存映射无需重新访问离线目录，避免出错后无法停止发现。
	disabledInput := m.ImportMappingInput
	disabledInput.Enabled = false
	disabledInput.Revision = input.Revision
	s := CollectionSource{Revision: m.SourceRevision}
	directory, signature := m.Directory, m.RootSignature
	if id == "" || m.ID == "" || input.Enabled || input != disabledInput {
		s, directory, signature, err = a.validateImportMapping(r.Context(), input)
		if err != nil {
			collectionFail(w, err)
			return
		}
	}
	changed := m.SourceID != input.SourceID || m.RootSignature != signature || m.ContentType != input.ContentType || m.LibraryID != input.LibraryID || m.CreateLibrary != input.CreateLibrary || m.SourceRevision != s.Revision
	input.Revision = m.Revision + 1
	m.ImportMappingInput = input
	m.ID = id
	m.SourceRevision = s.Revision
	m.RootSignature = signature
	m.Directory = directory
	m.AuthorizationID, err = newDownloadUUID()
	if err != nil {
		collectionFail(w, err)
		return
	}
	m.UpdatedAt = now()
	m.LastError = ""
	m.NextRunAt = now()
	m.State = "disabled"
	if m.Enabled {
		m.State = "watching"
	}
	if changed {
		m.BaselineComplete = false
	}
	tx, err := a.db.BeginTx(r.Context(), nil)
	if err != nil {
		collectionFail(w, err)
		return
	}
	defer tx.Rollback()
	if status == 201 {
		_, err = tx.ExecContext(r.Context(), "INSERT INTO collection_import_mappings(id,source_id,revision,body,root_signature,directory,baseline_complete) VALUES(?,?,?,?,?,?,?)", id, m.SourceID, m.Revision, collectionJSON(m), signature, directory, m.BaselineComplete)
	} else {
		result, updateError := tx.ExecContext(r.Context(), "UPDATE collection_import_mappings SET source_id=?,revision=?,body=?,root_signature=?,directory=?,baseline_complete=? WHERE id=? AND revision=?", m.SourceID, m.Revision, collectionJSON(m), signature, directory, m.BaselineComplete, id, input.Revision-1)
		err = updateError
		if err == nil {
			var affected int64
			affected, err = result.RowsAffected()
			if err == nil && affected != 1 {
				err = collectionProblem(409, "映射或首次库绑定已变化，请刷新后确认")
			}
		}
	}
	if err == nil && changed {
		_, err = tx.ExecContext(r.Context(), "DELETE FROM collection_import_observations WHERE mapping_id=? AND task_id=''", id)
	}
	if err == nil {
		err = tx.Commit()
	}
	if err != nil {
		collectionFail(w, err)
		return
	}
	a.logger.Info("外部成品自动入库映射已保存", "mappingId", id, "enabled", m.Enabled, "contentType", m.ContentType)
	a.automationNotify()
	respond(w, status, map[string]any{"mapping": m.ImportMapping})
}

// runImportMapping 请求尽快发现，但不跳过稳定窗口或派发重复获取。
func (a *App) runImportMapping(w http.ResponseWriter, r *http.Request) {
	var input struct {
		Revision int64 `json:"revision"` /* 打开页面时的映射修订。 */
	}
	if !decodeJSON(w, r, &input) {
		return
	}
	a.automation.mu.Lock()
	defer a.automation.mu.Unlock()
	records, err := a.importMappingRecords(r.Context())
	if err != nil {
		collectionFail(w, err)
		return
	}
	for _, m := range records {
		if m.ID != r.PathValue("id") {
			continue
		}
		if m.Revision != input.Revision {
			fail(w, 409, "映射已变化，请刷新后运行")
			return
		}
		if !m.Enabled {
			fail(w, 409, "请先启用自动入库映射")
			return
		}
		m.NextRunAt = now()
		if err = a.persistImportMapping(r.Context(), m); err != nil {
			collectionFail(w, err)
			return
		}
		a.automationNotify()
		respond(w, 202, map[string]any{"mapping": m.ImportMapping})
		return
	}
	fail(w, 404, "自动入库映射不存在")
}

// automationNotify 有界合并发现请求。
func (a *App) automationNotify() {
	if a.automation == nil {
		return
	}
	select {
	case a.automation.wake <- struct{}{}:
	default:
	}
}

// startAutomation 启动单个生命周期发现器，所有退出均由应用等待。
func (a *App) startAutomation() {
	a.automation = &automationManager{wake: make(chan struct{}, 1)}
	a.wg.Add(1)
	go func() {
		defer a.wg.Done()
		ticker := time.NewTicker(5 * time.Second)
		defer ticker.Stop()
		for {
			if a.ctx.Err() != nil {
				return
			}
			a.automation.mu.Lock()
			records, err := a.importMappingRecords(a.ctx)
			if err == nil {
				for _, m := range records {
					if a.ctx.Err() != nil {
						break
					}
					next, e := time.Parse(time.RFC3339Nano, m.NextRunAt)
					if m.Enabled && (e != nil || !next.After(time.Now())) {
						_ = a.discoverImportMapping(a.ctx, m)
					}
				}
			}
			if a.refreshAutomationAttention(a.ctx) != nil {
				a.automation.stale = true
			}
			a.automation.mu.Unlock()
			select {
			case <-a.ctx.Done():
				return
			case <-a.automation.wake:
			case <-ticker.C:
			}
		}
	}()
}
