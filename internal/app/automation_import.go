package app

import (
	"context"
	"database/sql"
	"encoding/json"
	"fmt"
	"path/filepath"
	"sort"
	"time"
)

// importMappingRecords 关闭游标后再返回有限映射，避免单连接嵌套查询。
func (a *App) importMappingRecords(ctx context.Context) ([]importMappingRecord, error) {
	rows, err := a.db.QueryContext(ctx, "SELECT body,root_signature,directory,baseline_complete FROM collection_import_mappings ORDER BY id LIMIT 65")
	if err != nil {
		return nil, err
	}
	defer rows.Close()
	out := []importMappingRecord{}
	for rows.Next() {
		var m importMappingRecord
		var body string
		if err = rows.Scan(&body, &m.RootSignature, &m.Directory, &m.BaselineComplete); err != nil {
			return nil, err
		}
		if err = json.Unmarshal([]byte(body), &m); err != nil {
			return nil, err
		}
		out = append(out, m)
	}
	if len(out) > 64 {
		return nil, fmt.Errorf("自动入库映射超过64项上限")
	}
	return out, rows.Err()
}

// importMappingDirectory 对独立完成目录执行已有授权检查，并固定根编号对应的真实路径。
func (a *App) importMappingDirectory(input ImportMappingInput) (string, string, error) {
	directory, err := a.collectionLocalDirectory(CollectionSource{RootID: input.RootID, Path: input.Path}, "")
	if err != nil {
		return "", "", err
	}
	root, err := a.collectionLocalDirectory(CollectionSource{RootID: input.RootID}, "")
	if err != nil {
		return "", "", err
	}
	return directory, collectionDigest(root + "\x00" + directory), nil
}

// validateImportMapping 确认外部来源、稳定范围和目标路径，浏览器路径不能扩大授权根。
func (a *App) validateImportMapping(ctx context.Context, input ImportMappingInput) (CollectionSource, string, string, error) {
	s, err := a.collectionSourceByID(ctx, input.SourceID)
	if err != nil || s.Kind != "external" {
		return s, "", "", collectionProblem(400, "自动入库必须关联一个外部服务来源")
	}
	if !s.Enabled && input.Enabled {
		return s, "", "", collectionProblem(409, "请先启用外部来源")
	}
	if input.StableSeconds < 5 || input.StableSeconds > 86400 || !validType(input.ContentType) {
		return s, "", "", collectionProblem(400, "稳定时间需为5至86400秒，并选择有效媒体类型")
	}
	directory, signature, err := a.importMappingDirectory(input)
	if err != nil {
		return s, "", "", err
	}
	err = a.validateAcquisitionTarget(ctx, targetPreferenceInput{SourceID: s.ID, Mode: "register", ContentType: input.ContentType, CreateLibrary: input.CreateLibrary, LibraryID: input.LibraryID}, directory)
	return s, directory, signature, err
}

// persistImportMapping 仅在当前配置修订未变时保存发现状态，不覆盖并发用户编辑。
func (a *App) persistImportMapping(ctx context.Context, m importMappingRecord) error {
	result, err := a.db.ExecContext(ctx, "UPDATE collection_import_mappings SET body=?,baseline_complete=? WHERE id=? AND revision=?", collectionJSON(m), m.BaselineComplete, m.ID, m.Revision)
	if err != nil {
		return err
	}
	n, err := result.RowsAffected()
	if err != nil {
		return err
	}
	if n != 1 {
		return collectionProblem(409, "自动入库映射已变化")
	}
	return nil
}

