package app

import (
	"crypto/rand"
	"crypto/sha256"
	"database/sql"
	"encoding/hex"
	"errors"
	"fmt"
	"io"
	"mime"
	"net/http"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"time"
)

// uploadPartName 根据不可变服务端编号生成片存储名，不采用用户路径。
func uploadPartName(uploadID, fileID string, index int64) string {
	return "staging/" + uploadID + "/parts/" + fileID + "-" + strconv.FormatInt(index, 10)
}

// syncUploadDirectory 同步固定根内目录项，Windows沿用写穿移动保证。
func syncUploadDirectory(root *os.Root, name string) error {
	dir, err := root.Open(name)
	if err != nil {
		return err
	}
	defer dir.Close()
	return recycleSyncDirectory(dir)
}

// uploadMove 使用已打开父目录执行禁止覆盖且不跨卷复制的移动。
func uploadMove(root *os.Root, old, next string) error {
	if err := uploadCheckParents(root, old); err != nil {
		return err
	}
	if err := uploadCheckParents(root, next); err != nil {
		return err
	}
	from, err := root.Open(filepath.Dir(old))
	if err != nil {
		return err
	}
	defer from.Close()
	to, err := root.Open(filepath.Dir(next))
	if err != nil {
		return err
	}
	defer to.Close()
	if err = recycleRename(from, filepath.Base(old), to, filepath.Base(next)); err != nil {
		return err
	}
	return errors.Join(recycleSyncDirectory(from), recycleSyncDirectory(to))
}

