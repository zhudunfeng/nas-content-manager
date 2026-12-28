package app

import (
	"context"
	"database/sql"
	"errors"
	"fmt"
	"io/fs"
	"mime"
	"net/http"
	"os"
	"path/filepath"
	"strings"
	"time"
)

// notifyWorkers 合并频繁入队通知，避免无界通知堆积。
func (a *App) notifyWorkers() {
	select {
	case a.wake <- struct{}{}:
	default:
	}
}

// startWorkers 启动固定数量执行器和定期对账，不创建每文件 goroutine。
func (a *App) startWorkers() {
	for i := 0; i < a.config.Workers; i++ {
		a.wg.Add(1)
		go a.worker()
	}
	a.wg.Add(1)
	go func() {
		defer a.wg.Done()
		ticker := time.NewTicker(time.Duration(a.config.ScanIntervalMinutes) * time.Minute)
		defer ticker.Stop()
		for {
			select {
			case <-a.ctx.Done():
				return
			case <-ticker.C:
				libraries, err := a.queryLibraries()
				if err != nil {
					a.logger.Error("定期扫描读取媒体库失败", "error", err)
					continue
				}
				for _, library := range libraries {
					if _, err = a.enqueueScan(library.ID); err != nil {
						a.logger.Warn("定期扫描入队失败", "libraryId", library.ID, "error", err)
					}
				}
				_, _ = a.db.ExecContext(a.ctx, "DELETE FROM sessions WHERE expires_at<?", now())
			}
		}
	}()
}

// claimJob 在短事务中原子领取任务，扫描优先于衍生处理。
func (a *App) claimJob() (Job, error) {
	tx, err := a.db.BeginTx(a.ctx, nil)
	if err != nil {
		return Job{}, err
	}
	defer tx.Rollback()
	var job Job
	err = tx.QueryRowContext(a.ctx, `SELECT j.id,j.library_id,j.kind,j.status,j.processed,j.message,j.created_at,j.updated_at,coalesce(j.item_id,0)
		FROM jobs j WHERE j.status='queued'
		AND NOT (j.kind='transcode' AND EXISTS(SELECT 1 FROM jobs active WHERE active.item_id=j.item_id AND active.kind='enrich' AND active.status='running'))
		AND NOT (j.kind='enrich' AND EXISTS(SELECT 1 FROM jobs active WHERE active.item_id=j.item_id AND active.kind='transcode' AND active.status='running'))
		ORDER BY CASE j.kind WHEN 'scan' THEN 0 ELSE 1 END,j.id LIMIT 1`).Scan(&job.ID, &job.LibraryID, &job.Kind, &job.Status, &job.Processed, &job.Message, &job.CreatedAt, &job.UpdatedAt, &job.ItemID)
	if err != nil {
		return job, err
	}
	_, err = tx.ExecContext(a.ctx, "UPDATE jobs SET status='running',message='正在处理',updated_at=? WHERE id=? AND status='queued'", now(), job.ID)
	if err != nil {
		return job, err
	}
	return job, tx.Commit()
}

