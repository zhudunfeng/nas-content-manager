# Cloudflare 域名 HTTPS 回源交付

## 实际交付与原因

2026-12-12 已修复 `NET_URL_0486` 的Cloudflare522。已有A记录目标正确、橙云开启；原来只有NAS的HTTP8090，标准NET_PORT_0006/NET_PORT_0010没有监听且OCI缺少对应公网入站。DNS记录不携带HTTPNET_PORT_0002端口，Cloudflare Full不能把标准HTTPS自动映射到该HTTP端口。

- 实际链路：浏览器HTTPS → Cloudflare橙云 → Full (strict) → Docker Caddy443 → `nas:NET_PORT_0002`。使用已有Chrome登录窗口保存Full (strict)，未新开窗口。
- OCI核对实际实例VNIC、NSG关联且目标组仅该VNIC；新增有状态TCPNET_PORT_0006、TCPNET_PORT_0010，来源`NET_IP_0003`、源端口不限，保留此前规则。最终回读共12条。
- `/opt/nas-content-manager/deploy/Caddyfile` 与 `deploy/compose.https.yaml` 持久化代理。Compose服务`nas-https`加入现有`engine_bridge`，只发布TCPNET_PORT_0006/NET_PORT_0010。官方ARM64 Caddy v2.11.9固定摘要见`caddy-image.json`。
- `.env`的`COMPOSE_FILE`追加HTTPS覆盖，设置HTTPS公网来源、Secure Cookie和固定代理镜像摘要；覆盖对`NAS_PUBLIC_ORIGIN`与`NAS_COOKIE_SECURE`显式赋值。仅重建nas及新增代理，原十容器中的其他服务身份、镜像不变；nas镜像、数据挂载及端口不变。现11容器运行。
- 自动证书正常CA校验通过，SAN为目标域名，Let’s Encrypt YE2签发，当次到期`2027-03-12 09:58:53 UTC`。自动续期依赖域名验证可达及持久证书卷`nas_nas_https_data`、`nas_nas_https_config`。
- 用户允许的Docker反代需求由Caddy完成，未叠加Nginx。维护命令见`maintenance.md`；配置审阅副本在`deploy/`。

## 验证证据及边界

- `docker-after.json`，`2026-12-12T10:57:31Z`：nas镜像/挂载/端口不变、其他原容器ID和镜像不变、11容器、来源和Secure Cookie正确。部署前后`setupRequired=false`；管理员已由用户创建，自动化未创建管理员。
- `https-verification.json`，`2026-12-12T11:08:29Z`：真实Cloudflare健康200、Server与CF-Ray核对、源站证书验证、41份静态资源核对、32项来源边界断言、nas与代理healthy。
- 41份中40份边缘响应与冻结摘要精确一致。首页源站摘要一致；边缘已启用的Cloudflare Web Analytics插入一份已知统计脚本，仅移除该脚本并规范HTML空白后与源站一致。未关闭Analytics，也未把首页表述成字节相同。
- `origin-check.json`：同源空请求进入参数校验、跨站及无效来源拒绝、伪造转发头拒绝、状态前后不变；未使用真实凭据或创建会话。
- 已有浏览器域名页从522恢复；随后只读观察到用户自己登录后的内容页面。没有替用户登录、退出、修改账户或保存个人媒体明细。该浏览器事实与无凭据HTTP断言分别记录，不声称已执行新的浏览器原生空POST。
- `final-check.json`，`2026-12-12T11:12:43Z`：独立只读核对实际配置与审阅副本一致，容器内`caddy validate`成功，主应用/代理健康，11容器运行。
- `oci-network-before.json`、`oci-network-after.json`及`oci-network-final.json`保留云API认证、VNIC关联、规则新增及独立回读证据。

## 可复用决策、踩坑与约束

- 标准域名入口需要DNS、云规则、真实监听、有效回源证书共同成立。已有NET_PORT_0002可用不能证明NET_PORT_0010可用；不要通过降级Flexible或关闭TLS校验解决。契约已补入`.trellis/spec/backend/runtime-contract.md`。
- Caddy配置只读bind且`admin off`，修改宿主文件后先用新临时容器校验，再仅强制重建`nas-https`；`caddy reload`依赖的管理API未开启。强制重建也能重新挂载编辑器原子替换后的文件。证书卷需保留。
- 本机Mihomo TUN可截获原始socket；普通SSH无横幅、本机TLS失败与源站真实路径结果不同。仅当前SSH socket选择物理网卡恢复连接，不更改全局代理/路由；本机失败不伪报成功。
- 默认Python urllib UA经Cloudflare曾403，正常浏览器UA的有界验收通过。未关闭Cloudflare安全规则、TLS验证或代理。应同时保留客户端路径和UA差异。
- `.runtime/deploy/cloudflare-nas-20261212/env.before`是服务器上的权限600完整环境备份，可能含密钥，未拉回或上传。真实SSH连接值只在忽略文件`.trellis/local/instabox-connection.md`，文档统一`ssh instabox`。

## 回退

单次Caddy配置回退按`maintenance.md`恢复指定备份，校验后只重建代理。若撤回整个HTTPS入口，先核对用户后续改动，再停止`nas-https`并仅移除最后的HTTPS Compose覆盖，精确恢复部署前公网来源/Cookie设置后仅重建nas。不要整文件覆盖后续`.env`，不要`down -v`，保留证书卷、数据库、媒体及既有管理入口。Cloudflare模式需匹配实际回源能力，不能为回退自动降级Flexible。

## 未完成与下一步

域名网页访问和HTTPS回源目标已完成，未提交Git或归档。大型媒体实际上传/播放/Range吞吐、真实业务下载、BT/UDP载荷及个性化组件配置仍不属于本次验收。主应用现在使用HTTPS来源和Secure Cookie，应优先域名访问；HTTP IP8090的会话/写入行为不能沿用原HTTPS前的期望。以后增加域名需同步DNS、证书站点及应用来源契约，不能只改Caddy站点名。

来源：本目录PRD、全部JSON证据、`deploy/`和`maintenance.md`；父部署任务`../12-12-oracle-auto-compose/summary.md`；管理入口任务`../12-12-oracle-admin-ingress/summary.md`；Caddy官方命令及自动HTTPS文档、Cloudflare官方Full (strict)/网络端口/522文档。

> `NET_` 网络端点与来源见[本地记录](../../../../local/markdown-network-endpoints.md)。
