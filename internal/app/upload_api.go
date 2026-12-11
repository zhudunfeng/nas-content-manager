package app

import (
	"crypto/rand"
	"crypto/sha256"
	"database/sql"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"golang.org/x/text/cases"
	"net/http"
	"path/filepath"
	"sort"
	"strconv"
	"strings"
	"time"
)

// uploadRoutes 注册精确管理路由，成员默认拒绝。
func (a *App) uploadRoutes(mux *http.ServeMux) {
	m := a.uploads
	mux.HandleFunc("GET /api/uploads/settings", a.auth(m.getSettings))
	mux.HandleFunc("PUT /api/uploads/settings", a.auth(m.putSettings))
	for pattern, handler := range map[string]http.HandlerFunc{
		"GET /api/uploads/capabilities": m.capabilities, "POST /api/uploads/targets": m.prepareTarget,
		"POST /api/uploads": m.create, "GET /api/uploads": m.list, "GET /api/uploads/{id}": m.detail,
		"PUT /api/uploads/{id}/manifest/{page}": m.manifest, "POST /api/uploads/{id}/seal": m.seal,
		"GET /api/uploads/{id}/files": m.listFiles, "GET /api/uploads/{id}/files/{fileId}/parts": m.listParts,
		"GET /api/uploads/{id}/items":                        m.listItems,
		"PUT /api/uploads/{id}/files/{fileId}/parts/{index}": m.receive,
		"POST /api/uploads/{id}/complete":                    m.action, "POST /api/uploads/{id}/cancel": m.action,
		"POST /api/uploads/{id}/retry-processing": m.action, "POST /api/uploads/{id}/retry-import": m.action,
	} {
		mux.HandleFunc(pattern, a.auth(handler))
	}
}

// targets 仅返回存在的受管库，删除过的目标不会被自动重建。
func (m *uploadManager) targets(r *http.Request) ([]uploadTarget, error) {
	rows, err := m.app.db.QueryContext(r.Context(), "SELECT t.id,t.content_type,t.library_id,l.name FROM upload_targets t JOIN libraries l ON l.id=t.library_id WHERE t.root=? ORDER BY t.content_type", m.app.config.Uploads.Root)
	if err != nil {
		return nil, err
	}
	defer rows.Close()
	out := []uploadTarget{}
	for rows.Next() {
		var t uploadTarget
		if err = rows.Scan(&t.ID, &t.ContentType, &t.LibraryID, &t.DisplayName); err != nil {
			return nil, err
		}
		out = append(out, t)
	}
	return out, rows.Err()
}

// capabilities 读取能力和限制，不产生目录或媒体库。
func (m *uploadManager) capabilities(w http.ResponseWriter, r *http.Request) {
	c := m.app.config.Uploads
	reason := m.availabilityReason()
	targets, err := m.targets(r)
	if err != nil {
		fail(w, 500, "读取上传目标失败")
		return
	}
	respondUpload(w, 200, map[string]any{"enabled": m.enabled.Load() && reason == "", "reason": reason, "chunkBytes": c.ChunkBytes, "maxFileBytes": c.MaxFileBytes, "maxBatchBytes": c.MaxBatchBytes, "maxFiles": c.MaxFiles, "maxConcurrency": 2, "targets": targets, "supportedTypes": []string{"video", "comic", "novel", "image"}})
}

