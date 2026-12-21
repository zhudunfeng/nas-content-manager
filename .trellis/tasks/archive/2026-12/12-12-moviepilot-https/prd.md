# MoviePilot HTTPS 域名入口

## 用户授权与目标

用户要求为`moviepilot.adun01.ccwu.cc`增加域名代理，后端为既有MoviePilot宿主19130入口。沿用已部署Docker Caddy与自动证书，保持NAS入口、MoviePilot固定助手模板、账号数据及其他产品不变，只使用已有Chrome窗口。

## 已知事实与方案

- 已有Cloudflare DNS页观察到moviepilot A记录，目标与nas相同且Proxied开启，无需修改DNS。
- 标准80/443已由Caddy提供，Cloudflare为Full (strict)。
- 核对当前19130映射及容器网络后，使用实际可达的同一MoviePilot后端；如果现有共享Docker网络可达，优先通过固定容器DNS和内部端口访问，避免绕公网或新增云规则。
- 先保存实际配置和容器身份，校验候选Caddyfile，通过后仅重建nas-https，保留证书卷；失败恢复本次配置前备份。

## 验收

- [x] 核对19130映射、实际后端、网络和DNS，保存脱敏基线。
- [x] 增加持久Caddy站点并校验，应用后仅代理容器身份改变。
- [x] 域名有效证书、Cloudflare入口MoviePilot页面及15份首页引用静态资源通过，原NAS健康正常。
- [x] 已有Chrome空白标签导航后显示域名登录页；未输入凭据、登录或执行业务下载，未更改产品设置。
- [x] 保存最终配置、证据、维护/回退与限制，不自动Git提交或归档。

## 实际证据

`host-before.json`、`deployment.json`、`verification.json`、`deploy/Caddyfile`与`summary.md`。浏览器验证为`https://moviepilot.adun01.ccwu.cc/#/login`显示MoviePilot v3.2.8登录表单；仅复用已有标签，没有创建Chrome窗口。

## 来源

`.trellis/spec/backend/runtime-contract.md`、`.trellis/spec/backend/collection-component-contract.md`、`../12-12-cloudflare-nas-https/summary.md`、`../12-12-oracle-admin-ingress/summary.md`。真实SSH值仅在忽略的`.trellis/local/instabox-connection.md`，所有记录使用`ssh instabox`。
