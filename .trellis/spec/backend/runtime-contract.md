# Backend runtime contract

## 1. Scope / Trigger

Applies to all changes in `cmd/nas/`, `internal/app/`, Docker environment wiring, or the shared API. This is the actual first-release contract, not a future architecture proposal.

## 2. Signatures

- `app.LoadConfig() (Config, error)` validates all `NAS_*` parameters.
- `app.Run(ctx context.Context, config Config, logger *slog.Logger) error` owns database, HTTP listener, workers, and graceful shutdown.
- `app.RunAccountMaintenance(ctx context.Context, args []string, input *os.File, output io.Writer, diagnostic io.Writer) int` handles explicit CLI arguments before `LoadConfig`; no arguments alone selects the normal service. See [Account lifecycle](./account-contract.md) for the exact reset command, supported schema and separate acceptance status.
- `(*App).openSource(item Item) (*os.File, error)` validates the registered canonical library path and opens a relative path through `os.OpenRoot`.
- `(*App).file(w http.ResponseWriter, r *http.Request)` delegates seekable streaming to `http.ServeContent`.
- `validNewPassword(password string) bool` in `auth.go` is the shared policy for setup and changing a password; `newPasswordHint` supplies the Chinese rejection message. Existing-account authentication and current-password reauthentication retain legacy compatibility.
- HTTP payloads and paths are defined in `docs/api.md`; Go models are in `models.go`.
- SQLite schema v1 is `schemaV1` in `store.go`; additive `schemaV2` adds downloads, download_files, download_operations; `schemaV3` adds resource collection tables; `schemaV4` adds private external connection references, durable actions and expiring choices; schema5 adds credential revisions and compatible session metadata; raw `schemaV6` adds five STRICT backup tables and disabled defaults without preparing a backup root. Schema7 safely rebuilds the historically single-user table and adds family roles/enablement/library grants. Schema8 adds durable target preferences, attention projection, completed-directory mappings and observations through [Automation](automation-contract.md). Schema9 adds physical content recycling and frontend retention settings through [Content recycle](./recycle-contract.md). Schema10 adds personal comic/video/image albums and member relations through [Media albums](./media-album-contract.md). Schema11 adds dedicated local-upload targets, sessions, manifest pages, files and parts through [Local upload](./upload-contract.md). Schema12 adds library-local video series, episode metadata and frozen download grouping through [Video series](./video-series-contract.md). Current `PRAGMA user_version` is12 even when optional adapters are unavailable. Preserve users, sessions, libraries, items, user_items, progress and jobs. See [Download contract](./download-contract.md), [Collection contract](./collection-contract.md), [External collection contract](./external-collection-contract.md), [Account lifecycle contract](./account-contract.md), [Backup storage contract](./backup-storage-contract.md) and [Family sharing contract](./family-sharing-contract.md).
- Content types are `video/image/comic/novel/music`. Schema v1 type columns have no four-type CHECK; music reuses `duration`, so preserve existing databases without a migration or rebuild.
- Video scan admission and enrichment stay in sync: `.flv` is accepted case-insensitively as `video/x-flv`, while `.ts`/`.m2ts` remain `video/mp2t`. The bounded `ffprobe` and thumbnail `ffmpeg` format whitelist must include `flv` as well as the existing MOV/Matroska/WebM/AVI/MPEG-TS/MPEG containers; a missing whitelist entry is a failed enrichment, not a reason to remove an indexed source. Keep the whitelist in one shared constant when both commands use it.

## 3. Contracts

