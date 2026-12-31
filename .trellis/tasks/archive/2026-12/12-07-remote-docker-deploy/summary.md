# Instabox Docker 部署交付记录（2026-12-07）

任务在验收后进入 review，尚未提交 Git 或归档。本记录依据实际远端及公网结果，不以任务状态代替交付证据。

## 实际交付

- 已部署主应用、私有 Unix socket 引擎助手、内置漫画/视频插件的采集执行端，重启策略均为 `unless-stopped`。公网 HTTPS 入口为 `NET_URL_0419`。
- 所有应用持久映射均位于 `/data/home/software/nas`。`data` 读写、默认 `media` 只读，下载完成区、资源库、采集完成区及连接目录沿用最小只读授权。仅助手持有 Docker socket。完整映射和运维命令见 `deploy/compose.instabox.yaml`、`deploy/NET_HOST_0050`、`docs/instabox-deployment.md`。
- qBittorrent、Jackett、MoviePilot、AutoBangumi、Sonarr、Radarr 保留网页主动初始化入口，尚未安装业务实例。采集 local/web/JMComic/UAV 已由生产能力接口实际探测可用；rclone 缺少使用者远程配置。
- 管理员仍由使用者在网页创建。部署及验证没有复用消息中的凭据，也没有初始化账号。最终 SQLite 只读检查为 schema8、users=0、quick_check=ok。

## 可复用决策与踩坑

1. 采集 Docker 构建复制完整 `internal/` 依赖闭包，避免逐包 COPY 遗漏。Python 虚拟环境使用 `--copies`，因为生产工具会规范化解释器路径，符号链接会绕过已安装依赖环境。来源：`Dockerfile.collection-worker` 与 `.trellis/spec/backend/collection-contract.md`。直接桥接诊断通过不能代替生产能力接口验收。
2. 已实测 Instabox 把 Host 改写为 `NET_IP_0001:NET_PORT_0002`，导致原 NET_HOST_0030 比较误拒绝。新增严格的 `NAS_PUBLIC_ORIGIN`，部署显式指定唯一 HTTPS 来源，完整比较协议/域名/端口；默认保留直连 Host 与无 Origin CLI 兼容，始终拒绝 cross-site，绝不自动信任 Forwarded 头。来源：`research/proxy-origin.md`、`internal/app/request_origin.go`、`internal/app/config.go`、`internal/app/server.go`。长期规则已回写 `.trellis/spec/backend/runtime-contract.md`、`docs/api.md` 与 README 参数表。
3. GET 健康和页面渲染不能证明写请求通过代理。保留 `scripts/verify_origin.py`，以空 JSON 核验生产参数校验入口；同时使用真实浏览器原生 fetch。独立复核收紧为准确 400/403 错误，并补充错误端口、userinfo、空来源。来源：`research/origin-review.md`。
4. 最初核心回归因漏传显式 FFmpeg/ffprobe 路径而 blocked，未算通过。补齐绝对路径后在新的隔离目录完成 44 项回归。原失败清单保留于 `.runtime/verify/instabox-origin-core-20261207/run-manifest.json`，通过清单见 `core-regression-evidence.json`。

## 验证证据与边界

| 检查 | 实际结果与来源 |
| --- | --- |
| Docker 构建 | 三镜像实际远端构建，含 Vue 严格类型/生产构建、Linux Go 编译；来源修复再次构建主镜像，远端 `.runtime/deploy/public-origin-build.log` |
| 目标运行 | 62 项通过，容器/挂载/权限/媒体根/端口/健康/助手/依赖/数据库；`deployment-evidence.json` |
| HTTPS 来源边界 | 15 场景32断言通过，同源空请求准确400、外站/非法来源/伪造头准确403，无Cookie、设置状态不变；`public-origin-evidence.json` |
| 真实 Edge | 1440×1000、390×844，资源与首屏正常、原生空 setup fetch 准确400，未创建账号；`public-browser-evidence.json` |
| 临时 Go 行为 | 61项通过，日志 `origin-unit-evidence.txt`；独立语法3项通过，`research/origin-review.md`；生成的单测源码均已删除 |
| 本机应用回归 | 真实隔离来源32项、五媒体核心44项通过；`research/origin-review.md`、`core-regression-evidence.json` |
| 工程检查 | 全包 go vet、go build、go test、gofmt、Python AST、Trellis上下文和diff检查通过；最终空Go单测套件只算包编译 |
| 最终来源一致性 | 逐文件SHA-256与活动环境核对，`source-check.json`；远端原件 `.runtime/deploy/source-check.json` |

主应用镜像身份为 `sha256:de4b902bd536820de477ebfaa9e9dacb5216d5ff1a8ab08a6b11224a196faf0d`，原主镜像以 `nas-content-manager:instabox-20261207-before-origin` 保留。助手和采集执行端保持原容器及镜像身份，既有 nginx 继续运行。完整镜像、容器和挂载身份以 `deployment-evidence.json` 为准。

## 未执行事项与下一步

- 使用者刷新公网网页并自行创建管理员，再按需配置媒体库、远程来源和动态资源实例。真实用户账号创建与登录流程未在生产中代办。
- 未验证真实站点登录/搜索、BT载荷、远程rclone、大影片解码/吞吐/内存和物理NAS存储特性。工具就绪、协议fixture和隔离媒体回归不证明这些目标。
- 修改已保留供审阅，用户确认后自行提交；如需归档，按现有回顾规范保留本记录和证据，再执行 `task.py archive --no-commit`。

> `NET_` 网络端点与来源见[本地记录](../../../../local/markdown-network-endpoints.md)。
