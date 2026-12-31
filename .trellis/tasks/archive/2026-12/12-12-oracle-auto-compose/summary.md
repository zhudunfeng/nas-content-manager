# Oracle auto 部署与公网入站交付

## 实际交付

2026-12-12 已将冻结的 `auto` 提交 `da80933e9e6ef37a2b55761c9bf813646aea72e6` 部署到用户授权的新主机。连接只通过本地忽略记录解析，文档以 `ssh instabox` 指代当前目标，不能据该别名推断为历史同名服务器。

- 部署根 `/opt/nas-content-manager`；Compose 项目 `nas`；机器专用覆盖为 `deploy/compose.host.yaml`，`.env` 自动组合基础、引擎、采集与机器覆盖文件。
- 原生 ARM64 构建并启动 nas、nas-engine-helper、nas-collection-worker，统一标签 `oracle-20261212-da80933`。前端类型检查与生产构建通过。
- 经固定助手任务顺序部署 qBittorrent5.2.4、Jackett0.24.3065、MoviePilot3.2.8、AutoBangumi4.0.0、Sonarr4.0.20.3014、Radarr7.0.3.10918。六个部署任务完成，九个容器运行。
- 数据、上传、普通媒体、引擎、采集与私密令牌独立持久化；主应用保留四类只读媒体根，采集完成区绑定实际 complete 子树。仅助手持有 Docker socket。
- 主应用NET_PORT_0002发布到宿主；qB peerNET_PORT_0003发布TCP/UDP。JackettNET_PORT_0004、MoviePilotNET_PORT_0007、AutoBangumiNET_PORT_0053、SonarrNET_PORT_0054、RadarrNET_PORT_0055全部仅绑定宿主回环；worker控制端口不发布。
- 初次自动部署未创建主应用管理员，未填充个人站点账号、资源组件API凭据，未创建真实下载或媒体采集任务。用户随后已自行创建主应用管理员；当前状态与域名入口见下文HTTPS补充。
- 2026-12-12 用户完成 OCI 认证后，已通过实际实例 VNIC 关联核对，并为仅绑定目标 VNIC 的 `ig-quick-action-NSG` 新增三条有状态公网入站规则：来源 CIDR `NET_IP_0003`、源端口全部，目的 `NET_PORT_0002/TCP`、`NET_PORT_0003/TCP`、`NET_PORT_0003/UDP`。既有出站和入站规则全部保留。主机防火墙未变更。

## 验证证据

- `verification.json`：431份冻结源码摘要、三个自有容器实际镜像ID/ARM64架构/挂载/权限、主应用健康、41份实际HTTP静态文件摘要、schema12及SQLite quick_check通过。worker通过实际认证接口确认web、JMComic2.7.12、UAV3.8.4可用；rclone工具存在，但remote尚缺专用配置，按未配置报告。
- `final-engines.json`：助手可用、qB与Jackett运行；助手发布私有连接后显示connecting，应用登录后的生产适配器状态尚未独立验收。原部署任务中的认证和固定版本探针通过，不把助手任务完成等同于平台账号已连接。
- `final-components.json`：四组件运行且匿名HTTP可访问，readiness均为configuration_required；组件账号、API连接、站点、下载器与整理目录仍由用户完成。
- `public-check.json`：修复规则后的工作站公网直连健康、首页、41份静态资源摘要全部通过；TCPNET_PORT_0002/TCPNET_PORT_0003可握手，同源空登录返回401、跨站返回403，探测前后仍需初始化管理员且未创建会话。UDPNET_PORT_0003唯一DHT事务探测未获应答，证据明确记为未验证，不能将TCP可达等同UDP载荷通过。
- `oci-network-before.json`、`oci-network-after.json`：实际云API认证成功，实例RUNNING、公网VNIC与本地连接记录一致、NSG仅绑定该VNIC。修复前原三条规则错误地以安全组自身作为来源，并限制了源端口；新增的三条规则使用公网CIDR来源、源端口不限，回读验证生效且原规则ID完整保留。
- `network-diagnosis.json`：SSHNET_PORT_0058直连约0.15–1.13秒可达；TCPNET_PORT_0002与TCPNET_PORT_0003约9秒超时。服务器主网卡能观察SSH正向对照SYN，却没有收到业务TCP探测。源端口使用随机及与目标相同的端口均未连接。带唯一标记的UDPNET_PORT_0003/UDPNET_PORT_0002探测未到达，不能把其他上游UDP流量作为本次放通证据。
- 远端原材料：`ssh instabox:/opt/nas-content-manager/.runtime/deploy/oracle-20261212/`，含冻结清单、构建日志、有效Compose、真实助手任务、验证脚本及结果；本机临时工具在 `.runtime/deploy/oracle-20261212/`。
- `privacy-check.json`：真实连接主机值在受跟踪/未忽略新增/暂存文本中均无匹配，本地连接记录已忽略且未跟踪；用户名单独匹配仅为既有GitHub工作流中的通用发行版标签，不是连接泄漏。`git diff --check`通过；未为本次运维生成单元测试类，也未将产品测试空跑记为通过。

## 可复用决策与约束