// prepareTarget 按显式确认创建独占类型目录与媒体库，不接管未知同路径库。
func (m *uploadManager) prepareTarget(w http.ResponseWriter, r *http.Request) {
	var in struct {
		RequestID   string `json:"requestId"`   // 同一操作的稳定幂等编号。
		ContentType string `json:"contentType"` // 本批媒体类型。
	}
	if !decodeUploadJSON(w, r, &in) {
		return
	}
	m.commitGate.RLock()
	defer m.commitGate.RUnlock()
	if !validDownloadUUID(in.RequestID) || !uploadKind(in.ContentType) {
		fail(w, 400, "上传目标参数无效")
		return
	}
	m.mu.Lock()
	defer m.mu.Unlock()
	if err := m.checkRoot(nil); err != nil {
		fail(w, 503, err.Error())
		return
	}
	var t uploadTarget
	var rootIdentity string
	err := m.app.db.QueryRowContext(r.Context(), "SELECT id,content_type,library_id,root_identity FROM upload_targets WHERE root=? AND content_type=?", m.app.config.Uploads.Root, in.ContentType).Scan(&t.ID, &t.ContentType, &t.LibraryID, &rootIdentity)
	t.DisplayName = "本地上传 · " + map[string]string{"video": "视频", "comic": "漫画", "novel": "小说", "image": "图片"}[in.ContentType]
	if err == nil {
		var exists int
		if rootIdentity != m.identity || m.app.db.QueryRowContext(r.Context(), "SELECT 1 FROM libraries WHERE id=? AND type=? AND path=?", t.LibraryID, t.ContentType, filepath.Join(m.app.config.Uploads.Root, "complete", in.ContentType)).Scan(&exists) != nil {
			fail(w, 409, "原上传目标已删除或变化，请先恢复配置")
			return
		}
		respondUpload(w, 200, map[string]any{"target": t})
		return
	}
	if err != sql.ErrNoRows {
		fail(w, 500, "读取上传目标失败")
		return
	}
	if err = uploadMkdir(m.root, "complete/"+in.ContentType); err != nil {
		fail(w, 503, "上传目录不可写")
		return
	}
	path := filepath.Join(m.app.config.Uploads.Root, "complete", in.ContentType)
	var unknown int
	if m.app.db.QueryRowContext(r.Context(), "SELECT COUNT(*) FROM libraries WHERE path=?", path).Scan(&unknown) != nil || unknown != 0 {
		fail(w, 409, "该路径已有非本功能管理的媒体库")
		return
	}
	tx, err := m.app.db.BeginTx(r.Context(), nil)
	if err != nil {
		fail(w, 500, "准备上传目标失败")
		return
	}
	defer tx.Rollback()
	res, err := tx.ExecContext(r.Context(), "INSERT INTO libraries(name,type,path) VALUES(?,?,?)", t.DisplayName, in.ContentType, path)
	if err == nil {
		t.LibraryID, err = res.LastInsertId()
	}
	t.ID = rand.Text()
	t.ContentType = in.ContentType
	if err == nil {
		_, err = tx.ExecContext(r.Context(), "INSERT INTO upload_targets(id,content_type,library_id,root,root_identity,created_at) VALUES(?,?,?,?,?,?)", t.ID, t.ContentType, t.LibraryID, m.app.config.Uploads.Root, m.identity, now())
	}
	if err != nil || tx.Commit() != nil {
		fail(w, 500, "准备上传目标失败")
		return
	}
	m.app.logger.Info("本地上传目标已准备", "type", t.ContentType, "libraryId", t.LibraryID)
	respondUpload(w, 201, map[string]any{"target": t})
}

