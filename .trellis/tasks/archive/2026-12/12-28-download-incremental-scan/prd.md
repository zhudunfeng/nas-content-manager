# 优化下载增量扫描与全库扫描频率

## Goal

下载完成后只扫描此次新增文件所在目录，减少对整座媒体库的重复遍历；定期全库扫描仍用于发现改名、删除等变化，但可降低执行频率。

## What I already know

- 用户要求下载只扫描增量目录，并适当降低全量目录扫描频次。
- 项目已有媒体库扫描任务和定期扫描间隔配置 `NAS_SCAN_INTERVAL_MINUTES`。
- 下载入库由 `internal/app/download_import.go` 提交扫描任务，扫描调度主要位于 `internal/app/jobs.go`。

## Assumptions (temporary)

- 每个下载任务在 `complete/<type>/<downloadID>` 下拥有独立最终目录，因此该目录是最窄且稳定的增量扫描范围。
- 定期全库扫描仍保留，`NAS_SCAN_INTERVAL_MINUTES` 继续控制周期，默认值从 60 分钟调整为 360 分钟；部署方仍可覆盖。
- 手动、上传和采集触发的扫描继续使用全库语义，只有下载完成入库改用增量目录。

## Open Questions

- 无阻塞问题；活跃扫描合并和进程重启恢复通过持久化扫描范围解决。

## Requirements (evolving)

- 下载完成后的媒体库导入仅扫描对应下载 ID 的最终目录。
- 降低定期全库扫描频次，同时保留显式手动全量扫描能力。
- 下载目录请求与已排队/运行扫描合并时必须持久保存；活跃全库扫描遍历过新增目录后仍需补扫。
- 既有下载入库覆盖核对、等待/失败语义，以及上传和采集的全库扫描行为保持正确。
- 扫描任务执行成本应与实际扫描范围匹配：下载增量扫描不得枚举媒体库根目录或无关下载目录；相同目录请求去重，待扫范围以有界批次消费。

## Acceptance Criteria (evolving)

- [x] 下载导入只遍历自身最终目录，不遍历同库其他下载或媒体目录。
- [x] 默认周期全库扫描为每 360 分钟一次，且可由原配置调整。
- [x] 并发/运行中的扫描能完成新增下载目录补扫；进程重启后未完成范围仍可恢复。
- [x] 全量扫描仍更新全库缺失标记；增量扫描不把未遍历的其他项目标记为缺失。
- [x] 隔离性能回归在另一已发布目录放置 50,000 个未选文件时，下载增量扫描的 `visitedEntries` 仍只计目标下载目录子树，不依赖仅检查 `processed` 数量推断性能。
- [x] 重复请求不会重复排队相同范围；运行中的全量扫描可合并并补扫新下载目录。
- [x] Go 检查及主程序构建通过。

## 验证记录

- `python -B scripts/project_env.py -- go test ./...`、`go vet ./...` 与 `go build -o .runtime/nas-build.exe ./cmd/nas` 均通过；Go 包当前没有保留的临时单元测试类。
- `python -B scripts/project_env.py -- python scripts/verify_downloads.py --binary .runtime/nas-build.exe --root .runtime/verify/downloads-scanperf-final8` 通过 51 项断言。真实应用配可控假 qB；包含 50,000 个硬链接生成的独立未选目录项，增量扫描只访问下载根、标题目录和目标文件 3 项，登记 1 项；同一全量任务消费运行期间持久化的增量范围；数据库 schema 14 的 `running` 扫描重启升级到 schema 15 并恢复全量扫描，登记 1,002 项。
- 默认周期由 `config.go`、Compose、README 和运行时契约共同设为 360 分钟，环境变量仍可覆盖；全量/增量缺失标记分支已按扫描范围检查。
- 该回归使用可控假引擎，不证明真实 BT 传输或 Docker/NAS 吞吐。

## Definition of Done

- 遵守后端规范：中文方法/字段注释、关键业务行中文注释和日志、参数/返回值显式类型。
- 完成必要的回归验证及项目相关检查。
- 不提交或部署；归档遵从用户后续明确要求。

## Out of Scope (explicit)

- 重写媒体库扫描器或改变手动全量扫描的用户入口。
- 修改下载源、文件发布或视频/漫画组织策略。

## Technical Notes

- 扫描从 `downloadManager.syncImport` 进入；下载 ID 目录由 `downloads.final_path` 固定，`downloadImportTargets` 已使用该目录下相对路径做最终覆盖核对。
- `jobs` 表以唯一活跃扫描约束合并任务；通过带主键去重的持久扫描范围表把全量请求与下载目录请求合并到同一任务，并按有限批次消费待扫范围。
- 全量遍历负责缺失标记；增量目录遍历只登记/更新项目，不对范围外索引做缺失判定。
- 全量扫描默认间隔需同步更新 `internal/app/config.go`、`compose.yaml`、`README.md` 及运行时契约。测试脚本显式指定的较短周期仍用于隔离测试。
- 主要文件：`internal/app/jobs.go`、`internal/app/libraries.go`、`internal/app/download_import.go`、`internal/app/store.go`、`internal/app/scan_job_schema.go`、`scripts/verify_downloads.py`。
- 适用规范：[`runtime-contract.md`](../../../../spec/backend/runtime-contract.md)、[`download-contract.md`](../../../../spec/backend/download-contract.md)、[`logging-guidelines.md`](../../../../spec/backend/logging-guidelines.md)。
