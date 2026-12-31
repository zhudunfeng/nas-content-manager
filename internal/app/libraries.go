package app

import (
	"database/sql"
	"fmt"
	"io"
	"net/http"
	"os"
	"path/filepath"
	"sort"
	"strings"
)

// browseEntry 是目录选择器可见的已授权目录。
type browseEntry struct {
	Name  string `json:"name"`  // 目录名称。
	Path  string `json:"path"`  // 服务内部挂载路径。
	IsDir bool   `json:"isDir"` // 是否为目录。
}

// validType 检查媒体库类型是否属于首版支持范围。
func validType(value string) bool {
	return value == "video" || value == "image" || value == "comic" || value == "novel" || value == "music"
}

// within 判断规范化路径是否位于给定根目录内。
func within(root string, target string) bool {
	relative, err := filepath.Rel(root, target)
	return err == nil && relative != ".." && !strings.HasPrefix(relative, ".."+string(filepath.Separator)) && !filepath.IsAbs(relative)
}

// allowedPath 解析软链接后验证媒体根目录边界。
func (a *App) allowedPath(path string) (string, error) {
	if recyclePathReserved(path) {
		return "", fmt.Errorf("系统回收目录不能作为媒体目录")
	}
	resolved, err := filepath.EvalSymlinks(path)
	if err != nil {
		return "", fmt.Errorf("目录不存在或暂不可访问")
	}
	resolved, err = filepath.Abs(resolved)
	if err != nil {
		return "", err
	}
	if recyclePathReserved(resolved) {
		return "", fmt.Errorf("系统回收目录不能作为媒体目录")
	}
	for _, root := range a.config.MediaRoots {
		canonical, rootErr := filepath.EvalSymlinks(root)
		if rootErr == nil && within(canonical, resolved) {
			return resolved, nil
		}
	}
	if a.config.Collection.ReadRoot != "" {
		complete := filepath.Join(a.config.Collection.ReadRoot, "complete")
		canonical, rootErr := filepath.EvalSymlinks(complete)
		if rootErr == nil && downloadPathKey(canonical) == downloadPathKey(complete) && within(canonical, resolved) {
			return resolved, nil
		}
	}
	// 已发布收集记录保留只读授权，关闭执行端配置不会使已入库成品失效。
	if a.db != nil {
		if a.uploadReadPath(a.ctx, resolved) {
			return resolved, nil
		}
		historical, queryErr := a.collectionHistoricalRoots(a.ctx)
		if queryErr == nil {
			for _, root := range historical {
				complete := filepath.Join(root, "complete")
				canonical, rootErr := filepath.EvalSymlinks(complete)
				if rootErr == nil && downloadPathKey(canonical) == downloadPathKey(complete) && within(canonical, resolved) {
					return resolved, nil
				}
			}
		}
	}
	return "", fmt.Errorf("路径不在允许的媒体挂载目录内")
}

// readableDirectory 验证可读目录，拒绝将普通文件纳管为媒体库。
func (a *App) readableDirectory(path string) (string, error) {
	canonical, err := a.allowedPath(path)
	if err != nil {
		return "", err
	}
	file, err := os.Open(canonical)
	if err != nil {
		return "", fmt.Errorf("没有目录读取权限")
	}
	defer file.Close()
	info, err := file.Stat()
	if err != nil || !info.IsDir() {
		return "", fmt.Errorf("请选择可访问的目录")
	}
	if err = a.checkDownloadPath(canonical, true); err != nil {
		return "", err
	}
	if _, err = file.ReadDir(1); err != nil && err != io.EOF {
		return "", fmt.Errorf("无法读取目录内容")
	}
	return canonical, nil
}

