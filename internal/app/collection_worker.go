package app

import (
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"net/url"
	"os"
	"path/filepath"
	"strings"
	"time"

	"nas-content-manager/internal/collectioncontract"
	"nas-content-manager/internal/servicelog"
)

// collectionWorkerCall 通过固定认证端点调用执行端，错误不回显凭据和工具输出。
func (a *App) collectionWorkerCall(ctx context.Context, method string, endpoint string, input any, output any) (int, error) {
	if a.config.Collection.WorkerURL == "" {
		if a.config.Collection.UnavailableReason != "" {
			return 503, collectionProblem(503, a.config.Collection.UnavailableReason)
		}
		return 503, collectionProblem(503, "尚未配置资源获取执行端")
	}
	token, err := os.ReadFile(a.config.Collection.TokenFile)
	if err != nil || len(token) > 4096 || len(bytes.TrimSpace(token)) < 24 {
		return 503, collectionProblem(503, "资源获取执行端凭据不可用")
	}
	var body io.Reader
	if input != nil {
		data, e := json.Marshal(input)
		if raw, ok := input.(json.RawMessage); ok {
			data, e = raw, nil
		}
		if e != nil {
			return 500, e
		}
		body = bytes.NewReader(data)
	}
	requestCtx, cancel := context.WithTimeout(ctx, time.Duration(a.collectionSettings().Values.Value("rpcSeconds"))*time.Second)
	defer cancel()
	request, err := http.NewRequestWithContext(requestCtx, method, a.config.Collection.WorkerURL+endpoint, body)
	if err != nil {
		return 503, collectionProblem(503, "执行端配置不可用")
	}
	request.Header.Set("Authorization", "Bearer "+strings.TrimSpace(string(token)))
	a.propagateServiceLogRequest(request, "collection-worker")
	if input != nil {
		request.Header.Set("Content-Type", "application/json")
	}
	response, err := a.collections.client.Do(request)
	if err != nil {
		return 503, collectionProblem(503, "资源获取执行端暂不可达，请保留原请求编号后重试")
	}
	defer response.Body.Close()
	responseLimit := a.collectionWorkerResponseLimit(requestCtx, endpoint)
	data, err := io.ReadAll(io.LimitReader(response.Body, responseLimit+1))
	if err != nil || int64(len(data)) > responseLimit {
		return 502, collectionProblem(502, "执行端响应超过安全限制")
	}
	if response.StatusCode < 200 || response.StatusCode >= 300 {
		if endpoint == "/v1/settings" {
			status := response.StatusCode
			if status < 400 || status > 599 {
				status = 502
			}
			return status, collectionProblem(status, collectionWorkerDiagnostic(data, "下载设置未保存，请保留原请求编号后重新读取或重试"))
		}
		if response.StatusCode == 404 {
			return 404, collectionProblem(404, "执行端未找到该操作")
		}
		if response.StatusCode == 409 {
			if method == http.MethodDelete && strings.HasPrefix(endpoint, "/v1/operations/") {
				message := collectionWorkerDiagnostic(data, "执行端尚未确认任务停止或清理范围，删除未完成，请重新读取原任务")
				return 409, collectionProblem(409, message)
			}
			return 409, collectionProblem(409, "执行端计划冲突或预览已过期，请重新预览")
		}
		if response.StatusCode == 422 {
			if preview, ok := input.(collectioncontract.PreviewRequest); ok && (preview.Kind == "uav" || preview.Kind == "jmcomic") {
				message := collectionWorkerDiagnostic(data, "执行端无法处理该资源，请检查来源、工具或网页支持情况")
				if preview.Kind == "jmcomic" {
					a.logger.WarnContext(ctx, "漫画预览被执行端拒绝", "albumId", preview.AlbumID, "reason", message)
				} else {
					a.logger.WarnContext(ctx, "UAV视频预览被执行端拒绝", "site", preview.UAVSite, "videoId", preview.VideoID, "reason", message)
				}
				return 422, collectionProblem(422, message)
			}
			return 422, collectionProblem(422, "执行端无法处理该资源，请检查来源、工具或网页支持情况")
		}
		if response.StatusCode == 502 && endpoint == "/v1/uav/search" {
			message := collectionWorkerDiagnostic(data, "视频搜索未完成，请检查站点与执行端网络")
			if search, ok := input.(collectioncontract.UAVSearchRequest); ok {
				a.logger.WarnContext(ctx, "UAV视频搜索被执行端拒绝", "site", search.Site, "page", search.Page, "reason", message)
			}
			return 502, collectionProblem(502, message)
		}
		return response.StatusCode, collectionProblem(502, "资源获取执行端拒绝操作，请检查连接、工具与限额")
	}
	if output != nil {
		if strings.SplitN(endpoint, "?", 2)[0] == "/v1/logs" {
			// 日志响应作为独立协议严格解码，不能把任意成功正文伪装为可用来源。
			result, ok := output.(*servicelog.Result)
			if !ok {
				return 502, collectionProblem(502, "执行端日志响应接收类型无效")
			}
			*result, err = servicelog.DecodeResultJSON(data, "collection-worker")
			if err != nil {
				return 502, collectionProblem(502, "执行端日志响应格式无效")
			}
		} else if json.Unmarshal(data, output) != nil {
			return 502, collectionProblem(502, "执行端响应格式无效")
		}
	}
	return response.StatusCode, nil
}

