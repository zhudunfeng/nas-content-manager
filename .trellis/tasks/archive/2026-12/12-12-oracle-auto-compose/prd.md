# Oracle 主机完整部署 auto 分支

## 目标与授权

按用户提供的 SSH 密钥连接新主机，通过 Docker Compose 部署当前 auto 分支及全部额外服务。连接信息只存于 `.trellis/local/instabox-connection.md`，文档统一使用 `ssh instabox` 代称目标主机。用户已明确授权安装所需 Docker、构建、部署及服务初始化；不需要再次确认常规可逆部署动作。

## 范围

- 固定源码提交 `da80933e9e6ef37a2b55761c9bf813646aea72e6`，不上传本地私密记录、Git 元数据、缓存和用户文件。
- 先检查系统架构、容量、Docker/Compose、既有服务及端口冲突；保留已有数据与工作负载。
- Compose 部署 nas、nas-engine-helper、nas-collection-worker，持久化数据、上传、媒体、引擎和采集目录。
- 通过固定助手初始化 qBittorrent、Jackett、MoviePilot、AutoBangumi、Sonarr、Radarr；应用配套服务以项目管理模型保持一致。
- 新主机通过 HTTP 直连时使用正确 Cookie/来源设置；管理端口保持回环访问，提供 SSH 隧道说明。
- 核验源码身份、容器状态、网页/API、媒体工具与采集能力、配套服务探测；真实站点账号和授权内容不伪造。
- 保存重启维护、回滚与未完成配置记录，不提交 Git。
- 用户追加授权：部署后使用 `agent-browser` 打开其提供的 Oracle 控制台实例页面，配置网页公网入站；检查实例实际 VNIC/安全列表或 NSG 与主机防火墙，只放行所需业务端口，并从外部验证。控制台登录/MFA 如需用户操作，则保留浏览器等待其完成。
- 用户已安装并配置 OCI，追加授权通过 OCI 继续配置入站规则。读取目标实例实际 VNIC/NSG 关联后，补齐 NET_PORT_0002/TCP、NET_PORT_0003/TCP、NET_PORT_0003/UDP，来源 NET_IP_0003、源端口全部、有状态；保留现有规则并避免重复。随后重新验证公网 HTTP、静态文件及唯一标记 UDP 到达证据。

## 验收

- [x] 目标主机通过指定密钥可连接，环境及既有数据已检查。
- [x] 三个自有服务由固定源码构建并通过 Compose 启动。
- [x] 六个额外产品部署并记录各自真实就绪状态。
- [x] 应用健康及前端静态资源、worker 工具能力、持久目录核验通过。
- [x] 记录访问方式、需要用户完成的站点/账号配置与维护入口。
- [x] Oracle 入站规则及主机端口按实际配置核对，公网网页访问通过。
- [x] 证据和任务总结无真实 SSH 连接值；私有文件未被上传或纳入跟踪。

## 执行步骤

1. 检查目标主机并确认 Compose 及固定模板部署清单。
2. 冻结并校验 auto 源码，准备本地构建和远端持久配置。
3. 构建自有镜像、启动 Compose、逐个部署固定组件。
4. 核验内外访问和服务状态，保存脱敏证据及后续配置说明。

## 来源

- `compose.yaml`、`compose.engines.yaml`、`compose.collection.yaml`
- `.trellis/spec/backend/engine-bootstrap-contract.md`
- `.trellis/spec/backend/collection-component-contract.md`
- `.trellis/spec/backend/collection-contract.md`
- `.trellis/spec/guides/private-connection-records-guide.md`
- `research/deployment-inventory.md`

## 当前阻塞与继续入口

完整九容器部署与服务器侧验收已通过。2026-12-12 用户完成 OCI 认证后，实际读取实例 VNIC 与 NSG，发现原三条规则的来源类型为安全组自身且限制了源端口。已保留原规则并新增正确公网入站：来源 CIDR NET_IP_0003，源端口全部，目的 NET_PORT_0002/TCP、NET_PORT_0003/TCP、NET_PORT_0003/UDP，有状态。目标 NSG 仅包含目标 VNIC，云端回读三类业务端口满足预期，公网网页、健康及 41 份资源摘要、同源/跨站边界通过。UDP DHT 唯一事务探测未获得响应，不据此宣称 BT UDP 载荷或真实下载验收通过。新证据见 `oci-network-before.json`、`oci-network-after.json`、`public-check.json`；`network-diagnosis.json` 保留修复前失败事实。管理员及资源产品个性化配置仍待用户完成。

> `NET_` 网络端点与来源见[本地记录](../../../../local/markdown-network-endpoints.md)。
