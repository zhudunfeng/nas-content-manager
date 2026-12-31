# ADUN003 VS Code 网页服务部署

## Goal

在 ADUN003 的 `/opt/vscode` 以独立 Docker Compose 项目部署浏览器开发环境，代码、配置与扩展直接保存于 `/mnt/data/vscode_data`，通过 `NET_URL_0539` 使用。

## Requirements

- 使用适配现有实例架构的固定版本及摘要镜像；浏览器端实现采用维护中的 code-server。
- 真实数据盘 UUID 必须正确；直接绑定独立数据目录，禁止缺盘时自动创建宿主目录。
- 登录认证与 HTTPS 必须开启；随机独立访问凭据仅存服务器私密文件和本机忽略目录，最终交付用户。
- 复用现有 Caddy 和 80/443；保留 NAS、MoviePilot、n8n 等既有服务与配置。
- 检查或配置 Cloudflare DNS；不新开 Chrome 窗口。SSH 统一使用 `ssh instabox` 和本地连接记录。
- 配置容器自动恢复、有限日志，提供维护与回退说明，不重启实例作为默认动作。

## Acceptance Criteria

- [x] `/opt/vscode` 存在可维护 Compose 配置，实际镜像、网络、权限与预期一致。
- [x] 代码与运行数据全部直接绑定 `/mnt/data/vscode_data`，容器用户能读写。
- [x] 匿名访问要求登录；正确密码能访问编辑器和 WebSocket，错误密码被拒绝。
- [x] 公网域名 HTTPS 与静态资源正常，HTTP 跳转正确。
- [x] 重建本服务后数据与配置保留；其他服务未发生意外变化。
- [x] 证据、维护回退文档及长期部署约束更新；无私钥、密码或真实 SSH 连接值进入受跟踪材料。

## Decisions / Boundaries

用户已明确部署方式、目录和域名，常规技术选择由执行方完成。只提供本服务工作区；不默认挂载 Docker socket、NAS 业务目录或宿主根目录。源码仓库克隆、扩展安装与开发环境定制由用户后续使用时决定。

## Research References

- `research/code-server.md`：镜像、认证、代理与持久化约束。

## Verification / Rollback

先记录旧容器基线并校验候选代理配置；只操作独立 Compose 项目和必要的 Caddy 容器。代理变更保留服务器私有备份，回退需确认配置指纹，保留 VS Code 数据。

> `NET_` 网络端点与来源见[本地记录](../../../../local/markdown-network-endpoints.md)。
