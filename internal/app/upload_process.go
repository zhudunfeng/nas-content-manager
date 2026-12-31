package app

import (
	"context"
	"crypto/sha256"
	"database/sql"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"strconv"
	"strings"
)

// uploadContextReader 在每次固定缓冲读取前响应服务停止，限制取消等待时间。
type uploadContextReader struct {
	ctx    context.Context // 生命周期取消信号。
	reader io.Reader       // 正在流式读取的分片。
}

// Read 在停止后结束后续磁盘读取，不把整个文件留在内存。
func (r uploadContextReader) Read(buffer []byte) (int, error) {
	if err := r.ctx.Err(); err != nil {
		return 0, err
	}
	return r.reader.Read(buffer)
}

// processing 检查当前任务仍持有后台阶段，取消无需等待整批合并。
func (m *uploadManager) processing(ctx context.Context, id string) error {
	u, err := m.byID(ctx, id)
	if err != nil {
		return err
	}
	if u.State != "processing" {
		return fmt.Errorf("上传整理已停止")
	}
	if err = m.writable(ctx, u); err != nil {
		return err
	}
	return m.checkStagingOwner(u)
}

// parts 返回单文件的有界确认账本，查询结束后才读取磁盘。
func (m *uploadManager) parts(ctx context.Context, id string, after int64) ([]uploadPart, error) {
	rows, err := m.app.db.QueryContext(ctx, "SELECT part_index,size_bytes,sha256 FROM upload_parts WHERE file_id=? AND part_index>? ORDER BY part_index LIMIT 256", id, after)
	if err != nil {
		return nil, err
	}
	defer rows.Close()
	out := []uploadPart{}
	for rows.Next() {
		var p uploadPart
		if err = rows.Scan(&p.Index, &p.SizeBytes, &p.SHA256); err != nil {
			return nil, err
		}
		out = append(out, p)
	}
	return out, rows.Err()
}

// openRegular 拒绝链接、重解析点、多硬链接和与预期大小不同的分片。
func (m *uploadManager) openRegular(name string, size int64) (*os.File, error) {
	if err := uploadCheckParents(m.root, name); err != nil {
		return nil, err
	}
	info, err := m.root.Lstat(name)
	if err != nil || !info.Mode().IsRegular() || isSnapshotReparsePoint(info) || info.Size() != size {
		return nil, fmt.Errorf("上传磁盘文件已变化")
	}
	file, err := m.root.Open(name)
	if err != nil {
		return nil, err
	}
	actual, e := file.Stat()
	if e != nil || !os.SameFile(info, actual) {
		file.Close()
		return nil, fmt.Errorf("上传磁盘文件已替换")
	}
	if _, e = recycleIdentity(file, true); e != nil {
		file.Close()
		return nil, e
	}
	return file, nil
}

// unconfirmPart 撤销磁盘不完整的确认并恢复未来空间预约，保留其他正确分片。
func (m *uploadManager) unconfirmPart(ctx context.Context, u Upload, f UploadFile, p uploadPart) {
	m.commitGate.RLock()
	defer m.commitGate.RUnlock()
	if !m.enabled.Load() || ctx.Err() != nil {
		return
	}
	unlock := m.lock(u.ID)
	defer unlock()
	if m.checkStagingOwner(u) != nil {
		return
	}
	tx, err := m.app.db.BeginTx(ctx, nil)
	if err != nil {
		return
	}
	defer tx.Rollback()
	res, err := tx.ExecContext(ctx, "DELETE FROM upload_parts WHERE file_id=? AND part_index=?", f.ID, p.Index)
	if err != nil {
		return
	}
	count, _ := res.RowsAffected()
	if count == 1 {
		// 异常撤销确认推进控制版本，使页面可以接受进度下降并拒绝迟到旧响应。
		res, err = tx.ExecContext(ctx, "UPDATE uploads SET confirmed_bytes=MAX(0,confirmed_bytes-?),reserved_bytes=reserved_bytes+?,revision=revision+1,updated_at=? WHERE id=? AND state NOT IN ('published','publishing')", p.SizeBytes, p.SizeBytes, now(), u.ID)
		if err == nil {
			count, err = res.RowsAffected()
		}
	}
	if err != nil || count != 1 || tx.Commit() != nil {
		return
	}
	_ = m.root.Remove(uploadPartName(u.ID, f.ID, p.Index))
	m.app.logger.Warn("上传分片磁盘事实变化，已撤销确认", "uploadId", u.ID, "fileId", f.ID, "part", p.Index)
}

