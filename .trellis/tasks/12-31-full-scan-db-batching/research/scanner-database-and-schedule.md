# Research: Scanner Database Batching and Schedule Window

- Query: Identify the per-entry SQLite work in full and incremental scans, safe transaction boundaries, relevant import callers, and the existing periodic scheduler behavior for a 02:00–05:00 Asia/Shanghai window.
- Scope: internal
- Date: 2026-12-31

## Findings

### Scan and database path

- `internal/app/jobs.go:25-50` starts the periodic reconciliation loop. It creates a ticker from `Config.ScanIntervalMinutes` and calls `enqueueScan` for every library on each tick. `internal/app/config.go:25,75` sets the configurable interval to a default of 360 minutes and a valid range of 1–10080.
- `internal/app/jobs.go:58-170` claims persisted jobs, prioritizes scans over enrichment, executes one worker job at a time per worker, and writes a terminal or requeued state after `runScan`. Startup converts interrupted running jobs to queued in `internal/app/store.go:253`.
- `internal/app/jobs.go:249-350` consumes durable full and incremental scan scopes. A full pass uses one scan token and calls `markScanMissing` only after a successful traversal with at least one processed item. The full scope is deleted only after traversal and missing reconciliation succeed. Incremental directory scopes are deleted after their individual scans succeed. These rules make a committed batch replayable when a later batch fails.
- `internal/app/jobs.go:360-450` performs `filepath.WalkDir`, validates symlinks and publication visibility, reads filesystem metadata, and calls `indexItem` once for each eligible file or comic directory. It updates visible scan progress every 25 processed items.
- `internal/app/jobs.go:558-606` executes the per-item item upsert, an item ID/enrichment-state query, optional video-series synchronization, an optional cache existence check plus update, and an enrichment-job insert. Therefore, a regular indexed item commonly causes three SQL operations and video items cause additional operations. The `items` upsert includes the active-recycle predicate, preserves user-owned fields, updates the scan token, and resets derived metadata only when the file version changes.
- `internal/app/store.go:37` sets `MaxOpenConns(1)`. `.trellis/spec/backend/runtime-contract.md:28` says to use one SQLite connection and never hold a transaction while probing or scanning files. `.trellis/spec/backend/download-contract.md:34` also requires closing rows before filesystem work or nested queries.
- `internal/app/video_series_store.go:148-224` shows why `syncIndexedVideoEpisode` cannot be called while a new scan batch transaction is open. It reads a download binding through `a.db`, starts and commits its own transaction, and preserves manual episode metadata.

### Bounded batching design

- Collect only accepted scan records in a fixed-size in-memory batch while walking. Compute paths, publication decisions, file metadata, comic-directory aggregates, and cache filesystem checks outside SQLite write transactions.
- Flush each batch using one short write transaction and a reusable upsert statement, or a bounded multi-row upsert if the SQLite variable limit and supported driver version are verified. Commit before any helper that can read through `a.db`, perform filesystem I/O, or start another transaction.
- Keep video episode synchronization and cache invalidation as post-commit phases. Preserve retry safety by making the post-processing idempotent and allowing a retry to revisit the already committed item rows. Batch enrichment-job insertion with a bounded path set where feasible rather than adding another unbounded parameter list.
- Count and publish progress only after a batch has committed. On cancellation or write failure, return an error, retain the persisted scan scope, and do not run full missing reconciliation. This preserves the existing recovery contract while bounding memory and lock duration.
- A batch-size candidate around 64 or 128 entries is bounded and can fit the current single-connection design, but the best value requires the same-data local benchmark. The existing `pendingScanPaths(..., 64)` batch is for directory scopes and is not evidence that the item batch should also be 64.

### Scheduling and caller contracts