// browse 只列出允许挂载根目录内的子目录，不暴露任意宿主路径。
func (a *App) browse(w http.ResponseWriter, r *http.Request) {
	path := r.URL.Query().Get("path")
	entries := []browseEntry{}
	parent := ""
	gate, gateErr := a.loadDownloadGate(r.Context())
	if gateErr != nil {
		fail(w, 503, "下载发布状态暂不可用")
		return
	}
	if path == "" {
		for _, root := range a.config.MediaRoots {
			if allowed, checkErr := gate.allow(root, true); checkErr == nil && allowed {
				entries = append(entries, browseEntry{Name: filepath.Base(root), Path: root, IsDir: true})
			}
		}
		respond(w, 200, map[string]any{"path": "", "parent": "", "entries": entries, "roots": a.config.MediaRoots})
		return
	}
	canonical, err := a.readableDirectory(path)
	if err != nil {
		fail(w, 400, err.Error())
		return
	}
	children, err := os.ReadDir(canonical)
	if err != nil {
		fail(w, 403, "无法读取目录，请检查挂载与权限")
		return
	}
	for _, child := range children {
		if len(entries) >= 2000 {
			break
		}
		candidate := filepath.Join(canonical, child.Name())
		safe, safeErr := a.allowedPath(candidate)
		if safeErr != nil {
			continue
		}
		info, statErr := os.Stat(safe)
		if statErr == nil && info.IsDir() {
			if allowed, checkErr := gate.allow(safe, true); checkErr != nil || !allowed {
				continue
			}
			entries = append(entries, browseEntry{Name: child.Name(), Path: safe, IsDir: true})
		}
	}
	sort.Slice(entries, func(i int, j int) bool { return naturalLess(entries[i].Name, entries[j].Name) })
	if candidate := filepath.Dir(canonical); candidate != canonical {
		if safe, safeErr := a.allowedPath(candidate); safeErr == nil {
			if allowed, checkErr := gate.allow(safe, true); checkErr == nil && allowed {
				parent = safe
			}
		}
	}
	respond(w, 200, map[string]any{"path": canonical, "parent": parent, "entries": entries, "roots": a.config.MediaRoots})
}

// queryLibraries 读取媒体库与项目数，不执行文件系统扫描。
func (a *App) queryLibraries() ([]Library, error) {
	rows, err := a.db.QueryContext(a.ctx, "SELECT l.id,l.name,l.type,l.path,l.status,l.last_scanned_at,(SELECT count(*) FROM items i WHERE i.library_id=l.id AND "+activeRecycleItem("i")+") FROM libraries l ORDER BY l.id")
	if err != nil {
		return nil, err
	}
	defer rows.Close()
	libraries := []Library{}
	for rows.Next() {
		var library Library
		if err = rows.Scan(&library.ID, &library.Name, &library.Type, &library.Path, &library.Status, &library.LastScannedAt, &library.ItemCount); err != nil {
			return nil, err
		}
		libraries = append(libraries, library)
	}
	return libraries, rows.Err()
}

// listLibraries 只返回当前账号获授权的媒体库，成员不接收宿主挂载路径。
func (a *App) listLibraries(w http.ResponseWriter, r *http.Request) {
	user := currentUser(r)
	rows, err := a.db.QueryContext(r.Context(), "SELECT l.id,l.name,l.type,l.path,l.status,l.last_scanned_at,(SELECT count(*) FROM items i WHERE i.library_id=l.id AND "+activeRecycleItem("i")+") FROM libraries l WHERE "+libraryAccessCondition("l.id")+" ORDER BY l.id", user.ID)
	if err != nil {
		fail(w, 500, "无法读取媒体库")
		return
	}
	defer rows.Close()
	libraries := []Library{}
	for rows.Next() {
		var library Library
		if err = rows.Scan(&library.ID, &library.Name, &library.Type, &library.Path, &library.Status, &library.LastScannedAt, &library.ItemCount); err != nil {
			fail(w, 500, "媒体库记录无效")
			return
		}
		if user.Role != "admin" {
			library.Path = ""
		}
		libraries = append(libraries, library)
	}
	if err = rows.Err(); err != nil {
		fail(w, 500, "媒体库读取中断")
		return
	}
	respond(w, 200, map[string]any{"libraries": libraries})
}