// create 持久化不可变创建意图，相同账号与请求编号幂等。
func (m *uploadManager) create(w http.ResponseWriter, r *http.Request) {
	var in struct {
		RequestID   string `json:"requestId"`   // 同一操作的稳定幂等编号。
		TargetID    string `json:"targetId"`    // 服务端目标编号。
		ContentType string `json:"contentType"` // 本批媒体类型。
		FileCount   int    `json:"fileCount"`   // 本批声明文件数。
		TotalBytes  int64  `json:"totalBytes"`  // 本批声明总字节。
		Title       string `json:"title"`       // 本批展示名称。
	}
	if !decodeUploadJSON(w, r, &in) {
		return
	}
	m.commitGate.RLock()
	defer m.commitGate.RUnlock()
	c := m.app.config.Uploads
	if !validDownloadUUID(in.RequestID) || !uploadKind(in.ContentType) || in.FileCount < 1 || in.FileCount > c.MaxFiles || in.TotalBytes < int64(in.FileCount) || in.TotalBytes > c.MaxBatchBytes || len(in.Title) > 512 || strings.TrimSpace(in.Title) == "" {
		fail(w, 400, "上传文件数量、总大小、名称或类型无效")
		return
	}
	intent := uploadDigest(in)
	m.mu.Lock()
	defer m.mu.Unlock()
	existing, err := scanUpload(m.app.db.QueryRowContext(r.Context(), "SELECT "+uploadColumns+" FROM uploads WHERE owner_id=? AND request_id=?", currentUser(r).ID, in.RequestID))
	if err == nil {
		if existing.intent != intent {
			fail(w, 409, "请求编号已绑定其他上传计划")
			return
		}
		respondUpload(w, 200, map[string]any{"upload": existing})
		return
	}
	if err != sql.ErrNoRows {
		fail(w, 500, "读取上传状态失败")
		return
	}
	if err = m.checkRoot(nil); err != nil {
		fail(w, 503, err.Error())
		return
	}
	var library int64
	var identity string
	if m.app.db.QueryRowContext(r.Context(), "SELECT library_id,root_identity FROM upload_targets WHERE id=? AND root=? AND content_type=?", in.TargetID, c.Root, in.ContentType).Scan(&library, &identity) != nil || identity != m.identity {
		fail(w, 400, "请选择有效上传目标")
		return
	}
	var total, own int
	if m.app.db.QueryRowContext(r.Context(), "SELECT COUNT(*),COALESCE(SUM(CASE WHEN owner_id=? THEN 1 ELSE 0 END),0) FROM uploads WHERE state NOT IN ('published','cancelled','expired')", currentUser(r).ID).Scan(&total, &own) != nil {
		fail(w, 500, "读取上传限额失败")
		return
	}
	if total >= c.MaxActive || own >= c.MaxActivePerUser {
		fail(w, 429, "活动上传任务较多，请先完成或取消已有任务")
		return
	}
	if err = m.capacity(r.Context(), 2*in.TotalBytes+int64(c.MaxReceivers)*c.ChunkBytes, ""); err != nil {
		fail(w, 507, err.Error())
		return
	}
	id := newUploadID()
	created := now()
	u := Upload{ID: id, ContentType: in.ContentType, Title: in.Title, TargetID: in.TargetID, LibraryID: library, State: "manifesting", ImportState: "pending", Revision: 1, FileCount: in.FileCount, TotalBytes: in.TotalBytes, ChunkBytes: c.ChunkBytes, CreatedAt: created, UpdatedAt: created, ItemIDs: []int64{}, owner: currentUser(r).ID, root: c.Root, rootIdentity: m.identity}
	u.ExpiresAt = m.deadline(created)
	if err = m.writable(r.Context(), u); err != nil {
		fail(w, uploadConflictStatus(err), err.Error())
		return
	}
	_, err = m.app.db.ExecContext(r.Context(), `INSERT INTO uploads(id,owner_id,request_id,intent,target_id,library_id,content_type,title,root,root_identity,state,file_count,total_bytes,chunk_bytes,expires_at,reserved_bytes,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,'manifesting',?,?,?,?,?,?,?)`, id, u.owner, in.RequestID, intent, in.TargetID, library, in.ContentType, in.Title, c.Root, m.identity, in.FileCount, in.TotalBytes, c.ChunkBytes, u.ExpiresAt, 2*in.TotalBytes, created, created)
	if err != nil {
		fail(w, 500, "建立上传会话失败")
		return
	}
	m.app.logger.Info("本地上传会话已建立", "uploadId", id, "type", in.ContentType, "files", in.FileCount, "bytes", in.TotalBytes)
	respondUpload(w, 201, map[string]any{"upload": u})
}

// newUploadID 生成与其他受管领域一致的随机UUID。
func newUploadID() string {
	b := make([]byte, 16)
	_, _ = rand.Read(b)
	b[6] = b[6]&15 | 64
	b[8] = b[8]&63 | 128
	s := hex.EncodeToString(b)
	return s[:8] + "-" + s[8:12] + "-" + s[12:16] + "-" + s[16:20] + "-" + s[20:]
}

