# Research: auto 分支完整部署清单与初始化协议

- Query: 在新 Linux 主机使用 Docker Compose 部署当前 auto 分支及所有额外服务；确认静态服务、受管动态服务、初始化 API、首次账号配置与验收边界。
- Scope: internal；仅阅读本地仓库，不执行远端操作，不修改业务代码。
- Date: 2026-12-12
- Source: 当前 auto 分支源码；父任务 PRD 固定提交 `da80933e9e6ef37a2b55761c9bf813646aea72e6`。

## Findings

### 文件与部署角色

| 文件 | 用途 |
| --- | --- |
| `compose.yaml:4` | 主应用 nas；默认 8090、独立数据和上传卷、只读普通媒体。 |
| `compose.engines.yaml:4`、`:37` | 为 nas 接入 managed BT/search、私有助手 socket、下载完成区及组件资源根；增加 nas-engine-helper。 |
| `compose.collection.yaml:4`、`:30` | 为 nas 接入私有 token 和采集数据映射；增加 nas-collection-worker。 |
| `compose.uploads.yaml:4` | 按需替换默认上传命名卷为专属 bind；没有第四个上传服务。 |
| `compose.downloads.yaml`、`compose.downloads.qbittorrent.yaml`、`compose.downloads.setup.yaml` | 旧 external 下载接入及单独 qB 部署/首次 WebUI 回环入口；不能与 managed engines 方案混用。 |
| `compose.search.yaml`、`compose.search.jackett.yaml` | 旧 external 搜索接入及单独 Jackett；不能与 managed engines 方案混用。 |
| `compose.desktop*.yaml` | Windows 启动器固定镜像清单与命名卷契约；不是新 Linux bind 部署模板。 |
| `deploy/compose.instabox.yaml` | 既有主机的路径、旧镜像标签和 HTTPS Cookie 覆盖；新主机不能原样复用。 |
| `Dockerfile:3`、`:11`、`:21` | Node 22.14.0 前端、Go 1.27.4 后端、Debian Bookworm 运行层，含 ffmpeg/ffprobe/curl/tini。 |
| `Dockerfile.engine-helper:3`、`:13` | Go 1.27.4 构建、scratch 助手；无 shell 或 curl。 |
| `Dockerfile.collection-worker:3`、`:13`、`:23` | Go worker，Python 3.12 UAV 构建层与 Debian 运行层；独立固定 yt-dlp、JMComic、UAV 环境以及 ffmpeg/rclone。 |
| `internal/enginehelper/templates.go:22` | qB/Jackett 固定摘要、端口、挂载与归属模板。 |
| `internal/enginehelper/collection_templates.go:26` | 四个资源产品的固定摘要、管理端口、独立配置卷与共享数据挂载。 |
| `internal/enginehelper/service.go:213` | Unix socket 上的固定引擎/组件 HTTP 路由，无主应用登录会话要求。 |
| `internal/enginehelper/collection_health.go:16` | 四产品匿名 HTTP/版本探针，不能替代 API 账号配置。 |
| `docs/engines.md`、`docs/components.md`、`docs/collection.md` | 人工首次配置、网络与共享目录说明。 |

推荐静态组合为 `compose.yaml` + `compose.engines.yaml` + `compose.collection.yaml` + 新主机专用覆盖。它启动三个自有服务；额外六个产品由 helper 的固定模板动态创建。不要另写一组 Compose 产品容器绕过归属/凭据协议，也不要引入 Redis、PostgreSQL、Elasticsearch 等仓库未依赖服务。

### 新主机覆盖必须明确的值

1. 以当前提交标记三个新镜像，避开旧 Instabox 标签；数据、媒体、上传、引擎、采集目录全部放到有容量的本地持久盘。SQLite 不放 SMB/NFS。应用与 worker 使用 1000:1000，helper 为受信任 root。
2. `ENGINE_HOST_ROOT` 精确对应 helper 的 `/managed` bind source；`ENGINE_NETWORK` 对应 Compose 创建的真实 bridge 名。helper 不创建任意网络，也拒绝错误根映射。
3. 显式设置 `COLLECTION_MEDIA_ROOTS=/media:/downloads/complete:/collection/complete:/collection-media/library`，或在最后覆盖中直接设置相同 `NAS_MEDIA_ROOTS`。否则 `compose.collection.yaml:14` 默认值会覆盖 engines 的下载/组件根。
4. `compose.collection.yaml:7`、`:9` 同时把 collection_data 卷根映射到 `/collection` 和 `/collection/complete`；后一挂载实际不是卷内 complete 子目录。沿用既有部署已采用的 bind 修正：主应用 `<root>/collection/data:/collection:ro` 与 `<root>/collection/data/complete:/collection/complete:ro`；worker `<root>/collection/data:/collection`。秘密目录与上传另行独立挂载。
5. HTTP 直连使用 `COOKIE_SECURE=false`；有 HTTPS 入口才设 true。`PUBLIC_ORIGIN` 依据真实入口/代理 Host 行为决定，不能复制旧主机 URL。
6. helper 的 Docker socket 不给 nas/worker；worker 无宿主控制端口。普通媒体和发布区默认只读；只授权明确完成子树。