// libraryByID 查询单个媒体库，包括索引计数。
func (a *App) libraryByID(id int64) (Library, error) {
	var library Library
	err := a.db.QueryRowContext(a.ctx, "SELECT id,name,type,path,status,last_scanned_at,(SELECT count(*) FROM items i WHERE i.library_id=libraries.id AND "+activeRecycleItem("i")+") FROM libraries WHERE id=?", id).Scan(&library.ID, &library.Name, &library.Type, &library.Path, &library.Status, &library.LastScannedAt, &library.ItemCount)
	return library, err
}

// createLibrary 验证可读路径后登记媒体库并持久化初始扫描任务。
func (a *App) createLibrary(w http.ResponseWriter, r *http.Request) {
	var input struct {
		Name string `json:"name"` // 媒体库展示名。
		Type string `json:"type"` // 内容类型。
		Path string `json:"path"` // 已挂载目录。
	}
	if !decodeJSON(w, r, &input) {
		return
	}
	input.Name = strings.TrimSpace(input.Name)
	if input.Name == "" || len(input.Name) > 200 || !validType(input.Type) {
		fail(w, 400, "请填写媒体库名称并选择有效类型")
		return
	}
	a.recycleMu.Lock()
	defer a.recycleMu.Unlock()
	path, err := a.readableDirectory(input.Path)
	if err != nil {
		fail(w, 400, err.Error())
		return
	}
	tx, err := a.db.BeginTx(r.Context(), nil)
	if err != nil {
		fail(w, 500, "创建媒体库失败")
		return
	}
	defer tx.Rollback()
	result, err := tx.ExecContext(r.Context(), "INSERT INTO libraries(name,type,path) VALUES(?,?,?)", input.Name, input.Type, path)
	if err != nil {
		fail(w, 409, "该目录已登记为相同类型的媒体库")
		return
	}
	id, err := result.LastInsertId()
	if err != nil {
		fail(w, 500, "创建媒体库失败")
		return
	}
	jobResult, err := tx.ExecContext(r.Context(), "INSERT INTO jobs(library_id,kind,created_at,updated_at) VALUES(?,'scan',?,?)", id, now(), now())
	if err != nil {
		fail(w, 500, "创建扫描任务失败")
		return
	}
	jobID, err := jobResult.LastInsertId()
	if err != nil {
		fail(w, 500, "创建扫描任务失败")
		return
	}
	// 新媒体库初始化必须持久化全量范围，与媒体库和扫描任务同事务提交。
	if _, err = tx.ExecContext(r.Context(), "INSERT INTO scan_job_scopes(job_id,full_scan,relative_path) VALUES(?,1,'')", jobID); err != nil {
		fail(w, 500, "创建扫描范围失败")
		return
	}
	if err = tx.Commit(); err != nil {
		fail(w, 500, "保存媒体库失败")
		return
	}
	a.notifyWorkers()
	library, err := a.libraryByID(id)
	if err != nil {
		fail(w, 500, "读取新媒体库失败")
		return
	}
	a.logger.InfoContext(r.Context(), "媒体库已创建并安排扫描", "libraryId", id, "type", input.Type)
	respond(w, 201, map[string]any{"library": library})
}

