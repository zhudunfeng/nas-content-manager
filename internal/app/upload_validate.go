package app

import (
	"archive/zip"
	"bufio"
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	"image"
	"io"
	"os"
	"path"
	"path/filepath"
	"strings"
	"time"
	"unicode/utf8"

	"golang.org/x/text/encoding/simplifiedchinese"
	"golang.org/x/text/transform"
)

// validateUploadImage 校验实际图像格式、尺寸和像素预算，不按扩展名猜正文。
func validateUploadImage(reader io.Reader, name string, maxPixels int64) error {
	// 正文最大32MiB；先检查当前像素预算再完整解码，防止仅合法图片头被发布。
	data, err := io.ReadAll(io.LimitReader(reader, maxPageBytes+1))
	if err != nil || int64(len(data)) > maxPageBytes {
		return fmt.Errorf("图片正文超过32MiB或不可读取")
	}
	config, format, err := image.DecodeConfig(bytes.NewReader(data))
	if err != nil || config.Width <= 0 || config.Height <= 0 {
		return fmt.Errorf("图片正文无效或超过%d万像素限制", maxPixels/10_000)
	}
	// 用除法比较像素乘积，避免恶意超大尺寸头部导致int64乘法溢出。
	if int64(config.Width) > maxPixels/int64(config.Height) {
		return fmt.Errorf("图片正文无效或超过%d万像素限制", maxPixels/10_000)
	}
	ext := strings.ToLower(filepath.Ext(name))
	allowed := map[string]string{".jpg": "jpeg", ".jpeg": "jpeg", ".png": "png", ".gif": "gif", ".webp": "webp"}
	if allowed[ext] != format {
		return fmt.Errorf("图片扩展名与实际格式不一致")
	}
	decoded, actual, err := image.Decode(bytes.NewReader(data))
	if err != nil || actual != format || decoded.Bounds().Dx() != config.Width || decoded.Bounds().Dy() != config.Height {
		return fmt.Errorf("图片正文无法完整解码")
	}
	return nil
}

// validateUploadText 沿用UTF-8/GB18030与十万段落预算，拒绝二进制伪装文本。
func validateUploadText(file *os.File) error {
	data, err := io.ReadAll(io.LimitReader(file, maxTextBytes+1))
	if err != nil || int64(len(data)) > maxTextBytes {
		return fmt.Errorf("TXT超过16MiB或不可读取")
	}
	if !utf8.Valid(data) {
		data, err = io.ReadAll(io.LimitReader(transform.NewReader(bytes.NewReader(data), simplifiedchinese.GB18030.NewDecoder()), maxTextBytes*2+1))
		if err != nil || int64(len(data)) > maxTextBytes*2 {
			return fmt.Errorf("TXT编码无法按GB18030解析")
		}
	}
	count := 0
	for line := range strings.Lines(string(data)) {
		if strings.ContainsRune(line, 0) || strings.ContainsRune(line, '\ufffd') {
			return fmt.Errorf("TXT包含二进制内容或无效编码")
		}
		if strings.TrimSpace(line) != "" {
			count++
			if count > 100000 {
				return fmt.Errorf("TXT超过十万段落限制")
			}
		}
	}
	if count == 0 {
		return fmt.Errorf("TXT没有可阅读正文")
	}
	return nil
}

// validateUploadCBZ 逐页实际解压并核对CRC、长度、图像格式和总量预算。
func validateUploadCBZ(ctx context.Context, file *os.File, maxPixels int64) error {
	pages, err := archivePages(file)
	if err != nil {
		return err
	}
	for _, page := range pages {
		if ctx.Err() != nil {
			return ctx.Err()
		}
		reader, e := page.Open()
		if e != nil {
			return fmt.Errorf("漫画页面无法解压")
		}
		buffer := bufio.NewReader(io.LimitReader(reader, maxPageBytes+1))
		e = validateUploadImage(buffer, page.Name, maxPixels)
		if e == nil {
			_, e = io.CopyBuffer(io.Discard, buffer, make([]byte, 64<<10))
		}
		e2 := reader.Close()
		if e != nil || e2 != nil {
			return fmt.Errorf("漫画页面正文或校验码无效")
		}
	}
	return nil
}