// manifest 按有界分页登记文件与碰撞键，网络解析后才进入短事务。
func (m *uploadManager) manifest(w http.ResponseWriter, r *http.Request) {
	var in struct {
		Files []struct {
			ClientFileID   string `json:"clientFileId"`   // 客户端稳定文件编号。
			RelativePath   string `json:"relativePath"`   // 经检查的相对路径。
			SizeBytes      int64  `json:"sizeBytes"`      // 原文件精确字节数。
			LastModifiedMs int64  `json:"lastModifiedMs"` // 本地修改时间提示。
		} `json:"files"` // 本页有界文件清单。
	}
	if !decodeUploadJSON(w, r, &in) {
		return
	}
	m.commitGate.RLock()
	defer m.commitGate.RUnlock()
	u, ok := m.request(w, r)
	if !ok {
		return
	}
	unlock := m.lock(u.ID)
	defer unlock()
	u, _ = m.byID(r.Context(), u.ID)
	page, err := strconv.Atoi(r.PathValue("page"))
	if err != nil || page < 0 || strconv.Itoa(page) != r.PathValue("page") || len(in.Files) < 1 || len(in.Files) > 64 {
		fail(w, 400, "文件清单页参数无效")
		return
	}
	hash := uploadDigest(in)
	var old string
	err = m.app.db.QueryRowContext(r.Context(), "SELECT hash FROM upload_manifest_pages WHERE upload_id=? AND page=?", u.ID, page).Scan(&old)
	if err == nil {
		if old != hash {
			fail(w, 409, "同一清单页不能变更")
			return
		}
		files, e := m.allFiles(r.Context(), u.ID)
		if e != nil {
			fail(w, 500, "读取清单失败")
			return
		}
		wanted := map[string]bool{}
		for _, f := range in.Files {
			wanted[f.ClientFileID] = true
		}
		pageFiles := []UploadFile{}
		for _, f := range files {
			if wanted[f.ClientFileID] {
				// 清单页重放返回冻结映射，后续确认和合并字段不能使原响应膨胀。
				f.ConfirmedBytes, f.SHA256 = 0, ""
				pageFiles = append(pageFiles, f)
			}
		}
		respondUpload(w, 200, map[string]any{"files": pageFiles})
		return
	}
	if err != sql.ErrNoRows {
		fail(w, 500, "读取清单页失败")
		return
	}
	if u.State != "manifesting" {
		fail(w, 409, "文件清单已经封存")
		return
	}
	if err = m.writable(r.Context(), u); err != nil {
		fail(w, uploadConflictStatus(err), err.Error())
		return
	}
	files := []UploadFile{}
	for _, f := range in.Files {
		path, pe := uploadPath(f.RelativePath)
		if pe != nil || len(f.ClientFileID) < 1 || len(f.ClientFileID) > 128 || strings.ContainsAny(f.ClientFileID, "\x00\r\n") || f.LastModifiedMs < 0 || !uploadFileLimit(u.ContentType, path, f.SizeBytes, m.app.config.Uploads.MaxFileBytes) {
			fail(w, 400, "文件名称、格式或大小不符合阅读和上传限制")
			return
		}
		files = append(files, UploadFile{ID: newUploadID(), ClientFileID: f.ClientFileID, RelativePath: path, SizeBytes: f.SizeBytes, LastModifiedMs: f.LastModifiedMs, PartCount: (f.SizeBytes + u.ChunkBytes - 1) / u.ChunkBytes})
	}
	// 清单登记必须完整返回稳定映射；超预算在任何数据库变更前要求客户端缩小本页。
	response, err := encodeUploadResponse(map[string]any{"files": files})
	if err != nil || len(response) > uploadControlResponseBytes {
		fail(w, 413, "文件清单响应超过64KiB，请减少本页文件数")
		return
	}
	tx, err := m.app.db.BeginTx(r.Context(), nil)
	if err != nil {
		fail(w, 500, "登记文件清单失败")
		return
	}
	defer tx.Rollback()
	var pages, count int
	var bytes int64
	if tx.QueryRowContext(r.Context(), "SELECT COUNT(*) FROM upload_manifest_pages WHERE upload_id=?", u.ID).Scan(&pages) != nil || pages != page {
		fail(w, 409, "请按顺序登记文件清单页")
		return
	}
	if tx.QueryRowContext(r.Context(), "SELECT COUNT(*),COALESCE(SUM(size_bytes),0) FROM upload_files WHERE upload_id=?", u.ID).Scan(&count, &bytes) != nil {
		fail(w, 500, "读取清单失败")
		return
	}
	for _, f := range files {
		count++
		bytes += f.SizeBytes
		if count > u.FileCount || bytes > u.TotalBytes {
			fail(w, 400, "文件清单超过声明总量")
			return
		}
		_, err = tx.ExecContext(r.Context(), "INSERT INTO upload_files(id,upload_id,client_file_id,relative_path,path_key,size_bytes,last_modified_ms,part_count) VALUES(?,?,?,?,?,?,?,?)", f.ID, u.ID, f.ClientFileID, f.RelativePath, strings.ToLower(normPath(f.RelativePath)), f.SizeBytes, f.LastModifiedMs, f.PartCount)
		if err != nil {
			fail(w, 409, "文件路径或编号重复，请检查大小写与目录名称")
			return
		}
	}
	_, err = tx.ExecContext(r.Context(), "INSERT INTO upload_manifest_pages(upload_id,page,hash) VALUES(?,?,?)", u.ID, page, hash)
	if err != nil || tx.Commit() != nil {
		fail(w, 500, "登记文件清单失败")
		return
	}
	respondUpload(w, 201, map[string]any{"files": files})
}