// worker 串行消费任务并传播取消信号；进程重启后数据库恢复未完成任务。
func (a *App) worker() {
	defer a.wg.Done()
	ticker := time.NewTicker(time.Second)
	defer ticker.Stop()
	for {
		if a.ctx.Err() != nil {
			return
		}
		// 领取与安装取消句柄共用锁，重试不能穿过旧执行器尚未登记的窗口。
		a.mu.Lock()
		job, err := a.claimJob()
		var ctx context.Context
		var cancel context.CancelFunc
		if err == nil {
			ctx, cancel = context.WithCancel(a.ctx)
			a.cancels[job.ID] = cancel
		}
		a.mu.Unlock()
		if err != nil {
			if !errors.Is(err, sql.ErrNoRows) && a.ctx.Err() == nil {
				a.logger.Error("领取后台任务失败", "error", err)
			}
			select {
			case <-a.ctx.Done():
				return
			case <-a.wake:
			case <-ticker.C:
			}
			continue
		}
		// 领取与安装取消句柄之间的取消请求仍以数据库状态为准。
		var state string
		_ = a.db.QueryRowContext(a.ctx, "SELECT status FROM jobs WHERE id=?", job.ID).Scan(&state)
		if state != "running" {
			cancel()
		}
		if ctx.Err() != nil {
			err = ctx.Err()
		} else if job.Kind == "scan" {
			err = a.runScan(ctx, job)
		} else if job.Kind == "transcode" {
			err = a.transcodeVideoJob(ctx, job)
		} else {
			err = a.enrich(ctx, job)
		}
		cancel()
		// 收尾完成后才释放执行占位，防止旧任务覆盖立即重试后的新状态。
		a.mu.Lock()
		if a.ctx.Err() != nil {
			delete(a.cancels, job.ID)
			a.mu.Unlock()
			return
		}
		status, message := "completed", "处理完成"
		if err != nil {
			status = "failed"
			message = err.Error()
			if errors.Is(err, context.Canceled) {
				status = "cancelled"
				message = "任务已取消"
			}
			a.logger.Warn("后台任务未完成", "jobId", job.ID, "kind", job.Kind, "error", message)
		} else if job.Kind == "scan" {
			// 入队与结束检查共用 App.mu，结束窗口内到达的范围会被重排而不丢失。
			var pending bool
			checkErr := a.db.QueryRowContext(a.ctx, "SELECT EXISTS(SELECT 1 FROM scan_job_scopes WHERE job_id=?)", job.ID).Scan(&pending)
			if checkErr != nil {
				status, message = "failed", "无法核对待扫描范围"
				a.logger.Error("扫描任务结束核对失败", "jobId", job.ID, "error", checkErr)
			} else if pending {
				status, message = "queued", "发现新增扫描范围，继续处理"
			}
		}
		result, updateErr := a.db.ExecContext(a.ctx, "UPDATE jobs SET status=?,message=?,updated_at=? WHERE id=? AND status='running'", status, message, now(), job.ID)
		if updateErr == nil {
			if changed, rowsErr := result.RowsAffected(); rowsErr == nil && changed == 1 && job.Kind == "scan" {
				if status == "completed" {
					a.logger.InfoContext(a.ctx, "扫描任务最终完成", "jobId", job.ID, "libraryId", job.LibraryID)
				} else if status == "queued" {
					a.logger.InfoContext(a.ctx, "扫描任务重新排队", "jobId", job.ID, "libraryId", job.LibraryID)
				}
			}
		} else {
			a.logger.Error("后台任务状态保存失败", "jobId", job.ID, "kind", job.Kind, "error", updateErr)
		}
		if job.Kind == "enrich" {
			// 处理期间源文件若被替换，旧任务不覆盖新版本状态，重新安排仍待处理的版本。
			_, _ = a.db.ExecContext(a.ctx, "INSERT OR IGNORE INTO jobs(library_id,item_id,kind,created_at,updated_at) SELECT library_id,id,'enrich',?,? FROM items WHERE id=? AND enrich_state='pending' AND EXISTS(SELECT 1 FROM jobs WHERE id=? AND status<>'cancelled')", now(), now(), job.ItemID, job.ID)
		}
		delete(a.cancels, job.ID)
		a.mu.Unlock()
	}
}

// listJobs 返回有限历史记录，避免媒体量大时将任务全表装入内存。
func (a *App) listJobs(w http.ResponseWriter, r *http.Request) {
	rows, err := a.db.QueryContext(r.Context(), "SELECT id,library_id,kind,status,processed,message,created_at,updated_at FROM jobs ORDER BY CASE WHEN status IN ('running','queued') THEN 0 ELSE 1 END,id DESC LIMIT 200")
	if err != nil {
		fail(w, 500, "无法读取任务")
		return
	}
	defer rows.Close()
	jobs := []Job{}
	for rows.Next() {
		var job Job
		if rows.Scan(&job.ID, &job.LibraryID, &job.Kind, &job.Status, &job.Processed, &job.Message, &job.CreatedAt, &job.UpdatedAt) != nil {
			fail(w, 500, "读取任务失败")
			return
		}
		jobs = append(jobs, job)
	}
	respond(w, 200, map[string]any{"jobs": jobs})
}