### 六个额外产品

| 产品 | 固定版本 | 容器端口 | 宿主发布 | 首次配置边界 |
| --- | --- | --- | --- | --- |
| qBittorrent | 5.2.4-1 | WebAPI NET_PORT_0061；peer NET_PORT_0003 | 仅 peer TCP/UDP NET_PORT_0003 | helper 自动生成并持久保存永久凭据并真实认证；不读临时密码日志，不关闭认证。 |
| Jackett | v0.24.3065-ls36 | NET_PORT_0073 | NET_IP_0001:NET_PORT_0004 | 需要管理密码与用户有权使用的站点；0 站点显示 configuration_required，正常部署不执行关键词搜索。 |
| MoviePilot | 3.2.8 | NET_PORT_0001 | NET_IP_0001:NET_PORT_0007 | 用户完成管理员/API Key、站点用户认证、下载器、目录和媒体服务器设置。 |
| AutoBangumi | 4.0.0 | NET_PORT_0014 | NET_IP_0001:NET_PORT_0053 | 上游默认 admin/adminadmin，首次登录修改；配置下载器与 API scope 令牌。 |
| Sonarr | 4.0.20.3014 | NET_PORT_0069 | NET_IP_0001:NET_PORT_0054 | 完成 Web 鉴权、索引器/下载器/目录，取得自己的 API Key。 |
| Radarr | 7.0.3.10918 | NET_PORT_0071 | NET_IP_0001:NET_PORT_0055 | 完成 Web 鉴权、索引器/下载器/目录，取得自己的 API Key。 |

完整镜像摘要以 `internal/enginehelper/templates.go`、`internal/enginehelper/collection_templates.go` 为准。四个资源产品各有独立私密配置/缓存/数据库命名卷，共享 `/downloads` 与独立 `/data`。复制整理目标建议 `/data/library/<component>`；跨挂载不依赖硬链接或原子移动。平台只读 `/collection-media/library`，成品仍通过独立预览/导入登记。

### 无需创建主应用管理员的 Unix socket 运维入口

helper 只监听 `/ipc/helper.sock`，`service.go:180`、`:189` 设置 socket 为 root:ENGINE_GID、0660。nas 对应只读挂载在 `/run/nas-engine-helper/helper.sock`，nas 1000:1000 可以读取；连接 Unix socket 不需要对挂载目录写入。HTTP Handler 直接暴露固定协议，不要求 Cookie/Bearer/Origin。权限边界由受限 socket 挂载和 Unix 属主组承担。

nas 镜像含 curl，所以可以在主应用容器内进行只读状态和已授权的固定部署操作，无需创建主应用管理员，也不需要给 scratch helper 添加工具：

```sh
python3 -B scripts/project_env.py -- docker compose exec -T nas \
  curl --fail-with-body --silent --show-error --max-time 35 \
  --unix-socket /run/nas-engine-helper/helper.sock \
  NET_URL_0515
```

初始化 qB 与 Jackett：`POST /api/engines/initializations`，`Content-Type: application/json`，body：

```json
{"requestId":"deploy-20261212-engines","components":["qbittorrent","jackett"],"noticeVersion":"qbittorrent-5.2.4-v1","acceptNotice":true}
```

`requestId` 允许 8–80 个字母、数字、短横线、下划线（`templates.go:safeID`）；同一意图未知结果重试必须复用原 ID/完整 body。qB 要求当前 notice 与主动接受；其告知内容为文件共享及有权下载/分享。当前父任务 PRD 已记录用户明确授权全部服务部署及初始化。模板版本是 `2026-11-18.1`，引擎初始化 body 没有 templateVersion 字段（多余字段会拒绝）。

资源组件先 `GET /api/collection/components` 读取当前版本/权限，再对每个固定 component 顺序 `POST /api/collection/components/deploy`，body：

```json
{"requestId":"deploy-20261212-moviepilot","component":"moviepilot","templateVersion":"collection-2026-11-20.1","noticeVersion":"collection-storage-v1","acceptNotice":true}
```

其余 component 为 `autobangumi`、`sonarr`、`radarr`。目录告知明确允许读写受管 `/downloads` 与独立 `/data`，不接管原任务，并要求首次账号/站点/下载器配置由用户完成。

