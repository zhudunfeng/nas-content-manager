package app

import (
	"bytes"
	"context"
	"encoding/binary"
	"io"
	"net/http"
	"os"
	"time"
)

// heifPreviewSlot 限制同一服务进程同时执行的 HEIF 解码数。
var heifPreviewSlot = make(chan struct{}, 1)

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

// serveImagePreview 使用已授权并打开的原件。普通图片直接流式返回，HEIF 单独生成兼容预览。
func (a *App) serveImagePreview(w http.ResponseWriter, r *http.Request, item Item, file *os.File, info os.FileInfo) {
	var header [512]byte
	n, err := file.ReadAt(header[:], 0)
	if err != nil && err != io.EOF {
		a.logger.Warn("图片预览无法读取文件头", "item_id", item.ID)
		fail(w, http.StatusInternalServerError, "图片读取失败，请检查存储后重试")
		return
	}
	kind := imagePreviewMIME(header[:n])
	switch kind {
	case "":
		a.logger.Warn("图片预览未识别到受支持的栅格格式", "item_id", item.ID)
		fail(w, http.StatusUnsupportedMediaType, "原文件损坏或使用了暂不支持的图片格式")
	case "image/heif":
		a.serveHEIFPreview(w, r, item, file, info)
	default:
		w.Header().Set("Content-Type", kind)
		http.ServeContent(w, r, info.Name(), info.ModTime(), file)
	}
}

// serveHEIFPreview 对单张图片生成有界 JPEG，解码只读取当前授权的文件句柄。
func (a *App) serveHEIFPreview(w http.ResponseWriter, r *http.Request, item Item, file *os.File, info os.FileInfo) {
	if info.Size() > maxPageBytes {
		fail(w, http.StatusRequestEntityTooLarge, "HEIF 预览最多处理 32 MiB，请尝试下载原文件")
		return
	}
	select {
	case heifPreviewSlot <- struct{}{}:
		defer func() { <-heifPreviewSlot }()
	default:
		fail(w, http.StatusServiceUnavailable, "正在生成其他图片的预览，请稍后重试")
		return
	}
	converter, err := validateMediaTool("/usr/bin/convert")
	if err != nil {
		a.logger.Warn("未找到 HEIF 图片预览转换工具", "item_id", item.ID)
		fail(w, http.StatusServiceUnavailable, "服务暂未提供 HEIF 预览，可尝试下载原文件")
		return
	}
	ctx, cancel := context.WithTimeout(r.Context(), 15*time.Second)
	defer cancel()
	// 固定解码器和输出格式。限制进程内存、CPU、磁盘和像素缓存，禁止从客户端传入路径或命令。
	command, err := a.mediaCommand(ctx, "image-preview-limits", "--as=1073741824", "--cpu=8:9", "--",
		converter, "-limit", "thread", "1", "-limit", "width", "12000", "-limit", "height", "12000",
		"-limit", "area", "50MP", "-limit", "memory", "384MiB", "-limit", "map", "0", "-limit", "disk", "0",
		"heic:-[0]", "-auto-orient", "-resize", "2560x2560>", "-strip", "-quality", "86", "jpeg:-")
	if err != nil {
		a.logger.Warn("无法启动受限 HEIF 图片预览进程", "item_id", item.ID)
		fail(w, http.StatusServiceUnavailable, "当前无法生成 HEIF 预览，可尝试下载原文件")
		return
	}
	output := &limitedBuffer{Limit: 12 << 20}
	command.Stdin = io.NewSectionReader(file, 0, info.Size())
	command.Stdout = output
	command.Stderr = io.Discard
	if err = command.Run(); r.Context().Err() != nil {
		return
	}
	if err != nil || imagePreviewMIME(output.Buffer.Bytes()) != "image/jpeg" {
		a.logger.Warn("HEIF 图片预览转换失败", "item_id", item.ID, "timed_out", ctx.Err() == context.DeadlineExceeded)
		fail(w, http.StatusUnprocessableEntity, "无法生成 HEIF 预览，图片可能损坏或超出预览处理范围")
		return
	}
	w.Header().Set("Content-Type", "image/jpeg")
	http.ServeContent(w, r, "preview.jpg", time.Time{}, bytes.NewReader(output.Buffer.Bytes()))
}