// validateUploadEPUB 在分配ZIP索引前预检中心目录，并验证真实解压预算和入口结构。
func validateUploadEPUB(ctx context.Context, file *os.File) error {
	info, err := file.Stat()
	if err != nil || info.Size() > 64<<20 {
		return fmt.Errorf("EPUB超过64MiB限制")
	}
	if err = preflightZIP(file, info.Size()); err != nil {
		return fmt.Errorf("EPUB中心目录不受支持或已损坏")
	}
	archive, err := zip.NewReader(file, info.Size())
	if err != nil || len(archive.File) > 5000 {
		return fmt.Errorf("EPUB条目超过5000或格式无效")
	}
	var total int64
	entries := map[string]*zip.File{}
	for _, entry := range archive.File {
		if ctx.Err() != nil {
			return ctx.Err()
		}
		name := entry.Name
		if strings.Contains(name, "\\") || strings.Contains(name, ":") || strings.HasPrefix(name, "/") || path.Clean(strings.TrimSuffix(name, "/")) != strings.TrimSuffix(name, "/") || name == ".." || strings.HasPrefix(name, "../") || entry.Flags&1 != 0 || entry.Mode()&os.ModeSymlink != 0 || entry.UncompressedSize64 > 32<<20 {
			return fmt.Errorf("EPUB含危险路径、加密或过大条目")
		}
		if _, ok := entries[name]; ok {
			return fmt.Errorf("EPUB含重复条目")
		}
		entries[name] = entry
		if entry.FileInfo().IsDir() {
			continue
		}
		total += int64(entry.UncompressedSize64)
		if total > 256<<20 {
			return fmt.Errorf("EPUB解压总量超过256MiB")
		}
		reader, e := entry.Open()
		if e != nil {
			return fmt.Errorf("EPUB条目无法打开")
		}
		n, e := io.CopyBuffer(io.Discard, io.LimitReader(reader, (32<<20)+1), make([]byte, 64<<10))
		ce := reader.Close()
		if e != nil || ce != nil || n != int64(entry.UncompressedSize64) || n > 32<<20 {
			return fmt.Errorf("EPUB条目实际长度或校验码无效")
		}
	}
	mimetype := entries["mimetype"]
	container := entries["META-INF/container.xml"]
	if mimetype == nil || container == nil {
		return fmt.Errorf("EPUB缺少mimetype或容器入口")
	}
	reader, err := mimetype.Open()
	if err != nil {
		return fmt.Errorf("EPUB类型标记不可读")
	}
	data, err := io.ReadAll(io.LimitReader(reader, 128))
	reader.Close()
	if err != nil || string(data) != "application/epub+zip" {
		return fmt.Errorf("EPUB类型标记无效")
	}
	return validateUploadEPUBPackage(ctx, entries)
}

// validateUploadVideo 以固定协议白名单、时间和输出预算核对真实视频流。
func (m *uploadManager) validateUploadVideo(ctx context.Context, name string) error {
	probeCtx, cancel := context.WithTimeout(ctx, 20*time.Second)
	defer cancel()
	command, err := m.app.mediaCommand(probeCtx, "ffprobe", "-v", "error", "-max_alloc", "67108864", "-protocol_whitelist", "file,pipe", "-format_whitelist", videoProbeFormats, "-probesize", "8388608", "-analyzeduration", "5000000", "-show_entries", "stream=codec_type:format=format_name", "-of", "json", name)
	if err != nil {
		return fmt.Errorf("视频校验需要可用的ffprobe，请配置后重试整理")
	}
	output := &limitedBuffer{Limit: 64 << 10}
	diagnostic := &limitedBuffer{Limit: 4 << 10}
	command.Stdout, command.Stderr = output, diagnostic
	if command.Run() != nil {
		return fmt.Errorf("视频正文无法在探测预算内识别，请检查文件或ffprobe")
	}
	var result struct {
		Streams []struct {
			CodecType string `json:"codec_type"` // 实际媒体流类型。
		} `json:"streams"` // 受限视频流元数据。
		Format struct {
			Name string `json:"format_name"` // 真实容器格式。
		} `json:"format"` // 有限容器元数据。
	}
	if json.Unmarshal(output.Buffer.Bytes(), &result) != nil {
		return fmt.Errorf("视频探测结果无效")
	}
	for _, stream := range result.Streams {
		if stream.CodecType == "video" {
			return nil
		}
	}
	return fmt.Errorf("文件中没有可识别的视频流")
}

// validateFile 在固定根句柄内读取合并后的正文，视频工具只接收已验证绝对路径。
func (m *uploadManager) validateFile(ctx context.Context, u Upload, f UploadFile, name string) error {
	// 整理阶段读取已持久生效的预算，图片和漫画散图共享同一限制。
	maxImagePixels := m.maxImagePixels.Load()
	file, err := m.root.Open(name)
	if err != nil {
		return fmt.Errorf("合并文件不可读")
	}
	defer file.Close()
	switch {
	case u.ContentType == "image" || u.ContentType == "comic" && isImage(f.RelativePath):
		return validateUploadImage(io.LimitReader(file, 32<<20), f.RelativePath, maxImagePixels)
	case u.ContentType == "comic":
		return validateUploadCBZ(ctx, file, maxImagePixels)
	case strings.EqualFold(filepath.Ext(f.RelativePath), ".txt"):
		return validateUploadText(file)
	case strings.EqualFold(filepath.Ext(f.RelativePath), ".epub"):
		return validateUploadEPUB(ctx, file)
	case u.ContentType == "video":
		return m.validateUploadVideo(ctx, filepath.Join(u.root, filepath.FromSlash(name)))
	}
	return fmt.Errorf("文件类型不受支持")
}
