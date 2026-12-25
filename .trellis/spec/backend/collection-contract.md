# Resource collection contract

## 1. Scope / Trigger

Applies to `internal/app/collection_*`, `internal/collectioncontract`, `internal/collectionworker`, `cmd/nas-collection-worker`, collection UI, Compose overlays, desktop immutable images and the schema-v3 collection foundation. This explicitly extends the earlier RSS exclusion. Keep the original qB ownership, selection, revision and publication contracts authoritative for BT. External automation tools remain independent owners; the current schema-v4 API integration extends this foundation through the [external collection contract](external-collection-contract.md).

## 2. Signatures

- `collectionworker.LoadConfig() (Config, error)`; `collectionworker.Run(ctx context.Context, config Config, logger *slog.Logger) error`.
- `collectionworker.New(ctx context.Context, config Config, logger *slog.Logger) (*Service, error)`; `(*Service).Handler() http.Handler`; `(*Service).Close() error` owns shutdown.
- `(*App).startCollections()`, `(*App).runCollectionTask(ctx context.Context, task collectionTaskRecord)`, `(*App).importCollectionTask(ctx context.Context, task collectionTaskRecord)`.
- `(*App).addCollectionGate(ctx context.Context, gate *downloadGate, roots map[string]bool) error` integrates into every existing file/scan/cover access gate.
- Schema v3 adds `collection_sources`, `collection_subscriptions`, `collection_candidates`, `collection_previews`, `collection_tasks`, `collection_task_events`. Schema v4 adds external connection/action/choice references; schema 5 adds compatible account/session metadata through the [account contract](account-contract.md); schema6 adds disabled backup storage through the [backup storage contract](backup-storage-contract.md); schema7 adds [family roles and library grants](family-sharing-contract.md); schema8 adds [durable automation state](automation-contract.md). Upgrade each incremental version transactionally and reject versions above the [current runtime head](runtime-contract.md). Preserve all prior data.
- `collection_tasks.request_id` and `fingerprint` are unique. Candidate uniqueness is `(source_id,identity)`. Changes use optimistic `revision`.

## 3. Contracts

### Browser ↔ application

Authoritative wire fields: `.trellis/tasks/archive/2026-11/11-19-resource-collection-plan/api-contract.md`; user-facing deployment: `docs/collection.md`.

- Authenticated base `/api/collection`; same-origin protection, strict 64KiB JSON. Arrays must be `[]`, never null. Existing error shape `{error:string}` remains.
- `GET /capabilities`; source list/create/full PATCH, source test and RSS refresh; subscription list/create/full PATCH, preview and run; candidate pagination/ignore/acquire; preview/create task; task pagination/detail/events/actions.
- Source types `rss|web|local|remote|external`. RSS URL is write-only and stored in private files. Empty URL on edit retains the existing value. Public external entry accepts HTTP(S) without credentials/query/fragment.
- `POST /previews`: `{sourceId,url,path,profile:'video'|'audio',mode:'register'|'copy'}`. Returned preview binds source revision and input snapshot with expiry. Paths are root-relative, never arbitrary command arguments.
- `POST /tasks`: `{requestId,previewId,contentType,createLibrary,libraryId}`. Persist the same UUID across uncertain retries. Identical accepted input under the original UUID returns the original task; a duplicate fingerprint under a new UUID returns `409` with `{error,existingTaskId}` so the client can read the already persisted task. This field is emitted only for a real fingerprint conflict and is never an alias for the new request. Conflicting intent, expired previews and other `409` responses omit `existingTaskId`.
- Candidate acquire carries current candidate revision and target authorization; original qB flow still owns actual transmission and selection.
- Task actions `cancel|retry|retry_import` carry `revision`. `retry` accepts an explicitly canceled non-BT task only after its prior executor is confirmed stopped; it preserves the same task/operation ID and frozen private plan. Reconcile the original worker operation and call its failed/canceled retry endpoint rather than creating a replacement operation. `retry_import` reuses published data; BT control redirects to existing download workflow.
- `GET /tasks` counts and selects page row IDs under the same `state` filter and read-only snapshot, then reads only those rows' public task fields. Full plans and file manifests belong to internal task reads. Preserve descending creation time and the existing tie order for filtered and unfiltered pages. An empty page retains the matching total and returns `tasks:[]`.
- `GET /tasks/{id}` may add validated JMComic `albumId`, frozen fixed UAV `uavSite`, and `canDelete:boolean` only to the detail DTO. Site is a fixed public adapter key, not a URL/session. `canDelete` is a hint computed from the local snapshot and never substitutes for fresh worker/state checks. Do not add these fields to the paginated list.
- `DELETE /tasks/{id}` takes the exact revision body and is admitted only for stopped `failed|canceled`, unpublished/unimported, non-BT tasks without a candidate or download binding. Hold a per-task deletion reservation, not the collection mutex, across worker I/O; task actions must reject that reservation. For worker tasks, verify the frozen worker instance, request hash and stopped operation before sending DELETE with the exact immutable request hash. Worker rejection/unavailability/identity uncertainty preserves the app record; a 404 is acceptable only from the verified original instance. Then re-read/CAS the task and atomically delete its events and task row. Delete no `complete/<id>`, source, or published media. Read-only register tasks delete only the database record. Private snapshots are removed only after proving they have no remaining preview/task/source/external references. Removing the row releases unique request ID and fingerprint. BT/RSS candidate tasks remain managed through the download center.

