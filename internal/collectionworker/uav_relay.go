package collectionworker

import (
	"context"
	"crypto/rand"
	"errors"
	"io"
	"net/http"
	"net/url"
	"path"
	"regexp"
	"strconv"
	"strings"
	"sync/atomic"
	"time"
)

// uavRelayResource 只将一次已解析的固定HLS资源映射到不可猜测路径。
type uavRelayResource struct {
	URL             string            // 原始资源地址，不暴露给下载进程。
	Site            string            // 已校验的固定站点，仅用于受信传输策略。
	Headers         map[string]string // 固定Referer和Origin，不包含CDN访问值。
	CDN             *uavCDN           // 原始CDN作用域，仅在每跳匹配后注入。
	Context         context.Context   // 所属操作生命周期，取消立即撤销网络访问。
	RequestLimit    time.Duration     // 当前执行快照中的单个资源请求总时限，防止慢速正文无限续命。
	MaxBytes        int64             // 单响应上限，实际暂存另有总预算监测。
	Key             bool              // 普通AES-128密钥必须完整且恰为16字节。
	PolicyDenied    *atomic.Bool      // 本次任务是否遇到代理网络策略拒绝。
	RequestTimedOut *atomic.Bool      // 本次清单是否有资源请求达到固定的总时限。
}

// uavJableMediaAgent 是 Jable 媒体中继的固定浏览器标识，不使用管理员保存的 User-Agent。
const uavJableMediaAgent = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"

// uavManifestURI 仅识别受上游m3u8解析验证过的双引号URI属性。
var uavManifestURI = regexp.MustCompile(`URI="([^"\r\n]*)"`)

// uavRequestRange 和 uavResponseRange 校验明确的单字节区间，不允许后缀或多区间语义。
var uavRequestRange = regexp.MustCompile(`^bytes=([0-9]+)-([0-9]+)$`)
var uavResponseRange = regexp.MustCompile(`^bytes ([0-9]+)-([0-9]+)/([0-9]+)$`)

// uavResumeRange 只允许从明确偏移读到资源末尾，兼容下载器同次分片断流重试。
var uavResumeRange = regexp.MustCompile(`^bytes=([0-9]+)-$`)

// parseUAVRange 在访问上游前限制唯一明确的起止位置及长度预算。
func parseUAVRange(value string, maxBytes int64) (int64, int64, error) {
	parts := uavRequestRange.FindStringSubmatch(value)
	if len(parts) != 3 {
		return 0, 0, errors.New("视频资源字节范围无效")
	}
	start, startErr := strconv.ParseInt(parts[1], 10, 64)
	end, endErr := strconv.ParseInt(parts[2], 10, 64)
	if startErr != nil || endErr != nil || start > end || maxBytes < 1 || end-start >= maxBytes {
		return 0, 0, errors.New("视频资源字节范围超限")
	}
	return start, end, nil
}

// validUAVRangeResponse 拒绝CDN忽略范围或返回错段，不能由下载器自行猜测完整性。
func validUAVRangeResponse(response *http.Response, start int64, end int64) bool {
	parts := uavResponseRange.FindStringSubmatch(response.Header.Get("Content-Range"))
	if response.StatusCode != http.StatusPartialContent || len(parts) != 4 || response.ContentLength >= 0 && response.ContentLength != end-start+1 {
		return false
	}
	actualStart, startErr := strconv.ParseInt(parts[1], 10, 64)
	actualEnd, endErr := strconv.ParseInt(parts[2], 10, 64)
	total, totalErr := strconv.ParseInt(parts[3], 10, 64)
	return startErr == nil && endErr == nil && totalErr == nil && actualStart == start && actualEnd == end && total > end
}

// parseUAVResumeRange 在发起请求前限制开放范围起点，不允许负数、后缀或预算外续传。
func parseUAVResumeRange(value string, maxBytes int64) (int64, error) {
	parts := uavResumeRange.FindStringSubmatch(value)
	if len(parts) != 2 {
		return 0, errors.New("视频分片续传范围无效")
	}
	start, err := strconv.ParseInt(parts[1], 10, 64)
	if err != nil || maxBytes < 1 || start >= maxBytes {
		return 0, errors.New("视频分片续传范围超限")
	}
	return start, nil
}

