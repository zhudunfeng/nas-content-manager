package app

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"time"
)

// uploadBinaryPath 只识别精确UUID/规范片号路由，不能放宽相邻JSON接口。
func uploadBinaryPath(r *http.Request) bool {
	if r.Method != http.MethodPut {
		return false
	}
	p := strings.Split(strings.TrimPrefix(r.URL.Path, "/api/uploads/"), "/")
	if !strings.HasPrefix(r.URL.Path, "/api/uploads/") || len(p) != 5 || !validDownloadUUID(p[0]) || p[1] != "files" || !validDownloadUUID(p[2]) || p[3] != "parts" {
		return false
	}
	n, err := strconv.ParseInt(p[4], 10, 64)
	return err == nil && n >= 0 && strconv.FormatInt(n, 10) == p[4]
}

// startUploads 安装单个可取消后台整理器，存储异常仅关闭上传能力。
func (a *App) startUploads() {
	c := &a.config.Uploads
	if c.ChunkBytes == 0 {
		defaults, _ := loadUploadConfig(newConfigSource(func(string) string { return "" }))
		enabled, root, automatic, explicit := c.Enabled, c.Root, c.AutomaticRoot, c.EnabledExplicit
		*c = defaults
		c.Enabled, c.Root, c.AutomaticRoot, c.EnabledExplicit = enabled, root, automatic, explicit
	}
	if c.Root == "" {
		c.Root, c.AutomaticRoot = a.config.DataDir+"-uploads", true
	}
	m := &uploadManager{app: a, locks: make(map[string]*uploadLock), active: make(map[string]int), workCancels: make(map[string]context.CancelFunc), receivers: make(chan struct{}, c.MaxReceivers), wake: make(chan struct{}, 1)}
	a.uploads = m
	m.loadSettings()
	if m.enabled.Load() {
		m.activateRoot()
	}
	a.wg.Add(1)
	go func() {
		defer a.wg.Done()
		ticker := time.NewTicker(2 * time.Second)
		defer ticker.Stop()
		m.cycle()
		for {
			select {
			case <-a.ctx.Done():
				return
			case <-ticker.C:
			case <-m.wake:
			}
			m.cycle()
		}
	}()
}

// close 在请求和工作线程全部退出后释放固定根句柄。
func (m *uploadManager) close() {
	if m != nil && m.root != nil {
		_ = m.root.Close()
	}
}

