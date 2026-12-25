package app

import (
	"encoding/json"
	"errors"
	"net/http"
	"os"
	"path/filepath"
	"reflect"
	"regexp"
	"sync"
	"sync/atomic"

	"nas-content-manager/internal/servicelog"
)

const (
	serviceLogSettingsFile = "service-log-settings.json" // 数据根下固定的服务日志配置文件名。
	serviceLogInitialRev   = "initial"                   // 尚未保存配置时的初始版本。
	serviceLogRouteCount   = 32                          // 最多可保存的额外排除路由数。
	serviceLogRouteBytes   = 120                         // 单个额外排除模板最多允许的UTF-8字节数。
)

// serviceLogRoutePattern 只允许API路径中的字面段或一个完整的Go路由参数段。
var serviceLogRoutePattern = regexp.MustCompile(`^/api(?:/(?:[A-Za-z0-9_-][A-Za-z0-9_.-]*|\{[A-Za-z_][A-Za-z0-9_]*\}))+$`)

// serviceLogSettings 表示保存后立即生效的应用级聚合与访问日志规则。
type serviceLogSettings struct {
	Revision                string   `json:"revision"`                // 当前设置的乐观并发版本。
	SuppressPolling         bool     `json:"suppressPolling"`         // 是否跳过内置轮询查询的成功访问日志。
	IncludeCollectionWorker bool     `json:"includeCollectionWorker"` // 是否聚合已接入的采集执行端日志。
	IncludeEngineHelper     bool     `json:"includeEngineHelper"`     // 是否聚合已接入的引擎助手日志。
	ExcludedRoutes          []string `json:"excludedRoutes"`          // 额外跳过成功访问日志的主服务查询路由模板。
	IncludedPollingRoutes   []string `json:"includedPollingRoutes"`   // 仍需记录的内置轮询路由标识，格式为“服务:模板”。
}

// serviceLogSettingsView 附带当前版本可编辑的内置轮询路由目录。
type serviceLogSettingsView struct {
	serviceLogSettings                           // 已经生效的可编辑设置。
	PollingRoutes      []servicelog.PollingRoute `json:"pollingRoutes"` // 服务端提供的只读内置路由目录。
}

// serviceLogSettingsState 串行比较与保存版本，读取方只访问已持久化的不可变快照。
type serviceLogSettingsState struct {
	mu      sync.Mutex                         // 包住版本比较、文件发布和运行状态切换。
	current atomic.Pointer[serviceLogSettings] // 已生效的设置快照，发布后不得修改成员。
}

// serviceLogRPCPolicyKey 在单次聚合中为可信远端调用冻结内置轮询设置。
type serviceLogRPCPolicyKey struct{}

// UnmarshalJSON 对持久化文件与API写入采用相同的递归严格JSON字段规则。
func (settings *serviceLogSettings) UnmarshalJSON(data []byte) error {
	type wireSettings serviceLogSettings
	if err := strictControlJSONShape(data, reflect.TypeFor[wireSettings]()); err != nil {
		return err
	}
	return json.Unmarshal(data, (*wireSettings)(settings))
}

// defaultServiceLogSettings 在初次运行时启用内置降噪，并汇总所有已接入的固定来源。
func defaultServiceLogSettings() serviceLogSettings {
	return serviceLogSettings{
		Revision: serviceLogInitialRev, SuppressPolling: true, IncludeCollectionWorker: true, IncludeEngineHelper: true,
		ExcludedRoutes: []string{}, IncludedPollingRoutes: []string{},
	}
}

// validServiceLogSettings 校验版本和精确模板边界，不将保存的路由解释为URL或正则。
func validServiceLogSettings(settings serviceLogSettings) bool {
	if settings.Revision != serviceLogInitialRev && !validDownloadUUID(settings.Revision) || settings.ExcludedRoutes == nil || len(settings.ExcludedRoutes) > serviceLogRouteCount {
		return false
	}
	seen := make(map[string]bool, len(settings.ExcludedRoutes))
	for _, route := range settings.ExcludedRoutes {
		if len(route) > serviceLogRouteBytes || !serviceLogRoutePattern.MatchString(route) || seen[route] {
			return false
		}
		seen[route] = true
	}
	return servicelog.ValidIncludedPollingRoutes(settings.IncludedPollingRoutes)
}

// requestPolicy 共享写入与历史查询的成功访问筛选规则。
func (settings serviceLogSettings) requestPolicy() servicelog.RequestLogPolicy {
	return servicelog.RequestLogPolicy{
		SuppressPolling: settings.SuppressPolling, ExcludedRoutes: settings.ExcludedRoutes, IncludedPollingRoutes: settings.IncludedPollingRoutes,
	}
}