// mergeFile 流式重算每片与整文件摘要，只有同步成功的完整文件才进入prepared。
func (m *uploadManager) mergeFile(ctx context.Context, u Upload, f UploadFile) (string, int64, error) {
	var count int64
	err := m.app.db.QueryRowContext(ctx, "SELECT COUNT(*) FROM upload_parts WHERE file_id=?", f.ID).Scan(&count)
	if err != nil || count != f.PartCount {
		return "", 0, fmt.Errorf("分片账本不完整，请重试传输")
	}
	name := "staging/" + u.ID + "/prepared/" + f.RelativePath
	if err = uploadMkdir(m.root, filepath.Dir(name)); err != nil {
		return "", 0, fmt.Errorf("无法准备合并目录")
	}
	out, err := m.root.OpenFile(name, os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0600)
	if err != nil {
		return "", 0, fmt.Errorf("无法建立独占合并文件")
	}
	success := false
	created, err := out.Stat()
	if err != nil {
		out.Close()
		return "", 0, err
	}
	defer func() {
		out.Close()
		if !success {
			// 目录被外部替换后，不能按旧文件名删除替代目录里的同名文件。
			if current, e := m.root.Lstat(name); e == nil && os.SameFile(created, current) {
				_ = m.root.Remove(name)
			}
		}
	}()
	whole := sha256.New()
	var total int64
	for index := int64(0); index < f.PartCount; {
		parts, e := m.parts(ctx, f.ID, index-1)
		if e != nil || len(parts) == 0 {
			return "", 0, fmt.Errorf("分片账本不完整")
		}
		for _, p := range parts {
			if err = m.processing(ctx, u.ID); err != nil {
				return "", 0, err
			}
			expected := min(u.ChunkBytes, f.SizeBytes-index*u.ChunkBytes)
			if p.Index != index || p.SizeBytes != expected {
				return "", 0, fmt.Errorf("分片账本序号或长度不完整")
			}
			source, e := m.openRegular(uploadPartName(u.ID, f.ID, p.Index), p.SizeBytes)
			if e != nil {
				m.unconfirmPart(ctx, u, f, p)
				return "", 0, fmt.Errorf("分片在磁盘中丢失或变化，请重试传输")
			}
			partHash := sha256.New()
			n, e := io.CopyBuffer(io.MultiWriter(out, whole, partHash), uploadContextReader{ctx, io.LimitReader(source, p.SizeBytes+1)}, make([]byte, 64<<10))
			source.Close()
			if e != nil || n != p.SizeBytes || hex.EncodeToString(partHash.Sum(nil)) != p.SHA256 {
				if e == nil {
					m.unconfirmPart(ctx, u, f, p)
				}
				return "", 0, fmt.Errorf("分片正文校验不通过，请重试传输")
			}
			total += n
			index++
		}
	}
	if total != f.SizeBytes {
		return "", 0, fmt.Errorf("合并后文件长度不一致")
	}
	if err = out.Sync(); err != nil {
		return "", 0, fmt.Errorf("合并文件同步失败")
	}
	info, err := out.Stat()
	if err != nil {
		return "", 0, err
	}
	if err = out.Close(); err != nil {
		return "", 0, err
	}
	if err = syncUploadDirectory(m.root, filepath.Dir(name)); err != nil {
		return "", 0, err
	}
	if err = m.validateFile(ctx, u, f, name); err != nil {
		return "", 0, err
	}
	success = true
	return hex.EncodeToString(whole.Sum(nil)), info.ModTime().UnixNano(), nil
}