// normPath 归一化碰撞键，此前路径已要求NFC字面一致。
func normPath(path string) string { return cases.Fold().String(path) }

// seal 把文件清单一次性封存并准备片目录，拒绝父子文件冲突。
func (m *uploadManager) seal(w http.ResponseWriter, r *http.Request) {
	var in struct {
		Revision     int64  `json:"revision"`     // 预期控制版本。
		ManifestHash string `json:"manifestHash"` // 规范清单SHA256。
	}
	if !decodeUploadJSON(w, r, &in) {
		return
	}
	m.commitGate.RLock()
	defer m.commitGate.RUnlock()
	u, ok := m.request(w, r)
	if !ok {
		return
	}
	unlock := m.lock(u.ID)
	defer unlock()
	u, _ = m.byID(r.Context(), u.ID)
	if u.State != "manifesting" {
		if u.manifestHash != in.ManifestHash {
			fail(w, 409, "封存清单摘要不一致")
			return
		}
		respondUpload(w, 200, map[string]any{"upload": u})
		return
	}
	if u.State != "manifesting" || u.Revision != in.Revision {
		fail(w, 409, "上传状态已变化")
		return
	}
	if err := m.writable(r.Context(), u); err != nil {
		fail(w, uploadConflictStatus(err), err.Error())
		return
	}
	files, err := m.allFiles(r.Context(), u.ID)
	if err != nil {
		fail(w, 500, "读取文件清单失败")
		return
	}
	var total int64
	seen := map[string]bool{}
	for _, f := range files {
		total += f.SizeBytes
		seen[normPath(f.RelativePath)] = true
	}
	if len(files) != u.FileCount || total != u.TotalBytes {
		fail(w, 409, "文件清单数量或总大小未完整登记")
		return
	}
	for _, f := range files {
		for parent := filepath.ToSlash(filepath.Dir(filepath.FromSlash(f.RelativePath))); parent != "."; parent = filepath.ToSlash(filepath.Dir(parent)) {
			if seen[normPath(parent)] {
				fail(w, 409, "清单中文件和目录名称冲突")
				return
			}
		}
	}
	sort.Slice(files, func(i, j int) bool { return files[i].ClientFileID < files[j].ClientFileID })
	sum := sha256.New()
	for _, f := range files {
		_, _ = fmt.Fprintf(sum, "%s\x00%s\x00%d\x00%d\n", f.ClientFileID, f.RelativePath, f.SizeBytes, f.LastModifiedMs)
	}
	hash := hex.EncodeToString(sum.Sum(nil))
	if in.ManifestHash != hash {
		fail(w, 409, "封存清单摘要不一致")
		return
	}
	// 正确清单才可独占创建暂存目录；原真实目录身份跨重启保存，未知目录不会接管。
	if err = m.prepareStaging(u); err != nil {
		fail(w, 409, "上传暂存归属无法确认，请核对目录后重新建立任务")
		return
	}
	_, err = m.app.db.ExecContext(r.Context(), "UPDATE uploads SET state='receiving',manifest_hash=?,revision=revision+1,updated_at=? WHERE id=? AND state='manifesting'", hash, now(), u.ID)
	if err != nil {
		fail(w, 500, "封存清单失败")
		return
	}
	u, _ = m.byID(r.Context(), u.ID)
	respondUpload(w, 200, map[string]any{"upload": u})
}

