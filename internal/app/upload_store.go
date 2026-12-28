package app

import (
	"context"
	"crypto/sha256"
	"database/sql"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"net/http"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"sync"
	"sync/atomic"
	"time"
	"unicode"
	"unicode/utf8"

	"golang.org/x/text/unicode/norm"
)

// errUploadDisabled 表示管理员暂停上传，不应转换为整理或入库失败。
var errUploadDisabled = errors.New("本地上传已关闭，可在能力设置中启用")

// uploadConflictStatus 将明确关闭映射为能力不可用，保留其他会话冲突的原有状态。
func uploadConflictStatus(err error) int {
	if errors.Is(err, errUploadDisabled) {
		return http.StatusServiceUnavailable
	}
	return http.StatusConflict
}

// uploadManager 管理固定根句柄、会话锁、容量预约和生命周期内后台整理。
type uploadManager struct {
	app         *App                          // 所属服务。
	root        *os.Root                      // 固定根访问句柄。
	identity    string                        // 实际卷目录身份。
	reason      atomic.Value                  // 安全的存储不可用原因，值类型固定为string。
	enabled     atomic.Bool                   // 当前持久偏好，独立于不可变部署配置。
	ready       atomic.Bool                   // 固定根成功打开后的发布标记，此后根与身份不再修改。
	reconcile   atomic.Bool                   // 首次打开根后由唯一后台工作者执行一次分片对账。
	commitGate  sync.RWMutex                  // 将设置切换与控制、确认分片和最终发布线性化。
	settingsMu  sync.Mutex                    // 串行化持久设置与有限幂等回执。
	settings    uploadSettingsState           // 当前持久设置快照，仅由settingsMu保护。
	saved       bool                          // 是否已有已保存的应用设置。
	settingsErr string                        // 初始设置损坏时拒绝覆盖，由settingsMu保护。
	mu          sync.Mutex                    // 仅保护锁注册及空间预约，不覆盖网络或磁盘。
	locks       map[string]*uploadLock        // 仅有使用者的会话控制锁。
	active      map[string]int                // 各会话正在接收的请求数。
	workCancels map[string]context.CancelFunc // 活动整理的取消函数，不保存文件内容。
	receivers   chan struct{}                 // 接收请求上限。
	wake        chan struct{}                 // 后台唤醒通知。
}

// uploadLock 通过引用计数在最后一个使用者退出后释放注册项。
type uploadLock struct {
	mutex sync.Mutex // 单会话控制互斥。
	refs  int        // 等待与持有该锁的使用者数。
}

// lock 返回会话锁并立即获取，登记数受持久会话限额约束。
func (m *uploadManager) lock(id string) func() {
	m.mu.Lock()
	l := m.locks[id]
	if l == nil {
		l = &uploadLock{}
		m.locks[id] = l
	}
	l.refs++
	m.mu.Unlock()
	l.mutex.Lock()
	return func() {
		l.mutex.Unlock()
		m.mu.Lock()
		l.refs--
		if l.refs == 0 {
			delete(m.locks, id)
		}
		m.mu.Unlock()
	}
}

// uploadKind 只允许本次需求四类内容。
func uploadKind(kind string) bool {
	return kind == "video" || kind == "comic" || kind == "novel" || kind == "image"
}

// uploadDigest 对有界控制数据计算协议摘要。
func uploadDigest(value any) string {
	body, _ := json.Marshal(value)
	sum := sha256.Sum256(body)
	return hex.EncodeToString(sum[:])
}

// uploadPath 验证可移植路径，拒绝规范化和大小写碰撞前的危险字面值。
func uploadPath(name string) (string, error) {
	if !utf8.ValidString(name) || len(name) == 0 || len(name) > 512 || strings.ContainsAny(name, "\\:\x00<>\"|?*") || strings.HasPrefix(name, "/") || norm.NFC.String(name) != name {
		return "", fmt.Errorf("文件路径无效或不是规范 Unicode")
	}
	parts := strings.Split(name, "/")
	if len(parts) > 16 {
		return "", fmt.Errorf("文件目录超过16层")
	}
	for _, p := range parts {
		if p == "" || p == "." || p == ".." || len(p) > 200 || strings.HasSuffix(p, ".") || strings.HasSuffix(p, " ") {
			return "", fmt.Errorf("文件路径含危险名称")
		}
		for _, c := range p {
			if unicode.IsControl(c) {
				return "", fmt.Errorf("文件名不能含控制字符")
			}
		}
		base := strings.ToUpper(strings.TrimRight(strings.SplitN(p, ".", 2)[0], " "))
		if base == "CON" || base == "PRN" || base == "AUX" || base == "NUL" || base == "CONIN$" || base == "CONOUT$" || len([]rune(base)) == 4 && (strings.HasPrefix(base, "COM") || strings.HasPrefix(base, "LPT")) && strings.ContainsAny(string([]rune(base)[3:]), "123456789¹²³") {
			return "", fmt.Errorf("文件名为系统保留名称")
		}
	}
	return name, nil
}