- Schema1 originally had a single administrator; current family sharing supports admin/viewer accounts and explicit library grants. Primary admin ID1 remains enabled/admin. Password hashes use bcrypt; session secrets are random and only their hashes are stored. HttpOnly SameSite cookies authenticate every media endpoint. Default-deny route admission, current SQL grants and account-bound browser requests follow [Family sharing](./family-sharing-contract.md).
- Setup and the `newPassword` field of `POST /api/account/password` accept only 10–72 characters from U+0021–U+007E (the same count in UTF-8 bytes), containing all four ASCII classes: `A–Z`, `a–z`, `0–9`, and punctuation in U+0021–002F / U+003A–0040 / U+005B–0060 / U+007B–007E. Reject Chinese, whitespace, controls, fullwidth characters and emoji, including when the required four classes are already present. Preserve password bytes without trimming/truncation. `/api/login` and current-password reauthentication must continue matching existing bcrypt hashes, including legacy Chinese passwords, without new complexity/character checks. Never log passwords or fragments. Online account mutation and session-list contracts are defined in [Account lifecycle](./account-contract.md).
- JSON uses camelCase; collection fields are `[]`, not `null`; API failures are `{ "error": "Chinese explanation" }`.
- `Config.PublicOrigin string` reads optional `NAS_PUBLIC_ORIGIN` (Compose `PUBLIC_ORIGIN`), default empty. Configuration and supplied request Origin must be a single complete HTTP(S) origin with a nonempty hostname and no credentials/path/query/fragment. Invalid configuration fails startup; invalid/repeated Origin fails writes with403. When configured, compare the complete origin exactly, including scheme and port, independent of the proxy-rewritten Host. Otherwise retain direct Host matching. Always reject `Sec-Fetch-Site: cross-site`; missing Origin remains compatible with CLI clients. Never infer trust from `Forwarded` or `X-Forwarded-*`. Keep `NAS_COOKIE_SECURE` independent. This fixes observed Instabox Host `127.0.0.1:8090` versus the configured public HTTPS origin without trusting caller-controlled proxy headers.
- The security middleware defers `discardUnreadSmallBody(w http.ResponseWriter, r *http.Request)` exactly once, covering successful responses and errors. It consumes only the unread remainder of known nonempty request bodies up to 64 KiB, without parsing or retaining them, under a one-second read deadline. The original body stream preserves its consumed position; normal EOF after partial/full handler consumption is expected, while unexpected EOF or another read error closes that connection. Restore the deadline only after success; after failure keep an already expired deadline so net/http's subsequent native body close cannot wait again. Skip unknown-length, larger and Expect-bearing bodies; never send 100-continue from this cleanup. If read deadlines are unsupported, skip the cleanup. Do not wrap or replace `ReadCloser.Close` semantics or add a global media write timeout. This preserves responses for Windows close-connection clients even when scan/logout/cancel handlers ignore a small JSON body. Handlers must not add separate repeated cleanup calls.
- The account decoder has one explicit oversized-JSON rejection exception: known `ContentLength>64 KiB`, before 413, sets close and may consume at most 64 KiB+1 actual bytes via `MaxBytesReader` under a local 250 ms read deadline. Expect or unsupported deadline means zero reads; unexpected EOF/error/timeout keeps the deadline expired, success/expected limit restores it. This does not change the shared cleanup's skip rules or accepted JSON limit. Go's native limit-hit close can additionally wait 500 ms; neither budget promises arbitrary-network delivery. See [Account lifecycle](./account-contract.md) for exact behavior and real HTTP regression assertions.
- Database lives at `NAS_DATA_DIR/library.db` on local storage, with WAL, foreign keys, busy timeout, and one connection. Never hold a transaction while probing or scanning files.
- Database snapshots use the shared lease and read-only checker in [Database snapshot contract](./backup-contract.md). Keep generation/verification/download/cleanup under the one snapshot mutex; never copy a live WAL main file or initialize a candidate through normal startup. Persistent backup consumers must reuse this service.
- Package-internal persistent-root/publication work follows the locally accepted [Backup root and publication contract](./backup-publish-contract.md); real target Linux/NAS validation remains pending. `NAS_BACKUP_DIR` defaults to canonical `DataDir/backups`; config loading is static and disabled/unbound startup does not probe/create that root. No new policy/history API, executor, scheduling or rotation is enabled by the root helper alone.
- Offline account reset is a separate existing-only path under the same canonical data-directory lease. It must not call normal database initialization, migrate, recover application jobs/external actions or clean caches. Its explicit schema support does not automatically follow the startup head version; a migration must review and test this support before widening it. Normal reset input/bcrypt work does not hold a write transaction.
- `UNIQUE(library_id, relative_path)` makes scans idempotent. User tags/favorites/progress are stored separately and survive rescans. Library removal deletes index state only; explicit content DELETE follows the [recycle contract](./recycle-contract.md).
- Jobs persist `queued/running/completed/failed/cancelled`. Startup returns interrupted running jobs to queued. Active scan/enrichment jobs have partial unique indexes; cancellation is persisted and also signals the worker context.
- Job claim/handle registration, cancellation/status update, completion/handle removal, and retry eligibility share `App.mu`. `POST /api/jobs/{id}/retry` returns 409 while the old executor is still stopping, even if its persisted status is already cancelled. A late cancellation must never signal a new retry's handle. Never requeue a cancelled enrichment automatically.
- A failed or inaccessible scan cannot mark unseen entries missing. An entirely empty scan conservatively retains old index records because an empty mount can mean disconnected storage.
- Runtime defaults: `NAS_ADDR=:8090`, `NAS_DATA_DIR=data`, `NAS_BACKUP_DIR=<canonical DataDir>/backups`, `NAS_MEDIA_ROOTS=media`, `NAS_WEB_DIR=web/dist`, `NAS_SCAN_INTERVAL_MINUTES=60`, `NAS_CACHE_MAX_MB=1024`, `NAS_MIN_FREE_MB=512`, `NAS_WORKERS=1`, `NAS_COOKIE_SECURE=false`. Media roots use the platform path-list separator. MinFree is a free-space baseline for derived cache/snapshot work; a target-only post-source check does not implement the later executor's complete peak-space admission.
- No full-media hash or transcode blocks initial registration. FFmpeg/probe work is asynchronous and bounded. Cache is derived data; never rewrite source media during reading or enrichment; explicit administrator recycle operations follow the separate recycle contract.
- Music extensions/MIME are defined centrally by `audioMIME`; OGG/OPUS use `audio/ogg`, AIF/AIFF use `audio/aiff`. Probe music duration and extract only attached artwork with the existing time/output/pixel budgets. No artwork is a successful `no_cover` enrichment result, not a failed job; unchanged rescans must not repeatedly probe those files. File changes return it to pending.
- TXT: 16 MiB source, 100,000 paragraphs; CBZ: 2 GiB, 10,000 pages, 32 MiB/page, bounded decompression. Path traversal, symlinks outside roots, encrypted/unsupported archives are rejected. Raster formats only; no active SVG media.
- TXT iterates `strings.Lines` before collecting non-empty paragraphs; do not `strings.Split` the complete input, since a bounded all-newline file otherwise allocates millions of string descriptors. Cover URLs include source mtime, size, and enrichment state, matching cache invalidation when sync tools preserve mtime.
- File length/offset fields use `int64`. Do not install compression/buffering middleware or a short global `WriteTimeout` over audio/video responses. A size/mtime ETag is weak, not a byte identity hash.
- Original-file browser downloads follow [Browser download contract](../frontend/browser-download-contract.md). `X-Qiku-File-Version` is an optional exact metadata-observation precondition checked on the opened file; mismatches return409 without source bytes. Preserve weak ETags and native Range. `download=1` forces attachment and optional canonical `downloadUserId` must equal the actual authenticated account, including HEAD; it never replaces Cookie authentication or library ACL.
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
| Oversized TXT / unsafe CBZ | Explicit 413/422; bounded work |
| Insufficient cache/backup space | Fail derived work; preserve source |
| Retry before cancelled executor has exited | 409; keep cancelled state until the existing handle is removed |
| Newer database schema | Refuse startup rather than guessing a downgrade |
| Invalid `NAS_PUBLIC_ORIGIN` | Refuse configuration loading; do not start service |
| Explicit public Origin exact match, empty setup JSON | Reach handler, return400; create no account/session |
| Foreign/malformed/repeated Origin, wrong configured scheme/port, or cross-site fetch metadata | 403 before mutation, even with forged proxy headers |

