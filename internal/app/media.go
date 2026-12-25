package app

import (
	"context"
	"errors"
	"fmt"
	"mime"
	"net/http"
	"os"
	"path/filepath"
	"strconv"
	"time"
)

// openSource 使用完整发布门禁打开后台处理所需的原始媒体。
func (a *App) openSource(item Item) (*os.File, error) {
	gate, err := a.loadDownloadGate(a.ctx)
	if err != nil {
		return nil, err
	}
	return a.openSourceWithGate(item, gate)
}

// openMediaSource 在单次 HTTP 读取中按需加载匹配的发布清单。
func (a *App) openMediaSource(ctx context.Context, item Item) (*os.File, error) {
	gate, err := a.loadMediaReadGate(ctx)
	if err != nil {
		return nil, err
	}
	return a.openSourceWithGate(item, gate)
}

// openSourceWithGate 复用本次读取的门禁，以目录句柄打开相对路径并阻止软链接越界。
func (a *App) openSourceWithGate(item Item, gate *downloadGate) (*os.File, error) {
	root, err := a.mediaSourceRoot(item, gate)
	if err != nil {
		return nil, err
	}
	defer root.Close()
	file, err := root.Open(filepath.FromSlash(item.RelativePath))
	if err != nil {
		return nil, fmt.Errorf("原文件不可访问，请检查挂载并重新扫描")
	}
	return file, nil
}

// mediaSourceRoot 先核对物理发布门禁和回收路径，再提供受授权限制的目录句柄。
func (a *App) mediaSourceRoot(item Item, gate *downloadGate) (*os.Root, error) {
	canonical, err := a.allowedPath(item.LibraryPath)
	if err != nil || canonical != item.LibraryPath {
		return nil, fmt.Errorf("媒体挂载已变化或不可访问")
	}
	if err = gate.check(filepath.Join(canonical, filepath.FromSlash(item.RelativePath)), item.IsDir); err != nil {
		return nil, err
	}
	// 旧索引及媒体根内的别名也不能读取已进入回收站的实体。
	if resolved, resolveErr := filepath.EvalSymlinks(filepath.Join(canonical, filepath.FromSlash(item.RelativePath))); resolveErr == nil && recyclePathReserved(resolved) {
		return nil, errRecycleUnsafe
	}
	root, err := os.OpenRoot(canonical)
	if err != nil {
		return nil, fmt.Errorf("媒体目录离线或无读取权限")
	}
	return root, nil
}

// file 通过文件句柄提供 64 位 Range/HEAD，不全量读取或压缩媒体响应。
func (a *App) file(w http.ResponseWriter, r *http.Request) {
	// 原生下载不能携带自定义请求头，使用公开账号绑定拒绝旧标签页串用新 Cookie。
	if values, present := r.URL.Query()["downloadUserId"]; present {
		user := currentUser(r)
		if user == nil || len(values) != 1 || values[0] != strconv.FormatInt(user.ID, 10) {
			fail(w, 401, "登录账号已切换，请重新登录")
			return
		}
	}
	item, ok := a.requestItem(w, r)
	if !ok {
		return
	}
	if item.IsDir {
		fail(w, 400, "图片目录请使用漫画阅读器")
		return
	}
	select {
	case a.streams <- struct{}{}:
		defer func() { <-a.streams }()
	default:
		fail(w, 503, "播放连接较多，请稍后重试")
		return
	}
	file, err := a.openMediaSource(r.Context(), item)
	if err != nil {
		fail(w, 404, err.Error())
		return
	}
	defer file.Close()
	info, err := file.Stat()
	if err != nil || !info.Mode().IsRegular() {
		fail(w, 404, "原文件不存在或不是普通文件")
		return
	}
	// 分片版本仅比较当前文件的纳秒时间与长度，不将其冒充强字节哈希或 HTTP 强验证器。
	version := fmt.Sprintf("%x-%x", info.ModTime().UnixNano(), info.Size())
	w.Header().Set("Cache-Control", "private, no-store")
	if versions := r.Header.Values("X-Qiku-File-Version"); len(versions) != 0 && (len(versions) != 1 || versions[0] != version) {
		a.logger.Warn("原文件分片下载版本已变化，停止当前下载", "item_id", item.ID)
		fail(w, 409, "原文件已变化，请重新下载")
		return
	}
	if item.Type == "image" && r.URL.Query().Get("preview") == "1" && r.URL.Query().Get("download") != "1" {
		a.serveImagePreview(w, r, item, file, info)
		return
	}
	w.Header().Set("Content-Type", item.Mime)
	w.Header().Set("X-Qiku-File-Version", version)
	// 元数据摘要只能作为弱验证器，不冒充经过整文件哈希的字节身份。
	w.Header().Set("ETag", fmt.Sprintf("W/\"%s\"", version))
	disposition := "inline"
	if item.Type == "novel" || item.Type == "comic" {
		disposition = "attachment"
		w.Header().Set("Content-Security-Policy", "sandbox; default-src 'none'")
	}
	if r.URL.Query().Get("download") == "1" {
		disposition = "attachment"
	}
	w.Header().Set("Content-Disposition", mime.FormatMediaType(disposition, map[string]string{"filename": filepath.Base(item.RelativePath)}))
	// ServeContent 使用 Seek 和流式拷贝；连接取消会中断传输并关闭文件。
	http.ServeContent(w, r, info.Name(), info.ModTime(), file)
}

// backup 生成运行中数据库的一致性快照，下载结束后移除临时文件。
func (a *App) backup(w http.ResponseWriter, r *http.Request) {
	snapshot, err := a.createDatabaseSnapshot(r.Context())
	if err != nil {
		if r.Context().Err() != nil {
			return
		}
		var failure *snapshotError
		if errors.As(err, &failure) {
			fail(w, failure.status, failure.text)
		} else {
			fail(w, 500, "数据库备份失败，请稍后重试")
		}
		return
	}
	defer snapshot.Close() // 头后失败由租约记录并汇总，不能再向数据库正文追加JSON。
	w.Header().Set("Content-Type", "application/vnd.sqlite3")
	w.Header().Set("Content-Disposition", fmt.Sprintf("attachment; filename=nas-library-%s.db", time.Now().Format("20060102-150405")))
	a.logger.Info("一致性数据库快照生成并校验通过", "size", snapshot.metadata.SizeBytes, "schema", snapshot.metadata.SchemaVersion, "scope", snapshot.metadata.Scope)
	http.ServeContent(w, r, snapshot.info.Name(), snapshot.info.ModTime(), snapshot.file)
}
