package app

import (
	"bytes"
	"context"
	"encoding/binary"
	"fmt"
	"io"
	"net/http"
	"os"
	"time"
)

// heifPreviewSlot 限制同一服务进程同时执行的 HEIF 解码数。
var heifPreviewSlot = make(chan struct{}, 1)

// heifWaitLimit 是封面或大图等待现有转换完成的最长时间，不计入实际解码时间。
const heifWaitLimit = 5 * time.Second

// heifCoverQueue 同时只允许有限封面请求等待共享解码器。
var heifCoverQueue = make(chan struct{}, 8)

// heifCoverFailures 在持有共享解码名额时读写，限制坏图重复启动解码器。
var heifCoverFailures = make(map[heifCoverVersion]time.Time)

// heifCoverVersion 隔离进程内失败记录，不影响已更换的原文件。
type heifCoverVersion struct {
	cachePath string // 当前实例与条目版本对应的缓存位置。
	mtime     int64  // 打开文件的纳秒修改时间。
	size      int64  // 打开文件的字节长度。
}

// heifPreviewError 保留大图接口的 HTTP 状态与中文提示，封面失败时继续显示占位。
type heifPreviewError struct {
	status int    // 大图请求的 HTTP 状态。
	text   string // 面向用户的中文提示。
}

// Error 返回转换失败的中文说明。
func (e *heifPreviewError) Error() string { return e.text }

// imagePreviewMIME 只允许浏览器安全显示的栅格内容，不根据上传后缀猜测格式。
func imagePreviewMIME(header []byte) string {
	switch kind := http.DetectContentType(header); kind {
	case "image/jpeg", "image/png", "image/gif", "image/webp":
		return kind
	}
	if len(header) < 16 || string(header[4:8]) != "ftyp" {
		return ""
	}
	size := binary.BigEndian.Uint32(header[:4])
	if size < 16 || size%4 != 0 {
		return ""
	}
	// 只识别文件类型盒的主品牌及可见兼容品牌，跳过次版本号。
	kind := ""
	end := int(min(size, uint32(len(header)), 512))
	for offset := 8; offset+4 <= end; offset += 4 {
		if offset == 12 {
			continue
		}
		switch string(header[offset : offset+4]) {
		case "avif", "avis":
			return "image/avif"
		case "heic", "heix", "hevc", "hevx", "heim", "heis", "hevm", "hevs", "mif1", "msf1":
			kind = "image/heif"
		}
	}
	return kind
}

// sniffImagePreview 只读取已授权原件开头的格式签名，不移动文件读取位置。
func sniffImagePreview(file *os.File) (string, error) {
	var header [512]byte
	n, err := file.ReadAt(header[:], 0)
	if err != nil && err != io.EOF {
		return "", err
	}
	return imagePreviewMIME(header[:n]), nil
}

// serveRasterPreview 用检测到的栅格类型流式返回原件，不使用上传文件的后缀。
func serveRasterPreview(w http.ResponseWriter, r *http.Request, kind string, file *os.File, info os.FileInfo) {
	w.Header().Set("Content-Type", kind)
	http.ServeContent(w, r, info.Name(), info.ModTime(), file)
}

// serveImagePreview 使用已授权并打开的原件。普通图片直接流式返回，HEIF 单独生成兼容预览。
func (a *App) serveImagePreview(w http.ResponseWriter, r *http.Request, item Item, file *os.File, info os.FileInfo) {
	kind, err := sniffImagePreview(file)
	if err != nil {
		a.logger.Warn("图片预览无法读取文件头", "item_id", item.ID)
		fail(w, http.StatusInternalServerError, "图片读取失败，请检查存储后重试")
		return
	}
	switch kind {
	case "":
		a.logger.Warn("图片预览未识别到受支持的栅格格式", "item_id", item.ID)
		fail(w, http.StatusUnsupportedMediaType, "原文件损坏或使用了暂不支持的图片格式")
	case "image/heif":
		a.serveHEIFPreview(w, r, item, file, info)
	default:
		serveRasterPreview(w, r, kind, file, info)
	}
}