// process 从保留分片重新构造完整批次，失败保留自有prepared身份与确认账本。
func (m *uploadManager) process(u Upload) {
	ctx, cancel := context.WithCancel(m.app.ctx)
	m.mu.Lock()
	m.workCancels[u.ID] = cancel
	m.mu.Unlock()
	defer func() { cancel(); m.mu.Lock(); delete(m.workCancels, u.ID); m.mu.Unlock() }()
	if err := m.processing(ctx, u.ID); err != nil {
		if ctx.Err() == nil && !errors.Is(err, errUploadDisabled) {
			m.updateWorkError(ctx, u.ID, "blocked", "上传目标或原管理员资格不可用，请恢复后显式重试")
		}
		return
	}
	if err := m.stagingOwned(u); err != nil {
		if ctx.Err() == nil {
			m.updateWorkError(ctx, u.ID, "blocked", "暂存目录存在未知条目，请核对后重试整理")
		}
		return
	}
	files, err := m.allFiles(ctx, u.ID)
	if err != nil || len(files) != u.FileCount {
		if ctx.Err() == nil {
			m.updateWorkError(ctx, u.ID, "failed", "上传文件清单不完整")
		}
		return
	}
	if err = uploadMP4PathCollision(files); err != nil {
		m.updateWorkError(ctx, u.ID, "failed", err.Error())
		return
	}
	if ctx.Err() != nil {
		return
	}
	if err = m.clearPrepared(u); err != nil {
		if ctx.Err() == nil {
			m.updateWorkError(ctx, u.ID, "failed", "上次整理目录暂不可清理，请重试")
		}
		return
	}
	_, _ = m.app.db.ExecContext(ctx, "UPDATE uploads SET stage='validating',reserved_bytes=total_bytes,updated_at=? WHERE id=? AND state='processing'", now(), u.ID)
	for _, f := range files {
		current, e := m.byID(ctx, u.ID)
		if e != nil || current.State != "processing" {
			return
		}
		m.mu.Lock()
		e = m.capacity(ctx, current.reserved, u.ID)
		m.mu.Unlock()
		if e == nil {
			var hash string
			var modTime int64
			hash, modTime, e = m.mergeFile(ctx, u, f)
			if e == nil {
				_, e = m.app.db.ExecContext(ctx, "UPDATE upload_files SET sha256=?,mod_time=? WHERE id=? AND upload_id=?", hash, modTime, f.ID, u.ID)
				if e == nil {
					_, e = m.app.db.ExecContext(ctx, "UPDATE uploads SET reserved_bytes=MAX(0,reserved_bytes-?),updated_at=? WHERE id=? AND state='processing'", f.SizeBytes, now(), u.ID)
				}
				if e == nil && strings.EqualFold(filepath.Ext(f.RelativePath), ".avi") {
					_, e = m.app.db.ExecContext(ctx, "UPDATE uploads SET stage='transcoding',updated_at=? WHERE id=? AND state='processing'", now(), u.ID)
					if e == nil {
						e = m.transcodePreparedAVI(ctx, u, f)
					}
					if e == nil {
						_, e = m.app.db.ExecContext(ctx, "UPDATE uploads SET stage='validating',updated_at=? WHERE id=? AND state='processing'", now(), u.ID)
					}
				}
			}
		}
		if e != nil {
			if ctx.Err() != nil || errors.Is(e, errUploadDisabled) {
				return
			}
			current, _ = m.byID(ctx, u.ID)
			if current.State == "processing" {
				// 保留自有prepared目录与已完成合并文件，下次重试核对身份后再清理。
				_, _ = m.app.db.ExecContext(ctx, "UPDATE uploads SET reserved_bytes=MAX(0,2*total_bytes-confirmed_bytes) WHERE id=? AND state='processing'", u.ID)
				m.updateWorkError(ctx, u.ID, "failed", e.Error())
			}
			return
		}
	}
	m.commitGate.RLock()
	if !m.enabled.Load() {
		m.commitGate.RUnlock()
		return
	}
	unlock := m.lock(u.ID)
	current, e := m.byID(ctx, u.ID)
	if e != nil || current.State != "processing" {
		unlock()
		m.commitGate.RUnlock()
		return
	}
	if e = m.writable(ctx, current); e != nil {
		unlock()
		m.commitGate.RUnlock()
		m.updateWorkError(ctx, u.ID, "blocked", "发布前目标或管理员资格已变化，请恢复后重试")
		return
	}
	_, e = m.app.db.ExecContext(ctx, "UPDATE uploads SET state='publishing',stage='publishing',revision=revision+1,updated_at=? WHERE id=? AND state='processing'", now(), u.ID)
	unlock()
	m.commitGate.RUnlock()
	if e == nil {
		current.State = "publishing"
		m.publish(current)
	}
}

