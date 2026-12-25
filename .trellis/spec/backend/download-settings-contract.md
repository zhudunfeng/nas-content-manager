# Download runtime settings contract

## 1. Scope / Trigger

Applies to the JMComic/UAV download settings card, collection proxy, worker
scheduler, fixed Python bridges, progress and publication/import budgets.
Numeric resource budgets and retry/resume policies are editable; identities,
path/network authorization, supported media protocols, fixed dependency
provenance and completeness checks remain mandatory.

## 2. Signatures

- App `GET|PUT /api/collection/settings`; worker `GET|PUT /v1/settings`.
- `collectioncontract.DownloadLimitFields() []DownloadLimitField` is the single
  field catalogue, currently66 numeric/switch fields with Chinese descriptions,
  groups, units, defaults and ranges. `DownloadLimits` is `map[string]int64`.
- PUT body: `{revision:string,requestId:string,values:Record<string,integer>}`.
- GET/success body: `{revision,instanceId,values,fields:[],applying:number,source}`.
- Capability adds optional `downloadLimits` and `settingsRevision`.
- Operation adds optional `executionBudget:{revision,maxBytes,maxFiles,
  sourceBytes,fragments,cataloguePages}`. Do not add runtime settings to
  `OperationRequest`; its historical JSON/hash remains authoritative.

## 3. Contracts

- Both app routes require administrator session and same-origin mutation
  protection; worker retains exact Bearer authentication. Settings PUT accepts
  one strict64KiB JSON object, rejecting duplicate/unknown/case-alias/null keys,
  missing fields, booleans/fractions, range/relationship violations and trailing
  input. Switches are integer0/1. No shell/tool argument or script inputs exist.
- Validate complete maps, including RPC greater than search/preview deadlines,
  video search greater than Huangguo expansion deadline, default/source budgets
  within catalogue, directories covering files+chapters, resources covering
  fragments and output covering the manifest. Increasing catalogue/fragment
  budgets may require increasing their companion byte/entry budgets.
- Worker persists schema1 `<DataDir>/runtime-settings/settings.json` with at
  most32 complete original request receipts. Never place it among operation
  `private-state/*.json`. Reject links/aliases/nonregular settings files. Sync
  and atomically replace before publishing an immutable atomic snapshot.
  Deployment values seed the first snapshot; saved settings win after restart.
  Corruption fails startup without overwriting the file.
- Check UUID receipts before CAS. The same complete accepted request returns
  current persisted facts without a second activation; reuse for different
  values or a stale fresh request is409. An unknown response must retry the
  exact original revision/UUID/body, never replace it after a background read.
- Reducing task/query/network concurrency stops new admission. Do not replace
  occupied channels or mutate a live `http.Client`/`http.Transport`; publish new
  immutable transport pools and close old idle connections. Proxy dial/TLS/header
  timeouts, per-host capacity and tunnel deadline must not retain hidden smaller
  constants. Transient metadata-save failures must retain stopped/queued facts in memory; the scheduler must successfully persist running before starting another process. Protocol restrictions on addresses, headers, AES16-byte keys and
  finite supported HLS remain unchanged.
- Saving marks owned running JMComic/UAV operations for safe phase restart,
  cancels their contexts and waits for the full owned process tree and monitor
  exit. Only then requeue the same operation with a new execution snapshot.
  Preserve Request, request hash, original ID and manual Attempts. A process
  cleanup error becomes `recovery_required`; preserve `errors.Is(err,
  errUAVProcess)` through diagnostic wrapping. Explicit cancel wins when process exit is confirmed; an unconfirmed process exit always requires recovery even after cancel. Service
  restart still requires reconciliation, never blind automatic redownload.
- `applying` counts old phases still stopping and resumed queued phases waiting
  for the new snapshot. Zero means no old download phase remains pending; it
  does not mean acquisition or import succeeded.
- JMComic retains only pages with valid original-request+content binding,
  current metadata, path/size/SHA/raster checks. Policy changes must not change
  checkpoint binding. Disabling reuse refetches complete pages. Parallel
  downloader counters/progress/checkpoint writes share an RLock.
- Huangguo retains only the same operation, exact manifest hash and valid
  bounded `.ytdl`+nonempty `.part` without completed outputs. Otherwise clean
  only known ordinary candidate files and start fresh. Configured full retries
  apply only after a matched resume fails ordinary transfer/content validation;
  cancellation, authorization, storage, budget and process-ownership failures
  cannot trigger that fallback. Never concatenate different media versions.
- Cancel old-policy in-flight read-only searches/previews/address refreshes on save; the next query uses the new snapshot. Invalidate unaccepted previews on settings changes, including an in-flight
  preview completing after save. App private previews carry `settingsRevision`
  outside OperationRequest. Accepted UUID reconciliation precedes current
  budget/expiry checks, including after lowering settings.
- App verifies worker instance and original request hash before adopting actual
  ExecutionBudget into the task plan. Progress, acquisition, publish, scanner
  coverage and later file access use the same actual budget. Published records
  retain this budget even after current settings decrease or worker/private
  input becomes unavailable. Legacy records without a budget use their frozen
  request. Do not silently re-read current source settings for old content.
