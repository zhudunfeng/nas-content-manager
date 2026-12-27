# Research: 定时清理任务账本的依赖边界

- Query: 后台执行记录和资源收集记录能否按时间清理，哪些执行及发布事实必须保留。
- Scope: internal
- Date: 2026-12-27

## Findings

### 后台任务执行记录

- `internal/app/store.go:248`、`:259` 使用 UTC RFC3339Nano 的变长小数与持久 `jobs` 任务表。按 `updated_at` 确认完成或取消后的保留期，使用真正的时间比较。直接字符串比较在整秒与小数秒交界有反序，例如 `...00Z` 与 `...00.5Z`。SQLite `julianday` 可解析现有格式，不能解析的值返回 `NULL`，因此保守保留。
- `internal/app/jobs.go:77`、`:119`、`:170`、`:194` 的领取、执行句柄登记、取消、最终收尾和重试受 `App.mu` 保护。`cancelled` 持久状态可能早于旧执行器退出，清理应在同一锁下排除 `a.cancels` 仍在的 ID。允许 `completed|failed|cancelled` 且超过保留期，保留 `queued|running`。保持短批次数据库操作，避免阻塞扫描领取或取消。
- 存在三类扫描任务反向引用。`internal/app/download_import.go:313` 读取 `downloads.scan_job_id`，`internal/app/collection_import.go:404` 读取 `collection_tasks.job_id`，`internal/app/upload_process.go:523` 解析 `uploads.stage='scan:<jobID>'`。三者均使用任务状态解释本次是否继续等待、失败或重新排队。推荐在候选删除的同一 SQL 写入或事务内排除这些引用，涵盖归档、临时不可用、运行中和可重新对账的记录。`internal/app/upload_process.go:543` 写共用的 `scan:<整数>` 格式，`:516` 成功入库后清空该阶段。
- `internal/app/automation_attention.go:17` 对已关联扫描和独立失败作业做异常去重。删除无引用的旧失败执行记录会使对应的独立失败提示在下次对账中消失，属于按保留期淘汰失败历史的可见效果。`GET /api/jobs` 也只会返回仍有记录的任务，见 `internal/app/jobs.go:149`。

### 资源收集任务记录

- `internal/app/collection_models.go:251` 同一行承载 `request_id`、`fingerprint`、恢复计划、发布根路径、门禁授权、产物清单、扫描 ID 和实际入库条目。`internal/app/collection_store.go:296` 用前两者返回原幂等接受结果或阻止重复获取。已发布或有业务事实的行不可仅凭终态与年龄删除。
- `internal/app/collection_import.go:36`、`:78` 从任务行构建媒体读写及扫描门禁并按需读取当前发布清单。`internal/app/collection_runtime.go:342` 复核历史产物路径并暂停已变化内容的读取权限。`internal/app/recycle_publication.go:69`、`internal/app/video_series_store.go:48`、`internal/app/comic_series_store.go:23` 均读取原始发布事实。`internal/app/comic_series_schema.go:21` 有会级联丢失的漫画章节计划，`:63` 有拒绝删除原任务的媒资章节外键。保留成功、已发布、已入库、待对账、活动、下载/Candidate/RSS 关联任务。自动入库观测的 `task_id` 与 `request_id` 也是持久关联，见 `internal/app/automation_schema.go:14` 和 `internal/app/automation_import.go:265`、`:287`，定时删除主行时一并排除。
- `internal/app/collection_store.go:246` 的 `collection_task_events` 是独立的执行事件历史，每任务仅保留最近 100 条，`internal/app/collection_api.go:800` 读取；任务恢复和发布门禁使用权威任务字段。可按事件 `created_at` 清理终态任务的过期事件，保留活动和待对账的日志，主行仍可展示当前业务事实。分批使用事件 ID，避免持有大事务或把活动事件误判为历史。
- 如定时任务要删除任务主行，推荐复用 `internal/app/collection_delete.go:16`、`:68`、`:149`、`:215` 的已存在规则。只删除失败/取消、未发布、未扫描、无入库条目、无 BT 与候选关联的安全任务。若有远端操作，预留 `collections.deleting` 防用户重复操作，在锁外核对同一个执行端实例、摘要和停止状态；不确定则保留任务。最后在短事务中再次读修订、关联和发布资格，再原子删除事件及主行；`internal/app/collection_runtime.go:277` 的任务动作会检查同一预留状态。`internal/app/collection_delete.go:262` 仅在所有引用消失后清理私密计划。移除行会释放原幂等请求号与指纹，应体现在 UI 范围说明中。
- 也可采用只清理历史事件的首期策略。现有手工删除流程会让执行端移除归属确认后的隔离暂存及其私有操作账本，见 `internal/collectionworker/retry.go:159`。如果自动功能仅获授权清理记录，直接移植远端删除会引入额外的文件副作用。备选是完整保留资源收集任务主行，将可回收资源收集事件明确呈现在设置范围说明中。

## Related specs

- `.trellis/spec/backend/runtime-contract.md:33` 规定了任务状态和取消/收尾共用锁的约束。
- `.trellis/spec/backend/collection-contract.md:31` 描述了原有任务删除的准入、远端核对与事务边界。
- `.trellis/spec/backend/collection-contract.md:67` 描述了扫描覆盖、已发布文件以及历史验证的权威关系。

## Caveats / Not Found

- `jobs` 的业务反向引用依赖应用逻辑而非数据库外键。只读取 SQLite 外键无法定位这些关联，尤其是上传 `stage` 中的隐式 ID。
- 没有当前可用的独立收集发布账本可承接成功任务主行。若未来要从任务页面隐藏成功历史，可将展示归档和发布数据持久化作为独立变更，分别验证媒体状态、关联与幂等行为。
- 本文仅为本地代码研究，无生产数据或外部资料参与。
