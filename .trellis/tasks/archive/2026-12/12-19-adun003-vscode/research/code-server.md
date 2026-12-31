# Research: ARM64 网页 VS Code 部署选择

- Query: 选择适合 ADUN003 独立 Docker Compose、持久数据盘和现有 Caddy 的浏览器编辑器，核实认证、目录、代理与健康探针。
- Scope: external primary sources + existing operational contract; no server mutation.
- Date: 客户端日期 2026-12-14；检索服务返回的页面可能包含其后的发布信息，以下明确区分。

## Findings

### 方案与选择

| 方案 | 官方资料确认的行为 | 本任务判断 |
|---|---|---|
| Coder code-server | 官方镜像 `codercom/code-server` 支持 amd64/arm64；内置密码登录；默认8080 | 推荐：直接使用上游镜像，配置与诊断路径清晰 |
| LinuxServer code-server | `NET_HOST_0071/linuxserver/code-server` 支持 arm64；提供 PUID/PGID、PASSWORD/HASHED_PASSWORD、/config、8443 | 可选：若希望与现有 LinuxServer 容器保持一致，可用其包装；不应混用上游配置路径 |
| Gitpod OpenVSCode Server | Docker 默认使用 `--without-connection-token`；启用令牌需覆写 entrypoint 或添加对应参数 | 可选：更接近最小上游 VS Code，但本任务仍需配置公网认证；因此不优先 |

