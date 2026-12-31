# MoviePilot HTTPS 域名交付

## 实际交付

2026-12-12 已在`ssh instabox`的`/opt/nas-content-manager/deploy/Caddyfile`加入`NET_HOST_0053`。Cloudflare已有正确目标A记录且Proxied开启，本次没有修改DNS或OCI入站规则，继续使用既有NET_PORT_0006/NET_PORT_0010和Full (strict)。

核对宿主`NET_IP_0001:NET_PORT_0007`确实映射到既有MoviePilot容器`NET_PORT_0001/tcp`。该容器与Caddy共享`nas_oracle_engines`网络，因此实际配置为`reverse_proxy nas-engine-5431ef82c23e-moviepilot:NET_PORT_0001`，访问同一MoviePilot后端；不能在桥接Caddy中使用`NET_IP_0001:NET_PORT_0007`，该回环指向代理自己。产品固定模板、宿主NET_PORT_0007和旧公网入口均保留。

候选先从运行Caddy验证后端，再以固定既有镜像离线执行`caddy validate`。备份实际配置后仅强制重建`nas-https`，镜像、端口、证书挂载不变，其他十容器ID/镜像不变，现仍11容器运行。原NAS站点与私有健康探针保留，未修改应用环境、产品账号、数据或Docker助手。

## 验证证据

- `host-before.json`：实际NET_PORT_0007映射、共同网络、容器身份及发布前Caddy配置。
- `deployment.json`，`2026-12-12T11:24:51Z`：候选校验、后端可达、仅代理重建、其他容器及代理镜像/挂载/端口不变，NAS健康正常。
- `verification.json`，`2026-12-12T11:25:46Z`：源站证书正常CA验证通过，SAN为新增域名，Let’s Encrypt YE2签发，到期`2027-03-12 10:26:20 UTC`；真实Cloudflare页面200、MoviePilot标识及Server/CF-Ray正确，15份首页引用JS/CSS与NET_PORT_0007后端字节一致，公共DNS解析至Cloudflare，原NAS域名健康正常。
- 首页源站和边缘摘要分别记录；边缘字节有变化，本次未把HTML声明为精确相同，浏览器已实际渲染登录表单。
- 复用已有Chrome窗口内的空白标签，打开域名后显示`/#/login`，有用户名/密码输入和MoviePilot v3.2.8标识。未新建窗口，未填写凭据、登录或更改产品设置，原IP标签保持原状。
- `deploy/Caddyfile`是与服务器回读一致的实际配置审阅副本；私有SSH值只在忽略的`.trellis/local/instabox-connection.md`，文档统一使用`ssh instabox`。

## 复用决策与约束

- 为同一后端增加域名时，核对宿主端口映射后优先使用现有共享Docker网络和实际固定容器DNS；容器重启不影响该名称，若重装为新的安装身份需重新核对。不要修改固定助手模板的loopback发布以方便反代。
- Caddy自动管理新域名证书，证书卷保留。NAS和MoviePilot独立站点，不更改主应用唯一受信任来源。长期约束补入`.trellis/spec/backend/runtime-contract.md`。
- 既有配置为`admin off`，先验证宿主候选文件，再仅重建代理；维护命令继续使用`../12-12-cloudflare-nas-https/maintenance.md`。该旧任务的配置副本是当时交付快照，当前配置以本任务`deploy/Caddyfile`为准。

## 回退与后续

本次服务器备份为`.runtime/deploy/moviepilot-20261212/Caddyfile.before`。在`/opt/nas-content-manager`，核对之后没有其他用户修改后，恢复该文件到`deploy/Caddyfile`，先运行旧维护文档的候选校验命令，通过后仅强制重建`nas-https`。若已有后续规则，按差异只移除本次moviepilot站点，不能盲目整文件覆盖。保留证书卷和产品数据，不执行`down -v`。本次脚本发布失败会恢复本次原配置；后续独立公网验收通过，没有触发回退。

域名代理目标完成，未Git提交或归档。真实登录、搜索/下载、WebSocket会话和媒体载荷未验收。域名是新的浏览器来源，原IP会话不会自动复制；用户可自行在域名页正常登录。MoviePilot通知快捷跳转及通行密钥的“访问域名”产品设置本次未改，可由用户根据实际用途配置。

来源：本任务PRD及三份JSON证据、实际Caddy回读、已有浏览器页面；`../12-12-cloudflare-nas-https/summary.md`、`../12-12-oracle-admin-ingress/summary.md`、`.trellis/spec/backend/collection-component-contract.md`。

> `NET_` 网络端点与来源见[本地记录](../../../../local/markdown-network-endpoints.md)。
