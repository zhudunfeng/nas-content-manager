# Backend runtime contract

## 1. Scope / Trigger

Applies to all changes in `cmd/nas/`, `internal/app/`, Docker environment wiring, or the shared API. This is the actual first-release contract, not a future architecture proposal.

## 2. Signatures

- `app.LoadConfig() (Config, error)` validates all `NAS_*` parameters.
- `app.Run(ctx context.Context, config Config, logger *slog.Logger) error` owns database, HTTP listener, workers, and graceful shutdown.
- `app.RunAccountMaintenance(ctx context.Context, args []string, input *os.File, output io.Writer, diagnostic io.Writer) int` handles explicit CLI arguments before `LoadConfig`; no arguments alone selects the normal service. See [Account lifecycle](./account-contract.md) for the exact reset command, supported schema and separate acceptance status.
- `(*App).openSource(item Item) (*os.File, error)` validates the registered canonical library path and opens a relative path through `os.OpenRoot`.
- `(*App).file(w http.ResponseWriter, r *http.Request)` delegates seekable streaming to `http.ServeContent`.
- `(*App).checkCoverDiskSpace(needed int64) error` reads live disk space for cover generation. `(*App).publishCover(item Item, data []byte) error` owns atomic JPEG publication and calls `(*App).ensureCacheBudget(needed int64) error` under `cacheMu` with the actual payload length.
- `validNewPassword(password string) bool` in `auth.go` is the shared policy for setup and changing a password; `newPasswordHint` supplies the Chinese rejection message. Existing-account authentication and current-password reauthentication retain legacy compatibility.
- HTTP payloads and paths are defined in `docs/api.md`; Go models are in `models.go`.
- SQLite schema v1 is `schemaV1` in `store.go`; additive `schemaV2` adds downloads, download_files, download_operations; `schemaV3` adds resource collection tables; `schemaV4` adds private external connection references, durable actions and expiring choices; schema5 adds credential revisions and compatible session metadata; raw `schemaV6` adds five STRICT backup tables and disabled defaults without preparing a backup root. Schema7 safely rebuilds the historically single-user table and adds family roles/enablement/library grants. Schema8 adds durable target preferences, attention projection, completed-directory mappings and observations through [Automation](automation-contract.md). Schema9 adds physical content recycling and frontend retention settings through [Content recycle](./recycle-contract.md). Schema10 adds personal comic/video/image albums and member relations through [Media albums](./media-album-contract.md). Schema11 adds dedicated local-upload targets, sessions, manifest pages, files and parts through [Local upload](./upload-contract.md). Schema12 adds library-local video series, episode metadata and frozen download grouping through [Video series](./video-series-contract.md). Schema13 adds frozen JMComic chapter mappings and library-local automatic comic works through [Comic series](./comic-series-contract.md). Schema14 allows manual comic chapters with nullable task provenance. Schema15 persists full-scan requests and download-specific scan directories so active/restarted jobs retain their scopes. Schema16 adds upload MP4 publication facts and durable existing-AVI replacement recovery facts. Current `PRAGMA user_version` is16 even when optional adapters are unavailable. Preserve users, sessions, libraries, items, user_items, progress and jobs. See [Download contract](./download-contract.md), [Collection contract](./collection-contract.md), [External collection contract](./external-collection-contract.md), [Account lifecycle contract](./account-contract.md), [Backup storage contract](./backup-storage-contract.md) and [Family sharing contract](./family-sharing-contract.md).
- Content types are `video/image/comic/novel/music`. Schema v1 type columns have no four-type CHECK; music reuses `duration`, so preserve existing databases without a migration or rebuild.
- Video scan admission and enrichment stay in sync: `.flv` is accepted case-insensitively as `video/x-flv`, while `.ts`/`.m2ts` remain `video/mp2t`. The bounded `ffprobe` and thumbnail `ffmpeg` format whitelist must include `flv` as well as the existing MOV/Matroska/WebM/AVI/MPEG-TS/MPEG containers; a missing whitelist entry is a failed enrichment, not a reason to remove an indexed source. Keep the whitelist in one shared constant when both commands use it.

## 3. Contracts