- Linux完整部署应叠加engines与collection，再用机器覆盖显式合并四类媒体根，并绑定实际采集complete子树；不能直接沿用旧主机硬编码路径、标签或HTTPS来源。来源：`research/deployment-inventory.md`、`research/deployment-review.md`、`.trellis/spec/backend/collection-contract.md`。
- 六个额外产品由固定助手部署，保留安装身份、凭据与配置卷归属；另起平行Compose容器会绕过既有管理模型。无需为了运维创建应用管理员，可使用受权限保护的Unix socket。来源：`research/deployment-inventory.md`、`.trellis/spec/backend/engine-bootstrap-contract.md`、`.trellis/spec/backend/collection-component-contract.md`。
- Ubuntu20.04系统Python3.8/SQLite3.31与当前项目工具及STRICT库不完全兼容。临时远端命令显式将可控目录放在项目.runtime；数据库检查使用已构建worker镜像的SQLite3.40、只读bind、mode=ro并读取实时WAL。不能用immutable=1忽略WAL，也不为验收升级生产系统SQLite。来源：`research/deployment-review.md`、远端verify.py。
- 公网服务发布是云规则、路由、主机转发及真实监听的联合事实。Docker的已发布容器端口走DNAT/FORWARD，本机INPUT只放行SSH不能单独证明容器公网端口被该链阻挡；本次连业务SYN都未到主机，先核对云入口/来源/协议/关联对象。包头观察必须绑定唯一探测标记或其他可靠关联，背景UDP不构成放通证据。
- OCI公网入站契约已回写 `.trellis/spec/backend/runtime-contract.md` 的 OCI public ingress 场景：核对真实VNIC和NSG成员、CIDR来源、源端口不限、独立云规则回读和UDP证据边界。最终无变更复查为 `oci-network-final.json`，现有四条规则加新增三条共七条，必要业务端口均覆盖。

## 未完成与下一步

1. 公网网页访问目标已完成。初次验收未抢先创建账号；用户随后已创建管理员，HTTPS验收前后`setupRequired=false`，已有浏览器会话显示登录后的应用页面。
2. 浏览器自动化阶段未保存新规则；此次在用户授权后使用OCI API完成，未新开Chrome窗口。
3. UDPNET_PORT_0003云规则已回读正确，但DHT探测未获得响应，实际UDP接收/BT载荷仍需后续独立验收。云规则阶段SSH无横幅，后续Docker管理入口任务确认是本机TUN路径干扰，指定物理网卡后恢复SSH并重新核对九容器身份和助手，未重新执行数据库或UDP抓包验收；先前数据库证据时间保持不变。见子任务总结。
4. 四个资源产品的首次账号和API连接、Jackett授权站点、rclone remote配置、真实站点搜索/下载、BT peer/载荷及大文件性能单独验收。

## 本机 OCI CLI 支持

用户后续明确要求OCI开放NET_PORT_0007与NET_PORT_0004并修改Docker配置，已完成子任务 `../12-12-oracle-admin-ingress/summary.md`：新增对应公网TCP规则，独立回读成功，原规则保留。增加持久专用Compose入口 `nas-admin-ingress` 和指定两端口宿主INPUT规则后，MoviePilotNET_PORT_0007页面200、JackettNET_PORT_0004登录页200，主应用健康200；原九容器与固定助手身份、镜像和端口保持不变，总数现为十容器。具体证据与回退见该子任务 `docker-after.json`、`docker-public-check.json` 和总结。

已完成子任务 `../12-12-oci-cli-install/summary.md`：本机独立安装 OCI CLI 3.98.0，命令 `D:/devtools/oci-cli/Scripts/oci.exe`，用户 PATH 已追加，版本/帮助/依赖检查通过。初次认证返回401的历史证据保留于子任务 `authentication-check.json`；随后用户完成认证，此次实例、VNIC、NSG及规则读写实际成功，当前认证有效，证据为本任务 `oci-network-after.json`。

## 维护与恢复

### HTTPS 域名入口补充

已完成子任务`../12-12-cloudflare-nas-https/summary.md`：DNS A记录和橙云正确，原522由缺少标准NET_PORT_0006/NET_PORT_0010入口导致。新增OCI TCPNET_PORT_0006/NET_PORT_0010并部署持久Docker Caddy服务`nas-https`，自动有效证书、Cloudflare Full (strict)、NAS显式HTTPS来源及Secure Cookie已生效。现11容器运行，原nas镜像/挂载/端口和其他服务身份保留。真实Cloudflare入口41份资源核对（40份精确摘要、首页仅已知Analytics转换）、32项来源断言通过，已有浏览器会话显示用户自己登录后的页面。以后优先访问`NET_URL_0486`。Caddy修改命令、回退及数据卷约束见该子任务`maintenance.md`，最后只读检查见`final-check.json`。

随后已完成`../12-12-moviepilot-https/summary.md`：同一Caddy增加`NET_URL_0516`，转发宿主NET_PORT_0007对应的既有MoviePilot容器NET_PORT_0001。DNS已正确，未新增云规则；仅代理重建，其余十容器身份不变。有效源站证书、Cloudflare页面200、15份首页引用资源字节一致、原NAS健康和已有Chrome域名登录页已验证。当前Caddy完整副本见该子任务`deploy/Caddyfile`。

在部署根可直接 `sudo docker compose ps`、`sudo docker compose logs --tail=100`、`sudo docker compose up -d --no-build`。首次部署没有旧业务版本可回退；停止完整栈需先 `sudo docker compose exec -T nas-engine-helper /nas-engine-helper stop-all` 等待成功，再 `sudo docker compose stop`，保留数据、镜像、卷和助手身份。不要执行down -v、全局prune或清空持久目录。管理员浏览组件入口需SSH隧道，例如 `ssh -N -L NET_PORT_0007:NET_IP_0001:NET_PORT_0007 instabox` 后访问工作站回环NET_PORT_0007。来源：`deployment-plan.md`、`docs/engines.md`、`docs/components.md`。

部署及公网网页交付目标已完成，任务未归档或提交Git。公网验收引用新证据，初次部署与修复前网络诊断保留历史时间和事实；个性化配置及UDP/真实载荷等边界按上述未完成事项记录。

> `NET_` 网络端点与来源见[本地记录](../../../../local/markdown-network-endpoints.md)。
