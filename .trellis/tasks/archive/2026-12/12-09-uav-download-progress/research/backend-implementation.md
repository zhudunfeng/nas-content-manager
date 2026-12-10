# UAV progress backend implementation

## Delivered

- Added optional `UAVProgress` to worker operation and application task detail, without changing request serialization, hashes, protocol version, database schema or final artifact `Bytes` semantics.
- UAV download parameters enable the pinned downloader's fixed stdout TSV progress template with string formatting and strict Go decimal parsing. Estimated byte totals are excluded.
- A bounded streaming writer consumes progress, supports arbitrary pipe chunks, discards malformed/overlong marked lines, and retains the existing cumulative64KiB limit for ordinary stdout. stderr remains the existing64KiB private diagnostic buffer.
- Shared `runToolOutput` preserves `runWorkerProcess`, Windows Job ownership, cancellation, `WaitDelay`, descendant reclamation and fixed storage/process error classification. Generic `runTool` and web arguments retain their previous behavior.
- Stages are `resolving`, `downloading`, `remuxing`, `validating`, `ready`. `ready` is set after local remux, complete decoding, original deletion and the exact output-directory check. Existing acquire manifest/budget, independent publication and scan gates remain authoritative.
- Current-candidate counters are monotonic; known exact denominators stay fixed. Candidate fallback advances attempt1..7 and resets counters. Explicit retry clears `UAVProgress`.
- Progress persists in the existing `private-state/<operation-id>.json` under `operation.uavProgress`. Save on stage change, first positive byte/fragment observation, then at most once per second for ongoing reports. Terminal operation saves include the latest in-memory progress. Existing `saveLocked` serializes progress with cancel/publication state to avoid stale file overwrites.
- Task detail attaches only matching ID/kind/requestHash progress under a2-second timeout and independently validates stage, attempt, bytes, fragment bounds and timestamp. Worker failure returns the durable task without progress; list APIs do not fan out worker requests. A pending explicit retry does not attach the previous attempt's snapshot.

## Changed source paths

- `internal/collectioncontract/models.go`
- `internal/collectionworker/service.go`
- `internal/collectionworker/retry.go`
- `internal/collectionworker/tools.go`
- `internal/collectionworker/uav.go`
- `internal/collectionworker/uav_progress.go`
- `internal/app/collection_models.go`
- `internal/app/collection_api.go`
- `internal/app/collection_uav_progress.go`

## Verification executed

All tool commands ran via `python -B scripts/project_env.py -- ...`.

- `go test ./internal/collectioncontract ./internal/collectionworker ./internal/app`: pass.
- `go vet ./internal/collectioncontract ./internal/collectionworker ./internal/app`: pass.
- `.tools/go/bin/gofmt.exe -w <owned source paths>`: pass. `gofmt` is not on the ambient PATH; the repository's Go distribution was used.
- `git diff --check`: pass (only normal Git CRLF conversion warnings).
- Four temporary Go test methods passed, then sources were removed as required. Their coverage included18 strict TSV boundary samples,13 application validation samples, more than64KiB of consumed progress, byte-by-byte pipe fragmentation, overlong-line recovery, EOF flush, ordinary-output overflow, phase persistence, monotonic counters, fixed denominators, candidate reset, actual source-byte observation and cancellation freeze.
- After the root agent's stalled-transfer integration finding, first positive byte/fragment persistence was added and all four temporary test methods were rerun successfully.

## Boundaries and next steps

- Root agent owns the reusable integration/browser runner, final binary builds and pinned real downloader smoke evidence. This report does not claim public-site access, target NAS performance or deployment acceptance.
- Progress is observational: reaching a byte/fragment denominator never marks the task imported, publishes data or changes revision/CAS ownership.
- Phase snapshots and the first nonzero observation survive process restart. Between subsequent progress saves, up to one second of reports may be absent from the persisted snapshot; ordinary stalled transfer does not synthesize additional progress.
- No commit, archive, deployment or remote operation was performed by this implementer.
