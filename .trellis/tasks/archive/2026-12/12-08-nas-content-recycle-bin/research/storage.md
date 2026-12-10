# Research: NAS content recycle storage

- Query: Which existing boundary and persistence contracts apply to physical removal, retention, restore, and purge?
- Scope: internal, with platform API references
- Date: 2026-12-08

## Findings

- `internal/app/media.go:13` reads from a canonical library root and uses `os.OpenRoot`; `internal/app/libraries.go:31,99,211` supplies root checks, browsing and index-only library deletion. Register/browse/read/scan must all deny bin paths. Check the reserved directory component for original and resolved paths; an OS-hidden name alone does not stop scans.
- `internal/app/jobs.go:239,264,286,401`: scan can enumerate a path before deletion and upsert it later, resetting missing state. Serialize the mutation against the final validated re-stat/upsert or against the whole scan and its missing sweep. A comic directory can be the media-library root (`relative_path='.'`) and multiple nested library roots can exist; never move the root or a directory containing an independent registered path. Reject overlap and same-filesystem aliases, or remove all affected indexes as an explicit product decision.
- `internal/app/collection_preview.go:53` recursively scans via the common download gate, and `internal/app/automation_import.go:224` reuses that preview. A reserved-name check in the shared gate prevents both from rediscovering quarantined payloads, while the canonical path check covers direct media/browse inputs.
- `internal/app/items.go:16,44,54,183,221,247,257`: a soft-delete marker in SQL requires exclusion in detail, list, personal-state writes, worker index lookup, and stats; `internal/app/libraries.go:149,173` counts directly, and `internal/app/{collection_import,download_import}.go` look up exact item coverage directly. A physically moved entry needs a durable pending state before committing visibility changes. If hard-deleting its row immediately, the v1 foreign keys in `internal/app/store.go:213–217` cascade preferences, progress, and jobs, so preserving that state requires explicit design.
- `internal/app/sharing_access.go:21` defaults to administrator for newly registered routes. Register destructive mutations via the existing auth and security wrapper; do not accept a client-supplied disk path.
- `internal/app/download_gate.go:237,270,331` already knows logical managed roots, Linux mount aliases, and directory-identity aliases. Allowing a published read does not grant authority to mutate it; avoid staging and worker-owned publications even through alias paths. `internal/app/collection_import.go:13,33` preserves historical completed roots after optional worker removal. `compose.yaml:17` mounts normal media read-only and download/collection overlays are read-only because of external ownership. Document an opt-in writable mount for ordinary media or deliberately revise the base deployment; retain protection for external roots. `internal/desktop/docker_compose.go:198` explicitly validates the managed desktop Docker profile as read-only.
- Keep payloads on the source filesystem so delete is a rename; use a reserved nonindexed root or protected per-entry storage on that filesystem. Moving to `DataDir` can cross volumes, copying large media and creating a crash/data-loss gap. A small durable intent handles a crash before/after rename; don’t silently drop a ticket on uncertain I/O. If old source is reused or restored, use true no-overwrite instead of a pre-stat followed by a replacing rename.
- `internal/app/backup_storage_linux.go:169` and `internal/app/backup_storage_windows.go:271` show the existing Linux and Windows no-replace primitives, currently within a single directory. Use independent open parent handles where the platform supports them. `internal/app/backup_permissions_windows.go:30` checks reparse points. Go's `os.Root` constrains path escapes but does not prohibit traversal of filesystem boundaries/bind mounts. Before recursively purging, reject nested mountpoints/reparse points and unexpected object types, with Linux mount information where needed. Isolate and validate the bin's private root and entry path; never purge an arbitrary recorded pathname without checking its exact reserved scope.
- `internal/app/store.go:49,184`, `internal/app/backup_verify.go:146` and `internal/app/account_offline_store.go:49,140,221,251` are current-head consumers. Adding schema 9 requires reviewing snapshots, explicit offline maintenance support, and startup/migration integration fixtures. Existing verifier assertions explicitly matching current head 8 cover account, automation, backup, collection, managed engines, family, JMComic, and UAV.

## API references

- Go `os.Root` in the project's Go 1.26 toolchain: root relative operations constrain path escapes, but a normal `Rename` is not a no-overwrite primitive and roots can traverse bind mounts.
- Linux `renameat2(2)`: `RENAME_NOREPLACE` returns an existing-target error and depends on filesystem support. No successful fallback to unconditional rename.
- Microsoft Win32 `MoveFileExW`: the existing implementation passes `MOVEFILE_WRITE_THROUGH` without `MOVEFILE_REPLACE_EXISTING` or `MOVEFILE_COPY_ALLOWED`. Same-volume move is intended.

## Related specs

- `.trellis/spec/backend/runtime-contract.md`: auth, single SQLite connection, lifecycle, idempotent scans.
- `.trellis/spec/backend/download-contract.md`: managed publication and alias checking.
- `.trellis/spec/backend/collection-contract.md`: worker owns staged/finished files; durable publishing intents are checked against actual path.
- `.trellis/spec/backend/backup-publish-contract.md`: no-overwrite platform behavior and uncertainty handling.
- `.trellis/spec/backend/automation-contract.md`: existing schema head 8 and explicit offline version support.

## Caveats / Not Found

- No existing general-purpose media recycle service or general recurring retention job was found. Use an application-lifecycle worker with a bounded batch and retry rather than tying expiry to a user opening the page.
- Linux, Windows, actual NAS mount permissions, mounted aliases, and restart before/after mutation are separate verification facts. A successful regular-file fixture does not prove behavior on a cross-mount or read-only path.