// openRoot 只接管安全空目录或带原身份标记的目录，仅默认相邻根允许创建。
func (m *uploadManager) openRoot() (result error) {
	c := m.app.config
	root := c.Uploads.Root
	for ancestor := root; ; ancestor = filepath.Dir(ancestor) {
		info, e := os.Lstat(ancestor)
		if ancestor == root && c.Uploads.AutomaticRoot && os.IsNotExist(e) {
			continue
		}
		if e != nil || !info.IsDir() || isSnapshotReparsePoint(info) {
			return fmt.Errorf("上传根目录链包含链接或特殊目录")
		}
		if filepath.Dir(ancestor) == ancestor {
			break
		}
	}
	mounts, err := loadDownloadMounts()
	if err != nil {
		return fmt.Errorf("无法核对上传卷挂载隔离")
	}
	protected := append([]string{c.DataDir, c.BackupDir, c.Downloads.Root, c.Collection.ReadRoot}, c.MediaRoots...)
	historicalCollection, e := m.app.collectionHistoricalRoots(m.app.ctx)
	if e != nil {
		return fmt.Errorf("无法核对历史获取目录")
	}
	protected = append(protected, historicalCollection...)
	rows, err := m.app.db.QueryContext(m.app.ctx, "SELECT DISTINCT root FROM upload_targets UNION SELECT DISTINCT root FROM uploads")
	if err != nil {
		return fmt.Errorf("无法核对上传根历史")
	}
	for rows.Next() {
		var previous string
		if rows.Scan(&previous) != nil {
			err = fmt.Errorf("上传根历史损坏")
			break
		}
		if downloadPathKey(previous) != downloadPathKey(root) {
			protected = append(protected, previous)
		}
	}
	err = errors.Join(err, rows.Err(), rows.Close())
	if err != nil {
		return fmt.Errorf("无法核对上传根历史")
	}
	for _, other := range protected {
		if other == "" {
			continue
		}
		resolved, e := filepath.EvalSymlinks(other)
		if e != nil {
			resolved = other
		}
		if recycleWithin(mounts, root, resolved) || recycleWithin(mounts, resolved, root) {
			return fmt.Errorf("上传根与媒体、数据、备份或获取目录重叠")
		}
	}
	if c.Uploads.AutomaticRoot {
		// 仅创建单个默认子目录，先完成保护路径核对，不能递归创建任意配置路径。
		parent, e := os.OpenRoot(filepath.Dir(root))
		if e != nil {
			return fmt.Errorf("默认上传目录的上级目录不可访问")
		}
		e = parent.Mkdir(filepath.Base(root), 0700)
		parent.Close()
		if e != nil && !os.IsExist(e) {
			return fmt.Errorf("默认上传目录不可创建，请配置专属可写目录")
		}
	}
	canonical, err := filepath.EvalSymlinks(root)
	if err != nil || downloadPathKey(canonical) != downloadPathKey(root) {
		return fmt.Errorf("上传根必须是现有且无链接的专属目录")
	}
	handle, err := os.OpenRoot(root)
	if err != nil {
		return fmt.Errorf("无法打开上传根")
	}
	m.root = handle
	defer func() {
		if result != nil {
			_ = handle.Close()
			m.root, m.identity = nil, ""
		}
	}()
	file, err := handle.Open(".")
	if err != nil {
		return fmt.Errorf("无法读取上传根身份")
	}
	m.identity, err = recycleIdentity(file, false)
	file.Close()
	if err != nil {
		return fmt.Errorf("上传卷不支持稳定目录身份")
	}
	marker := ".qiku-upload-root.json"
	var saved struct {
		Version  int    `json:"version"`  // 受管根标记格式。
		Identity string `json:"identity"` // 原卷目录身份。
	}
	if marked, e := handle.Open(marker); e == nil {
		data, re := io.ReadAll(io.LimitReader(marked, 1025))
		marked.Close()
		if re != nil || len(data) > 1024 || json.Unmarshal(data, &saved) != nil || saved.Version != 1 || saved.Identity != m.identity {
			return fmt.Errorf("上传根归属标记与卷身份不一致")
		}
	} else if os.IsNotExist(e) {
		dir, oe := handle.Open(".")
		if oe != nil {
			return fmt.Errorf("无法预检上传目录")
		}
		names, re := dir.Readdirnames(1)
		dir.Close()
		if re != nil && re != io.EOF {
			return fmt.Errorf("无法预检上传目录")
		}
		if len(names) != 0 {
			return fmt.Errorf("上传根不是空目录，不能接管未知文件")
		}
		data, _ := json.Marshal(map[string]any{"version": 1, "identity": m.identity})
		out, we := handle.OpenFile(marker, os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0600)
		if we != nil {
			return fmt.Errorf("上传根不可写")
		}
		_, we = out.Write(data)
		we = errors.Join(we, out.Sync(), out.Close())
		if we != nil {
			return fmt.Errorf("上传根归属标记未持久化")
		}
	} else {
		return fmt.Errorf("上传根归属标记不可读")
	}
	if err = uploadMkdir(handle, "staging"); err == nil {
		err = uploadMkdir(handle, "complete")
	}
	if err != nil {
		return fmt.Errorf("上传卷不支持安全暂存目录")
	}
	// 实测同步和同卷禁止覆盖移动，失败不能开放接收能力。
	name := "staging/.probe-" + newUploadID()
	probe, err := handle.OpenFile(name, os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0600)
	if err != nil {
		return fmt.Errorf("上传卷不可写")
	}
	err = errors.Join(probe.Sync(), probe.Close())
	if err == nil {
		err = uploadMove(handle, name, name+"-moved")
	}
	_ = handle.Remove(name)
	_ = handle.Remove(name + "-moved")
	if err != nil {
		return fmt.Errorf("上传卷不支持持久化同卷发布")
	}
	return nil
}

