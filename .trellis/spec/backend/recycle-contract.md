# Content recycle contract

## 1. Scope / Trigger

Applies to physical content removal, recycle settings, schema9, scan/media gates, and filesystem cleanup. Administrators move indexed ordinary or exactly published managed media into a same-volume reserved directory. Unpublished download/collection data and engine roots remain protected. Removing a library still removes only its index.

## 2. Signatures

- `DELETE /api/items/{id}` → `{ok:true}` moves the indexed entity; the client never supplies a filesystem path.
- `GET /api/recycle-bin?page=1` → `{entries:RecycleEntry[],total:number,page:number,pageSize:50,retentionDays:number}`.
- `POST /api/recycle-bin/{id}/restore` → `{ok:true}` restores only to the original path without overwrite.
- `POST /api/recycle-bin/clear` with `{confirm:true}` → `{removed:number,failed:number}` attempts the initial record range across all pages.
- `GET /api/recycle-bin/settings` and `PUT /api/recycle-bin/settings` use `{retentionDays:number,revision:number}`.
- `(*App).recycleMove(ctx context.Context, actor int64, itemID int64) error`, `recycleRestore(ctx context.Context, actor int64, id int64) error` and `recycleSweep(ctx context.Context, all bool) (int,int,error)` own filesystem transitions.
- `schemaV9` adds STRICT `recycle_entries` and singleton STRICT `recycle_settings`. Current runtime/snapshot head is16; offline account maintenance explicitly supports5–14 and checks recycle structure at9–14, album structure at10–14 and upload structure at11–14. Schemas15–16 remain outside that maintenance support set.

## 3. Contracts

- Settings seed is `(id=1,retention_days=30,revision=1)`. Accept integer days1..3650 and positive int64 revision below MaxInt64; a successful CAS increments revision. Missing/invalid persistent settings block deletion. Settings require no environment variable or service restart. Only future deletions use the new value; stored `expires_ms` never changes on settings save.
- Settings writes use the strict family JSON decoder: exact required keys, no duplicate/escaped duplicate/unknown/null/wrong-type/trailing fields. Conflict or unknown browser write outcomes trigger GET reconciliation, never automatic PUT replay. Cancel and discard account-stale requests.
- Entries expose only ID/title/libraryName/relativePath/size/deletedAt/expiresAt/state and optional safe error. Absolute paths, random payload tokens and filesystem identities remain server-only.
- Move under the original parent into `.qiku-recycle-bin/<server-random-token>` with platform no-overwrite semantics. Persist `moving` before rename, reconcile to `ready`; restore persists `restoring`; cleanup persists `purging` before deletion. The hourly worker also reconciles at startup. Reconciliation of `moving`/`restoring` must validate the full stored payload manifest before making content visible or finalizing the transition. A partial purge can never become restorable.
- Keep original items and personal state until permanent purge. Hide every active recycle entry from list/search/stats/detail/media/cover/reader and scan missing cleanup. Coordinate scans and library mutations with `recycleMu`; close SQLite cursors before nested queries or file operations.
- Reject symlinks/reparse points, mount points, nonlocal paths, changed parent/bin/payload identity, protected data/backup roots, managed roots/staging/unpublished or unlisted paths, and overlapping libraries/items. Published managed items must pass the normal physical publication gate on first move. Restore/purge use original publication ownership and persisted recycle identities without requiring the original source to exist or the engine to remain ready. Ordinary files require recorded identity/size/mtime. Flat comic directories contain1..10000 direct supported image files only, with no links/subdirectories/unknown files. Persist each page's name/identity/size/mtime in `manifest`; restore requires the full set, partial purge retry permits only missing original pages and rejects added/replaced/modified pages.
- Persist managed removal facts in the same transaction as `moving`, and increment the owning task revision so stale background validation cannot revoke publication or replace the updated manifest. Collection files retain their original version with optional server-owned `removed:true`; downloads retain the frozen selection and append completed `media_remove` operations keyed by `media-remove:<task>:<manifestVersion>:<fileIndex>`. Gates and import/validation skip only these files. All removed is a valid empty media projection. Restore or failed-move reconciliation revokes the exact facts atomically with recycle-record removal; permanent purge retains them to prevent later same-name files resurfacing. No schema migration is required. Never turn an ordinary missing file into a removal fact.
- Never recursively delete a recycled directory. Delete validated direct pages and then remove the empty directory. Retain failed records and log Chinese diagnostics. Unknown or disconnected storage is a failure, never an inferred successful purge. No background real-NAS acceptance is implied by local fixtures.
- Base Compose and Instabox overlay use `MEDIA_ACCESS_MODE=ro` by default. Managed overlays use `DOWNLOAD_ACCESS_MODE=ro`; explicit `rw` enables moves under the mounted download root if host permissions allow. Collection deployments always mount `/collection` read-only and mount `/collection/complete` separately with `COLLECTION_ACCESS_MODE=ro` by default; explicit `rw` enables recycling only under the published complete subtree. Staging, private state, engine roots and unrelated media roots remain read-only. These OS prerequisites are separate from retention settings and do not widen staging publication. Desktop fixed templates remain readonly. Recycling does not issue engine delete/stop commands; active BT recheck/missing states retain existing task freeze protection.
- Current schema12 snapshot validation checks33 real core tables, exact nonhidden columns and STRICT status for both recycle tables, plus the valid singleton and exact album/upload structure. Historical DDL remains frozen; future-version refusal fixtures use13. Album membership survives recycling/restoration, is hidden while recycled and cascades only on permanent item removal. A database-only snapshot cannot restore moved or purged media.