## 5. Good / Base / Bad Cases

- Good: a 5+ GiB sparse protocol fixture returns exact bytes beyond offset 4 GiB; the application does not allocate a file-sized buffer.
- Base: repeat a scan, keep the same item IDs/count and user state; read all five media types through an authenticated session.
- Password cases: `Aa1!abcdef` is a valid 10-byte fixture. `Aa1!中文` and `Aa1!abcdef中文` must fail regardless of their byte length or four classes. New passwords with leading/trailing spaces must fail rather than be trimmed. Existing lowercase-only or Chinese passwords remain usable for login.
- Bad: replace a source by a symlink to an outside secret, request `../`, import ZIP traversal entries, or retry a job while another active job owns its unique key. Reject without exposing source contents.
- Hardware acceptance: a sparse fixture proves offsets only. Decode/seek/throughput/RSS for real large video must be measured separately on the target NAS.
- Request-body completion boundary: a complete two-byte foreign-origin POST consistently returns 403, and a scan/logout request with an ignored small body delivers its exact success response, including clients sending headers/body in separate writes with `Connection: close`. Already parsed JSON retains its original value and does not cause a false connection-close header. An incomplete small body times out under the local one-second budget; large, chunked and Expect requests are not awaited by the helper. Service health and account/library state remain intact.
- Proxy origin cases: public HTTPS Origin may be allowed even when the observed Host is loopback, but only through explicit `NAS_PUBLIC_ORIGIN`; a wrong scheme or port, `null`, userinfo, path, query, fragment, multiple origins and forged forwarded headers must not pass. Default direct Host and no-Origin CLI compatibility remain covered.