### Application ↔ worker

- Protocol version1 lives in shared Go structs. Only `/healthz` is unauthenticated; `/v1/*` requires exact `Bearer <token>`. No arbitrary executable, arguments, environment, output path or remote connection string is accepted.
- `GET /v1/capabilities` returns actual tool availability, persistent instance ID and public authorized source IDs. Missing optional tools/remote config disables that capability; it must not prevent basic media use.
- `POST /v1/previews` returns a bounded expiring snapshot. `POST /v1/operations` binds UUID and preview to immutable input hash. Reusing an ID for different intent is409.
- Operation routes: GET/list, POST cancel/publish/retry, DELETE stopped failed/canceled operation with `{requestHash}`. Worker checks the hash, process ownership, terminal state and absence of `complete/<id>` before removing only that operation's private staging and operation record. States: `queued|running|acquired|publishing|published|failed|canceled|recovery_required`.
- Worker startup currently calls `saveLocked` for every loaded operation, including terminal records, and refreshes `operation.updatedAt`. Raw JSON file hashes can therefore change after an otherwise preserving restart. Keep the original byte comparison as evidence, then compare against the stopped private backup field by field: only this timestamp may be classified as the known startup refresh after proving identical membership, IDs, terminal states, immutable requests, previews, execution budgets, attempts/resume bindings and complete output manifests. Any other difference remains an explicit read-only investigation; never restore an old database to eliminate a timestamp mismatch. Evidence: `.trellis/tasks/archive/2026-12/12-19-comic-preview-1498282/business-review.json`, `collectionworker.New` and `saveLocked`.
- `acquired` is still private staging. Only an explicit app publish authorization moves to `complete/<UUID>`. Store the publishing intent before atomic same-filesystem rename; recover an interrupted rename by verifying manifest and actual path.
- `Operation.Files[].path` is relative to `relativeDir`, never an absolute path; `size/modTime` are version facts, SHA256 is optional. Application independently validates mapped files and only opens selected supported media.
- GET/DELETE `/v1/probe` challenges the configured shared root with a random nonce; do not assume identical path strings mean identical storage.

### Runtime download settings

Follow [Download runtime settings](./download-settings-contract.md) for the66-field registry, strict settings GET/PUT, safe stop/resume, immutable request compatibility, actual execution budgets and historical publication gates. Numeric values documented below are deployment defaults unless explicitly a protocol/integrity boundary.

### Configuration and boundaries

- Docker worker builds must copy the complete internal source dependency closure. The current Dockerfile copies internal/ as a whole; collectioncontrol, jmcomicruntime, uavruntime and privateruntime are required in addition to collectionworker and collectioncontract. A native Go build cannot validate an incomplete container COPY list.
- toolPath(value string) string deliberately resolves symlinks before running a configured tool. Create Docker Python environments with python3 -m venv --copies for /opt/collection, /opt/jmcomic and /opt/uav. A symlinked environment interpreter resolves to the base Python and loses the environment package prefix; do not weaken path validation or copy packages into system Python to hide this packaging failure.
- When managed-engine and collection overlays are combined, preserve all authorized completed roots: /media, /downloads/complete, /collection-media/library and /collection/complete. A later NAS_MEDIA_ROOTS assignment replaces the earlier value; a successful Compose parse alone does not prove all roots survived. The Instabox bind example and maintenance commands are documented in [Instabox deployment](../../../docs/instabox-deployment.md).
- App keys: `NAS_COLLECTION_WORKER_URL`, `NAS_COLLECTION_WORKER_TOKEN_FILE`, `NAS_COLLECTION_READ_ROOT` are an all-or-none group; paths absolute. HTTPS by default; `NAS_COLLECTION_WORKER_ALLOW_HTTP=true` explicitly permits only restricted private/loopback/Compose endpoints. `NAS_COLLECTION_MAX_BYTES=21474836480`, `NAS_COLLECTION_MAX_FILES=1000` bound each plan.
- JMComic uses the source-specific page budget (default1500, allowed1–10000)
  and optional worker `jmcomicMaxPages` ceiling, as specified in the
  [JMComic contract](jmcomic-contract.md). Its frozen request `MaxFiles` controls
  publication/import too. Generic file defaults remain1000 for other kinds;
  total-byte, disk and time limits continue to apply to JMComic.