// receive 有界流式接收并校验，网络阶段不持有数据库事务或控制锁。
func (m *uploadManager) receive(w http.ResponseWriter, r *http.Request) {
	u, ok := m.request(w, r)
	if !ok {
		return
	}
	select {
	case m.receivers <- struct{}{}:
		defer func() { <-m.receivers }()
	default:
		w.Header().Set("Retry-After", "2")
		fail(w, 429, "上传请求较多，请稍后重试")
		return
	}
	m.mu.Lock()
	m.active[u.ID]++
	m.mu.Unlock()
	defer func() {
		m.mu.Lock()
		m.active[u.ID]--
		if m.active[u.ID] == 0 {
			delete(m.active, u.ID)
		}
		m.mu.Unlock()
		m.notify()
	}()
	ct, _, err := mime.ParseMediaType(r.Header.Get("Content-Type"))
	if err != nil || ct != "application/octet-stream" {
		fail(w, 415, "分片必须使用二进制正文")
		return
	}
	hash := r.Header.Get("X-Qiku-Part-SHA256")
	if len(r.Header.Values("X-Qiku-Part-SHA256")) != 1 || len(hash) != 64 || strings.ToLower(hash) != hash {
		fail(w, 400, "分片校验摘要无效")
		return
	}
	if _, err = hex.DecodeString(hash); err != nil {
		fail(w, 400, "分片校验摘要无效")
		return
	}
	index, err := strconv.ParseInt(r.PathValue("index"), 10, 64)
	if err != nil || index < 0 || strconv.FormatInt(index, 10) != r.PathValue("index") {
		fail(w, 400, "分片序号无效")
		return
	}
	var f UploadFile
	if m.app.db.QueryRowContext(r.Context(), "SELECT id,size_bytes,part_count FROM upload_files WHERE id=? AND upload_id=?", r.PathValue("fileId"), u.ID).Scan(&f.ID, &f.SizeBytes, &f.PartCount) != nil {
		fail(w, 404, "上传文件不存在")
		return
	}
	if index >= f.PartCount {
		fail(w, 400, "分片序号越界")
		return
	}
	expected := u.ChunkBytes
	if rest := f.SizeBytes - index*u.ChunkBytes; rest < expected {
		expected = rest
	}
	if r.ContentLength > expected {
		fail(w, 413, "分片超过声明长度")
		return
	}
	unlock := m.lock(u.ID)
	u, err = m.byID(r.Context(), u.ID)
	if err == nil && u.State != "receiving" {
		err = fmt.Errorf("当前上传不再接收分片")
	}
	if err == nil {
		err = m.writable(r.Context(), u)
	}
	if err == nil {
		err = m.checkStagingOwner(u)
	}
	if end, e := time.Parse(time.RFC3339Nano, u.ExpiresAt); err == nil && e == nil && time.Now().After(end) {
		err = fmt.Errorf("上传会话已过期")
	}
	unlock()
	if err != nil {
		fail(w, uploadConflictStatus(err), err.Error())
		return
	}
	// 总超时独立于主服务30秒，保持慢请求和停止时的有界资源回收。
	controller := http.NewResponseController(w)
	if controller.SetReadDeadline(time.Now().Add(180*time.Second)) != nil {
		fail(w, 503, "当前连接不支持有界上传")
		return
	}
	defer controller.SetReadDeadline(time.Time{})
	m.mu.Lock()
	err = m.capacity(r.Context(), u.reserved+int64(m.app.config.Uploads.MaxReceivers)*u.ChunkBytes, u.ID)
	m.mu.Unlock()
	if err != nil {
		fail(w, 507, err.Error())
		return
	}
	temp := "staging/" + u.ID + "/receiving/receipt-" + rand.Text()
	if err = uploadCheckParents(m.root, temp); err != nil {
		fail(w, 409, "上传暂存目录身份发生变化")
		return
	}
	out, err := m.root.OpenFile(temp, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0600)
	if err != nil {
		fail(w, 503, "无法写入上传临时文件")
		return
	}
	receiptInfo, err := out.Stat()
	if err != nil {
		out.Close()
		fail(w, 503, "上传临时文件身份不可确认")
		return
	}
	defer func() {
		// 只移除本请求实际创建的文件，目录替换后的同名外来文件必须保留。
		if current, e := m.root.Lstat(temp); e == nil && os.SameFile(receiptInfo, current) {
			_ = m.root.Remove(temp)
		}
	}()
	digest := sha256.New()
	reader := http.MaxBytesReader(w, r.Body, expected)
	n, readErr := io.CopyBuffer(io.MultiWriter(out, digest), reader, make([]byte, 64<<10))
	syncErr := error(nil)
	if readErr == nil && n == expected {
		syncErr = out.Sync()
	}
	closeErr := out.Close()
	if readErr != nil || syncErr != nil || closeErr != nil || n != expected {
		var oversized *http.MaxBytesError
		if errors.As(readErr, &oversized) {
			fail(w, 413, "分片超过声明长度")
		} else {
			fail(w, 422, "分片传输不完整或写盘失败，请重试")
		}
		return
	}
	if hex.EncodeToString(digest.Sum(nil)) != hash {
		fail(w, 422, "分片校验失败，请重新读取原文件")
		return
	}
	m.commitGate.RLock()
	defer m.commitGate.RUnlock()
	unlock = m.lock(u.ID)
	defer unlock()
	u, err = m.byID(r.Context(), u.ID)
	if err != nil || u.State != "receiving" {
		fail(w, 409, "上传已经取消、过期或开始整理")
		return
	}
	if err = m.writable(r.Context(), u); err != nil {
		fail(w, uploadConflictStatus(err), err.Error())
		return
	}
	if err = m.checkStagingOwner(u); err != nil {
		fail(w, 409, "上传工作目录身份已变化，分片未确认")
		return
	}
	// 长请求完成时重新读取Cookie会话，撤销登录不能借旧上下文提交分片。
	live := m.app.sessionUser(r)
	if live == nil || live.ID != u.owner || live.Role != "admin" {
		fail(w, 401, "登录已失效，请重新登录后重试")
		return
	}
	if end, e := time.Parse(time.RFC3339Nano, u.ExpiresAt); e != nil || time.Now().After(end) {
		fail(w, 410, "上传会话已过期")
		return
	}
	var existing string
	var oldSize int64
	err = m.app.db.QueryRowContext(r.Context(), "SELECT sha256,size_bytes FROM upload_parts WHERE file_id=? AND part_index=?", f.ID, index).Scan(&existing, &oldSize)
	if err == nil {
		if existing != hash || oldSize != expected {
			fail(w, 409, "该分片已由不同内容确认，不能覆盖")
			return
		}
		respondUpload(w, 200, map[string]any{"part": uploadPart{index, expected, hash}, "confirmedBytes": u.ConfirmedBytes})
		return
	}
	if err != sql.ErrNoRows {
		fail(w, 500, "分片账本暂不可读取")
		return
	}
	part := uploadPartName(u.ID, f.ID, index)
	if _, statErr := m.root.Lstat(part); statErr == nil {
		// 崩溃可能留下尚未登记的片，只有正文摘要吻合才允许补记。
		old, openErr := m.openRegular(part, expected)
		if openErr != nil {
			fail(w, 409, "分片磁盘状态待核对")
			return
		}
		oldHash := sha256.New()
		_, he := io.CopyBuffer(oldHash, io.LimitReader(old, expected+1), make([]byte, 64<<10))
		old.Close()
		if he != nil || hex.EncodeToString(oldHash.Sum(nil)) != hash {
			fail(w, 409, "未登记分片内容冲突，请取消后重新上传")
			return
		}
	} else if !os.IsNotExist(statErr) {
		fail(w, 503, "分片目录不可访问")
		return
	} else if err = uploadMove(m.root, temp, part); err != nil {
		fail(w, 503, "提交分片文件失败，请刷新确认状态")
		return
	}
	tx, err := m.app.db.BeginTx(r.Context(), nil)
	if err != nil {
		fail(w, 500, "分片确认结果待核对")
		return
	}
	defer tx.Rollback()
	_, err = tx.ExecContext(r.Context(), "INSERT INTO upload_parts(file_id,part_index,size_bytes,sha256) VALUES(?,?,?,?)", f.ID, index, expected, hash)
	if err == nil {
		_, err = tx.ExecContext(r.Context(), "UPDATE uploads SET confirmed_bytes=confirmed_bytes+?,reserved_bytes=MAX(0,reserved_bytes-?),expires_at=?,updated_at=? WHERE id=? AND state='receiving'", expected, expected, m.deadline(u.CreatedAt), now(), u.ID)
	}
	if err != nil || tx.Commit() != nil {
		fail(w, 500, "分片确认结果待核对，请刷新后重试")
		return
	}
	respondUpload(w, 201, map[string]any{"part": uploadPart{index, expected, hash}, "confirmedBytes": u.ConfirmedBytes + expected})
}
