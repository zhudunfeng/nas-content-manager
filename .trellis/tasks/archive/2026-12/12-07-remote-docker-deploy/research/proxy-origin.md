# Instabox 来源检查故障（2026-12-07）

## 现象与实际观察

公网 `POST /api/setup`，正文仅为 `{}`，带公网 HTTPS Origin 与 `Sec-Fetch-Site: same-origin`，实际返回 403，错误为“不允许跨站修改请求”。原后端 `internal/app/server.go` 直接比较解析后的 NET_HOST_0030 与 `NET_HOST_0031`。

使用限时诊断程序 `.runtime/deploy-instabox/capture_origin.py`，仅输出带本轮探针标记的请求来源头，不输出 Cookie、正文或凭据。远端实际接收到：

```json
{
  "host": "NET_IP_0001:NET_PORT_0002",
  "origin": "NET_URL_0419",
  "sec-fetch-site": "same-origin",
  "x-forwarded-host": "NET_HOST_0049",
  "x-forwarded-proto": "https"
}
```

因此原因是平台改写 Host，非浏览器跨站访问，也非密码策略。原逻辑没有比较 HTTPS 协议，不能归因为 TLS 终止本身。此前只验证 GET 和页面资源，遗漏了真实写请求入口。

## 决策

新增显式 `NAS_PUBLIC_ORIGIN`，部署值由带中文注释的 `.env` / Compose 传入。配置只接受完整 HTTP(S) 来源，带 Origin 的写请求必须精确匹配配置值。默认空时保持直连 Host 行为。始终拒绝跨站标记；不依据任意 Forwarded / X-Forwarded-* 头扩大信任。

仅使用空参数验证生产写入口，不复用用户在消息中贴出的账号密码，不创建管理员。后续管理员由用户自己在网页初始化。

## 验证入口

保留 `scripts/verify_origin.py`，覆盖允许来源、错误协议、非法来源、跨站标记与伪造代理头，并比较前后首次设置状态和无会话写入。真实浏览器另用原生 fetch 空 JSON 验证平台完整链路。最终结果见同任务 `public-origin-evidence.json` 与 `public-browser-evidence.json`。

> `NET_` 网络端点与来源见[本地记录](../../../../../local/markdown-network-endpoints.md)。