// uavResumeResponseEnd 只承认起点匹配、覆盖到真实末尾且总长未超预算的206续传。
func uavResumeResponseEnd(response *http.Response, start int64, maxBytes int64) (int64, bool) {
	parts := uavResponseRange.FindStringSubmatch(response.Header.Get("Content-Range"))
	if response.StatusCode != http.StatusPartialContent || len(parts) != 4 {
		return 0, false
	}
	actualStart, startErr := strconv.ParseInt(parts[1], 10, 64)
	end, endErr := strconv.ParseInt(parts[2], 10, 64)
	total, totalErr := strconv.ParseInt(parts[3], 10, 64)
	if startErr != nil || endErr != nil || totalErr != nil || actualStart != start || end < start || total <= end || end != total-1 || total > maxBytes {
		return 0, false
	}
	return end, response.ContentLength < 0 || response.ContentLength == end-start+1
}

// validUAVCDN 独立限制短期访问元数据，不允许注入额外头或跨源扩展。
func validUAVCDN(cdn uavCDN) bool {
	return validUAVCDNForNetwork(cdn, false)
}

// validUAVCDNForNetwork 独立限制授权网络下的CDN源语法，短期访问值和资源作用域保持不变。
func validUAVCDNForNetwork(cdn uavCDN, allowPrivate bool) bool {
	u, err := url.Parse(cdn.Origin)
	if err != nil || !validUAVURLForNetwork(cdn.Origin, allowPrivate) || u.Scheme != "https" || (u.Path != "" && u.Path != "/") || u.RawQuery != "" || len(cdn.Auth) < 1 || len(cdn.Auth) > 2048 || len(cdn.App) < 1 || len(cdn.App) > 64 {
		return false
	}
	for _, ch := range cdn.Auth + cdn.App {
		if ch <= 32 || ch >= 127 {
			return false
		}
	}
	return true
}

// uavSameOrigin 按HTTPS域名和有效端口比较，不按字符串前缀授予权限。
func uavSameOrigin(left *url.URL, right *url.URL) bool {
	leftPort, rightPort := left.Port(), right.Port()
	if leftPort == "" {
		leftPort = "443"
	}
	if rightPort == "" {
		rightPort = "443"
	}
	return left.Scheme == "https" && right.Scheme == "https" && strings.EqualFold(left.Hostname(), right.Hostname()) && leftPort == rightPort
}

// uavMediaHeaders 每一跳重新计算访问头，跨源和不允许扩展名绝不携带CDN秘密。
func uavMediaHeaders(resource uavRelayResource, target *url.URL) http.Header {
	headers := http.Header{}
	for key, value := range resource.Headers {
		headers.Set(key, value)
	}
	headers.Set("User-Agent", "NAS-Collection-UAV/1")
	if resource.Site == "jable" {
		// 清单可用后，分片和密钥仍经同一公网校验，并用固定兼容标识访问 Jable CDN。
		headers.Set("User-Agent", uavJableMediaAgent)
	}
	if resource.CDN == nil {
		return headers
	}
	origin, err := url.Parse(resource.CDN.Origin)
	if err != nil || !uavSameOrigin(origin, target) {
		return headers
	}
	ext := strings.ToLower(path.Ext(target.Path))
	if ext == ".m3u8" && resource.CDN.Manifest || (ext == ".ts" || ext == ".m4s" || ext == ".key") && resource.CDN.Other {
		headers.Set("x-cdn-auth", resource.CDN.Auth)
		headers.Set("x-cdn-app", resource.CDN.App)
	}
	return headers
}