// cancelJob 更新任务状态并取消当前文件遍历或 FFmpeg 进程。
func (a *App) cancelJob(w http.ResponseWriter, r *http.Request) {
	id, ok := requestID(w, r)
	if !ok {
		return
	}
	// 状态更新和取消句柄查找保持原子，迟到的取消请求不能误杀刚重试的执行器。
	a.mu.Lock()
	defer a.mu.Unlock()
	result, err := a.db.ExecContext(r.Context(), "UPDATE jobs SET status='cancelled',message='用户已取消',updated_at=? WHERE id=? AND status IN ('queued','running')", now(), id)
	if err != nil {
		fail(w, 500, "取消任务失败")
		return
	}
	count, _ := result.RowsAffected()
	if count == 0 {
		fail(w, 409, "任务已结束或不存在")
		return
	}
	if cancel := a.cancels[id]; cancel != nil {
		cancel()
	}
	a.logger.InfoContext(r.Context(), "后台任务已取消", "jobId", id)
	respond(w, 200, map[string]bool{"ok": true})
}

// retryJob 仅重试失败或已取消任务，并保留幂等唯一索引约束。
func (a *App) retryJob(w http.ResponseWriter, r *http.Request) {
	id, ok := requestID(w, r)
	if !ok {
		return
	}
	a.mu.Lock()
	defer a.mu.Unlock()
	if a.cancels[id] != nil {
		fail(w, 409, "任务仍在停止，请稍后重试")
		return
	}
	result, err := a.db.ExecContext(r.Context(), "UPDATE jobs SET status='queued',processed=0,message='等待重试',updated_at=? WHERE id=? AND status IN ('failed','cancelled')", now(), id)
	if err != nil {
		fail(w, 409, "该媒体库或内容已有活跃任务")
		return
	}
	count, _ := result.RowsAffected()
	if count == 0 {
		fail(w, 409, "只有失败或取消的任务可以重试")
		return
	}
	a.notifyWorkers()
	a.logger.InfoContext(r.Context(), "后台任务已安排重试", "jobId", id)
	respond(w, 200, map[string]bool{"ok": true})
}