## 4. Validation & Error Matrix

| Condition | Result |
| --- | --- |
| No session / viewer / foreign write Origin | 401 / 403 / 403 |
| Invalid ID, page or settings body/range | 400; no mutation |
| Missing item or entry | 404 |
| Stale settings revision, busy scan/mutation, protected/changed source | 409 with Chinese explanation |
| Restore target exists, expired/purging entry, unregistered original library | 409; preserve existing content and record |
| Invalid settings storage / unexpected SQL or filesystem failure | Safe500; internal Chinese log |
| Clear without explicit true confirmation | 400 |
| One clear entry fails | Count in `failed`, retain record; other entries may succeed |
| Startup migration collision or future head | Refuse without adopting unknown objects |

## 5. Good / Base / Bad Cases

- Good: save14 days on the settings page, delete an indexed TXT, observe an expiry14 days later, restore the same item ID and personal state.
- Base: default30, then save1 or3650; restart preserves the saved value; earlier entries retain their expiry.
- Bad: replace an image inside a recycled comic, add an unknown file, disconnect its parent, introduce a restore conflict, or access unpublished engine content. Preserve the changed/unknown content and report failure.

## 6. Tests Required

- `scripts/verify_recycle.py --binary <artifact> [--browser <Chromium-executable>]` uses a fresh `.runtime/verify` root and actual isolated service: settings boundaries/CAS/origin/viewer admission, exact moved bytes, hidden reads/scans/stats, personal-state restoration, conflict, failed clear/retry, comic restore, restart expiry and snapshot.
- Browser coverage: actual save/reload/CAS, invalid inputs/read failure, empty/nonempty states, delete confirmation/Escape/focus, restore conflict/retry, clear cancellation/partial failure/retry, viewer navigation;375/768/1024/1440 and both themes. Launch the browser through the project environment.
- Temporary Go behavior tests must cover identities, page manifest replacement/addition, partial-purge retry, overlap/managed roots/links, persisted interruption states and schema/snapshot/offline compatibility. Execute and remove the newly generated test sources per AGENTS.md.
- Managed regression additionally covers single/multiple collection and download files, flat comic directories, recycle/restore/purge/restart, retained siblings, ready publication and explicit same-name reinsertion denial; unlisted/unpublished indexed fixtures remain409 without moving source bytes. Archived BT fixtures do not prove active real-engine recheck behavior.
- Run core media regression with real FFmpeg and5GiB sparse Range, backup storage and multiuser/offline migration verifiers, Go format/test/vet/build and frontend typecheck/build. Record executed results and target limitations in task summary and `docs/verification.md`.

## 7. Wrong vs Correct

Wrong: re-enumerate a comic at purge time and delete whatever images currently exist. Correct: compare every current file with the immutable stored manifest, reject new or changed objects, and allow absent original pages only after `purging` was persisted.

Wrong: save retention through an environment variable or silently recalculate old expiries. Correct: administrator frontend → strict revisioned API → SQLite; new deletions sample the setting once, and existing expiry timestamps remain stable.

Wrong: call a missing recycle token successful after storage disappears. Correct: verify parent/bin identities and the persisted operation state before considering a missing payload proof of completion.

Wrong: merely remove the managed-root rejection or temporarily exempt active recycle entries from publication checks. Correct: record exact durable per-file removal, preserve sibling validation, revoke facts only on restoration, and retain facts after purge.

