# NAS 双域名交付与验收

## 实际交付

- 用户自行完成两个 DNS 记录；独立查询确认 `NET_HOST_0068`、`NET_HOST_0069` 已通过 Cloudflare 解析。
- 已在服务器 `/opt/nas-content-manager/deploy/Caddyfile` 追加两个独立 HTTPS 站点，均反代 `nas:NET_PORT_0002`，保留别名地址栏；HTTP 308 到各自 HTTPS，路径与查询参数保留。
- 仅重建 `nas-https`，保留原固定镜像、网络、NET_PORT_0006/NET_PORT_0010 端口和证书卷；原 NAS、MoviePilot、n8n 配置保持原文。其余 13 个容器 ID、镜像、环境映射、挂载和端口未变，14 个容器均在运行。
- 未改变应用镜像、`NAS_PUBLIC_ORIGIN`、Secure Cookie、Compose 覆盖、`.env` 或业务数据；未创建账户、会话或发起下载。

## 可复用决策

主应用目前只接受一个完整公网 Origin。为避免部署无关产品改动，每个新站点先校验整个 Origin 头集合，再仅将精确合法的本站 HTTPS 来源转换为现有 canonical 来源。缺失头保持缺失；重复、空值、错误协议/端口及跨域请求先拒绝；Fetch Metadata 继续由应用检查。不要清空唯一公网来源或无条件改写 Origin。

线上 Caddy v2.11.9 的头占位符合并全部字段值；普通 header 匹配器只需任一字段匹配，不能证明唯一性。执行顺序和实际重复头预检是必要边界。规则已写回 `.trellis/spec/backend/runtime-contract.md` 的附加 NAS 域名场景。

## 验证证据

- `before.json`：脱敏基线；`dns.json`：独立 DNS 与现有版本。
- `preflight.json`：实际固定镜像语法校验和未发布端口的临时容器中 48 项来源用例通过，生产 Caddy 当时未变化。
- `deployment.json`：只重建代理，其他 13 容器保持，最终 Caddy SHA256 `17757b7b6dddc21d70a35034cc814a30a811947e7b21917a4683e1104dfdfe06`。
- `verification.json`：三个 NAS 域名均正常 CA/SNI 校验证书、真实 Cloudflare 健康 200、首页与现有 8090 后端一致，JS/CSS 摘要一致；新域名 HTTP 跳转正确；匿名受保护接口 401；共 165 项发布后来源检查通过。原 MoviePilot 首页和 n8n readiness 200，n8n 四种初始化路径仍为 Basic 认证 401。
- `check.md`：独立审核与 Python 3.8 语法/适用静态检查通过。未改 Go/Vue，因此未运行或声称全量产品测试。

## 踩坑与运维约束

- 必须读取实时完整 Caddy，旧任务副本可能没有 n8n。`admin off` 需校验后重建；原子替换后的单文件 bind 不能依赖 restart 更新。
- 本次物理网络接口编号已变化，按当前连接识别；不把旧接口号当作稳定配置，不更改全局路由。
- 现有 Chrome 无 CDP；用户自行添加 DNS 后通过真实公网验收完成，无需新开 Chrome 或导出浏览器会话。
- SSH 使用 `ssh instabox`；真实连接值仅在忽略文件 `.trellis/local/instabox-connection.md`。

## 回滚与后续

服务器私有基线位于 `/opt/nas-content-manager/.runtime/deploy/nas-alias-20261214/`，包含 `Caddyfile.before`、`Caddyfile.candidate`、Compose 和环境备份；不带出主机或纳入 Git。回滚前必须确认当前 Caddy 仍为本轮 candidate，避免覆盖后续人工修改，再恢复 before、校验并仅重建代理。详见 `maintenance.md`。

真实凭据登录和媒体业务未测试；各域名使用原账号但 host-only cookie 需要分别登录。无已知配置阻塞。没有 Git 提交或任务归档。

## 来源路径

`prd.md`、`research/origin.md`、`deploy/aliases.caddy`、`check.md`、`{before,dns,preflight,deployment,verification}.json`，以及上述 runtime contract。临时审阅脚本在忽略目录 `.runtime/deploy/nas-alias-20261214/{deploy,verify,invoke,remote}.py`。

> `NET_` 网络端点与来源见[本地记录](../../../../local/markdown-network-endpoints.md)。
