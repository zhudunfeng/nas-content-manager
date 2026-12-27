# 前端视图与业务组件重构验收

归档前状态为 `review`。实现与首次验收记录见本地提交 `60314dd`，需求及验收范围见 [PRD](prd.md)。

## 交付

- `web/src` 根目录只含 `main.ts` 和 `App.vue`，其余源码进入 `views`、按业务组织的 `components` 和 `features`、`routers`、`stores`、`styles`、`types` 与 `utils`。
- [App.vue](../../../../../web/src/App.vue) 从 941 行降至 274 行，页面布局、账户入口、浏览、媒体库、任务、设置与详情各有对应文件。跨页面协调位于 [useWorkspace.ts](../../../../../web/src/features/workspace/useWorkspace.ts)，Hash 入口与角色校验位于 [useWorkspaceRouter.ts](../../../../../web/src/routers/useWorkspaceRouter.ts)。
- [阅读器](../../../../../web/src/components/reader/ReaderDialog.vue)拆出图片显示、漫画分页、EPUB、进度写入与视频连接。[视频播放界面](../../../../../web/src/components/video/VideoPlayer.vue)从 599 行降至 102 行。个人合集的[视图](../../../../../web/src/views/albums/AlbumsView.vue)与[账户绑定、分页和编辑流程](../../../../../web/src/features/albums/useAlbums.ts)分开。[JMComic](../../../../../web/src/components/collection/jmcomic) 和 [UAV](../../../../../web/src/components/collection/uav) 的搜索、封面或预览显示进入各自组件和业务包。
- 回收站成功移入普通漫画后同步移除混合漫画列表上的旧条目，逻辑见 [useCatalog.ts](../../../../../web/src/features/catalog/useCatalog.ts) 的 `removeFromCatalog`。移动结果由后端确认。

## 可复用决策

- `web/src/types/media.ts` 持有共用媒体结构。专用协议类型归到业务包，UI 通过 `import type` 使用。账号与会话按应用生命周期清理。
- `web/src/styles/index.css` 保留原全局 CSS 的导入次序，11 个模块按序拼接与旧全局样式一致，组件专用样式随组件迁移。对话框焦点需显式连接拆分后的组件引用。
- [AGENTS.md](../../../../../AGENTS.md) 是后续 AI 会话的入口，[前端目录规范](../../../../spec/frontend/directory-structure.md) 维护完整归属、按业务查找文件的顺序和拆分检查项。找到业务所有者后在对应目录扩展，应用入口只装配跨业务联动。

## 2026-12-27 本机验证

- `python -B scripts/project_env.py -- npm --prefix web run build` 含严格 TypeScript 检查及生产构建，`git diff --check` 通过。
- 最终装配在本机 Edge 和隔离 Go 服务通过家庭权限 80 项、个人合集 50 项、自动化 51 项、视频播放 40 项、漫集浏览和跨章 81 项。证据位于 `.runtime/verify/` 下的 `family-browser-20261227T024617024511Z-a7defe/result.json`、`media-albums-browser-20261227T024424829454Z-41c4ca/result.json`、`automation-browser-20261227T024425151439Z-3f2712/result.json`、`video-player-20261227T024424767286Z-83a63c/result.json`、`comic-series-browser-20261227T024425243403Z-7c3848/comic-browser-result.json`。
- 目录迁移构建另通过账号 138 项、上传和续传 46 项、JMComic 基础 47 项、UAV 85 项与独立回收站浏览器 29 项。证据目录为 `account-browser-20261227T022858118104Z-bca9f7`、`uploads-browser-20261227T023432999272Z-bdfcc4`、`frontend-structure-jmcomic/browser-core-103655`、`frontend-structure-uav/browser-103138`、`frontend-structure-recycle-browser`。
- 上传并行首轮分片持有断言及家庭并行首轮布局断言失败，隔离复跑均通过。JMComic 高级批量预览的等待断言在本轮及重构前基线 `156d46a` 均超时，见 `.runtime/verify/` 下的 `frontend-structure-jmcomic/browser-advanced-103432/result.json` 与 `frontend-structure-jmcomic-baseline/browser-advanced-103719/result.json`。完整回收站脚本的 API 前置比较受逐请求 `traceId` 影响，独立浏览器回归已通过。
- 归档时复核上述本机结果文件、源文件及规范链接。`.runtime/verify/` 是本地证据目录，其他工作区可按 `scripts/verify_*` 中对应的浏览器脚本复现。

## 后续验收

历史证据覆盖本机隔离服务及受控上游样例。生产 NAS 与真实上游服务仍需在对应环境验收。继续维护相关验证时，分别跟进 JMComic 高级批量预览的基线超时和回收站脚本的前置比较。