// bindImportMappingLibrary 在任务首次建库事务中冻结映射目标，删除库后不能复用历史建库授权。
func bindImportMappingLibrary(ctx context.Context, tx *sql.Tx, task collectionTaskRecord, libraryID int64) error {
	var body string
	err := tx.QueryRowContext(ctx, "SELECT m.body FROM collection_import_mappings m JOIN collection_import_observations o ON o.mapping_id=m.id WHERE o.request_id=? AND m.directory=?", task.RequestID, task.FinalPath).Scan(&body)
	if err == sql.ErrNoRows {
		return nil
	}
	if err != nil {
		return err
	}
	var m importMappingRecord
	if err = json.Unmarshal([]byte(body), &m); err != nil {
		return err
	}
	var plan collectionPlan
	if json.Unmarshal([]byte(task.Plan), &plan) != nil {
		return fmt.Errorf("自动入库冻结计划不可读取")
	}
	if m.LibraryID != 0 || m.ContentType != task.ContentType || plan.MappingAuthorization == "" || plan.MappingAuthorization != m.AuthorizationID {
		return nil
	}
	m.LibraryID = libraryID
	m.CreateLibrary = false
	m.Revision++
	m.UpdatedAt = now()
	_, err = tx.ExecContext(ctx, "UPDATE collection_import_mappings SET revision=?,body=? WHERE id=? AND body=?", m.Revision, collectionJSON(m), m.ID, body)
	return err
}

// importMappingBoundTarget 在建库事务中读取已绑定目标，覆盖发现与任务插入之间的并发窗口。
func importMappingBoundTarget(ctx context.Context, tx *sql.Tx, task collectionTaskRecord) (int64, error) {
	var body string
	err := tx.QueryRowContext(ctx, "SELECT m.body FROM collection_import_mappings m JOIN collection_import_observations o ON o.mapping_id=m.id WHERE o.request_id=? AND m.directory=?", task.RequestID, task.FinalPath).Scan(&body)
	if err == sql.ErrNoRows {
		return 0, nil
	}
	if err != nil {
		return 0, err
	}
	var m importMappingRecord
	if err = json.Unmarshal([]byte(body), &m); err != nil {
		return 0, err
	}
	var plan collectionPlan
	if json.Unmarshal([]byte(task.Plan), &plan) != nil {
		return 0, fmt.Errorf("自动入库冻结计划不可读取")
	}
	if m.ContentType != task.ContentType || plan.MappingAuthorization == "" || plan.MappingAuthorization != m.AuthorizationID {
		return 0, nil
	}
	return m.LibraryID, nil
}

// importUnits 将普通文件独立观察，漫画同目录直接图片作为一个完整聚合单元。
func importUnits(files []CollectionFile, kind string) map[string][]CollectionFile {
	units := map[string][]CollectionFile{}
	for _, file := range files {
		if !matchesType(kind, file.Path) && !(kind == "comic" && isImage(file.Path)) {
			continue
		}
		key := file.Path
		if kind == "comic" && isImage(file.Path) {
			key = "directory:" + filepath.ToSlash(filepath.Dir(filepath.FromSlash(file.Path)))
		}
		units[key] = append(units[key], file)
	}
	for key := range units {
		sort.Slice(units[key], func(i, j int) bool { return units[key][i].Path < units[key][j].Path })
	}
	return units
}