// collectionWorkerDiagnostic 只转发有界中文诊断，拒绝路径、URL、控制符和疑似凭据。
func collectionWorkerDiagnostic(data []byte, fallback string) string {
	var failure collectioncontract.Error
	if json.Unmarshal(data, &failure) != nil {
		return fallback
	}
	return collectionWorkerMessageDiagnostic(failure.Error, fallback)
}

// collectionWorkerMessageDiagnostic 对操作状态和错误响应中的执行端消息使用同一边界校验。
func collectionWorkerMessageDiagnostic(value string, fallback string) string {
	message := strings.TrimSpace(value)
	if len(message) == 0 || len(message) > 240 || strings.ContainsAny(message, "\r\n\x00/\\?#&=@.") {
		return fallback
	}
	for _, marker := range []string{"token", "cookie", "password", "authorization", "secret", "signature", "sig", "auth"} {
		if strings.Contains(strings.ToLower(message), marker) {
			return fallback
		}
	}
	hasChinese := false
	for _, character := range message {
		if character < 0x20 || (character >= 0x7f && character <= 0x9f) {
			return fallback
		}
		if character >= '\u4e00' && character <= '\u9fff' {
			hasChinese = true
		}
	}
	if !hasChinese {
		return fallback
	}
	return message
}

// collectionWorkerReady 检测真实能力及专属目录映射，不写入用户媒体。
func (a *App) collectionWorkerReady(ctx context.Context) (collectioncontract.Capabilities, error) {
	var caps collectioncontract.Capabilities
	if _, err := a.collectionWorkerCall(ctx, "GET", "/v1/capabilities", nil, &caps); err != nil {
		return caps, err
	}
	if caps.Version != collectioncontract.Version || caps.InstanceID == "" || len(caps.Capabilities) > 8 || len(caps.Sources) > 64 || caps.MaxBytes < 1 || caps.MaxFiles < 1 || caps.JMComicMaxPages < 0 || caps.JMComicMaxPages > 100000 {
		return caps, collectionProblem(503, "执行端协议或能力清单不兼容")
	}
	if len(caps.DownloadLimits) > 0 {
		if err := a.collectionCacheSettings(caps.SettingsRevision, caps.InstanceID, caps.DownloadLimits); err != nil {
			return caps, err
		}
	}
	nonce, err := newDownloadUUID()
	if err != nil {
		return caps, err
	}
	var probe collectioncontract.Probe
	if _, err = a.collectionWorkerCall(ctx, "GET", "/v1/probe?nonce="+url.QueryEscape(nonce), nil, &probe); err != nil {
		return caps, err
	}
	defer func() {
		cleanup, cancel := context.WithTimeout(context.WithoutCancel(ctx), 3*time.Second)
		defer cancel()
		_, _ = a.collectionWorkerCall(cleanup, "DELETE", "/v1/probe?nonce="+url.QueryEscape(nonce), nil, nil)
	}()
	if probe.Nonce != nonce || probe.RelativePath != "probes/"+nonce {
		return caps, collectionProblem(503, "执行端目录探针不匹配")
	}
	root, err := os.OpenRoot(a.config.Collection.ReadRoot)
	if err != nil {
		return caps, collectionProblem(503, "执行端只读数据根不可访问")
	}
	defer root.Close()
	file, err := root.Open(probe.RelativePath)
	if err != nil {
		return caps, collectionProblem(503, "执行端写入区与主服务只读映射不一致")
	}
	defer file.Close()
	data, err := io.ReadAll(io.LimitReader(file, 128))
	if err != nil || string(data) != nonce {
		return caps, collectionProblem(503, "执行端目录映射挑战失败")
	}
	if len(caps.DownloadLimits) == 0 {
		// 旧执行端没有运行设置协议，清除其他实例的缓存并保留历史默认约束。
		values := collectioncontract.DefaultDownloadLimits()
		a.collections.settings.Store(&collectionSettingsSnapshot{InstanceID: caps.InstanceID, Values: values})
	}
	return caps, nil
}

