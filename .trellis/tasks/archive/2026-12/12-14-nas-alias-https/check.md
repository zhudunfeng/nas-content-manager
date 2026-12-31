# NAS 双域名独立检查

## Findings (fixed)

未发现需要审查代理修改的阻塞问题；未改动实施代理的脚本或配置。实施稿已经按挂载目标、环境键值映射比较容器配置，避免数组顺序变化造成误报。

## Findings (not fixed)

无阻塞问题。下方保留发布前审查，发布后结论依据实际 `verification.json` 单独列出。

## 检查依据与结论

- 已读取本任务 `prd.md`、`check.jsonl` 指向的规范、`research/origin.md`，并核对 `internal/app/request_origin.go` 与 `internal/app/auth.go` 的实际路径。
- `deploy/aliases.caddy` 的两个站点均使用显式 `route` 顺序：先拒绝存在但全值不完全等于本站 HTTPS 来源的 Origin，再条件转换唯一合法来源，最后代理至 `nas:NET_PORT_0002`。缺失 Origin 不注入；Host、Cookie 与 Fetch Metadata 不改写；其他站点采用原配置全文保留。
- `deploy.py` 不修改应用、Compose 覆盖或 `.env`。候选用原 Caddy 镜像校验；预检容器只连接现有私网，不发布宿主端口，不持有业务数据或证书卷；退出时清理本轮临时容器。
- 来源探测仅发送 `/api/setup` 的空 JSON；实际处理路径在用户名参数校验处返回 400，不能创建账号，不消耗登录次数。错误来源必须返回 403 和预期中文错误文本。
- 发布前核对配置及容器基线；原子写入前再次比较 Caddy 内容；仅重建 `nas-https`，保留镜像、端口、网络与证书挂载。回退只接受当前文件仍为本轮候选或原基线，拒绝覆盖后续人工修改。
- 完整 Docker 配置与 n8n 哈希仅留在服务器私有内存/文件，导出证据采用公开字段白名单。仓库记录只使用 `ssh instabox`。

## Verification

- Lint：适用的 Python 语法、尾随空白、方法文档/入参出参类型完整性检查通过；`git diff --check` 通过。既有 `.codegraph/daemon.pid` 的 CRLF 提示与本任务无关，未改动。
- TypeCheck：本轮为临时 Python 运维脚本及 Caddy 配置，仓库没有为其配置独立静态类型检查器；已逐方法审阅类型并通过 Python 3.8 语法解析和不执行编译，未声称运行 mypy/pyright。
- 本地检查覆盖 `.runtime/deploy/nas-alias-20261214/` 中 `deploy.py`、`verify.py`、`dns.py`、`inventory.py`、`invoke.py`、`remote.py` 六个文件；通过项目环境包装执行，不生成字节码缓存。
- 已独立读取父代理采集的 `preflight.json`：实际 Caddy v2.11.9 候选校验通过，两个别名各 24 项来源用例均符合预期，含空头、重复合法/非法头的两个顺序、双合法头、合法加空头、跨站 Fetch Metadata、错误协议/端口与伪造代理头；`productionCaddyUnchanged=true`。
- 未修改 Go/Vue 产品代码，因此未运行或声称运行全量 Go/前端测试。未使用真实凭据登录，未创建会话或执行业务任务。

发布前结论：允许父代理执行默认 `deploy`，随后必须完成正常 CA/SNI 校验、公网 Cloudflare 健康/前端资源、原域名及 MoviePilot/n8n 保护、其他 13 个容器身份/环境/挂载不变的验收，再报告上线完成。

## 发布后证据复核

- 已独立解析 `deployment.json` 与 `verification.json`，两者均 `passed=true`，Caddy 最终 SHA256 与交付总结一致：`17757b7b6dddc21d70a35034cc814a30a811947e7b21917a4683e1104dfdfe06`。
- 来源计数复算正确：预检为两个别名各 24 项，共 48 项；发布后原域名源站/公网各 23 项、两个别名源站/公网各 24 项、直连 8090 共 23 项，合计 `23×2 + 24×2×2 + 23 = 165` 项，全部符合期望。
- 三个 NAS 域名均通过源站正常 CA/SNI 及真实 Cloudflare 健康验证，首页匹配后端，各自两份 JS/CSS 资源摘要一致，匿名受保护接口均为 401。两个别名的源站及公网 HTTP 均为 308，并保留本域名、路径与查询参数。
- 只有代理重建，其余 13 个容器的 ID、镜像、环境映射、挂载及端口保持；全部容器运行，证书挂载保留，Compose 覆盖及 `.env` 未变化，账号状态未变化。
- 原 MoviePilot 首页与 n8n readiness 为 200；n8n 四种初始化路径仍受 Basic 认证保护并返回 401。未使用真实凭据登录或执行媒体业务，此限制在总结中如实保留。
- `privacy-check.json` 记录的 1840 个文件扫描通过，主机值、初始化明文口令、限定 SSH 用户及暂存内容均无匹配，私有文件被忽略且未跟踪。
- 已核对 `summary.md`、`maintenance.md` 与 runtime contract 的 additional NAS 章节，均与本轮脚本及验收证据一致，无需修改。

最终结论：本次两个 HTTPS 别名到既有 8090 的配置已具备上线验收证据，无已知阻塞。此独立复核没有操作线上、修改产品代码或扩大部署范围。

> `NET_` 网络端点与来源见[本地记录](../../../../local/markdown-network-endpoints.md)。
