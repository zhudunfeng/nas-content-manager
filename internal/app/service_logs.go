package app

import (
	"context"
	"net/http"
	"net/url"
	"sync"
	"time"

	"nas-content-manager/internal/servicelog"
)

// serviceLogResponseBytes 为固定日志协议单来源设置一MiB实际响应上限。
const serviceLogResponseBytes int64 = 1 << 20

// serviceLogTimeout 为每个受控远端分别限制两秒总调用时间。
const serviceLogTimeout = 2 * time.Second

// logs 仅向管理员聚合固定服务日志，单一来源故障不会抹掉其他已取得记录。
func (a *App) logs(w http.ResponseWriter, r *http.Request) {
	values, err := url.ParseQuery(r.URL.RawQuery)
	if err != nil {
		fail(w, http.StatusBadRequest, "日志筛选参数编码无效")
		return
	}
	query, err := servicelog.ParseQuery(values)
	if err != nil {
		fail(w, http.StatusBadRequest, "日志筛选参数无效，请核对来源、级别、时间和数量")
		return
	}
	settings := a.currentServiceLogSettings()
	query.RequestPolicy = settings.requestPolicy()
	remoteContext := context.WithValue(r.Context(), serviceLogRPCPolicyKey{}, query.RequestPolicy)
	results := make([]servicelog.Result, 3)
	results[0] = serviceLogSourceResult("nas", "栖库主服务", "unavailable", "当前应用日志暂不可用")
	if a.serviceLogs != nil {
		results[0] = a.serviceLogs.Query(query)
	}
	results[1] = serviceLogSourceResult("collection-worker", "资源采集执行端", "disabled", "尚未配置资源采集执行端")
	results[2] = serviceLogSourceResult("engine-helper", "引擎部署助手", "disabled", "尚未启用引擎部署助手")
	var pending sync.WaitGroup
	for index, source := range []string{"collection-worker", "engine-helper"} {
		position := index + 1
		configured := a.config.Collection.WorkerURL != ""
		included := settings.IncludeCollectionWorker
		if source == "engine-helper" {
			configured = a.config.Engines.Socket != ""
			included = settings.IncludeEngineHelper
		}
		name := results[position].Sources[0].Name
		if !included {
			results[position] = serviceLogSourceResult(source, name, "disabled", "日志配置已关闭此来源的聚合")
			continue
		}
		if !configured {
			continue
		}
		results[position] = serviceLogSourceResult(source, name, "unavailable", "当前筛选未读取此来源，请选择该来源或全部来源查询")
		if query.Source != "all" && query.Source != source {
			continue
		}
		// 固定最多两个并行调用，每个独立短超时；不持有数据库事务或业务锁。
		pending.Add(1)
		go func(position int, source string, name string) {
			defer pending.Done()
			results[position] = a.remoteServiceLogs(remoteContext, query, source, name)
		}(position, source, name)
	}
	pending.Wait()
	respond(w, http.StatusOK, servicelog.Merge(query, results...))
}

// remoteServiceLogs 只调用启动配置中的受信任worker或助手，并严格校验和重新脱敏远端协议。
func (a *App) remoteServiceLogs(ctx context.Context, query servicelog.Query, source string, name string) servicelog.Result {
	ctx, cancel := context.WithTimeout(ctx, serviceLogTimeout)
	defer cancel()
	if query.RequestPolicy.SuppressPolling && query.TraceID == "" {
		// 旧版来源仍可能将轮询日志计入上限，使用现有最大预算为主服务二次筛选保留余量。
		query.Limit = servicelog.MaxQueryLimit
	}
	endpoint := "/v1/logs?" + query.Values().Encode()
	var result servicelog.Result
	var status int
	var err error
	if source == "collection-worker" {
		status, err = a.collectionWorkerCall(ctx, http.MethodGet, endpoint, nil, &result)
	} else {
		status, err = a.helperCall(ctx, http.MethodGet, endpoint, nil, &result)
	}
	if err == nil && status == http.StatusOK {
		result, err = servicelog.SanitizeResult(result, source)
		if err == nil {
			return result
		}
	}
	if status == http.StatusNotFound {
		return serviceLogSourceResult(source, name, "unsupported", "此服务版本尚未提供日志查询，请升级后重试")
	}
	a.logger.WarnContext(ctx, "服务日志来源读取未完成，已保留其他来源", "source", source)
	return serviceLogSourceResult(source, name, "unavailable", "日志来源暂不可用或响应不符合安全协议，请稍后重试")
}

// serviceLogSourceResult 为未读取或不可用的固定来源生成有界安全说明。
func serviceLogSourceResult(source string, name string, state string, message string) servicelog.Result {
	return servicelog.Result{
		Entries:     []servicelog.Entry{},
		Sources:     []servicelog.Source{{ID: source, Name: name, State: state, Message: message}},
		CollectedAt: time.Now().UTC().Format(time.RFC3339Nano),
	}
}