来源：[Coder 安装文档](../../../../../local/markdown-network-endpoints.md#net_url_0540)、[LinuxServer 镜像文档](../../../../../local/markdown-network-endpoints.md#net_url_0541)、[OpenVSCode Server README](../../../../../local/markdown-network-endpoints.md#net_url_0542)。这是针对当前宿主及用户要求的工程判断，不是独立性能比较。

### 固定版本与架构

- 可选固定版本：`codercom/code-server:4.150.0`。其上游 `v4.150.0` 发布页显示 12月10日发布，Code 版本1.150.0，源码提交前缀 `1728082`。对应 Dockerfile 明确存在。
- 检索到的最新发布页还显示 v4.151.1（12月17日），晚于客户端日期；本研究不将其称为客户端日期的最新版本。
- 正式部署必须在远端实际 `docker pull` 成功后记录 RepoDigest、实际 ARM64 平台和 `code-server --version`，再把 Compose 固定为摘要；发布页与 Dockerfile 本身不能证明 registry 当前一定有该tag。
- 本机公开 Docker Hub tag API查询遇到 TLS 证书过期校验失败，未关闭证书检查。因此**registry tag可拉取性与摘要仍由实际部署验收确认**。

来源：[v4.150.0 release](../../../../../local/markdown-network-endpoints.md#net_url_0543)、[固定版本 Dockerfile](../../../../../local/markdown-network-endpoints.md#net_url_0544)、[官方 Docker 安装说明](../../../../../local/markdown-network-endpoints.md#net_url_0545)。

### 用户与持久化

- 固定版本 Dockerfile 第32–56行创建 `coder`，默认 `USER 1000`、`WORKDIR /home/coder`、入口监听 `NET_IP_0009:NET_PORT_0061`。镜像内含 fixuid 入口和 sudo；不要误以为其默认是只读沙箱。
- 官方安装例子挂载 `/home/coder/.local`、`/home/coder/.config` 和 `/home/coder/project`，并允许指定宿主 UID/GID。项目要求可映射为 `/mnt/data/vscode_data/{local,config,workspace}`，或将整个独立 home 持久化并把 workspace 放在该 home 内。
- 默认配置位于 `~/.config/code-server/config.yaml`；扩展在 `~/.local/share/code-server/extensions`，用户数据在 `~/.local/share/code-server`。持久化目录需要对实际容器 UID可写。
- 不挂宿主 Docker socket，不把 NAS数据或 SSH私钥引入工作区；宿主 `/opt/vscode` 只保留部署文件，敏感运行配置实际存数据盘。

来源：[Dockerfile](../../../../../local/markdown-network-endpoints.md#net_url_0544)、[入口脚本](../../../../../local/markdown-network-endpoints.md#net_url_0546)、[FAQ](../../../../../local/markdown-network-endpoints.md#net_url_0547)。

### 认证与代理

- `auth: password`；密码只能通过配置文件 `password` 或环境 PASSWORD传入；支持 Argon2 `hashed-password` / HASHED_PASSWORD且哈希优先。配置文件避免 Compose `$`插值；若直接写进 Compose须转义为 `$$`。
- 建议生成随机口令，只将哈希存运行配置，明文另存私密凭据交付文件。内置登录只有密码，不是用户名密码账户系统。
- 使用独立域名根路径，Caddy终止TLS并反代容器8080，保留正确Host及WebSocket升级。不要设置通配 trusted-origins，默认同源检查应保留。固定CLI的 `trusted-origins`说明明确其会关闭对应来源的origin认证检查。
- 官方指南特别指出：Cloudflare Rocket Loader会破坏nonce脚本并导致HTTP全200但白屏；仅对该主机名关闭该设置，不应关闭整个zone。实际是否启用需要检查实时Cloudflare配置或响应。

来源：[FAQ密码说明](../../../../../local/markdown-network-endpoints.md#net_url_0548)、[固定CLI src/node/cli.ts:148–158,254–258,434–439](../../../../../local/markdown-network-endpoints.md#net_url_0549)、[公网与代理指南](../../../../../local/markdown-network-endpoints.md#net_url_0550)、[Cloudflare说明](../../../../../local/markdown-network-endpoints.md#net_url_0551)。

### 验证要点

- `/healthz`无需认证，返回状态与最后heartbeat，探测本身不会刷新heartbeat；它不能代替登录、静态资源或真实WebSocket验收。
- 正确密码登录、错误密码拒绝、匿名编辑器保护、同源WebSocket成功、不同来源拒绝分别验收。
- 固定镜像重建后检查代码样本、用户配置和扩展目录仍在同一数据盘；对既有容器记录身份和启动时间，验证只有必要的代理变更。

来源：[FAQ healthz](../../../../../local/markdown-network-endpoints.md#net_url_0552)；验证方案为本任务推导。

## Files found / Related specs

- `.trellis/spec/backend/oci-storage-contract.md`：新服务仍需真实UUID挂载校验与禁止缺盘目录回落；直接绑定实际数据位置。
- `.trellis/tasks/archive/2026-12/12-19-adun003-vscode/prd.md`：本次明确目录、域名与既有服务边界。
- `.trellis/tasks/archive/2026-12/12-14-nas-alias-https/summary.md`：实时Caddy为准；原子替换的单文件bind需要有限重建代理，不能靠restart假定读到新inode。
- `.trellis/.current-task` 当前仍指漫画任务；按父代理显式分配仅在本任务research目录写入，未修改指针。

## Caveats / Not Found

- 研究没有访问服务器、Cloudflare账户或浏览器；DNS记录、实际镜像摘要、证书和代理配置必须以部署阶段证据为准。
- 未把公开网页的latest标签当作固定交付版本；未跳过失败的TLS验证。
- 官方安装文档的 `.config/.../config.json` 文字与FAQ的 `config.yaml`不同；采用产品实际CLI和FAQ的 `config.yaml`，不能据该处笔误生成JSON配置路径。

## Follow-up: TLS 反代后的认证 Cookie Secure 属性

- 固定 `v4.150.0` 的 [`src/node/http.ts:292–313`](../../../../../local/markdown-network-endpoints.md#net_url_0553) 中，`getCookieOptions(req, options)` 仅返回 `domain`、`path`、`sameSite: lax`、`httpOnly: true`。它没有 `secure` 字段，也未读取 `X-Forwarded-Proto` 或请求安全标记。[`routes/login.ts:89–92`](../../../../../local/markdown-network-endpoints.md#net_url_0554) 设置 Cookie 时只额外加入 `maxAge`。因此本版本不能通过配置代理头给该认证 Cookie 增加 Secure；这是固定源码检查所得结论。
- [Caddy 官方 reverse_proxy 文档的 Headers 节](../../../../../local/markdown-network-endpoints.md#net_url_0555) 支持 `header_down <field> <find> <replace>` 与 RE2 正则捕获替换 `$1`。可只在本域名的 `reverse_proxy` 块加入：

```caddyfile
# 外部入口仅使用 HTTPS，为上游认证及退出 Cookie 补充浏览器安全传输属性。
header_down Set-Cookie "^(.*)$" "$1; Secure"
```

- [Caddy v2.11.9 `modules/caddyhttp/headers/headers.go:312–333`](../../../../../local/markdown-network-endpoints.md#net_url_0556) 会对每个已有字段值单独应用替换，不会把多个 `Set-Cookie` 拼成一个，也不会在该头不存在时凭空创建 Cookie。这一替换保留原有 HttpOnly、SameSite、Path、Domain 和删除 Cookie 的到期信息。
- 该规则应只出现一次；未来上游若已设置 Secure，复查该规则。验收应覆盖公网正确密码登录、实际 Cookie 的 Secure/HttpOnly/SameSite、带 Cookie 的编辑器和 WebSocket，以及退出清除 Cookie；`/healthz` 无法证明这些行为。

> `NET_` 网络端点与来源见[本地记录](../../../../../local/markdown-network-endpoints.md)。
