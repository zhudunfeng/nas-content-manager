# Local media upload contract

## 1. Scope / Trigger

Applies to `upload_*.go`, schema11/schema16, publication checks in `download_gate.go`, and the persistent browser upload queue. Administrators upload local video, comic, novel or image files into dedicated managed libraries. Ordinary library creation does not grant write access. Uploads are enabled by default and have an app-owned persistent frontend switch. Base Compose provides a dedicated upload volume; `compose.uploads.yaml` optionally substitutes a host directory. User instructions are in `docs/uploads.md`.

## 2. Signatures

| Endpoint | Contract |
| --- | --- |
| `GET /api/uploads/capabilities` | Flat `{enabled,reason,chunkBytes,maxFileBytes,maxBatchBytes,maxFiles,maxConcurrency,targets,supportedTypes}` |
| `GET /api/uploads/settings` | Flat `{revision:string,enabled:boolean,available:boolean,reason:string,source:default\|deployment\|saved}` |
| `PUT /api/uploads/settings` | `{revision:string,requestId:string,enabled:boolean}` →200 current settings; administrator-only app preference, no restart. Deprecated integer `maxImagePixels` is accepted only for compatibility and exact retry, without affecting uploads. |
| `POST /api/uploads/targets` | `{requestId,contentType}` →200/201 `{target}`; target has `id,contentType,libraryId,displayName` |
| `POST /api/uploads` | `{requestId,targetId,contentType,fileCount,totalBytes,title}` →201 or identical retry200 `{upload}` |
| `PUT /api/uploads/{id}/manifest/{page}` | Zero-based sequential page; `{files:[{clientFileId,relativePath,sizeBytes,lastModifiedMs}]}` →201 or identical retry200 `{files}` |
| `POST /api/uploads/{id}/seal` | `{revision,manifestHash}` →200 `{upload}` |
| `GET /api/uploads[/{id}]` | List `{uploads,nextCursor}` / detail `{upload}` |
| `GET /api/uploads/{id}/items` | `{itemIds,nextCursor,total}`; offset cursor, at most100 actual covered item IDs per page |
| `GET /api/uploads/{id}/files` | `{files,nextCursor}`; `pageSize` maximum100 |
| `GET /api/uploads/{id}/files/{fileId}/parts` | `{parts,nextCursor}`; `pageSize` maximum256 |
| `PUT /api/uploads/{id}/files/{fileId}/parts/{index}` | Raw octet stream, `X-Qiku-Part-SHA256` lowercase hex; exact frozen part length |
| `POST /api/uploads/{id}/{complete,cancel,retry-processing,retry-import}` | `{revision,requestId}` →202 `{upload}`; completed/terminal complete or cancel may return200, stale operations require GET reconciliation |

`schemaV11` adds STRICT `upload_targets`, `uploads`, `upload_manifest_pages`, `upload_files`, `upload_parts`. `schemaV16` adds STRICT `upload_file_outputs` and `video_transcode_outputs`, with a partial unique index allowing one active existing-item conversion per item. Keep historical schemas1–15 frozen. `checkUploadSchemaStructure(ctx, reader)` and the AVI-output probes validate exact ordinary STRICT table field/type sets. Current-head snapshots require16 and39 core tables, including the exact STRICT video-series, comic-series, scan-scope and AVI-output tables. Offline reset explicitly supports5–14 and only validates/preserves upload rows; it never starts upload recovery, publication or cleanup.

## 3. Contracts

