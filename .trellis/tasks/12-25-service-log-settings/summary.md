# 日志聚合动态配置与轮询降噪总结

本任务在 2026-12-25 完成本地实现与回归，状态为 review。

## 实际交付

- 在「服务日志 → 日志配置」选择聚合来源、逐条调整内置轮询屏蔽、添加主服务精确路由规则。设置即时生效并在重启后恢复。界面保持原查询筛选，版本冲突或保存结果未知时先重新读取服务器事实。见 `web/src/components/ServiceLogSettings.vue`、`web/src/components/ServiceLogs.vue` 和 `internal/app/service_log_settings.go`。
- 默认跳过已识别的轮询 GET/HEAD 成功完成日志，保持请求追踪、失败完成日志和业务事件。历史查询在来源限制前优先应用同一规则，精确 Trace ID 可读取仍在留存期内的旧记录。见 `internal/servicelog/request_policy.go`、`internal/servicelog/middleware.go`、`internal/servicelog/query.go` 和 `internal/app/service_logs.go`。

## 可复用决策与约束

- 写入过滤使用真实方法、最终状态和精确匹配的 ServeMux 模板。来源选择在网络调用前完成。远端过滤指示沿用固定的已认证通道，旧来源的响应继续参与主服务的有界过滤。关闭聚合独立于远端采集和留存。
- 未认证的执行端健康探针沿用固定规则，未列入可配置目录。轮询触发的显式探针清理仍按写操作记录。旧版远端可能先以原始候选达到截断上限，主服务保留该截断状态。上述规则已写入 `.trellis/spec/backend/logging-guidelines.md`。

## 验证证据

- `npm --prefix web run build`、`go vet ./...` 和 `go test ./...` 通过。三组临时 Go 行为检查覆盖 304、HEAD、失败及写日志留存、历史过滤、并发保存、严格 JSON 和持久化回退，执行后已删除临时源码。三项服务在 Windows 和 Linux amd64/arm64 构建通过，产物在 `.runtime/bin/service-log-settings/`。Linux 首轮依赖代理请求超时，改用 Go 直连下载同一锁定依赖后复跑通过。
- `scripts/verify_service_logs.py` 在 Windows 回环的真实主服务、采集执行端和 Edge 通过 118 项，其中 82 项真实 API、22 项真实浏览器、12 项受控展示、2 项资产身份。覆盖分服务逐条配置、自定义、重启、冲突及权限。见 `.runtime/verify/service-logs-20261225T084609116147Z-3ce7b4/result.json`。
- 监控 62 项通过，证据为 `.runtime/verify/monitor-20261225T084609119924Z-d19721/result.json`。核心五媒体基线和稀疏文件 HTTP 回归 64 项通过，证据为 `.runtime/verify/baseline-20261225T084608398014Z-02c700/run-manifest.json`。

## 未完成事项

真实 NAS 部署及 Linux 私有 socket 助手运行验收待执行。跨版本远端保留原协议，旧版运行行为未在本轮真实服务矩阵单独复验。
