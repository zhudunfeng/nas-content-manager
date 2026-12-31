# 修复 Cloudflare NAS 域名 HTTPS 回源

## 授权与目标

用户要求分析 Cloudflare DNS 页面代理域名不生效原因，并追加授权发现错误可直接更改。只处理 `NET_HOST_0052` 对应既有部署的域名入口，保留账号数据、产品服务及之前管理入口，不创建新的登录窗口。

## 已观察事实

- 已有Chrome登录会话中的A记录为nas，内容与授权目标主机一致，Proxied开启。
- `NET_URL_0485` 显示Cloudflare522；SSL/TLS Overview当前为自动Full。
- 既有部署NAS发布HTTPNET_PORT_0002；DNS记录不携带应用端口。需要实际核对宿主NET_PORT_0006/NET_PORT_0010、云入站及证书。

## 实施与验收

- [x] 核对当前服务器入口、云NSG、域名公开解析，保存原因证据。
- [x] 添加持久Docker HTTPS反向代理与域名证书，只新增必要80/443入口，保留此前已授权规则。
- [x] 显式配置NAS_PUBLIC_ORIGIN为域名HTTPS来源、Cookie Secure开启，保留数据库与其他服务身份。
- [x] 经Cloudflare的健康、首页、冻结前端摘要、同源/跨站写入边界、浏览器页面验证通过。40份静态文件精确摘要一致，首页仅已知Analytics脚本插入及空白转换；32项来源断言通过。已有浏览器会话由用户登录后显示内容页，自动化未使用凭据或创建会话。
- [x] 记录实际Cloudflare配置、回退、限制及Caddy维护命令；不提交或归档。

## 实际交付证据

- `summary.md`：原因、交付、复用决策、验证与限制。
- `oci-network-before.json`、`oci-network-after.json`、`oci-network-final.json`：实际VNIC/NSG关联及80/443规则回读。
- `docker-after.json`、`https-verification.json`、`origin-check.json`、`final-check.json`：部署保留边界、真实Cloudflare入口、证书、资源与配置健康复查。
- `deploy/Caddyfile`、`deploy/compose.https.yaml`：服务器实际配置的脱敏审阅副本。
- `maintenance.md`：实例中修改Caddy的命令与回退。

## 来源

- `.trellis/spec/backend/runtime-contract.md`：域名来源、Secure Cookie、代理写入边界及OCI公网入站契约。
- `../12-12-oracle-auto-compose/summary.md` 与 `../12-12-oracle-admin-ingress/summary.md`：此前部署与运维边界。
- Cloudflare官方Full模式、网络端口与522文档；Caddy官方自动HTTPS与reverse_proxy文档。

真实SSH连接值只在忽略的 `.trellis/local/instabox-connection.md`，所有可跟踪记录仅使用 `ssh instabox`。

> `NET_` 网络端点与来源见[本地记录](../../../../local/markdown-network-endpoints.md)。