// list 只分页返回当前所有者，不泄露其他管理员的上传。
func (m *uploadManager) list(w http.ResponseWriter, r *http.Request) {
	limit, ok := pagination(r, 100)
	if !ok {
		fail(w, 400, "分页参数无效")
		return
	}
	rows, err := m.app.db.QueryContext(r.Context(), "SELECT "+uploadColumns+" FROM uploads WHERE owner_id=? AND id>? ORDER BY id LIMIT ?", currentUser(r).ID, r.URL.Query().Get("cursor"), limit)
	if err != nil {
		fail(w, 500, "读取上传列表失败")
		return
	}
	out := []Upload{}
	for rows.Next() {
		u, e := scanUpload(rows)
		if e != nil {
			err = e
			break
		}
		out = append(out, u)
	}
	if err == nil {
		err = rows.Err()
	}
	rows.Close()
	if err != nil {
		fail(w, 500, "读取上传列表失败")
		return
	}
	full := len(out) == limit
	count := len(out)
	out, err = uploadResponsePage(out)
	if err != nil {
		fail(w, 500, "上传列表超过安全预算")
		return
	}
	next := ""
	if len(out) > 0 && (full || len(out) < count) {
		next = out[len(out)-1].ID
	}
	respondUpload(w, 200, map[string]any{"uploads": out, "nextCursor": next})
}

// detail 返回真实状态，后台入库轮询与媒体浏览互不替代。
func (m *uploadManager) detail(w http.ResponseWriter, r *http.Request) {
	u, ok := m.request(w, r)
	if ok {
		respondUpload(w, 200, map[string]any{"upload": u})
	}
}

// listItems 按偏移分页返回真实覆盖条目，避免大批上传详情变成无界响应。
func (m *uploadManager) listItems(w http.ResponseWriter, r *http.Request) {
	u, ok := m.request(w, r)
	if !ok {
		return
	}
	limit, ok := pagination(r, 100)
	if !ok {
		fail(w, 400, "分页参数无效")
		return
	}
	offset := 0
	if cursor := r.URL.Query().Get("cursor"); cursor != "" {
		var err error
		offset, err = strconv.Atoi(cursor)
		if err != nil || offset < 0 || offset > 10000 || strconv.Itoa(offset) != cursor {
			fail(w, 400, "条目游标无效")
			return
		}
	}
	var text string
	var ids []int64
	if m.app.db.QueryRowContext(r.Context(), "SELECT item_ids FROM uploads WHERE id=?", u.ID).Scan(&text) != nil || json.Unmarshal([]byte(text), &ids) != nil {
		fail(w, 500, "读取入库条目失败")
		return
	}
	if offset > len(ids) {
		fail(w, 400, "条目游标越界")
		return
	}
	end := min(offset+limit, len(ids))
	page := ids[offset:end]
	if page == nil {
		page = []int64{}
	}
	next := ""
	if end < len(ids) {
		next = strconv.Itoa(end)
	}
	respondUpload(w, 200, map[string]any{"itemIds": page, "nextCursor": next, "total": len(ids)})
}

// listFiles 返回有界清单，可用于刷新后重新选择源文件。
func (m *uploadManager) listFiles(w http.ResponseWriter, r *http.Request) {
	u, ok := m.request(w, r)
	if !ok {
		return
	}
	limit, ok := pagination(r, 100)
	if !ok {
		fail(w, 400, "分页参数无效")
		return
	}
	files, err := m.files(r.Context(), u.ID, r.URL.Query().Get("cursor"), limit)
	if err != nil {
		fail(w, 500, "读取上传文件失败")
		return
	}
	full := len(files) == limit
	count := len(files)
	files, err = uploadResponsePage(files)
	if err != nil {
		fail(w, 500, "上传文件页超过安全预算")
		return
	}
	next := ""
	if len(files) > 0 && (full || len(files) < count) {
		next = files[len(files)-1].ID
	}
	respondUpload(w, 200, map[string]any{"files": files, "nextCursor": next})
}

// listParts 按确切服务端文件归属返回确认摘要，游标是最后确认的序号。
func (m *uploadManager) listParts(w http.ResponseWriter, r *http.Request) {
	u, ok := m.request(w, r)
	if !ok {
		return
	}
	limit, ok := pagination(r, 256)
	if !ok {
		fail(w, 400, "分页参数无效")
		return
	}
	after := int64(-1)
	if text := r.URL.Query().Get("cursor"); text != "" {
		var err error
		after, err = strconv.ParseInt(text, 10, 64)
		if err != nil || after < 0 {
			fail(w, 400, "分片游标无效")
			return
		}
	}
	var exists int
	if m.app.db.QueryRowContext(r.Context(), "SELECT 1 FROM upload_files WHERE id=? AND upload_id=?", r.PathValue("fileId"), u.ID).Scan(&exists) != nil {
		fail(w, 404, "上传文件不存在")
		return
	}
	rows, err := m.app.db.QueryContext(r.Context(), "SELECT part_index,size_bytes,sha256 FROM upload_parts WHERE file_id=? AND part_index>? ORDER BY part_index LIMIT ?", r.PathValue("fileId"), after, limit)
	if err != nil {
		fail(w, 500, "读取分片失败")
		return
	}
	parts := []uploadPart{}
	for rows.Next() {
		var p uploadPart
		if err = rows.Scan(&p.Index, &p.SizeBytes, &p.SHA256); err != nil {
			break
		}
		parts = append(parts, p)
	}
	if err == nil {
		err = rows.Err()
	}
	rows.Close()
	if err != nil {
		fail(w, 500, "读取分片失败")
		return
	}
	next := ""
	if len(parts) == limit {
		next = strconv.FormatInt(parts[len(parts)-1].Index, 10)
	}
	respondUpload(w, 200, map[string]any{"parts": parts, "nextCursor": next})
}