## 6. Tests Required

`scripts/verify.py` uses isolated generated samples and asserts auth, cross-origin rejection, root boundaries, scans, all five types, Chinese tags/search, favorites/progress, CBZ natural order, UTF-8/GB18030, EPUB delivery, SQLite snapshot integrity, large-file HEAD/Range/suffix/416/304. Music assertions cover actual audio formats/duration, embedded/no-cover behavior, source bytes, Range/auth, personal state, and idempotent rescans. Lifecycle changes additionally need restart/cancel/retry, mount-unavailable retention, source preservation, and offline restore checks. Record actual execution in `docs/verification.md`.

Regression assertions: cancelling an executing job then retrying returns 409 until its executor is gone, after which it queues once; a source-size change with unchanged mtime changes `coverUrl`; a 4 MiB mostly blank TXT parses without allocating a string descriptor for every newline (review sample total allocation was approximately 13.6 MiB).

Run gofmt on modified Go files, then vet/build/tests. Temporary generated unit tests are executed and removed per user instruction. Do not report an empty `go test` suite as evidence of behavioral coverage.

Proxy deployments additionally execute `scripts/verify_origin.py --base-url <deployment> --public-origin <configured-origin> --output <evidence.json>` and an actual browser native fetch with empty setup JSON. The verifier sends no credentials, checks allowed-origin parameter rejection, foreign/invalid origins and forged forwarding rejection, absence of Set-Cookie, and unchanged setup state. A passing GET or rendered form alone does not prove writes survive proxy Host rewriting. Keep temporary behavior-test counts separate from this production evidence.