- Schema1 originally had a single administrator; current family sharing supports admin/viewer accounts and explicit library grants. Primary admin ID1 remains enabled/admin. Password hashes use bcrypt; session secrets are random and only their hashes are stored. HttpOnly SameSite cookies authenticate every media endpoint. Default-deny route admission, current SQL grants and account-bound browser requests follow [Family sharing](./family-sharing-contract.md).
- Setup and the `newPassword` field of `POST /api/account/password` accept only 10–72 characters from U+0021–U+007E (the same count in UTF-8 bytes), containing all four ASCII classes: `A–Z`, `a–z`, `0–9`, and punctuation in U+0021–002F / U+003A–0040 / U+005B–0060 / U+007B–007E. Reject Chinese, whitespace, controls, fullwidth characters and emoji, including when the required four classes are already present. Preserve password bytes without trimming/truncation. `/api/login` and current-password reauthentication must continue matching existing bcrypt hashes, including legacy Chinese passwords, without new complexity/character checks. Never log passwords or fragments. Online account mutation and session-list contracts are defined in [Account lifecycle](./account-contract.md).
- JSON uses camelCase; collection fields are `[]`, not `null`; API failures are `{ "error": "Chinese explanation" }`.
- `Config.PublicOrigin string` reads optional `NAS_PUBLIC_ORIGIN` (Compose `PUBLIC_ORIGIN`), default empty. Configuration and supplied request Origin must be a single complete HTTP(S) origin with a nonempty hostname and no credentials/path/query/fragment. Invalid configuration fails startup; invalid/repeated Origin fails writes with403. When configured, compare the complete origin exactly, including scheme and port, independent of the proxy-rewritten Host. Otherwise retain direct Host matching. Always reject `Sec-Fetch-Site: cross-site`; missing Origin remains compatible with CLI clients. Never infer trust from `Forwarded` or `X-Forwarded-*`. Keep `NAS_COOKIE_SECURE` independent. This fixes observed Instabox Host `NET_IP_0001:NET_PORT_0002` versus the configured public HTTPS origin without trusting caller-controlled proxy headers.
- The security middleware defers `discardUnreadSmallBody(w http.ResponseWriter, r *http.Request)` exactly once, covering successful responses and errors. It consumes only the unread remainder of known nonempty request bodies up to 64 KiB, without parsing or retaining them, under a one-second read deadline. The original body stream preserves its consumed position; normal EOF after partial/full handler consumption is expected, while unexpected EOF or another read error closes that connection. Restore the deadline only after success; after failure keep an already expired deadline so net/http's subsequent native body close cannot wait again. Skip unknown-length, larger and Expect-bearing bodies; never send 100-continue from this cleanup. If read deadlines are unsupported, skip the cleanup. Do not wrap or replace `ReadCloser.Close` semantics or add a global media write timeout. This preserves responses for Windows close-connection clients even when scan/logout/cancel handlers ignore a small JSON body. Handlers must not add separate repeated cleanup calls.
- The account decoder has one explicit oversized-JSON rejection exception: known `ContentLength>64 KiB`, before 413, sets close and may consume at most 64 KiB+1 actual bytes via `MaxBytesReader` under a local 250 ms read deadline. Expect or unsupported deadline means zero reads; unexpected EOF/error/timeout keeps the deadline expired, success/expected limit restores it. This does not change the shared cleanup's skip rules or accepted JSON limit. Go's native limit-hit close can additionally wait 500 ms; neither budget promises arbitrary-network delivery. See [Account lifecycle](./account-contract.md) for exact behavior and real HTTP regression assertions.
- Database lives at `NAS_DATA_DIR/library.db` on local storage, with WAL, foreign keys, busy timeout, and one connection. Never hold a transaction while probing or scanning files.
- Database snapshots use the shared lease and read-only checker in [Database snapshot contract](./backup-contract.md). Keep generation/verification/download/cleanup under the one snapshot mutex; never copy a live WAL main file or initialize a candidate through normal startup. Persistent backup consumers must reuse this service.
- Package-internal persistent-root/publication work follows the locally accepted [Backup root and publication contract](./backup-publish-contract.md); real target Linux/NAS validation remains pending. `NAS_BACKUP_DIR` defaults to canonical `DataDir/backups`; config loading is static and disabled/unbound startup does not probe/create that root. No new policy/history API, executor, scheduling or rotation is enabled by the root helper alone.
- Offline account reset is a separate existing-only path under the same canonical data-directory lease. It must not call normal database initialization, migrate, recover application jobs/external actions or clean caches. Its explicit schema support does not automatically follow the startup head version; a migration must review and test this support before widening it. Normal reset input/bcrypt work does not hold a write transaction.
- `UNIQUE(library_id, relative_path)` makes scans idempotent. User tags/favorites/progress are stored separately and survive rescans. Library removal deletes index state only; explicit content DELETE follows the [recycle contract](./recycle-contract.md).
- Jobs persist `queued/running/completed/failed/cancelled`. Startup returns interrupted running jobs to queued. Active scan/enrichment jobs have partial unique indexes; cancellation is persisted and also signals the worker context. Manual scans remain immediate full scans. Upload, collection and download publication enqueue durable, deduplicated incremental directory scopes without promoting a waiting periodic full scan. Periodic full scans retain their configured due interval and can start only from 02:00 through 04:59 in UTC+8; a pass started before 05:00 may finish afterward. Full scans and incremental directory scopes share a durable queue; the worker consumes at most 64 incremental directories per batch and rechecks pending scopes before completing the job. Scan-round logs report both registered items (`processed`) and actual filesystem entries visited (`visitedEntries`) so tests and operators can distinguish bounded scans from expensive gate-filtered tree walks. Emit a task-final completion or requeue log only after the corresponding persisted job status update succeeds; a scan round may be followed by newly queued scopes. Full scans alone mark unseen library items missing.
- Job claim/handle registration, cancellation/status update, completion/handle removal, and retry eligibility share `App.mu`. `POST /api/jobs/{id}/retry` returns 409 while the old executor is still stopping, even if its persisted status is already cancelled. A late cancellation must never signal a new retry's handle. Never requeue a cancelled enrichment automatically.
- A failed or inaccessible scan cannot mark unseen entries missing. An entirely empty scan conservatively retains old index records because an empty mount can mean disconnected storage.
- Runtime defaults: `NAS_ADDR=:NET_PORT_0002`, `NAS_DATA_DIR=data`, `NAS_BACKUP_DIR=<canonical DataDir>/backups`, `NAS_MEDIA_ROOTS=media`, `NAS_WEB_DIR=web/dist`, `NAS_SCAN_INTERVAL_MINUTES=360` (six-hour full-library reconciliation), `NAS_CACHE_MAX_MB=1024`, `NAS_MIN_FREE_MB=512`, `NAS_WORKERS=1`, `NAS_COOKIE_SECURE=false`. Media roots use the platform path-list separator. MinFree is a free-space baseline for derived cache/snapshot work; a target-only post-source check does not implement the later executor's complete peak-space admission.
- No full-media hash or transcode blocks initial registration. FFmpeg/probe work is asynchronous and bounded. Cache is derived data; never rewrite source media during reading or enrichment; explicit administrator recycle operations follow the separate recycle contract.
- Cover cache admission checks the live `NAS_MIN_FREE_MB` reserve. The published-byte total and oldest-modified-file heap share `cacheMu`. Initialize them from disk on first admission, reconcile on the first admission at least one minute after the last rebuild, and rebuild earlier on directory replacement or a changed eviction candidate. Ignore subdirectories and `.pending-*` entries. At capacity, remove only enough of the oldest eligible entries to fit the payload. Deduct a file's bytes once removal succeeds or the file is confirmed absent. Count the new file only after atomic rename. The one-minute check runs on demand and bounds reuse of stale external observations during new publications. Directory modification time changes during normal staging and publication and can miss in-place edits. Use directory identity for replacement detection and on-demand reconciliation for external changes.
- Music extensions/MIME are defined centrally by `audioMIME`; OGG/OPUS use `audio/ogg`, AIF/AIFF use `audio/aiff`. Probe music duration and extract only attached artwork with the existing time/output/pixel budgets. No artwork is a successful `no_cover` enrichment result, not a failed job; unchanged rescans must not repeatedly probe those files. File changes return it to pending.
- TXT: 16 MiB source, 100,000 paragraphs; CBZ: 2 GiB, 10,000 pages, 32 MiB/page, bounded decompression. Path traversal, symlinks outside roots, encrypted/unsupported archives are rejected. Raster formats only; no active SVG media.
- Comic page indexes store bounded metadata for recent comics. A CBZ hit requires the same opened file identity, size, modification time and indexed Item version. Reopen and authorize the original on each request and release all request file handles after reading. A directory listing supplies a named page URL to preserve page identity if earlier files shift. The name must come from the validated server-side listing, and reading the named page must still verify live publication, path, file identity, type and size. Bare numeric URLs continue to read the current visible directory ordering. Never use the index as a permission cache.
- TXT iterates `strings.Lines` before collecting non-empty paragraphs; do not `strings.Split` the complete input, since a bounded all-newline file otherwise allocates millions of string descriptors. Cover URLs include source mtime, size, and enrichment state, matching cache invalidation when sync tools preserve mtime.
- File length/offset fields use `int64`. Do not install compression/buffering middleware or a short global `WriteTimeout` over audio/video responses. A size/mtime ETag is weak, not a byte identity hash.
- Original-file browser downloads follow [Browser download contract](../frontend/browser-download-contract.md). `X-Qiku-File-Version` is an optional exact metadata-observation precondition checked on the opened file; mismatches return409 without source bytes. Preserve weak ETags and native Range. `download=1` forces attachment and optional canonical `downloadUserId` must equal the actual authenticated account, including HEAD; it never replaces Cookie authentication or library ACL.
- Standalone image readers request `/api/items/{id}/file?preview=1` with their opening account binding. Preview shares the original item's ACL, publication gate and opened file handle. Inspect at most 512 bytes and only serve recognized raster media inline. The Docker runtime uses a fixed local ImageMagick HEIF decoder under `prlimit`, with one concurrent decode, 32 MiB input, 12 MiB output, a 15-second deadline and a JPEG preview up to 2560 pixels per side. Unsupported content returns415, decode errors return422, and an unavailable tool or a decode slot still occupied after at most five seconds returns503. Release the decoder before streaming the large preview response. No HEIF converter is required for the original download. JPEG/PNG/GIF/WebP and AVIF previews stream the original bytes under the detected MIME type.
- `GET/HEAD /api/items/{id}/cover` serves valid cached JPEG covers first. On a standalone image cache miss, reopen through `openSource`, check the publication and path boundaries, and use the same 512-byte sniff. Browser-native raster fallback streams inline with the detected MIME; the browser still decides if recognizable raster bytes are decodable. HEIF cover requests and background enrichment share the large viewer's one decoder, wait up to five seconds with at most eight admitted cover operations, and produce at most a 480×480 JPEG (2 MiB output). The separate 16-slot cover fallback admission does not spend the original media stream slots. Check again for the cache after waiting. Publish only for the matching source size and nanosecond mtime, under the existing cache budget; when the cache is unavailable, a safe generated cover still serves that request. Failed conversion cooldown is bounded and version keyed. Do not require a rescan for old cache misses or mutate the original file.
- Request contexts follow the application lifecycle. Shutdown closes request admission and active connections, then waits for admitted handlers and workers to finish before releasing SQLite and the data lease; a returned `Serve`/`Close` call is insufficient. Windows FFmpeg/ffprobe cancellation must reclaim the command's owned descendants and inherited pipes before workers complete. See [Cross-platform contract](./cross-platform-contract.md) for process ownership and exit regression assertions.

