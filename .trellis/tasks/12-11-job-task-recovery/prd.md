# 后台任务恢复与 JMComic 详情重试

## Goal

让资源收集任务在取消后可以显式恢复，并让 JMComic 任务详情展示可核验的漫画编号；当原获取操作无法继续重试时，用户可以从该详情回到同一漫画的预览流程，检查来源和章节后再决定是否创建新任务。

## What I Already Know

- 用户提出三项需求：已取消任务可恢复并重试；JMComic 任务详情展示漫画编号；执行端拒绝原操作重试后，可在对应详情页重新预览。
- 资源收集详情位于 `web/src/components/CollectionTaskDialog.vue`，动作可用性位于 `web/src/collection.ts`，API 状态迁移位于 `internal/app/collection_runtime.go`。
- 取消任务目前不满足前端重试条件；后端动作也拒绝 `canceled`，协调器对账后只对 `failed` 操作调用执行端重试。
- JMComic `albumId` 已保存在隔离私密请求中，详情公开 DTO 当前没有该字段；预览流程已由 `CollectionJMComicDialog.vue` 实现。
- 通用后台索引任务已有取消与重试入口，本任务聚焦资源收集任务及 JMComic 详情流程。
- 项目 CodeGraph CLI 可用并用于符号定位；索引有本轮上传设置改动未同步，最终验证前可按需同步。

## Requirements

- 对非 BT 的已取消收集任务开放“重试获取”，携带当前任务修订号并复用既有操作 ID、私密计划和授权快照。
- 后端接受 `canceled` 状态的显式恢复；协调器对账后对执行端 `canceled` 与 `failed` 操作均调用已存在的安全重试端点。
- 任务详情只为 JMComic 返回经过正整数格式校验的 `albumId`，并显示“漫画编号”。列表及非 JMComic DTO 不应暴露私密计划内容。
- JMComic 详情可打开原来源、预填原漫画编号的预览对话框；用户仍须检查/确认预览并单独提交新任务。若原来源停用或不可用，应明确显示状态，不得静默改用其他来源。
- 当原操作重试被执行端拒绝（包括执行次数已耗尽）时，详情给出可操作的“重新预览漫画”入口，并保留原始错误说明。
- 保留 BT 下载中心所有权、已发布产物和现有 JMComic 章节预算、来源授权、请求幂等约束。

## Acceptance Criteria

- [x] 已取消的 `queued`/获取任务详情提供重试入口；点击后任务重新排队，沿用原操作编号。无法重试的状态继续返回冲突。
- [x] 被取消的 `register` 任务也能通过原计划重新校验并继续扫描；BT 任务仍由下载中心控制。
- [x] JMComic 任务详情显示与已保存任务计划一致的漫画编号；无效或缺失私密数据时不暴露任意内容，其他来源不显示此字段。
- [x] JMComic 重试失败后，详情显示执行端诊断和“重新预览漫画”；入口预选原来源并预填原漫画编号，不自动提交获取。
- [x] 若任务来源停用/不存在，不会静默选择另一个来源；用户可以看到需启用或重新选择来源的提示。
- [x] 后端收集集成验证、JMComic 回归、前端类型检查和构建通过；本任务未新增临时单元测试类。

## Definition of Done

- 后端状态机和公开 DTO、前端任务详情/预览流及关联项目契约同步更新。
- 运行针对性收集/JMComic 集成验证、Go vet/test/build、Vue typecheck/build；记录实际结果。
- 更新相关 Trellis 契约中的稳定行为和验收方法。

## Technical Approach

- 使用现有 `CollectionTask` DTO 增加仅详情填充的可选 JMComic 编号：从任务私密引用读取冻结请求，只复制通过 `ValidJMComicAlbumID` 校验的编号，不序列化整个私密对象。
- 将 `canceled` 加入收集任务恢复动作；执行端操作对账仍以同一任务 ID 为准，并调用 worker 已有的 failed/canceled retry 路由。
- 通过详情组件事件关闭当前原生对话框，再打开 JMComic 对话框；在已有预览表单中保留精确来源选择并填充编号，用户主动预览和提交。
- 不新增数据库迁移、不更改执行端协议、不自动生成替代任务；通过既有 Python 集成验证器覆盖 API/worker 状态机与浏览器详情行为。

## Out of Scope

- 通用索引/封面后台任务状态机调整。
- 已发布任务的重新获取、漫画自动重命名或改变原任务冻结的章节预算。
- 自动重建已取消操作、自动选择另一个 JMComic 来源或自动提交新预览。

## Technical Notes

- Relevant contracts: `.trellis/spec/backend/collection-contract.md`, `.trellis/spec/backend/jmcomic-contract.md`, `.trellis/spec/frontend/app-contract.md`.
- Relevant implementation: `internal/app/collection_runtime.go`, `internal/app/collection_api.go`, `internal/app/collection_models.go`, `web/src/collection.ts`, `web/src/types.ts`, `web/src/components/CollectionCenter.vue`, `web/src/components/CollectionTaskDialog.vue`, `web/src/components/CollectionJMComicDialog.vue`.
- Existing verifier candidates: `scripts/verify_jmcomic.py`, `scripts/verify_jmcomic_browser.py`, and `scripts/verify_collection.py`.
- Existing unrelated `upload-settings` working-tree changes remain intact.
