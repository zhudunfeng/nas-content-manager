# Family sharing contract

## 1. Scope / Trigger

Applies to family users, roles, library grants, media admission, per-user state, schema 7, and account-switch behavior. Extend the existing cookie/session and Go/SQLite/Vue architecture; no external identity provider or permission dependency is introduced.

## 2. Signatures

- `User`: `{id:number,username:string,role:'admin'|'viewer'}`.
- `ManagedUser`: User plus `{disabled:boolean,libraryIds:number[],revision:number}`. Revisions are optimistic concurrency tokens, never credentials.
- `GET /api/users` returns `{users:ManagedUser[]}`; `POST /api/users` accepts `{username,password,role,libraryIds}` and returns 201 `{user:ManagedUser}`.
- `PATCH /api/users/{id}` accepts all `{username,role,disabled,libraryIds,revision}` and returns `{user:ManagedUser}`.
- `POST /api/users/{id}/password` accepts `{newPassword,revision}` and returns `{user:ManagedUser}`.
- Schema 7 preserves `users.id/username/password_hash/auth_revision`, removes the historical `CHECK(id=1)`, adds `role/disabled`, and introduces `library_grants(user_id,library_id)` with a composite primary key and cascading user/library foreign keys.
- `memberRouteAllowed(pattern string) bool` checks exact matched HTTP route templates; `libraryAccessCondition(libraryColumn string) string` accepts only trusted fixed SQL column names and uses a bound user ID.
- `boundSessionMatches(w http.ResponseWriter, r *http.Request, user *User) bool` checks the optional `X-Qiku-User-ID` header against the actual Cookie identity, both in `auth` and the separate `accountActor` entry point.

## 3. Contracts

- Only administrators create/manage accounts; no registration or guest sharing. Admins have implicit access to all libraries, including future libraries. Viewers default to no grants and never inherit future libraries automatically.
- Viewers can list/search/read/play/download authorized media and update their own favorites, tags, progress and [personal albums](./media-album-contract.md). They cannot browse host directories or access global jobs, downloads, collection, engines, settings, backups or user administration. All new authenticated routes default to admin-only until explicitly allowed.
- All resource and derivative endpoints pass authorized `requestItem`; guessed or ungranted item IDs return the same 404. Lists, totals, continue-reading/favorite queries and type/size statistics apply SQL library authorization. Viewer library DTOs contain an empty `path`, never a host root.
- Personal-state writes select an authorized item within the same SQL statement as the upsert, using actual authenticated user IDs rather than client-supplied ownership. Revocation cannot slip between a preliminary item check and an unconditional write. Existing `(user_id,item_id)` rows stay with their owner; do not copy primary-admin state to members.
- Member content routes are granted explicitly by matched template. Own-account security routes retain actual-cookie authentication, current-password reauthentication and existing session scoping for every role. A member cannot revoke another account's session by guessing its public ID.
- Public account DTOs never contain password/session hashes, bearer tokens or private paths. Username, role, flags, complete grant arrays and revision are validated. Duplicate, missing, null, unknown or incorrectly typed fields fail. New/reset passwords use the existing shared ASCII/four-class policy; login retains legacy password compatibility.
- Sensitive management writes reread the actual actor session and enabled admin role within their short transaction. Bcrypt runs outside write transactions. Updates/reset use the supplied target revision; changes advance `auth_revision` and delete the target's sessions atomically. Do not automatically repeat uncertain mutations. The primary admin ID1 remains enabled/admin for deterministic offline recovery; other admins cannot remove the last enabled admin.
- `X-Qiku-User-ID` is an optional public account binding, never a credential. When present it must have exactly one canonical decimal value equal to the live authenticated user ID; empty, duplicate, combined, padded or mismatched values return401. Omitting it preserves older clients. Browser API helpers, EPUB fetch and progress keepalive capture the page-bound ID so shared Cookie replacement cannot silently change write ownership. Do not remove actual Cookie authentication or treat this header as user selection.
- Schema7 migration uses one dedicated connection. Turn foreign keys off before BEGIN, create/copy a replacement users table, drop the old users table, then rename the replacement to users. Never rename the old users table first: SQLite can retarget child foreign keys. Check all foreign keys before commit and restore/check FK enforcement on every exit. Preserve old hashes, IDs, revisions, sessions, personal state and unrelated tables. Historical schema definitions remain frozen.
- Runtime and snapshot head is16; snapshot probes include role/disabled, library_grants, automation, recycle, albums, uploads, AVI-output facts and scan scopes (39 required core tables, including video and comic series). Offline reset explicitly supports5–14: retain legacy unique-admin checks for5/6, select and validate primary enabled admin ID1 for7–14, and preserve other users, their sessions, albums and uploads. Require exact STRICT upload structure at11–14 without running upload reconciliation. Version drift during maintenance remains forbidden; schemas15–16 require a separate compatibility review.
- Private files, covers and comic pages use `Cache-Control: private, no-store`; browser caches must not bypass authentication after account switch/revocation. Already admitted streams may complete; the next request/Range rechecks access. Disabling an account is not revocation of bytes already downloaded.
- Frontend clears all account-derived state/dialogs/polling and invalidates old async generations on logout/expiry/login. Old read responses and 401s must not overwrite or log out a newer session. Old reader write queues stop on session invalidation; normal same-session close/pagehide retains final progress behavior. Device theme/reader display preferences remain device preferences, not shared business state.