- The periodic scheduler is currently process-relative. `time.NewTicker(ScanIntervalMinutes)` does not align to local wall time. A simple `if now is between 02:00 and 05:00` guard on ticker events can miss the window on every day when the ticker phase falls outside those hours. `Config.ScanIntervalMinutes` is currently exposed in `/api/settings` as `scanIntervalMinutes` (`internal/app/server.go:539`).
- Manual scans enter through `internal/app/libraries.go:336-355` and must keep their existing immediate full-scan behavior. The periodic scheduler currently shares `enqueueScan` with the manual endpoint, and the scope table stores only full/incremental plus relative path (`internal/app/scan_job_schema.go:67-75`). It has no durable caller provenance.
- The latest user confirmation requires upload and collection imports to use immediate incremental scopes. They must not enqueue a full-scan scope or cause a deferred periodic full scope to start early. Download import already uses immediate incremental scanning and remains unchanged.
- Upload targets are rooted at `complete/<contentType>` (`internal/app/upload_api.go:95,110`). A published upload directory is `complete/<contentType>/<uploadID>` (`internal/app/upload_process.go:445`). `importUpload` builds each expected relative item path below `uploadID` (`internal/app/upload_process.go:516-538`), so its narrow directory scope is `uploadID` relative to the upload library. Comic page paths are grouped to their chapter directory, which remains below that upload ID root. The current call at `internal/app/upload_process.go:567` still uses `enqueueScan` and must be changed to an incremental enqueue.
- Collection acquisition publishes into `LocalRoot/complete/<taskID>` (`internal/app/collection_import.go:339-341`). Its target library is `LocalRoot/complete` (`internal/app/collection_import.go:237-239`), and `collectionImportTargets` computes indexed targets relative to that library from `FinalPath` (`internal/app/collection_import.go:290-309`). The narrow directory scope is `filepath.Rel(library.Path, task.FinalPath)`, normally the task ID. For `register` tasks, the source directory is `FinalPath` itself and the scope must be derived against the selected library root. It can be nested, or `"."` if the selected directory is the library root. The current call at `internal/app/collection_import.go:419` still uses `enqueueScan` and must be changed to an incremental enqueue.
- `enqueueIncrementalScan` accepts one relative directory, validates it with `scanScopePath`, then stores it with `full_scan=0` (`internal/app/libraries.go:358-367,370-407`). Current validation rejects empty and `"."` paths and requires the scope target to be a directory (`internal/app/jobs.go:472-495`). A root-equal `register` destination therefore needs an explicit root-scoped incremental representation that remains `full_scan=0` and does not run library-wide missing reconciliation. It must not be silently mapped to `enqueueScan`.
- Scan scopes are coalesced by library job. `enqueueScanScope` reuses a queued/running job and stores full or directory scopes (`internal/app/libraries.go:370-407`). `runScan` unconditionally executes an existing full scope before incremental paths (`internal/app/jobs.go:265-319`), then the worker requeues the job when any scope remains (`internal/app/jobs.go:140-159`). A periodic full scope queued in-window can therefore still run first if an upload/collection incremental scope is added later. To preserve “incremental now, do not trigger or bring forward full,” a scheduled full scope must be deferrable independently while the worker still consumes any immediate incremental scopes on that shared job.
- The scheduler needs durable timing and scope semantics. Gating only ticker events can miss the window because the existing ticker is process-relative. Preserving the configured six-hour interval requires computing due times independently from startup, then deferring due periodic scopes to the next eligible 02:00–05:00 Asia/Shanghai window. At the default six-hour interval, a scan started at 02:00 becomes due at 08:00 and next runs in the following window. Asia/Shanghai should use an explicit UTC+8 clock rather than the host's local zone.
- A scheduled origin cannot safely be stored only in `jobs.message` without accounting for state transitions. `claimJob` overwrites it with `正在处理` when claiming a task (`internal/app/jobs.go:58-74`), and the worker writes a new message during finalization (`internal/app/jobs.go:140-159`). Persisted provenance must survive both transitions, or the queue/scan-scope model must encode scheduled full eligibility another way. A manual full request should promote a deferred periodic full scope to immediate execution. An import incremental request must not do so.
- The user confirmed that a scan started within the window may finish after 05:00. This avoids mid-pass cancellation and leaves only the scheduled-start eligibility question. A periodic scan still queued after 05:00 must remain deferred, while manual full scans and import incrementals stay runnable.
- Preserve `NAS_SCAN_INTERVAL_MINUTES` as the due interval. Compute due times independently from the process-relative ticker phase, then defer each due periodic scan to the next eligible 02:00–05:00 Asia/Shanghai window. With the default six-hour interval, a scan started at 02:00 has its next due time at 08:00 and therefore runs in the next day's window. Asia/Shanghai should use an explicit UTC+8 zone rather than the host's local zone.
- A queued periodic full scope and immediate import incrementals must coexist. Outside the window, the worker needs to process the upload/collection incremental scope while retaining the scheduled full scope for the next eligible window. Manual full-scan enqueue promotes that scope to immediate work. Download incremental behavior remains as implemented. Job-message-only provenance is fragile because claim, progress, and completion paths rewrite the message; use durable provenance that survives those transitions or explicitly preserve the marker through every one of them. This may require revisiting the initial no-schema-change scope.