// uploadFileLimit 将现有阅读预算应用于传输清单。
func uploadFileLimit(kind, path string, size int64, max int64) bool {
	if size <= 0 || size > max {
		return false
	}
	if kind == "comic" && isImage(path) {
		return size <= maxPageBytes
	}
	if !matchesType(kind, path) {
		return false
	}
	switch strings.ToLower(filepath.Ext(path)) {
	case ".txt":
		return size <= maxTextBytes
	case ".epub":
		return size <= 64<<20
	case ".cbz":
		return size <= maxArchiveBytes
	}
	if kind == "image" {
		return size <= 32<<20
	}
	return true
}

// uploadColumns 与 scanUpload 保持唯一查询顺序，私有字段不会序列化。
const uploadColumns = "id,content_type,title,target_id,library_id,state,stage,import_state,revision,file_count,total_bytes,confirmed_bytes,chunk_bytes,expires_at,error,item_ids,created_at,updated_at,owner_id,root,root_identity,request_id,intent,manifest_hash,reserved_bytes"

// scanUpload 从单行查询解码会话及真实入库编号。
func scanUpload(row interface{ Scan(...any) error }) (Upload, error) {
	var u Upload
	var ids string
	err := row.Scan(&u.ID, &u.ContentType, &u.Title, &u.TargetID, &u.LibraryID, &u.State, &u.Stage, &u.ImportState, &u.Revision, &u.FileCount, &u.TotalBytes, &u.ConfirmedBytes, &u.ChunkBytes, &u.ExpiresAt, &u.Error, &ids, &u.CreatedAt, &u.UpdatedAt, &u.owner, &u.root, &u.rootIdentity, &u.requestID, &u.intent, &u.manifestHash, &u.reserved)
	u.ItemIDs = []int64{}
	if err == nil && json.Unmarshal([]byte(ids), &u.ItemIDs) != nil {
		err = fmt.Errorf("上传入库记录损坏")
	}
	u.ItemCount = len(u.ItemIDs)
	if len(u.ItemIDs) > 100 {
		u.ItemIDs = u.ItemIDs[:100]
	}
	return u, err
}

// byID 查询服务端事实，不接受浏览器传入路径或所有者。
func (m *uploadManager) byID(ctx context.Context, id string) (Upload, error) {
	return scanUpload(m.app.db.QueryRowContext(ctx, "SELECT "+uploadColumns+" FROM uploads WHERE id=?", id))
}

// request 绑定当前真实用户与原拥有者，猜测会话统一为不存在。
func (m *uploadManager) request(w http.ResponseWriter, r *http.Request) (Upload, bool) {
	id := r.PathValue("id")
	if !validDownloadUUID(id) {
		fail(w, 404, "上传任务不存在")
		return Upload{}, false
	}
	u, err := m.byID(r.Context(), id)
	if err != nil || u.owner != currentUser(r).ID {
		fail(w, 404, "上传任务不存在")
		return u, false
	}
	return u, true
}

// files 分页读取清单及持久确认字节，不在打开游标期间做嵌套查询。
func (m *uploadManager) files(ctx context.Context, id, after string, limit int) ([]UploadFile, error) {
	rows, err := m.app.db.QueryContext(ctx, `SELECT f.id,f.client_file_id,f.relative_path,f.size_bytes,f.last_modified_ms,f.part_count,f.sha256,f.mod_time,COALESCE((SELECT SUM(p.size_bytes) FROM upload_parts p WHERE p.file_id=f.id),0),COALESCE(o.relative_path,''),COALESCE(o.temp_path,''),COALESCE(o.size_bytes,0),COALESCE(o.sha256,''),COALESCE(o.mod_time,0)
		FROM upload_files f LEFT JOIN upload_file_outputs o ON o.file_id=f.id WHERE f.upload_id=? AND f.id>? ORDER BY f.id LIMIT ?`, id, after, limit)
	if err != nil {
		return nil, err
	}
	defer rows.Close()
	out := []UploadFile{}
	for rows.Next() {
		var f UploadFile
		if err = rows.Scan(&f.ID, &f.ClientFileID, &f.RelativePath, &f.SizeBytes, &f.LastModifiedMs, &f.PartCount, &f.SHA256, &f.modTime, &f.ConfirmedBytes, &f.PublishedPath, &f.tempPath, &f.PublishedSizeBytes, &f.publishedSHA256, &f.publishedModTime); err != nil {
			return nil, err
		}
		out = append(out, f)
	}
	return out, rows.Err()
}

