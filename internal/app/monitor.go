package app

import (
	"context"
	"net/http"
	"runtime"
	"time"
)

// monitor 返回只读管理员监控快照，沿用统一会话与账号绑定验证。
func (a *App) monitor(w http.ResponseWriter, r *http.Request) {
	snapshot, err := a.monitorSnapshot(r.Context())
	if err != nil {
		if r.Context().Err() == nil {
			fail(w, http.StatusServiceUnavailable, "监控采集暂未完成，请稍后重试")
		}
		return
	}
	respond(w, http.StatusOK, snapshot)
}

// monitorSnapshot 合并并发读取与短周期刷新，不为请求额外创建后台采样协程。
func (a *App) monitorSnapshot(ctx context.Context) (*monitorSnapshot, error) {
	m := &a.monitorState
	m.gateOnce.Do(func() { m.gate = make(chan struct{}, 1) })
	// 等待已有采集时允许请求取消；原生文件系统调用仍由唯一采集者同步执行。
	select {
	case m.gate <- struct{}{}:
		defer func() { <-m.gate }()
	case <-ctx.Done():
		return nil, ctx.Err()
	}
	if err := ctx.Err(); err != nil {
		return nil, err
	}
	if m.cached != nil && time.Now().Before(m.expires) {
		return m.cached, nil
	}
	warnings := []string{}
	raw, platformWarnings := readMonitorSystem()
	warnings = append(warnings, platformWarnings...)
	var memory runtime.MemStats
	runtime.ReadMemStats(&memory)
	system := monitorSystem{
		OS: runtime.GOOS, Arch: runtime.GOARCH, LogicalCPUs: runtime.NumCPU(),
		CPUPercent: monitorCPUPercent(m.cpu, raw.CPU), ProcessHeapBytes: memory.HeapAlloc,
		Goroutines: runtime.NumGoroutine(),
		Scope:      "系统指标来自当前运行环境的系统接口；容器中可能反映宿主或命名空间数据，不代表容器配额或物理 NAS 全貌。进程堆仅为 Go 已分配堆，不是进程总内存。",
	}
	if raw.CPU.Valid {
		m.cpu = raw.CPU
	}
	if raw.MemoryValid && raw.MemoryAvailable <= raw.MemoryTotal {
		used := raw.MemoryTotal - raw.MemoryAvailable
		system.MemoryTotalBytes, system.MemoryUsedBytes, system.MemoryAvailableBytes = &raw.MemoryTotal, &used, &raw.MemoryAvailable
	}
	services := a.monitorServices(ctx)
	storage, storageWarnings := a.monitorStorage(ctx)
	warnings = append(warnings, storageWarnings...)
	if err := ctx.Err(); err != nil {
		return nil, err
	}
	now := time.Now()
	uptime := int64(0)
	startedAt := ""
	if !a.startedAt.IsZero() {
		startedAt = a.startedAt.UTC().Format(time.RFC3339Nano)
		uptime = max(0, int64(now.Sub(a.startedAt).Seconds()))
	}
	snapshot := &monitorSnapshot{
		CollectedAt: now.UTC().Format(time.RFC3339Nano), StartedAt: startedAt,
		UptimeSeconds: uptime, RefreshAfterSeconds: monitorRefreshSeconds,
		System: system, Services: services, Storage: storage, Warnings: warnings,
	}
	// 仅缓存完成的采集；读缓存保留原时间，不能把历史值包装成当前测量。
	m.cached, m.expires = snapshot, now.Add(monitorCacheTTL)
	a.logMonitorChanges(ctx, snapshot)
	return snapshot, nil
}

// monitorCPUPercent 仅对两次有效递增计数计算差分，首样和异常回退均保持未知。
func monitorCPUPercent(previous monitorCPUCount, current monitorCPUCount) *float64 {
	if !previous.Valid || !current.Valid || current.Total <= previous.Total || current.Idle < previous.Idle || current.Idle > current.Total {
		return nil
	}
	total, idle := current.Total-previous.Total, current.Idle-previous.Idle
	if idle > total {
		return nil
	}
	value := float64(total-idle) / float64(total) * 100
	return &value
}

// logMonitorChanges 只在状态首次出现或发生变化时输出安全中文日志，避免轮询刷屏。
func (a *App) logMonitorChanges(ctx context.Context, snapshot *monitorSnapshot) {
	previous := a.monitorState.previous
	if previous == nil {
		previous = make(map[string]string)
	}
	next := make(map[string]string, len(snapshot.Services)+len(snapshot.Storage))
	for _, service := range snapshot.Services {
		key := "service:" + service.ID
		next[key] = service.State
		if previous[key] != service.State && a.logger != nil {
			a.logger.InfoContext(ctx, "服务监控状态变化", "service", service.ID, "state", service.State)
		}
	}
	for _, storage := range snapshot.Storage {
		key := "storage:" + storage.ID
		next[key] = storage.State
		if previous[key] != storage.State && a.logger != nil {
			// 日志不输出路径、目录名或错误原文，管理员界面负责解释用途。
			a.logger.InfoContext(ctx, "存储监控状态变化", "kind", storage.Kind, "state", storage.State)
		}
	}
	a.monitorState.previous = next
}
