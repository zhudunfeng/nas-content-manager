# Backend implementation and evidence

## Delivered

- Added schema12 as an atomic schema11 migration: library-local `video_series`, item-keyed `video_episodes`, and durable `video_download_series`. Manual detach is a nullable-series manual row, so later scans preserve exclusion. New tables are STRICT, carry foreign keys and bounded ordinal/title checks, and are included in snapshot/offline structure validation.
- Added the PRD's six series/episode read and write APIs. Reads apply live library ACL, recycle and missing filters. Lists are paginated with default48/max96 and reject invalid or duplicate parameters. Writes use the existing live administrator/account revision transaction checks. Series rename uses revision CAS and preserves current membership as manual.
- Extended original `Item` and `Download` DTOs with nullable episode/grouping metadata; original media IDs, personal state, streaming and publication remain authoritative.
- Routed the shared `indexItem` entry through conservative explicit-name recognition. Supported `S01E02`, `1x02`, Chinese season/episode words, E/EP with directory context, season directories and season-suffixed show directories. Multi-episode/range/conflicting markers and arbitrary bare numbering are rejected. Explicit frozen download title/season overrides only recognized ordinal metadata.
- Kept BT magnet/torrent and persistent search retries immutable: a changed type/title/season or omitted prior grouping returns409 for the original request UUID or same content hash.
- Added tracked, cancellable startup backfill using100-item keyset pages, closing the cursor before writes and checking the original publication gate. Navigation also uses100-item candidate pages with one gate snapshot, skips frozen candidates/versions, and selects the smallest visible item ID of the next distinct coordinate across pages/seasons.

## Changed source files

New: `internal/app/video_series_schema.go`, `video_series_models.go`, `video_series_parse.go`, `video_series_store.go`, `video_series_api.go`.

Updated: `internal/app/store.go`, `server.go`, `models.go`, `items.go`, `jobs.go`, `sharing_access.go`, `downloads.go`, `download_models.go`, `collection_bt.go`, `torrent_search_download.go`, `account_offline_store.go`, `backup_verify.go`.

## Verification executed on 2026-12-10

All commands ran through `python -B scripts/project_env.py -- ...`; caches and temporary files remained under `.runtime/`.

- Explicit bundled `gofmt.exe` applied to changed Go files.
- `go vet ./...`: passed.
- `go test ./...`: passed compilation; repository currently has no retained Go test source, so this is not behavioral evidence.
- Temporary `TestTemporaryVideo*` behavioral suite: passed, then `internal/app/video_series_temporary_test.go` was deleted as required. Coverage:32 parser cases,8 invalid pagination forms,6 strict download JSON forms, intent comparison; idempotent scans and cross-library identity; manual detach;103-candidate navigation over a100-row boundary with frozen/missing/disabled account checks;16 magnet/torrent request/hash grouping retries and4 persistent search retry forms;204-item startup backfill with100-row paging, manual/missing/unpublished exclusions and repeat idempotence; migration conflict rollback preserving schema11.
- `go build -o .runtime/bin/nas-series-final.exe ./cmd/nas`: passed. This final artifact includes the strict max96 rejection, directory season inheritance, extra marker rejection, and publication-aware navigation. Parent integration verification used earlier `nas-series-next.exe`; final regression must use the final artifact or a fresh build.
- Parent reported28 real HTTP/API assertions passing on the earlier candidate, including controlled qB magnet publication, selected2/3 files, Range streaming, restart, snapshot, offline maintenance, actual schema11 migration and migration conflict/future-head rejection. Parent also reported browser torrent submission/publication success. Parent owns the reusable verifier and browser evidence; see the task verification records rather than treating this report as a duplicate run.

## Decisions, limits and follow-ups

- Publication/decoding is delegated to the existing gate and player; grouping does not authorize source access, add codecs or transcode media.
- Independent review added one pre-pagination SQL publication predicate for series counts, covers, seasons, totals and item pages. It requires exact current published manifest membership and indexed size/mtime under current/historical download, collection and upload roots; frozen, unknown, unselected and old-version files are excluded consistently. Actual filesystem identity and mount/symlink/version checks remain in episode context/navigation and source-byte gates; externally changed bytes can remain in indexed metadata until reconciliation. See `check.md` and `evidence/review-publication-*.json` for the final reviewed artifact and12 focused HTTP assertions.
- Startup backfill reads names and ledger state only; ambiguous bare numbers need administrator correction. Auto-follow subscriptions and external metadata lookup remain outside this basic release.
- No remote deployment, public peer throughput or target NAS performance claim. Run independent Trellis review and the parent's final integration/browser checks against the final build before task completion.

Sources: task `prd.md`, `research/backend-series.md`, `.trellis/spec/backend/runtime-contract.md`, `download-contract.md`, `video-series-contract.md`; implementation files above.