// allFiles 只在有界后台验证使用，读取后立即释放唯一数据库连接。
func (m *uploadManager) allFiles(ctx context.Context, id string) ([]UploadFile, error) {
	return m.files(ctx, id, "", 10001)
}

// pagination 校验轻量分页，不允许负数和非规范游标序号。
func pagination(r *http.Request, max int) (int, bool) {
	v := r.URL.Query().Get("pageSize")
	if v == "" {
		return max, true
	}
	n, e := strconv.Atoi(v)
	return n, e == nil && n > 0 && n <= max
}

// checkRoot 每次关键磁盘操作验证当前路径仍指向原来的根目录。
func (m *uploadManager) checkRoot(u *Upload) error {
	if !m.enabled.Load() {
		return errUploadDisabled
	}
	if !m.ready.Load() {
		return fmt.Errorf("本地上传未启用或存储不可用")
	}
	file, err := m.root.Open(".")
	if err != nil {
		return fmt.Errorf("上传存储不可访问")
	}
	defer file.Close()
	id, err := recycleIdentity(file, false)
	if err != nil || id != m.identity {
		return fmt.Errorf("上传卷身份发生变化")
	}
	current, err := os.Lstat(m.app.config.Uploads.Root)
	opened, oe := file.Stat()
	if err != nil || oe != nil || isSnapshotReparsePoint(current) || !os.SameFile(current, opened) {
		return fmt.Errorf("上传目录已替换")
	}
	if u != nil && (u.root != m.app.config.Uploads.Root || u.rootIdentity != m.identity) {
		return fmt.Errorf("原上传存储与当前配置不一致")
	}
	return nil
}

// writable 在当前身份、目标、过期状态与原卷之间重新核对写入资格。
func (m *uploadManager) writable(ctx context.Context, u Upload) error {
	if err := m.checkRoot(&u); err != nil {
		return err
	}
	var enabled int
	var role string
	if m.app.db.QueryRowContext(ctx, "SELECT disabled,role FROM users WHERE id=?", u.owner).Scan(&enabled, &role) != nil || enabled != 0 || role != "admin" {
		return fmt.Errorf("原上传账号不再具有管理员权限")
	}
	var path, kind string
	if m.app.db.QueryRowContext(ctx, "SELECT path,type FROM libraries WHERE id=?", u.LibraryID).Scan(&path, &kind) != nil || kind != u.ContentType || downloadPathKey(path) != downloadPathKey(filepath.Join(u.root, "complete", u.ContentType)) {
		return fmt.Errorf("目标媒体库已删除或变化，请保留文件并检查配置")
	}
	return nil
}

// deadline 根据最后确认进展与最长寿命形成确定保留截止时间。
func (m *uploadManager) deadline(created string) string {
	end := time.Now().UTC().Add(time.Duration(m.app.config.Uploads.IdleHours) * time.Hour)
	start, _ := time.Parse(time.RFC3339Nano, created)
	max := start.Add(time.Duration(m.app.config.Uploads.MaxAgeDays) * 24 * time.Hour)
	if end.After(max) {
		end = max
	}
	return end.Format(time.RFC3339Nano)
}

// capacity 在全局控制锁下核对其他任务未来峰值预约与实际余量。
func (m *uploadManager) capacity(ctx context.Context, need int64, except string) error {
	free, err := freeDiskBytes(m.app.config.Uploads.Root)
	if err != nil {
		return fmt.Errorf("无法读取上传卷剩余空间")
	}
	var reserved int64
	err = m.app.db.QueryRowContext(ctx, "SELECT COALESCE(SUM(reserved_bytes),0) FROM uploads WHERE id<>? AND root=?", except, m.app.config.Uploads.Root).Scan(&reserved)
	if err != nil {
		return err
	}
	if need < 0 || reserved < 0 || uint64(need)+uint64(reserved)+m.app.config.Uploads.MinFreeBytes > free {
		return fmt.Errorf("上传卷空间不足，需要为分片与合并保留约两倍文件空间")
	}
	return nil
}

// notify 唤醒后台，重复通知不积累无界任务。
func (m *uploadManager) notify() {
	select {
	case m.wake <- struct{}{}:
	default:
	}
}

// updateError 保留可解释状态且不把原始路径或底层错误写入响应。
func (m *uploadManager) updateError(id, state, message string) {
	if !m.enabled.Load() {
		return
	}
	_, _ = m.app.db.ExecContext(m.app.ctx, "UPDATE uploads SET state=?,error=?,revision=revision+1,updated_at=? WHERE id=? AND state IN ('processing','publishing')", state, message, now(), id)
	m.app.logger.Warn("本地上传暂未完成", "uploadId", id, "state", state, "reason", message)
}

// uploadMissing 把数据库未命中安全转为业务不存在。
func uploadMissing(err error) bool { return err == sql.ErrNoRows }