Password changes require the same input matrix against Go `validNewPassword` and TypeScript `validNewPassword`: 9/10/72/73-byte edges, each missing class, all 32 ASCII punctuation characters, and Chinese (including supplementary Han), fullwidth characters, whitespace, controls and emoji rejected even with all four classes. Use isolated real HTTP setup/login tests to assert invalid input persists no account, valid input returns201 and an HttpOnly session, bcrypt matches the unmodified input, stored legacy weak/Chinese passwords log in, wrong credentials fail, and a repeated setup cannot change the hash. `scripts/verify.py:generate_password() -> str` prefixes random verification credentials with four known classes; reuse it for application setup fixtures, leaving engine/source credentials independent.

Request-body cleanup changes require repeated real Windows close-connection POSTs with exact success/error statuses and live health checks, plus untouched/partially consumed/fully parsed body cases, the 64-KiB boundary, a stalled small sender, over-64-KiB/unknown/Expect skip cases, incomplete-body connection closure and unsupported-deadline fallback. Retain original reset failures and an old-artifact control; never convert a TCP reset into a successful HTTP assertion. Ordinary `io.EOF` after the handler has consumed the body is successful completion, not a reason to close an otherwise valid connection.

## 7. Wrong vs Correct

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

A transport smoke test may run the frozen collection package in an isolated short-lived container on the existing collection network, without production data or credentials. A read-only request to `http://nas:8090/healthz` can prove Docker DNS, private custom-port admission, default denial and independent proxy authentication. This does not prove a user's NAS media endpoint or a live upstream search/download. Remove generated test sources after compiling the probe, remove its owned container, and keep the probe digest and bounded result as separate evidence from deployed-worker capabilities.

When reusing a runtime image, copying a new `web/dist` directory merges it with old hashed assets. Count current frontend coverage by traversing references from the current `index.html` and its imported modules; do not treat every matching basename in the merged directory as part of the active build. Keep the effective Dockerfile and distinguish extra retained bytes from the current entry's dependency graph. Check disk space again after builds: BuildKit may reclaim intermediate cache automatically; an empty explicit cleanup plan means no cleanup command ran, not evidence of an explicit successful prune.

Alternatively, a reviewed incremental Dockerfile may remove only `/app/web/dist` inside the new image before copying the exact frozen asset set. This leaves the old image and rollback assets intact. Verify every new HTML, JS, CSS, worker and icon file through both the running container and the public endpoint. Post-release documentation synchronization is recorded separately and must not rewrite the frozen source manifest or imply a binary rebuild.

### 7. Wrong vs Correct

Wrong: `/data` has14GiB free, so unpacking a new runtime on the16GiB system filesystem must succeed. Correct: measure both filesystems, retain rollback materials, and truthfully document verified runtime reuse or individually archived unused image removal. No global prune is authorized by an upgrade alone.

## Instabox deployment addendum

For Instabox upload releases, bind the dedicated host directory `/data/home/software/nas/uploads` to the main service's `/uploads` as one writable bind mount owned by UID/GID 1000:1000. In the JSON returned by `docker compose config --format json`, Compose may omit `read_only` when the mount is writable by default; normalize an absent value to false, while an explicit true remains a rejection. Before pruning superseded production image references, export the immediately previous owned images to a private archive on `/data` and verify its manifest and digest. Restore that archive with `docker load` before invoking the matching source rollback procedure; keep the pre-switch database snapshot and post-switch database separate.

Compose preflight must assert exactly one `/uploads` bind mount with source `/data/home/software/nas/uploads`. A cleanup acceptance records preview/apply target counts, proves running containers and Compose images were protected, and confirms the rollback archive remains readable. This does not authorize unrelated cache, volume or container cleanup.

Good: a Compose-normalized writable upload bind with omitted `read_only` passes and records `readOnly=false`; an explicit `read_only=true` fails. Bad: infer read-only from an omitted JSON field or remove the only rollback copy before cleanup.

Wrong: require `read_only` to be present in Compose's rendered mount JSON, or delete the previous image tags before preserving them. Correct: interpret only an omitted `read_only` as Compose's writable default, reject explicit read-only mounts, export old owned images to the data disk before an authorized cleanup, and document `docker load` as the first rollback step.
