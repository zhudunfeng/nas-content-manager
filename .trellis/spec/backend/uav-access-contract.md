# UAV Session, Route and URL Adapter Contract

## 1. Scope / Trigger

Read with [UAV contract](uav-contract.md) whenever changing UAV source sessions, mirror/provider/quality selectors, public search/preview inputs, private snapshots, transport headers or compatibility URL adapters. Use the UAV source identity defined there and retain separate runtimes, the native downloader, and existing cancellation and publication rules.

## 2. Signatures

```go
// UAVSearchableSite 只标记上游真实支持关键词分页搜索的五站。
func UAVSearchableSite(site string) bool
// UAVSiteHosts 返回固定适配器允许的精确入口域名。
func UAVSiteHosts(site string) []string
// ValidateUAVAuth 校验仅含cf_clearance的有界域名会话。
func ValidateUAVAuth(auth []UAVAuth) error
// ValidateUAVOptions 校验当前站点的固定选择和私有会话作用域。
func ValidateUAVOptions(site string, options *UAVOptions) error
// NormalizeUAVTarget 从固定单视频入口取得规范身份，拒绝任意网址。
func NormalizeUAVTarget(site string, videoID string, rawURL string) (string, string, error)
```

- Source POST/PATCH adds write-only `uavAuth:[{host,cookie,userAgent}]` and `clearUAVAuth:boolean`; public sources add `uavAuthHosts?:string[]` only.
- Public search adds `uavOptions`; public preview adds `uavOptions` and `uavUrl`. Its independent options DTO contains only `accessMode,mirror,route,resolution`. An `auth` member must fail strict decoding even if empty/null.
- Private `UAVOptions.Auth` is injected only by the backend. `PreviewRequest`, `OperationRequest` and private bridge requests bind nullable `uavOptions` and optional `uavUrl`; all new fields use `omitempty` to preserve historical nil/default request JSON and hashes.

## 3. Contracts

### Source sessions and snapshots

`UAVAuth` is `{host,cookie,userAgent}` with a fixed exact host, one bounded ASCII `cf_clearance=...` Cookie and a printable ASCII User-Agent. Reject duplicate hosts, controls, additional Cookie names and arbitrary hosts. Source requests for non-UAV kinds cannot carry these fields.

Keep the Cookie value limit (2048 bytes) separate from the character whitelist regex. Go's regexp parser rejects counted repetitions above1000; a package-level `MustCompile` with `{1,2048}` panics at process startup even when packages with no test files compile successfully. Exercise a real validation test or application/worker launch, including the2048/2049 boundary.

Store each replacement in a new immutable private UUID file using the existing bounded atomic private writer. In the same SQLite source transaction, bind `collection_external_connections(source_id,revision,private_ref)` to the new source revision; UAV's public `APIConfigured` stays false. This table is a revision-bound private reference for UAV as well as external connections. Never overwrite the currently effective credential file before committing the new source row. Rollback removes only a newly owned unreferenced snapshot; historical accepted tasks retain their snapshots. No schema migration is added.

Omitted `uavAuth` preserves old sessions; a supplied complete list replaces them, including an empty list clearing them. `clearUAVAuth:true` explicitly clears and cannot coexist with a replacement list. Public source JSON, task JSON, search results, preview results, events and logs contain no Cookie or User-Agent. Backup handling follows existing collection-secret boundaries.

`accessMode` defaults to anonymous; anonymous reads/sends no saved session. Authenticated requires matching credentials and must never downgrade to anonymous. Auto uses matching saved credentials, else anonymous; once credentials are selected, a rejection cannot fall back to an unauthenticated retry. Inject only the current adapter's host entries and, for a fixed mirror, exactly that host. Source revision is checked after network work. Accepted task retries preserve the original private selection/session snapshot despite later source changes or restarts.

The Python bridge must not call persistent upstream preference setters. Configure only the per-process in-memory overrides and fixed mirror lists. Every request and redirect recomputes Cookie/UA for the exact target host, strips foreign explicit cookies/authorization, and prevents an automatically populated jar from leaking a parent-domain session into embeds/CDNs. Send the selected clearance through the HTTP client's request-scoped cookie input so it joins first-party bootstrap cookies in a single header. Classify a refusal as a saved-session error only when that request sent the saved session. All requests use the controlled proxy selected by the frozen source authorization under the [plugin NAS private network contract](plugin-private-network-contract.md); default remains public-only. Huangguo's explicit anonymous playback endpoint stays Cookie-free.

