# OCI n8n deployment delivery

## Actual delivery

2026-12-12 已通过 `ssh instabox` 在 `/opt/n8n` 部署独立Compose项目，固定官方ARM64镜像：n8n3.5.6、同版本外部runners、PostgreSQL18.7。应用使用非超级数据库角色、独立数据卷和服务器root私密配置。既有Caddy增加专属 `n8n_proxy` 网络和独立域名站点；Cloudflare已有登录窗口中创建 `NET_HOST_0054` A记录并开启Proxied，目标与现有NAS源站一致。沿用现有Full(strict)和80/443入口，没有新增OCI规则或公开内部端口。

入口为 `NET_URL_0492`。主应用、broker和执行器健康正常；原有其他十个容器ID和镜像不变，NAS及MoviePilot真实Cloudflare入口正常。既有Caddy被有限重建，镜像、发布端口和证书卷保留；现在共14个运行容器。

用户明确选择自行创建管理员。注册页面和owner注册API受独立访问口令保护，用户名 `setup`，明文仅保存在忽略文件 `.trellis/local/n8n-bootstrap.txt`，本机ACL限定当前用户；服务器Caddy只注入bcrypt哈希。它不是n8n账号。正常登录与Webhook不受这道bootstrap保护。根页面SPA会显示注册表单，实际注册写请求仍必须通过保护。

## Acceptance evidence

- `images.json`、`deploy/images.env`：实际拉取并固定的官方ARM64镜像摘要。
- `host-before.json`、`proxy-deployment.json`：11个旧容器基线、原代理文件、Caddy候选校验、其他十容器身份/镜像不变。
- `start.json`：n8n和PostgreSQL健康、运行器运行且无宿主端口；运行器没有Docker健康探针，未把Compose显示的Healthy当作独立健康证据。
- `verification.json`，2026-12-12T15:39:12Z：实际版本3.5.6，数据库18.7及200张业务schema表，应用角色无superuser/createdb/createrole；主存活/就绪、独立runner5680与broker5679均200。
- 同份证据：源站证书正常CA验证通过，SAN正确，Let’s Encrypt YE1，2027-03-12到期；真实Cloudflare页面及9份引用JS/CSS字节一致；原NAS及MoviePilot健康。
- 同份证据：canonical、尾斜线、大小写、编码及双斜线owner注册API匿名POST均401；携访问口令的源站和Cloudflare空注册POST均400，之后仍待owner注册。认证的注册页面200、匿名直接注册页面401。
- `persistence.json`，2026-12-12T15:36:30Z：强制重建n8n后同镜像、同环境键值、同卷、同设置文件指纹、同PostgreSQL控制标识，数据库就绪恢复。第一次验证错误地比较Docker环境数组顺序；修正为键值映射后实际记录显示顺序变化而键值完全相同，未修改任何业务配置。
- 浏览器：复用已有Chrome窗口中的n8n GitHub标签，根页面跳到 `/setup`，可见Email/FirstName/LastName/Password与Next。未新开窗口、填写个人资料、管理员密码或提交注册，保留该交付标签。
- `research/check-report.md`：独立静态审查；语法和配置约束通过，无阻塞项。实际健康、路径保护、临时明文清理由主代理完成。

## Reusable decisions and constraints

独立产品用独立Compose/数据库/卷，不加入固定助手模板。PG18数据目录必须明确落入所挂卷。n8n3.x应使用当前 `N8N_WEBHOOK_URL`、匹配版本外部运行器；不要复制已弃用开关或额外部署privileged AI sandbox。加密钥一经初始化必须保留。

本站转发头归一化为可信一跳，应用使用 `N8N_PROXY_HOPS=1`，代价是只记录Cloudflare对端IP。需要真实客户端归因时另行设计可信CIDR和链路，不可直接信任外部伪造XFF。匿名设置不公开版本/完整URL，验收使用CLI和环境字段白名单。

长期规则已写入 `.trellis/spec/backend/runtime-contract.md` 的独立n8n场景。本任务 `deploy/Caddyfile` 与 `deploy/compose.https.yaml` 为当前完整代理审阅副本；之前MoviePilot任务副本仍是其历史快照。

## Rollback and unfinished acceptance

维护和回退见 `maintenance.md`。代理原文件备份在服务器 `.runtime/deploy/n8n-20261212/`；有后续修改时只按差异移除本次站点和网络，禁止盲目覆盖。停用n8n可stop独立项目，保留全部卷、密钥和NAS证书数据。

部署完成，管理员账号由用户自行创建；SMTP未配置，未执行真实工作流、第三方账号连接、Code业务任务或WebSocket会话验收，也未建立定时备份。现有业务数据不受本次部署修改。未Git提交或归档。

来源：本任务PRD、research、deploy及JSON证据，`.runtime/deploy/n8n-20261212/` 运维脚本，`.trellis/tasks/archive/2026-12/12-12-moviepilot-https/summary.md`，`.trellis/spec/backend/runtime-contract.md`。

> `NET_` 网络端点与来源见[本地记录](../../../../local/markdown-network-endpoints.md)。
