# 漫画详情加入漫集与 JMComic 增量下载

## 归档前状态

- 原 Trellis 状态：`review`（创建者 codex，2026-12-24，base_branch `auto`，无父/子任务）。归档前无关联提交字段；相关源码已随 `204261f` 提交，并由 `.trellis/tasks/12-24-nas-auto-204261f-release/summary.md` 记录的 ADUN003 发布在 schema14 下部署。
- 归档 CLI 自动写入的 `completed` 仅表示记录关闭，不代表真实站点下载或生产人工验收已通过。

## 实际交付与可复用决策

- 漫画详情可搜索同库已有漫集并由管理员追加一个章节。原媒体条目及个人状态继续走原接口。`local-<itemId>` 与可空任务引用区分手工章节，新增来源章节维持原章序并将手工章节保序后移。schema14 迁移、备份和离线改密分别核对新列约束。代码见 `internal/app/comic_series_membership.go`、`internal/app/comic_series_import.go`、`internal/app/comic_series_schema.go` 和 `web/src/components/ItemComicSeriesPicker.vue`。
- JMComic 单本与批量均在已有收集流程中启用增量预览。以来源、作品、章节及目标路径核对完整入库和任务占位。默认受管库与同路径显式库共用覆盖事实。通过原执行端选章协议冻结差集，目标或覆盖变化时要求重预览。代码见 `internal/app/collection_jmcomic_incremental.go`、`internal/app/collection_preview.go`、`internal/app/collection_runtime.go` 和 `web/src/components/CollectionJMComicDialog.vue`。

## 约束与验证

- 历史本地验证（2026-12-24，Windows 本机，`.runtime/` 隔离环境）：以下计数只对应当时的产物与受控夹具，未在归档时重跑。
- 测试用受控协议样例模拟真实服务和执行端交互。目录从两章增长到三章时，调用记录显示下载器只收到第三章，入库后旧章节 ID 不变。空差集、重复受理、来源隔离、错库写入、仅阅读成员403、真实旧 schema13 行保留均有独立断言。夹具中的普通漫画经真实扫描，初始漫集关系由夹具写入，人工追加由实际 HTTP API 完成。
- Windows 本地漫集集成99项、Edge 浏览器61项、JMComic 高级接口148项、核心基线64项均通过。核心基线包含真实 FFmpeg 和 5 GiB 稀疏文件 Range 偏移检查。Vue 严格类型检查与生产构建、Go vet/test 及主服务和执行端构建通过。临时 Go 单测覆盖旧章关系迁移、更新后手工章顺序和上传目录发布门禁，执行后移除。
- 可复查证据见 `comic-series-result.json`、`comic-series-assertions.json`、`comic-browser-result.json`、`comic-browser-assertions.json`、`jmcomic-advanced-result.json`。核心基线原始清单在 `.runtime/verify/baseline-20261224T033431800680Z-fbe10e/run-manifest.json`。长期契约位于 `.trellis/spec/backend/comic-series-contract.md`、`.trellis/spec/backend/jmcomic-contract.md` 与 `.trellis/spec/frontend/app-contract.md`。

## 待办

- 真实站点 JMComic 增量下载（含手工章节追加与漫集续订）与 NAS 生产账号人工界面验收仍待执行；本地基线、受控夹具与 99 项镜像内断言均不能替代真实上游载荷验收。
- 原任务 PRD 内三项验收框勾选为本地夹具范围；真实上游与人工验收应按 `.trellis/spec/backend/baseline-contract.md` 另行记录。
