package app

import (
	"context"
	"net/http"
	"time"

	"nas-content-manager/internal/collectioncontract"
)

// monitorServices 读取固定服务的实际观测，不触发安装、目录探针或引擎连接写入。
func (a *App) monitorServices(ctx context.Context) []monitorService {
	now := time.Now().UTC().Format(time.RFC3339Nano)
	services := []monitorService{{ID: "nas", Name: "栖库主服务", State: "healthy", Message: "当前应用实例正在处理请求", ObservedAt: now, LastSuccessAt: now}}
	database := monitorService{ID: "sqlite", Name: "SQLite 数据库", State: "error", Message: "数据库健康检查未通过，请稍后重试", ObservedAt: now}
	databaseCtx, cancel := context.WithTimeout(ctx, monitorDatabaseTimeout)
	if a.db != nil && a.db.PingContext(databaseCtx) == nil {
		database.State, database.Message, database.LastSuccessAt = "healthy", "已通过当前数据库连接检查", time.Now().UTC().Format(time.RFC3339Nano)
	}
	cancel()
	services = append(services, database)
	status := DownloadStatus{State: "disabled"}
	if a.downloads != nil {
		status = a.downloads.connectionStatus()
	}
	services = append(services, monitorDownloadService(status, a.config.Downloads.Mode, time.Now()))
	services = append(services, a.monitorWorker(ctx))
	search := monitorService{ID: "torrent-search", Name: "BT 搜索来源", State: "disabled", Message: "未启用搜索来源", ObservedAt: time.Now().UTC().Format(time.RFC3339Nano)}
	if a.torrentSearch != nil {
		config, _ := a.torrentSearch.snapshotConfig()
		if config.Enabled && len(config.Sources) > 0 {
			search.State, search.Message = "configured", "已载入搜索来源；本页不连接站点，实际可用性以搜索结果为准"
		} else if config.Mode == "managed" || a.config.TorrentSearch.Mode == "managed" {
			search.State, search.Message = "unknown", "托管搜索尚未载入可用来源，请到能力设置查看连接配置"
		} else if config.Enabled {
			search.State, search.Message = "warning", "搜索已启用但未载入来源"
		}
	}
	return append(services, search)
}

// monitorDownloadService 对后台下载连接事实应用新鲜度门禁，不将旧成功时间改成当前时间。
func monitorDownloadService(status DownloadStatus, mode string, now time.Time) monitorService {
	service := monitorService{ID: "qbittorrent", Name: "qBittorrent 下载器", State: "disabled", Message: "未启用下载器", ObservedAt: now.UTC().Format(time.RFC3339Nano)}
	if !status.Enabled {
		if mode == "managed" {
			service.State, service.Message = "unknown", "托管下载器尚未通过应用连接验证，请到能力设置查看"
		}
		return service
	}
	if last, err := time.Parse(time.RFC3339Nano, status.LastSyncedAt); err == nil && !last.After(now) {
		service.LastSuccessAt = last.UTC().Format(time.RFC3339Nano)
	}
	switch status.State {
	case "ready":
		last, err := time.Parse(time.RFC3339Nano, service.LastSuccessAt)
		if err != nil || now.Sub(last) > monitorDownloadFreshness {
			service.State, service.Message = "warning", "上次成功同步已过期或时间未知，请等待后台重新确认连接"
		} else {
			service.State, service.Message = "healthy", "最近后台同步已通过；最后成功时间为实际连接观测时间"
		}
	case "connecting":
		service.State, service.Message = "unknown", "后台正在建立下载器连接"
	case "auth_failed":
		service.State, service.Message = "error", "下载器认证失败，请检查能力设置中的连接凭据"
	case "incompatible":
		service.State, service.Message = "error", "下载器版本或协议不兼容"
	case "offline":
		service.State, service.Message = "error", "后台无法连接下载器，保留最后成功时间供排查"
	default:
		service.State, service.Message = "unknown", "下载器状态尚未确认，请等待后台同步"
	}
	return service
}

// monitorWorker 仅认证读取执行端能力清单，不写入探针、不更新设置缓存。
func (a *App) monitorWorker(ctx context.Context) monitorService {
	service := monitorService{ID: "collection-worker", Name: "资源采集执行端", State: "disabled", Message: "未配置采集执行端；本地媒体浏览不受影响", ObservedAt: time.Now().UTC().Format(time.RFC3339Nano)}
	if a.config.Collection.WorkerURL == "" {
		if a.config.Collection.UnavailableReason != "" {
			service.State, service.Message = "error", "采集执行端当前不可用，请到能力设置检查运行条件"
		}
		return service
	}
	if a.collections == nil || a.collections.client == nil {
		service.State, service.Message = "unknown", "采集执行端连接尚未初始化"
		return service
	}
	workerCtx, cancel := context.WithTimeout(ctx, monitorWorkerTimeout)
	defer cancel()
	var caps collectioncontract.Capabilities
	if _, err := a.collectionWorkerCall(workerCtx, http.MethodGet, "/v1/capabilities", nil, &caps); err != nil {
		service.State, service.Message = "error", "采集执行端无法访问、认证失败或响应无效，请检查运行状态"
		return service
	}
	if !validMonitorWorkerCapabilities(caps) {
		service.State, service.Message = "error", "采集执行端协议或能力清单不兼容"
		return service
	}
	service.State, service.Message = "healthy", "已通过认证接口与协议检查；不代表所有采集来源或目录映射均可用"
	service.ObservedAt = time.Now().UTC().Format(time.RFC3339Nano)
	service.LastSuccessAt = service.ObservedAt
	return service
}

// validMonitorWorkerCapabilities 核验有界协议字段，只检查数据而不激活执行端设置。
func validMonitorWorkerCapabilities(caps collectioncontract.Capabilities) bool {
	if caps.Version != collectioncontract.Version || len(caps.InstanceID) == 0 || len(caps.InstanceID) > 128 || len(caps.Capabilities) > 8 || len(caps.Sources) > 64 || caps.MaxBytes < 1 || caps.MaxFiles < 1 || caps.JMComicMaxPages < 0 || caps.JMComicMaxPages > 100000 {
		return false
	}
	return len(caps.DownloadLimits) == 0 || len(caps.SettingsRevision) > 0 && len(caps.SettingsRevision) <= 128 && collectioncontract.ValidateDownloadLimits(caps.DownloadLimits) == nil
}