- Worker keys and exact defaults are documented in `docs/collection.md` and `collectionworker.Config` Chinese comments. Data root is exclusive, locked, separate from input/secret roots. Token is generated only if missing, never overwritten. POSIX uses private modes; Windows must apply its actual supported permission model.
- Unknown-size adapters such as JMComic and UAV must call the initial disk check with a zero byte reservation, because `MaxBytes` is a hard safety ceiling rather than a forecast of actual payload size. Their acquisition monitor must continue enforcing the byte/file ceilings and minimum free space during writes, and the final check remains mandatory. SupJav candidate fallback must apply the same zero-reservation rule after cleaning a failed candidate.
- Timeout layers are independent: the application worker HTTP client in `collection_runtime.go` has a25-second per-call timeout, while `previewHTTP` permits75 seconds and background `acquire` permits45 minutes, including UAV offline processing. Do not present the worker preview allowance as an end-to-end application wait budget. Search/preview share two fixed `webSlots`; acquisition uses the separately configured worker concurrency (default2, range1–4). See `.trellis/tasks/archive/2026-12/12-13-jmcomic-huangguo-download-limits/research/download-limits.md` for the static source audit; this is not live-site acceptance.
- Local register uses already authorized media roots, defaults to read-only. Local copy uses worker-configured root IDs. Remote uses configured named rclone remotes and fixed copy only. Inputs retain source names/tags/content.
- Web output is a single finite item. Fixed native yt-dlp downloader uses a controlled proxy enforcing DNS/connect destinations for requests, redirects and subresources. Ordinary web blocks private/reserved/metadata destinations; UAV/JMComic may receive explicit per-source private authorization under the [plugin NAS private network contract](plugin-private-network-contract.md). Reserved/metadata remain blocked and postprocessing stays offline. No recursive channel/playlist, cookies upload or DRM.
- Worker owns fixed tool process trees, cancellation and final handle release. Do not let a normal parent exit leave descendants holding files. Every background loop and admitted request belongs to service shutdown.
- `private-state`, `staging`, `probes`, unknown completion paths, unpublished and version-changed files remain denied through all read paths. Gate remains when worker is down or removed from current config; persisted roots retain protection.
- Worker and app state are separate durable facts. On uncertain submit, query the original operation ID before any retry. Restarted running worker operations require reconciliation; never invent successful results.
- Import requires actual expected item coverage, valid target type/path and published size/mtime versions, including the scanner's directory-comic aggregate. A completed unrelated scan is insufficient. Source, acquisition, publication and import are independent states. Library deletion clears associated collection item IDs within the same transaction; published or bound-BT tasks become import-failed, unpublished/unbound tasks remain retryable acquisition failures. Retain files and never recreate the deleted target from historical create-library intent.
- Runnable acquisition excludes historical failures. Published-file and bound-BT verification uses a rowid cursor with at most256 records per round and wraps after exhaustion. Completed BT tasks still mirror the original download's authoritative state; clear old item IDs before validating publication and exact coverage. An archived engine task with valid retained media stays imported, while a missing target, changed file or missing download record invalidates it.
- Explicit media recycling extends persisted `CollectionFile` with server-owned optional `removed:true`, retaining the original path/size/modTime/SHA256. First move validates the publication and exact recycle manifest; update these facts and task revision atomically with the recycle intent. Gate, historical verification, title synchronization and import targets exclude those files. An entirely removed task stays completed/imported with an empty item list; restore revokes the markers, purge preserves them, and unmarked file changes still freeze the task. No worker request hash, frozen acquisition intent or original manifest version is rewritten. `COLLECTION_ACCESS_MODE=ro` remains the Compose default; explicit `rw` enables these filesystem actions without authorizing unpublished data.
- RSS initial fetch creates a baseline; historical backfill is explicit. Persist entry identity, use ETag/Last-Modified and bounded XML/network budgets. An RSS edit clears conditional-request cursors and the next fetch refreshes unbound candidates' private snapshots/revisions; accepted tasks keep immutable prior input. Changing the URL establishes a new baseline. Default rules review; automatic rules require explicit intent and unambiguous episode and file matches, otherwise review. Recheck source/subscription enabled and revision under the acquisition lock before dispatch.

## 4. Validation & Error Matrix