- Control JSON retains64KiB and strict required field/type/key decoding, including duplicate/null/trailing rejection. Each manifest page contains1–64 files. IDs supplied by users are opaque; never derive a server path from a client ID. `requestId` is a canonical UUID. Create intent is bound to the actual authenticated owner.
- Seal digest is SHA256 of entries sorted by `clientFileId` in UTF-8 byte order, each encoded as `clientFileId + NUL + relativePath + NUL + decimal(sizeBytes) + NUL + decimal(lastModifiedMs) + LF`, UTF-8, lowercase hex. The browser generates ASCII client IDs. Do not order by random server file IDs or insertion order. Seal verifies declared count/bytes and immutable manifest before receiving data.
- `Upload` exposes `id,contentType,title,targetId,libraryId,state,stage,importState,revision,fileCount,totalBytes,confirmedBytes,chunkBytes,expiresAt,error,itemIds,itemCount,createdAt,updatedAt`; never expose private root paths or filesystem identity. Inline `itemIds` contains at most100 IDs; use the items endpoint for the complete set. File records bind `clientFileId` and the normalized relative path to a server `id`, size and `partCount`.
- Transmission states: `manifesting/receiving/processing/publishing/published/failed/blocked/recovery_required/cancelling/cancelled/expired`. Import facts: `pending/queued/scanning/imported/failed`. `published` alone does not mean indexed. Only actual scanner coverage produces `imported` and `itemIds`. Failed import retry must clear the previous scan-job reference; scanning work cannot be reset arbitrarily.
- Browser hashes one bounded Blob at a time in a Worker with an HTTP-compatible SHA256 implementation. Two global sending slots across all entries; server independently limits receivers. Progress counts durable acknowledgements. Refresh requires source reselection and digest comparison of every acknowledged part before any missing part is sent. Filename/size/mtime are candidate matching data, not content proof. Account changes abort local requests and invalidate late async results.
- Revoking a previously acknowledged missing/corrupt part increments the control revision. The browser accepts lower confirmed bytes only from newer revisions, ignores old revisions, and merges normal same-revision acknowledgements monotonically. Omitting the revision increment would preserve nonexistent bytes in an already open page.
- Root is a dedicated writable directory, initially empty or bearing the existing ownership marker. An explicit root must already exist. When omitted, native configuration chooses `<canonical DataDir>-uploads`; only this exact automatic root may be created after verifying parent/overlap boundaries. Docker image creates and owns `/uploads`; base Compose mounts a separate named volume. Pin root/filesystem identity, reject symlink/reparse/hardlink and overlapping roots, and use root-relative handles. Staging and complete must share a filesystem. Reserve approximately2S plus receiver overhead and minimum free space. Merge uses bounded buffers, rehashes every part and records the whole-file hash. Publish an entire batch with a no-overwrite same-volume rename and durable intent. Unknown/conflicting disk facts fail closed.
- Session staging ownership binds the real identities of the session and its parts/receiving/prepared directories in a synced marker. Merely recognizing a UUID, a part filename or a copied marker is insufficient. Reception, recovery, processing and cleanup recheck identities; a replaced directory is blocked and preserved for administrator inspection. Publication may move the already verified prepared directory to the final batch path.
- Upload control responses stay within64KiB after JSON encoding. List/file/part pages may return fewer than the requested number with a continuation cursor. Manifest registration checks its entire returned mapping before mutation; an oversized mapping returns413 so the caller can submit a smaller page. Do not truncate an accepted page's stable file IDs.
- Scans and all original/cover/reader/file paths share the publication gate, including when uploads are disabled. Staging is never readable as media. Cancellation/expiry only remove precisely owned unpublished data, never published files. Root/target/account/session changes block writes and publication. Published content continues through the original ACL, recycle and reader flows.
- Upload env defaults: `NAS_UPLOAD_ENABLED=true`, `NAS_UPLOAD_ROOT=<canonical DataDir>-uploads` for native startup; `CHUNK_MIB=8` (1–16), `MAX_FILE_GIB=100` (1–1024), `MAX_BATCH_GIB=200` (1–4096), `MAX_FILES=10000` (1–10000), `MIN_FREE_GIB=2` (0–1024), `IDLE_HOURS=24` (1–168), `MAX_AGE_DAYS=7` (1–30), `MAX_RECEIVERS=4` (1–16), `MAX_ACTIVE_PER_USER=3` (1–20), `MAX_ACTIVE=12` (1–100). All suffixes carry `NAS_UPLOAD_`. Saved app preference takes precedence over the initial environment switch, while root/limits retain deployment ownership. Existing sessions freeze chunk size. Only exact binary-part routes receive the larger body budget and180-second local read deadline; retain ordinary request limits.
- Settings JSON uses bounded persistent receipts (32) and revision CAS under the data-directory process lease. Sync a unique temporary file, replace through the data-root handle and attempt directory sync; local restart checks do not establish filesystem power-loss atomicity. Identical request retries survive restart and return the current snapshot without restoring historical intent; a requestId with changed intent/owner or a stale revision returns409. Malformed persisted settings fail upload writes closed. GET performs no initialization. Disabled startup does not create the upload root; enabling performs a lazy preflight. Successful root publication must synchronize with every later reader, and the handle stays open until handlers/workers stop. Do not mutate immutable `App.config` from requests.
- Saving off linearizes with upload control mutations, final part confirmation and final publication. Background work pauses instead of recording disabled state as a disk failure. Keep already acknowledged parts and states; re-enabling resumes eligible work. Existing published media remains readable through the shared gate. Settings UI freezes revision/requestId/enabled after unknown results, locks editing and retries the complete original request. It is independent of the desktop host form's editable flag.
- Long network bodies and publication hashes hold neither the settings commit gate nor a session lock that a gate holder may wait for. Reacquire gate then session lock before final publication. `updateWorkError(ctx, ...)` checks the original worker context inside the gate before changing failure facts, so rapid off/on cannot revive a cancelled worker. `unconfirmPart` uses the same gate and preserves confirmations while disabled or cancelled.
- Format budgets: image32MiB with the existing manifest-extension allowlist; TXT16MiB UTF-8/GB18030 with paragraph budget; EPUB64MiB compressed/5000 entries/32MiB entry/256MiB expanded; CBZ2GiB compressed and expanded/10000 pages/32MiB page, no encryption/ZIP64. Video uses the existing bounded native probe. AVI files additionally produce a verified H.264/AAC MP4 in the owned prepared tree before publication. The original AVI remains in prepared storage until the MP4 publication fact and final move succeed, then only the MP4 is published.
- Image, comic-scatter and CBZ-page upload validation streams bounded bytes without sniffing signatures, comparing body format with the extension, parsing dimensions, limiting pixels or fully decoding image data. Mismatched formats or damaged bodies may publish. CBZ pages still validate actual decompressed length and CRC. Upload admission preserves original bytes and its filename allowlist. For standalone images, the separate preview path can display HEIF/HEIC inside an allowed filename on a runtime with the required tools. See the [runtime contract](./runtime-contract.md).
- EPUB checks include well-formed container/package XML (each at most1MiB, depth64 and200000 tokens), unambiguous required metadata/manifest/spine, safe existing referenced entries and valid bounded spine reading documents. XHTML/SVG reading entries retain the32MiB entry budget. A valid ZIP or image header alone does not prove readable media.

