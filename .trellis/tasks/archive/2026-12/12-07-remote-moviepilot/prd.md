# Instabox MoviePilot 部署与接入

## 目标

按用户要求在既有 Instabox Docker 部署中安装 MoviePilot 并接入栖库既有外部来源流程，验证实际认证与路径映射。用户已在2026-12-07明确接受接口的collection-storage-v1目录授权。

## 已知事实与方案

- 远端SSH与部署根沿用当前聊天授权，根为 `/data/home/software/nas`；主应用、助手、worker、qB、Jackett及nginx已经运行。
- 使用项目固定 MoviePilot3.2.8 摘要模板，通过私有助手的持久任务部署；管理端口仅宿主回环NET_PORT_0007，内部服务NET_PORT_0001。拒绝把容器running视为API接入成功。
- 模板配置/cache为助手管理的专用Docker卷；downloads和collection-media为根下既有bind，映射到/downloads与/data。部署说明必须列明卷名与挂载，不能伪称所有配置都在bind目录内。
- 维持媒体只读、任务归属、原安装身份、现有凭据和已有容器；不自动选择站点或下载内容，不配置未提供的外部账号。

## 要求与验收

- [x] 保存部署前脱敏基线，通过固定模板及幂等请求创建MoviePilot，跟进实际层进度/初始化/任务结果。
- [x] 核对固定摘要、容器/卷归属、端口、网络、安全和映射，保留主应用/qB/Jackett等原服务。
- [x] 完成可授权的首次初始化和栖库来源API认证接入；所需账号/API Key只在远端私有文件或内存使用，不打印或复制到仓库。
- [x] 验证主应用和MoviePilot实际健康，区分容器部署、API接入、站点/下载器/整理配置状态。
- [x] 更新部署说明、脱敏证据、summary和适用spec；任务review，不自动提交或归档。

## 边界与待确认事项

首次MoviePilot账号与栖库管理员会话不从历史消息重放，不伪造session或绕过数据库认证。先研究固定版本的公开初始化和API合同，优先保留用户已有浏览器登录；若必须用户交互，先把可自动完成的部署、路径与连接候选准备好。用户对当前NAS管理员选择过自行创建，不能擅自重置。

不使用host网络/特权/关闭seccomp，不安装其他组件，不发起下载或自动整理。若发现模板兼容问题，保存证据后做最小修复并复核，不能猜密码或从原始日志提取随机密码。

## 2026-12-07 资源搜索故障修复

用户反馈栖库 MoviePilot 工作台“查找下载资源”报连接/超时/网络策略错误，要求修复。生产日志证实已通过版本和 API 认证，影片元数据搜索成功；资源搜索因站点未认证/无有效站点耗时约12～13秒。`collectionExternalOpen`虽有45秒总预算，却复用了RSS客户端的8秒响应头/12秒单请求限制，提前终止同步资源搜索。

- [x] 外部API的传输预算与45秒总操作预算一致，保留RSS原预算和现有DNS/私网/重定向/响应大小/并发边界。
- [x] 对超时给出固定、明确的中文提示，不泄露上游URL、凭据或原始错误；不把超时伪装成无资源。
- [x] 用超过8秒的真实隔离资源搜索、取消/网络策略边界验证生产路径，执行Trellis检查。
- [x] 只更新远端主应用，保留账号、来源、组件、卷和原任务；通过远端生产适配器重新验证所选影片资源搜索。
- [x] 如仍无资源站点，明确提示MoviePilot用户认证与有效站点配置；不绕过上游认证、不代填未提供站点账号、不自动提交下载。

## 来源

`.trellis/spec/backend/collection-component-contract.md`、`external-collection-contract.md`、`internal/enginecontract/collection.go`、`internal/enginehelper/collection_templates.go`、`docs/collection.md`、`docs/instabox-deployment.md`。

> `NET_` 网络端点与来源见[本地记录](../../../../local/markdown-network-endpoints.md)。
