# 优化 Huangguo 视频下载失败重试并支持删除失败收集任务

## Goal

Huangguo 视频任务失败后，沿用原任务时优先复用 yt-dlp 已保存的 HLS 分片状态；若续传仍无法得到通过校验的完整视频，则清理该任务隔离暂存并最多从头重试一次。同时允许用户删除失败的未发布收集任务，解除同一资源指纹和 RSS 候选关联对新任务的阻塞。

## Requirements

- 仅 Huangguo 的 UAV HLS 任务在用户显式重试时尝试续传已确认的分片；保留原任务 ID、冻结来源授权、身份校验、写入预算、离线封装、完整解码与发布门禁。
- 只在任务专属 `staging/<id>` 内、仅对 yt-dlp 固定输出及其分片状态续传。状态缺失或不安全时安全清理已知暂存文件并从头下载；续传下载或成品校验失败时清理已知暂存文件，并在同一次显式重试内最多从头下载一次。
- 空间不足、取消、执行上下文关闭、私网/代理策略错误、目录归属不明和非预期文件不得被完整重下掩盖；不发布未通过校验的内容。
- Jable、MissAV、Hanime1、SupJav、JMComic、通用网页下载及其他收集流程保持原有重试语义。
- 在任务详情中为失败或已取消、未关联 BT 下载、未发布的非 BT 任务提供删除操作；服务端再次核对状态与修订号，活动、待对账、BT、已发布或入库任务拒绝删除。
- 删除时清理同一失败/取消执行操作的隔离暂存和执行端私有操作记录；绝不触碰 `complete/<id>` 或来源原文件。对本地只读登记等没有执行端操作的任务允许直接删除记录。
- 删除应用任务记录及事件时，在同一数据库事务中释放 `request_id` 与 `fingerprint`，使同一资源可重新发起。
- BT/RSS 候选任务不提供删除入口：它们可能已把原请求编号提交给 qB，但应用任务快照尚未保存下载编号，需继续由下载中心管理以免重复提交外部下载。
- 任务删除 API 使用现有管理员会话、同源保护和乐观修订号；返回明确的中文成功或失败信息。
- 更新 API、收集任务及 UAV 契约；沿用项目中文方法/字段注释、关键行注释、业务日志及类型要求，不新增数据库迁移。

## Acceptance Criteria

- [x] 真实固定版本 yt-dlp 的本地 HLS 故障场景证明：失败后显式重试从已完成片段继续，并完成剩余片段。
- [x] 构造无效/缺失的续传状态时，任务安全回到全新下载；续传下载或离线校验失败时最多从头重试一次，并且只有完整解码通过的结果能发布。
- [x] 取消、空间不足、代理策略失败、异常目录/文件和执行端不确定状态不会触发破坏性清理或绕过错误门禁。
- [x] 非 Huangguo UAV 失败重试仍清理旧下载目录并从头开始；现有 SupJav 线路回退和其他插件流程通过。
- [x] 删除失败 UAV 收集任务后，列表不再显示该任务；同一资源使用新请求可创建新任务，执行端旧暂存与私有操作记录已按安全边界清理。
- [x] 活动、待对账、已发布、已入库、BT 和过期修订号删除均被拒绝；删除流程不会删除来源文件或已发布媒体。
- [x] API 与浏览器验证通过，Go vet/test/build、前端 typecheck/build 和 Trellis 检查通过；临时生成的单元测试文件按项目要求清除。

## Instabox 部署验收

- [x] 当前提交 `152e304` 已部署到主应用、引擎助手和采集执行端；三个 Linux/amd64 程序及前端由冻结源码构建，运行层与依赖锁核对一致。
- [x] schema12 隔离预检、切换前备份、线上健康和 41 个静态资源摘要通过；账号、会话、任务、个人状态、私有配置、独立组件与上传目录内容保持。
- [x] 保留前一版镜像作为回退材料；未清理镜像、未创建生产下载、未重试或删除生产任务。

## Definition of Done