// runScan 按持久化范围执行增量或全库扫描，只有全库成功后更新全库缺失标记。
func (a *App) runScan(ctx context.Context, job Job) error {
	// 扫描完整持有共享锁，防止旧目录快照在移入回收站之后重新写入索引。
	a.recycleMu.RLock()
	defer a.recycleMu.RUnlock()
	library, err := a.libraryByID(job.LibraryID)
	if err != nil {
		return fmt.Errorf("媒体库已移除")
	}
	if _, err = a.readableDirectory(library.Path); err != nil {
		_, _ = a.db.ExecContext(a.ctx, "UPDATE libraries SET status='offline' WHERE id=?", library.ID)
		return fmt.Errorf("媒体目录不可访问，请检查挂载与权限")
	}
	gate, err := a.loadDownloadGate(ctx)
	if err != nil {
		return err
	}
	_, _ = a.db.ExecContext(ctx, "UPDATE libraries SET status='scanning' WHERE id=?", library.ID)
	a.logger.InfoContext(ctx, "媒体扫描开始", "libraryId", library.ID, "jobId", job.ID)
	stats := scanStats{}
	var fullScanCompleted bool
	var fullScanProcessed int64
	for {
		var hasFullScan bool
		err = a.db.QueryRowContext(ctx, "SELECT EXISTS(SELECT 1 FROM scan_job_scopes WHERE job_id=? AND full_scan=1)", job.ID).Scan(&hasFullScan)
		if err != nil {
			return err
		}
		if hasFullScan {
			// 每轮全量扫描使用新令牌，避免多轮间相互掩盖文件缺失。
			token := now()
			before := stats.processed
			if err = a.scanDirectory(ctx, job, library, gate, library.Path, token, &stats); err != nil {
				_, _ = a.db.ExecContext(a.ctx, "UPDATE libraries SET status='error' WHERE id=?", library.ID)
				return err
			}
			fullScanProcessed = stats.processed - before
			// 空挂载可能只是网络存储临时失联；保留旧索引供用户确认，绝不清库。
			if fullScanProcessed > 0 {
				// 冻结、未发布或离线下载保留旧索引；普通媒体继续采用原缺失标记语义。
				if err = a.markScanMissing(ctx, library, token, gate); err != nil {
					return err
				}
			}
			if _, err = a.db.ExecContext(ctx, "DELETE FROM scan_job_scopes WHERE job_id=? AND full_scan=1", job.ID); err != nil {
				return err
			}
			fullScanCompleted = true
		}
		paths, queryErr := a.pendingScanPaths(ctx, job.ID, 64)
		if queryErr != nil {
			return queryErr
		}
		if len(paths) == 0 {
			break
		}
		for _, relativePath := range paths {
			root, pathErr := scanScopePath(library, relativePath)
			if pathErr != nil {
				_, _ = a.db.ExecContext(a.ctx, "UPDATE libraries SET status='error' WHERE id=?", library.ID)
				return pathErr
			}
			token := now()
			if err = a.scanDirectory(ctx, job, library, gate, root, token, &stats); err != nil {
				_, _ = a.db.ExecContext(a.ctx, "UPDATE libraries SET status='error' WHERE id=?", library.ID)
				return err
			}
			// 仅在本目录扫描成功后删除范围；中断会安全地重复执行同一幂等扫描。
			if _, err = a.db.ExecContext(ctx, "DELETE FROM scan_job_scopes WHERE job_id=? AND full_scan=0 AND relative_path=?", job.ID, relativePath); err != nil {
				return err
			}
		}
	}
	status := "empty"
	if fullScanCompleted {
		if fullScanProcessed > 0 {
			status = "ready"
		}
	} else {
		var hasItems bool
		if err = a.db.QueryRowContext(ctx, "SELECT EXISTS(SELECT 1 FROM items WHERE library_id=? AND missing=0 AND "+activeRecycleItem("items")+")", library.ID).Scan(&hasItems); err != nil {
			return err
		}
		if hasItems {
			status = "ready"
		}
	}
	_, err = a.db.ExecContext(ctx, "UPDATE libraries SET status=?,last_scanned_at=? WHERE id=?", status, now(), library.ID)
	if err != nil {
		return err
	}
	_, _ = a.db.ExecContext(ctx, "UPDATE jobs SET processed=?,updated_at=? WHERE id=?", stats.processed, now(), job.ID)
	a.logger.InfoContext(ctx, "媒体扫描轮次结束", "libraryId", library.ID, "jobId", job.ID, "processed", stats.processed, "visitedEntries", stats.visitedEntries, "fullScan", fullScanCompleted)
	if stats.namedComics > 0 {
		a.logger.InfoContext(ctx, "漫画扫描已使用获取名称", "libraryId", library.ID, "count", stats.namedComics)
	}
	if stats.namedVideos > 0 {
		a.logger.InfoContext(ctx, "视频扫描已使用获取名称", "libraryId", library.ID, "count", stats.namedVideos)
	}
	a.notifyWorkers()
	return nil
}

// scanStats 汇总一项扫描任务实际登记的媒体与来源标题数。
type scanStats struct {
	processed      int64 // 本任务已登记的媒体数量。
	visitedEntries int64 // WalkDir 实际访问的目录项数量，用于核对遍历范围。
	namedComics    int64 // 使用来源标题的漫画目录数量。
	namedVideos    int64 // 使用来源标题的视频数量。
}

