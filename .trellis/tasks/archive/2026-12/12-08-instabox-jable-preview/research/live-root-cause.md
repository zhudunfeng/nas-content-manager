# 线上根因证据

- Instabox 旧 worker 镜像 `nas-collection-worker:instabox-20261208-uav-space-fix` 对两个原失败编号真实调用 `POST /v1/previews`，均返回 422 和“媒体清单不可用”，UAV 能力为可用。
- 详情从已配置的自动镜像 `NET_HOST_0036` 成功取得。原上游解析结果和页面 `hlsUrl` 一致，两条样例没有查询串。更换 Referer、Origin 不改变默认 Python 客户端的 HTTP 403。
- 保持同一清单 URL 与 Referer，给普通 Python 客户端设置经过验证的固定浏览器 User-Agent，响应变为 HTTP 200 且以 HLS 标记开头。上游锁定的浏览器媒体传输同样返回 200；403 响应无 Cloudflare 挑战标记。
- 根因在 Jable HLS 的请求客户端兼容性。修复不改变认证和网络边界，也不记录媒体链接、正文、标题或会话。

> `NET_` 网络端点与来源见[本地记录](../../../../../local/markdown-network-endpoints.md)。