// uploadCheckParents 每次磁盘操作前复核已存在的父链，拒绝链接和重解析点。
func uploadCheckParents(root *os.Root, name string) error {
	if !filepath.IsLocal(name) {
		return fmt.Errorf("上传路径越界")
	}
	parent := filepath.ToSlash(filepath.Dir(name))
	if parent == "." {
		return nil
	}
	current := ""
	for _, part := range strings.Split(parent, "/") {
		if current != "" {
			current += "/"
		}
		current += part
		info, err := root.Lstat(current)
		if err != nil || !info.IsDir() || isSnapshotReparsePoint(info) {
			return fmt.Errorf("上传路径目录身份变化")
		}
	}
	return nil
}

// uploadMkdir 逐段拒绝链接、重解析点和特殊文件，只在固定根内创建目录。
func uploadMkdir(root *os.Root, name string) error {
	current := ""
	for _, part := range strings.Split(filepath.ToSlash(name), "/") {
		if part == "" || part == "." || part == ".." {
			return fmt.Errorf("上传目录参数异常")
		}
		if current != "" {
			current += "/"
		}
		current += part
		info, err := root.Lstat(current)
		if os.IsNotExist(err) {
			err = root.Mkdir(current, 0700)
			if err != nil && !os.IsExist(err) {
				return err
			}
			info, err = root.Lstat(current)
		}
		if err != nil || !info.IsDir() || isSnapshotReparsePoint(info) {
			return fmt.Errorf("上传目录包含链接或特殊文件")
		}
	}
	return syncUploadDirectory(root, filepath.Dir(name))
}

// cycle 有界挑选持久会话，后台只占一个合并许可且不持有数据库游标处理磁盘。
func (m *uploadManager) cycle() {
	if m.app.ctx.Err() != nil || !m.ready.Load() || !m.enabled.Load() {
		return
	}
	if m.reconcile.CompareAndSwap(true, false) {
		m.reconcileUploadParts()
	}
	rows, err := m.app.db.QueryContext(m.app.ctx, "SELECT "+uploadColumns+" FROM uploads WHERE root=? AND (state IN ('processing','publishing','cancelling') OR (state='published' AND import_state IN ('pending','queued','scanning')) OR (state NOT IN ('published','cancelled','expired') AND expires_at<=?)) ORDER BY updated_at LIMIT 32", m.app.config.Uploads.Root, now())
	if err != nil {
		return
	}
	batch := []Upload{}
	for rows.Next() {
		u, e := scanUpload(rows)
		if e != nil {
			err = e
			break
		}
		batch = append(batch, u)
	}
	err = errors.Join(err, rows.Err(), rows.Close())
	if err != nil {
		return
	}
	for _, u := range batch {
		if m.app.ctx.Err() != nil || !m.enabled.Load() {
			return
		}
		switch {
		case u.State == "published":
			m.importUpload(u)
		case u.State == "publishing":
			m.publish(u)
		case u.State == "cancelling" || u.ExpiresAt <= now():
			m.clean(u)
		case u.State == "processing":
			m.process(u)
		}
	}
}

// clean 先关闭准入，再等待接收者退出，只清理原根下确切UUID暂存目录。
func (m *uploadManager) clean(u Upload) {
	m.commitGate.RLock()
	defer m.commitGate.RUnlock()
	unlock := m.lock(u.ID)
	defer unlock()
	current, err := m.byID(m.app.ctx, u.ID)
	if err != nil || current.State == "published" || current.State == "publishing" || current.State == "recovery_required" || current.Stage == "publishing" {
		return
	}
	m.mu.Lock()
	active := m.active[u.ID]
	m.mu.Unlock()
	if active > 0 {
		return
	}
	if m.checkRoot(&current) != nil {
		return
	}
	if err = m.stagingOwned(current); err != nil {
		if m.app.ctx.Err() == nil {
			_, _ = m.app.db.ExecContext(m.app.ctx, "UPDATE uploads SET state='blocked',stage='cleanup',error='暂存目录存在未知条目，已停止清理，请核对后重新取消',revision=revision+1,updated_at=? WHERE id=? AND state NOT IN ('published','publishing')", now(), u.ID)
			m.app.logger.Warn("本地上传暂存清理已阻塞", "uploadId", u.ID)
		}
		return
	}
	terminal := "expired"
	if current.State == "cancelling" {
		terminal = "cancelled"
	}
	if err = m.root.RemoveAll("staging/" + u.ID); err != nil {
		return
	}
	_ = syncUploadDirectory(m.root, "staging")
	tx, err := m.app.db.BeginTx(m.app.ctx, nil)
	if err != nil {
		return
	}
	defer tx.Rollback()
	for _, statement := range []string{"DELETE FROM upload_parts WHERE file_id IN (SELECT id FROM upload_files WHERE upload_id=?)", "DELETE FROM upload_manifest_pages WHERE upload_id=?", "DELETE FROM upload_files WHERE upload_id=?"} {
		if _, err = tx.ExecContext(m.app.ctx, statement, u.ID); err != nil {
			return
		}
	}
	_, err = tx.ExecContext(m.app.ctx, "UPDATE uploads SET state=?,reserved_bytes=0,confirmed_bytes=0,stage='',error='',revision=revision+1,updated_at=? WHERE id=? AND state NOT IN ('published','publishing')", terminal, now(), u.ID)
	if err == nil {
		err = tx.Commit()
	}
	if err == nil {
		m.app.logger.Info("本地上传暂存已清理", "uploadId", u.ID, "state", terminal)
	}
}