## 4. Validation & Error Matrix

| Condition | Result |
| --- | --- |
| Missing/expired session on any media API | 401, Chinese JSON error |
| Foreign Origin or cross-site mutation | 403 |
| Invalid/extra JSON fields, bad types/ranges | 400; oversized bodies bounded |
| Setup password outside 10–72 ASCII characters, containing anything outside U+0021–U+007E, or missing any required class | 400 + `newPasswordHint`; no user row or session is created |
| Existing password does not meet new complexity policy | Login still matches the original hash; wrong password remains 401 |
| Setup repeats after the administrator exists, with otherwise valid input | 409; preserve the original account/hash |
| Browse outside configured media roots | 400/403; no directory content disclosure |
| Missing source, changed canonical mount | 404; no arbitrary fallback path |
| Upper/lower-case `.flv` source | Indexed as video with stable `video/x-flv`; bounded probe/thumbnail enrichment uses the shared FLV-inclusive format whitelist |
| Invalid or out-of-file byte range | 416 from ServeContent |
| Valid partial bytes | 206 + exact Content-Range/Length |
| Standalone image preview with a mismatched allowed suffix | Stream known raster types under the MIME detected from the bytes, or return the bounded JPEG for HEIF on a supported runtime |
| Unknown, failed or busy image preview | 415 for an unrecognized type, 422 for a failed decode, 413 for a HEIF input over 32 MiB, or 503 for an unavailable or busy decoder. Original downloads retain their normal behavior. |
| Standalone image cover without cache | Authorized supported raster or bounded HEIF JPEG; generated SVG placeholder if the source is unavailable, its format is unknown, conversion fails or no fallback slot is available. Denied access or publication still fails before serving artwork. |
| Oversized TXT / unsafe CBZ | Explicit 413/422; bounded work |
| Insufficient cache/backup space | Fail derived work; preserve source |
| Cover cache reconciliation fails, or too few files can be evicted | Refuse the new cached file and retain unresolved usage. Keep the existing reader fallback behavior. |
| Retry before cancelled executor has exited | 409; keep cancelled state until the existing handle is removed |
| Newer database schema | Refuse startup rather than guessing a downgrade |
| Invalid `NAS_PUBLIC_ORIGIN` | Refuse configuration loading; do not start service |
| Explicit public Origin exact match, empty setup JSON | Reach handler, return400; create no account/session |
| Foreign/malformed/repeated Origin, wrong configured scheme/port, or cross-site fetch metadata | 403 before mutation, even with forged proxy headers |

## 5. Good / Base / Bad Cases

- Good: a 5+ GiB sparse protocol fixture returns exact bytes beyond offset 4 GiB; the application does not allocate a file-sized buffer.
- Good: upload a genuinely decodable HEIC file named `photo.jpg`, preview its JPEG through the same authorized item and download unchanged original bytes. Base: a PNG named `photo.jpg` is streamed as image/png. Bad: reusing original download version headers on a generated JPEG or allowing SVG based on an image filename.
- When a new cover's actual bytes fit exactly, keep every existing cover. When space is needed, apply oldest-first eviction based on file modification time and retain the counted size of any failed removal.
- Base: repeat a scan, keep the same item IDs/count and user state; read all five media types through an authenticated session.
- Password cases: `Aa1!abcdef` is a valid 10-byte fixture. `Aa1!中文` and `Aa1!abcdef中文` must fail regardless of their byte length or four classes. New passwords with leading/trailing spaces must fail rather than be trimmed. Existing lowercase-only or Chinese passwords remain usable for login.
- Bad: replace a source by a symlink to an outside secret, request `../`, import ZIP traversal entries, or retry a job while another active job owns its unique key. Reject without exposing source contents.
- Hardware acceptance: a sparse fixture proves offsets only. Decode/seek/throughput/RSS for real large video must be measured separately on the target NAS.
- Request-body completion boundary: a complete two-byte foreign-origin POST consistently returns 403, and a scan/logout request with an ignored small body delivers its exact success response, including clients sending headers/body in separate writes with `Connection: close`. Already parsed JSON retains its original value and does not cause a false connection-close header. An incomplete small body times out under the local one-second budget; large, chunked and Expect requests are not awaited by the helper. Service health and account/library state remain intact.
- Proxy origin cases: public HTTPS Origin may be allowed even when the observed Host is loopback, but only through explicit `NAS_PUBLIC_ORIGIN`; a wrong scheme or port, `null`, userinfo, path, query, fragment, multiple origins and forged forwarded headers must not pass. Default direct Host and no-Origin CLI compatibility remain covered.

## 6. Tests Required

`scripts/verify.py` uses isolated generated samples and asserts auth, cross-origin rejection, root boundaries, scans, all five types, Chinese tags/search, favorites/progress, CBZ natural order, UTF-8/GB18030, EPUB delivery, SQLite snapshot integrity, large-file HEAD/Range/suffix/416/304. Music assertions cover actual audio formats/duration, embedded/no-cover behavior, source bytes, Range/auth, personal state, and idempotent rescans. Lifecycle changes additionally need restart/cancel/retry, mount-unavailable retention, source preservation, and offline restore checks. Record actual execution in `docs/verification.md`.

Image preview regression uses a real decodable HEIF fixture, mismatched PNG, normal JPEG, truncated HEIF and non-raster input in an isolated upload session. Verify decoded JPEG dimensions, actual MIME, unchanged attachment bytes and original Range/version, anonymous and wrong-account denial, and rejected corrupt/active payloads. The browser retry should issue a fresh request for the same account and clear its error after the image loads.

For covers, use the same imported ID in the list, details and large viewer. Assert real pixel dimensions and MIME rather than image load success alone, since the old SVG placeholder loaded successfully. Test both normal and unavailable cache, concurrent covers and the large viewer, and denial after recycling. A malformed browser-native raster with a recognizable signature must trigger a display fallback rather than a broken image in details.

Cover admission regressions verify exact fit, oldest-first eviction, duplicate publication, concurrent writers, failed and vanished eviction candidates, low free space, directory replacement, periodic reconciliation, and reconstruction after restart. A warm high-cardinality fixture measures both the budget check and the complete atomic publish path. Verify that generation preflight and repeated hot checks leave the inventory unchanged.

Regression assertions: cancelling an executing job then retrying returns 409 until its executor is gone, after which it queues once; a source-size change with unchanged mtime changes `coverUrl`; a 4 MiB mostly blank TXT parses without allocating a string descriptor for every newline (review sample total allocation was approximately 13.6 MiB).

Run gofmt on modified Go files, then vet/build/tests. Temporary generated unit tests are executed and removed per user instruction. Do not report an empty `go test` suite as evidence of behavioral coverage.

Proxy deployments additionally execute `scripts/verify_origin.py --base-url <deployment> --public-origin <configured-origin> --output <evidence.json>` and an actual browser native fetch with empty setup JSON. The verifier sends no credentials, checks allowed-origin parameter rejection, foreign/invalid origins and forged forwarding rejection, absence of Set-Cookie, and unchanged setup state. A passing GET or rendered form alone does not prove writes survive proxy Host rewriting. Keep temporary behavior-test counts separate from this production evidence.

Password changes require the same input matrix against Go `validNewPassword` and TypeScript `validNewPassword`: 9/10/72/73-byte edges, each missing class, all 32 ASCII punctuation characters, and Chinese (including supplementary Han), fullwidth characters, whitespace, controls and emoji rejected even with all four classes. Use isolated real HTTP setup/login tests to assert invalid input persists no account, valid input returns201 and an HttpOnly session, bcrypt matches the unmodified input, stored legacy weak/Chinese passwords log in, wrong credentials fail, and a repeated setup cannot change the hash. `scripts/verify.py:generate_password() -> str` prefixes random verification credentials with four known classes; reuse it for application setup fixtures, leaving engine/source credentials independent.