所有部署 POST 正常返回 202 `TaskResponse`，结构含 `task`、`events`、`nextSequence`、`reloadRequired`。全 helper 仅允许一个 active task，因此先等待 qB/Jackett 任务完成，再逐个部署四个组件：

- 引擎轮询 `GET /api/engines/initializations/{id}?afterSequence=0`。
- 组件轮询 `GET /api/collection/components/tasks/{id}?afterSequence=0`，不能拿组件 ID 走引擎任务路由。
- 后续 afterSequence 使用响应 nextSequence；HTTP 200 只证明读取成功，必须看 task.state，`completed` 成功，`failed`/`interrupted` 保留证据后处理。请求有序，禁止并发重叠轮询。
- 重试原失败任务 `POST <原任务路由>/{id}/retry` body `{requestId:<新的安全ID>,revision:<原任务当前修订号>}`，仅重试失败步骤；不重置成功数据或凭据。
- 容器已停止时使用对应 `POST /api/engines/{component}/start` 或 `POST /api/collection/components/{component}/start`，body 同样含 requestId/revision，不重新部署缺失资源。
- 需要停止时先执行运行中 helper 的 `/nas-engine-helper stop-all` 并等待成功，再 Compose stop；不能单凭 Compose stop 推断动态六产品都已停。

### 健康检查与事实边界

- nas：`GET /healthz` 必须 200；Dockerfile HEALTHCHECK 每30秒检查数据库初始化后的服务。独立核对前端当前资源与源码/镜像身份。默认首次主应用管理员仍为空，可让用户稍后自行创建。
- helper：`GET /api/engines` 的 helper=ready，资源 `GET /api/collection/components` 同样读取实际归属/匿名探针状态；GET 不创建或认领卷。
- qB：helper 使用永久凭据实际登录并检查 v5.2.4（`health.go:57`）；仅容器 running 不足。
- Jackett：使用既有32位 ASCII 字母数字 API Key 做 Torznab `t=indexers&configured=true` 发现（`health.go:112`）；不执行关键词 query。
- MoviePilot：`/api/v1/system/global?token=moviepilot`，必须 success=true 且 BACKEND_VERSION 3.2.8（`collection_health.go:19`）。
- AutoBangumi：`/health`，status=ok、db_ok=true、version=4.0.0（`:NET_PORT_0056`）。
- Sonarr/Radarr：`/ping`，JSON status=OK（`:NET_PORT_0052`）。
- worker：`/healthz` 不认证；`/v1/capabilities` 必须用私有 token 的 Bearer 认证，检查 web/jmcomic/uav 可用及真实版本（`internal/collectionworker/service.go:248`、`:292`）。命令输出不能泄漏 token。remote 在缺少来源/rclone 配置时不可用属于正常未配置事实。
- 四个资源产品匿名探针通过后的 readiness 仍为 configuration_required；不能把容器运行当成平台 API 已连接。不要从配置卷/容器日志提取资源产品密钥自动关联，也不伪造站点账号。完成目录导入、真实 BT peer/载荷、真实站点搜索/获取、长视频吞吐须独立验收。

## External references

本轮未进行外部检索。固定版本与摘要来自仓库已确认模板及其原始研究：`.trellis/tasks/archive/2026-11/11-20-collection-component-install/research/official-deployment.md`（如需复核上游支持/架构，应针对主机实际架构检查镜像 manifest）。当前执行主机的 Docker/Compose 版本及镜像架构尚待父任务远端核验。

## Related specs

- `.trellis/workflow.md`
- `.trellis/spec/backend/engine-bootstrap-contract.md`
- `.trellis/spec/backend/collection-component-contract.md`
- `.trellis/spec/backend/collection-contract.md`
- `.trellis/spec/guides/private-connection-records-guide.md`
- `.trellis/tasks/archive/2026-12/12-12-oracle-auto-compose/prd.md`

## Caveats / Not Found

- Codegraph MCP 已由父代理确认本项目未初始化，本次采用 rg/文件读取，未创建索引。
- 未连接目标主机，未构建、拉镜像、创建容器、初始化管理员或配置站点；此文只证明本地部署契约，不是远端部署成功证据。
- Go 镜像声明 1.27.4；go.mod 要求 1.26.0。是否能取得模板指定构建镜像应由真实 registry/构建核验，不能仅凭本地 Go 成功假定 Dockerfile 构建成功。
- 安装/访问资源产品的业务账号不属于凭空可推导配置；即使全部容器启动完成，也需要用户提供或创建其站点/API 账号。
- 真实 SSH 连接值只允许在本地忽略记录，本文及后续证据统一引用 `ssh instabox`。

> `NET_` 网络端点与来源见[本地记录](../../../../../local/markdown-network-endpoints.md)。