// queueRegisterFiles 复用只读登记任务和原始幂等键，冻结所选单元而不经HTTP自调用。
func (a *App) queueRegisterFiles(ctx context.Context, m importMappingRecord, request string, files []CollectionFile) (collectionTaskRecord, error) {
	a.collections.mu.Lock()
	defer a.collections.mu.Unlock()
	if old, err := scanCollectionTask(a.db.QueryRowContext(ctx, collectionSelect+" WHERE request_id=?", request)); err == nil {
		return old, nil
	} else if err != sql.ErrNoRows {
		return old, err
	}
	s, err := a.collectionSourceByID(ctx, m.SourceID)
	if err != nil || !s.Enabled || s.Revision != m.SourceRevision {
		return collectionTaskRecord{}, collectionProblem(409, "外部来源已变化，请重新确认映射")
	}
	if err = a.validateAcquisitionTarget(ctx, targetPreferenceInput{Mode: "register", ContentType: m.ContentType, CreateLibrary: m.CreateLibrary, LibraryID: m.LibraryID}, m.Directory); err != nil {
		return collectionTaskRecord{}, err
	}
	if _, err = a.collectionValidateFiles(m.Directory, "", files, m.ContentType); err != nil {
		return collectionTaskRecord{}, collectionProblem(409, "稳定观察后的成品已变化，等待下一次完整发现")
	}
	identity := collectionDigest("register\x00" + m.Directory + "\x00" + collectionJSON(files))
	fingerprint := collectionDigest("register\x00" + identity + "\x00video\x00" + m.ContentType)
	if old, e := scanCollectionTask(a.db.QueryRowContext(ctx, collectionSelect+" WHERE fingerprint=?", fingerprint)); e == nil {
		if old.ContentType != m.ContentType || old.FinalPath != m.Directory || (m.LibraryID > 0 && old.LibraryID != m.LibraryID) {
			return old, collectionProblem(409, "该成品已有不同目标的任务，请查看原任务后确认")
		}
		return old, nil
	} else if e != sql.ErrNoRows {
		return old, e
	}
	id, err := newDownloadUUID()
	if err != nil {
		return collectionTaskRecord{}, err
	}
	if err = a.writeCollectionPrivate(id, collectionPrivate{LocalPath: m.Directory, Identity: identity, SourceRevision: s.Revision, TargetMode: "register"}); err != nil {
		return collectionTaskRecord{}, err
	}
	t := collectionTaskRecord{CollectionTask: CollectionTask{ID: id, RequestID: request, SourceID: m.SourceID, Kind: "register", Title: "自动入库 · " + filepath.Base(filepath.FromSlash(files[0].Path)), ContentType: m.ContentType, LibraryID: m.LibraryID}, Plan: collectionJSON(collectionPlan{PrivateID: id, TargetLibraryID: m.LibraryID, MappingAuthorization: m.AuthorizationID}), Fingerprint: fingerprint, FinalPath: m.Directory, CreateLibrary: m.CreateLibrary, Files: files}
	return a.insertCollectionTask(ctx, t)
}

