# Research: Family identity, sessions and schema compatibility

- Query: Smallest safe multiuser / readonly / library-grant identity extension, including migration and maintenance compatibility.
- Scope: Internal repository research; no external dependency or identity-provider selection.
- Date: 2026-11-30

## Findings

### Existing patterns and source map

| File | Existing pattern and implication |
| --- | --- |
| `internal/app/store.go:17,196` | Head is 6; historical V1 users has `CHECK(id=1)`. Merely adding a role column does **not** permit another user. Preserve frozen V1–V6; add V7. |
| `internal/app/account_store.go:43,81,317,336` | Sensitive operations reread account/session in short transactions; login writes a session only if password hash and credential revision still match. Extend these patterns rather than bypassing them. |
| `internal/app/auth.go:51,61,104,233` | Status/setup/login/session lookup; setup explicitly inserts ID 1. Add role/disabled data to login and session reads and explicit admin to first setup. |
| `internal/app/models.go:4` | Public User currently only id/username; role belongs here, secrets do not. |
| `internal/app/server.go:241,338` | A single authentication wrapper currently accepts every logged-in user for management routes. It needs a separate admin authorization boundary. Account lifecycle routes use their own cookie reader. |
| `internal/app/items.go:16,46,166,185,222` | User-specific state already joins/writes by authenticated `user_id`; it is structurally ready for isolation, but item lookup lacks library ACL. |
| `internal/app/account_offline_store.go:50,96,131,207,261` | Explicit schema support `{5,6}`; exact account-column probe; unique-ID1-only account check; CAS reset with schema-cookie and user-version barrier. Every assumption needs explicit V7 review. |
| `internal/app/account_maintenance.go:78,94` | CLI outcome currently logs user_id 1 and does not accept a target username. Preserve accurate identity if recovery semantics change. |
| `internal/app/backup_verify.go:149,165,194` | Snapshot checks exactly current head, core column probes, 16 core-table count; add new fields/grant table and change count together. |
| `scripts/verify_backup_store.py` | Existing real startup verifier hardcodes head6 and future7; update current-head expectations/future8 while retaining genuine frozen V5 fixture. |
| `scripts/verify_account_offline.py:608` | Several adversarial cases assume single-account users and future7. V7 fixtures must preserve deliberate legacy tests instead of blindly replacing every `6`/`7`. |

### Recommended V7 storage

`users` retains old id/username/password_hash/auth_revision values exactly; add `role TEXT NOT NULL CHECK(role IN ('admin','viewer'))` and `disabled INTEGER NOT NULL DEFAULT 0 CHECK(disabled IN (0,1))`. Migration gives the historical ID1 account admin, enabled. New users require an explicit role; viewer is the safe application default.

`library_grants(user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, library_id INTEGER NOT NULL REFERENCES libraries(id) ON DELETE CASCADE, PRIMARY KEY(user_id,library_id))` represents explicit grants. Empty grant set means no media for a viewer. Admin access is implicit, not replicated per library; newly added libraries are not automatically granted to viewers. This name follows the parent coordinator's frozen cross-layer contract.

**Migration hazard:** SQLite cannot remove `CHECK(id=1)` with ALTER COLUMN. Use a dedicated single `sql.Conn`, turn foreign_keys OFF **before** opening the migration transaction, build `users_new`, copy historical rows with admin/disabled0, drop old `users`, rename `users_new` to `users`, add grant table, then run `PRAGMA foreign_key_check` and set user_version7 in that transaction. Do not rename old `users` first: SQLite can retarget child FK definitions to the temporary name. Reenable and verify foreign_keys after success/failure before returning the connection. Holding the existing instance lease and single connection prevents application requests racing this startup-only sequence. A failing copy/collision/FK check must roll back every V7 mutation and preserve rows and head6. Never disable FK globally or after BEGIN (the latter is ineffective).

### Recommended HTTP surface

- `GET /api/users` — bounded list of public account administration DTOs `{id,username,role,disabled,libraryIds,revision}`; no hashes/cookies/raw session metadata. Revision is an opaque concurrency token, not an authorization credential.
- `POST /api/users` — `{username,password,role,libraryIds}`; reuse existing username and `validNewPassword` policy; hash outside write transaction.
- `PATCH /api/users/{id}` — full replacement `{username,role,disabled,libraryIds,revision}` with server validation and expected-revision CAS. Despite PATCH method, fields are all required under the frozen coordination contract.
- `POST /api/users/{id}/password` — `{newPassword,revision}` for administrator reset; clear target sessions after changing hash/revision. No plaintext output or logging.
- Existing `/api/account/password` and `/api/account/sessions...` remain personal and available to viewers, with existing current-password reauthentication and session scoping.

