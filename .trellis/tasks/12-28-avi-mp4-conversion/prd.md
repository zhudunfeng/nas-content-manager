# AVI upload and library conversion to MP4

## Goal

Make manually uploaded AVI videos playable through the existing browser player by converting them to MP4 automatically. Let an administrator convert an already indexed AVI into MP4 from the library. The selected behavior is to keep only the MP4 after successful conversion.

## Requirements

- Automatically convert AVI inputs in local video uploads to browser-compatible MP4 before the upload is reported as successfully imported.
- Provide an explicit conversion action for existing AVI items in writable media roots, replacing the source in the same directory.
- A successful conversion leaves only the MP4. A failed or interrupted conversion retains the AVI.
- Remove the AVI only after the MP4 has been produced, validated, and safely published. Keep the existing source available on every failed or interrupted conversion.
- Preserve authenticated library visibility, Range playback, item progress, and family-account access rules.
- Report conversion state and failures in the existing upload/library UI without treating transfer completion as conversion or scan completion.
- Refuse output-path collisions and media roots that do not permit the requested replacement.

## Acceptance Criteria

- [ ] A manually uploaded AVI is imported as an MP4 item with playable H.264 video and AAC audio in the supported browser test.
- [ ] After successful automatic conversion, the source AVI is not left as a second visible video item.
- [ ] An existing AVI in a writable media root exposes an explicit MP4 conversion action and becomes one playable MP4 item after success.
- [ ] Failed, cancelled, or interrupted conversion retains the AVI and leaves no partial MP4 published.
- [ ] Existing item identity, favorites, tags, albums, episode metadata, and progress remain attached to the converted MP4.
- [ ] Converted playback supports authenticated byte Range, seeking, and existing progress save/restore behavior.
- [ ] Viewer/account/library authorization cannot start or retrieve another library's conversion.
- [ ] Read-only and managed publication roots reject replacement with a user-readable reason.
- [ ] Project verification passes under `scripts/project_env.py`.

## Definition of Done

- Backend and frontend changes follow the current runtime, upload, playback, and directory-ownership contracts.
- Relevant Go tests and isolated upload/video browser verifiers pass.
- Durable conversion behavior across restart is either implemented and verified or explicitly recorded as unfinished.
- No automatically generated unit-test-only files remain after verification.

## Technical Approach

Use the existing persistent `jobs` worker for administrator-triggered replacement and the upload-owned processing worker for automatic AVI conversion. Preserve upload manifest/part facts separately from the final published path and size so exact read gates continue to work. Convert into an owned same-directory or prepared-tree temporary file, probe the MP4 streams, then publish without overwriting a collision. Keep the AVI until filesystem and item/publication facts have been reconciled. Existing-item updates retain the item ID so favorites, tags, albums, episode metadata, and progress stay attached. Ordinary read-only media and download/collection-owned publication roots are outside replacement scope because their publication ledgers are immutable; the endpoint reports why the operation is unavailable.

## Decision (ADR-lite)

**Context**: The browser player sends AVI to native playback, and existing upload publication/read gates rely on exact manifest paths, sizes, and modification times.

**Decision**: Transcode AVI to H.264/AAC MP4 during upload processing. For existing indexed items, expose an administrator-only persistent background job that atomically replaces the AVI in the same writable directory. Preserve the item row and store upload publication-output facts separately from the original transfer manifest.

**Consequences**: Upload completion includes conversion time and MP4 output consumes space. Existing conversion is unavailable on read-only roots and publication-managed download/collection files. On any conversion or publication failure, the AVI remains recoverable and no partial MP4 becomes visible.

## Research References

- [`research/conversion-architecture.md`](research/conversion-architecture.md) — upload, index, auth, durable-job, and verification invariants.

## Out of Scope

- General transcoding for non-AVI formats.
- Changing the global browser playback adapter or accepting arbitrary external media URLs.
- Changing unrelated upload size or codec admission limits.

## Technical Notes

- `.trellis/spec/backend/upload-contract.md`
- `.trellis/spec/backend/runtime-contract.md`
- `.trellis/spec/frontend/video-playback-contract.md`
- `.trellis/spec/frontend/directory-structure.md`
- `internal/app/upload_validate.go`, `internal/app/upload_process.go`, `internal/app/media.go`
- `web/src/components/uploads/LocalUploadCenter.vue`, `web/src/components/catalog/MediaDetailsDialog.vue`, `web/src/features/video/useVideoPlayback.ts`