// registerUAVMedia 把有限清单内的资源改写为操作级虚拟地址，不向yt-dlp提供CDN秘密。
func (p *publicProxy) registerUAVMedia(ctx context.Context, media uavMedia, maxBytes int64) (uavMedia, func(), error) {
	noop := func() {}
	base, err := url.Parse(media.MediaURL)
	if err != nil || base.Scheme != "https" || media.Manifest == "" || maxBytes < 1 {
		return media, noop, errors.New("视频媒体中继输入无效")
	}
	scope := "/" + rand.Text() + "/"
	routes := map[string]uavRelayResource{}
	policyDenied := &atomic.Bool{}
	requestTimedOut := &atomic.Bool{}
	seen := map[string]string{}
	var rewriteErr error
	// 资源白名单只从固定桥接验证后的清单生成，调用方不能借中继任意拼接URL。
	rewrite := func(raw string, key bool) string {
		if rewriteErr != nil {
			return ""
		}
		target, parseErr := url.Parse(raw)
		if parseErr != nil {
			rewriteErr = errors.New("视频清单资源地址无效")
			return ""
		}
		target = base.ResolveReference(target)
		if target.Scheme != "https" || !validUAVURLForNetwork(target.String(), p.allowPrivate) {
			rewriteErr = errors.New("视频清单资源协议无效")
			return ""
		}
		if existing, ok := seen[target.String()]; ok {
			if key {
				resourcePath := strings.TrimPrefix(existing, "http://uav-media.invalid")
				resource := routes[resourcePath]
				resource.Key = true
				routes[resourcePath] = resource
			}
			return existing
		}
		if int64(len(routes)) >= downloadContextLimits(ctx).Value("uavResources") {
			rewriteErr = errors.New("视频清单资源数量超限")
			return ""
		}
		resourcePath := scope + strconv.Itoa(len(routes))
		routes[resourcePath] = uavRelayResource{URL: target.String(), Site: media.Site, Headers: media.Headers, CDN: media.CDN, Context: ctx, RequestLimit: runtimeDuration(downloadContextLimits(ctx), "uavSocketSeconds"), MaxBytes: maxBytes, Key: key, PolicyDenied: policyDenied, RequestTimedOut: requestTimedOut}
		relayURL := "http://uav-media.invalid" + resourcePath
		seen[target.String()] = relayURL
		return relayURL
	}
	lines := strings.Split(strings.ReplaceAll(media.Manifest, "\r\n", "\n"), "\n")
	for index, line := range lines {
		trimmed := strings.TrimSpace(line)
		if trimmed == "" {
			continue
		}
		if strings.HasPrefix(trimmed, "#") {
			key := strings.HasPrefix(trimmed, "#EXT-X-KEY:") && strings.Contains(trimmed, "METHOD=AES-128")
			lines[index] = uavManifestURI.ReplaceAllStringFunc(line, func(match string) string {
				parts := uavManifestURI.FindStringSubmatch(match)
				return `URI="` + rewrite(parts[1], key) + `"`
			})
		} else {
			lines[index] = rewrite(trimmed, false)
		}
	}
	if rewriteErr != nil {
		return media, noop, rewriteErr
	}
	if len(routes) == 0 {
		return media, noop, errors.New("视频清单缺少媒体资源")
	}
	p.mu.Lock()
	defer p.mu.Unlock()
	if p.closed || ctx.Err() != nil {
		return media, noop, errors.New("视频媒体操作已结束")
	}
	if p.uavRoutes == nil {
		p.uavRoutes = map[string]uavRelayResource{}
	}
	for key, value := range routes {
		p.uavRoutes[key] = value
	}
	cleanup := func() {
		p.mu.Lock()
		defer p.mu.Unlock()
		for key := range routes {
			delete(p.uavRoutes, key)
		}
	}
	media.requestTimedOut = requestTimedOut
	media.policyDenied = policyDenied
	media.Manifest = strings.Join(lines, "\n")
	media.MediaURL = "http://uav-media.invalid" + scope + "manifest.m3u8"
	media.Headers = map[string]string{}
	media.CDN = nil
	return media, cleanup, nil
}