For all administrator writes, obtain the actual cookie actor, validate it again inside the same short transaction, and require current enabled admin role. Reuse `validateAccountMutation`/`validateAccountCommit`. Any target role/disabled/grant mutation can conservatively increment auth_revision and delete that user's sessions so already-open UI loses stale capabilities; unchanged payload may remain a no-op. Password reset similarly invalidates all target sessions. Re-read `disabled=0` in both `readAccountSession` and `saveAccountSession` so a bcrypt-completed stale login cannot revive a disabled account. Any admin demotion must increment revision, ensuring an already-validated admin transaction detects the change.

Last-enabled-admin protection belongs inside the mutation transaction, before demotion/disable: count enabled admins and reject reducing the last one. Protect all routes, including GET settings/jobs/download/collection/engine/browse/backup, because they expose global data/secrets/path structure. Merely hiding buttons is insufficient.

### Bootstrap administrator / offline recovery decision

The old offline command always targets ID1. There are two coherent choices; pick one explicitly before implementation:

1. **Minimal compatibility:** retain ID1 as an always-enabled admin that cannot be demoted/disabled by account management; V7 offline reads exactly ID1, verifies role/admin and disabled0, and ignores additional legitimate users. Other administrators can still exist. This adds a documented primary-administrator restriction.
2. **General last-admin semantics:** allow ID1 demotion once another admin exists, and extend offline recovery to select an explicit username or a deterministic existing administrator. Its DTO/preflight/CAS and logs must bind that selected identity; do not silently reset an arbitrary first row. This is more flexible but changes CLI contracts and tests.

Do not simply remove the unique-account preflight and keep an unordered `SELECT ... LIMIT 2`: it both rejects all legitimate multiuser databases and risks targeting the wrong account if loosened carelessly. Retain strict historical behavior for schema5/6. V7 account-column probes must include role/disabled and preserve rejection of unknown triggers and dangerous cascade references. Explicit support becomes `{5,6,7}` only after new regression coverage; version drift remains forbidden even within the supported set.

### Authorization race and data boundaries

- SQL item/list/stat queries should derive access from the **current DB** user role/disabled and grant existence. A role value cached in an HTTP session snapshot alone is insufficient for revocation during concurrent requests.
- Deny direct resource lookup as 404 to avoid confirming unauthorized item existence; global forbidden administration should be 403. Continue cookie authentication first (401).
- Once a media HTTP stream has passed authorization and begun serving, a later grant revocation cannot revoke bytes already sent. Document request-admission semantics; the next request/Range must recheck. Do not promise live stream cancellation unless explicitly implemented.
- Public library/media DTOs for viewers should omit canonical root/absolute paths and global job configuration; admin retains existing shape where needed.
- `user_items` and `progress` already carry `(user_id,item_id)` keys and need no backfill/copy. Never clone administrator personal states to new accounts.

## Related Specs

- `.trellis/spec/backend/runtime-contract.md` — runtime migrations, same-origin protection, SQLite single connection, schema history and user-state preservation.
- `.trellis/spec/backend/account-contract.md` — login CAS, exact session time, own-account operations, rate limits and offline reset proof obligations.
- `.trellis/spec/backend/backup-storage-contract.md` — current-head snapshot probes and deliberately explicit offline support.
- `.trellis/spec/backend/backup-contract.md` — read-only snapshot checks must not migrate candidates.
- `.trellis/spec/frontend/app-contract.md` — session cleanup and account-security form behavior.

## Validation to Require

Genuine frozen schema6 upgrade preserving all existing child rows and old Cookie; repeated startup; migration collision rollback and foreign_keys remains enabled; fresh setup single admin race; create two viewers and an admin; zero-grant behavior; separate state; direct IDs and all derivative endpoints; management GET and writes refused; role/grant/disable/password reset old-cookie and stale-login invalidation; last-admin guard; V7 snapshot grant-table/column probe; V7 offline reset preserving every other user's credentials/sessions/personal state and all non-account tables; legacy offline schema5/6 and future8 refusal; no generated temporary test sources left after verification.

## External References

No third-party libraries or external identity service required. This research relies on the project's existing executable SQL/session conventions and locally inspected source; no web claims are needed.

## Caveats / Not Found

- Findings are static source inspection, not new runtime acceptance evidence.
- CodeGraph located identity entry points; source inspection supplied exact schema/probe constraints. Empty graph results were not treated as feature absence.
- Parent and other agents share the workspace; source line positions may move during implementation. Paths plus method names identify stable targets.
