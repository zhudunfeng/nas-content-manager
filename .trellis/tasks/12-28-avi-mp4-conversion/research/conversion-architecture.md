# Research: AVI upload and item conversion architecture

- Query: Determine how to convert local AVI uploads automatically and allow an administrator to convert an existing AVI to stored MP4, preserving only MP4 after a successful conversion.
- Scope: Internal repository and official FFmpeg reference.
- Date: 2026-12-28

## Findings

### Upload pipeline and publication invariants

- `internal/app/upload_api.go:69-138` creates the managed video library at `<upload-root>/complete/video`. Each upload session is published under `<upload-root>/complete/video/<upload-id>/`, preserving each client manifest relative path.
- `internal/app/upload_validate.go:148-179` probes uploaded video with bounded `ffprobe`, protocol and format allowlists, and requires a video stream. It does not transform media.
- `internal/app/upload_process.go:213-304` merges acknowledged parts into the owned `staging/<id>/prepared` tree and validates each file. `:393-478` verifies that prepared contents exactly match upload-file records, moves the prepared tree to its final path, then records `published`. `:481-545` invokes the normal scanner and marks imported only after exact path/size/mtime coverage.
- `internal/app/upload_models.go:69-101` defines schema11 STRICT upload tables. `upload_files.relative_path`, `size_bytes`, `sha256`, and `mod_time` describe the accepted input manifest and uploaded bytes. Parts also retain byte lengths and hashes. `uploads.total_bytes` and `confirmed_bytes` describe transport, not an encoded output.
- `internal/app/upload_runtime.go:370-390` only allows reads under managed `complete/<type>` trees, never staging. `:392-419` checks exact published file ownership. `internal/app/video_series_store.go:45-57` independently projects upload ownership by exact output path, file size, and modification time. A generated MP4 with a different path or byte size will not pass these checks until publication facts can represent the output.
- Recommendation for upload metadata is to keep immutable transfer/manifest facts and add distinct publication-output facts, such as output path, size, and modification time. This likely requires an additive schema version, exact upload-table structure probes, snapshot updates, and offline-maintenance compatibility review. Reusing the source columns would make the published gate work but would falsify manifest and part-ledger meaning and can report confirmed bytes larger than output size.
- Auto-conversion should happen while the session still owns its prepared directory and before publication. Create and probe the MP4 in that directory, then safely replace the AVI only after the MP4 is valid. This lets the existing import scanner discover MP4 and keeps partial output behind staging. The upload manifest retains the original `.avi` path, so the scanner and published gate must consume the new persisted output mapping.

### Existing item conversion and preservation

- `internal/app/store.go:262-266` gives `items` a unique `(library_id, relative_path)` key. Favorites/tags and progress reference the item ID, and `video_episodes` also references the item ID. Relying on a normal scan to discover a renamed MP4 would insert a new item and leave existing progress/favorites/episode metadata attached to the old AVI row. Update the existing item row and path in place for explicit conversion, retaining the item ID.
- `internal/app/jobs.go:58-149` has a persisted worker queue with cancellation, retry, status, processed count, and startup recovery of `running` jobs. Kinds `scan` and `enrich` are dispatched at `:112-118`; all other kinds currently fall into enrichment, so a new transcode kind needs explicit dispatch. Existing partial unique indexes include scan and enrich jobs in `store.go:268-269`. A per-item active transcode uniqueness rule is needed to suppress double-click/retry races.
- Reusing the generic `jobs` table is a fit for an administrator-triggered conversion and already provides restart recovery. The upload pipeline has its own durable session states and owned-directory recovery. The upload conversion can run in `uploadManager.process`, while the existing-item action can create a `transcode` job. Alternatively, both can use a common conversion function called from those two durable owners.
- Safe file/database transition needs crash reconciliation. Write output to a same-directory temporary file, probe it and verify H.264/AAC output before publication. Do not remove AVI before the MP4 is valid and the item/publication record can point to it. Keep destination collision handling no-overwrite. Because file renames/deletion and SQLite updates cannot share one transaction, the durable job/session stage must allow restart to finish an already-published MP4 or retry from the retained AVI. A failed FFmpeg process or invalid output must leave AVI readable and must not expose a partial MP4.
- `internal/app/media.go:16-66` opens media via validated library roots and publication/recycle gates. `:68-128` performs authenticated, bounded stream admission and uses `http.ServeContent`, preserving Range/HEAD behavior. `internal/app/items.go:231-247` uses the current account's library-authorized `requestItem`.
- `internal/app/server.go:272-277,387` registers exact route templates and defaults non-admin routes to denied through `memberRouteAllowed`. Existing conversion writes should be admin-only, call `requestItem`, and revalidate the current item/library state at execution time. `internal/app/sharing_access.go:22-38` is the allowlist for viewer routes.
- Ordinary media mounts are read-only by default in `compose.yaml:19-20`. App-upload managed roots are explicitly writable. Existing-item conversion in a read-only library cannot replace its AVI in place. Either report an actionable write-permission error and expose conversion only when storage is writable, or define an alternate output root and indexing behavior. The user requested only MP4 after successful conversion, so silently leaving a second visible AVI is not acceptable.