// collectionValidateFiles 通过只读映射核对精确产物，拒绝链接、越界和非媒体输出。
func (a *App) collectionValidateFiles(root string, relativeDir string, files []CollectionFile, contentType string) (int64, error) {
	return a.collectionValidateFilesWithBudget(root, relativeDir, files, contentType, a.config.Collection.MaxFiles, a.config.Collection.MaxBytes)
}

// collectionValidateTaskFiles 在发布、入库和历史复核时沿用任务保存的实际执行预算。
func (a *App) collectionValidateTaskFiles(task collectionTaskRecord, root string, relativeDir string, files []CollectionFile, contentType string) (int64, error) {
	// 发布后的管理员回收记录只影响成品复核，不能被未发布执行端清单用于绕过检查。
	a.recycleMu.RLock()
	defer a.recycleMu.RUnlock()
	if task.Ready {
		active := make([]CollectionFile, 0, len(files))
		for _, file := range files {
			if !file.Removed {
				active = append(active, file)
			}
		}
		if len(active) == 0 && len(files) > 0 {
			return 0, nil
		}
		files = active
	}
	maxFiles, maxBytes, err := a.collectionTaskBudget(task)
	if err != nil {
		return 0, err
	}
	return a.collectionValidateFilesWithBudget(root, relativeDir, files, contentType, maxFiles, maxBytes)
}

// collectionValidateFilesWithBudget 复用同一路径和版本检查，只接收已核验的固定任务预算。
func (a *App) collectionValidateFilesWithBudget(root string, relativeDir string, files []CollectionFile, contentType string, maxFiles int, maxBytes int64) (int64, error) {
	if len(files) == 0 || len(files) > maxFiles {
		return 0, fmt.Errorf("产物数量不符合任务预算")
	}
	if _, err := collectionRelative(relativeDir); err != nil {
		return 0, fmt.Errorf("产物目录无效")
	}
	handle, err := os.OpenRoot(root)
	if err != nil {
		return 0, fmt.Errorf("产物只读映射不可访问")
	}
	defer handle.Close()
	seen := map[string]bool{}
	var total int64
	for _, file := range files {
		safe, e := collectionRelative(file.Path)
		supported := matchesType(contentType, safe) || contentType == "comic" && isImage(safe)
		if contentType == "" {
			for _, kind := range []string{"video", "music", "image", "comic", "novel"} {
				supported = supported || matchesType(kind, safe)
			}
		}
		if e != nil || safe == "" || seen[downloadPathKey(safe)] || file.Size < 1 || file.ModTime < 1 || !supported {
			return 0, fmt.Errorf("产物清单包含重复、不安全或不匹配的媒体")
		}
		seen[downloadPathKey(safe)] = true
		current := filepath.Join(root, filepath.FromSlash(relativeDir), filepath.FromSlash(safe))
		for target := current; ; target = filepath.Dir(target) {
			info, statErr := os.Lstat(target)
			if statErr != nil || info.Mode()&os.ModeSymlink != 0 {
				return 0, fmt.Errorf("产物包含链接或无法访问的路径")
			}
			if target == root {
				break
			}
			if !within(root, target) {
				return 0, fmt.Errorf("产物越过只读根")
			}
		}
		opened, e := handle.Open(filepath.Join(filepath.FromSlash(relativeDir), filepath.FromSlash(safe)))
		if e != nil {
			return 0, fmt.Errorf("产物无法打开")
		}
		info, e := opened.Stat()
		_ = opened.Close()
		if e != nil || !info.Mode().IsRegular() || info.Size() != file.Size || info.ModTime().UnixNano() != file.ModTime {
			return 0, fmt.Errorf("产物版本与执行端清单不一致")
		}
		if file.Size > maxBytes-total {
			return 0, fmt.Errorf("产物超过任务字节预算")
		}
		total += file.Size
	}
	return total, nil
}

// collectionWorkerFiles 将协议清单转换为主服务不可变发布依据。
func collectionWorkerFiles(files []collectioncontract.File) []CollectionFile {
	out := make([]CollectionFile, 0, len(files))
	for _, f := range files {
		out = append(out, CollectionFile{Path: f.Path, Size: f.Size, ModTime: f.ModTime, SHA256: f.SHA256})
	}
	return out
}
