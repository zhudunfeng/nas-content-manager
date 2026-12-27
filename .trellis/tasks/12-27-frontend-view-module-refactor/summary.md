# 前端视图与业务组件重构验收

## 交付

- `web/src` 根目录只含 `main.ts` 和 `App.vue`，其余源码进入 `views`、按业务组织的 `components` 和 `features`、`routers`、`stores`、`styles`、`types` 与 `utils`。
- `App.vue` 从 941 行降至 274 行，页面布局、账户入口、浏览、媒体库、任务、设置与详情各有对应文件。跨页面协调位于 `web/src/features/workspace/useWorkspace.ts`，Hash 入口与角色校验位于 `web/src/routers/`。
- 阅读器拆出图片显示、漫画分页、EPUB、进度写入与视频连接。播放界面从 599 行降至 102 行。个人合集视图拆出账户绑定、分页和编辑流程。JMComic 和 UAV 的搜索、封面或预览显示进入各自组件和业务包。
- 回收站成功移入普通漫画后同步移除混合漫画列表上的旧条目。来源为 `web/src/features/catalog/useCatalog.ts` 的 `removeFromCatalog`。回收站仍从后端读取实际移动结果。

## 可复用决策

- `web/src/types/media.ts` 持有共用媒体结构。专用协议类型归到业务包，UI 通过 `import type` 使用。账号与会话按应用生命周期清理。
- `web/src/styles/index.css` 保留原全局 CSS 的导入次序，11 个模块按序拼接与旧全局样式一致，组件专用样式随组件迁移。对话框焦点需显式连接拆分后的组件引用。
- 长期约定见 [前端目录规范](../../../spec/frontend/directory-structure.md)。

## 验证

- `python -B scripts/project_env.py -- npm --prefix web run build` 含严格 TypeScript 检查及生产构建，`git diff --check` 通过。
- 最终装配在本机 Edge 和隔离 Go 服务通过家庭权限 80 项、个人合集 50 项、自动化 51 项、视频播放 40 项、漫集浏览和跨章 81 项。证据位于 `.runtime/verify/` 下的 `family-browser-20261227T024617024511Z-a7defe`、`media-albums-browser-20261227T024424829454Z-41c4ca`、`automation-browser-20261227T024425151439Z-3f2712`、`video-player-20261227T024424767286Z-83a63c`、`comic-series-browser-20261227T024425243403Z-7c3848`，每个目录含 `result.json`。
- 目录迁移构建另通过账号 138 项、上传和续传 46 项、JMComic 基础 47 项、UAV 85 项与独立回收站浏览器 29 项。证据目录为 `account-browser-20261227T022858118104Z-bca9f7`、`uploads-browser-20261227T023432999272Z-bdfcc4`、`frontend-structure-jmcomic/browser-core-103655`、`frontend-structure-uav/browser-103138`、`frontend-structure-recycle-browser`。
- 上传并行首轮分片持有断言及家庭并行首轮布局断言失败，隔离复跑均通过。JMComic 高级批量预览的等待断言在本轮及 `HEAD` 基线均超时，见 `frontend-structure-jmcomic/browser-advanced-103432/result.json` 与 `frontend-structure-jmcomic-baseline/browser-advanced-103719/result.json`。完整回收站脚本的 API 前置比较受逐请求 `traceId` 影响，独立浏览器回归已通过。

## 当前状态

任务进入评审。本轮证据限于本机隔离服务及受控上游样例，生产 NAS 运行情况与真实上游服务尚待对应环境验收。JMComic 高级批量预览基线超时与回收站脚本前置比较留给独立任务处理。