Request-body cleanup changes require repeated real Windows close-connection POSTs with exact success/error statuses and live health checks, plus untouched/partially consumed/fully parsed body cases, the 64-KiB boundary, a stalled small sender, over-64-KiB/unknown/Expect skip cases, incomplete-body connection closure and unsupported-deadline fallback. Retain original reset failures and an old-artifact control; never convert a TCP reset into a successful HTTP assertion. Ordinary `io.EOF` after the handler has consumed the body is successful completion, not a reason to close an otherwise valid connection.

## 7. Wrong vs Correct

Wrong: declare an image upload fixed after only checking its large viewer. Correct: exercise `coverUrl` in both the card and details without an existing JPEG, and keep the viewer and original attachment on their own existing variants.

Call `checkCoverDiskSpace(maxCoverBytes)` before expensive generation and let `publishCover` apply the cache limit with the actual JPEG length. Calling `ensureCacheBudget(maxCoverBytes)` from generation can evict files before generation has produced a usable cover.

```go
// 错误：视频整体读入内存，空间随原片大小增长。
data, _ := os.ReadFile(path)
w.Write(data)

// 正确：完成鉴权与目录边界检查后使用文件句柄。
file, err := a.openSource(item)
if err != nil { fail(w, 404, err.Error()); return }
defer file.Close()
info, err := file.Stat()
if err != nil { fail(w, 404, "原文件不可访问"); return }
http.ServeContent(w, r, info.Name(), info.ModTime(), file)
```

Do not use `io.ReadAll` for video. Bounded reads for TXT or one comic page are separate, explicitly limited workflows. A running WAL database must be backed up with consistent SQLite snapshot semantics, not by copying its main file.

Password rule example: wrong — use `unicode.IsPunct` (or any non-alphanumeric rune), trim password input, or invoke the new policy in `login`; correct — check explicit ASCII ranges and UTF-8 byte length in `setup`, then hash the original input and preserve legacy login behavior.

Proxy rule example: wrong — trust every `X-Forwarded-Host`, disable CSRF checks, or treat a working GET as proof of mutation delivery; correct — configure one complete `NAS_PUBLIC_ORIGIN`, preserve cross-site rejection, and verify a harmless empty POST through the real HTTPS entry.

## Scenario: Instabox upgrades on a constrained system disk

### 1. Scope / Trigger

Applies when updating the three owned Docker services or migrating the production database on Instabox. The Docker/containerd root filesystem is separate from `/data`.

### 2. Signatures

Use `df -h /var/lib/docker /var/lib/containerd /data` before building. Freeze source inputs and image revision labels. Switch with `docker compose up -d --no-build --pull never --wait --wait-timeout 120` after validation.

Health probes must match the actual service contract: the main app returns `{"status":"ok"}` at `/healthz`, while the collection worker returns `{"ok":true}`. The worker runtime does not include curl; use its existing `/usr/local/bin/python3` and urllib for candidate and post-switch checks. Capture both stdout and stderr when saving Docker startup logs. Verify probe prerequisites and the actual handler before declaring a candidate unhealthy.

### 3. Contracts

Back up live WAL databases through SQLite backup semantics. Validate migration first using a snapshot in a uniquely owned `--network none` container with no published ports. Preserve users/sessions/personal state, Compose environment, existing mounts and private connections. Keep immediately preceding production images and the pre-migration snapshot. Reusing production tool layers requires dependency-lock equality, recompiling all changed owned binaries/assets, and recording effective Dockerfiles plus base identities; this is an incremental release.

For a main-only release, separately verify the unchanged helper/worker sources and their runtime locks, then use `docker compose up -d --no-deps --no-build --pull never --wait --wait-timeout 120 nas`. A changed frontend lock requires a fresh `npm ci` and complete frontend build; it does not require replacing unchanged system tools. Record frontend inputs independently from reused runtime dependencies. When both old and new applications use schema10 without a migration, an explicitly reviewed source/image rollback can preserve the current database; retain a consistent snapshot for recovery without automatically overwriting post-release business writes.

Source-level plugin permissions and frozen page budgets span the application and collection worker even when the protocol version is unchanged. Deploy both from the same frozen source and verify their actual executable digests. Updating the frontend alone cannot activate the new transport policy. Optional upload support keeps its explicit dedicated-root enable contract during a general upgrade; do not silently make existing read-only media writable.

### 4. Validation & Error Matrix

- Docker filesystem ENOSPC → leave production running while resolving build storage; data-disk free space is insufficient evidence.
- Lock or migration failure → do not switch production.
- Dependency locks differ → do not claim the old runtime supplies the new dependencies.
- Newer schema with older application → require an explicit compatible snapshot restore; never assume a downgrade.

### 5. Good / Base / Bad Cases

Good: test schema8→9 on an isolated current snapshot, then verify original production identity and state. Base: publish new binaries on verified unchanged production tool layers. Bad: copy only the live WAL main file, prune all images, or report a failed full-base build as successful.

### 6. Tests Required

Record actual image IDs/revisions, database quick_check/head, account/session/personal-state digests and business counts, unchanged external component container IDs, helper/worker readiness, public health and byte-identical deployed JS/CSS. Existing source-origin verification remains required. Do not inflate prior browser checks into new production interaction coverage.

A transport smoke test may run the frozen collection package in an isolated short-lived container on the existing collection network, without production data or credentials. A read-only request to `NET_URL_0004` can prove Docker DNS, private custom-port admission, default denial and independent proxy authentication. This does not prove a user's NAS media endpoint or a live upstream search/download. Remove generated test sources after compiling the probe, remove its owned container, and keep the probe digest and bounded result as separate evidence from deployed-worker capabilities.

When reusing a runtime image, copying a new `web/dist` directory merges it with old hashed assets. Count current frontend coverage by traversing references from the current `index.html` and its imported modules; do not treat every matching basename in the merged directory as part of the active build. Keep the effective Dockerfile and distinguish extra retained bytes from the current entry's dependency graph. Check disk space again after builds: BuildKit may reclaim intermediate cache automatically; an empty explicit cleanup plan means no cleanup command ran, not evidence of an explicit successful prune.

Alternatively, a reviewed incremental Dockerfile may remove only `/app/web/dist` inside the new image before copying the exact frozen asset set. This leaves the old image and rollback assets intact. Verify every new HTML, JS, CSS, worker and icon file through both the running container and the public endpoint. Post-release documentation synchronization is recorded separately and must not rewrite the frozen source manifest or imply a binary rebuild.

### 7. Wrong vs Correct

Wrong: `/data` has14GiB free, so unpacking a new runtime on the16GiB system filesystem must succeed. Correct: measure both filesystems, retain rollback materials, and truthfully document verified runtime reuse or individually archived unused image removal. No global prune is authorized by an upgrade alone.

## Instabox deployment addendum

For Instabox upload releases, bind the dedicated host directory `/data/home/software/nas/uploads` to the main service's `/uploads` as one writable bind mount owned by UID/GID 1000:1000. In the JSON returned by `docker compose config --format json`, Compose may omit `read_only` when the mount is writable by default; normalize an absent value to false, while an explicit true remains a rejection. Before pruning superseded production image references, export the immediately previous owned images to a private archive on `/data` and verify its manifest and digest. Restore that archive with `docker load` before invoking the matching source rollback procedure; keep the pre-switch database snapshot and post-switch database separate.

Compose preflight must assert exactly one `/uploads` bind mount with source `/data/home/software/nas/uploads`. A cleanup acceptance records preview/apply target counts, proves running containers and Compose images were protected, and confirms the rollback archive remains readable. This does not authorize unrelated cache, volume or container cleanup.

Good: a Compose-normalized writable upload bind with omitted `read_only` passes and records `readOnly=false`; an explicit `read_only=true` fails. Bad: infer read-only from an omitted JSON field or remove the only rollback copy before cleanup.