// action 用同会话锁线性化完成、取消和重试，重复完成不会重新发布。
func (m *uploadManager) action(w http.ResponseWriter, r *http.Request) {
	var in struct {
		Revision  int64  `json:"revision"`  // 预期控制版本。
		RequestID string `json:"requestId"` // 同一操作的稳定幂等编号。
	}
	if !decodeUploadJSON(w, r, &in) {
		return
	}
	m.commitGate.RLock()
	defer m.commitGate.RUnlock()
	if !validDownloadUUID(in.RequestID) {
		fail(w, 400, "操作请求编号无效")
		return
	}
	u, ok := m.request(w, r)
	if !ok {
		return
	}
	unlock := m.lock(u.ID)
	defer unlock()
	u, _ = m.byID(r.Context(), u.ID)
	action := r.URL.Path[strings.LastIndex(r.URL.Path, "/")+1:]
	if action != "cancel" && !m.enabled.Load() {
		fail(w, 503, errUploadDisabled.Error())
		return
	}
	if action == "complete" && (u.State == "processing" || u.State == "publishing" || u.State == "published") || action == "cancel" && (u.State == "cancelled" || u.State == "expired" || u.State == "published") {
		respondUpload(w, 200, map[string]any{"upload": u})
		return
	}
	if u.Revision != in.Revision {
		fail(w, 409, "上传状态已变化，请刷新后重试")
		return
	}
	state := u.State
	importState := u.ImportState
	switch action {
	case "cancel":
		if u.State == "publishing" {
			fail(w, 409, "正在核对发布结果，请稍后刷新")
			return
		}
		state = "cancelling"
	case "complete":
		if u.State != "receiving" || u.ConfirmedBytes != u.TotalBytes {
			fail(w, 409, "分片尚未完整确认")
			return
		}
		state = "processing"
	case "retry-processing":
		if u.State != "failed" && u.State != "blocked" {
			fail(w, 409, "当前任务不能重试整理")
			return
		}
		if u.Stage == "publishing" {
			state = "publishing"
		} else if u.ConfirmedBytes == u.TotalBytes {
			state = "processing"
		} else {
			state = "receiving"
		}
	case "retry-import":
		if u.State != "published" || u.ImportState != "failed" {
			fail(w, 409, "当前任务无需重试入库")
			return
		}
		importState = "pending"
	default:
		fail(w, 400, "上传操作无效")
		return
	}
	if action != "cancel" {
		if err := m.writable(r.Context(), u); err != nil {
			fail(w, uploadConflictStatus(err), err.Error())
			return
		}
		if end, e := time.Parse(time.RFC3339Nano, u.ExpiresAt); e == nil && time.Now().After(end) && u.State != "published" {
			fail(w, 410, "上传会话已过期")
			return
		}
	}
	_, err := m.app.db.ExecContext(r.Context(), "UPDATE uploads SET state=?,import_state=?,stage='',error='',revision=revision+1,updated_at=? WHERE id=? AND revision=?", state, importState, now(), u.ID, u.Revision)
	if err != nil {
		fail(w, 500, "上传操作未能确认，请刷新")
		return
	}
	if action == "cancel" {
		m.mu.Lock()
		cancel := m.workCancels[u.ID]
		m.mu.Unlock()
		if cancel != nil {
			cancel()
		}
	}
	m.notify()
	u, _ = m.byID(r.Context(), u.ID)
	respondUpload(w, 202, map[string]any{"upload": u})
}