// serveUAVMedia 用标准HTTPS传输逐跳获取已登记资源，CONNECT隧道不参与注入。
func (p *publicProxy) serveUAVMedia(w http.ResponseWriter, r *http.Request) {
	if (r.Method != "GET" && r.Method != "HEAD") || r.URL.RawQuery != "" || r.ContentLength > 0 {
		http.Error(w, "media rejected", http.StatusForbidden)
		return
	}
	p.mu.Lock()
	resource, ok := p.uavRoutes[r.URL.Path]
	p.mu.Unlock()
	if !ok || resource.Context.Err() != nil {
		http.Error(w, "media unavailable", http.StatusNotFound)
		return
	}
	requestRange := r.Header.Get("Range")
	var rangeStart, rangeEnd int64
	resumeRange := false
	if requestRange != "" {
		var rangeErr error
		rangeStart, rangeEnd, rangeErr = parseUAVRange(requestRange, resource.MaxBytes)
		if rangeErr != nil && !resource.Key {
			// 原生下载器即使首次使用--no-continue，单片内部重试仍会发送bytes=n-。
			// 密钥必须完整获取，开放范围只用于普通媒体资源。
			rangeStart, rangeErr = parseUAVResumeRange(requestRange, resource.MaxBytes)
			resumeRange = rangeErr == nil
		}
		if rangeErr != nil {
			http.Error(w, "range rejected", http.StatusBadRequest)
			return
		}
	}
	ctx, cancel := context.WithTimeout(r.Context(), resource.RequestLimit)
	stop := context.AfterFunc(resource.Context, cancel)
	responseFinished := false
	defer func() {
		if !responseFinished && ctx.Err() == context.DeadlineExceeded && resource.RequestTimedOut != nil {
			resource.RequestTimedOut.Store(true)
		}
		stop()
		cancel()
	}()
	target, err := url.Parse(resource.URL)
	if err != nil {
		http.Error(w, "media rejected", http.StatusForbidden)
		return
	}
	for redirect := 0; redirect < 6; redirect++ {
		if target.Scheme != "https" || !validUAVURLForNetwork(target.String(), p.allowPrivate) {
			resource.PolicyDenied.Store(true)
			http.Error(w, "media rejected", http.StatusForbidden)
			return
		}
		request, createErr := http.NewRequestWithContext(ctx, r.Method, target.String(), nil)
		if createErr != nil {
			http.Error(w, "media rejected", http.StatusForbidden)
			return
		}
		request.Header = uavMediaHeaders(resource, target)
		if requestRange != "" {
			request.Header.Set("Range", requestRange)
		}
		response, transportErr := p.runtime.Load().transport.RoundTrip(request)
		if transportErr != nil {
			if errors.Is(transportErr, errNetworkPolicyDenied) {
				resource.PolicyDenied.Store(true)
			}
			http.Error(w, "media unavailable", http.StatusBadGateway)
			return
		}
		if response.StatusCode == 301 || response.StatusCode == 302 || response.StatusCode == 303 || response.StatusCode == 307 || response.StatusCode == 308 {
			location := response.Header.Get("Location")
			response.Body.Close()
			if location == "" {
				http.Error(w, "media unavailable", http.StatusBadGateway)
				return
			}
			next, parseErr := target.Parse(location)
			if parseErr != nil {
				http.Error(w, "media rejected", http.StatusForbidden)
				return
			}
			target = next
			continue
		}
		defer response.Body.Close()
		if response.StatusCode != 200 && response.StatusCode != 206 {
			http.Error(w, "media unavailable", http.StatusBadGateway)
			return
		}
		validRange := requestRange == "" && response.StatusCode == http.StatusOK
		if resumeRange {
			if response.StatusCode == http.StatusPartialContent {
				rangeEnd, validRange = uavResumeResponseEnd(response, rangeStart, resource.MaxBytes)
			} else {
				// 200明确表示服务器完整重发，下载器会清空本片部分文件后重写，不能伪装为206。
				validRange = response.StatusCode == http.StatusOK && response.Header.Get("Content-Range") == ""
			}
		} else if requestRange != "" {
			validRange = validUAVRangeResponse(response, rangeStart, rangeEnd)
		}
		if !validRange {
			http.Error(w, "media range rejected", http.StatusBadGateway)
			return
		}
		if response.ContentLength > resource.MaxBytes {
			http.Error(w, "media too large", http.StatusRequestEntityTooLarge)
			return
		}
		if resource.Key {
			// AES-128仅允许完整16字节密钥，不能让下载器接受24/32字节AES密钥。
			key, keyErr := io.ReadAll(io.LimitReader(response.Body, 17))
			if r.Method != "GET" || r.Header.Get("Range") != "" || response.StatusCode != http.StatusOK || keyErr != nil || len(key) != 16 {
				http.Error(w, "media key rejected", http.StatusBadGateway)
				return
			}
			w.Header().Set("Content-Type", "application/octet-stream")
			w.Header().Set("Content-Length", "16")
			w.WriteHeader(http.StatusOK)
			_, _ = w.Write(key)
			responseFinished = true
			return
		}
		for _, header := range []string{"Content-Type", "Content-Length", "Content-Range", "Accept-Ranges"} {
			if value := response.Header.Get(header); value != "" {
				w.Header().Set(header, value)
			}
		}
		partialResponse := requestRange != "" && response.StatusCode == http.StatusPartialContent
		if partialResponse {
			w.Header().Set("Content-Length", strconv.FormatInt(rangeEnd-rangeStart+1, 10))
		}
		w.WriteHeader(response.StatusCode)
		if r.Method != "HEAD" {
			limit := resource.MaxBytes
			if partialResponse {
				limit = rangeEnd - rangeStart + 1
				// 保留最后一字节至上游完整结束，防止下载器先满足Content-Length而忽略随后中止。
				if _, copyErr := io.CopyN(w, response.Body, limit-1); copyErr != nil {
					panic(http.ErrAbortHandler)
				}
				tail, tailErr := io.ReadAll(io.LimitReader(response.Body, 2))
				if tailErr != nil || len(tail) != 1 {
					panic(http.ErrAbortHandler)
				}
				if _, writeErr := w.Write(tail); writeErr != nil {
					panic(http.ErrAbortHandler)
				}
				responseFinished = true
				return
			}
			written, copyErr := io.Copy(w, io.LimitReader(response.Body, limit+1))
			if copyErr != nil || written > limit {
				// 响应头已发送后必须中止连接，不能把缺片或超预算正文包装为正常结束。
				panic(http.ErrAbortHandler)
			}
		}
		responseFinished = true
		return
	}
	http.Error(w, "media redirects rejected", http.StatusBadGateway)
}