| Condition | Required result |
| --- | --- |
| No session / wrong worker token | 401; no source or operation exposure |
| Unknown field, traversal, malformed profile/URL | 400; no task execution |
| Stale revision, expired/changed preview, conflicting ID | 409; preserve original operation; omit `existingTaskId` |
| New request UUID conflicts with an existing fingerprint | 409 with the original public task UUID; do not insert or alias the new request |
| Missing worker/tool/shared-root mismatch | Explicit unavailable capability or safe error; do not fake empty success |
| Docker virtualenv interpreter resolves to base Python | Plugin remains unavailable; rebuild environments with interpreter copies and verify actual worker capabilities |
| Source disabled | No new acquisition/scheduled fetch |
| Private webpage/redirect/subrequest | Denied at connection policy, no bypass through downloader choice |
| Source file/link/version changed | Reject preview execution or publication; preserve source |
| Unknown-size adapter, free space below `MaxBytes` but sufficient for the reserve and actual output | Allow acquisition and publication if all other checks pass; use the same gate on SupJav fallback |
| Low disk / oversized / excessive files | Stop safely before publication; source unchanged |
| Worker result unknown after restart | Reconcile original ID; retain pending/recovery status |
| Scan failed/no actual coverage | Import failure, published data retained; independent retry |

## 5. Good / Base / Bad Cases

- Good: preview an authorized music directory → register once → scan exact expected files → expose stable item IDs; retry preserves those IDs.
- Base: worker absent → RSS and authorized local registration still function, web/remote explain unavailable capability.
- Bad: torrent100% or worker`acquired` → label imported; scanning a sibling library → claim success; changing root on retry → duplicate or expose files.

## 6. Tests Required

- Container packaging changes require a real Dockerfile build plus the running worker's authenticated /v1/capabilities: web, jmcomic and uav must report available when their fixed dependencies are included. Directly invoking /opt/.../bin/python on the bridge is diagnostic evidence only; it bypasses toolPath canonicalization and cannot replace the production worker check. Keep build failures and plugin-disabled startup evidence separate from the corrected final image.
- For a new Linux host combining managed-engine and collection overlays, assert the final four media roots and actual bind sources; mount the real host `collection/data/complete` subtree at `/collection/complete`, not the same named-volume root at both paths. Verify actual running image IDs, architecture, mounts and service health, and scope dynamic containers to the helper installation labels. On older hosts whose system SQLite predates STRICT support, use a compatible already-built image for `mode=ro` database checks with the live WAL visible; do not use `immutable=1` to ignore WAL or interpret the host parser's STRICT syntax error as database corruption. Source: `.trellis/tasks/archive/2026-12/12-12-oracle-auto-compose/research/deployment-review.md` and `summary.md`.
- Meaningful temporary unit tests: migration preservation, revision/idempotency conflicts, path/link boundaries, private network policy, publication/recovery, cancel/process ownership; remove only new temporary tests after execution.
- `scripts/verify_collection.py`: real app+worker+files, RSS baseline/conditional/dedup, controlled qB bridge and manual selection, local register/copy, exact imported file Range, secret separation, current schema integrity with preserved v3 collection data, both services restart, worker outage preserving already published media. `scripts/verify_external.py --workflow` separately verifies a genuine v3 database through the external/account/backup increments to the current runtime head and external business semantics. A later schema slice records its actual executed suite selection separately.
- `scripts/verify_uav.py`: set `MaxBytes` above the fixture volume's free space and verify the small video is published and imported, including acquisition after a SupJav candidate failure. This tests local budget behavior, not upstream site availability.
- Optional real CLI modes: named local/alias remote with real rclone; public small video/audio with real yt-dlp+FFmpeg. Clearly separate fixture/CLI evidence from real cloud/BT/NAS acceptance.
- Desktop normalized v1/v2 Compose with no daemon: reject extra ports/mounts/privileges/services/env changes/wrong volumes/read-write escalation/missing dependency. Release manifest rejects missing/duplicate/mutable collection image; v2 package requires overlay.
- Frontend: typecheck/build; desktop and mobile, both themes, keyboard dialogs, independent query errors, batch partial failure and uncertain-submit key preservation. Run existing search/download/media regression harnesses.

## 7. Wrong vs Correct

Wrong: a virtualenv symlink imports packages when invoked directly, therefore the worker plugin is ready. Correct: build interpreter copies, run the normal worker unchanged, and assert its authenticated capability reports the fixed plugin version as available.

Wrong: `state='downloaded'; importState='imported'` immediately after successful copy.

Correct: persist intent → execute under original UUID → `acquired` → independently validate path/versions → explicit publish → gate-approved manifest → enqueue/reuse scan → verify every expected item → `imported` with actual item IDs.
