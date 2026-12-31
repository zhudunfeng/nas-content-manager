# MoviePilot 站点与下载器配置

## Goal

通过 `NET_URL_0516` 配置 MoviePilot 访问域名、现有 qBittorrent 下载器及用户有权访问的站点。本轮只完成配置和连接测试，不提交下载；下载、整理与栖库入库作为后续验收目标。记录中不写真实连接值或秘密。

## What I already know

- 当前复用的浏览器会话已登录 MoviePilot 3.2.8。
- 2026-12-14 页面只读检查显示：站点管理页“没有站点”；下载管理页“没有下载器”；本地、阿里云盘、115网盘、RClone、OpenList 均未配置。
- MoviePilot 的“访问域名”已保存为 `NET_URL_0516`，并观察到“基础设置保存成功”。
- 用户明确要求本轮先配置、不做下载。
- OCI CLI 3.98.0 在本机已认证。直接查询显示计算实例 `ADUN003` 为 `RUNNING`。实例代理插件列表未包含 Run Command；临时只读命令未执行，已取消。OCI 控制面目前只能确认实例状态，不能读取其中的 Docker/qB 运行配置。
- 项目既有记录说明已部署 qBittorrent、Jackett 与 MoviePilot；MoviePilot 与 qB 使用共享下载卷，连接前须检查 qB 的 `incomplete_files_ext` 当前值，因为 MoviePilot 初始化连接可能同步该全局偏好。

## User scope update

- 本轮只配置访问域名、下载器和用户授权站点，不提交下载。
- 搜索到具体资源、下载、MoviePilot 整理、栖库预览/入库与媒体服务器索引刷新留待后续单独验收。

## Requirements

- 保留现有 MoviePilot 账号、数据、域名代理与已有 qB 任务；不重置凭据或接管旧下载。
- 将现有 qB 服务配置到 MoviePilot，连接测试前核对容器网络、共享 `/downloads` 挂载和 `incomplete_files_ext` 当前值；连接后确认该偏好没有被改变。
- 站点仅添加用户已有权限访问的来源；不代注册、不绕过认证、验证码或站点访问控制。密码、Cookie、API Key 不经聊天传递。
- 配置保存后验证 MoviePilot 显示 qB 已连接，并验证至少一个用户授权站点状态；不启动下载。
- 本轮的所有验证与记录不得包含秘密或真实 SSH 连接值。

## Acceptance Criteria

- [x] MoviePilot“访问域名”已保存为当前 HTTPS 域名。
- [ ] 现有 qB 服务与 MoviePilot 的网络可达和下载卷映射已核实。
- [ ] MoviePilot 下载器配置保存并连接测试通过，且未改变 qB 的既有全局偏好。
- [ ] 至少一个用户授权的常用站点已配置并通过站点状态/认证检查。
- [ ] 本轮未创建、重试或提交任何下载任务。
- [ ] 脱敏证据保存在本任务目录，说明未完成事项和所需后续步骤。

## Follow-up acceptance (not in this round)

- [ ] 用户选定具体授权测试资源后，先核对容量，再完成搜索、下载、MoviePilot 整理和栖库独立完成目录导入。

## Open Question

- 需要一个可用的 OCI 只读远程执行路径来检查 qB 容器和偏好。当前实例没有返回 OCI Run Command 插件，因此单靠 OCI 控制面不能读取 Docker 服务状态。

## Out of Scope

- 不改 DNS、HTTPS 反代、Docker 镜像、实例安全策略或 qB 防火墙端口。
- 不读取或展示 qB 密码、MoviePilot API Key、站点 Cookie/密码。
- 不提交下载，不整理或刮削文件，不清理已有任务/数据，不改变媒体库权限。

## Technical Notes

- 项目操作文档：`docs/components.md`、`docs/collection.md`、`docs/instabox-deployment.md`。
- 长期边界：`.trellis/spec/backend/external-collection-contract.md`、`.trellis/spec/backend/collection-component-contract.md`。
- 既有 MoviePilot 与 qB 接入研究：`.trellis/tasks/archive/2026-12/12-07-remote-moviepilot/research/integration.md`。
- OCI 只读预检：[`verification/oci-preflight.json`](verification/oci-preflight.json)。
- 真实 SSH 连接值只在 `.trellis/local/instabox-connection.md`；记录统一使用 `ssh instabox` 或该本地路径。

> `NET_` 网络端点与来源见[本地记录](../../../../local/markdown-network-endpoints.md)。
