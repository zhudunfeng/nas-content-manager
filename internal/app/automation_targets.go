package app

import (
	"context"
	"database/sql"
	"encoding/json"
	"errors"
	"fmt"
	"path/filepath"
)

// acquisitionTargetPath 验证来源模式并返回真正接收文件的根，预览可进一步限定实际目录。
func (a *App) acquisitionTargetPath(ctx context.Context, input targetPreferenceInput) (string, error) {
	if !validType(input.ContentType) || input.LibraryID < 0 || input.SourceID == "" {
		return "", collectionProblem(400, "来源、类型或目标库无效")
	}
	if input.Mode == "bt" {
		if input.SourceID != "bt" {
			s, err := a.collectionSourceByID(ctx, input.SourceID)
			if err != nil || s.Kind != "rss" || !s.Enabled {
				return "", collectionProblem(409, "RSS来源已失效或停用")
			}
		}
		if a.config.Downloads.Root == "" {
			return "", collectionProblem(409, "下载根尚未配置")
		}
		return filepath.Join(a.config.Downloads.Root, "complete", input.ContentType), nil
	}
	s, err := a.collectionSourceByID(ctx, input.SourceID)
	if err != nil || !s.Enabled {
		return "", collectionProblem(409, "来源已删除或停用")
	}
	root := ""
	switch input.Mode {
	case "register":
		if s.Kind != "local" && s.Kind != "external" {
			return "", collectionProblem(400, "该来源不支持只读登记")
		}
		root, err = a.collectionLocalDirectory(s, "")
	case "copy":
		if s.Kind != "local" && s.Kind != "remote" {
			return "", collectionProblem(400, "该来源不支持复制")
		}
		root = filepath.Join(a.config.Collection.ReadRoot, "complete")
	case "acquire":
		if s.Kind != "web" && s.Kind != "jmcomic" && s.Kind != "uav" {
			return "", collectionProblem(400, "该来源不支持工具获取")
		}
		root = filepath.Join(a.config.Collection.ReadRoot, "complete")
	default:
		return "", collectionProblem(400, "获取模式无效")
	}
	if err != nil {
		return "", err
	}
	if input.Mode != "register" && a.config.Collection.ReadRoot == "" {
		return "", collectionProblem(409, "收集成品根尚未配置")
	}
	if input.PreviewID != "" {
		var body, ref, source string
		var revision int64
		if a.db.QueryRowContext(ctx, "SELECT body,private_ref,source_id,source_revision FROM collection_previews WHERE id=?", input.PreviewID).Scan(&body, &ref, &source, &revision) != nil || source != s.ID || revision != s.Revision {
			return "", collectionProblem(409, "预览与当前来源不一致")
		}
		var p CollectionPreview
		private, e := a.readCollectionPrivate(ref)
		if e != nil || json.Unmarshal([]byte(body), &p) != nil || collectionExpired(p.ExpiresAt) {
			return "", collectionProblem(409, "预览已失效，请重新预览")
		}
		if p.Kind == "register" {
			if input.Mode != "register" || !within(root, private.LocalPath) {
				return "", collectionProblem(409, "预览目录与来源不一致")
			}
			root = private.LocalPath
		} else if input.Mode == "register" {
			return "", collectionProblem(400, "预览模式不匹配")
		}
	}
	return root, nil
}

// validateAcquisitionTarget 统一验证库的真实类型和输出路径，不以同类型替代路径授权。
func (a *App) validateAcquisitionTarget(ctx context.Context, input targetPreferenceInput, output string) error {
	if !validType(input.ContentType) || input.LibraryID < 0 || (!input.CreateLibrary && input.LibraryID == 0) {
		return collectionProblem(400, "请选择目标库或明确允许首次建库")
	}
	if input.Mode == "bt" {
		add := downloadAddInput{ContentType: input.ContentType, CreateLibrary: input.CreateLibrary}
		if input.LibraryID > 0 {
			add.LibraryID = &input.LibraryID
		}
		_, _, err := a.resolveDownloadLibrary(ctx, add)
		if err != nil {
			return collectionProblem(400, err.Error())
		}
		return nil
	}
	if output == "" || !filepath.IsAbs(output) {
		return collectionProblem(400, "实际入库路径未配置")
	}
	if input.LibraryID > 0 {
		library, err := a.libraryByID(input.LibraryID)
		if err != nil || library.Type != input.ContentType || !within(library.Path, output) {
			return collectionProblem(409, "目标媒体库已删除或与实际目录、类型不兼容，请重新选择")
		}
	}
	return nil
}