## 4. Validation & Error Matrix

| Condition | Required behavior |
| --- | --- |
| Anonymous/viewer/other owner or account binding mismatch | Existing401/403/404 boundaries; no foreign metadata or part hashes |
| Invalid JSON/path/part index/header |400; do not enlarge control-body limits |
| Unsupported binary content type |415 |
| Transfer body/hash mismatch, image byte-budget/read failure or failed non-image media validation |422 or durable processing failure; never publish a partial transfer |
| Changed idempotent intent/page, stale revision, inconsistent state/digest |409; retain original facts |
| Receiver/active-session limit |429 with bounded browser retry |
| Disabled preference |503 for new upload writes; preserve acknowledged data and resumable state |
| Changed/unwritable root |503 or durable blocked fact |
| Settings anonymous/viewer, invalid JSON, stale revision/changed retry |401/403,400/413,409 respectively; retain prior persisted preference |
| Insufficient reserved/free capacity |507; preserve recoverable acknowledged data |
| Missing confirmed part after restart |Reconcile away missing confirmation or require recovery; never trust the ledger alone |

## 5. Good / Base / Bad Cases

- Good: multiple Chinese PNGs, H264 MP4, valid CBZ/folder chapters, UTF-8/GB18030 TXT and EPUB upload, publish once, index fully and open through existing readers.
- Base: a one-byte declaration still follows the same single-part protocol; non-image validation may reject its content, while an allowed image filename has no body-format admission check. A valid small file requires one part. Interrupted transfers resume only after source verification.
- Bad: same name/size/mtime with changed middle bytes cannot resume over confirmed data. Unsupported filename extensions, path collision, encrypted archive and deleted target must not publish. Image-body format and decodability are not upload admission; a published mismatched or damaged image can fail later reading or thumbnail work. A completed upload with failed indexing retains its bytes and offers import retry.
- Settings: fresh defaults accept upload, frontend off immediately stops new confirmations without deleting parts, saved off survives restart despite an enabled environment fallback, and on resumes processing. A CLI/Docker administrator can edit this app preference while the desktop host configuration remains read-only.