// deleteLibrary 删除数据库索引并取消相关任务，绝不修改原文件。
func (a *App) deleteLibrary(w http.ResponseWriter, r *http.Request) {
	id, ok := requestID(w, r)
	if !ok {
		return
	}
	a.recycleMu.RLock()
	defer a.recycleMu.RUnlock()
	rows, err := a.db.QueryContext(r.Context(), "SELECT id FROM jobs WHERE library_id=? AND status='running'", id)
	if err != nil {
		fail(w, 500, "删除媒体库失败")
		return
	}
	ids := []int64{}
	for rows.Next() {
		var jobID int64
		if rows.Scan(&jobID) == nil {
			ids = append(ids, jobID)
		}
	}
	rows.Close()
	a.mu.Lock()
	for _, jobID := range ids {
		if cancel := a.cancels[jobID]; cancel != nil {
			cancel()
		}
	}
	a.mu.Unlock()
	tx, err := a.db.BeginTx(r.Context(), nil)
	if err != nil {
		fail(w, 500, "删除媒体库失败")
		return
	}
	defer tx.Rollback()
	result, err := tx.ExecContext(r.Context(), "DELETE FROM libraries WHERE id=?", id)
	if err != nil {
		fail(w, 500, "删除媒体库失败")
		return
	}
	count, _ := result.RowsAffected()
	if count == 0 {
		fail(w, 404, "媒体库不存在")
		return
	}
	// 删除索引与撤销入库结果必须同时提交，迟到扫描不能覆盖目标缺失状态。
	_, err = tx.ExecContext(r.Context(), "UPDATE collection_tasks SET state=CASE WHEN ready=1 OR (kind='bt' AND download_id<>'') THEN 'importing' ELSE 'failed' END,import_state=CASE WHEN ready=1 OR (kind='bt' AND download_id<>'') THEN 'failed' ELSE 'pending' END,message='目标媒体库已删除，文件保留；原绑定不会自动重新建库',item_ids='[]',job_id=0,revision=revision+1,updated_at=? WHERE library_id=? AND state<>'canceled'", now(), id)
	if err != nil || tx.Commit() != nil {
		fail(w, 500, "删除媒体库失败")
		return
	}
	a.logger.InfoContext(r.Context(), "媒体库索引已删除，源文件保持不变", "libraryId", id)
	respond(w, 200, map[string]bool{"ok": true})
}

// scanLibrary 提交幂等扫描任务，重复点击复用已有等待或运行任务。
func (a *App) scanLibrary(w http.ResponseWriter, r *http.Request) {
	id, ok := requestID(w, r)
	if !ok {
		return
	}
	if _, err := a.libraryByID(id); err != nil {
		fail(w, 404, "媒体库不存在")
		return
	}
	job, err := a.enqueueScan(id)
	if err != nil {
		fail(w, 500, "无法创建扫描任务")
		return
	}
	respond(w, 202, map[string]any{"job": job})
}

// enqueueScan 通过唯一索引保证同一媒体库仅有一个活跃扫描。
func (a *App) enqueueScan(libraryID int64) (Job, error) {
	return a.enqueueScanScopes(libraryID, true, nil, false)
}

// enqueueScheduledScan 持久化一个只能在东八区夜间窗口启动的周期全量范围。
func (a *App) enqueueScheduledScan(libraryID int64) (Job, error) {
	return a.enqueueScanScopes(libraryID, true, nil, true)
}

// enqueueIncrementalScan 只请求扫描媒体库内指定目录。
func (a *App) enqueueIncrementalScan(libraryID int64, relativePath string) (Job, error) {
	return a.enqueueIncrementalScans(libraryID, []string{relativePath})
}

// enqueueIncrementalScans 在同一事务中持久化有限数量的去重目录范围。
func (a *App) enqueueIncrementalScans(libraryID int64, relativePaths []string) (Job, error) {
	library, err := a.libraryByID(libraryID)
	if err != nil {
		return Job{}, err
	}
	uniquePaths := make(map[string]struct{}, len(relativePaths))
	paths := make([]string, 0, len(relativePaths))
	for _, relativePath := range relativePaths {
		if _, err = scanScopePath(library, relativePath); err != nil {
			return Job{}, err
		}
		if _, exists := uniquePaths[relativePath]; exists {
			continue
		}
		uniquePaths[relativePath] = struct{}{}
		paths = append(paths, relativePath)
	}
	if len(paths) == 0 {
		return Job{}, fmt.Errorf("增量扫描目录不能为空")
	}
	sort.Strings(paths)
	return a.enqueueScanScopes(libraryID, false, paths, false)
}

