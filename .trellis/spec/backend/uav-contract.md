# Fixed UAV Video Plugin Contract

## 1. Scope / Trigger

The optional `uav` collection source adds a fixed Python integration across the Vue UI, Go application, worker, process boundary and deployment image. Read this contract with [Collection contract](./collection-contract.md). It does not introduce a plugin upload/command interface or a database migration: the current shared SQLite head is7 under [Family sharing](family-sharing-contract.md).

The FFmpeg readiness message describes the running worker's startup result, not proof that its package is absent. Compare the authenticated `/v1/capabilities`, the worker's `--check-uav` diagnostic and the exact trusted FFmpeg executable under the worker UID/environment before installing or changing tools. A successful fresh diagnostic with an unavailable long-running worker can indicate a cached startup failure; historical timeout cannot be inferred without probe-category evidence.

Searchable sites are **jable, missav, hanime1, huangguo and supjav**. The access extension also registers 20 fixed URL-only adapters. The source identity is UAV-Downloader 3.8.8 at commit `cf41621c10555786632c2d95eb97d7059677ce47` (Apache-2.0). The source archive SHA-256 is `5ced962b77af987c859cbe671a235d24a51451c2d9448e9664faa76bb09f13bd`. Fetch the pinned source during the build.

Huangguo results represent individual episodes with logical pages of at most100 actual episodes. More than100 expanded episodes is ordinary pagination, not a format failure. Reconstruct later pages within a shared time/work budget; exceeding that budget must fail explicitly rather than silently omit episodes. The [UAV access contract](uav-access-contract.md) extends this foundation with exact-host browser sessions, anonymous/authenticated/auto access, strict mirrors/providers, resolution preferences and20 fixed URL-only legacy adapters. No upstream account/password login exists to port. The upstream GUI/queue and recursive batch downloads remain outside this adapter.

## 2. Signatures

Internal startup helpers are `(*Service).probeVersion(executable string, args ...string) (string, error)` and `(*Service).probeFFmpeg() bool`. Existing `version` callers retain their string-only interface. FFmpeg initialization retries only the same canonical executable, at most three attempts with250-ms cancellable waits, retaining each ten-second probe,4096-byte stdout budget, bounded stderr and safe ASCII first-line validation. Cancellation or uncertain process cleanup ends retries immediately. No runtime capability mutation, network access or alternate-tool discovery is added. Logs contain only fixed Chinese failure categories and attempt counts. Persistent failures remain unavailable; transient first/second failures may recover. Additional failed startup latency includes two extra probe budgets plus unchanged cleanup bounds.

Required regression cases: healthy first attempt, first/second failure followed by success, persistent failure limited to three launches, invalid/empty/control/non-ASCII/oversized output, cancellation before/during a probe and absence of raw paths/stderr in logs. Native deployment must also verify authenticated capabilities and actual local remux/full decode as the normal container UID. Wrong: install tools on the host or relax validation merely because a cached capability is false. Correct: diagnose the executing container, retain strict bounds and repair startup recovery. Actual production evidence: `.trellis/tasks/archive/2026-12/12-19-prod-uav-ffmpeg/`.

```go
// NormalizeUAVSearch 统一应用与执行端的关键词、站点和分页校验。
func NormalizeUAVSearch(input UAVSearchRequest) (UAVSearchRequest, error)
// ValidateUAVSearchResponse 校验严格有界的桥接结果。
func ValidateUAVSearchResponse(input UAVSearchRequest, output UAVSearchResponse) error
// ValidUAVSite 只接受25个固定站点；是否可搜索另由UAVSearchableSite判断。
func ValidUAVSite(site string) bool
// ValidUAVVideoID 校验站点对应的规范视频或单集编号。
func ValidUAVVideoID(site string, id string) bool
// normalizeSupJavTS 在原生解密后原地清理已知PNG包装，返回实际删除字节数。
func normalizeSupJavTS(ctx context.Context, name string) (int64, error)
```

The private Python bridge diagnostic helper is `safe_bridge_error(error: BaseException) -> str`; the application boundary uses `collectionWorkerDiagnostic(data []byte, fallback string) string` before returning or logging worker diagnostics.

Huangguo search uses fixed private helpers `search_huangguo(query: str, page: int, module: Any, responses: list[Any]) -> dict[str, Any]`, `huangguo_next_page(soup: Any, current_url: str, expected_url: str) -> str`, `huangguo_search_error(error: Exception, stage: str) -> str` and `huangguo_request_timeout() -> float`. They do not add public fields, commands or runtime installation.

Huangguo preview uses `huangguo_resolve_error(error: Exception, stage: str) -> str` through the unchanged `resolve(input_data: dict[str, Any], modules: dict[str, Any]) -> dict[str, Any]` entry. `resolve_adapter` retains the original fixed parser and media validation; only a trusted internal stage observation is added.

- Application: `POST /api/collection/sources/{id}/uav/search` (existing session and same-origin protection).
- Worker: `POST /v1/uav/search` (existing worker Bearer token).
- Existing preview endpoint: `POST /api/collection/previews`.
- Existing durable submission endpoint: `POST /api/collection/tasks`.
- Existing task detail/events/actions, library scan and authenticated file Range endpoints remain authoritative.
- `GET /v1/operations/{id}` and `GET /api/collection/tasks/{id}` may include `uavProgress:UAVProgress`; this additive observation does not change request serialization, protocol version, database schema or task revision.
- The embedded Python bridge accepts one bounded JSON input on stdin with action `probe`, `search` or `resolve`; only the trusted interpreter is executable. It runs with `-I -B -X utf8 -c <fixed compressed bootstrap>` derived solely from embedded source, within the Windows command-line budget described in the access contract.

## 3. Contracts

### Source, search and canonical identity