Jar isolation applies to every source-domain Cookie, including automatically created `PHPSESSID` and `XSRF-TOKEN`, not only the saved `cf_clearance`. Temporarily remove source-covering parent-domain entries around a foreign-host request, reject source-domain entries introduced by its response, then restore the original entries in `finally`. Preserve same-site bootstrap cookies for Hanime1 and media-domain cookies for subsequent media requests. Test Requests with its actual `PreparedRequest` construction; replacing `Session.request` alone skips automatic CookieJar header assembly and can conceal a leak. For curl-cffi, inspect the production-filtered underlying jar independently of explicit headers.

The enlarged embedded bridge exceeds Windows' process command-line limit when passed verbatim to Python `-c`. Launch it with a fixed zlib/base64 decoding bootstrap generated only from the embedded trusted source. Use zlib best compression in Go and level9 in the Python verifier; retain the24000-character program guard after changes to diagnostics. Keep request JSON on stdin, never interpolate user values into executable source, and do not write an executable script into a public or task download directory. Local verification must exercise the actual Windows child process, not only import the source file; Python and Go compressors can produce different lengths, so the Go program guard requires its own check.

### Selection

| Field | Values and behavior |
| --- | --- |
| `accessMode` | Empty/`anonymous`, `auto`, `authenticated`, as above |
| `mirror` | Empty automatic; otherwise exact host from `UAVSiteHosts(site)`. A manual host restricts the process mirror list and rewrites canonical requests, rather than merely reordering a fallback list |
| `route` | Empty/`auto`; SupJav additionally `EVS,FST,VAS,LUC,VOE,TV,ST`. A named route must match the returned provider slot and suppress later transport/content fallback |
| `resolution` | Empty/`highest`, `lowest`, `1080,720,480,360`. Apply to crawler selection and the bridge's master-playlist choice. Target height chooses best ≤ target, otherwise lowest; unknown heights compare bandwidth |

Keep automatic SupJav provider order and cleanup/cancellation/budget rules from the original UAV contract. Do not add selectors to stable content identity: selecting another line must not create duplicate content. The full private request hash still binds every selected option/session. Re-resolve transient media URLs during acquisition; do not persist signed media links.

### Adapter inventory

