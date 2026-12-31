# UAV / JMComic NAS private network contract

## 1. Scope / Trigger

Read when changing UAV/JMComic source authorization, search/preview/operation DTOs, tool transport, Huangguo destination checks or media relay. This extends the default public-only plugin policy; ordinary `web` collection remains public-only. No database migration or upstream dependency change is needed.

## 2. Signatures

```go
// newNetworkProxy 创建策略不可变且具有独立认证值的受控代理。
func newNetworkProxy(ctx context.Context, allowPrivate bool) (*publicProxy, error)
// networkDial 核验全部解析结果和端口，再连接固定批准地址。
func networkDial(ctx context.Context, network string, address string, allowPrivate bool) (net.Conn, error)
// withPluginNetwork 只允许固定插件继承本次冻结的来源权限。
func withPluginNetwork(ctx context.Context, kind string, allowPrivate bool) context.Context
```

Source POST/full PATCH accepts `allowPrivate:boolean` for `kind:uav|jmcomic`; GET returns the saved value. Public search/preview/task payloads do not accept this field. The app injects it into private `UAVSearchRequest`, `JMComicSearchRequest`, `PreviewRequest` and `OperationRequest`; these fields MUST use `json:"allowPrivate,omitempty"`.

Python `configure_network(allow_private: bool, huangguo: Any) -> None` coordinates the pinned Huangguo parser's own destination guards. It never grants transport permission independently of the selected Go proxy.

## 3. Contracts

- New and historical sources default false. Source type changes clear hidden authorization in the form. Saving a plugin source preserves its explicit value. Authorization belongs to that source, not the account, process or all plugins.
- Search injects the current source value server-side. Preview binds the source revision and rechecks it after network work; accepted operations freeze the preview permission. Editing the source affects fresh operations, while retrying an already accepted task preserves its original permission and hash.
- Keep independent public/private proxies with separate random credentials and immutable policies. Context selection covers searches, metadata, download subprocesses, redirects/subresources and scoped UAV relay; clear `NO_PROXY/no_proxy`. Never log proxy URLs or tokens.
- Authorized connections allow RFC1918 IPv4, IPv6 ULA and loopback, using valid portsNET_PORT_0013–NET_PORT_0046. Public destinations remain limited toNET_PORT_0006/NET_PORT_0010. Inspect ALL DNS answers before dialing a fixed IP; any forbidden answer rejects the connection. Reapply this at every new connection, including redirect targets.
- Unspecified, multicast, CGNAT, documentation/reserved ranges, link-local, metadata and unsupported IP forms remain blocked. Explicitly block `NET_IP_0002` despite its ULA classification. Normalize IPv4-mapped addresses before classification.
- HTTP(S) transport only. Keep HTTPS-only canonical UAV entry rules, exact mirror/session hosts, finite HLS, CDN origin/resource scope and offline FFmpeg unchanged. Do not reinterpret this setting as arbitrary source URL/proxy/script configuration. Huangguo private-policy helpers retain URL syntax checks and restore original upstream guards when disabled; actual DNS admission always belongs to Go.
- Loopback refers to the worker host/container. This permission creates neither a host network route nor a DNS entry. Docker must already route to the intended NAS service; use reachable private hostnames/IPs in the existing fixed upstream paths.
- False/absent private fields must serialize byte-for-byte as legacy input. A true field participates in request hashes and preview binding. Preserve the Windows compressed bridge24000-character guard and execute the actual child process after bridge changes.

## 4. Validation & Error Matrix

| Condition | Required result |
| --- | --- |
| Browser search/preview/task injects `allowPrivate` | Strict400; no worker execution |
| Unauthorized plugin or ordinary web reaches private target | Reject before reaching target |
| Authorized plugin reaches reachable private HTTP(S) custom port | Connect through selected authenticated proxy |
| Authorized plugin reaches public custom port | Reject |
| DNS answers include private plus forbidden metadata/reserved IP | Reject all; do not connect the first answer |
| Non-plugin worker request sets true | Reject with Chinese fixed-plugin-only diagnostic |
| Source changes while preview is in flight |409; require a fresh preview |
| Source revocation after task acceptance | Fresh requests use false; old task retries preserve original true |
| Proxy identity crosses public/private instances |407; no policy inheritance |

## 5. Good / Base / Bad Cases

- Good: enable a UAV source, preview private CDN media, accept a task, disable the source permission, explicitly retry the original failed task using its frozen authorization.
- Base: an unchanged old plugin request omits `allowPrivate` and retains its serialized bytes/hash and public-only transport.
- Bad: globally allow private IPs; use shared mutable proxy policy; check only one DNS answer; broaden Cookie/CDN scope; assume container NET_HOST_0002 is the NAS host.

## 6. Tests Required

- Real local HTTP redirect, TLS CONNECT and scoped TLS media relay: default denial, authorized custom-port success, credential isolation and relay cleanup. Matrix includes mapped IPv4, ULA metadata, invalid/public custom ports and reserved ranges.
- Controlled DNS returns safe first and forbidden second; assert neither is connected. Ordinary web and unauthorized parallel plugin intents retain public policy.
- Real app/worker fixtures in `verify_uav.py` and `verify_jmcomic.py`: save/read/default, strict public DTO rejection, search proxy selection, private accepted state, source revocation and original-task retry. Distinguish fixtures from actual upstream parsers.
- `verify_uav_bridge.py`: actual pinned Huangguo parser with controlled transport, private IPv4/IPv6/custom-port playlist handling, default guard restoration and no DNS admission outside Go. Exercise actual Go bootstrap size and Windows child launch.
- Both browser regressions: unchecked default, type-switch cleanup, checked save body and existing task/reader flows. Go vet/test/build, Vue typecheck/build; execute then remove generated temporary unit tests.
- Local fixtures do not establish production NAS routing, Docker DNS or live-site availability. Record deployment/race limitations explicitly.

## 7. Wrong vs Correct

Wrong: accept the shared private search struct directly in a browser handler, allowing clients to bypass saved source intent, or toggle one global proxy's permission around a request.

Correct: strictly decode a public search DTO, inject the saved source permission, freeze it in previews/tasks and select a separate authenticated immutable proxy for that intent.

> `NET_` 网络端点与来源见[本地记录](../../local/markdown-network-endpoints.md)。
