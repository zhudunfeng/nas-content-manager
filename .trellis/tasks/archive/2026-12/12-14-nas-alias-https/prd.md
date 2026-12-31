# 为 NAS 增加 nas1 与 nas2 HTTPS 域名

## 目标与授权

用户要求新增 `NET_HOST_0068`、`NET_HOST_0069`，连接 OCI Docker 内现有 8090 服务。现有授权涵盖 DNS 与反向代理配置；复用已登录浏览器，不新开 Chrome 窗口。

## 已知约束

- 通过 `ssh instabox` 运维；真实连接值仅保存在忽略的 `.trellis/local/instabox-connection.md`。
- 现有 Caddy 承载 NAS、MoviePilot 与 n8n；必须读取并保留线上最新配置与 n8n 初始化保护。
- NAS 配置了唯一 `NAS_PUBLIC_ORIGIN`，需验证新域名写操作的同源保护，不允许通过无条件改写 Origin 绕过校验。
- 保留现有数据、账号、下载任务、证书卷及其他容器。仅重建确有必要的服务。
- 操作前备份，校验通过后应用；不提交 Git，不归档任务。

## 验收

- [x] 两个域名的 DNS 正确接入现有实例的 HTTPS 入口。
- [x] 两个域名能通过正常 HTTPS 到达现有 8090 应用；行为与登录/写入边界有证据。
- [x] 原 NAS、MoviePilot、n8n 域名继续可用，n8n 初始化保护保留。
- [x] 配置检查、容器状态和回滚信息已记录，无密钥、令牌、账号密码与真实 SSH 值。

## 实施方案

- 用户已自行添加 DNS；独立公网解析核对显示两个新域名与原域名均返回相同 Cloudflare 边缘地址（`dns.json`）。本任务无需再次修改 DNS。
- 为两个别名各添加独立 Caddy HTTPS 站点，直连 `nas:NET_PORT_0002`，保留地址栏域名。
- 各站点先精确校验整个 Origin 头集合，仅允许唯一完整的本站 HTTPS 来源；空值、重复、错误协议/端口、其他域名均拒绝。只有经校验的别名来源才转换为应用现有 canonical 来源；缺失 Origin 保持缺失，Fetch Metadata 保持原样。
- 不更改应用的唯一公网来源或 Secure Cookie，不重建应用镜像，不合并本地最新产品改动。
- 实际 Caddy 为 v2.11.9；候选必须在相同镜像中通过语法、空/重复头和跨站边界预检后才发布。
- 仅重建 HTTPS 代理；保留所有现有站点、网络和卷，13 个其他容器身份与配置应保持不变。

## 来源

`research/origin.md`、`before.json`、`dns.json`；私有完整回滚基线仅保存于服务器 `.runtime/deploy/nas-alias-20261214/`。

> `NET_` 网络端点与来源见[本地记录](../../../../local/markdown-network-endpoints.md)。