Wrong: require `read_only` to be present in Compose's rendered mount JSON, or delete the previous image tags before preserving them. Correct: interpret only an omitted `read_only` as Compose's writable default, reject explicit read-only mounts, export old owned images to the data disk before an authorized cleanup, and document `docker load` as the first rollback step.

An explicit user instruction to retain only the latest deployed images overrides the default previous-image retention policy for that cleanup. Protect all existing container image IDs, including stopped containers, plus images resolved from each project's actual effective Compose configuration; do not treat the newest registry tag or creation date as authorization to upgrade services. On hosts whose containers were created through different overlay subsets, do not select one arbitrary container's `project.config_files` label as the complete current deployment entry: load the actual project directory and its `.env`/`COMPOSE_FILE`, then verify all original runtime references too. Freeze exact IDs/tags/digests and recheck them before explicit `docker image rm --no-prune` without force. No container, volume, network or builder-cache removal follows from image-only authorization. Parent/base image records may be removed when unused while layers remain referenced by current child images.

Cleanup acceptance compares complete mount records keyed by destination and tag/digest collections as sets, since Docker inspect arrays can reorder without container changes. Record failed array-order assertions separately and use an independent read-only verification instead of rerunning deletions. Image-size sums double-count shared layers; image record removal can leave filesystem free space unchanged because BuildKit retains those layers. Report actual filesystem deltas and the remaining builder-cache total independently; do not call retained build cache reclaimed space or silently run builder prune. Actual latest-only image cleanup evidence: `.trellis/tasks/12-19-adun003-docker-image-cleanup/`.

When updating the collection worker, stop or defer deployment while it has active tasks. Its existing startup recovery saves terminal operation records again via `saveLocked`, which refreshes `operation.updatedAt`. On both sides of a worker restart, compare complete parsed operation records with only that known timestamp omitted, including their file identities, status and product metadata. Keep raw byte comparisons for checks that occur before a restart. See `.trellis/tasks/12-23-nas-auto-full-release/` for the first byte comparison rollback and the successful semantic verification.

## Scenario: Updating owned OCI application images

### 1. Scope / Trigger

Applies to updates of the existing OCI NAS stack, including a coupled app/worker release beside helper-managed products, Caddy and the independent n8n project.

Operators may query the target through an authorized local OCI CLI or the existing OCI CLI on Instabox, then use the established OCI SSH route or `ssh -J instabox` respectively. For the jump route, verify the unique instance and primary VNIC through the CLI, verify the guest ID against IMDSv2, and keep the authorized guest SSH identity on the operator machine. CLI and jump-host success are access evidence. Staging, ARM64 build, migration checks and Compose cutover run on the confirmed OCI guest. Verify transferred bytes against the frozen source manifest before extraction. The same deployment and rollback checks below apply to both routes. [Instabox release runbook](../../../docs/oci-nas-release-via-instabox.md)

### 2. Signatures

Build frozen source in a separate staging directory with an immutable release tag and `org.opencontainers.image.revision`. Stop only changed owned services, then apply `docker compose up -d --no-deps --no-build --pull never --wait --wait-timeout 120 nas-collection-worker nas`. Use existing worker Bearer authentication over protected stdin to read `/v1/settings` and `/v1/capabilities`.

### 3. Contracts

Finish builds before downtime. Keep old images, effective configuration, source membership and a private state backup. A stopped WAL database and all present sidecars may be copied together while all owners remain stopped; open only that isolated writable copy and export with SQLite backup semantics. Never use this procedure to copy a live main file or ignore its WAL. Preserve mounts, environment mappings, helper identity and unrelated containers. Mark publication before the first source write; track original and newly introduced files for complete source rollback. Attempt configuration recovery even if a rollback stop fails. Same-schema image rollback preserves post-release writes; historical database restoration is a separate decision.

When the release also replaces the engine helper, take the stopped-copy backup for its managed `state/state.db` and any WAL/SHM as well. A read-only directory bind that worked while the helper was active can fail after its last SQLite connection closes and removes the sidecars. Check helper integrity, zero active tasks and complete schema/row digests before stopping, in the isolated backup and after restart. For worker settings, compare the entire authenticated `/v1/settings` response except the per-request `traceId`; if the new release intentionally ships changed display descriptions, compare exactly those descriptions to the frozen contract and keep field order, persisted values, limits, revision and instance identity in the equality check. See `.trellis/tasks/12-25-nas-auto-fe5018e-release/` for the coupled rollout.

For a worker-only patch, leave the main application running. Require existing operations to be in confirmed terminal states (`published/failed/canceled`), then recheck the same operation membership and immutable request/state/files/bytes/attempt/resume binding after the old worker has fully stopped and again after startup. A new or changed operation before publication aborts the switch and restores the old worker. Hash retained failed-fragment bytes before/after without clearing or retrying them. Use an actual read-only WAL connection with SQLite backup semantics for the still-live application database, through the trusted container SQLite when the host version cannot parse STRICT tables; do not substitute a stopped-file-copy procedure for this case. Set a private umask inside the backup container or explicitly restrict the resulting isolated backup file. The worker has no HEALTHCHECK, so both deployment and rollback need bounded authenticated readiness plus actual image-ID verification.

An authorized uncommitted fix must be overlaid on the frozen Git archive and recorded as such, with a complete file manifest and content digest (for this deployment, `io.qiku.source-sha256` and `io.qiku.working-tree-patch=true`). A HEAD revision label alone does not identify dirty source. Server operational scripts must support the detected host interpreter (this OCI host uses Python3.8; use `os.path.commonpath` or a version guard rather than unconditionally calling `Path.is_relative_to`; `str.removeprefix` also requires a newer interpreter). Distinguish a frozen-source ARM64 test executable in the candidate runtime from the actual deployed service binary; verify the latter independently by image and executable digest. A Dockerfile `FROM` must use a verified local image reference or supported repository digest, not a bare `sha256:<image ID>` interpreted as a repository/tag; inspect the local reference before and after building the runner. Retain failed task-owned candidate directories before a guarded retry rather than overwriting evidence or rebuilding unchanged product images.

On Windows, freeze committed source with `git -c core.autocrlf=false archive` and compare each archive member against the exact `git show <commit>:<path>` blob before upload. Git archive can otherwise apply checkout newline conversion. Record the immutable complete source-manifest digest and build on OCI from that isolated tree. Diagnose CRLF-only differences separately from actual code changes; do not rewrite hundreds of unchanged live files or rebuild an accepted worker solely because a previous deployment tree has different newlines. An unchanged worker decision also needs its dependency closure/build inputs plus actual accepted image and executable identity. Publish only the reviewed semantic change membership; keep deployment-owned `.env`, overlays and Caddy out of general source replacement.

Freeze and restore safe regular-file modes as well as bytes: keep the outer staging directory private, but do not let a private `umask 077` make public build inputs root-only. Vite can copy those modes through to static assets in the runtime image. Check every served asset is readable as the image's actual non-root UID and request the copied `/favicon.svg` from the isolated candidate. A root-owned byte manifest or healthy `/healthz` response does not prove a static resource is readable. If correcting only file permissions, compare the application binary and every asset digest before and after, then replace only the affected image.

For a NAS-only release, retain the worker, helper, products and proxy identities. Build the main image natively on OCI, run the frozen Go checks in its backend build stage, and bind candidate validation to `build.complete && build.passed`, actual ARM64 image ID, revision/content labels and extracted binary SHA256. The reusable upload verifiers require modern Python/SQLite (`Path.is_relative_to`, STRICT schema), so use a trusted existing worker runtime as an isolated test runner with `--network none`, read-only source/binary mounts and a new task-owned writable scratch root; never mount production data or tokens. `verify_upload_settings.py --binary <candidate>` plus `verify_uploads.py --binary <candidate> --case lifecycle` exercise settings compatibility and the current image/comic signature, decode and pixel admission policy. Bind counts to the actual frozen verifier: the extension-policy release exercises73 lifecycle assertions rather than inheriting the preceding66; its78 passing settings assertions still use the separately documented schema13 verifier copy. Preserve raw limitation text and add the OCI execution context separately.