// enqueueScanScopes 持久化手动、周期或增量范围，并与任务结束检查串行化以防范围丢失。
func (a *App) enqueueScanScopes(libraryID int64, fullScan bool, relativePaths []string, scheduled bool) (Job, error) {
	// 扫描范围插入与执行器结束核对共用 App.mu；SQLite 事务内只执行有界元数据写入。
	a.mu.Lock()
	defer a.mu.Unlock()
	tx, err := a.db.BeginTx(a.ctx, nil)
	if err != nil {
		return Job{}, err
	}
	defer tx.Rollback()
	if _, err = tx.ExecContext(a.ctx, "INSERT OR IGNORE INTO jobs(library_id,kind,created_at,updated_at) VALUES(?,'scan',?,?)", libraryID, now(), now()); err != nil {
		return Job{}, err
	}
	var job Job
	err = tx.QueryRowContext(a.ctx, "SELECT id,library_id,kind,status,processed,message,created_at,updated_at,coalesce(item_id,0) FROM jobs WHERE library_id=? AND kind='scan' AND status IN ('queued','running') ORDER BY id DESC LIMIT 1", libraryID).Scan(&job.ID, &job.LibraryID, &job.Kind, &job.Status, &job.Processed, &job.Message, &job.CreatedAt, &job.UpdatedAt, &job.ItemID)
	if err == sql.ErrNoRows {
		return job, fmt.Errorf("扫描任务已结束，请刷新列表")
	}
	if err != nil {
		return Job{}, err
	}
	if fullScan {
		var hasFullScan bool
		if err = tx.QueryRowContext(a.ctx, "SELECT EXISTS(SELECT 1 FROM scan_job_scopes WHERE job_id=? AND full_scan=1)", job.ID).Scan(&hasFullScan); err != nil {
			return Job{}, err
		}
		if _, err = tx.ExecContext(a.ctx, "INSERT OR IGNORE INTO scan_job_scopes(job_id,full_scan,relative_path) VALUES(?,1,'')", job.ID); err != nil {
			return Job{}, err
		}
		if scheduled && !hasFullScan {
			if _, err = tx.ExecContext(a.ctx, `UPDATE jobs SET message=CASE WHEN message LIKE ? THEN message ELSE ? || '等待窗口' END WHERE id=?`, scheduledFullScanMessagePrefix+"%", scheduledFullScanMessagePrefix, job.ID); err != nil {
				return Job{}, err
			}
		} else if !scheduled {
			// 手动全量请求提升等待中的周期任务，并立即解除窗口门禁。
			if _, err = tx.ExecContext(a.ctx, `UPDATE jobs SET message=CASE WHEN message LIKE ? THEN '用户请求立即全量扫描' ELSE message END WHERE id=?`, scheduledFullScanMessagePrefix+"%", job.ID); err != nil {
				return Job{}, err
			}
		}
	} else {
		statement, prepareErr := tx.PrepareContext(a.ctx, "INSERT OR IGNORE INTO scan_job_scopes(job_id,full_scan,relative_path) VALUES(?,0,?)")
		if prepareErr != nil {
			return Job{}, prepareErr
		}
		for _, relativePath := range relativePaths {
			if _, err = statement.ExecContext(a.ctx, job.ID, relativePath); err != nil {
				_ = statement.Close()
				return Job{}, err
			}
		}
		if err = statement.Close(); err != nil {
			return Job{}, err
		}
	}
	if err = tx.Commit(); err != nil {
		return Job{}, err
	}
	if !fullScan {
		a.logger.Info("媒体增量扫描目录已排队", "libraryId", libraryID, "jobId", job.ID, "directories", len(relativePaths))
	} else if scheduled {
		a.logger.Info("周期全量扫描已登记", "libraryId", libraryID, "jobId", job.ID)
	} else {
		a.logger.Info("手动全量扫描已登记", "libraryId", libraryID, "jobId", job.ID)
	}
	a.notifyWorkers()
	return job, nil
}
