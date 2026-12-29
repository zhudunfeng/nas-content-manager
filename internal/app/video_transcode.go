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
	"net/http"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"time"
)

// videoOutputFacts 保存已验证MP4的字节版本和播放元数据。
type videoOutputFacts struct {
	SizeBytes int64   // MP4完整字节数。
	SHA256    string  // MP4完整小写SHA-256。
	ModTime   int64   // MP4修改时间纳秒。
	Duration  float64 // MP4时长秒数。
	Width     int     // 视频画面宽度。
	Height    int     // 视频画面高度。
}

// videoProbeOutput 只接收转码验收所需的有限FFprobe字段。
type videoProbeOutput struct {
	Streams []struct {
		CodecType string `json:"codec_type"` // 媒体流类型。
		CodecName string `json:"codec_name"` // 实际编码名称。
		Width     int    `json:"width"`      // 视频宽度。
		Height    int    `json:"height"`     // 视频高度。
	} `json:"streams"` // 有界音视频流列表。
	Format struct {
		Name     string `json:"format_name"` // 实际容器格式。
		Duration string `json:"duration"`    // 秒数字符串。
	} `json:"format"` // 有限容器信息。
}

// transcodeAVI 使用固定FFmpeg参数输出H.264/AAC MP4并校验完整成品。
func (a *App) transcodeAVI(ctx context.Context, sourcePath string, temporaryPath string) (videoOutputFacts, error) {
	var facts videoOutputFacts
	if !filepath.IsAbs(sourcePath) || !filepath.IsAbs(temporaryPath) {
		return facts, fmt.Errorf("视频转码路径无效")
	}
	if _, err := os.Lstat(temporaryPath); err == nil {
		return facts, fmt.Errorf("视频转码暂存文件已存在，请先对账")
	} else if !os.IsNotExist(err) {
		return facts, fmt.Errorf("视频转码暂存目录不可读取")
	}
	command, err := a.mediaCommand(ctx, "ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-n", "-max_alloc", "67108864", "-threads", "1", "-protocol_whitelist", "file,pipe", "-format_whitelist", videoProbeFormats, "-probesize", "8388608", "-analyzeduration", "5000000", "-i", sourcePath, "-map", "0:v:0", "-map", "0:a:0?", "-sn", "-dn", "-vf", "scale=ceil(iw/2)*2:ceil(ih/2)*2", "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p", "-threads", "1", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", "-f", "mp4", temporaryPath)
	if err != nil {
		return facts, fmt.Errorf("未找到可用的FFmpeg，无法生成MP4")
	}
	command.Stdout = io.Discard
	command.Stderr = &limitedBuffer{Limit: 4 << 10}
	if err = command.Run(); err != nil {
		if ctx.Err() != nil {
			return facts, ctx.Err()
		}
		return facts, fmt.Errorf("AVI转码失败，请检查文件完整性和磁盘空间")
	}
	info, err := os.Lstat(temporaryPath)
	if err != nil || !info.Mode().IsRegular() || isSnapshotReparsePoint(info) || info.Size() < 1 {
		return facts, fmt.Errorf("MP4成品缺失或不是普通文件")
	}
	file, err := os.OpenFile(temporaryPath, os.O_RDWR, 0)
	if err != nil {
		return facts, fmt.Errorf("MP4成品不可读取")
	}
	opened, statErr := file.Stat()
	if statErr != nil || !opened.Mode().IsRegular() || !os.SameFile(info, opened) || opened.Size() != info.Size() {
		file.Close()
		return facts, fmt.Errorf("MP4成品在校验前发生变化")
	}
	if err = file.Sync(); err != nil {
		file.Close()
		return facts, fmt.Errorf("MP4成品同步失败")
	}
	digest := sha256.New()
	_, err = io.CopyBuffer(digest, file, make([]byte, 128<<10))
	closeErr := file.Close()
	if err != nil || closeErr != nil {
		return facts, fmt.Errorf("MP4成品摘要校验失败")
	}
	facts.SizeBytes = info.Size()
	facts.SHA256 = hex.EncodeToString(digest.Sum(nil))
	facts.ModTime = info.ModTime().UnixNano()
	if err = a.probeMP4(ctx, temporaryPath, &facts); err != nil {
		return videoOutputFacts{}, err
	}
	verifiedInfo, err := os.Lstat(temporaryPath)
	if err != nil || !verifiedInfo.Mode().IsRegular() || isSnapshotReparsePoint(verifiedInfo) || !os.SameFile(info, verifiedInfo) || verifiedInfo.Size() != facts.SizeBytes || verifiedInfo.ModTime().UnixNano() != facts.ModTime {
		return videoOutputFacts{}, fmt.Errorf("MP4成品校验期间发生变化")
	}
	return facts, nil
}

// probeMP4 验证成品封装、H.264视频流以及存在时的AAC音频流。
func (a *App) probeMP4(ctx context.Context, path string, facts *videoOutputFacts) error {
	probeCtx, cancel := context.WithTimeout(ctx, 20*time.Second)
	defer cancel()
	command, err := a.mediaCommand(probeCtx, "ffprobe", "-v", "error", "-max_alloc", "67108864", "-protocol_whitelist", "file,pipe", "-format_whitelist", videoProbeFormats, "-probesize", "8388608", "-analyzeduration", "5000000", "-show_entries", "stream=codec_type,codec_name,width,height:format=format_name,duration", "-of", "json", path)
	if err != nil {
		return fmt.Errorf("未找到可用的FFprobe，无法核验MP4")
	}
	output := &limitedBuffer{Limit: 64 << 10}
	command.Stdout, command.Stderr = output, &limitedBuffer{Limit: 4 << 10}
	if err = command.Run(); err != nil {
		return fmt.Errorf("MP4媒体流校验失败")
	}
	var result videoProbeOutput
	if json.Unmarshal(output.Buffer.Bytes(), &result) != nil || !strings.Contains(result.Format.Name, "mp4") {
		return fmt.Errorf("转码成品不是可识别的MP4")
	}
	hasVideo := false
	for _, stream := range result.Streams {
		switch stream.CodecType {
		case "video":
			if stream.CodecName != "h264" || stream.Width < 2 || stream.Height < 2 {
				return fmt.Errorf("MP4视频流未达到H.264兼容要求")
			}
			if !hasVideo {
				facts.Width, facts.Height = stream.Width, stream.Height
			}
			hasVideo = true
		case "audio":
			if stream.CodecName != "aac" {
				return fmt.Errorf("MP4音频流未达到AAC兼容要求")
			}
		}
	}
	if !hasVideo || len(result.Format.Duration) == 0 {
		return fmt.Errorf("MP4缺少可播放视频流或时长")
	}
	facts.Duration, err = strconv.ParseFloat(result.Format.Duration, 64)
	if err != nil || facts.Duration <= 0 {
		return fmt.Errorf("MP4时长无效")
	}
	return nil
}

// aviMP4Path 将AVI扩展名替换为统一的小写MP4扩展名。
func aviMP4Path(path string) (string, error) {
	if !strings.EqualFold(filepath.Ext(path), ".avi") {
		return "", fmt.Errorf("仅支持AVI视频转码")
	}
	output := strings.TrimSuffix(path, filepath.Ext(path)) + ".mp4"
	canonical, err := uploadPath(filepath.ToSlash(output))
	if err != nil {
		return "", fmt.Errorf("MP4目标路径无效")
	}
	return canonical, nil
}

// uploadMP4PathCollision 拒绝AVI转换后与批次中其他输入路径重名。
func uploadMP4PathCollision(files []UploadFile) error {
	paths := make(map[string]string, len(files))
	for _, file := range files {
		paths[downloadPathKey(filepath.FromSlash(file.RelativePath))] = file.RelativePath
	}
	outputs := make(map[string]string)
	for _, file := range files {
		if !strings.EqualFold(filepath.Ext(file.RelativePath), ".avi") {
			continue
		}
		output, err := aviMP4Path(file.RelativePath)
		if err != nil {
			return err
		}
		key := downloadPathKey(filepath.FromSlash(output))
		if source, exists := paths[key]; exists {
			return fmt.Errorf("AVI转换目标与上传文件冲突：%s", source)
		}
		if source, exists := outputs[key]; exists {
			return fmt.Errorf("多个AVI转换目标重名：%s", source)
		}
		outputs[key] = file.RelativePath
	}
	return nil
}

// transcodePreparedAVI 在上传会话自有暂存区生成并登记MP4，再移除AVI暂存源。
func (m *uploadManager) transcodePreparedAVI(ctx context.Context, upload Upload, file UploadFile) error {
	outputPath, err := aviMP4Path(file.RelativePath)
	if err != nil {
		return err
	}
	prepared := "staging/" + upload.ID + "/prepared/"
	sourcePath := prepared + file.RelativePath
	finalPath := prepared + outputPath
	temporaryRelative := filepath.ToSlash(filepath.Join(filepath.Dir(filepath.FromSlash(file.RelativePath)), ".qiku-transcode-"+file.ID+".pending"))
	temporaryPath := prepared + temporaryRelative
	for _, name := range []string{finalPath, temporaryPath} {
		if _, statErr := m.root.Lstat(name); statErr == nil {
			return fmt.Errorf("MP4转换目标已存在，请重试整理")
		} else if !os.IsNotExist(statErr) {
			return fmt.Errorf("MP4转换目录不可读取")
		}
	}
	if err = uploadMkdir(m.root, filepath.Dir(temporaryPath)); err != nil {
		return fmt.Errorf("无法准备MP4转换目录")
	}
	facts, err := m.app.transcodeAVI(ctx, filepath.Join(upload.root, filepath.FromSlash(sourcePath)), filepath.Join(upload.root, filepath.FromSlash(temporaryPath)))
	if err != nil {
		// FFmpeg可能已经写出不完整文件，失败整理必须先移除本任务的暂存成品。
		cleanupErr := removeOwnedTranscodeTemporary(m.root, temporaryRelative)
		if cleanupErr != nil {
			return errors.Join(err, cleanupErr)
		}
		return err
	}
	if err = m.processing(ctx, upload.ID); err != nil {
		_ = m.root.Remove(temporaryPath)
		return err
	}
	if !validUploadFileOutput(outputPath, temporaryRelative, facts.SizeBytes, facts.SHA256, facts.ModTime) {
		_ = m.root.Remove(temporaryPath)
		return fmt.Errorf("MP4发布清单无效")
	}
	_, err = m.app.db.ExecContext(ctx, `INSERT INTO upload_file_outputs(file_id,relative_path,temp_path,size_bytes,sha256,mod_time)
		SELECT ?,?,?,?,?,? WHERE EXISTS(SELECT 1 FROM uploads WHERE id=? AND state='processing')`, file.ID, outputPath, temporaryRelative, facts.SizeBytes, facts.SHA256, facts.ModTime, upload.ID)
	if err != nil {
		_ = m.root.Remove(temporaryPath)
		return fmt.Errorf("MP4发布事实保存失败")
	}
	if err = uploadMove(m.root, temporaryPath, finalPath); err != nil {
		return fmt.Errorf("MP4成品移动失败")
	}
	if err = m.root.Remove(sourcePath); err != nil {
		return fmt.Errorf("AVI暂存源清理失败，重试整理可安全恢复")
	}
	if err = syncUploadDirectory(m.root, filepath.Dir(sourcePath)); err != nil {
		return fmt.Errorf("MP4目录同步失败，重试整理可安全恢复")
	}
	m.app.logger.InfoContext(ctx, "本地上传AVI已转为MP4", "uploadId", upload.ID, "fileId", file.ID, "size", facts.SizeBytes)
	return nil
}

// enqueueVideoTranscode 用持久任务和唯一活跃索引合并同一项目的重复请求。
func (a *App) enqueueVideoTranscode(item Item) (Job, error) {
	a.mu.Lock()
	defer a.mu.Unlock()
	tx, err := a.db.BeginTx(a.ctx, nil)
	if err != nil {
		return Job{}, err
	}
	defer tx.Rollback()
	var job Job
	err = tx.QueryRowContext(a.ctx, "SELECT id,library_id,kind,status,processed,message,created_at,updated_at,coalesce(item_id,0) FROM jobs WHERE item_id=? AND kind='transcode' AND status IN ('queued','running') ORDER BY id DESC LIMIT 1", item.ID).Scan(&job.ID, &job.LibraryID, &job.Kind, &job.Status, &job.Processed, &job.Message, &job.CreatedAt, &job.UpdatedAt, &job.ItemID)
	if err == nil {
		return job, nil
	}
	if !errors.Is(err, sql.ErrNoRows) {
		return Job{}, err
	}
	created := now()
	if _, err = tx.ExecContext(a.ctx, "INSERT INTO jobs(library_id,item_id,kind,status,message,created_at,updated_at) VALUES(?,?, 'transcode','queued','等待转为MP4',?,?)", item.LibraryID, item.ID, created, created); err != nil {
		return Job{}, err
	}
	if err = tx.QueryRowContext(a.ctx, "SELECT id,library_id,kind,status,processed,message,created_at,updated_at,coalesce(item_id,0) FROM jobs WHERE id=last_insert_rowid()").Scan(&job.ID, &job.LibraryID, &job.Kind, &job.Status, &job.Processed, &job.Message, &job.CreatedAt, &job.UpdatedAt, &job.ItemID); err != nil {
		return Job{}, err
	}
	if err = tx.Commit(); err != nil {
		return Job{}, err
	}
	a.logger.Info("已有AVI已加入MP4转码队列", "itemId", item.ID, "jobId", job.ID)
	a.notifyWorkers()
	return job, nil
}

// convertAVI 为管理员提供可写媒体库内AVI的MP4转换入口。
func (a *App) convertAVI(w http.ResponseWriter, r *http.Request) {
	item, ok := a.requestItem(w, r)
	if !ok {
		return
	}
	if currentUser(r).Role != "admin" {
		fail(w, http.StatusForbidden, "此操作需要管理员权限")
		return
	}
	if item.Type != "video" || item.IsDir || !strings.EqualFold(filepath.Ext(item.RelativePath), ".avi") || item.Missing {
		fail(w, http.StatusConflict, "当前条目不是可转换的AVI视频")
		return
	}
	gate, err := a.loadDownloadGate(r.Context())
	if err != nil {
		fail(w, http.StatusServiceUnavailable, "媒体发布权限暂不可核验")
		return
	}
	if _, err = conversionPublicationOwner(item, gate); err != nil {
		fail(w, http.StatusConflict, err.Error())
		return
	}
	root, err := a.mediaSourceRoot(item, gate)
	if err != nil {
		fail(w, http.StatusConflict, err.Error())
		return
	}
	defer root.Close()
	outputPath, err := aviMP4Path(item.RelativePath)
	if err != nil {
		fail(w, http.StatusBadRequest, err.Error())
		return
	}
	if _, err = root.Lstat(filepath.FromSlash(outputPath)); err == nil {
		fail(w, http.StatusConflict, "同目录已存在MP4，请先处理重名文件")
		return
	} else if !os.IsNotExist(err) {
		fail(w, http.StatusConflict, "MP4目标目录不可读取")
		return
	}
	if err = checkWritableMediaParent(root, filepath.FromSlash(item.RelativePath)); err != nil {
		fail(w, http.StatusConflict, "当前媒体根为只读或目录权限不足，无法替换AVI")
		return
	}
	job, err := a.enqueueVideoTranscode(item)
	if err != nil {
		fail(w, http.StatusInternalServerError, "无法创建MP4转码任务")
		return
	}
	a.logger.InfoContext(r.Context(), "管理员已安排AVI转MP4", "userId", currentUser(r).ID, "itemId", item.ID, "jobId", job.ID)
	respond(w, http.StatusAccepted, map[string]any{"job": job})
}

// checkWritableMediaParent 使用受限目录句柄探测媒体根是否允许同目录发布。
func checkWritableMediaParent(root *os.Root, relative string) error {
	parent, err := root.OpenRoot(filepath.Dir(relative))
	if err != nil {
		return err
	}
	defer parent.Close()
	name := ".qiku-write-probe-" + newUploadID() + ".pending"
	file, err := parent.OpenFile(name, os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0600)
	if err != nil {
		return err
	}
	closeErr := file.Close()
	removeErr := parent.Remove(name)
	return errors.Join(closeErr, removeErr)
}

// transcodeVideoJob 将可写库内AVI原子替换成MP4并保留同一媒体条目编号。
func (a *App) transcodeVideoJob(ctx context.Context, job Job) error {
	item, err := a.indexedItemByID(ctx, job.ItemID)
	if err != nil || item.Type != "video" || item.IsDir || item.Missing {
		return fmt.Errorf("原AVI条目已移除或不可用")
	}
	if strings.EqualFold(filepath.Ext(item.RelativePath), ".mp4") {
		return a.finishExistingMP4(ctx, job, item)
	}
	if !strings.EqualFold(filepath.Ext(item.RelativePath), ".avi") {
		return fmt.Errorf("当前条目已不再是AVI")
	}
	gate, err := a.loadDownloadGate(ctx)
	if err != nil {
		return fmt.Errorf("媒体发布权限暂不可核验")
	}
	publication, err := conversionPublicationOwner(item, gate)
	if err != nil {
		return err
	}
	canonical, err := a.allowedPath(item.LibraryPath)
	if err != nil || canonical != item.LibraryPath {
		return fmt.Errorf("媒体挂载已变化或不可访问")
	}
	root, err := os.OpenRoot(canonical)
	if err != nil {
		return fmt.Errorf("媒体目录离线或无写入权限")
	}
	defer root.Close()
	source := filepath.FromSlash(item.RelativePath)
	target, err := aviMP4Path(item.RelativePath)
	if err != nil {
		return err
	}
	target = filepath.FromSlash(target)
	temporary := filepath.Join(filepath.Dir(source), ".qiku-transcode-"+strconv.FormatInt(job.ID, 10)+".pending")
	backup := filepath.Join(filepath.Dir(source), ".qiku-transcode-"+strconv.FormatInt(job.ID, 10)+".source")
	if _, err = root.Lstat(backup); err == nil {
		facts, outputPath, outputErr := a.videoTranscodeOutput(ctx, job.ID)
		if outputErr != nil || outputPath != filepath.ToSlash(target) {
			return fmt.Errorf("AVI转换恢复记录缺失，请检查媒体库状态")
		}
		return a.reconcileExistingConversion(ctx, job, item, publication, root, source, target, temporary, backup, facts)
	} else if !os.IsNotExist(err) {
		return fmt.Errorf("AVI转换恢复文件不可读取")
	}
	if err = removeOwnedTranscodeTemporary(root, temporary); err != nil {
		return err
	}
	if _, err = a.db.ExecContext(ctx, "DELETE FROM video_transcode_outputs WHERE job_id=?", job.ID); err != nil {
		return fmt.Errorf("AVI转换旧状态暂不可清理")
	}
	if err = gate.check(filepath.Join(item.LibraryPath, source), false); err != nil {
		return fmt.Errorf("AVI不再属于当前已发布媒体")
	}
	if _, err = root.Lstat(target); err == nil {
		return fmt.Errorf("同目录已存在MP4，AVI仍保留，请先处理重名文件")
	} else if !os.IsNotExist(err) {
		return fmt.Errorf("MP4目标目录不可读取")
	}
	original, originalInfo, err := openConversionSource(root, source, item)
	if err != nil {
		return err
	}
	defer original.Close()
	inputPath := filepath.Join(item.LibraryPath, source)
	temporaryPath := filepath.Join(item.LibraryPath, temporary)
	facts, err := a.transcodeAVI(ctx, inputPath, temporaryPath)
	if err != nil {
		_ = root.Remove(temporary)
		return err
	}
	if ctx.Err() != nil {
		_ = root.Remove(temporary)
		return ctx.Err()
	}
	if !a.recycleMu.TryLock() {
		_ = root.Remove(temporary)
		return fmt.Errorf("媒体库正在扫描或回收站正在处理，请稍后重试")
	}
	defer a.recycleMu.Unlock()
	currentSource, currentInfo, sourceErr := openConversionSource(root, source, item)
	if sourceErr != nil || !os.SameFile(originalInfo, currentInfo) {
		_ = root.Remove(temporary)
		if currentSource != nil {
			currentSource.Close()
		}
		return fmt.Errorf("AVI文件在转换期间发生变化，请重新扫描")
	}
	currentSource.Close()
	original.Close()
	if err = a.saveVideoTranscodeOutput(ctx, job.ID, filepath.ToSlash(target), facts); err != nil {
		_ = root.Remove(temporary)
		return err
	}
	a.mu.Lock()
	var status string
	if err = a.db.QueryRowContext(ctx, "SELECT status FROM jobs WHERE id=? AND kind='transcode'", job.ID).Scan(&status); err != nil || status != "running" || ctx.Err() != nil {
		a.mu.Unlock()
		_ = root.Remove(temporary)
		_, _ = a.db.ExecContext(a.ctx, "DELETE FROM video_transcode_outputs WHERE job_id=?", job.ID)
		return context.Canceled
	}
	finishContext := context.WithoutCancel(ctx)
	err = a.publishExistingConversion(finishContext, job, item, publication, root, source, target, temporary, backup, facts)
	a.mu.Unlock()
	return err
}

// openConversionSource 核对AVI路径、索引版本和唯一普通文件身份。
func openConversionSource(root *os.Root, relative string, item Item) (*os.File, os.FileInfo, error) {
	pathInfo, err := root.Lstat(relative)
	if err != nil || !pathInfo.Mode().IsRegular() || isSnapshotReparsePoint(pathInfo) {
		return nil, nil, fmt.Errorf("AVI原文件不可访问")
	}
	file, err := root.Open(relative)
	if err != nil {
		return nil, nil, fmt.Errorf("AVI原文件不可访问")
	}
	info, err := file.Stat()
	if err != nil || !info.Mode().IsRegular() || !os.SameFile(pathInfo, info) || info.Size() != item.Size || info.ModTime().UnixNano() != item.ModTime {
		file.Close()
		return nil, nil, fmt.Errorf("AVI文件已变化，请重新扫描后重试")
	}
	if _, err = recycleIdentity(file, true); err != nil {
		file.Close()
		return nil, nil, fmt.Errorf("AVI文件身份无法安全确认")
	}
	return file, info, nil
}

// conversionPublicationOwner 允许普通库和本地上传产物，拒绝下载或采集发布物。
func conversionPublicationOwner(item Item, gate *downloadGate) (*downloadPublication, error) {
	path := filepath.Join(item.LibraryPath, filepath.FromSlash(item.RelativePath))
	var owner *downloadPublication
	for ancestor := filepath.Dir(path); ; ancestor = filepath.Dir(ancestor) {
		if publication := gate.finals[downloadPathKey(ancestor)]; publication != nil {
			if !publication.upload {
				return nil, fmt.Errorf("下载或采集发布的AVI由原任务管理，暂不支持原地替换")
			}
			if owner == nil {
				owner = publication
			}
		}
		if filepath.Dir(ancestor) == ancestor {
			return owner, nil
		}
	}
}

// publishExistingConversion 以隐藏恢复文件协调文件移动、条目更新与上传发布事实。
func (a *App) publishExistingConversion(ctx context.Context, job Job, item Item, publication *downloadPublication, root *os.Root, source string, target string, temporary string, backup string, facts videoOutputFacts) error {
	if err := uploadMove(root, source, backup); err != nil {
		_ = root.Remove(temporary)
		return fmt.Errorf("AVI原文件暂不能进入安全替换")
	}
	if err := uploadMove(root, temporary, target); err != nil {
		_ = uploadMove(root, backup, source)
		return fmt.Errorf("MP4目标发布失败，AVI已恢复")
	}
	if err := a.updateConvertedItem(ctx, item, publication, target, facts); err != nil {
		current, readErr := a.indexedItemByID(ctx, item.ID)
		if readErr == nil && current.RelativePath == filepath.ToSlash(target) {
			if cleanupErr := root.Remove(backup); cleanupErr != nil {
				return fmt.Errorf("MP4已发布，AVI恢复文件清理待重试")
			}
			return nil
		}
		if removeErr := root.Remove(target); removeErr != nil {
			return fmt.Errorf("MP4索引更新失败，恢复文件待重试")
		}
		if restoreErr := uploadMove(root, backup, source); restoreErr != nil {
			return fmt.Errorf("MP4索引更新失败，AVI恢复待重试")
		}
		return err
	}
	if err := root.Remove(backup); err != nil {
		return fmt.Errorf("MP4已可播放，AVI恢复文件清理待重试")
	}
	if err := syncUploadDirectory(root, filepath.Dir(source)); err != nil {
		return fmt.Errorf("MP4已可播放，目录同步待重试")
	}
	a.logger.InfoContext(ctx, "媒体库AVI已原地转为MP4", "itemId", item.ID, "jobId", job.ID, "size", facts.SizeBytes)
	return nil
}

// saveVideoTranscodeOutput 为文件移动前保存可恢复的MP4完整身份。
func (a *App) saveVideoTranscodeOutput(ctx context.Context, jobID int64, outputPath string, facts videoOutputFacts) error {
	if !validUploadFileOutput(outputPath, "", facts.SizeBytes, facts.SHA256, facts.ModTime) {
		return fmt.Errorf("MP4恢复记录无效")
	}
	_, err := a.db.ExecContext(ctx, `INSERT INTO video_transcode_outputs(job_id,relative_path,size_bytes,sha256,mod_time)
		SELECT ?,?,?,?,? WHERE EXISTS(SELECT 1 FROM jobs WHERE id=? AND kind='transcode' AND status='running')`, jobID, outputPath, facts.SizeBytes, facts.SHA256, facts.ModTime, jobID)
	if err != nil {
		return fmt.Errorf("MP4恢复记录暂不可保存")
	}
	return nil
}

// videoTranscodeOutput 读取一个已有转码任务的持久成品版本。
func (a *App) videoTranscodeOutput(ctx context.Context, jobID int64) (videoOutputFacts, string, error) {
	var facts videoOutputFacts
	var path string
	err := a.db.QueryRowContext(ctx, "SELECT relative_path,size_bytes,sha256,mod_time FROM video_transcode_outputs WHERE job_id=?", jobID).Scan(&path, &facts.SizeBytes, &facts.SHA256, &facts.ModTime)
	if err == nil && !validUploadFileOutput(path, "", facts.SizeBytes, facts.SHA256, facts.ModTime) {
		err = fmt.Errorf("视频转码恢复记录无效")
	}
	return facts, path, err
}

// removeOwnedTranscodeTemporary 清理当前任务确定命名且确认是普通文件的临时输出。
func removeOwnedTranscodeTemporary(root *os.Root, path string) error {
	info, err := root.Lstat(path)
	if os.IsNotExist(err) {
		return nil
	}
	if err != nil || !info.Mode().IsRegular() || isSnapshotReparsePoint(info) {
		return fmt.Errorf("视频转码临时路径身份无法确认")
	}
	if err = root.Remove(path); err != nil {
		return fmt.Errorf("视频转码临时文件暂不可清理")
	}
	return nil
}

// updateConvertedItem 事务更新原媒体条目与本地上传发布事实，保留个人关系外键。
func (a *App) updateConvertedItem(ctx context.Context, item Item, publication *downloadPublication, target string, facts videoOutputFacts) error {
	tx, err := a.db.BeginTx(ctx, nil)
	if err != nil {
		return fmt.Errorf("MP4媒体索引暂不可保存")
	}
	defer tx.Rollback()
	result, err := tx.ExecContext(ctx, `UPDATE items SET relative_path=?,size=?,mime='video/mp4',mod_time=?,duration=?,width=?,height=?,updated_at=?,enrich_state='pending',missing=0
		WHERE id=? AND library_id=? AND relative_path=? AND size=? AND mod_time=? AND type='video' AND missing=0`, filepath.ToSlash(target), facts.SizeBytes, facts.ModTime, facts.Duration, facts.Width, facts.Height, now(), item.ID, item.LibraryID, item.RelativePath, item.Size, item.ModTime)
	if err != nil {
		return fmt.Errorf("MP4媒体索引暂不可保存")
	}
	changed, err := result.RowsAffected()
	if err != nil || changed != 1 {
		return fmt.Errorf("AVI索引在转换期间已变化")
	}
	if err = updateUploadedOutputFacts(ctx, tx, item, publication, filepath.ToSlash(target), facts); err != nil {
		return err
	}
	if _, err = tx.ExecContext(ctx, `INSERT OR IGNORE INTO jobs(library_id,item_id,kind,created_at,updated_at)
		SELECT library_id,id,'enrich',?,? FROM items WHERE id=? AND enrich_state='pending'`, now(), now(), item.ID); err != nil {
		return fmt.Errorf("MP4封面生成任务暂不可登记")
	}
	if err = tx.Commit(); err != nil {
		return fmt.Errorf("MP4媒体索引暂不可提交")
	}
	return nil
}

// updateUploadedOutputFacts 为已发布上传记录增加批次内的MP4发布路径，保留原分片清单。
func updateUploadedOutputFacts(ctx context.Context, tx *sql.Tx, item Item, publication *downloadPublication, libraryOutputPath string, facts videoOutputFacts) error {
	if publication == nil {
		return nil
	}
	input, err := filepath.Rel(publication.final, filepath.Join(item.LibraryPath, filepath.FromSlash(item.RelativePath)))
	if err != nil || !filepath.IsLocal(input) {
		return fmt.Errorf("原AVI不在对应的上传批次内")
	}
	inputPath := filepath.ToSlash(input)
	outputPath, err := aviMP4Path(inputPath)
	if err != nil || !validUploadFileOutput(outputPath, "", facts.SizeBytes, facts.SHA256, facts.ModTime) ||
		downloadPathKey(filepath.Join(item.LibraryPath, filepath.FromSlash(libraryOutputPath))) != downloadPathKey(filepath.Join(publication.final, filepath.FromSlash(outputPath))) {
		return fmt.Errorf("本地上传MP4发布路径或文件版本无效")
	}
	var fileID string
	err = tx.QueryRowContext(ctx, `SELECT f.id FROM upload_files f JOIN uploads u ON u.id=f.upload_id
		WHERE u.id=? AND u.root=? AND u.content_type='video' AND u.state='published' AND f.relative_path=? AND f.size_bytes=? AND f.mod_time=?`,
		publication.id, publication.root, inputPath, item.Size, item.ModTime).Scan(&fileID)
	if err != nil {
		return fmt.Errorf("无法核对原AVI的上传发布记录")
	}
	// 已存在的成品记录代表另一轮发布，事务失败时由调用者恢复原AVI。
	result, err := tx.ExecContext(ctx, `INSERT INTO upload_file_outputs(file_id,relative_path,temp_path,size_bytes,sha256,mod_time)
		SELECT ?,?,'',?,?,? WHERE NOT EXISTS(SELECT 1 FROM upload_files f LEFT JOIN upload_file_outputs o ON o.file_id=f.id
		WHERE f.upload_id=? AND f.id<>? AND `+videoSQLPath("coalesce(o.relative_path,f.relative_path)")+`=`+videoSQLPath("?")+`)`,
		fileID, outputPath, facts.SizeBytes, facts.SHA256, facts.ModTime, publication.id, fileID, outputPath)
	if err != nil {
		return fmt.Errorf("本地上传MP4发布事实暂不可保存")
	}
	if changed, err := result.RowsAffected(); err != nil || changed != 1 {
		return fmt.Errorf("MP4目标已被同一上传批次的其他文件占用")
	}
	return nil
}

// finishExistingMP4 清理上次已完成索引更新的AVI恢复文件。
func (a *App) finishExistingMP4(ctx context.Context, job Job, item Item) error {
	gate, err := a.loadDownloadGate(ctx)
	if err != nil {
		return fmt.Errorf("MP4发布权限暂不可核验")
	}
	root, err := a.mediaSourceRoot(item, gate)
	if err != nil {
		return err
	}
	defer root.Close()
	stem := strings.TrimSuffix(filepath.FromSlash(item.RelativePath), filepath.Ext(item.RelativePath))
	backup := filepath.Join(filepath.Dir(stem), ".qiku-transcode-"+strconv.FormatInt(job.ID, 10)+".source")
	if _, err = root.Lstat(backup); os.IsNotExist(err) {
		return nil
	} else if err != nil {
		return fmt.Errorf("AVI恢复文件不可读取")
	}
	expected, outputPath, outputErr := a.videoTranscodeOutput(ctx, job.ID)
	if outputErr != nil || outputPath != filepath.ToSlash(item.RelativePath) {
		return fmt.Errorf("MP4转码恢复记录不可读取，AVI恢复文件已保留")
	}
	actual, factsErr := a.transcodeOutputFacts(ctx, filepath.Join(item.LibraryPath, filepath.FromSlash(item.RelativePath)))
	if factsErr != nil || !sameVideoOutputFacts(actual, expected) {
		return fmt.Errorf("MP4成品与转码记录不一致，AVI恢复文件已保留")
	}
	if err = root.Remove(backup); err != nil {
		return fmt.Errorf("MP4已可播放，AVI恢复文件清理待重试")
	}
	if err = syncUploadDirectory(root, filepath.Dir(backup)); err != nil {
		return fmt.Errorf("MP4已可播放，目录同步待重试")
	}
	a.logger.InfoContext(ctx, "AVI转码恢复文件清理完成", "itemId", item.ID, "jobId", job.ID)
	return nil
}

// reconcileExistingConversion 恢复原AVI已移入隐藏恢复文件后的持久替换步骤。
func (a *App) reconcileExistingConversion(ctx context.Context, job Job, item Item, publication *downloadPublication, root *os.Root, source string, target string, temporary string, backup string, expected videoOutputFacts) error {
	if !a.recycleMu.TryLock() {
		return fmt.Errorf("媒体库正在扫描或回收站正在处理，请稍后重试")
	}
	defer a.recycleMu.Unlock()
	backupFile, err := root.Open(backup)
	if err != nil {
		return fmt.Errorf("AVI转换恢复文件不可读取")
	}
	backupInfo, err := backupFile.Stat()
	_, identityErr := recycleIdentity(backupFile, true)
	backupFile.Close()
	if err != nil || identityErr != nil || !backupInfo.Mode().IsRegular() || backupInfo.Size() != item.Size || backupInfo.ModTime().UnixNano() != item.ModTime {
		return fmt.Errorf("AVI转换恢复文件身份与原索引不一致")
	}
	if _, err = root.Lstat(source); err == nil {
		return fmt.Errorf("AVI恢复路径出现新文件，已保留原恢复文件")
	} else if !os.IsNotExist(err) {
		return fmt.Errorf("AVI原路径恢复状态不可读取")
	}
	if _, err := root.Lstat(target); os.IsNotExist(err) {
		if _, tempErr := root.Lstat(temporary); tempErr != nil {
			if restoreErr := uploadMove(root, backup, source); restoreErr == nil {
				_, _ = a.db.ExecContext(ctx, "DELETE FROM video_transcode_outputs WHERE job_id=?", job.ID)
			}
			return fmt.Errorf("MP4暂存成品丢失，AVI已恢复")
		}
		facts, factErr := a.transcodeOutputFacts(ctx, filepath.Join(item.LibraryPath, temporary))
		if factErr != nil || !sameVideoOutputFacts(facts, expected) {
			return fmt.Errorf("MP4临时成品与恢复记录不一致")
		}
		if err = uploadMove(root, temporary, target); err != nil {
			return fmt.Errorf("MP4恢复发布暂未完成")
		}
	} else if err != nil {
		return fmt.Errorf("MP4恢复目标不可读取")
	}
	file, err := root.Open(target)
	if err != nil {
		return fmt.Errorf("MP4恢复成品不可读取")
	}
	info, err := file.Stat()
	file.Close()
	if err != nil || !info.Mode().IsRegular() {
		return fmt.Errorf("MP4恢复成品身份无效")
	}
	facts, err := a.transcodeOutputFacts(ctx, filepath.Join(item.LibraryPath, target))
	if err != nil {
		return err
	}
	if !sameVideoOutputFacts(facts, expected) {
		if restoreErr := uploadMove(root, backup, source); restoreErr == nil {
			_, _ = a.db.ExecContext(ctx, "DELETE FROM video_transcode_outputs WHERE job_id=?", job.ID)
		}
		return fmt.Errorf("MP4成品与恢复记录不一致")
	}
	if _, tempErr := root.Lstat(temporary); tempErr == nil {
		temporaryFacts, factErr := a.transcodeOutputFacts(ctx, filepath.Join(item.LibraryPath, temporary))
		if factErr != nil || !sameVideoOutputFacts(temporaryFacts, expected) {
			return fmt.Errorf("MP4临时成品与恢复记录不一致")
		}
		if removeErr := root.Remove(temporary); removeErr != nil {
			return fmt.Errorf("MP4恢复临时文件清理待重试")
		}
	} else if !os.IsNotExist(tempErr) {
		return fmt.Errorf("MP4恢复临时路径不可读取")
	}
	if err = a.updateConvertedItem(ctx, item, publication, target, expected); err != nil {
		current, readErr := a.indexedItemByID(ctx, item.ID)
		if readErr != nil || current.RelativePath != filepath.ToSlash(target) {
			if removeErr := root.Remove(target); removeErr != nil {
				return fmt.Errorf("MP4索引更新失败，恢复文件待重试")
			}
			if restoreErr := uploadMove(root, backup, source); restoreErr != nil {
				return fmt.Errorf("MP4索引更新失败，AVI恢复待重试")
			}
			return err
		}
	}
	updated, err := a.indexedItemByID(ctx, item.ID)
	if err != nil {
		return fmt.Errorf("MP4条目读取暂未完成")
	}
	return a.finishExistingMP4(ctx, job, updated)
}

// sameVideoOutputFacts 比较转换输出的稳定字节身份与持久恢复记录。
func sameVideoOutputFacts(actual videoOutputFacts, expected videoOutputFacts) bool {
	return actual.SizeBytes == expected.SizeBytes && actual.SHA256 == expected.SHA256 && actual.ModTime == expected.ModTime
}

// transcodeOutputFacts 重启恢复时重新散列和探测已写出的MP4。
func (a *App) transcodeOutputFacts(ctx context.Context, path string) (videoOutputFacts, error) {
	var facts videoOutputFacts
	file, err := os.Open(path)
	if err != nil {
		return facts, fmt.Errorf("MP4恢复成品不可读取")
	}
	info, err := file.Stat()
	if err != nil || !info.Mode().IsRegular() || info.Size() < 1 {
		file.Close()
		return facts, fmt.Errorf("MP4恢复成品身份无效")
	}
	digest := sha256.New()
	_, err = io.CopyBuffer(digest, file, make([]byte, 128<<10))
	closeErr := file.Close()
	if err != nil || closeErr != nil {
		return facts, fmt.Errorf("MP4恢复摘要校验失败")
	}
	facts.SizeBytes, facts.SHA256, facts.ModTime = info.Size(), hex.EncodeToString(digest.Sum(nil)), info.ModTime().UnixNano()
	if err = a.probeMP4(ctx, path, &facts); err != nil {
		return videoOutputFacts{}, err
	}
	verified, err := os.Lstat(path)
	if err != nil || !verified.Mode().IsRegular() || isSnapshotReparsePoint(verified) || !os.SameFile(info, verified) || verified.Size() != facts.SizeBytes || verified.ModTime().UnixNano() != facts.ModTime {
		return videoOutputFacts{}, fmt.Errorf("MP4恢复成品校验期间发生变化")
	}
	return facts, nil
}