// updateWorkError 将后台失败判定与开关同步，关闭后又立即启用也不能误报已取消的工作。
func (m *uploadManager) updateWorkError(ctx context.Context, id, state, message string) {
	m.commitGate.RLock()
	defer m.commitGate.RUnlock()
	if ctx.Err() == nil {
		m.updateError(id, state, message)
	}
}

// verifyPrepared 按冻结清单确认目录中只有预期常规文件，恢复发布时重算整文件摘要。
func (m *uploadManager) verifyPrepared(ctx context.Context, u Upload, base string, hash bool) error {
	files, err := m.allFiles(ctx, u.ID)
	if err != nil || len(files) != u.FileCount {
		return fmt.Errorf("发布清单不完整")
	}
	expected := make(map[string]bool, len(files))
	for _, f := range files {
		path, size, expectedDigest, modTime := f.RelativePath, f.SizeBytes, f.SHA256, f.modTime
		if f.PublishedPath != "" {
			if !validUploadFileOutput(f.PublishedPath, f.tempPath, f.PublishedSizeBytes, f.publishedSHA256, f.publishedModTime) {
				return fmt.Errorf("MP4发布验证记录不完整")
			}
			path, size, expectedDigest, modTime = f.PublishedPath, f.PublishedSizeBytes, f.publishedSHA256, f.publishedModTime
		}
		if _, err = uploadPath(path); err != nil || len(expectedDigest) != 64 || modTime == 0 {
			return fmt.Errorf("发布验证记录不完整")
		}
		expected[path] = true
		file, e := m.openRegular(base+"/"+path, size)
		if e != nil {
			return fmt.Errorf("发布文件缺失或身份变化")
		}
		info, e := file.Stat()
		if e == nil && info.ModTime().UnixNano() != modTime {
			e = fmt.Errorf("发布文件版本变化")
		}
		if e == nil && hash {
			actualDigest := sha256.New()
			_, e = io.CopyBuffer(actualDigest, uploadContextReader{ctx, file}, make([]byte, 64<<10))
			if e == nil && hex.EncodeToString(actualDigest.Sum(nil)) != expectedDigest {
				e = fmt.Errorf("发布文件摘要变化")
			}
		}
		file.Close()
		if e != nil {
			return e
		}
	}
	return m.walkPrepared(base, "", expected)
}

// walkPrepared 有界确认成品目录没有未知文件、链接或特殊条目。
func (m *uploadManager) walkPrepared(base, relative string, expected map[string]bool) error {
	name := base
	if relative != "" {
		name += "/" + relative
	}
	dir, err := m.root.Open(name)
	if err != nil {
		return err
	}
	entries, err := dir.ReadDir(10002)
	dir.Close()
	if err != nil && err != io.EOF {
		return err
	}
	if len(entries) > 10001 {
		return fmt.Errorf("发布目录条目超出预算")
	}
	for _, entry := range entries {
		child := entry.Name()
		if relative != "" {
			child = relative + "/" + child
		}
		info, e := m.root.Lstat(base + "/" + child)
		if e != nil || isSnapshotReparsePoint(info) {
			return fmt.Errorf("发布目录包含链接")
		}
		if info.IsDir() {
			if strings.Count(child, "/") >= 16 {
				return fmt.Errorf("发布目录过深")
			}
			if err = m.walkPrepared(base, child, expected); err != nil {
				return err
			}
		} else if !info.Mode().IsRegular() || !expected[child] {
			return fmt.Errorf("发布目录包含未知文件")
		}
	}
	return nil
}