## 6. Tests Required

- `scripts/verify_uploads.py`: real isolated HTTP/SQLite/filesystem, strict JSON and paginated manifest, SHA/length/idempotence/concurrency, restart reconciliation, owner/session/CSRF, cancellation/expiry/target changes, all four formats and original readers.
- `scripts/verify_uploads_browser.py`: real current frontend, four upload entry flows, original playback/readers, pause/reload/reselection mismatch and correct resume, closed-panel continuation, role boundary, four widths and two themes.
- `scripts/verify_upload_settings.py`: clean defaults and automatic-root isolation, strict settings validation/CAS/idempotency, authorization, disabled writes, acknowledged-part retention, resume and restart precedence. Browser suite also checks settings save/reload, unavailable-to-settings navigation, unknown response exact retry, conflicts and keyboard controls.
- `scripts/verify_uploads_large.py`: actually send every byte beyond4GiB, publish/index, stream every byte back and compare independent SHA256; sample owned process RSS and upload-volume logical size. Sparse source fixture and padded short video must be disclosed separately from actual network transfer.
- Frozen head10 migration preserves existing rows; a structural conflict rolls back; future17 is rejected by current head16. Nonempty upload rows survive snapshot and offline-account operations unchanged. Run appropriate backup/account/family/recycle/album and core regressions.
- Evidence binds the actual binary/frontend hashes. Local Windows/loopback checks do not prove NAS, power-loss, real proxy, real ENOSPC or mobile-device behavior. Record these boundaries honestly in task acceptance.

## 7. Wrong vs Correct

Wrong: mark a received final part as100% complete, scan staging, retry failed import while retaining the old failed `scan:<jobId>`, or accept a reselected file based on name/mtime.

Correct: acknowledge synced part facts, separately persist processing/publication/index coverage, keep staging behind the shared gate, clear stale failed scan references on a permitted retry, and rehash every acknowledged part before resuming missing data.

## Scenario: AVI upload conversion and existing-item replacement

### 1. Scope / Trigger
- Trigger: browser playback requires uploaded AVI files and administrator-selected existing AVI files to become H.264/AAC MP4 while preserving publication and item identity invariants.

### 2. Signatures
- `POST /api/items/{id}/convert-mp4` accepts no body and returns `202 {job:Job}` for an administrator and an indexed AVI in a writable ordinary or local-upload root.
- `(*uploadManager).transcodePreparedAVI(ctx context.Context, upload Upload, file UploadFile) error` converts an AVI inside the owned prepared tree and records `upload_file_outputs(file_id,relative_path,temp_path,size_bytes,sha256,mod_time)`.
- `(*App).transcodeVideoJob(ctx context.Context, job Job) error` converts an existing AVI through the persistent `transcode` job and records `video_transcode_outputs(job_id,relative_path,size_bytes,sha256,mod_time)` before replacement.

