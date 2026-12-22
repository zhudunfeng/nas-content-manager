# NAS monitoring contract

## 1. Scope / Trigger

Applies to `internal/app/monitor*.go`, `GET /api/monitor`, and the lazy administrator `#monitor` view. Monitoring is read-only and observes the application's environment and fixed configured dependencies. It does not enumerate arbitrary URLs, SSH hosts, containers or physical disks. No schema or environment configuration change is required.

## 2. Signatures

- `GET /api/monitor` returns `MonitorSnapshot` directly. Register with `a.auth`; do not add the route to the viewer allowlist.
- Snapshot fields: `collectedAt`, `startedAt`, `uptimeSeconds`, `refreshAfterSeconds`, `system`, `services`, `storage`, `warnings`.
- `system`: `{os,arch,logicalCpus,cpuPercent,memoryTotalBytes,memoryUsedBytes,memoryAvailableBytes,processHeapBytes,goroutines,scope}`.
- Service entry: `{id,name,state,message,observedAt,lastSuccessAt}`. Fixed IDs: `nas`, `sqlite`, `qbittorrent`, `collection-worker`, `torrent-search`.
- Storage entry: `{id,label,path,kind,state,totalBytes,usedBytes,availableBytes,usedPercent,message}`.
- `MonitorState = healthy | warning | error | disabled | unknown | configured`. Unknown numeric fields are JSON `null`; real zero remains `0`. Unknown successful timestamps are empty strings. Arrays are always arrays. Times use UTC RFC3339.
- Frontend DTOs live in `web/src/monitor.ts`; `ServiceMonitor.vue` reuses `api<T>` and page-account generation binding.

## 3. Contracts

- Record application start when constructing `App`; first page access is not process start. Share a5-second cache and serialize refresh through a context-cancellable gate to avoid concurrent probe storms; requests waiting behind a stalled collector must stop when cancelled. The suggested browser refresh is15 seconds. Do not hold application/business locks or database transactions across network or filesystem probes.
- SQLite health uses an actual `PingContext` with a1-second budget. qBittorrent uses the existing background connection snapshot, carries its last successful sync, and downgrades otherwise healthy facts older than60 seconds. Search configuration alone is `configured`, never proof of online readiness. Do not expose credentials, private upstream addresses or raw upstream errors.
- Worker monitoring uses only `GET /v1/capabilities`, a2-second outer timeout, a64KiB response limit and protocol validation. Its exact capabilities endpoint must not inherit the much larger file-manifest response budget. `collectionWorkerReady` writes nonce files and mutates cached capability state; `inspectEngines` may call a long-running helper. Neither belongs in automatic monitoring.
- Disk capacity is total=`Blocks*Bsize`, used=`total-Bfree*Bsize`, available=`Bavail*Bsize` on Unix; retain equivalent Windows total/free/available semantics. Do not label reserved blocks as used by calculating `total-available`.
- Only configured application-side paths and registered libraries are observed. Deduplicate normalized paths and bound each snapshot to64 paths, with a warning if paths are omitted. Directory-list queries have a1-second budget; close their cursor before probing the filesystem. Missing paths have null capacity and a safe Chinese reason; never substitute a parent's filesystem. Do not recursively sum media files. Cards report each directory's filesystem and never sum paths that may share one volume. Usage at least90%, zero available space or availability below the configured purpose's reserve yields `warning`.
- Linux CPU uses differences between valid `/proc/stat` observations, excluding duplicate guest counters. First sample, counter reset or invalid delta is null. Memory comes from bounded `/proc/meminfo` reading. Windows native calls remain in platform files; unavailable platforms keep null metrics. Go process heap is separately labeled, never called machine RAM.
- Every response includes a truthful environment scope. Namespace-visible CPU/memory do not prove container quotas or physical NAS totals. Synchronous native filesystem calls cannot promise cancellation of hung network mounts; do not spawn an unbounded goroutine per request to fake a timeout.
- Frontend defaults to15 seconds, with one in-flight request and a bounded request timeout. Schedule the next timer after completion, pause on hidden documents, refresh when visible, and cancel/clear on unmount or `session-changing`. Guard stale success and failure after every await.
- Failed refresh retains a visibly stale previous snapshot and its original time. Initial failure shows retry, not empty healthy data. Format null as unknown and zero as `0 B`/`0%`; shared `formatSize(0)` alone is unsuitable.
- Reuse semantic dark/light tokens, local SVG and the existing mobile More dialog. Do not add a sixth bottom navigation item. Provide text status, keyboard controls, visible focus and44px targets.

## 4. Validation & Error Matrix

| Condition | Required behavior |
| --- | --- |
| Anonymous / mismatched account binding | 401 |
| Authenticated viewer | 403, no host metrics or paths |
| Non-read method | Existing `/api/` catch-all returns404 Chinese JSON; no monitoring write |
| Disabled optional dependency | `disabled`, not an outage |
| Loaded search configuration without live probe | `configured`, not `healthy` |
| Worker timeout, invalid protocol or oversized response | Safe unhealthy/unknown state; other facts remain available |
| Missing directory or native capacity error | Null bytes/percentage and safe message; no parent fallback |
| CPU first sample/reset or unsupported platform | Null, not fabricated zero |
| Real exhausted available capacity | `0`, displayed `0 B` |
| Request failure after prior success | Explicit stale snapshot and retry |
| Hidden, unmounted or invalidated account | Cancel timer/request; discard late responses |

## 5. Good / Base / Bad Cases

- Good: several library paths share one filesystem; each is identified as a path's filesystem and no summed capacity is shown.
- Base: administrator opens monitoring without optional services; core facts and storage remain visible while dependencies show disabled.
- Bad: cached download success loses its original timestamp; worker200 bypasses protocol checks; an unknown memory value is coerced to zero; a lost media mount displays its parent's capacity.

## 6. Tests Required

- Run `scripts/verify_monitor.py --binary <built-app> --web-dir web/dist` under the project environment. Keep real API/browser assertions separate from controlled503, null/zero and delayed-response presentation fixtures. Use only fresh `.runtime/verify/` instances.
- Assert anonymous/viewer/account-binding denial, actual OS capacity, valid CPU/memory, cache reuse, disabled dependencies, real library addition/missing/recovery, navigation,15-second refresh/pause/unmount, four widths and both themes, no horizontal overflow,44px controls and no unhandled page exceptions.
- Temporary Go tests cover CPU deltas, capacity semantics, worker validation/bounds, status freshness and cache behavior; remove new unit-test sources after execution as requested. Keep reusable Python integration scripts.
- Run frontend production build (includes typecheck), Go format/vet/test/build and Linux amd64/arm64 cross-builds. Native Windows execution and Linux cross-builds do not prove target NAS or physical hardware acceptance.

## 7. Wrong vs Correct

Wrong: invoke `collectionWorkerReady` every15 seconds, report configured search as online, sum every library's `totalBytes`, or apply `formatSize(value || 0)` to unknown bytes.

Correct: read only fixed safe facts, preserve observation freshness, explain per-filesystem scope, and explicitly branch between null, zero and known positive values.
