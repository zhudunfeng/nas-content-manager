# deploy: remote docker nas

## Goal

将当前仓库的 NAS Content Manager 完整构建并部署到用户指定的远程 Docker 主机，所有应用数据和媒体映射信息集中放在 `/data/home/software/nas`，部署完成后提供可核验的容器、健康检查和访问信息。

## What I already know

* 用户指定 SSH 目标通过 `ssh instabox` 访问；真实主机、端口和用户名仅保存在 Git 忽略的 `.trellis/local/instabox-connection.md`，不写入 PRD 或提交说明。
* 项目默认使用根目录 `compose.yaml` 构建单个 `nas` 容器，容器端口为 NET_PORT_0002，运行用户为 UID/GID 1000:1000。
* Dockerfile 会在镜像内构建 Vue 前端和 Go 后端，并内置 FFmpeg/ffprobe；不需要单独安装数据库或 Redis。
* 默认 Compose 使用命名卷；本次需要用远程目录绑定挂载覆盖 `/data` 与 `/media`。
* 远端 `/data/home/software/nas` 当前为空，远端已有 nginx 占用 8888，未占用 8090。

## Assumptions (temporary)

* 完整部署包含主应用、私有引擎助手、带漫画/视频插件的采集执行端；qBittorrent、Jackett 和四种资源组件保留项目现有网页主动授权安装入口，不预设第三方账号或站点。
* 使用全新的远端 `data` 目录，不复制本机开发数据库、账号和媒体索引。
* 远端 `/data/home/software/nas/media` 作为默认媒体根；用户可在部署后把媒体放入此目录或调整挂载配置。
* 用户已提供 8090 对应 HTTPS 入口：NET_URL_0419；容器保留内部 HTTP，设置安全会话 Cookie。

## Requirements

* [x] 部署主应用、引擎助手和含 JMComic/UAV 依赖的采集执行端，保留全部合并媒体根和只读边界。
* [x] 管理员由用户在网页自行创建；以用户 2026-12-07 最新选择为准，不自动初始化账号或生成密码。
* [x] 将可构建项目内容复制到远端 `/data/home/software/nas`，排除本地缓存、Git 元数据和构建产物。
* [x] 创建 `/data/home/software/nas/data`、`/data/home/software/nas/media` 并保证容器 UID/GID 1000 可写数据目录、可读媒体目录。
* [x] 生成带中文解释的 Compose 覆盖配置，明确将宿主目录映射到容器 `/data` 和 `/media`。
* [x] 使用 `docker compose up -d --build` 构建并启动服务，避免删除既有 Docker 卷或容器。
* [x] 记录实际容器状态、镜像、挂载、健康检查和 HTTP 响应作为部署证据。
* [x] 保留可重复执行的远端启动/停止命令和访问地址。
* [x] 修复平台将 Host 改写为回环地址时的首次设置误拦截，显式配置唯一公网来源，保留跨站写入防护；不重放用户凭据。

## Acceptance Criteria

* [x] 通过用户提供的 HTTPS 公网入口验证健康、网页和首次设置状态，不在验证中创建账号。
* [x] 实际检查助手 Unix socket 和采集执行端健康/固定依赖，保留需要账号或站点配置的后续事项。
* [x] 远端 `docker compose config --quiet` 通过。
* [x] 远端 `nas` 容器处于运行状态，健康检查为 `healthy`。
* [x] 容器 `/data` 映射到 `/data/home/software/nas/data`，容器 `/media` 映射到 `/data/home/software/nas/media`。
* [x] 远端 HTTP `NET_URL_0420` 返回成功，且宿主 8090 可访问。
* [x] 应用日志无启动失败；数据库文件在远端数据目录生成。
* [x] 公网同源空初始化请求进入参数校验，外站、错误协议和伪造代理头请求仍为 403；验证不创建管理员。

## Definition of Done

* 远端构建、启动和健康验证完成并记录命令结果。
* 本任务 summary 记录实际交付、目录映射、验证证据、限制和后续步骤。
* 不自动提交 Git；保留用户可审阅的任务与部署配置变更。

## Out of Scope

* 不自动导入本机开发数据库、账号、媒体文件或私密凭据。
* 不预先创建 qBittorrent、Jackett、MoviePilot、AutoBangumi、Sonarr、Radarr 业务实例；保留完整网页部署能力，后续需各自首次配置及用户来源凭据。
* 不改动平台既有 TLS/反向代理，不建立未提供的外部媒体挂载。

## Technical Notes

* 相关配置：`compose.yaml`、`Dockerfile`、`.env.example`、`README.md` 的 Docker Compose 部署章节。
* 相关验证规范：`.trellis/spec/backend/runtime-contract.md`、`.trellis/spec/backend/baseline-contract.md`、`.trellis/spec/guides/archive-retrospective-guide.md`。
* 远程部署目标验证必须与本机离线 Compose 解析分开记录，不能用本机构建结果代替目标机验收。

> `NET_` 网络端点与来源见[本地记录](../../../../local/markdown-network-endpoints.md)。