Keep verifier failures distinct from product failures. If a frozen verifier has a proved stale schema assertion, retain its original failed result and permit only a documented exact assertion change in an independently mounted verifier copy; preserve both digests, the exact replacements and candidate executable binding. Do not modify frozen source, imply the original verifier passed or rerun already successful suites just to repair result collection.

A same-schema release that encounters existing foreign-key violations must first record `integrity_check=ok`, schema and the complete sorted `PRAGMA foreign_key_check` row multiset in a private consistent read transaction. The default database checker still rejects any violation. A task-specific explicit exception may allow only the exact previously proved row multiset/digest, with the affected business rows also covered by full-row digests; compare the original clone, live baseline, post-candidate clone, cutover preflight, stopped backup and deployed database. New or changed violations abort. Never delete business rows to pass deployment, report zero violations or generalize this exception to a schema migration. The latest-upload rollout's baseline has four existing violations in `comic_chapter_items` and `jobs`; their repair is separate work.

Public HTML can contain Cloudflare Analytics injection selected by User-Agent. Preserve raw response hashes and require exact origin HTML; public comparison may remove only the independently observed narrowly matched beacon script, then require the remainder to match the candidate byte-for-byte. All application JS/CSS/worker/icon files remain exact-byte checks. Do not disable Cloudflare features or normalize arbitrary scripts/HTML merely to pass acceptance.

### 4. Validation & Error Matrix

- Read-only SQLite mount fails after shutdown: retain stopped snapshot and recover service; verify backup using an isolated copy, without weakening the production data mount.
- Partial source publication fails: restore original source/configuration and remove only owned new files; do not leave a mixed build tree.
- Worker is running without a HEALTHCHECK: require authenticated read-only probes before reporting ready.
- A rollback step fails: record each result; never report service or state restoration without verification.
- Byte manifests differ only because an archive applied CRLF conversion: regenerate an exact Git-blob archive before building, retain the diagnostic separately, and re-evaluate actual service scope. Do not call newline-only drift a product fix.
- Host Python cannot run the reusable verifier: use a verified modern container interpreter and SQLite without production mounts, rather than modifying the verifier or weakening the checks.

### 5. Good / Base / Bad Cases

Good: rebuild changed app/worker, compare actual image IDs/revisions and preserve the other container IDs. Base: unchanged helper source and locks allow retaining its original image. Bad: recreate the entire stack, infer worker readiness from running, or call a retained database backup automatic state recovery.

### 6. Tests Required

Verify source hashes, actual ARM64 image identity, normal shutdown, snapshot integrity/FKs, preserved account/data counts, authenticated worker settings/capabilities, anonymous app API denial, HTTPS health and frontend hashes. Compare mounts/ports and environment as mappings, plus unchanged proxy files and unrelated container identities. Keep production acceptance distinct from historical local integration results.

Before any downtime, execute the exact read-only schema/count/immutable-field queries that the rollout will use against the live database via modern SQLite. Capture the files to be replaced and their original hashes immediately before cutover; recheck after stopping and before each write. This detects concurrent edits during the recorded window; do not claim coverage of an earlier build window without an earlier captured baseline. When updating only NAS, verify the existing worker executable digest and settings/operation facts remain unchanged and revalidate all canonical/alias public hosts against the new frontend assets.

Docker may serialize empty `NET_HOST_0004`, `DnsSearch` and `DnsOptions` as either `[]` or `null` after an otherwise identical Compose recreation. Normalize only these empty optional arrays before full HostConfig comparison; preserve and compare every nonempty value. Record actual publication and restored member lists even on failure. If this check triggers a guarded rollback, verify original source/configuration/image and business facts before retrying in a new operation directory; retain the initial baseline and failed result instead of rewriting them to fit the new container ID.

### 7. Wrong vs Correct

Wrong: assume a stopped WAL database always opens on a read-only directory, or set the rollback flag after copying all source. Correct: operate on a complete stopped snapshot in isolation and arm source recovery before the first mutation. Evidence: `.trellis/tasks/archive/2026-12/12-13-oci-latest-deploy-1213/{summary.md,backup-fix-probe.json,rollout-result.json,verification.json}`.

Wrong: report the latest Git label while building converted/unverified archive bytes or reuse an unbound candidate executable. Correct: verify exact archive blobs, manifest/content labels, OCI build termination and candidate/deployed binary identities independently. Sources: `.trellis/tasks/archive/2026-12/12-19-oci-native-latest/{research/release-scope.md,source-manifest.json,staging.json,build-evidence.json,candidate-result.json,preflight.json,review.md}` plus final cutover/verification evidence.

## Scenario: OCI release with an incompatible schema downgrade

### 1. Scope / Trigger

Applies when a NAS-only release raises `PRAGMA user_version`, including the comic schema12→13 upgrade. A successful same-schema image rollback procedure cannot be copied unchanged.

### 2. Signatures

- Build and bind the native ARM64 candidate by frozen source digest, image ID and extracted `/app/nas` SHA256.
- Generate a live read-only SQLite `backup()` into an isolated writable clone for rehearsal. Before cutover, stop only NAS, confirm exit/PID0, copy all existing DB/WAL/SHM members into a new private directory and generate a verified consistent backup there.
- Cutover remains `docker compose up -d --no-deps --no-build --pull never --wait --wait-timeout 120 nas`; keep other service identities and configuration.

### 3. Contracts

Rehearse with the actual candidate executable, no network, no production media or tokens and an isolated clone. Compare sorted full-row digests of all old tables and the exact added table set; do not export rows. At production cutover, separately preserve credential/session, media, per-user progress, accepted collection, upload, worker-operation and settings facts.

Recovery must stop and confirm the current NAS has PID0 **before** determining the database schema from a complete stopped copy. Reading schema12 while migration is still running does not authorize a downgrade: it could commit13 before the later stop. Version probing failures must not bypass a separate bounded availability attempt using the current verified compatible configuration. Never automatically restore historical database bytes over post-release writes.

### 4. Validation & Error Matrix

| State after confirmed stop | Recovery |
| --- | --- |
| Old supported schema12 | Guarded restoration of this release's source/image/config may restart the old application |
| New schema13 | Preserve and restart the validated schema13 candidate; refuse old image downgrade |
| Unknown/unreadable schema | Refuse downgrade and database overwrite; retain diagnostics, independently attempt current verified configuration |
| Source/config changed by another actor | Refuse to overwrite; report recovery result honestly |

### 5. Good / Base / Bad Cases

Good: clone12→13 preserves every old table, then production keeps original user/progress/task facts and only NAS changes. Base: a same-schema release retains its existing guarded image recovery. Bad: inspect schema12 before stopping a migrating process and then restore the schema12 image against a committed13 database.

### 6. Tests Required

Require clone integrity/FK checks and old-table row preservation, exact image/binary binding, production backup SHA, before/after immutable business facts, unchanged non-target containers and current canonical/alias asset/Origin checks. A verifier's exit0 is insufficient: its actual report name and schema must be read; some reusable protocol reports omit an `artifact` field and need separate read-only executable/command binding. Keep failed orchestration diagnostics and already passed reports; do not rerun or rewrite them merely to fix the collector.

### 7. Wrong vs Correct

Wrong: use a schema12 image as the universal fallback, or call homepage asset checks an exhaustive lazy-import traversal. Correct: choose recovery after stopping and inspecting actual schema, bind actual executable identity, and state exactly which entry and dynamic assets were checked. Evidence: `.trellis/tasks/archive/2026-12/12-19-oci-latest-comic-series/{review.md,candidate-result.json,preflight.json,rollout-result.json,verification.json,deploy/runbook.md}`.