// publish 从持久发布意图恢复禁止覆盖的整目录移动，任何冲突进入人工对账状态。
func (m *uploadManager) publish(u Upload) {
	ctx, cancel := context.WithCancel(m.app.ctx)
	m.mu.Lock()
	m.workCancels[u.ID] = cancel
	m.mu.Unlock()
	defer func() { cancel(); m.mu.Lock(); delete(m.workCancels, u.ID); m.mu.Unlock() }()
	if !m.enabled.Load() {
		return
	}
	unlock := m.lock(u.ID)
	u, err := m.byID(ctx, u.ID)
	if err != nil || u.State != "publishing" {
		unlock()
		return
	}
	if err = m.writable(ctx, u); err != nil {
		unlock()
		if ctx.Err() == nil && !errors.Is(err, errUploadDisabled) {
			m.updateWorkError(ctx, u.ID, "blocked", "发布目标或原管理员资格不可用，请恢复后显式重试")
		}
		return
	}
	if err = m.stagingOwned(u); err != nil {
		unlock()
		if ctx.Err() == nil {
			m.updateWorkError(ctx, u.ID, "recovery_required", "发布暂存中存在未知条目，请核对后再恢复")
		}
		return
	}
	// 唯一后台工作者拥有发布流程；耗时校验不占会话锁，避免等待控制请求间接阻塞开关。
	unlock()
	prepared := "staging/" + u.ID + "/prepared"
	final := "complete/" + u.ContentType + "/" + u.ID
	_, finalErr := m.root.Lstat(final)
	_, preparedErr := m.root.Lstat(prepared)
	switch {
	case finalErr == nil && os.IsNotExist(preparedErr):
		err = m.verifyPrepared(ctx, u, final, true)
	case os.IsNotExist(finalErr) && preparedErr == nil:
		err = m.verifyPrepared(ctx, u, prepared, false)
	default:
		err = fmt.Errorf("发布目录存在冲突或缺失")
	}
	// 恢复时的整文件校验不持开关锁；只有最终移动和账本确认与关闭操作线性化。
	m.commitGate.RLock()
	defer m.commitGate.RUnlock()
	if !m.enabled.Load() || ctx.Err() != nil {
		return
	}
	unlock = m.lock(u.ID)
	defer unlock()
	current, readErr := m.byID(ctx, u.ID)
	if readErr != nil || current.State != "publishing" {
		return
	}
	if err == nil {
		err = m.writable(ctx, current)
	}
	if err == nil {
		err = m.stagingOwned(current)
	}
	if err == nil && os.IsNotExist(finalErr) && preparedErr == nil {
		err = uploadMkdir(m.root, "complete/"+u.ContentType)
		if err == nil {
			err = uploadMove(m.root, prepared, final)
		}
	}
	if err != nil {
		if ctx.Err() == nil {
			m.updateError(u.ID, "recovery_required", "发布结果待核对，已保留原分片与成品目录")
		}
		return
	}
	_, err = m.app.db.ExecContext(ctx, "UPDATE uploads SET state='published',stage='',import_state='pending',reserved_bytes=0,error='',revision=revision+1,updated_at=? WHERE id=? AND state='publishing'", now(), u.ID)
	if err != nil {
		return
	}
	if m.stagingOwned(u) == nil {
		_ = m.root.RemoveAll("staging/" + u.ID)
	} else {
		m.app.logger.Warn("本地上传已发布，未知暂存条目已保留", "uploadId", u.ID)
	}
	_ = syncUploadDirectory(m.root, "staging")
	m.app.logger.Info("本地上传整批已发布", "uploadId", u.ID, "type", u.ContentType, "files", u.FileCount)
	m.notify()
}