### 3. Contracts
- Upload processing converts only `.avi` inputs. The output uses the same relative stem with a lowercase `.mp4` extension, H.264 video, AAC audio when audio exists, `yuv420p`, and a browser-compatible MP4 container. The output is probed and hashed before it becomes the published path. The source AVI remains available until publication succeeds, then the final batch contains only the MP4.
- Existing conversion requires administrator authorization, a writable media parent, no same-directory MP4 collision, and a publication gate owner that is an ordinary library or local upload. Download- and collection-managed publication paths remain immutable.
- Existing conversion writes a same-directory `.qiku-transcode-<jobID>.pending`, records stable output facts, moves the AVI to `.qiku-transcode-<jobID>.source`, moves the MP4 into the final name without overwrite, updates the same item row, then removes the recovery source. Restart reconciliation verifies every recorded size, modification time, SHA256 and MP4 probe before completing or restoring the AVI.
- The item ID is retained by the database update. Favorites, tags, albums, episode metadata and progress use the existing item foreign key and remain attached. Playback continues through authenticated `GET/HEAD/Range /api/items/{id}/file`.
- `upload_file_outputs.relative_path` is relative to the upload batch directory, such as `episode/clip.mp4`. The corresponding `items.relative_path` includes the batch ID, such as `<upload-id>/episode/clip.mp4`. Manual conversion of a published upload saves both paths in the same transaction using the owning upload publication.
- Startup reconciliation recognizes the legacy extra batch prefix. It verifies the original AVI manifest, the indexed MP4, the existing file's identity, size, nanosecond modification time and recorded SHA-256, and checks for a batch-local collision. It then repairs the output path and clears the missing flag on the same item in one transaction. Reconciliation also works after conversion job history expires.

### 4. Validation & Error Matrix
- Missing FFmpeg/FFprobe, invalid AVI, unsupported output, disk failure or cancellation before publication → failed/cancelled job, AVI retained, no published MP4.
- Existing MP4 name, read-only parent, managed download/collection publication, missing source, or changed source identity → 409 at admission or durable failed job, AVI retained.
- Output probe, hash, file identity or database update mismatch → recovery-required failure with the source or hidden recovery file preserved for reconciliation.
- Restart with `.source` or a recorded output → verify the recovery facts and either finish the atomic replacement or restore the AVI. Never trust a filename alone.
- A legacy ledger row with a missing file, mismatched digest, or occupied batch-local path remains unchanged. The existing playback authorization continues to apply.

### 5. Good / Base / Bad Cases
- Good: an uploaded AVI appears as one MP4 item with H.264/AAC metadata and byte-range seeking, while the AVI is absent from the published tree.
- Base: an existing AVI conversion keeps its item number and personal relations after a successful same-directory replacement.
- Bad: conversion output collides with an existing MP4, a failed FFmpeg process leaves a visible MP4, or a retry adopts an unknown pending file.

### 6. Tests Required
- Isolated upload integration with a real AVI fixture: assert automatic conversion, H.264/AAC probe, only-MP4 publication, authenticated Range response and scanner coverage.
- Existing-item integration: assert administrator-only admission, writable-root and collision rejection, same item ID, favorite/tag/album/episode/progress preservation, cancellation, restart recovery and source retention on failure.
- Verify an existing upload with a nested path returns HTTP 206 after manual conversion. Persist a legacy path and remove its job history, then restart with an incorrect and a correct recorded digest. Assert the first restart leaves the file unavailable, the second serves the expected MP4 byte range on the same item, and anonymous access receives HTTP 401.
- Run the schema/backup verifier with schema16 and the frontend build through `scripts/project_env.py`.

### 7. Wrong vs Correct
- Wrong: delete the AVI after FFmpeg exits successfully and then discover that MP4 publication or index update failed.
- Correct: persist and validate MP4 facts first, coordinate source and output moves with a hidden recovery file, update the existing item, and remove the AVI only after the MP4 and index agree.

## Scenario: Local-upload images without signature, decode or pixel admission

### 1. Scope / Trigger
- Trigger: local image uploads must stop rejecting image bodies based on filename/body-format disagreement, decoder support, dimensions or pixel budgets, and the obsolete frontend pixel setting must disappear.

### 2. Signatures
- `GET /api/uploads/settings` returns only revision, enabled, availability, reason and source.
- New frontend `PUT /api/uploads/settings` sends strict `{revision,requestId,enabled}`; legacy optional integer `maxImagePixels` remains accepted solely for compatibility and exact original-request comparison.
- `validateUploadImage(reader io.Reader) error` reads bounded bytes and checks the32MiB budget without any signature or image decoder call. `validateUploadCBZ(ctx context.Context, file *os.File) error` additionally verifies each page's actual expanded length and CRC.