## Scenario: OCI public ingress for a Compose deployment

### 1. Scope / Trigger

Applies when the user authorizes OCI ingress for an existing Compose deployment. Verify the actual instance VNIC and associated NSG before writing; do not infer association from an open console tab.

### 2. Signatures

Read `get_instance`, `list_vnic_attachments`, `get_vnic`, `list_network_security_group_vnics`, and `list_network_security_group_security_rules`. Add only missing entries with `add_network_security_group_security_rules`, then independently read the rules again. Keep before/after evidence separate.

### 3. Contracts

Public ingress requires `direction=INGRESS`, `source_type=CIDR_BLOCK`, `source=NET_IP_0003`, `is_stateless=false`. TCP uses protocol `6`, UDP uses `17`; configure the requested `destination_port_range`, leaving `source_port_range` absent. Expose only published business ports (for the HTTP/BT deployment: TCPNET_PORT_0002, TCPNET_PORT_0003, UDPNET_PORT_0003); keep component management ports on loopback. Preserve existing SSH and egress rules. A group shared with other VNICs requires reviewing that expanded impact before modifying it.

If the user explicitly requests additional management ports, add only those authorized cloud entries. Record OCI rule readback separately from Docker publish addresses and actual HTTP availability; a cloud-only request does not itself prove a loopback-published management service is externally reachable. If current SSH inspection fails, label prior port bindings as historical evidence.

For explicit Docker/public management exposure, preserve helper-owned fixed templates and container identity checks. A dedicated Compose ingress may use host networking to bind only the real VNIC address and authorized ports, forwarding to the same host-loopback ports. Use an immutable verified local image, nonroot UID, read-only code/rootfs, no capabilities or privilege escalation, bounded connections/resources/timeouts, and no Docker socket or credential/data mounts. This host-network path traverses INPUT rather than Docker DNAT/FORWARD: insert only the requested ports on the actual NIC before an existing REJECT, persist the exact tagged rule in the existing firewall manager, validate candidate syntax, and preserve other rules. Record .env/Compose/code persistence and rollback without overwriting later user changes. Never rewrite helper templates or credentials just to expose an admin page.

### 4. Validation & Error Matrix

- Source type NETWORK_SECURITY_GROUP with the group itself as source → allows group members, not arbitrary public clients.
- Source ports restricted to the destination service port → typical public clients using ephemeral ports do not match.
- Local key decryption or fingerprint match succeeds but cloud returns401 → cloud authentication is not verified.
- TCP connects but UDP probe has no verified response → report UDP rule readback separately from UDP payload acceptance.

### 5. Good / Base / Bad Cases

Good: confirm the target's VNIC identity and group membership, add only missing correctly scoped rules, then check public HTTP and asset digests. Base: correct rules already exist, so make no mutation. Bad: change host INPUT solely because Docker's published port times out without checking whether SYN packets reach the physical interface.

### 6. Tests Required

Record source type, CIDR, transport, both port ranges and statefulness from the real API response; prove existing rule IDs are retained. Check public health and frozen frontend digests through a client with application proxy disabled, plus same-origin invalid login versus cross-origin rejection. UDP evidence needs a unique probe transaction or correlated packet capture. Keep true SSH values only in the ignored local connection record and do not save key material or passphrases in evidence.

A local TUN may intercept raw sockets even when HTTP proxy variables are unset. If SSH closes before a banner or TCP/HTTP conclusions conflict, compare an explicitly selected physical-interface socket before assigning fault to the server. Avoid changing global routes/proxy state for a diagnostic connection. Admin HTTP checks must follow same-target redirects and preserve test cookies; Jackett's cookie-test redirect without a cookie jar can return400 despite a healthy login page. Do not record returned cookies or raw management HTML that may contain API keys. Verify original container IDs/image IDs/ports and helper readiness after ingress deployment.

### 7. Wrong vs Correct

Wrong: specify8090 as both source and destination port, use the NSG itself as public source, or count unrelated background UDP as probe traffic. Correct: use public CIDR source with unrestricted source ports and the requested destination port, then separately verify each transport. Source: `.trellis/tasks/archive/2026-12/12-12-oracle-auto-compose/oci-network-before.json`, `oci-network-after.json`, and `public-check.json`.

## Scenario: Cloudflare HTTPS in front of the OCI Compose app

### 1. Scope / Trigger

Applies when an orange-cloud hostname fails although the app's custom HTTP port works. DNS A records select an address; they do not map standard HTTPS to HTTP8090.

### 2. Signatures

Use persistent `deploy/Caddyfile` and a final `deploy/compose.https.yaml` overlay appended to `.env`'s `COMPOSE_FILE`. The dedicated `nas-https` service publishes TCPNET_PORT_0006/NET_PORT_0010 and reaches `reverse_proxy nas:NET_PORT_0002` on the existing engine network. Pin the verified image digest. Validate edited files with `docker compose run --rm --no-deps --pull never nas-https caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile`; apply only after success with `docker compose up -d --no-deps --no-build --pull never --force-recreate --wait --wait-timeout 60 nas-https`.

### 3. Contracts

Keep DNS proxied, provide a valid hostname certificate at the origin, and use Cloudflare Full (strict). Set `NAS_PUBLIC_ORIGIN` to the full HTTPS origin and `NAS_COOKIE_SECURE=true` explicitly in the effective nas environment. Keep the original app image/mounts/ports and helper-owned products. Persist `/data` and `/config` in dedicated certificate/config volumes; never remove them during a normal proxy update. With `admin off`, runtime reload is unavailable; file edits require container recreation. Recreate also refreshes single-file binds after an editor's atomic replacement. Preserve the private `:8081/healthz` probe contract without publishing it.

For an additional component hostname, first identify the container actually published on the authorized host port, then use its verified fixed Docker DNS name and internal port if it shares Caddy's network. MoviePilot host19130 maps to container3000; `NET_IP_0001:NET_PORT_0007` inside a bridge proxy addresses the proxy itself. Preserve helper-owned loopback publication and product authentication; adding an independent component hostname does not change the main app's unique origin. Record the stable installation-specific name and recheck it after a product reinstall. Validate the new certificate, anonymous component page, referenced assets, unchanged container identities and the original NAS hostname; do not copy browser sessions from the IP origin to the new hostname.

### 4. Validation & Error Matrix

- Proxied DNS plus no standard origin listener or ingress → Cloudflare522 can persist despite a working custom app port.
- Invalid/untrusted origin certificate → repair hostname/certificate validation before selecting Full (strict); do not downgrade to Flexible or disable verification.
- File validation fails → retain running proxy; do not recreate it.
- Default automated User-Agent gets403 but browser works → preserve the observation and test a normal browser UA with full TLS verification; do not disable Cloudflare security.
- Local TUN/TLS failures versus successful real origin-to-edge access → label client path separately, without converting failed local probes into acceptance.

### 5. Good / Base / Bad Cases

Good: valid standard HTTPS origin, independently read-back OCINET_PORT_0006/NET_PORT_0010 rules, strict edge mode and unchanged app data. Base: all entries/listeners already exist, so validate without replacing them. Bad: point DNS at the same IP again, add `:NET_PORT_0002` to an A record, or trust a rendered GET as write-boundary proof.

### 6. Tests Required

Verify the origin certificate's SAN, issuer and validity with normal CA checks, actual Cloudflare Server/CF-Ray, public health, frozen frontend assets, `scripts/verify_origin.py`, and the existing browser page. Preserve account/setup state and other container identities. Cloudflare Analytics may inject a known external beacon into HTML: keep exact hashes for unchanged assets, separately verify the origin HTML hash and narrowly bounded known transformation; do not claim edge HTML byte identity. Record browser login observations separately from native browser POST assertions, and do not reuse user credentials solely for verification.

### 7. Wrong vs Correct