// targetPreference 查询持久偏好并按当前路径重验，失效时保留原编号供用户诊断。
func (a *App) targetPreference(ctx context.Context, userID int64, input targetPreferenceInput) (*TargetPreference, error) {
	var body, signature string
	err := a.db.QueryRowContext(ctx, "SELECT body,root_signature FROM acquisition_target_preferences WHERE user_id=? AND source_key=? AND mode=? AND content_type=?", userID, input.SourceID, input.Mode, input.ContentType).Scan(&body, &signature)
	if errors.Is(err, sql.ErrNoRows) {
		return nil, nil
	}
	if err != nil {
		return nil, err
	}
	var p TargetPreference
	if json.Unmarshal([]byte(body), &p) != nil {
		return nil, fmt.Errorf("目标偏好记录不可读取")
	}
	input.CreateLibrary = p.CreateLibrary
	input.LibraryID = p.LibraryID
	root, e := a.acquisitionTargetPath(ctx, input)
	identityInput := input
	identityInput.PreviewID = ""
	identityRoot, identityError := a.acquisitionTargetPath(ctx, identityInput)
	if e == nil && identityError != nil {
		e = identityError
	}
	if e == nil && collectionDigest(identityRoot) != signature {
		e = collectionProblem(409, "来源或成品根已变化，请重新选择目标")
	}
	if e == nil {
		e = a.validateAcquisitionTarget(ctx, input, root)
	}
	p.Valid = e == nil
	p.Reason = ""
	if e != nil {
		p.Reason = e.Error()
	}
	return &p, nil
}

// saveTargetPreference 在短事务中执行显式CAS或新接受意图的持久记录。
func (a *App) saveTargetPreference(ctx context.Context, userID int64, input targetPreferenceInput, requestID string, explicit bool, root string) (TargetPreference, error) {
	if err := a.validateAcquisitionTarget(ctx, input, root); err != nil {
		return TargetPreference{}, err
	}
	// 已选真实库时只记住该编号，不能再向后续表单保留首次建库授权。
	if input.LibraryID > 0 {
		input.CreateLibrary = false
	}
	// 来源根身份与本次预览子目录分开保存，子目录只用于实际目标兼容检查。
	identityInput := input
	identityInput.PreviewID = ""
	identityRoot, err := a.acquisitionTargetPath(ctx, identityInput)
	if err != nil {
		return TargetPreference{}, err
	}
	tx, err := a.db.BeginTx(ctx, nil)
	if err != nil {
		return TargetPreference{}, err
	}
	defer tx.Rollback()
	var body, oldRequest string
	var old TargetPreference
	err = tx.QueryRowContext(ctx, "SELECT body,last_request_id FROM acquisition_target_preferences WHERE user_id=? AND source_key=? AND mode=? AND content_type=?", userID, input.SourceID, input.Mode, input.ContentType).Scan(&body, &oldRequest)
	if err != nil && err != sql.ErrNoRows {
		return old, err
	}
	if err == nil && json.Unmarshal([]byte(body), &old) != nil {
		return old, fmt.Errorf("目标偏好记录不可读取")
	}
	if !explicit && requestID != "" && oldRequest == requestID {
		return old, nil
	}
	if explicit && old.Revision != input.Revision {
		return old, collectionProblem(409, "目标偏好已变化，请刷新后保存")
	}
	// 接受与首次建库可能相邻完成；保存偏好时补读原任务，不能留下已绑定任务的旧建库授权。
	if !explicit && input.LibraryID == 0 {
		var libraryID int64
		bindingError := tx.QueryRowContext(ctx, "SELECT library_id FROM collection_tasks WHERE request_id=? AND library_id>0 UNION SELECT d.target_library_id FROM downloads d JOIN download_operations o ON o.download_id=d.id WHERE o.request_id=? AND d.target_library_id>0 LIMIT 1", requestID, requestID).Scan(&libraryID)
		if bindingError != nil && bindingError != sql.ErrNoRows {
			return old, bindingError
		}
		if bindingError == nil {
			input.LibraryID = libraryID
			input.CreateLibrary = false
		}
	}
	p := TargetPreference{SourceID: input.SourceID, Mode: input.Mode, ContentType: input.ContentType, CreateLibrary: input.CreateLibrary, LibraryID: input.LibraryID, Revision: old.Revision + 1, Valid: true, UpdatedAt: now()}
	_, err = tx.ExecContext(ctx, "INSERT INTO acquisition_target_preferences(user_id,source_key,mode,content_type,body,root_signature,last_request_id) VALUES(?,?,?,?,?,?,?) ON CONFLICT(user_id,source_key,mode,content_type) DO UPDATE SET body=excluded.body,root_signature=excluded.root_signature,last_request_id=excluded.last_request_id", userID, p.SourceID, p.Mode, p.ContentType, collectionJSON(p), collectionDigest(identityRoot), requestID)
	if err == nil {
		err = tx.Commit()
	}
	return p, err
}