// importUpload 复用原扫描器并核对实际路径、大小、版本，扫描失败保留成品。
func (m *uploadManager) importUpload(u Upload) {
	m.commitGate.RLock()
	defer m.commitGate.RUnlock()
	if !m.enabled.Load() {
		return
	}
	ctx := m.app.ctx
	if err := m.writable(ctx, u); err != nil {
		_, _ = m.app.db.ExecContext(ctx, "UPDATE uploads SET import_state='failed',error='原上传目标或账号不可用，文件已保留',updated_at=? WHERE id=? AND state='published'", now(), u.ID)
		return
	}
	files, err := m.allFiles(ctx, u.ID)
	if err != nil {
		return
	}
	targets := map[string]int64{}
	versions := map[string]int64{}
	for _, f := range files {
		path, size, modTime := f.RelativePath, f.SizeBytes, f.modTime
		if f.PublishedPath != "" {
			if !validUploadFileOutput(f.PublishedPath, f.tempPath, f.PublishedSizeBytes, f.publishedSHA256, f.publishedModTime) {
				_, _ = m.app.db.ExecContext(ctx, "UPDATE uploads SET import_state='failed',error='MP4发布事实无效，文件仍已保留',revision=revision+1,updated_at=? WHERE id=? AND state='published'", now(), u.ID)
				return
			}
			path, size, modTime = f.PublishedPath, f.PublishedSizeBytes, f.publishedModTime
		}
		relative := u.ID + "/" + path
		if u.ContentType == "comic" && isImage(path) {
			relative = filepath.ToSlash(filepath.Dir(relative))
			targets[relative] += size
		} else {
			targets[relative] = size
		}
		if modTime > versions[relative] {
			versions[relative] = modTime
		}
	}
	ids, covered, err := m.app.collectionCovered(ctx, u.LibraryID, targets, versions)
	if err != nil {
		return
	}
	if covered {
		data, _ := json.Marshal(ids)
		_, err = m.app.db.ExecContext(ctx, "UPDATE uploads SET import_state='imported',stage='',item_ids=?,error='',revision=revision+1,updated_at=? WHERE id=? AND state='published'", string(data), now(), u.ID)
		if err == nil {
			m.app.logger.Info("本地上传入库覆盖已确认", "uploadId", u.ID, "items", len(ids))
		}
		return
	}
	// 后台扫描编号保存在stage，重启后仍可判断原扫描的真实结果。
	if strings.HasPrefix(u.Stage, "scan:") {
		jobID, e := strconv.ParseInt(strings.TrimPrefix(u.Stage, "scan:"), 10, 64)
		var status string
		if e == nil {
			e = m.app.db.QueryRowContext(ctx, "SELECT status FROM jobs WHERE id=? AND library_id=?", jobID, u.LibraryID).Scan(&status)
		}
		if e != nil && e != sql.ErrNoRows {
			return
		}
		if status == "queued" || status == "running" {
			_, _ = m.app.db.ExecContext(ctx, "UPDATE uploads SET import_state=? WHERE id=?", map[bool]string{true: "scanning", false: "queued"}[status == "running"], u.ID)
			return
		}
		_, _ = m.app.db.ExecContext(ctx, "UPDATE uploads SET import_state='failed',error='扫描未覆盖全部文件，请检查扫描结果后仅重试入库',revision=revision+1,updated_at=? WHERE id=?", now(), u.ID)
		return
	}
	// 上传发布目录由上传编号唯一确定，只登记该目录的即时增量范围。
	job, err := m.app.enqueueIncrementalScan(u.LibraryID, u.ID)
	if err != nil {
		return
	}
	m.app.logger.InfoContext(ctx, "本地上传已安排目标目录增量扫描", "uploadId", u.ID, "libraryId", u.LibraryID, "jobId", job.ID)
	_, _ = m.app.db.ExecContext(ctx, "UPDATE uploads SET import_state='queued',stage=?,updated_at=? WHERE id=? AND state='published'", fmt.Sprintf("scan:%d", job.ID), now(), u.ID)
}

// reconcileUploadParts 启动时按磁盘长度和唯一身份撤销不存在的确认，正文在合并时再次校验。
func (m *uploadManager) reconcileUploadParts() {
	rows, err := m.app.db.QueryContext(m.app.ctx, "SELECT "+uploadColumns+" FROM uploads WHERE root=? AND state IN ('receiving','processing','failed','blocked')", m.app.config.Uploads.Root)
	if err != nil {
		return
	}
	uploads := []Upload{}
	for rows.Next() {
		u, e := scanUpload(rows)
		if e != nil {
			err = e
			break
		}
		uploads = append(uploads, u)
	}
	err = errors.Join(err, rows.Err(), rows.Close())
	if err != nil {
		return
	}
	for _, u := range uploads {
		if m.checkRoot(&u) != nil {
			return
		}
		if e := m.checkStagingOwner(u); e != nil {
			m.updateWorkError(m.app.ctx, u.ID, "blocked", "上传暂存目录归属发生变化，请核对后再恢复")
			continue
		}
		files, e := m.allFiles(m.app.ctx, u.ID)
		if e != nil {
			return
		}
		for _, f := range files {
			for after := int64(-1); ; {
				parts, e := m.parts(m.app.ctx, f.ID, after)
				if e != nil {
					return
				}
				if len(parts) == 0 {
					break
				}
				for _, p := range parts {
					file, e := m.openRegular(uploadPartName(u.ID, f.ID, p.Index), p.SizeBytes)
					if e != nil {
						m.unconfirmPart(m.app.ctx, u, f, p)
					} else {
						file.Close()
					}
					after = p.Index
				}
			}
		}
	}
}
