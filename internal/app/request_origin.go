package app

import (
	"net"
	"net/http"
	"net/url"
	"strconv"
	"strings"
)

// parseHTTPOrigin 严格解析单个 HTTP(S) 来源，拒绝无法作为浏览器 Origin 的 URL 附加内容。
func parseHTTPOrigin(raw string) (*url.URL, bool) {
	if raw == "" || strings.ContainsAny(raw, ", \t\r\n") {
		return nil, false
	}
	parsed, err := url.Parse(raw)
	if err != nil || (parsed.Scheme != "http" && parsed.Scheme != "https") || parsed.Hostname() == "" || parsed.User != nil || raw != parsed.Scheme+"://"+parsed.Host {
		return nil, false
	}
	if strings.HasPrefix(parsed.Host, "[") && net.ParseIP(parsed.Hostname()) == nil {
		return nil, false
	}
	if strings.HasSuffix(parsed.Host, ":") {
		return nil, false
	}
	if port := parsed.Port(); port != "" {
		value, parseErr := strconv.Atoi(port)
		if parseErr != nil || value < 1 || value > 65535 {
			return nil, false
		}
	}
	return parsed, true
}

// sameOriginRequest 根据显式公网来源或直连 Host 校验写请求，绝不从代理头推导信任域名。
func (a *App) sameOriginRequest(r *http.Request) bool {
	for _, value := range r.Header.Values("Sec-Fetch-Site") {
		for _, site := range strings.Split(value, ",") {
			if strings.EqualFold(strings.TrimSpace(site), "cross-site") {
				return false
			}
		}
	}
	origins := r.Header.Values("Origin")
	// 没有浏览器来源头的命令行客户端保持兼容；显式空值和重复头不等于未提供。
	if len(origins) == 0 {
		return true
	}
	if len(origins) != 1 {
		return false
	}
	origin, valid := parseHTTPOrigin(origins[0])
	if !valid {
		return false
	}
	if a.config.PublicOrigin != "" {
		// 公网地址由部署者配置，代理重写 Host 不改变其唯一允许来源。
		return origins[0] == a.config.PublicOrigin
	}
	return origin.Host == r.Host
}