// rememberAcceptedTarget 只在新意图被接受后调用，历史请求重放不得覆盖新选择。
func (a *App) rememberAcceptedTarget(ctx context.Context, userID int64, input targetPreferenceInput, requestID string, root string) {
	if _, err := a.saveTargetPreference(ctx, userID, input, requestID, false, root); err != nil {
		a.logger.Warn("任务已接受，但入库目标偏好保存失败", "sourceId", input.SourceID, "mode", input.Mode)
	}
}

// bindRememberedCollectionTarget 仅把仍属于原接受意图的首次建库偏好绑定到真实库。
func bindRememberedCollectionTarget(ctx context.Context, tx *sql.Tx, t collectionTaskRecord) error {
	rows, err := tx.QueryContext(ctx, "SELECT user_id,body FROM acquisition_target_preferences WHERE last_request_id=?", t.RequestID)
	if err != nil {
		return err
	}
	type binding struct {
		userID int64  // 偏好所属账号。
		body   string // 并发比较使用的原始快照。
	} // 待更新账号及公开目标快照。
	values := []binding{}
	for rows.Next() {
		var b binding
		if err = rows.Scan(&b.userID, &b.body); err != nil {
			break
		}
		values = append(values, b)
	}
	iterationError, closeError := rows.Err(), rows.Close()
	if err != nil || iterationError != nil || closeError != nil {
		return errors.Join(err, iterationError, closeError)
	}
	for _, b := range values {
		var p TargetPreference
		if err = json.Unmarshal([]byte(b.body), &p); err != nil {
			return err
		}
		if p.LibraryID != 0 {
			continue
		}
		p.LibraryID = t.LibraryID
		p.CreateLibrary = false
		p.Revision++
		p.UpdatedAt = now()
		if _, err = tx.ExecContext(ctx, "UPDATE acquisition_target_preferences SET body=? WHERE user_id=? AND source_key=? AND mode=? AND content_type=? AND last_request_id=? AND body=?", collectionJSON(p), b.userID, p.SourceID, p.Mode, p.ContentType, t.RequestID, b.body); err != nil {
			return err
		}
	}
	return nil
}

// bindDownloadTargetPreferences 与下载库首次绑定或复用确认同事务更新原意图偏好，覆盖RSS和搜种别名但保留后来选择。
func bindDownloadTargetPreferences(ctx context.Context, tx *sql.Tx, d downloadRecord, libraryID int64) error {
	rows, err := tx.QueryContext(ctx, "SELECT p.user_id,p.source_key,p.mode,p.content_type,p.body,p.last_request_id FROM acquisition_target_preferences p WHERE p.last_request_id<>'' AND p.last_request_id IN (SELECT request_id FROM download_operations WHERE download_id=? AND kind='add' UNION SELECT request_id FROM collection_tasks WHERE download_id=? OR id=? UNION SELECT json_extract(plan,'$.targetPreferenceRequest') FROM collection_tasks WHERE download_id=? OR id=?)", d.ID, d.ID, d.RequestID, d.ID, d.RequestID)
	if err != nil {
		return err
	}
	type binding struct {
		userID  int64  // 原偏好所属账号。
		source  string // 原偏好来源键。
		mode    string // 原偏好获取模式。
		kind    string // 原偏好媒体类型。
		body    string // CAS使用的原始快照。
		request string // 不变原接受意图编号。
	}
	values := []binding{}
	for rows.Next() {
		var b binding
		if err = rows.Scan(&b.userID, &b.source, &b.mode, &b.kind, &b.body, &b.request); err != nil {
			break
		}
		values = append(values, b)
	}
	iterationError, closeError := rows.Err(), rows.Close()
	if err != nil || iterationError != nil || closeError != nil {
		return errors.Join(err, iterationError, closeError)
	}
	for _, b := range values {
		var p TargetPreference
		if err = json.Unmarshal([]byte(b.body), &p); err != nil {
			return err
		}
		if p.LibraryID != 0 || p.ContentType != d.ContentType {
			continue
		}
		p.LibraryID = libraryID
		p.CreateLibrary = false
		p.Revision++
		p.UpdatedAt = now()
		if _, err = tx.ExecContext(ctx, "UPDATE acquisition_target_preferences SET body=? WHERE user_id=? AND source_key=? AND mode=? AND content_type=? AND last_request_id=? AND body=?", collectionJSON(p), b.userID, b.source, b.mode, b.kind, b.request, b.body); err != nil {
			return err
		}
	}
	return nil
}