### Existing regression coverage

- `scripts/verify_downloads.py:590-663` has a real-app/fake-engine scan fixture that adds 50,000 unselected files, checks a one-file incremental scan visits only three entries, then starts a full scan and verifies it consumes a concurrently persisted incremental scope. It is a useful existing large-tree and scan-scope regression, but it does not record before/after scan duration or SQL-operation counts.
- The same script around lines 675-696 restarts from a database with an interrupted running full scan and checks migration recovery and indexed-item count.
- `scripts/verify.py:215-225,288-297` covers a user-triggered rescan, stable item IDs and preservation of favorite/tag/progress facts, plus completion of scan and derived jobs.
- No `internal/app/*_test.go` scan-specific unit test files were found. The reusable Python integration scripts are the established scan regression entry points.

## Files Found

- `internal/app/jobs.go` — periodic scheduler, workers, scan-scope consumption, filesystem traversal, missing reconciliation, and per-item writes.
- `internal/app/store.go` — single SQLite connection and startup recovery for interrupted running jobs.
- `internal/app/config.go` — periodic scan interval configuration and Chinese field comment.
- `internal/app/libraries.go` — immediate manual full-scan enqueue and coalescing.
- `internal/app/video_series_store.go` — video item post-processing with its own transactions.
- `internal/app/upload_process.go` — upload import scan submission and job recovery.
- `internal/app/collection_import.go` — collection import scan submission and actual coverage state.
- `internal/app/download_import.go` — bounded incremental scan submission for a download-specific directory.
- `internal/app/scan_job_schema.go` — durable scan scope structure without requester/source provenance.
- `scripts/verify_downloads.py` — large-tree, incremental-range, full-scan catch-up, and interrupted-scan recovery integration coverage.
- `scripts/verify.py` — manual rescan and stable-item/user-state regression coverage.
- `.trellis/spec/backend/runtime-contract.md` — single-connection and filesystem transaction boundary contract.
- `.trellis/spec/backend/download-contract.md` — scan scope persistence, missing reconciliation, manual scans, and import coverage contracts.
- `docs/api.md` — public scan routes and import completion semantics.

## External References

None. The relevant APIs and behavior are local to this repository.

## Caveats / Not Found

- No scan-duration or SQL-operation baseline was found. The large-tree test can validate correctness and supply a fixed fixture for new timing measurements, but local performance data must not be presented as target NAS evidence.
- A due interval that falls outside 02:00–05:00 is deferred to the next window. The default six-hour interval therefore produces at most one periodic reconciliation scan per day under normal timing. This is the effect of the requested window with the existing interval retained.
- The worker must distinguish deferred periodic full scopes from immediate manual full scopes, while still consuming immediate incremental scopes attached to the same active job. An import request must neither clear the deferred-full marker nor cause the full pass to run outside its window.
- The proposed import-scope conversion has not been implemented. No scan-duration or SQL-operation baseline was found. The large-tree test can provide a fixed local fixture, but not target NAS evidence.