// scanDirectory 只遍历指定根目录及其后代，并复用同一媒体登记与下载门禁逻辑。
func (a *App) scanDirectory(ctx context.Context, job Job, library Library, gate *downloadGate, root string, token string, stats *scanStats) error {
	return filepath.WalkDir(root, func(path string, entry fs.DirEntry, walkErr error) error {
		if ctx.Err() != nil {
			return ctx.Err()
		}
		// 记录真实遍历条目，避免仅凭入库数量漏掉无关目录的额外枚举成本。
		stats.visitedEntries++
		if walkErr != nil {
			return fmt.Errorf("目录遍历失败，请检查挂载与权限")
		}
		if entry.Type()&os.ModeSymlink != 0 {
			return nil
		}
		allowed, gateErr := gate.allow(path, entry.IsDir())
		if gateErr != nil {
			return gateErr
		}
		if !allowed {
			if entry.IsDir() {
				return filepath.SkipDir
			}
			return nil
		}
		if entry.IsDir() {
			if library.Type != "comic" {
				return nil
			}
			children, readErr := os.ReadDir(path)
			if readErr != nil {
				return fmt.Errorf("漫画目录读取失败")
			}
			var size int64
			var newest int64
			count := 0
			for _, child := range children {
				if child.Type()&os.ModeSymlink == 0 && !child.IsDir() && isImage(child.Name()) {
					selected, checkErr := gate.allow(filepath.Join(path, child.Name()), false)
					if checkErr != nil {
						return checkErr
					}
					if !selected {
						continue
					}
					info, infoErr := child.Info()
					if infoErr != nil {
						return infoErr
					}
					count++
					size += info.Size()
					if info.ModTime().UnixNano() > newest {
						newest = info.ModTime().UnixNano()
					}
				}
			}
			if count == 0 {
				return nil
			}
			comicTitle := gate.collectionTitle(path, library.Type, true)
			if err := a.indexItem(ctx, library, path, size, newest, true, token, comicTitle); err != nil {
				return err
			}
			if comicTitle != "" {
				stats.namedComics++
			}
			stats.processed++
		} else {
			if !matchesType(library.Type, path) {
				return nil
			}
			info, infoErr := entry.Info()
			if infoErr != nil {
				return infoErr
			}
			if !info.Mode().IsRegular() {
				return nil
			}
			// 视频使用已验证发布清单绑定的获取标题，固定文件名只承担磁盘路径身份。
			sourceTitle := gate.collectionTitle(path, library.Type, false)
			if err := a.indexItem(ctx, library, path, info.Size(), info.ModTime().UnixNano(), false, token, sourceTitle); err != nil {
				return err
			}
			if sourceTitle != "" {
				stats.namedVideos++
			}
			stats.processed++
		}
		if stats.processed%25 == 0 {
			_, _ = a.db.ExecContext(ctx, "UPDATE jobs SET processed=?,message='正在发现内容',updated_at=? WHERE id=?", stats.processed, now(), job.ID)
		}
		return nil
	})
}

// pendingScanPaths 返回有界的一批媒体库相对目录，限制单次任务的临时内存。
func (a *App) pendingScanPaths(ctx context.Context, jobID int64, limit int) ([]string, error) {
	rows, err := a.db.QueryContext(ctx, "SELECT relative_path FROM scan_job_scopes WHERE job_id=? AND full_scan=0 ORDER BY relative_path LIMIT ?", jobID, limit)
	if err != nil {
		return nil, err
	}
	defer rows.Close()
	paths := make([]string, 0, limit)
	for rows.Next() {
		var relativePath string
		if err = rows.Scan(&relativePath); err != nil {
			return nil, err
		}
		paths = append(paths, relativePath)
	}
	return paths, rows.Err()
}

// scanScopePath 校验增量扫描目录处于媒体库内，且路径各段均不是符号链接。
func scanScopePath(library Library, relativePath string) (string, error) {
	clean := filepath.Clean(filepath.FromSlash(relativePath))
	if relativePath == "" || filepath.IsAbs(clean) || filepath.VolumeName(clean) != "" || clean == "." || clean == ".." || strings.HasPrefix(clean, ".."+string(os.PathSeparator)) || filepath.ToSlash(clean) != relativePath {
		return "", fmt.Errorf("增量扫描目录不安全")
	}
	rootInfo, err := os.Lstat(library.Path)
	if err != nil || !rootInfo.IsDir() || rootInfo.Mode()&os.ModeSymlink != 0 {
		return "", fmt.Errorf("媒体目录不可访问，请检查挂载与权限")
	}
	root := filepath.Clean(library.Path)
	current := root
	for _, segment := range strings.Split(clean, string(os.PathSeparator)) {
		current = filepath.Join(current, segment)
		info, statErr := os.Lstat(current)
		if statErr != nil || !info.IsDir() || info.Mode()&os.ModeSymlink != 0 {
			return "", fmt.Errorf("增量扫描目录不可访问或包含链接")
		}
	}
	relative, err := filepath.Rel(root, current)
	if err != nil || relative == ".." || strings.HasPrefix(relative, ".."+string(os.PathSeparator)) || filepath.IsAbs(relative) {
		return "", fmt.Errorf("增量扫描目录超出媒体库范围")
	}
	return current, nil
}