// serveHEIFPreview 对共享解码器短时等待，解码完成即释放名额再发送大图。
func (a *App) serveHEIFPreview(w http.ResponseWriter, r *http.Request, item Item, file *os.File, info os.FileInfo) {
	if info.Size() > maxPageBytes {
		fail(w, http.StatusRequestEntityTooLarge, "HEIF 预览最多处理 32 MiB，请尝试下载原文件")
		return
	}
	data, err := a.renderHEIFReader(r.Context(), item, file, info)
	if r.Context().Err() != nil {
		return
	}
	if err != nil {
		fail(w, err.status, err.text)
		return
	}
	w.Header().Set("Content-Type", "image/jpeg")
	http.ServeContent(w, r, "preview.jpg", time.Time{}, bytes.NewReader(data))
}

// renderHEIFReader 只在解码阶段占用共享名额，超时不启动转换进程。
func (a *App) renderHEIFReader(ctx context.Context, item Item, file *os.File, info os.FileInfo) ([]byte, *heifPreviewError) {
	if err := acquireHEIFSlot(ctx); err != nil {
		return nil, &heifPreviewError{http.StatusServiceUnavailable, "正在生成其他图片的预览，请稍后重试"}
	}
	defer func() { <-heifPreviewSlot }()
	return a.renderHEIF(ctx, item, file, info, 2560, 12<<20)
}

// acquireHEIFSlot 短时等待名额，取消或超时后不消耗解码资源。
func acquireHEIFSlot(ctx context.Context) error {
	wait, cancel := context.WithTimeout(ctx, heifWaitLimit)
	defer cancel()
	select {
	case heifPreviewSlot <- struct{}{}:
	case <-wait.Done():
		return wait.Err()
	}
	if err := wait.Err(); err != nil {
		<-heifPreviewSlot
		return err
	}
	return nil
}

// matchesCoverSource 确认已打开原件仍对应索引中的缓存键。
func matchesCoverSource(item Item, info os.FileInfo) bool {
	return info.Size() == item.Size && info.ModTime().UnixNano() == item.ModTime
}

// heifCover 生成小图；同版本成功缓存可供多个请求和后台任务复用。
func (a *App) heifCover(ctx context.Context, item Item, file *os.File, info os.FileInfo) ([]byte, error) {
	if info.Size() > maxPageBytes {
		return nil, fmt.Errorf("HEIF 图片超过 32 MiB 封面处理上限")
	}
	select {
	case heifCoverQueue <- struct{}{}:
		defer func() { <-heifCoverQueue }()
	default:
		return nil, fmt.Errorf("正在生成其他图片的封面，请稍后重试")
	}
	if err := acquireHEIFSlot(ctx); err != nil {
		return nil, err
	}
	defer func() { <-heifPreviewSlot }()

	version := heifCoverVersion{a.cachePath(item), info.ModTime().UnixNano(), info.Size()}
	useCache := matchesCoverSource(item, info)
	// 另一个请求或后台任务可能在等待期间已经发布相同版本的封面。
	if useCache {
		if data := a.readCachedHEIFCover(version.cachePath); len(data) != 0 {
			return data, nil
		}
	}
	now := time.Now()
	if heifCoverFailures[version].After(now) {
		return nil, fmt.Errorf("暂时无法生成该 HEIF 图片的封面")
	}
	data, failure := a.renderHEIF(ctx, item, file, info, maxCoverSide, maxCoverBytes)
	if failure != nil {
		if ctx.Err() == nil {
			rememberHEIFCoverFailure(version, time.Now())
		}
		return nil, failure
	}
	delete(heifCoverFailures, version)
	current, err := file.Stat()
	if err != nil || current.Size() != info.Size() || !current.ModTime().Equal(info.ModTime()) {
		return nil, fmt.Errorf("图片在生成封面期间发生变化")
	}
	if !useCache {
		return data, nil
	}
	// 缓存不可写或容量不足时，仍向这次请求提供已经安全生成的图片。
	return data, a.publishCover(item, data)
}

