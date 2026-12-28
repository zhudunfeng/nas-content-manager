# 下载增量扫描任务回顾

## 归档前状态与交付

归档前 Trellis 状态为 `review`。本次实现将下载完成后的媒体库导入限定到 `complete/<type>/<downloadID>`，周期全库 reconciliation 默认间隔调整为 360 分钟，仍由 `NAS_SCAN_INTERVAL_MINUTES` 覆盖；手动、上传和采集扫描仍保持全库语义。归档 CLI 写入的 `completed` 仅表示任务记录归档，不替代实现或环境验收证据。

扫描范围持久化在 schema 15 的 `scan_job_scopes`，范围去重，增量目录按最多 64 项批量消费；运行中的全量任务可以吸收新范围，结束前重查范围，重启后恢复未完成扫描。只有成功全量扫描执行库级缺失 reconciliation。扫描轮次同时记录 processed 与 visitedEntries，任务最终状态日志只在对应状态持久化成功后发出。

## 可复用决策与原因

- 下载 ID 目录是下载导入最窄且稳定的扫描范围，避免把下载完成事件扩成全媒体库遍历；全库扫描仍负责改名、删除等历史索引 reconciliation。
- 全量请求和增量范围共享持久化扫描任务，避免运行中或重启时丢失新目录；有限批次让范围消费有界，并在收尾时再次检查并发请求。
- 性能回归同时检查登记项目数和真实遍历项数。门禁过滤后不登记无关文件仍然可能遍历昂贵，所以不能只用 processed 代替 visitedEntries。

可执行契约已落入 [下载运行契约](../../../../spec/backend/download-contract.md) 和 [运行时契约](../../../../spec/backend/runtime-contract.md)，覆盖目录范围、合并/恢复、缺失标记、日志及回归断言；后续修改应以这两份契约为准，避免另建重复规则。

## 验证证据及边界

2026-12-28 本机验证记录见 [PRD](prd.md)：go test ./...、go vet ./...、主程序构建以及下载集成回归均通过。最终集成回归由真实应用配可控假 qB 执行，51 项断言通过；压测夹具在另一个已发布目录建立 50,000 个未选文件，目标下载增量扫描日志为 processed=1、visitedEntries=3、fullScan=false；对应全库遍历记录 51,013 项，说明全量语义仍会检查整个媒体树。测试还验证运行中的全量任务消费新持久范围，以及 schema 14 的中断扫描升级至 schema 15 后恢复并登记 1,002 项。

这组证据证明本机隔离夹具上的扫描范围行为与恢复逻辑，不证明真实 BT 传输、Docker 部署或目标 NAS 的吞吐、延迟和大库容量表现。若要验收目标设备性能，下一步需在目标 NAS 上针对代表性媒体库单独记录扫描耗时和 I/O；当前没有这类实机证据。

压测产物曾位于 `.runtime/verify/downloads-scanperf-final` 至 `downloads-scanperf-final8`，最终结果为 51 项断言通过。收尾时已将结果记入本总结并清理这些隔离目录与 `.runtime/nas-build.exe`；没有清理共享 `.runtime` 缓存或其他任务的验证目录。

## 来源与后续

- 实现：[`download_import.go`](../../../../../internal/app/download_import.go)、[`jobs.go`](../../../../../internal/app/jobs.go)、[`libraries.go`](../../../../../internal/app/libraries.go)、[`scan_job_schema.go`](../../../../../internal/app/scan_job_schema.go)、[`store.go`](../../../../../internal/app/store.go)、[`config.go`](../../../../../internal/app/config.go)。
- 回归脚本：[verify_downloads.py](../../../../../scripts/verify_downloads.py)；完整验收命令和历史结果记录在本任务 [PRD](prd.md)。压测临时结果文件已按要求删除，结果摘要保存在本文件。
- 未完成事项：没有已知的实现待办；目标 NAS、Docker 和真实 BT 吞吐验收尚未执行，若产品验收要求覆盖这些环境，应另行完成并记录。