// markScanMissing 分批清理未见索引，门禁阻止的下载不能被误判为源文件已删除。
func (a *App) markScanMissing(ctx context.Context, library Library, token string, gate *downloadGate) error {
	if !gate.blockedUnder(library.Path) {
		_, err := a.db.ExecContext(ctx, "UPDATE items SET missing=1 WHERE library_id=? AND scan_token<>? AND "+activeRecycleItem("items"), library.ID, token)
		return err
	}
	// 再取一次快照，覆盖遍历期间刚进入移动或冻结状态的下载任务。
	latest, err := a.loadDownloadGate(ctx)
	if err != nil {
		return err
	}
	var after int64
	for {
		rows, queryErr := a.db.QueryContext(ctx, "SELECT id,relative_path,is_dir FROM items WHERE library_id=? AND scan_token<>? AND id>? AND "+activeRecycleItem("items")+" ORDER BY id LIMIT 200", library.ID, token, after)
		if queryErr != nil {
			return queryErr
		}
		type missingCandidate struct {
			id        int64  // 待判断的索引编号。
			path      string // 媒体库内相对路径。
			directory bool   // 是否为目录漫画。
		}
		candidates := []missingCandidate{}
		for rows.Next() {
			var candidate missingCandidate
			if err = rows.Scan(&candidate.id, &candidate.path, &candidate.directory); err != nil {
				break
			}
			candidates = append(candidates, candidate)
		}
		if err == nil {
			err = rows.Err()
		}
		rows.Close()
		if err != nil {
			return err
		}
		if len(candidates) == 0 {
			return nil
		}
		for _, candidate := range candidates {
			after = candidate.id
			path := filepath.Join(library.Path, filepath.FromSlash(candidate.path))
			oldAllowed, checkErr := gate.allow(path, candidate.directory)
			if checkErr != nil {
				return checkErr
			}
			currentAllowed, checkErr := latest.allow(path, candidate.directory)
			if checkErr != nil {
				return checkErr
			}
			if oldAllowed && currentAllowed {
				if _, err = a.db.ExecContext(ctx, "UPDATE items SET missing=1 WHERE id=? AND scan_token<>?", candidate.id, token); err != nil {
					return err
				}
			}
		}
	}
}