- Fixed bridges receive only their own trusted numeric `runtimeLimits` subset,
  rechecked against identical key/type/range rules. Huangguo's pinned parser
  gets fixed local function replacements inside that process; never modify the
  installed package, fetch mutable code or bypass origin/identity checks.
- Keep bridge command≤24000 characters. Go/Python zlib results can differ;
  verify the actual Go program and Windows interpreter. Compact only comments
  outside quoted strings and standalone one-line docstrings while retaining
  line numbers; preserve all source when multiline literals exist. Check AST
  equivalence ignoring docstrings. Above22000 use RFC1924 base85 without command
  quote/backslash expansion; JSON stdin and isolated `-I -B -X utf8` remain.
- Remaining finite protocol allocation envelopes are explicit: worker operation
  state≤256MiB, app response≤384MiB and bridge input≤1MiB. Preview bodies scale with `jmInputBytes`; operation submission retains the1MiB envelope so an accepted long request can be reconciled after settings decrease. New operations still require a current valid preview. Settings bodies remain64KiB. These envelopes
  protect allocation and do not disable content/format/integrity validation.
- Old worker without settings remains usable for legacy source configuration;
  its missing settings endpoint stays visibly unavailable. Never claim a save
  or copy a cached policy from a different/legacy worker.
- Frontend renders all fields from metadata, with independent draft/CAS base
  and polling facts. Unknown writes show “保存待确认”, lock inputs and retain the
  exact request for manual retry. Reload/navigation clears in-memory intent;
  reopening first GETs facts without auto-replay. Account change aborts requests
  and clears values, errors and feedback. New field values immediately feed
  source defaults, search keyword/page bounds, result/batch limits and selected
  preview validation. Legacy numeric defaults are compatibility fallbacks only.
- The app verifies the worker's catalogue in order, comparing key, label,
  group, unit, default and range against the local registry. Treat
  `description` as presentation copy and return the local registry on both GET
  and PUT. Changing copy alone therefore permits an app upgrade while the
  worker still returns the previous wording. Any other field mismatch is502.

## 4. Validation & Error Matrix

| Condition | Result |
| --- | --- |
| Anonymous/viewer or wrong worker token | 401/403; no policy exposure or mutation |
| Invalid JSON/map/range/linked limits | 400; original persisted snapshot stays active |
| Stale revision or changed request under original UUID | 409; explicit read required |
| Persistence/directory identity failure | 503; no new snapshot published |
| Worker missing/offline/old | Explicit unavailable/error; no false “applied” |
| Old running owned process after save | `applying>0`; stop, wait and resume same operation |
| Cancel during switch | Stop as canceled; no automatic resumption/publication |
| Settings lower than published task budget | Old valid content stays readable |
| Missing/corrupt page or fragment | Refetch or fail; never publish incomplete output |

## 5. Good / Base / Bad Cases

Good: raise chapter/image concurrency during a running comic; fully stop the
old job, resume original checked pages, publish exactly the expected pages and
retain Attempts/hash. Base: save while idle and use values in the next request.
Bad: display “applied” while old downloader parameters remain, change the
immutable request to pass new gates, or silently discard an unknown write UUID.

## 6. Tests Required

- Temporary HTTP tests: auth, strict JSON, CAS/replay, save failure rollback,
  restart identity/receipts, dynamic query/proxy/progress bounds and actual Go
  bridge compression+isolated real dependency probes. Remove new unit sources.
- `scripts/verify_download_settings.py`: real app/worker JMComic phase switch,
  Attempts/hash preserved, actual budget persisted, complete import, explicit
  cancel, stale preview rejection, original UUID after lowering, restart/read.
- `scripts/verify_uav_download_settings.py`: same manifest resume/no-ledger
  restart/disabled resume/two full retries; actual argument values, new budgets,
  real FFmpeg validation, Range and reduced-policy historical playback.
- `scripts/verify_download_bridge_limits.py`: real downloader concurrency and
  reuse, higher/lower catalogue/episode/manifest/page/playback limits and retry/
  timeout propagation. Keep old bridge/address/UAV/core regressions passing.
- Browser: full registry, dirty/pending/409/offline/account lifecycle, source
  draft retention, search/batch increases/decreases,375/768/1024/1440 both themes.
  Label controlled HTTP UI fixtures separately from actual app/worker evidence.
- Go vet/test/build and Vue build including typecheck. Local fixtures, real
  pinned Python parsing and real FFmpeg do not prove live-site/Docker/NAS access.

## 7. Wrong vs Correct

Wrong: change MaxBytes inside the accepted OperationRequest and hash the new
copy for checkpoint reuse; validate published files with today's smaller cap.

Correct: preserve immutable Request/hash, pass separate ExecutionBudget and
snapshot to execution, keep original content binding and persist publication
budget for independent later verification.

Wrong: accept Python's compressed length as evidence that Go's Windows command
fits, or increase the command budget until it starts.

Correct: retain the24000 guard, verify the actual Go compressor and interpreter,
and use bounded source compaction plus quote-safe encoding with AST checks.