// discoverImportMapping 只在完整成功观察后更新基线，以持久UUID接受稳定成品。
func (a *App) discoverImportMapping(ctx context.Context, m importMappingRecord) error {
	if !m.Enabled {
		return nil
	}
	stamp := now()
	m.UpdatedAt = stamp
	m.NextRunAt = time.Now().UTC().Add(5 * time.Second).Format(time.RFC3339Nano)
	s, err := a.collectionSourceByID(ctx, m.SourceID)
	if err != nil || !s.Enabled || s.Revision != m.SourceRevision {
		err = collectionProblem(409, "来源已更新或停用，请编辑并重新确认自动入库映射")
	}
	if err == nil {
		var directory, signature string
		directory, signature, err = a.importMappingDirectory(m.ImportMappingInput)
		if err == nil && (signature != m.RootSignature || directory != m.Directory) {
			err = collectionProblem(409, "授权根或完成目录对应关系已变化，请重新确认映射")
		}
	}
	if err == nil {
		err = a.validateAcquisitionTarget(ctx, targetPreferenceInput{Mode: "register", ContentType: m.ContentType, LibraryID: m.LibraryID, CreateLibrary: m.CreateLibrary}, m.Directory)
	}
	var files []CollectionFile
	if err == nil {
		files, _, _, err = a.collectionLocalPreview(ctx, m.Directory)
		if failure, ok := err.(collectionFailure); ok && failure.Status == 422 {
			files = []CollectionFile{}
			err = nil
		}
	}
	if err != nil {
		m.State = "blocked"
		m.LastError = automationImportMessage(err)
		_ = a.persistImportMapping(ctx, m)
		return err
	}
	units := importUnits(files, m.ContentType)
	queueError := ""
	for unit, manifest := range units {
		if ctx.Err() != nil {
			return ctx.Err()
		}
		digest := collectionDigest(collectionJSON(manifest))
		var first, stable, last, request, task, state string
		err = a.db.QueryRowContext(ctx, "SELECT first_seen_at,stable_since,last_seen_at,request_id,task_id,state FROM collection_import_observations WHERE mapping_id=? AND unit_path=? AND manifest_digest=?", m.ID, unit, digest).Scan(&first, &stable, &last, &request, &task, &state)
		if err == sql.ErrNoRows {
			var count int
			if a.db.QueryRowContext(ctx, "SELECT count(*) FROM collection_import_observations WHERE mapping_id=?", m.ID).Scan(&count) != nil || count >= 10000 {
				queueError = "该映射的版本观察已达到10000项，请缩小完成目录并建立新映射"
				break
			}
			request, err = newDownloadUUID()
			if err != nil {
				return err
			}
			state = "pending"
			if !m.BaselineComplete && !m.IncludeExisting {
				state = "baseline"
			}
			_, err = a.db.ExecContext(ctx, "INSERT INTO collection_import_observations(mapping_id,unit_path,manifest_digest,files,first_seen_at,last_seen_at,stable_since,request_id,state) VALUES(?,?,?,?,?,?,?,?,?)", m.ID, unit, digest, collectionJSON(manifest), stamp, stamp, stamp, request, state)
			if err != nil {
				return err
			}
			continue
		} else if err != nil {
			return err
		}
		if state == "accepted" || state == "baseline" {
			continue
		}
		// 版本中途消失或被替换后再次出现，不能沿用旧稳定起点。
		seenAt, e := time.Parse(time.RFC3339Nano, last)
		if e != nil || last != m.LastSuccessAt || time.Since(seenAt) > 20*time.Second {
			stable = stamp
		}
		if _, err = a.db.ExecContext(ctx, "UPDATE collection_import_observations SET last_seen_at=?,stable_since=? WHERE mapping_id=? AND unit_path=? AND manifest_digest=?", stamp, stable, m.ID, unit, digest); err != nil {
			return err
		}
		start, e := time.Parse(time.RFC3339Nano, stable)
		if e != nil || time.Since(start) < time.Duration(m.StableSeconds)*time.Second {
			continue
		}
		t, acceptErr := a.queueRegisterFiles(ctx, m, request, manifest)
		if acceptErr != nil {
			queueError = automationImportMessage(acceptErr)
			_, _ = a.db.ExecContext(ctx, "UPDATE collection_import_observations SET state='blocked',last_error=? WHERE mapping_id=? AND unit_path=? AND manifest_digest=?", queueError, m.ID, unit, digest)
			continue
		}
		_, err = a.db.ExecContext(ctx, "UPDATE collection_import_observations SET state='accepted',task_id=?,last_error='' WHERE mapping_id=? AND unit_path=? AND manifest_digest=?", t.ID, m.ID, unit, digest)
		if err != nil {
			return err
		}
		a.logger.Info("外部稳定成品已接受只读入库任务", "mappingId", m.ID, "taskId", t.ID)
	}
	// 完整发现成功才建立历史基线；被替换的未接受版本不再计作待处理。
	_, err = a.db.ExecContext(ctx, "UPDATE collection_import_observations SET stable_since=?,last_error='' WHERE mapping_id=? AND state IN('pending','blocked') AND last_seen_at<>?", stamp, m.ID, stamp)
	if err != nil {
		return err
	}
	m.BaselineComplete = true
	m.LastSuccessAt = stamp
	m.LastError = queueError
	m.State = "watching"
	if err = a.db.QueryRowContext(ctx, "SELECT count(*) FROM collection_import_observations WHERE mapping_id=? AND state IN('pending','blocked') AND last_seen_at=?", m.ID, stamp).Scan(&m.PendingCount); err != nil {
		return err
	}
	if err = a.db.QueryRowContext(ctx, "SELECT count(*) FROM collection_import_observations WHERE mapping_id=? AND state='accepted'", m.ID).Scan(&m.AcceptedCount); err != nil {
		return err
	}
	if m.PendingCount > 0 {
		m.State = "stabilizing"
	}
	if queueError != "" {
		m.State = "blocked"
	}
	return a.persistImportMapping(ctx, m)
}

// automationImportMessage 将文件系统错误收敛为安全诊断，不在API或日志公开任意底层输出。
func automationImportMessage(err error) string {
	if failure, ok := err.(collectionFailure); ok {
		return failure.Message
	}
	return "完成目录读取或观察状态保存失败，请检查挂载、访问权限并重试"
}