// indexItem 增量更新文件元数据，用户标签、收藏和进度不随扫描覆盖。
func (a *App) indexItem(ctx context.Context, library Library, path string, size int64, modTime int64, isDir bool, token string, sourceTitle string) error {
	relative, err := filepath.Rel(library.Path, path)
	if err != nil {
		return err
	}
	title := strings.TrimSuffix(filepath.Base(path), filepath.Ext(path))
	if isDir {
		title = filepath.Base(path)
	}
	// 仅明确属于已发布插件作品的漫画目录或视频文件采用来源标题，普通媒体保留既有命名规则。
	if (isDir && library.Type == "comic" || !isDir && library.Type == "video") && sourceTitle != "" {
		title = sourceTitle
	} else {
		sourceTitle = ""
	}
	contentMime := fileMIME(path)
	if isDir {
		contentMime = "application/x-comic-directory"
	}
	_, err = a.db.ExecContext(ctx, `INSERT INTO items(library_id,title,type,relative_path,size,mime,added_at,updated_at,mod_time,is_dir,scan_token) VALUES(?,?,?,?,?,?,?,?,?,?,?)
ON CONFLICT(library_id,relative_path) DO UPDATE SET title=CASE WHEN ?<>'' THEN excluded.title ELSE items.title END,size=excluded.size,mod_time=excluded.mod_time,updated_at=CASE WHEN items.size<>excluded.size OR items.mod_time<>excluded.mod_time OR (?<>'' AND items.title<>excluded.title) THEN excluded.updated_at ELSE items.updated_at END,missing=0,scan_token=excluded.scan_token,enrich_state=CASE WHEN items.size<>excluded.size OR items.mod_time<>excluded.mod_time THEN 'pending' ELSE items.enrich_state END,duration=CASE WHEN items.size<>excluded.size OR items.mod_time<>excluded.mod_time THEN 0 ELSE items.duration END,width=CASE WHEN items.size<>excluded.size OR items.mod_time<>excluded.mod_time THEN 0 ELSE items.width END,height=CASE WHEN items.size<>excluded.size OR items.mod_time<>excluded.mod_time THEN 0 ELSE items.height END WHERE `+activeRecycleItem("items"), library.ID, title, library.Type, filepath.ToSlash(relative), size, contentMime, now(), now(), modTime, isDir, token, sourceTitle, sourceTitle)
	if err != nil {
		return fmt.Errorf("写入媒体索引失败: %w", err)
	}
	// 缓存可以安全丢弃；成功处理过的封面若被清理，下一次显式或定期扫描会重建。
	if library.Type != "novel" {
		var itemID int64
		var enrichState string
		if queryErr := a.db.QueryRowContext(ctx, "SELECT id,enrich_state FROM items WHERE library_id=? AND relative_path=? AND "+activeRecycleItem("items"), library.ID, filepath.ToSlash(relative)).Scan(&itemID, &enrichState); queryErr == sql.ErrNoRows {
			return nil // 被占用的原路径要等回收站处理结束，不能将替换文件绑定到旧收藏。
		} else if queryErr != nil {
			return queryErr
		}
		// 所有视频下载、上传和普通扫描共用分集登记，人工覆盖不受自动识别影响。
		if library.Type == "video" {
			if episodeErr := a.syncIndexedVideoEpisode(ctx, library.ID, itemID, filepath.ToSlash(relative), sourceTitle); episodeErr != nil {
				return fmt.Errorf("登记视频分集失败: %w", episodeErr)
			}
		}
		if enrichState == "done" {
			if _, statErr := os.Stat(a.cachePath(Item{ID: itemID, ModTime: modTime, Size: size})); os.IsNotExist(statErr) {
				if _, updateErr := a.db.ExecContext(ctx, "UPDATE items SET enrich_state='pending' WHERE id=? AND enrich_state='done'", itemID); updateErr != nil {
					return updateErr
				}
			}
		}
	}
	_, err = a.db.ExecContext(ctx, "INSERT OR IGNORE INTO jobs(library_id,item_id,kind,created_at,updated_at) SELECT library_id,id,'enrich',?,? FROM items WHERE library_id=? AND relative_path=? AND enrich_state='pending' AND "+activeRecycleItem("items"), now(), now(), library.ID, filepath.ToSlash(relative))
	return err
}

// isImage 判断安全支持的栅格图片类型，避免 SVG 活动内容。
func isImage(path string) bool {
	switch strings.ToLower(filepath.Ext(path)) {
	case ".jpg", ".jpeg", ".png", ".gif", ".webp":
		return true
	}
	return false
}

// matchesType 将文件扩展名映射到首版支持的内容入口。
func matchesType(kind string, path string) bool {
	ext := strings.ToLower(filepath.Ext(path))
	switch kind {
	case "image":
		return isImage(path)
	case "comic":
		return ext == ".cbz"
	case "novel":
		return ext == ".txt" || ext == ".epub"
	case "music":
		return audioMIME(path) != ""
	case "video":
		switch ext {
		case ".mp4", ".m4v", ".mkv", ".webm", ".mov", ".avi", ".flv", ".ts", ".m2ts", ".mpg", ".mpeg":
			return true
		}
	}
	return false
}

// fileMIME 提供稳定媒体类型；未知封装不会假装浏览器一定支持。
func fileMIME(path string) string {
	if audioType := audioMIME(path); audioType != "" {
		return audioType
	}
	switch strings.ToLower(filepath.Ext(path)) {
	case ".mp4", ".m4v":
		return "video/mp4"
	case ".mkv":
		return "video/x-matroska"
	case ".cbz":
		return "application/vnd.comicbook+zip"
	case ".epub":
		return "application/epub+zip"
	case ".txt":
		return "text/plain; charset=utf-8"
	case ".ts", ".m2ts":
		return "video/mp2t"
	case ".flv":
		return "video/x-flv"
	}
	value := mime.TypeByExtension(strings.ToLower(filepath.Ext(path)))
	if value == "" {
		value = "application/octet-stream"
	}
	return value
}