`kind:"uav"` sources accept their name/enabled state, fixed video profile, explicit `allowPrivate` (default false) under the [plugin NAS private network contract](plugin-private-network-contract.md), and write-only browser sessions under the access contract. They reject arbitrary URL, root/path, external connection, generic header, proxy, command and executable fields. Changing kind must clear hidden fields in the source form.

```json
{"site":"huangguo","query":"fixture","page":1}
```

```json
{"site":"huangguo","query":"fixture","page":1,"hasNext":false,"items":[{"videoId":"huangguo-42-ep-3","title":"样例 第3集","duration":""}]}
```

- Query: trimmed, 1–120 Unicode characters, valid UTF-8, no controls.
- Page: 0 defaults to 1; otherwise 1–1000.
- Response: exact site/query/page echo, at most 100 unique valid IDs, UTF-8 text only; no media URL, thumbnail, credential or invented `total`.
- `duration` is a string, at most 40 bytes. Search/preview title validation allows 1200 UTF-8 bytes; the worker applies existing `safeTitle` normalization (at most 240 characters). Do not apply the older generic preview limit of 512 bytes to UAV Chinese titles. Other source kinds retain their existing limit.
- For Jable/MissAV/Hanime1/SupJav, `hasNext` comes from a real next-page anchor. Huangguo requires observing one additional actual unique episode beyond the current100-item logical page; a full page or a listing anchor alone is not proof of more episodes. Empty success is `items:[]`. Unknown markup/transport failure is an error.
- Jable: lowercase ASCII slug `[a-z0-9][a-z0-9_-]{0,199}`.
- MissAV uses an ASCII slug of the same maximum length containing a digit. The case-insensitive category identifiers `fc2`, `1pondo` and `dm` followed only by digits are invalid. A concrete slug such as `fc2-123` passes identifier validation.
- For MissAV, the fixed upstream parser recognizes explicit empty results and static cards. A JavaScript-only shell, including hidden empty markers or client-side templates, produces a sanitized search failure. A page containing both the shell and valid static cards returns the static cards.
- Hanime1: `[1-9][0-9]{0,11}`.
- SupJav: `[1-9][0-9]{0,11}`. Canonical URL is `NET_URL_0007<id>.html`; accepted search URLs may have a single `zh` or `ja` path prefix. Credentials, ports, queries, fragments, categories and noncanonical numbers must not become video IDs.
- Huangguo: `huangguo-<series>-ep-<episode>`; positive decimal values without leading zeros, series ≤9223372036854775807, episode ≤2147483647. EP1 uses the upstream series root URL; later episodes use `/video/<series>/ep-<episode>/`. Bare series IDs are invalid. Search expands actual episode links, never synthesizes missing episode numbers.

Numeric resource values below are initial defaults. [Download runtime settings](./download-settings-contract.md) is authoritative for dynamic keyword/page/result, expansion, response, manifest, network, retry/resume and execution budgets; protocol/identity/completeness restrictions remain fixed.

### Huangguo logical episode pagination

- The public `page` uses `hgPageSize` (initially100) offsets for Huangguo: skip `(page-1)*hgPageSize` distinct episodes, collect at most `hgPageSize` and inspect one extra actual unique episode for `hasNext`. Keep the pinned parser's actual episode ordering and use `hgSeriesEpisodes` (initially1000) as its per-series budget. Do not lower that guard to the public100-item response limit.
- Rebuild from actual search listing1 for each request. Follow only a real anchor for the next consecutive listing path with the same encoded query, the current exact HTTPS host and default port; reject userinfo, query, fragment, foreign origins and skipped listing numbers. The controlled proxy selected by frozen source permission remains mandatory for every request and redirect.
- Normalize a listing card's episode alias to its series root before deduplication; deduplicate episode IDs separately. Expand only series actually present in parsed listings. No cursor, durable cache, synthetic episode number or invented upstream total is introduced. Dynamic listing changes across requests can shift offsets; no fixed snapshot guarantee exists.
- One upstream `_operation(deadline=...)` spans listing requests, episode expansion, retries and waits. The configured private bound is22 seconds. The Requests transport must preserve the remaining deadline when it is shorter than12 seconds and check it while reading chunks, rather than replace it with a fresh12-second allowance. Restore the bridge's search deadline in `finally`; other sites retain existing transport behavior and the worker retains its outer process timeout.
- Per request, read at most10 listings, expand at most100 distinct series and inspect at most5000 parsed episode records, including skipped records from earlier logical pages. Reject offsets ≥5000 before network work. Exceeding a listing/series/episode/time bound returns a specific Chinese action message; never claim truncated data is complete. A matching200 listing response and approved actual HTTPS origin are required before parsing.
- Consequently, Huangguo logical page51 and later are always rejected despite the generic1–1000 page validator. Earlier pages can exhaust the listing, series, episode or22-second work budget sooner; this is not a guarantee that5000 results can always be fetched. Metadata is reconstructed from listing1 on every request.
- Known parser/metadata/network/HTTP/refusal failures map to fixed Chinese reasons and actions (HG-S001–HG-S020/HG-S030). Unknown failures identify `listing` (HG-S021), `episodes` (HG-S022) or `pagination` (HG-S023). Missing matching success and unauthorized listing origin use HG-S024/HG-S025; request work bounds use HG-S026–HG-S029 and a refused saved session uses HG-S031. Diagnostics must survive the existing240-byte UTF-8/path/URL/credential/control filter unchanged; never copy unknown exception text.

### Huangguo preview diagnostics

