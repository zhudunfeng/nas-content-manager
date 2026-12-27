# P0 导航与任务体验交付记录

2026 年 12 月 27 日本地实现与验收完成。任务进入 `review`，目标 NAS 与真实 qBittorrent 仍待现场验证。范围来自 [本任务 PRD](prd.md) 和 [fnOS 对标评估](../12-27-fnos-product-ui-gap/prd.md)。

## 实际交付

- 首页将可续看的视频、可续读的漫画与小说、可续听的音频排在最近入库前。移动端增加「阅读」，管理员可从底栏直接进入「内容任务」。桌面分为浏览、获取与任务、系统管理，既有 Hash 直达和浏览历史继续工作。见 [目录页面](../../../web/src/views/catalog/CatalogView.vue)、[工作区导航](../../../web/src/components/layout/WorkspaceLayout.vue) 和 [路由](../../../web/src/routers/useWorkspaceRouter.ts)。
- 管理员可在首页预览任务，在「内容任务」按进行中、需要处理、已可打开查看完整分页。待选集和恢复操作定位到原任务详情，单一可访问结果直接打开，多条结果定位到原入库清单。见 [内容任务](../../../web/src/views/content-tasks/ContentTasksView.vue)、[任务动作](../../../web/src/features/content-tasks/content-tasks.ts) 和 [工作区业务](../../../web/src/features/workspace/useWorkspace.ts)。

## 可复用决策和踩坑

- 续看、续读和续听在服务端先过滤已完成进度，再限制条数。超过一页的新完成记录也不会挤掉较早的未完项目。见 [媒体接口](../../../internal/app/items.go) 和 [前端契约](../../spec/frontend/app-contract.md)。
- 聚合查询复用收集、下载与扫描的持久事实，并在同一 SQLite 语句读取分页和总数。关联且未归档的 BT 下载代表对应收集任务。成品须已发布、入库且有当前有效的索引，才进入「已可打开」。轮询只读取当前可见阶段，页面隐藏暂停，同一阶段的查询失败时保留已有快照。默认请求日志对该轮询降噪。见 [内容任务接口](../../../internal/app/content_tasks.go)、[请求日志策略](../../../internal/servicelog/request_policy.go) 和 [自动化契约](../../spec/backend/automation-contract.md)。
- 375px 下首页的筛选控件需收缩并换行。下载恢复提交期间锁定相邻限速、关闭和 Escape，待请求返回后恢复操作。见 [目录页面](../../../web/src/views/catalog/CatalogView.vue)、[下载详情](../../../web/src/components/downloads/DownloadDetailDialog.vue) 和 [暂停恢复验证](../../../.runtime/verify/navigation-task-experience/evidence-f81a6bfd/result.json)。

## 验证证据

- `go vet ./...`、`go test ./...`、Go 构建、前端类型检查及生产构建通过。业务行为由本地实际服务、执行端和 Edge 回归覆盖。复验入口见 [项目验证说明](../../../docs/verification.md)。
- 最终构建的 P0 验收通过 12 项，覆盖权限、已完成进度过滤、真实发布和扫描、选集、单条与多条成品、查询失败后重试及导航。视口覆盖 375、768、1024、1440px，包含浅色和深色。另一次浏览器回归验证从聚合页打开暂停任务并恢复下载，以及恢复请求期间的操作锁。见 [最终检查与截图清单](../../../.runtime/verify/navigation-task-experience/evidence-da5c13fb/result.json) 和 [暂停恢复验证](../../../.runtime/verify/navigation-task-experience/evidence-f81a6bfd/result.json)。
- 核心媒体 56 项、家庭共享 80 项、资源收集 38 项、服务监控 62 项、服务日志 119 项通过。见 [核心媒体运行目录](../../../.runtime/verify/navigation-task-experience/core-740ea4/)、[家庭共享](../../../.runtime/verify/family-browser-20261227T054212110696Z-ce627f/result.json)、[资源收集](../../../.runtime/verify/collection-20261227-134212/result.json)、[服务监控](../../../.runtime/verify/navigation-task-experience/monitor-navigation-review-final/result.json) 和 [服务日志](../../../.runtime/verify/navigation-task-experience/logs-navigation-review-final/result.json)。

浏览器证据存于本机忽略的 `.runtime/verify/`，截图清单中的文件位于对应证据目录。

## 未完成事项

BT 协议使用受控夹具，本地运行验证了实际应用的选集、恢复、发布与媒体扫描。目标 NAS 部署后仍需用真实 qBittorrent 走查选集、暂停恢复、自动入库和打开内容。空库首次使用流程见 [父任务](../12-27-fnos-product-ui-gap/prd.md)。