### Media tooling and frontend integration

- `internal/app/media_tools.go:101-107` resolves a controlled absolute FFmpeg/FFprobe tool path and starts cancellable subprocesses without a shell. `internal/app/cache.go:362-430` is the existing bounded FFprobe/FFmpeg pattern for videos and limits process runtime, memory/probe parameters, threads, and output. `Dockerfile:20-22` installs FFmpeg in the standard runtime image.
- Official FFmpeg command documentation covers stream mapping, codec options, and MP4 muxer flags. A conversion should explicitly map the first video stream, optionally map audio, encode H.264/AAC as needed, and use an MP4 layout suitable for progressive playback. Probe the produced file before publication. [FFmpeg documentation](../../../local/markdown-network-endpoints.md#net_url_0010) [FFmpeg formats documentation](../../../local/markdown-network-endpoints.md#net_url_0011)
- `web/src/features/video/useVideoPlayback.ts` infers format from `Item.relativePath`; it uses direct native playback unless a FLV/TS/M2TS adapter is selected. If the published item path and MIME become `.mp4`, the existing reader can use native playback without a new player transport.
- Existing-item UI belongs in `web/src/components/catalog/MediaDetailsDialog.vue`, which already receives `isAdmin`; request/job state belongs in `web/src/features/catalog/useMediaActivity.ts`. Upload conversion state and wording belongs in `web/src/components/uploads/LocalUploadCenter.vue` and `web/src/features/uploads/uploads.ts`. `web/src/components/catalog/MediaDetailsDialog.vue` is the correct path; the attempted `web/src/features/catalog/MediaDetailsDialog.vue` does not exist.

### Verification entry points

- `scripts/verify_uploads.py` covers real upload publication, scanning, exact upload metadata, Range bytes, schema/migration, snapshots, and restart behavior. Add an actual AVI fixture, then assert successful MP4-only publication and source-byte preservation on conversion failure.
- `scripts/verify_uploads_browser.py` exercises the actual upload UI and original playback. Extend it to wait for the conversion state and play the resulting MP4 in installed Chromium.
- `scripts/verify_video_player.py` exercises actual browser decode, seeking and resume for generated media. Add an AVI input with browser-incompatible codec and prove the MP4 item decodes and advances in the real browser.
- A dedicated integration path for converting an already-indexed AVI should verify job authorization, duplicate submission, cancellation/failure, restart recovery, MP4 path collision, same item ID, and preservation of progress/favorites/video episode metadata. Existing family coverage verifies default-deny viewer routes and library grants.
- If database schema advances from15, update `scripts/verify_schema.py`, migration fixtures, `internal/app/backup_verify.go` exact current-table probes, current snapshot checks, and offline account-maintenance version handling. `scripts/verify_uploads.py` currently includes frozen upload migration and snapshot assertions.

## Related specs

- `.trellis/spec/backend/upload-contract.md`
- `.trellis/spec/backend/runtime-contract.md`
- `.trellis/spec/backend/family-sharing-contract.md`
- `.trellis/spec/backend/video-series-contract.md`
- `.trellis/spec/frontend/video-playback-contract.md`
- `.trellis/spec/frontend/directory-structure.md`

## Caveats / Not Found

- No generic transcode implementation or conversion-job kind exists yet.
- The current upload contract explicitly promises original bytes and states that video uploads do not promise automatic transcoding. It must be revised to the user's selected MP4-only success semantics.
- The current API/item DTO has no conversion state. Existing generic jobs can carry operation progress, while upload-specific conversion state likely belongs in upload session stage/import state or additional persisted output facts.
- The repository has read-only ordinary media mounts by default. Replacement of existing AVI outside writable managed upload roots needs a deliberate writeability contract.

> `NET_` 网络端点与来源见[本地记录](../../../local/markdown-network-endpoints.md)。
