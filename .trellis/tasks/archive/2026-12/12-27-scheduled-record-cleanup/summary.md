# 可配置的历史记录定时清理交付记录

状态为 `review`。2026-12-27 本地实现与隔离环境验证完成。

## 实际交付

- 管理员「设置 → 历史记录定时清理」提供三类独立的启停、按日／周执行时间和保留天数，显示下次执行与最近结果。页面处理保存冲突、会话切换及请求取消。来源 `web/src/components/maintenance/CleanupSettings.vue`、`web/src/features/maintenance/`。
- 管理接口及服务内调度受同一应用生命周期管理，实时更新配置，重启恢复配置及最近结果。来源 `internal/app/record_cleanup_settings.go`、`internal/app/record_cleanup_runtime.go`。
- 后台任务检查活跃执行器和三个业务反向引用。收集复用已有安全删除流程，保留所有已入库任务主记录。NAS 脱敏日志在内存和固定日志文件按事件时间清理。来源 `internal/app/record_cleanup_store.go`、`internal/app/collection_delete.go`、`internal/servicelog/prune.go`。

## 可复用决策与约束

- `jobs.updated_at` 的 RFC3339Nano 变长小数按日期值比较。上传扫描引用存于 `uploads.stage`，不体现在外键中。取消状态早于执行器退出，清理需共享任务锁。
- `collection_tasks` 承载发布许可和幂等身份。已入库的旧过程事件可以单独淘汰。待对账、与下载或 RSS 绑定的任务及无法确认原执行端的任务保留。失败任务成功移除后会释放旧去重身份。详见 [依赖研究](research/record-boundaries.md) 与 [执行规范](../../../../spec/backend/record-cleanup-contract.md)。
- NAS 日志按 JSONL 记录时间清理。固定当期日志的写入句柄须在 Windows 替换前关闭，并在替换后核验身份再打开。文件清理部分失败时继续报告已完成数量。

## 本地验证证据

- `go vet ./...`、`go test ./... -count=1`、NAS Windows 构建、Linux amd64 和 arm64 交叉构建及前端生产构建通过。临时 Go 测试覆盖周切换、DST 跳时和回拨、改期禁用、重复领取、取消后仍活跃的执行器，以及日志轮转、截止点、重启、继续追加、部分失败。生成的 Go 测试文件已移除。
- 实际隔离排程在同一分钟内执行全部三类清理，核对删除结果、存储引用、待对账与原执行端不明记录保留、双日志文件和重启结果。Playwright 使用真实 API 验证设置保存、显示，覆盖四种宽度及双主题。最终组合证据 `.runtime/verify/scheduled-cleanup-20261227T070459503564Z-245cee/result.json`。
- 设置页专项 12 项包含键盘、保存冲突、实际写入后响应丢失的受控场景、只读成员入口和重启恢复。证据 `.runtime/verify/cleanup-settings-browser-20261227T065918798482Z-d23e59/results.json`。
- 核心媒体基线 64 项，包含真实 FFmpeg 和 5 GiB 稀疏 Range。证据 `.runtime/verify/baseline-20261227T065051361054Z-71c522/run-manifest.json`。
- 收集基线 38 项，包含真实执行端、受控来源与手动删除回归。证据 `.runtime/verify/baseline-20261227T065536197252Z-03ac64/run-manifest.json`。
- 服务日志基线 119 项，包含真实应用和执行端、聚合与浏览器。证据 `.runtime/verify/service-logs-20261227T065051960425Z-e38874/result.json`。

## 未完成事项与下一步

真实 NAS 部署与验收仍待安排。如发布，使用目标环境的服务时区核对下一次计划，查验最近结果和日志。任务留在 `review`，待审查和提交后归档。