- The pinned crawler stores the original exception in private `_last_error`. Preserve its type while mapping the known reason. Keep upstream exception text private. Apply the [site access diagnostics](uav-access-contract.md#4-validation--error-matrix) to recognized access failures on other adapters before returning their generic parser error.
- Distinguish episode public metadata/identity, unsupported private player, anonymous playback refusal, oversized/non-JSON/refused playback metadata, wrong playback identity/fields, invalid CDN flags/access metadata, missing public HTTPS HLS and missing title. Each failure has fixed HG-R text with a concrete action. Page transport, destination policy, DNS/TLS, redirects, response limits and challenge failures reuse the matching fixed HG-S station diagnostic.
- Manifest failures distinguish invalid/non-HLS responses, unsupported extension, separate audio, live/empty/excessive fragments, invalid fragment duration, encryption/key/IV, fMP4/init-map, serialized size and nesting bounds. Retain all existing validators and scoped media transport. A GAP tag is rejected by the existing extension allowlist before the later fragment check; it must not be misrepresented as an accepted playlist.
- Unknown exceptions use the observed stage: `preparing` HG-R038, `metadata` HG-R039, `manifest` HG-R040, `result` HG-R041. Timeouts, connection errors and invalid text encodings remain distinct. The only dynamic values in these diagnostics are independently bounded HTTP statuses: HG-S019/HG-R037100..599, HG-R033401 or403. Static text, stage codes and byte budgets must be independently validated by the Go process boundary; unknown text must never be trusted just because it contains an HG code.

### Preview, submission and persistence

```json
{"sourceId":"<source>","uavSite":"huangguo","videoId":"huangguo-42-ep-3"}
```

The existing preview response fixes `kind:"uav"`, `profile:"video"`, `files:[]`. It retains source revision, worker identity, resource budgets, expiry and canonical content identity. Preview resolves metadata, not the video bytes. Canonical identity binds site, video ID and safe title, not expiring signed URLs.

```json
{"requestId":"<stable-uuid>","previewId":"<preview>","contentType":"video","createLibrary":true,"libraryId":0}
```

Only video targets are accepted. An accepted UUID must resolve before checking preview expiry, including after application/worker restart. A submission whose outcome is unknown retries the identical UUID and body; it must not generate a fresh UUID. Known failed execution uses the existing task retry action. Import retry must reuse the published files.

Private request/snapshot structs carry `uavSite,omitempty` and `videoId,omitempty` through preview to operation. The `omitempty` and field placement preserve old source kinds' serialized request bytes and hashes. Cross-kind selectors (e.g. `albumId` on UAV, UAV fields on web) are rejected. No media link or CDN access value enters durable task metadata.

### Imported video titles

- `collectionAcquiredTitle(kind string, contentType string, title string) string` accepts the persisted title only for UAV/video or JMComic/comic. UAV retains its 1200-byte UTF-8 title budget; JMComic retains 512 bytes. Preserve a valid title exactly, without adding an ID, stripping display punctuation or reusing the shorter message sanitizer. Empty/invalid/control-bearing/URL-like historical titles fall back to ordinary file naming.
- `downloadGate.collectionTitle(path string, contentType string, isDir bool) string` supplies a display title only after the scanner's existing publication gate passes. UAV titles require a ready publication and the exact selected file; comic titles retain selected-directory semantics. File alias lookup resolves the parent directory and preserves the basename. A title must never authorize additional files or change size/mtime checks.
- `indexItem` uses this explicit source title for UAV video files, including conflict updates. The fixed output remains `media.mp4`; never rename source media to display titles. Ordinary video sources retain existing naming behavior. Title-only changes preserve item IDs, paths, size/mtime, enrichment facts, favorites, tags and playback progress.
- `syncCollectionTitles(ctx context.Context, task collectionTaskRecord) error` runs after independently validating published files, both before an already-covered import completes and in the existing rowid-cursor verification window (at most256 tasks per round). It corrects old `media` titles using the accepted task snapshot without re-downloading or requiring a preview. Require actual library/path/size/mtime/type/directory/missing/recycle coverage; the short update transaction rechecks the task revision, ready state, title, kind and publication binding. Changed files, recycled items, deleted libraries or stale task snapshots are not repair candidates.
- Chinese scan/sync logs identify the task/kind/library/count without copying video titles, search queries or upstream addresses.

### Private bridge and acquisition

- The offline probe returns `{version:"3.8.8",commit:"cf41621c10555786632c2d95eb97d7059677ce47",protocolVersion:1}` after checking the trusted environment and source archive identity.
- Search/resolve receive the worker-owned authenticated proxy selected by frozen source permission, defaulting public-only. Explicit upstream direct-proxy defaults must be overridden for requests, cloudscraper and curl-cffi. Clear inherited proxies, credentials and user configuration using the existing process environment boundary.
- Resolve returns private `{site,videoId,title,mediaUrl,headers,manifest?}`. `headers` only permits URL-valued Referer/Origin. Site and video ID must match the input; the worker revalidates output independently. Raw stdout/stderr, HTML, query strings and credentials are not logged or returned to the browser.
- A bridge failure returns only bounded JSON `{error:string}`. Preserve a fixed, validated Chinese `ValueError` reason; map timeout, connection, HTTP and parser failures to fixed Chinese diagnostics. Reject URLs, paths, credential markers and Unicode control/format characters before the reason reaches worker logs. Worker search/preview failure logs include `site`, `page` or `videoId`, and `reason`, but never the search query or title. The application logs the same validated reason and returns it as the existing `{error:string}` response (search 502, preview 422); the UAV dialog renders that API error in its alert. Other sites retain the existing generic fallback for missing, malformed or unsafe diagnostics. Huangguo instead requires an exact fixed-text allowlist or strictly bounded HTTP template and returns a specific HG-P protocol/process or HG-V response-validation diagnosis when that boundary fails. Never log traceback, media/CDN address, raw response, local path or credentials.
- HTTP(S) direct media is supported where appropriate. HLS requires HTTPS resources and finite ENDLIST only, at most 512 KiB of playlist text and 20000 segments; master selection uses the highest supported bandwidth. Reject live, separate audio, missing fragments, GAP, delta/SKIP and LL-HLS control tags, unknown extension tags and unsupported encryption. Normalize the validated playlist with the pinned m3u8 serializer before resource rewriting. AES-128 requires an exact 16-byte key and valid URI/IV; DRM/SAMPLE-AES is rejected. Huangguo supports ordinary MPEG-TS HLS and rejects fMP4/init-map media.
- Jable loads the master and selected media playlist through the pinned crawler's browser-compatible media transport and the same controlled proxy; this avoids rejection of the generic Python client. The fixed Jable relay User-Agent is selected from the validated adapter identity for registered resources only. It must never be copied from a saved browser session or exposed by the bridge response. An upstream 401 or 403 remains a refusal with a fixed Chinese diagnostic and no remote response body. Supplying a custom transport does not imply Huangguo's MPEG-TS restriction.
- The fixed yt-dlp process receives `--load-info-json -`, a fixed `media.download` path, native HTTP/HLS only and inline `hls_media_playlist_data` when present. It must not refetch a different/live playlist or fall back to network FFmpeg. `--fixup never` and a nonexistent operation-owned `--ffmpeg-location` enforce the latter.
- After acquisition, FFmpeg remuxes the local file to `media.mp4`, verifies a video stream and fully decodes it. HLS must reach the sum of finite positive EXTINF durations minus `max(0.5 seconds, 2% of expected duration)`, using decoded `out_time_us`; clean packet-boundary truncation can otherwise still decode successfully. This lower bound detects obvious missing tails, but does not prove semantic completeness or losses within tolerance. Direct MP4 has no trusted expected duration here: successful HTTP transfer and decode alone cannot prove the upstream original's full length. Its protocol whitelist is `file,pipe,crypto,data`; it does not receive remote input. Reserve half the task byte budget for the temporary original plus remux copy. Delete the original after successful processing; exactly one regular MP4 must pass the existing independent manifest and publication gate.
- All processes retain operation cancellation/timeouts, process-tree ownership, concurrency slots, disk reserve, staging/file/byte budgets and no-overwrite publication. Generic web acquisition format/protocol restrictions must remain unchanged.

#### Huangguo recovery for isolated AAC decode errors

- Always try strict remux/decode first. Only when a finite Huangguo HLS candidate reports the fixed AAC duplicate channel element diagnostic may the worker retry local packaging once using the same downloaded MPEG-TS. Remove the rejected MP4 before replacing it; require exactly the two operation-owned ordinary files so the recovery never needs a third copy or a new network request.
- Copy the video stream unchanged, retain every mapped audio track, and re-encode only audio. FFmpeg must return success with a maximum decode error rate of 0.5%; at most 32 recognized AAC diagnostics and their paired generic decoder messages are allowed. Any unrelated diagnostic, overflow, failed process, empty output stream, cancellation or storage error is a refusal. Discarding invalid AAC frames may leave short audio gaps; it cannot restore the lost signal. Do not silently remove audio or apply this tolerance to a different adapter or to video decoding.
- Before publication, fully decode the new MP4 again with the original strict options, require positive video frames, and independently require successful strict audio-only decode and the same expected HLS duration floor. Only fixed Chinese summaries and diagnostic counts may be logged; never persist raw stderr. Continue through the normal manifest and import gates. Regression must cover a real faulty MPEG-TS, an ordinary healthy file, refusal on a different adapter or truncated duration, and the stderr whitelist/count boundary.

#### Huangguo explicit retry and fragment resume

Only a user retry of the same Huangguo operation may reuse native HLS state. Before the first downloader invocation, persist uavResumeHash, the SHA-256 digest of the validated resolved manifest before relay URL rewriting; never persist its text, signed segment URLs, CDN values or credentials. A later attempt may reuse the operation's own staging/<UUID> only when this digest matches the newly resolved manifest, the bounded .ytdl JSON reports downloader.current_fragment.index in 1..20000, the regular media.download.part is non-empty, no completed source/remux output exists, and every directory entry is a recognized regular downloader file. A missing, malformed or mismatched ledger is safely cleared from that task's known-file allowlist and starts fresh. Resolve and verify the same fixed video identity before any reuse.

Only this verified retry omits --no-continue so pinned yt-dlp restores its fragment ledger. First acquisition and every other UAV site keep --no-continue. If resumed transfer or offline remux/full-decode/duration validation fails as a content/transport candidate, check the existing byte/free-space budgets, clear only recognized files in the same operation staging directory, and run exactly one fresh acquisition in that explicit retry. Do not fallback after cancellation, context shutdown, storage/budget or process cleanup failure, a proxy network-policy rejection, a changed video identity, or an unexpected staging entry. The fresh download must pass the same offline validation and independent publication gate; never publish the failed resumed output. On another later explicit retry, the newly saved ledger may again be resumed under the same checks.

Keep a local fixture against the exact locked downloader and the app/worker integration verifier. Record completed fragment indices and actual segment requests, not merely the presence of --continue; exercise manifest change, invalid/missing ledger, one-time full retry, cancellation, low space, proxy policy and unexpected files. Temporary Go unit sources are removed after use; retain the reusable integration harness.

### SupJav candidate fallback and local TS normalization

The fixed provider order is EVS/FST/VAS/LUC/VOE/TV, followed by ST progressive MP4. Select each candidate with its own permitted Referer/Origin; ST uses `_direct_referer`, never the first HLS candidate's headers. FST URLs are HLS even when they end in `.txt` or have no extension. Each candidate must pass the existing finite-manifest validator. SupJav additionally rejects init maps/fMP4 and BYTERANGE.

Only the private bridge uses `sourceOffset` (integer 0–6 on SupJav resolve input) and `sourceIndex` (selected provider slot, 0–6 on resolve output). The worker independently checks monotonic progress and format/slot compatibility; these selectors are not public inputs, identity components or durable fields. After a candidate transport/content failure, release its relay scope, verify staging budgets, delete only the expected owned regular downloader/remux files, check disk reserve and resolve the next slot. Never splice partial candidates or restart timeout/budget accounting. Cancellation, storage/budget failures, unexpected staging entries, process cleanup failures and changed identity terminate without fallback. A task retry retains the existing durable operation.

Keep AES keys and IV handling in the locked native downloader. It decrypts and removes padding before concatenating each fragment. Before offline FFmpeg, normalize **only SupJav HLS** locally: process complete 188-byte TS packets; unknown corruption and partial trailing packets fail. Only an exact PNG signature at an expected packet boundary may trigger resynchronization, at most 8000 bytes forward, followed by five valid TS packets. Require valid sync, transport error and adaptation/payload control fields: adaptation-only length must equal 183, while adaptation with payload must have length ≤182. Do not treat arbitrary corruption as removable metadata. Use a fixed buffer and `WriteAt` to compact the operation-owned file without a second full-size TS copy, then truncate only after successful EOF. Check cancellation throughout; local write, truncate, sync and close failures terminate without fallback. Continue through the existing full decode, positive-frame and duration gate before publication.

This validates TS structure and received decodable content, not content authenticity. In particular, the pinned downloader's padding removal does not validate every PKCS#7 padding byte; a changed nonfinal padding byte which leaves identical TS plaintext cannot be detected by the local normalizer. Do not claim strict AES padding validation or semantic completeness.

### Finite HLS relay and Huangguo CDN scope

Huangguo requires finite HLS and may return private `cdn:{origin,auth,app,manifest,other}`. `origin` is an exact HTTPS origin derived from the original media source; `auth`/`app` are bounded printable access values. `manifest` permits `.m3u8`; `other` permits `.ts`, `.m4s`, `.key`. Header keys are fixed `x-cdn-auth` and `x-cdn-app`.

For every HLS download, the worker registers only resource URIs present in the resolved finite playlist (segments and URI attributes), replaces them with unguessable operation-scoped `NET_URL_0008<scope>/<resource>` addresses, and removes original media/CDN values from the downloader intent. The existing authenticated proxy intercepts this virtual host. It is not a DNS target or a public API, and unknown paths cannot request arbitrary destinations. AES-128 key resources are fully read within a 17-byte probe bound and returned only when exactly 16 bytes; do not rely on yt-dlp's more permissive AES key acceptance. Other resource transfer errors or unknown-length budget overflow must abort the response connection, never finish a truncated response normally.

Each registered resource is fetched with normal TLS validation and existing `publicDial` public-address/port rules. Every redirect is bounded and independently validated; CDN headers are recomputed from the original exact origin and current resource extension at every hop. Cross-origin/subdomain/HTTP/unapproved-extension requests never inherit access values. Never attempt header injection through opaque HTTPS CONNECT tunnels. Cancel/finish unregisters the operation scope; canceled requests cannot outlive it. For HLS BYTERANGE, require a single explicit closed byte range and a matching 206 / Content-Range / response byte count. A CDN returning 200 while ignoring that closed range is failure, not a complete fragment. Reject unexpected partial 206 replies to non-Range requests.

Finite HLS acquisition keeps at most one yt-dlp HTTP retry for partial-body byte-range continuation, then uses `uavFragmentRetries` for bounded fragment attempts. Cap ordinary HTTP `retries` at `min(1, uavRetries)` for the fixed HLS download, preserving zero when the configured retry budget is disabled; higher nested retry counts multiply the wait for one stalled fragment. Keep the configured `uavRetries` active for direct media transfers. Each registered HLS resource also has a frozen wall-clock request limit from `uavSocketSeconds`, so a slow trickle cannot repeatedly reset the downloader's idle socket timeout and hold the ordered fragment queue indefinitely. The native downloader appends completed HLS fragments in playlist order, so one stalled fragment blocks later completed fragments from growing the assembled staging file until that fragment succeeds or its bounded attempts fail.

Ordinary fragment transport retries are different from playlist BYTERANGE: pinned yt-dlp's HTTP downloader can request `Range: bytes=<partial-size>-` within the same invocation after a partial body failure, including an invocation started with `--no-continue`. Support this single open-ended range for non-key registered resources. Require a matching 206 start, a finite numeric total within the resource budget, end equal to total minus one, and an exact remaining body length. Preserve EOF verification before releasing the final byte. If the CDN ignores this open-ended range and returns a valid full 200 body, forward full-body semantics so the fixed downloader resets its partial file and restarts the fragment; never label that response as 206 or append it as a suffix. Closed-range strictness and exact 16-byte key handling remain unchanged; suffix/multiple/malformed/out-of-budget ranges and inconsistent 206 responses are rejected.

When serving a bounded range, withhold its final byte until reading the upstream EOF proves the exact response length. Otherwise a chunked overlong source can satisfy the downstream Content-Length before the relay detects excess bytes, and the native downloader may report success despite a later aborted connection. Both short and overlong bodies must leave downstream framing incomplete and fail the actual downloader.

### Environment and packaging

| Key | Default / meaning |
| --- | --- |
| `NAS_COLLECTION_WORKER_UAV_ENABLED` | Native `false`; explicit opt-in. The dedicated image contains fixed dependencies and enables it. |
| `NAS_COLLECTION_WORKER_UAV_PYTHON` | Native `python3` (`python` on Windows); trusted Python ≥3.12 environment. Container `/opt/uav/bin/python`. |
| `NAS_COLLECTION_WORKER_UAV_RUNTIME_MANIFEST` | Optional Windows private runtime manifest absolute path; managed mode uses the trusted package rather than system Python. |

Reuse existing worker yt-dlp, FFmpeg, token, roots and resource-limit configuration. UAV Python is separate from the JMComic environment. `deploy/uav-requirements.txt` and `uav-build-requirements.txt` pin the headless runtime/build closure and hashes; install only at deployment/build time. The upstream pyproject also lists GUI/AI extras deliberately absent here: a successful headless import/probe is not a claim that a full upstream `pip check` passes. Include upstream LICENSE/attribution in distributed packages.

Windows private distribution, explicit interpreter precedence, local diagnostics,
multi-plugin desktop status and release schema 3 additionally follow the
[Windows UAV contract](uav-windows-contract.md).

### UAV task progress

`collectionAttachUAVProgress(ctx context.Context, task *collectionTaskRecord)` reads the bound worker operation with a 2-second deadline and verifies ID, kind and the immutable request hash. Worker unavailability leaves the durable task detail available without progress. Lists read database facts without one worker request per row. A task awaiting explicit retry reconciliation does not attach the previous attempt's snapshot.

```json
{"uavProgress":{"stage":"downloading","attempt":1,"downloadedBytes":524288,"totalBytes":2097152,"completedFragments":0,"totalFragments":0,"updatedAt":"2026-12-09T07:00:00Z"}}
```

All numeric fields are present, including zero. `stage` is one of `resolving/downloading/remuxing/validating/ready`; `attempt` is the current acquire's candidate attempt, 1..7. `downloadedBytes` and `totalBytes` are nonnegative int64 values within half the request's byte budget. Zero total means unknown. Only downloader `total_bytes` is an exact byte denominator; ignore estimates. Fragment counters are integers within 0..20000, completed ≤ total. Counts cannot regress within an attempt; known denominators stay fixed. Candidate fallback must increment attempt and first reset all counts in resolving. Explicit retry clears the entire snapshot and begins again at attempt1.

The fixed yt-dlp stdout template is `download:UAV_PROGRESS\t%(progress.status)s\t%(progress.downloaded_bytes|0)s\t%(progress.total_bytes|0)s\t%(progress.fragment_index|0)s\t%(progress.fragment_count|0)s`, with actual tab characters in argv. UAV overrides `--no-progress` with `--progress --newline --progress-delta 1`; generic web remains unchanged. Accept only the six-column marker, downloading/finished status and strict nonnegative decimal integers. Finished is an observation, never publication/import authority.

`uavProgressOutput` consumes arbitrary stdout chunks with a 4096-byte line limit; marked malformed or overlong lines are discarded until newline and do not enter the ordinary output buffer. Consumed progress does not count toward the original cumulative64KiB stdout bound. stderr remains the original private64KiB diagnostic buffer. `runToolOutput` must retain the same owned process, cancellation, WaitDelay, cleanup and fixed storage-error classification as `runTool`; never bypass the Windows Job/POSIX process owner.

Save stage changes and first positive byte/fragment observation immediately in `private-state/<id>.json`; subsequent ongoing reports save at most once per second. Terminal saves retain the latest in-memory snapshot. Existing `saveLocked` serializes updates with cancel/publication under the same lock: lock-free old snapshot writes must not overwrite newer task states. Reboot retains historical progress and the existing recovery requirement, without restarting a download. Validate progress time as nonzero RFC3339Nano and reject values more than one minute in the future.

`ready` follows offline remux, complete decoding and exact output cleanup. Final acquire budget/manifest validation, publication and scanning still decide task success. `Operation.Bytes` and task `bytes` remain final validated product sizes; they never hold live download traffic.

## 4. Validation & Error Matrix

| Condition | Required behavior |
| --- | --- |
| No application session / bad worker token | 401; no site request |
| Foreign Origin | 403 |
| Unknown site/field, invalid query/page/ID, mixed selectors | 400 |
| Missing or wrong-kind source | 404 |
| Disabled/changed source | 409; check again after network completion |
| Expired/stale preview or duplicate content with a new UUID | Existing 409 behavior; accepted original UUID remains resolvable |
| Disabled/missing dependency or offline worker | Unavailable capability / 503; other kinds and published playback survive |
| Shared search slot busy | 429 |
| Upstream transport/parser/bounds error | Bounded sanitized failure (normally 502), never fabricated empty success |
| MissAV explicit empty marker, JavaScript-only shell, or shell with valid static cards | Return an empty list, a sanitized search failure, or the valid static cards respectively |
| UAV search/preview bridge diagnostic is valid and safe | Record the specific reason in worker and application structured logs; return the same Chinese `error` to the caller and show it in the dialog alert |
| UAV bridge diagnostic is absent, malformed, overlong or contains a path/URL/credential/control character | Other sites keep the fixed generic fallback; Huangguo returns a specific HG-P protocol/process diagnostic. Never copy raw stdout/stderr into logs or API responses |
| Huangguo search expands150 real episodes within budget | Page1 returns100 and `hasNext:true`; page2 returns50 and `hasNext:false` with distinct actual IDs |
| Huangguo returns exactly100 episodes followed by an empty real listing | Return100 and `hasNext:false`; do not infer more from count or anchor |
| Huangguo exceeds10 listings/100 distinct series/5000 inspected episodes,1000 episodes in one series or shared deadline | Specific bounded Chinese reason and action; no silent truncation or fabricated empty success |
| Huangguo known parser/metadata/transport/refusal failure or unknown stage | Specific HG-S reason/action or explicit HTTP403; no generic format-error substitution and no raw exception text |
| Huangguo preview playback/identity/CDN/finite-HLS failure or unknown stage | Fixed HG-R reason/action or reused station HG-S reason; preserve the concrete parsing stage and original exception type privately |
| Unregistered relay path, extra query/method, ended scope | Denied without arbitrary outbound request |
| Private/rebinding/invalid port, unsupported manifest or redirect | Fail acquisition; never relax proxy rules |
| Missing/damaged/oversized/canceled media or remux/decode failure | No complete publication or media import |
| Valid published UAV title and exact active item version | Display the accepted task title; repair historical names in place |
| Missing/invalid title, changed/unpublished version, recycled item or stale task revision | Preserve existing naming/state; do not authorize access or restore an item |
| Invalid progress marker/status/number, overflow, negative or inconsistent counters | Consume marked record without publishing it; never invent a percentage or expose raw text |
| Ordinary stdout/stderr exceeds its existing bound, process cleanup/storage failure | Preserve existing acquisition failure classification and publication gates |
| Matching progress absent or worker unavailable | Return normal durable task detail without progress; do not fan out list requests |
| First positive byte/fragment report followed by a stalled transfer | First nonzero snapshot is already durable; do not synthesize further progress |

## 5. Good / Base / Bad Cases

- **Good:** Search Huangguo, select `huangguo-42-ep-3`, preview, submit one stable UUID, download only that episode through scoped resources, offline remux/decode, publish and scan exactly one video, then play it through the original authenticated Range API.
- **Good pagination:** A150-episode series or two60-episode series remains fully selectable over two logical pages. A repeated series alias on the next listing consumes the series budget once; numeric query42 remains the query when rebuilding later pages.
- **Base:** Plugin is disabled in a native deployment. Worker and original collection features start normally; UAV explains its missing configuration. Already imported videos remain playable.
- **Bad:** Treat a series as an episode, silently truncate expanded results, pass dynamic headers globally to yt-dlp, expose signed URLs to the browser, rename raw TS to MP4 after FFmpeg failure, or resubmit unknown outcomes with a new UUID. All violate this contract.
- **Huangguo resume:** Only an explicit retry of the same failed/canceled operation may retain its fixed yt-dlp fragment ledger in the canonical task staging directory. Detail may expose the validated fixed `uavSite` code so the UI can explain this behavior. The execution endpoint must recheck the operation hash/state and may remove only that stopped task's private staging; it cannot touch `complete/<id>` or accept a hash for another operation.
- **Good diagnostic:** A controlled bridge error `视频站点拒绝了当前视频编号` appears unchanged in the 422 API error and structured worker/application `reason` fields; site and video ID remain available for diagnosis.
- **Bad diagnostic:** Forward an exception string containing a URL, local path, credential, control character or traceback. Replace it with the fixed fallback and keep the unsafe value out of logs and browser responses.
- **Huangguo boundary:** An unknown or modified diagnostic containing a valid HG code still fails the complete-text allowlist. A malformed process envelope receives its specific HG-P category; a well-formed but invalid success DTO receives HG-V. Neither receives a generic format-error message or attacker-controlled text.
- **Good title:** A 600-byte Chinese task title becomes the actual imported video title while the selected path stays `<UUID>/media.mp4`; rescan and historical repair preserve the same item and playback progress.
- **Bad title:** Display `media`, use the search cache instead of the accepted task title, truncate valid UAV Chinese titles to the comic budget, or rename files to fix metadata.
- **Good progress:** A finite HLS download with no exact byte total shows completed/total fragments plus downloaded bytes, then separately shows remux/validation/publication/import. A transfer with no denominator shows bytes only.
- **Bad progress:** Use `total_bytes_estimate`, final task `bytes`, elapsed time or a stale `ready` snapshot to claim a percentage of total import completion.

## 6. Tests Required

1. Shared/app/worker boundary checks: five site IDs including integer extremes, Unicode/control/query/page limits, duplicate/oversized responses, selectors and current-schema compatibility. Compare old web/local/remote/JMComic operation JSON and digest bytes, not just struct equality. Long Chinese preview regression must preserve generic web's 512-byte rule.
2. `scripts/verify_uav_bridge.py`: actual pinned Python imports and upstream parsing, five-site search/resolve/empty/bad cases. Huangguo must cover a150-episode series, two60-episode series, continuation across actual listings, aliases/episode deduplication, numeric query, exact100 followed by empty, disjoint later pages and exhausted pages; reject foreign-query/origin/scheme/port/credentials/query/fragment/skipped next links; exercise listing/series/episode/per-series/timeout/deep-page bounds and shorter transport deadline preservation/restoration. Verify known fixed failures and each unknown stage yield specific safe≤240-byte Chinese diagnostics without raw URL/path/secret text. Retain SupJav seven-provider static parsers, matching headers, manifest fallback, FST non-m3u8 suffixes and private offset bounds. Check explicit proxy use and no real site sockets. Use actual fixed yt-dlp to verify inline finite HLS and fatal incomplete/DRM behavior.
   Huangguo resolve diagnostics must pass actual pinned-parser negative fixtures for public identity, private player, anonymous playback302/403/refused state/non-JSON/wrong identity, CDN flags/headers, missing HLS/title, fMP4, live/GAP/SKIP/encryption/key format and non-HTTPS resources. Assert exact HG-R/HG-S category,≤240-byte safe text and no raw exception leakage; separately exercise timeout/connection/Unicode errors and all four unknown stages. This parser evidence does not replace the locked downloader or production acceptance.
3. Relay boundary checks: exact origin/port/case/subdomain, extension gates, same-/cross-origin redirects, default private rejection and explicitly authorized private custom-port success, finite registration/unknown paths, cleanup/cancel, no CDN values in yt-dlp intent, and standard TLS verification. Use the real locked downloader for exact Range responses, ignored/wrong/short/overlong ranges including unknown-length chunked replies, and an otherwise decodable cleanly truncated TS tail. Check the actual decoded-duration lower bound, not just process exit status. `scripts/verify_uav_fragments.py` additionally runs real concurrent downloads through the production relay, interrupts the final fragments, observes actual open-ended retries and compares the complete ordered bytes before FFmpeg decoding; distinguish correct 206 continuation from ignored open-range 200 restart. At6 concurrent fragments and62 total fragments, make fragment32 trickle bytes often enough to defeat an idle timeout and verify the frozen `uavSocketSeconds` wall-clock resource deadline cancels it; compare against the prior ordinary-retry count and retain successful completion/decoding cases. Permanent fragment failure must exit without a final media file, cancellation must release requests, and strict closed-range/error boundaries stay covered. Temporary generated Go test sources are removed after each run.
4. `scripts/verify_uav.py`: real app/worker/FFmpeg with explicitly labeled offline bridge/downloader protocol fixtures; five-site search, Huangguo single-episode and SupJav preview/download/import, candidate transport fallback/all-failed, actual MP4 Range, auth/origin, failure/cancel/retry/restart, unavailable states, legacy collection.
5. In `scripts/verify_uav.py`, assert a safe bridge diagnostic survives the worker and application API, both structured logs record the same `reason` with site/page or site/video ID, the search query is absent, and unsafe path/credential data is replaced. Call `safe_bridge_error` without optional upstream imports to cover safe Chinese `ValueError`, timeout mapping, paths/secrets and control characters.
6. `scripts/verify_uav_browser.py`: real isolated app endpoints, five-site selection, Huangguo and SupJav task/player, 375/768/1024/1440 widths, both themes, no overflow, keyboard/focus, stale response isolation and explicitly labeled controlled 422 diagnostic display, expiry/unknown-submission cases. Real locked downloader/production relay must separately cover plain/wrapped TS and AES, explicit/default IV and key changes; normalizer must reject unknown/internal corruption, >8000-byte wrappers, insufficient sync and partial tails. Distinguish downloader, protocol-fixture and UI evidence.
7. Go vet/build, frontend strict typecheck/build, collection/JMComic and core/release regression. Linux cross-compilation or wheel hash selection must not be described as Docker/NAS runtime validation. Live-site access, Docker and target NAS require separate evidence.
8. `scripts/verify_uav.py` must assert actual `Item.title == task.title` with the fixed `media.mp4` path, Chinese punctuation and a 600-byte Chinese title, real rescan/retry_import, and automatic historical correction after restart. Preserve original item IDs and personal state and prove no extra download. Temporary Go cases cover ordinary/invalid titles, selection/alias boundaries, unpublished or changed versions, recycled/missing entries and stale task revisions. Keep the JMComic title regression passing when changing shared title helpers.
9. `scripts/verify_uav_progress.py`: actual fixed official yt-dlp on local HTTP for known/unknown direct downloads and finite HLS stdout TSV; separately label slow protocol fixtures through real app/worker/FFmpeg. Observe independent partial task progress, first-data persistence, >64KiB consumed progress, exact titles/Range/import, fragment/unknown meters, close/reopen/reload, worker offline/restart recovery, cancel, candidate reset and explicit retry. Temporary Go checks cover chunk splits/EOF/long lines/numeric bounds/ordinary overflow/monotonicity/fixed totals/API binding; remove temporary sources after execution.
10. Using the pinned MissAV parser, assert explicit empty results, failure on a JavaScript-only shell with a hidden empty marker, and acceptance of valid static cards alongside that shell. Assert that Go and Python reject the case-insensitive category identifiers, and accept a concrete `fc2-123` slug.

Run tools through `python -B scripts/project_env.py -- ...`; browser processes inherit the project environment before startup. Delete newly generated temporary unit tests after executing them per AGENTS.md, retain reusable integration harnesses and truthful evidence under `.runtime/verify`.

## 7. Wrong vs Correct

**Wrong:** Lower Huangguo's per-series and expanded-listing limits to100, fully expand the listing, then turn the upstream English bounds exception into a generic invalid-format message. Alternatively, truncate the first100 and hide the remaining episodes.

**Correct:** Preserve the pinned per-series guard, construct bounded100-episode logical pages from real series/episode links, prove `hasNext` using one additional real episode, and map budget or stage failures to specific bounded Chinese actions. Keep later pages reachable without loosening network/session/publication boundaries.

**Wrong:** `yt-dlp --add-headers "x-cdn-auth:<value>" <remote-playlist>` gives redirects and unrelated resources the same access scope and may select a network FFmpeg fallback.

**Correct:** Keep CDN metadata private, register a finite set of resources, recompute headers at every HTTPS hop, give yt-dlp only virtual scoped URLs plus the validated inline playlist, then run FFmpeg against the downloaded local file.

**Wrong:** Assume that a successful remux/decode proves full media length, or that aborting after writing a complete downstream Content-Length makes the downloader fail.

**Correct:** Compare HLS decoded duration with the finite playlist lower bound; verify an upstream ranged body's exact EOF before releasing its final byte. Test failures with the actual native downloader as well as handler response inspection.

**Wrong:** Add always-present `uavSite:""`/`videoId:""` to every persisted operation, changing historical hashes; check expiry before looking up an already accepted request ID.

**Correct:** Use `omitempty`, propagate selected site/ID through private snapshots, preserve old JSON bytes, and resolve original accepted UUIDs before requiring a fresh preview.

**Wrong:** Derive an imported UAV title from `filepath.Base(path)` or rename `media.mp4` to an upstream title.

**Correct:** After publication validation, pass the persisted task title through `collectionTitle` to `indexItem`. Repair only exact active published items through `syncCollectionTitles` while preserving paths and personal state.

**Wrong:** `logger.Warn("UAV preview failed", "error", err)` or return a raw bridge exception. This can discard the actionable cause or expose a URL, path, credential, control character or upstream response.

**Correct:** Convert the bridge exception to a bounded Chinese `{error}` diagnostic, validate it at each trust boundary, log only `site`/`page` or `site`/`videoId` plus `reason`, and return the same safe message for the frontend alert. Huangguo failures use the strict complete-text whitelist and specific HG-P/HG-V boundary categories. Other sites map recognized browser challenges, HTTP errors and network failures to fixed messages before falling back to a generic error.

**Wrong:** Enable ordinary progress and keep appending every line to a64KiB response buffer, or mark the task imported when yt-dlp prints finished.

**Correct:** Consume the fixed bounded numeric stdout protocol, persist observational snapshots with bounded frequency, and preserve independent artifact validation, publication and import state.

> `NET_` 网络端点与来源见[本地记录](../../local/markdown-network-endpoints.md)。