// uploadReadPath 仅授权历史受管类型complete子树，不开放暂存根。
func (a *App) uploadReadPath(ctx context.Context, path string) bool {
	rows, err := a.db.QueryContext(ctx, "SELECT DISTINCT root,content_type FROM upload_targets")
	if err != nil {
		return false
	}
	defer rows.Close()
	for rows.Next() {
		var root, kind string
		if rows.Scan(&root, &kind) != nil {
			return false
		}
		complete := filepath.Join(root, "complete", kind)
		canonical, e := filepath.EvalSymlinks(complete)
		if e == nil && downloadPathKey(canonical) == downloadPathKey(complete) && within(complete, path) {
			return true
		}
	}
	return false
}

// uploadPublished 核对原成品的持久归属，不要求被回收文件仍位于原路径。
func (gate *downloadGate) uploadPublished(path string, directory bool) (bool, error) {
	for ancestor := path; ; ancestor = filepath.Dir(ancestor) {
		if publication := gate.finals[downloadPathKey(ancestor)]; publication != nil {
			if !publication.upload || !publication.ready {
				return false, nil
			}
			if err := publication.loadFiles(); err != nil {
				return false, err
			}
			relative, err := filepath.Rel(publication.final, path)
			if err != nil {
				return false, err
			}
			key := downloadPathKey(relative)
			if directory {
				return publication.dirs[key], nil
			}
			_, exists := publication.files[key]
			return exists, nil
		}
		if filepath.Dir(ancestor) == ancestor {
			break
		}
	}
	return false, nil
}

// addUploadGate 将历史上传根和精确发布清单接入统一读门禁。
func (a *App) addUploadGate(ctx context.Context, gate *downloadGate, roots map[string]bool) error {
	if a.config.Uploads.Root != "" {
		roots[a.config.Uploads.Root] = true
	}
	historical, err := a.db.QueryContext(ctx, "SELECT DISTINCT root FROM upload_targets")
	if err != nil {
		return err
	}
	for historical.Next() {
		var root string
		if historical.Scan(&root) != nil || !filepath.IsAbs(root) {
			err = fmt.Errorf("上传历史根异常")
			break
		}
		roots[root] = true
	}
	err = errors.Join(err, historical.Err(), historical.Close())
	if err != nil {
		return err
	}
	rows, err := a.db.QueryContext(ctx, "SELECT "+uploadColumns+" FROM uploads")
	if err != nil {
		return fmt.Errorf("无法读取上传发布状态")
	}
	records := []Upload{}
	for rows.Next() {
		u, e := scanUpload(rows)
		if e != nil {
			err = e
			break
		}
		records = append(records, u)
	}
	err = errors.Join(err, rows.Err(), rows.Close())
	if err != nil {
		return err
	}
	for _, u := range records {
		if !filepath.IsAbs(u.root) || !validDownloadUUID(u.ID) || !uploadKind(u.ContentType) {
			return fmt.Errorf("上传发布记录异常")
		}
		roots[u.root] = true
		p := &downloadPublication{root: u.root, final: filepath.Join(u.root, "complete", u.ContentType, u.ID), staging: filepath.Join(u.root, "staging", u.ID), ready: u.State == "published", upload: true, app: a, ctx: ctx, id: u.ID}
		gate.tasks["upload:"+u.ID] = p
		gate.finals[downloadPathKey(p.final)] = p
	}
	return nil
}