Five searchable adapters are `jable,missav,hanime1,huangguo,supjav`. Their URL inputs normalize to the [site-specific ID rules](uav-contract.md#source-search-and-canonical-identity), including the MissAV category exclusions. Twenty URL-only adapters have SHA256 of their canonical URL as the stable video ID and no keyword search endpoint:

Huangguo's unchanged public `page` denotes bounded logical episode pages under the [UAV contract](uav-contract.md#huangguo-logical-episode-pagination). Rebuilding actual listing and episode metadata must retain these exact-host session and controlled-proxy rules. Pagination must not reinterpret an episode alias as another series, reuse a foreign query/origin anchor or add any public cursor/session fields.

| Key | Fixed host and page shape |
| --- | --- |
| `jableorg` | `NET_HOST_0005/<digits>.html` |
| `thisav` | `NET_HOST_0006/<digits>.html` |
| `pigav` | `NET_HOST_0007/<digits>.html` |
| `porn5f` | `NET_HOST_0008/<digits>.html` |
| `tube85` | `NET_HOST_0009/<digits>.html` |
| `porn91` | `NET_HOST_0076/<digits>.html` |
| `pornbest` | `NET_HOST_0010/<digits>` |
| `javdblive` | `NET_HOST_0011/<digits>.html` |
| `hanimexyz` | `NET_HOST_0012/<digits>.html` |
| `porntw` | `NET_HOST_0013/<digits>.html` |
| `pornjp` | `NET_HOST_0014/<digits>.html` |
| `pornhk` | `NET_HOST_0015/<digits>.html` |
| `pornhoho` | `NET_HOST_0016/<digits>.html` |
| `pornnvr` | `NET_HOST_0017/<digits>.html` |
| `video01` | `NET_HOST_0018/mp4/<bounded-safe-path>` |
| `pornlulu` | `NET_HOST_0019/v/<bounded-safe-path>` |
| `mien321` | `NET_HOST_0020/index.php/vodplay/<bounded-safe-path>.html` |
| `aapp11` | `NET_HOST_0077/index.php/vod/play/id/<digits>/<bounded-safe-path>.html` |
| `seselah` | `NET_HOST_0021/v/<digits>/<bounded-safe-path>` |
| `xjishi` | `NET_HOST_0022/detail.html?id=<digits>` |

Require HTTPS, exact host, bounded ASCII paths and expected single query only. Reject credentials, custom ports, fragments, encoded aliases, controls, traversal and duplicate/extra query keys. Never delegate public URL admission to upstream's permissive legacy `validate_url` or generic `create_site`. Instantiate only the explicitly mapped class, then retain finite-HLS and independent offline MP4 validation. Source registration is not live-site availability evidence.

### Browser lifecycle

Show search for the five searchable adapters and URL-only compatibility status for the others. The download dialog starts with automatic session selection for those sites and adapters, with Huangguo starting in anonymous mode. The API still defaults to anonymous if the access mode is omitted. Advanced options and the source form explain manual browser validation, the exact domain, the matching User-Agent and the worker's network egress. Source forms display only configured host names and clear secret inputs after save/unmount/type changes. Never use local/session storage for sessions. Abort superseded searches and previews, and accept a response only for the current generation; any unsubmitted source/site/URL/option change invalidates the preview. Unknown task submission locks the same UUID/body and selection.

## 4. Validation & Error Matrix

| Condition | Required result |
| --- | --- |
| Public options contain `auth`, unknown fields, invalid enum or cross-site mirror/provider | 400 before any worker request |
| URL-only site keyword search | 400 with explicit unsupported-search reason |
| Authenticated mode lacks matching source session | Explicit conflict/error; zero anonymous request |
| A selected session is refused | Sanitized actionable failure; no silent anonymous fallback |
| Search or preview encounters a recognized browser challenge, HTTP error, or connection failure | Preserve the access failure as a fixed diagnostic. Construct HTTP statuses from bounded numeric codes and keep upstream exception content private |
| Huangguo anonymous playback returns an ordinary HTTP 401 or 403 with a saved page session configured | Return `HG-R003` from playback without marking the saved page session as refused |
| Manual mirror/provider unavailable | Fail that choice; do not substitute |
| Invalid source update/stale revision/transaction failure | Old source and effective credentials remain unchanged |
| Source edit/clear after accepted task | Old task remains bound to original immutable intent |
| Any foreign-host redirect/embed/media fetch | No source Cookie or UA disclosure |
| Legacy invalid page or parser failure | No empty-success fabrication, publication or import |

## 5. Good / Base / Bad Cases

- Good: save two exact-host sessions, preview a fixed backup mirror at720, accept one UUID, change source sessions, then retry the failed task using the original frozen session/choice and publish only verified media.
- Base: the old nil-options five-site request remains anonymous and serializes identically to its historical bytes; a missing optional plugin does not impair imported playback.
- Bad: copy a Cookie into global downloader headers; permit an arbitrary legacy URL; reorder mirrors while still accepting original-host preference; change provider on a manual selection; discard a late preview only after it already overwrote current state.

## 6. Tests Required

- Shared/app temporary tests cover25 adapter admission rules, duplicate/unknown fields, sessions, enums, nil JSON byte compatibility, source transactional references and public-secret rejection; execute then delete newly generated test sources.
- `scripts/verify_uav.py --case access`: real application/worker/FFmpeg with labeled protocol fixtures, source preserve/replace/clear, exact session filtering, private snapshot after failure/source edit/restart/retry, all20 URL previews, manual providers, actual MP4 publication/Range and no public/log/database secret leakage. The default `--case core` remains the original basic protocol flow; execute exactly one case per run.
- `scripts/verify_uav_bridge.py`: actual pinned upstream parsers with replaced transport; exact-host headers on both HTTP stacks and redirects, no media/embed disclosure, source parent-domain jar isolation/restoration and foreign-response poisoning rejection, strict modes/mirrors/providers, quality selection and legacy class mapping. Exercise a loopback proxy to verify a single combined Cookie header from each real HTTP stack. Cover recognized access diagnostics in search and preview and `HG-R003` with a saved Huangguo page session. Keep real locked-downloader HLS/AES/incomplete-media regressions.
- `scripts/verify_uav_browser.py`: option/URL/source controls, secret cleanup, stale-response isolation, unknown submission UUID,375/768/1024/1440 widths, both themes, keyboard/focus and actual task/player.
- Run Go vet/test/build and frontend build (which includes strict typecheck) once per unchanged build. Select affected UAV/collection/JMComic/core scenarios following the [baseline contract](./baseline-contract.md); do not repeat the same standalone/baseline domain or basic browser flow within search-batch. Distinguish protocol fixtures, real parser/downloader, browser, live-site credentials and target Docker/NAS evidence.

## 7. Wrong vs Correct

Wrong: replace `source-id.json` with new credentials, then fail the database update; current source unexpectedly uses uncommitted secrets.

Correct: write a new private UUID snapshot, atomically commit the source revision/reference, and clean only the unreferenced new file on failure.

Wrong: the transport follows a redirect with the old `Cookie` header or requests jar, allowing an embed/CDN to inherit a source session.

Correct: recompute per-target exact-host headers at every hop; clear incompatible explicit and jar cookies; preserve Huangguo's anonymous API and the original controlled-proxy boundaries.

> `NET_` 网络端点与来源见[本地记录](../../local/markdown-network-endpoints.md)。