// readCachedHEIFCover 在解码名额内有界读取刚发布的同版本缩略图。
func (a *App) readCachedHEIFCover(path string) []byte {
	file, err := os.Open(path)
	if err != nil {
		return nil
	}
	defer file.Close()
	info, err := file.Stat()
	if err != nil || !info.Mode().IsRegular() || info.Size() > maxCoverBytes {
		return nil
	}
	data, err := io.ReadAll(io.LimitReader(file, maxCoverBytes+1))
	if err != nil || len(data) > maxCoverBytes || imagePreviewMIME(data) != "image/jpeg" {
		return nil
	}
	return data
}

// rememberHEIFCoverFailure 仅保存有限数量的短时失败，避免坏图反复消耗解码资源。
func rememberHEIFCoverFailure(version heifCoverVersion, now time.Time) {
	const maxFailures = 128 // 短时封面失败记忆的最大条目数。
	for previous, until := range heifCoverFailures {
		if !until.After(now) {
			delete(heifCoverFailures, previous)
		}
	}
	if len(heifCoverFailures) >= maxFailures {
		for previous := range heifCoverFailures {
			delete(heifCoverFailures, previous)
			break
		}
	}
	heifCoverFailures[version] = now.Add(30 * time.Second)
}

// renderHEIF 在持有共享解码名额时生成有界 JPEG，只从已打开的文件句柄读取数据。
func (a *App) renderHEIF(parent context.Context, item Item, file *os.File, info os.FileInfo, maxSide int, maxBytes int) ([]byte, *heifPreviewError) {
	converter, err := validateMediaTool("/usr/bin/convert")
	if err != nil {
		a.logger.Warn("未找到 HEIF 图片预览转换工具", "item_id", item.ID)
		return nil, &heifPreviewError{http.StatusServiceUnavailable, "服务暂未提供 HEIF 预览，可尝试下载原文件"}
	}
	ctx, cancel := context.WithTimeout(parent, 15*time.Second)
	defer cancel()
	geometry := fmt.Sprintf("%dx%d>", maxSide, maxSide)
	// 固定解码器和输出格式。限制进程内存、CPU、磁盘和像素缓存，禁止从客户端传入路径或命令。
	command, err := a.mediaCommand(ctx, "image-preview-limits", "--as=1073741824", "--cpu=8:9", "--",
		converter, "-limit", "thread", "1", "-limit", "width", "12000", "-limit", "height", "12000",
		"-limit", "area", "50MP", "-limit", "memory", "384MiB", "-limit", "map", "0", "-limit", "disk", "0",
		"heic:-[0]", "-auto-orient", "-resize", geometry, "-strip", "-quality", "86", "jpeg:-")
	if err != nil {
		a.logger.Warn("无法启动受限 HEIF 图片预览进程", "item_id", item.ID)
		return nil, &heifPreviewError{http.StatusServiceUnavailable, "当前无法生成 HEIF 预览，可尝试下载原文件"}
	}
	output := &limitedBuffer{Limit: maxBytes}
	command.Stdin = io.NewSectionReader(file, 0, info.Size())
	command.Stdout = output
	command.Stderr = io.Discard
	if err = command.Run(); parent.Err() != nil {
		return nil, &heifPreviewError{http.StatusServiceUnavailable, "HEIF 图片预览转换已取消"}
	}
	if err != nil || imagePreviewMIME(output.Buffer.Bytes()) != "image/jpeg" {
		a.logger.Warn("HEIF 图片预览转换失败", "item_id", item.ID, "timed_out", ctx.Err() == context.DeadlineExceeded)
		return nil, &heifPreviewError{http.StatusUnprocessableEntity, "无法生成 HEIF 预览，图片可能损坏或超出预览处理范围"}
	}
	return output.Buffer.Bytes(), nil
}