## Scenario: Scoped collection write access for recycling

### 1. Scope / Trigger

- Trigger: a Compose deployment must recycle published collection media while keeping worker staging and private state unavailable for application writes.

### 2. Signatures

- `COLLECTION_ACCESS_MODE=ro|rw` controls only the `/collection/complete` mount in `compose.collection.yaml` and `deploy/compose.instabox.yaml`.
- The parent `/collection` mount is always read-only; the writable submount uses the same volume/path so the recycle directory remains on the source media volume.
- OCI machine overlays may replace that target with an absolute bind source. Their final complete-subtree entry must also use `${COLLECTION_ACCESS_MODE:-ro}`; otherwise an earlier variable-based mount is silently overridden by a later hardcoded `:ro`.

### 3. Contracts

- Default both the parent state mount and complete subtree to read-only.
- When `COLLECTION_ACCESS_MODE=rw`, mount `/collection/complete` writable while preserving `/collection` read-only. Instabox uses host source `/data/home/software/nas/collection/data/complete` and target `/collection/complete`.
- The application runtime account must have host permission to create and rename entries in each published media parent; a Docker RW flag alone does not grant host filesystem permission.
- Published/unpublished path gates remain authoritative. The mount change does not authorize worker staging, private state or arbitrary engine data.
- Preserve the actual source `collection/data/complete` when changing an OCI bind mount; do not remove the machine submount and accidentally expose the named volume's root at `/collection/complete`. Keep the base read-only default and explicitly enable only the requested deployment in its private environment file.
- A log category `read-only file system` together with a real RO bind and correct UID/GID identifies a mount-mode problem. Fix the final effective overlay and recreate the owning application, rather than recursively changing host ownership or permissions. Docker RW and host UID/ACL checks remain separate acceptance points.

### 4. Validation & Error Matrix

| Condition | Result |
| --- | --- |
| `COLLECTION_ACCESS_MODE` omitted or `ro` | Both `/collection` and `/collection/complete` are read-only; move fails safely |
| `COLLECTION_ACCESS_MODE=rw`, host ownership permits UID/GID | Parent stays read-only; complete subtree is writable and same-volume recycling can proceed |
| RW submount but host ACL/ownership denies the runtime UID/GID | Probe/move fails; preserve source and report storage failure |
| Environment says `rw` but a later machine overlay hardcodes `ro` | Effective mount remains RO; repair the final target entry and verify rendered/actual configuration |
| Caller selects staging or unpublished content | Publication/path gate rejects it regardless of mount mode |

### 5. Good / Base / Bad Cases

- Good: inspect actual mounts, confirm `/collection` is RO and `/collection/complete` is RW, then perform a create/remove probe as the application UID.
- Base: omitted access mode leaves both mounts RO.
- Bad: make the entire `/collection` root RW, or treat a rendered Compose setting as proof that host ACLs allow writes.

### 6. Tests Required

- Render both base and Instabox Compose configurations with the mode omitted and with `COLLECTION_ACCESS_MODE=rw`; assert exact targets and `read_only` values.
- On an isolated or authorized target container, assert the parent mount rejects a write, the complete subtree permits a temporary create/delete probe, and every unrelated mount retains its mode.
- When diagnosing comic/video failures, derive actual media parent directories privately from the current database and inspect their runtime UID/GID/mode plus the most-specific effective mount. Use only task-owned uniquely named hidden probe directories for file/directory rename/restore tests; non-media extensions avoid accidental indexing. Clean up exact owned members without recursive deletion, leave real media and the real recycle directory untouched, and record this as filesystem acceptance rather than a real user's authenticated recycle action.
- Verify service health after recreation. Do not move real user media as a permission probe.

### 7. Wrong vs Correct

Wrong: set `COLLECTION_ACCESS_MODE=rw` on the entire `/collection` mount, granting the application write access to worker staging and private state. Correct: keep `/collection` read-only and overlay a controlled writable mount only at `/collection/complete`.

Wrong: set an environment variable but ignore a later host overlay's hardcoded read-only target, or chmod recursively after observing EROFS. Correct: compare the final effective Compose and live Docker mounts, preserve the correct host complete source, and change only the explicit complete-subtree mode plus its deployment setting. Current OCI evidence is recorded under `.trellis/tasks/archive/2026-12/12-19-oci-recycle-write/`; historical Instabox evidence is under `.trellis/tasks/archive/2026-12/12-11-recycle-write-fix/`.