## 4. Validation & Error Matrix

| Condition | Result |
| --- | --- |
| Missing/revoked/expired/disabled session | 401 |
| Invalid/duplicate/mismatched optional account-binding header | 401, no state/account mutation |
| Viewer requests admin route, including read-only management endpoints | 403 |
| Ungranted or nonexistent item/derivative/personal-state target | 404 |
| No library grants | Empty lists/zero statistics; no global data fallback |
| Stale target revision or protected-primary/last-admin mutation | 409; no partial grant or session mutation |
| Invalid username/password/role/flags/grants/shape | 400; no account write |
| Duplicate username | 409 |
| Target credential/grant/role/enablement update commits | Increment revision and revoke target sessions |
| Migration collision/FK failure | Roll back schema7; retain prior head and rows, restore FK enforcement |
| Unknown future head | Reject startup/maintenance; never downgrade |
| Late old browser response or progress queue | Discard/abort without modifying a new account |

## 5. Good / Base / Bad Cases

- Good: migrate a real frozen schema6 database, authenticate with its existing Cookie, and keep original favorites/tags/progress under ID1 only.
- Base: two viewers share one library, maintain independent state, and see only their own state in search/favorite/continue-reading queries; another library is absent even with known item IDs.
- Good: admin revokes grants or resets a member password; old Cookies immediately fail on subsequent requests, fresh login sees only the new grants.
- Bad: hide admin navigation but leave `/api/backup`, engine status or `/api/browse` available to viewers; a GET can disclose global configuration too.
- Bad: retain cacheable cover/page URLs across shared-browser accounts, or let an old reader queue dispatch under a new Cookie.

## 6. Tests Required

- Real isolated HTTP coverage for creation, full update, reset, null/missing/duplicate/invalid fields, revision conflicts, primary guard, two-viewer state isolation, zero grants, filtered totals/search/stats, direct media/derivative HEAD/Range denial and admin-route denial.
- Send A's binding header with B's actual Cookie to item/personal-state and all own-account routes. Require401 and unchanged B state/hash/revision/sessions; a matching B binding must succeed. Exercise real shared-browser storage notifications plus controlled late response/queue fixtures separately.
- Genuine schema6 migration and restart preservation; FK integrity/enforcement; rollback on collision; compatibility of current snapshots and offline primary reset with multiple users. Retain genuine older schema fixtures and do not relabel a current DB by changing `user_version`.
- Real browser management/create/edit/reset; readonly navigation and own security; shared account switch and delayed-response/progress boundaries; four widths (375/768/1024/1440), both themes, keyboard/modal handling and secret-free screenshots.
- Go formatting/vet/test/build and frontend typecheck/build; affected account/core/backup regressions. Remove only new temporary unit test sources; retain reusable integration verifiers. Record actual evidence and target NAS gaps in the task and `docs/verification.md`.

## 7. Wrong vs Correct

```go
// Wrong: a preliminary check may race revocation and ownership is not client authority.
db.Exec("INSERT INTO progress(user_id,item_id,...) VALUES(?,?,...)", input.UserID, item.ID)

// Correct: bind the authenticated user and select a currently granted item in the upsert.
db.Exec("INSERT INTO ... SELECT ?,i.id,... FROM items i WHERE i.id=? AND "+libraryAccessCondition("i.library_id"), user.ID, item.ID, user.ID)
```

Wrong: deriving permissions from a hidden button or cached role only. Correct: default-deny server route admission plus current-database library predicates and per-request session validation.