### 3. Contracts
- Keep supported filename extensions at manifest/archive entry admission and byte budgets for image, comic scatter and CBZ pages. Do not call `http.DetectContentType`, `image.DecodeConfig` or `image.Decode` in image upload admission. A mismatched, header-only or damaged body may publish; publication does not prove later reader/thumbnail success. Stream to EOF within the budget so CBZ CRC errors cannot be skipped.
- Keep strict historical schema-1 settings readable when top-level or receipt inputs contain `maxImagePixels`; do not activate or validate the old pixel range. New saves omit the top-level obsolete field while retained receipts preserve the original field's presence and value.
- Continue administrator authorization, revision compare-and-swap, exact retry, durable replace and upload-switch gating. The obsolete field cannot restore a pixel limit or be silently discarded from exact request identity.
- The frontend has no pixel input, draft, validation, hint or submit field. Unknown results still freeze the original revision/requestId/enabled request.
- Failed uploads retain the historical error stored when processing failed; a policy upgrade does not silently rewrite past outcomes. Explicit `retry-processing` clears the old error and revalidates the retained parts under the current policy. When an old error persists after an upgrade, bind the running process digest and actual upload ID/time, then distinguish a historical card from a new failure. A file labelled `.jpg` can have a HEIC `ftypheic` header; the current policy admits those original bytes without converting them into JPEG or promising preview support.

### 4. Validation & Error Matrix
- Anonymous/viewer or cross-origin save → existing401/403 boundaries.
- Legacy integer pixel field → accepted but ignored for upload policy; null, noninteger, duplicate or unknown fields →400 under the existing strict JSON contract.
- Stale revision or changed request-ID reuse →409; identical complete retry → current snapshot without reapplying historical intent.
- Image body format differs from its supported filename extension, has excessive declared dimensions or is undecodable → no upload signature/decode/pixel rejection. Byte-budget overflow, read failure or corrupt ZIP CRC/length → failed processing without publication. Unsupported filename extensions remain rejected before transfer.

### 5. Good/Base/Bad Cases
- Good: upload small fixtures with huge declared image dimensions or mismatched body formats through image, comic-scatter and CBZ flows without allocating an expanded image; normal images continue to publish, index and open.
- Base: old settings containing pixel fields load across restart, and an old complete request retries precisely without restoring any budget.
- Bad: deleting compatibility fields from strict persisted DTOs stops existing uploads at startup; ignoring those fields in receipts incorrectly accepts changed original intent.

### 6. Tests Required
- `scripts/verify_upload_settings.py`: no response pixel field, strict malformed compatibility input, historical settings/receipts across restart, exact old/new request retries, authorization and revision checks.
- `scripts/verify_uploads.py`: image/comic-scatter/CBZ fixtures demonstrate no signature/decode/pixel admission, including PNG bytes named JPG, HEIC headers named JPG and bodies with no image signature, while byte/archive checks and normal media reading still work. Assert actual publication/index coverage and exact source bytes; do not equate these with browser display support. Disclose header-only fixtures separately from readable real large images.
- Acceptance for a reported real image also compares its original SHA256 with the published production file and verifies the visible reader when an authorized existing session is available. Do not create duplicate production uploads merely to claim a test; keep existing-record evidence distinct from a newly initiated transfer. A stale historical failure must be retried explicitly rather than relabelled successful in SQLite.
- `scripts/verify_uploads_browser.py`: absent pixel control, working switch save/reload, exact complete original retry, conflicts, keyboard controls, four widths and both themes.

### 7. Wrong vs Correct
#### Wrong
Only remove the error text while retaining signature rejection elsewhere, stop reading early and skip ZIP CRC checks, leave a nonfunctional pixel setting in the UI, or erase legacy receipt intent to simplify loading.
#### Correct
Stream bounded file bytes without a signature comparison, retain manifest-extension and transfer/archive boundaries, remove obsolete runtime/UI settings, retain exact legacy request identity, and keep decoding decisions in the existing reader/thumbnail paths.

Wrong: only change the environment default to true while still requiring an unset root, expose the app switch only in desktop host configuration, or write `config.Uploads.Enabled` concurrently from HTTP.

Correct: provide an isolated default root and persistent Docker volume, own the preference in the app service in every deployment mode, and synchronize runtime settings with final durable commits.