Wrong: `caddy reload` with `admin off`, restart a stale bind after atomic editing, delete certificate volumes, or use `curl -k` as certificate evidence. Correct: back up the host file, validate from a fresh temporary container, recreate only `nas-https`, check health and real HTTPS, and retain certificate data. Sources: `.trellis/tasks/archive/2026-12/12-12-cloudflare-nas-https/{summary.md,maintenance.md,https-verification.json,origin-check.json,final-check.json}`.

## Scenario: Additional NAS hostnames with the existing single-origin application

### 1. Scope / Trigger

Additional NAS hostnames must retain their URLs and reach the same8090 application without replacing its pinned image. Adding proxy hostnames alone serves GET but fails browser writes against the configured unique `NAS_PUBLIC_ORIGIN`.

### 2. Signatures

Use separate exact-host Caddy sites. Within an explicit `route`, reject a present Origin unless the **entire** `{http.request.header.Origin}` equals that site's full approved HTTPS origin, conditionally convert only that exact value to the existing canonical origin, then `reverse_proxy nas:NET_PORT_0002`. The deployment fragment and executable probes are recorded under `.trellis/tasks/archive/2026-12/12-14-nas-alias-https/`.

### 3. Contracts

Keep the main app's `NAS_PUBLIC_ORIGIN`, `NAS_COOKIE_SECURE=true`, image, direct8090 listener and configuration unchanged. Keep an absent Origin absent and preserve Fetch Metadata, Cookie and Host. The gateway checks every supplied Origin, including on GET; wrong/sibling/canonical origins on an alias are rejected. Host-only cookies require a separate login for each hostname. Do not share or copy browser sessions.

Caddy v2.11.9 joins the complete header value slice with commas for the placeholder; a single exact CEL equality therefore rejects duplicate values and comma lists. Normal `header` and `header_regexp` matchers accept any matching value and cannot establish uniqueness. Use `header Origin *` only for presence, including an explicit empty field, followed by the full-value equality check. Explicit route ordering must put rejection before conversion. Other Caddy versions require equivalent source/runtime verification.

### 4. Validation & Error Matrix

Empty setup JSON with an exact allowed Origin or absent Origin reaches the app's400 parameter validation without account mutation. Empty/null, wrong scheme/port, foreign/canonical/sibling values, path/query/fragment/userinfo, duplicate headers and comma/space lists yield403. Exact Origin plus cross-site Fetch Metadata remains403 in the app. Forged forwarding headers cannot admit a rejected request. Keep the original canonical and direct8090 behavior unchanged.

### 5. Good / Base / Bad Cases

Good: strict per-alias admission precedes conditional translation and real pinned-image probes pass. Base: existing sites and application config remain byte-identical while only new sites are appended. Bad: unconditionally replace Origin, use an any-value matcher as an allowlist, clear the configured application origin, or treat a working login page as write-boundary proof.

### 6. Tests Required

Validate the complete candidate with the deployed image and existing protected n8n environment. Before touching production, run the same alias rules in an unpublished temporary container and test actual separate Origin fields in both orders, double-valid, allowed-plus-empty and an empty single field. Then check normal-CA origin/public HTTPS, Cloudflare response identity, health, backend HTML and asset hashes, HTTP redirects retaining hostname/path/query, protected anonymous401 and the original products. Compare other container IDs, image IDs, environment mappings, destination-keyed mount mappings, ports and persistent certificate mounts. No credential login or real media download is needed for this configuration acceptance.

### 7. Wrong vs Correct

Wrong: convert a matching value from a duplicate-header request and hide the other value from the application. Correct: reject the complete invalid value collection first, convert only a unique exact per-site HTTPS origin, and retain all other application protections. Back up the exact live file, validate, recreate only the proxy, and roll back only when the current file still matches this rollout's candidate. Sources: task `research/origin.md`, `deploy/aliases.caddy`, `preflight.json` and final deployment/verification evidence.

## Scenario: Independent n8n beside the OCI NAS deployment

### 1. Scope / Trigger

Applies to the independent `/opt/n8n` Compose project added beside the NAS application. Do not introduce n8n into the fixed helper-managed product templates or NAS database.

### 2. Signatures

Use `sudo docker compose --project-directory /opt/n8n config --quiet` and `up -d --no-build --pull never --wait --wait-timeout 240`. The services are `postgres`, `n8n`, `task-runners`; main HTTP5678, broker5679, runner health5680 and PostgreSQL5432 remain unpublished. Only n8n and Caddy join the external `n8n_proxy` network.

### 3. Contracts

Pin official application/runners to the same verified version and immutable digests. Current accepted version is3.5.6 with PostgreSQL18.7. Set `PGDATA=/var/lib/postgresql/data` explicitly with the persistent database volume; persist `/home/node/.n8n` independently. Store database passwords, permanent `N8N_ENCRYPTION_KEY` and runner token only in root-protected server files. The application role owns only its database without superuser/createdb/createrole privileges. Runner receives the broker token, no database/encryption secrets, no host mounts, UID65532 and a read-only root with bounded `/tmp`.

Use current `N8N_WEBHOOK_URL` and `N8N_EDITOR_BASE_URL` with the full public HTTPS origin. Caddy explicitly replaces XFF with its socket peer and supplies public Host/HTTPS; `N8N_PROXY_HOPS=1` therefore trusts only Caddy. This intentionally records the Cloudflare peer rather than claiming validated end-user IP attribution. Do not set hops2 without changing and testing the actual trusted forwarding chain.

First owner registration is user-owned. Protect both `/setup` and the unauthenticated `/rest/owner/setup` API, accounting for Express case and trailing-slash behavior. The current site uses a case-insensitive path regex plus Caddy Basic authentication limited to setup/owner paths. Plain bootstrap credentials remain only in ignored `.trellis/local/n8n-bootstrap.txt`; Caddy receives only a server-held bcrypt hash. Normal login and webhooks remain outside that gate.

### 4. Validation & Error Matrix

`/healthz`200 proves process reachability; `/healthz/readiness`200 also proves database connection and migrations. Runner and broker `/healthz` must be checked independently: Compose reports a running service without a configured healthcheck as ready. Anonymous protected signup requests must return401; an authorized empty signup POST must reach n8n and return400 without changing `showSetupOnFirstLoad`. n8n3.x anonymous `/rest/settings` omits version and full callback configuration; use `n8n --version` and a strict environment allowlist rather than weakening authentication or exporting full inspect data.

### 5. Good / Base / Bad Cases

Good: independent volumes, non-superuser migrations, normalized forwarding, valid origin certificate, protected first owner and unchanged existing services. Base: only restart/recreate the owning service while preserving secrets and named volumes. Bad: expose5678/5432 publicly, trust arbitrary Cloudflare-like headers, protect only the visible signup page, regenerate encryption keys, or infer runner execution coverage from a running container.

### 6. Tests Required

Check official image/version identity, effective Compose syntax, database role/migrations, main readiness and independent runner/broker health. Test signup canonical, uppercase, trailing-slash and encoded paths, authorized empty-body validation with owner state unchanged, normal origin TLS validation, real Cloudflare assets and original hostnames. Recreate n8n and compare persisted settings, database identity, image, mounts and environment **as mappings**; Docker environment arrays may reorder during equivalent recreation. Owner login, WebSocket sessions and real workflow execution remain separate user acceptance.

### 7. Wrong vs Correct

Wrong: compare environment arrays by order, copy full Docker environment into evidence, or back up only PostgreSQL while losing the credential encryption key. Correct: compare key/value mappings in memory and record equality only, export only known public configuration, and preserve database, n8n persistent folder and protected key files together. Sources: `.trellis/tasks/archive/2026-12/12-12-oci-n8n-https/{summary.md,maintenance.md,research/n8n-deployment.md,verification.json,persistence.json}`.

> `NET_` 网络端点与来源见[本地记录](../../local/markdown-network-endpoints.md)。