// view 将不可变的运行设置与当前内置轮询路由目录一起返回给配置界面。
func (settings serviceLogSettings) view() serviceLogSettingsView {
	return serviceLogSettingsView{serviceLogSettings: settings, PollingRoutes: servicelog.PollingRoutes()}
}

// loadServiceLogSettings 在开始接受请求前恢复设置；读取失败使用默认策略并保留原文件。
func (a *App) loadServiceLogSettings() {
	var settings serviceLogSettings
	if err := readEngineJSON(a.config.DataDir, serviceLogSettingsFile, &settings); err != nil || settings.Revision == serviceLogInitialRev || !validServiceLogSettings(settings) {
		if !errors.Is(err, os.ErrNotExist) {
			a.logger.Warn("服务日志配置无法读取，已使用默认规则")
		}
		settings = defaultServiceLogSettings()
	}
	a.logSettings.current.Store(&settings)
}

// currentServiceLogSettings 返回已发布快照，不在访问日志热路径持有设置锁。
func (a *App) currentServiceLogSettings() serviceLogSettings {
	if current := a.logSettings.current.Load(); current != nil {
		return *current
	}
	return defaultServiceLogSettings()
}

// serviceRequestLogPolicy 针对主服务只读本地设置，不采纳公开请求的内部日志指示头。
func (a *App) serviceRequestLogPolicy(_ *http.Request, _ string) servicelog.RequestLogPolicy {
	return a.currentServiceLogSettings().requestPolicy()
}

// propagateServiceLogRequest 向固定内部客户端传递Trace和已经生效的内置轮询设置。
func (a *App) propagateServiceLogRequest(request *http.Request, source string) {
	servicelog.Propagate(request)
	policy, frozen := request.Context().Value(serviceLogRPCPolicyKey{}).(servicelog.RequestLogPolicy)
	if !frozen {
		policy = a.currentServiceLogSettings().requestPolicy()
	}
	if directive := policy.RemotePollingDirective(source); directive != "" {
		request.Header.Set(servicelog.PollingLogHeader, directive)
	}
}

// getServiceLogSettings 向已鉴权管理员返回当前实际生效的配置。
func (a *App) getServiceLogSettings(w http.ResponseWriter, r *http.Request) {
	respond(w, http.StatusOK, a.currentServiceLogSettings().view())
}

// putServiceLogSettings 验证全量设置，持久化通过版本检查的修改后即时生效。
func (a *App) putServiceLogSettings(w http.ResponseWriter, r *http.Request) {
	var settings serviceLogSettings
	if !decodeJSON(w, r, &settings) {
		return
	}
	if !validServiceLogSettings(settings) {
		fail(w, http.StatusBadRequest, "日志配置版本或路由无效，请核对所选轮询接口、排除规则和重复项")
		return
	}
	a.logSettings.mu.Lock()
	defer a.logSettings.mu.Unlock()
	if settings.Revision != a.currentServiceLogSettings().Revision {
		fail(w, http.StatusConflict, "日志配置已变化，请重新读取后保存")
		return
	}
	if r.Context().Err() != nil {
		return
	}
	path := filepath.Join(a.config.DataDir, serviceLogSettingsFile)
	info, err := os.Lstat(path)
	if err != nil && !errors.Is(err, os.ErrNotExist) || err == nil && (!info.Mode().IsRegular() || isSnapshotReparsePoint(info)) {
		fail(w, http.StatusServiceUnavailable, "日志配置文件不可安全替换，已保留当前配置")
		return
	}
	revision, err := newDownloadUUID()
	if err != nil {
		fail(w, http.StatusServiceUnavailable, "无法生成日志配置版本，已保留当前配置")
		return
	}
	settings.Revision = revision
	published, err := publishPrivateJSON(path, settings)
	if !published {
		a.logger.WarnContext(r.Context(), "服务日志配置保存失败，已保留当前规则")
		fail(w, http.StatusServiceUnavailable, "日志配置保存失败，已保留当前配置")
		return
	}
	// 替换后的磁盘内容已是当前事实，目录同步异常只记录，避免运行配置与文件不一致。
	a.logSettings.current.Store(&settings)
	if err != nil {
		a.logger.WarnContext(r.Context(), "服务日志配置已替换，目录同步暂未确认")
	}
	a.logger.InfoContext(r.Context(), "服务日志配置已保存并生效", "revision", revision, "count", len(settings.ExcludedRoutes)+len(settings.IncludedPollingRoutes), "userId", currentUser(r).ID)
	respond(w, http.StatusOK, settings.view())
}