- 按现有认证和状态机边界实现，无额外数据库版本迁移。
- 扩展可复用的隔离集成验证，测试重试续传/完整重下、删除与重新提交、候选解绑和安全拒绝路径。
- 更新 `.trellis/spec/backend/uav-contract.md`、`.trellis/spec/backend/collection-contract.md`、`docs/api.md` 及面向用户的收集说明。
- 运行项目要求的后端和前端质量检查，并记录真实执行结果及限制。

## Technical Approach

- `retryHTTP` 保留 Huangguo 任务的安全分片账本；`acquire` 只对该来源的显式重试接受已存在且规范归属的任务暂存目录。下载时恢复 yt-dlp 默认续传行为，首次获取与其他来源仍禁用旧暂存续传。
- 对 Huangguo 显式重试，只有存在可识别的 yt-dlp HLS 续传状态时才启用一次续传失败回退；回退先用现有固定文件名白名单清理本任务暂存，再用同一已验证视频身份和当前受控播放解析从片段 1 下载。回退最多一次，取消、存储、执行关闭及策略类错误直接结束。
- 新增经过身份认证的 `DELETE /api/collection/tasks/{id}` 与 worker 的操作删除端点。应用先核实任务状态与修订号，再要求 worker 只删除匹配 UUID 的失败/取消未发布操作及其专属暂存，最后在 SQLite 短事务删除任务和事件。worker 未登记本操作时，应用仍可移除仅存在于本地的任务记录；worker 连接失败或状态不允许删除时保留应用任务。
- 前端在安全终态任务详情显示带明确说明的删除按钮。操作成功后关闭详情并刷新列表；失败保留当前快照并显示错误。

## Decision (ADR-lite)

**Context**：当前 worker 在每次重试前删除普通 UAV 暂存目录，下载参数又显式传入 `--no-continue`；任务表的请求编号和资源指纹均唯一，失败记录会继续阻止相同资源的新意图。

**Decision**：仅对 Huangguo 的原任务重试开放 yt-dlp 的 HLS 续传状态，并提供严格限定终态与任务隔离目录的非 BT 任务删除 API。应用与执行端分别核验删除边界，任务与事件删除原子提交。

**Consequences**：续传只复用该操作的 `.part`、`.ytdl` 和分片临时文件，不把分片状态推广到其他来源；续传失败后同一显式重试最多完整重下一次。删除可释放去重约束并清除对应执行端暂存，但不删除已发布媒体、来源原文件或其他任务数据。

## Out of Scope

- 不在新建任务之间跨任务复用片段或已下载文件。
- 不改变来源搜索、解析身份、Cookie、NAS 私网授权、代理和站点策略。
- 不删除已完成/已发布任务，不支持删除 BT 下载记录，不物理删除媒体库内容。
- 不增加通用任务批量清理、自动过期清理或数据库 schema 迁移。

## Research References

- [`research/yt-dlp-fragment-resume.md`](research/yt-dlp-fragment-resume.md) — 固定 yt-dlp 版本的 HLS 分片续传账本与本项目安全回退边界。

## Technical Notes

- 主要下载实现：`internal/collectionworker/uav.go`、`internal/collectionworker/retry.go`、`internal/collectionworker/tools.go`。
- 主要应用流程：`internal/app/collection_runtime.go`、`internal/app/collection_store.go`、`internal/app/collection_api.go`、`internal/app/collection_models.go`。
- 任务详情 UI：`web/src/components/CollectionTaskDialog.vue`；收集中心：`web/src/components/CollectionCenter.vue`。
- 当前 `collection_tasks.request_id` 和 `fingerprint` 唯一，BT/RSS 候选在 JSON 正文保存 `taskId`；任务事件通过 `task_id` 关联。删除不触碰 BT 候选，须在短事务内先移除事件再删除任务行。
- 当前 schema head 为12；本任务无须迁移。
- 项目构建、测试及临时命令通过 `python -B scripts/project_env.py -- <命令>` 执行。真实 Instabox 连接统一称为 `ssh instabox`，不在任务材料写入连接值。
