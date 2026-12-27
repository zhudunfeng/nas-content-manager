package servicelog

import (
	"net/http"
	"slices"
	"strconv"
	"strings"
)

const (
	PollingLogHeader   = "X-Qiku-Log-Polling" // 固定服务间恢复内置轮询访问日志的指示，不用于身份认证。
	PollingLogInclude  = "include"            // 仅此值表示本次可信远端调用需要记录内置轮询。
	requestCompleted   = "HTTP请求已完成"          // 安全访问日志使用的固定消息，同时标识历史访问记录。
	pollingHeaderLimit = 4096                 // 服务间日志指示头最大字节数，高于已知路由组合的大小。
)

// PollingRoute 公开可配置的固定来源及其内置轮询查询路由模板。
type PollingRoute struct {
	Source string `json:"source"` // 固定归属服务标识。
	Path   string `json:"path"`   // ServeMux注册的路径模板，不含HTTP方法和URL参数。
}

// RequestLogPolicy 只筛选成功完成的查询访问日志，保留业务事件与失败诊断。
type RequestLogPolicy struct {
	SuppressPolling       bool     // 是否跳过内置高频查询路由的成功访问日志。
	ExcludedRoutes        []string // 主服务额外跳过的精确只读路由模板，发布后保持不可变。
	IncludedPollingRoutes []string // 仍需记录的内置路由，使用“服务:模板”标识。
}

// defaultPollingRoutes 列出真实定时查询使用的固定模板，供记录、查询和配置界面复用。
var defaultPollingRoutes = map[string][]string{
	"nas": {
		"/healthz", "/api/jobs", "/api/libraries", "/api/monitor", "/api/logs", "/api/capabilities", "/api/content-tasks",
		"/api/downloads", "/api/downloads/status", "/api/downloads/{id}", "/api/uploads/{id}",
		"/api/automation/attention", "/api/automation/import-mappings",
		"/api/collection/capabilities", "/api/collection/settings", "/api/collection/sources",
		"/api/collection/subscriptions", "/api/collection/candidates", "/api/collection/tasks",
		"/api/collection/tasks/{id}", "/api/collection/tasks/{id}/events", "/api/collection/previews/pending/{id}",
		"/api/collection/components", "/api/collection/components/tasks/{id}",
		"/api/engines", "/api/engines/initializations/{id}",
	},
	"collection-worker": {
		"/v1/logs", "/v1/capabilities", "/v1/settings", "/v1/operations", "/v1/operations/{id}", "/v1/probe",
	},
	"engine-helper": {
		"/v1/logs", "/api/engines", "/api/engines/initializations/{id}", "/api/collection/components", "/api/collection/components/tasks/{id}",
	},
}

// PollingRoutes 返回顺序稳定的内置查询模板列表，调用者不能修改内部规则。
func PollingRoutes() []PollingRoute {
	var routes []PollingRoute
	for _, source := range []string{"nas", "collection-worker", "engine-helper"} {
		for _, path := range defaultPollingRoutes[source] {
			routes = append(routes, PollingRoute{Source: source, Path: path})
		}
	}
	return routes
}

// ValidIncludedPollingRoutes 只接受唯一且属于当前内置列表的服务路由标识。
func ValidIncludedPollingRoutes(routes []string) bool {
	if routes == nil || len(routes) > len(defaultPollingRoutes["nas"])+len(defaultPollingRoutes["collection-worker"])+len(defaultPollingRoutes["engine-helper"]) {
		return false
	}
	seen := make(map[string]bool, len(routes))
	for _, route := range routes {
		source, path, found := strings.Cut(route, ":")
		if !found || !slices.Contains(defaultPollingRoutes[source], path) || seen[route] {
			return false
		}
		seen[route] = true
	}
	return true
}

// RemotePollingDirective 编码固定远端自己的恢复记录规则，不附带其他服务或自定义模板。
func (policy RequestLogPolicy) RemotePollingDirective(source string) string {
	if !policy.SuppressPolling {
		return PollingLogInclude
	}
	if len(policy.IncludedPollingRoutes) == 0 {
		return ""
	}
	var paths []string
	for _, path := range defaultPollingRoutes[source] {
		if slices.Contains(policy.IncludedPollingRoutes, source+":"+path) {
			paths = append(paths, path)
		}
	}
	return strings.Join(paths, ",")
}

// RemoteRequestLogPolicy 在已匹配的私有接口采纳单一受信任指示；独立健康探测沿用默认规则。
func RemoteRequestLogPolicy(request *http.Request, source string) RequestLogPolicy {
	policy := RequestLogPolicy{SuppressPolling: true}
	values := request.Header.Values(PollingLogHeader)
	if request.Pattern == "GET /healthz" || len(values) != 1 || len(values[0]) > pollingHeaderLimit {
		return policy
	}
	if values[0] == PollingLogInclude {
		policy.SuppressPolling = false
		return policy
	}
	var included []string
	for path := range strings.SplitSeq(values[0], ",") {
		if !slices.Contains(defaultPollingRoutes[source], path) || len(included) == len(defaultPollingRoutes[source]) {
			return policy
		}
		included = append(included, source+":"+path)
	}
	policy.IncludedPollingRoutes = included
	return policy
}

// suppressesRequest 以实际方法、匹配模板与最终状态决定是否跳过记录。
func (policy RequestLogPolicy) suppressesRequest(source string, method string, pattern string, status int) bool {
	if method != http.MethodGet && method != http.MethodHead || !(status >= 200 && status < 300 || status == http.StatusNotModified) {
		return false
	}
	// 请求方法为HEAD时，ServeMux仍可匹配同一路由的GET模板。
	route := strings.TrimPrefix(pattern, "GET ")
	if route == pattern {
		route = strings.TrimPrefix(pattern, "HEAD ")
		if route == pattern {
			return false
		}
	}
	if source == "nas" && slices.Contains(policy.ExcludedRoutes, route) {
		return true
	}
	if !policy.SuppressPolling {
		return false
	}
	// 独立探测没有内部认证，始终采用默认记录规则，因此不放进可编辑目录。
	if source == "collection-worker" && route == "/healthz" {
		return true
	}
	return slices.Contains(defaultPollingRoutes[source], route) && !slices.Contains(policy.IncludedPollingRoutes, source+":"+route)
}

// suppressesEntry 根据既有结构化字段识别历史成功访问，写操作和同路由的业务事件仍可见。
func (policy RequestLogPolicy) suppressesEntry(entry Entry) bool {
	if entry.Level != "info" || entry.Message != requestCompleted || !policy.SuppressPolling && len(policy.ExcludedRoutes) == 0 {
		return false
	}
	status, err := strconv.Atoi(entry.Fields["status"])
	return err == nil && policy.suppressesRequest(entry.Source, entry.Fields["method"], entry.Fields["route"], status)
}
