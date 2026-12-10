# Research: Same-type personal media albums

- Query: Add persistent personal comic/video/image albums with CRUD, member add/remove and existing playback/readers.
- Scope: internal repository research; no dependency or external-service selection.
- Date: 2026-12-09

## Findings

### Existing architecture and files

| File | Responsibility / implementation relevance |
| --- | --- |
| `internal/app/store.go:17` | Current schema head is 9; additive migration dispatch is near line 191. Bump to 10 and append migration without changing frozen V1–V9. |
| `internal/app/recycle_schema.go:11` | Short transaction migration pattern; `checkRecycleSchemaStructure` at line 53 is reusable design for exact STRICT/nonhidden columns. |
| `internal/app/backup_verify.go:166` | Snapshot LIMIT0 column probes; required real-core-table count is 23 at line 201, plus recycle structure check at line 210. New album tables must be included and checked. |
| `internal/app/account_offline_store.go:50` | Explicit support set 5–9, family schema branches at 140/227/257, recycle structure branch at 210. Head 10 requires explicit widened support, family handling and new-table checks; version equality CAS at 312 remains unchanged. |
| `internal/app/items.go:16` | `itemSelect`, `scanItem` and `Item` output already include personal state and cover URL. Use these for album members rather than another DTO/reader. |
| `internal/app/items.go:56` | `listItems` has type/library/search/favorite/progress filters and bound SQL sorting; page default 1, max 1,000,000; pageSize default 48, max 96. Add an owned-album membership predicate here for reusable member pagination. |
| `internal/app/sharing_access.go:23` | Exact route-template viewer allowlist. All new routes are admin-only until explicitly admitted; personal albums should be admitted for both roles. |
| `internal/app/sharing_access.go:36` | `libraryAccessCondition` binds current user and verifies live enabled/admin or grants. Only accepts fixed aliases `i.library_id` / `l.id`. |
| `internal/app/recycle.go:46` | `activeRecycleItem` excludes media currently moving/ready/restoring/purging. Album counts, preview cover, member lists, and writes must use this same filter. |
| `internal/app/server.go:343` | `auth` checks actual Cookie, bound identity header, then matched-template role admission. Register album routes through this existing layer and same-origin/body-limit security wrapper. |
| `internal/app/family.go:63` | `decodeFamilyJSON` rejects missing/null/duplicate/unknown keys, useful for exact create/update/member payloads. |
| `web/src/types.ts:2` | Keep five-value `ContentType`; introduce `AlbumType = video/image/comic` and album DTOs separately. `ViewName` currently lacks albums. |
| `web/src/App.vue:39` | Primary/secondary nav and page descriptions; viewers currently retain only favorites from secondary nav at 110–114. An albums nav needs explicit viewer admission plus mobile More entry. |
| `web/src/App.vue:211` | Existing content read cancels superseded fetches with `AbortController`; album members can reuse `/items?albumId=...` and `ItemPage`. |
| `web/src/App.vue:307` | `openDetails` supplies existing detail modal. Add album picker inline within it to avoid nested native dialogs. |
| `web/src/App.vue:411` | `startReading` rereads authorized item, closes detail and opens existing `ReaderDialog`; reuse for member opens. `imageItems` at 108 currently uses App item list, so image-album navigation needs passing the album page image context. |
| `web/src/App.vue:504` | `expireSession` clears all account-owned state; album state must clear or unmount here. Existing reader account key is at 697. |
| `web/src/components/MediaCard.vue` | Standard cover fallback, type badge, missing hint, progress and favorite UI. Reuse for album members; optional parent wrapper can supply member removal. |
| `web/src/api.ts:20` / `web/src/session.ts:10` | API uses account binding and generation checks before response/error delivery; component should still abort superseded/unmounted reads and guard same-session late responses by local request generation. |

### Minimal storage and API approach

1. Prefer two STRICT additive tables, named `media_albums` and `media_album_items` to distinguish manual albums from existing `collection_*` source acquisition and JMComic `albumId`. Album fields: ID, user_id cascading to users, name, type checked to video/image/comic, revision, created_at/updated_at. Membership has album/item cascading FKs, composite key, added_at. Index membership item_id for item cascade/read lookup.
2. User owns every album. Use authenticated user ID only; guessed foreign album ID should return the same 404 as nonexistent. Album type is immutable after creation so membership type stays consistent. One item can belong to multiple same-type albums.
3. Reuse list query through optional `albumId` and an `EXISTS` subquery containing both album owner and member relation. Count and data must share the same predicate. An empty but owned album is an empty valid page; foreign/nonexistent album should be checked to 404 rather than exposing whether it exists via count.
4. Proposed routes: `GET/POST /api/albums`, `PATCH/DELETE /api/albums/{id}`, `PUT/DELETE /api/albums/{id}/items/{itemId}` and optional `GET /api/items/{id}/albums` for inline picker membership. Use idempotent PUT for adding exactly one item; remove should be repeatable. Batch can be a bounded transactional extension if UI requires multiselect.
5. Revision-based rename prevents lost updates; explicit delete confirmation affects only metadata and cascading membership, never items or filesystem. No mutation in GET/open lifecycle.
6. Member add must enforce owner, live item ACL, recycle exclusion and same type inside SQL or a short transaction, matching personal-state upserts in `items.go:183/221/247`. Preliminary `requestItem` alone is insufficient under revocation. A duplicate add must not become a 500 or duplicate relation.
7. Visible item count and cover selection require current item ACL and recycle filtering. Persist relations while an item is in recycle; restoration can show it again. Permanent purge/library removal cascades members; album itself stays. Avoid nested queries while `sql.Rows` is open because database has exactly one connection (`store.go:35`).
8. UI can add an independent `MediaAlbums.vue` view using existing semantic CSS, type tabs, create/edit/delete and a single native dialog for add-media search/pagination. Detail inline picker offers add/remove plus create. Emit existing Item objects to App and preserve the member page for image navigation. Keep mobile five-entry bottom nav; albums goes in More.

### Relevant specifications

- `.trellis/spec/backend/runtime-contract.md`: typed Go, Chinese comments/logs, JSON arrays and SQLite lifecycle.
- `.trellis/spec/backend/family-sharing-contract.md`: live grants, route admission, personal-state atomicity, browser account binding.
- `.trellis/spec/backend/recycle-contract.md`: hide recycled content everywhere; preserve personal state until permanent purge.
- `.trellis/spec/backend/backup-contract.md` / `backup-storage-contract.md`: current-head snapshot exact checks, frozen historic DDL and explicit offline version support.
- `.trellis/spec/frontend/app-contract.md`: one native modal, original readers, responsive widths/themes, abort/stale-response semantics.

### Verification touch points

- `scripts/verify.py:279` hardcodes current head 9 in backup assertion; update to 10. `scripts/verify_backup.py`, `verify_backup_store.py`, `verify_family.py`, `verify_automation.py`, `verify_recycle.py`, `verify_account_offline.py` also hold head/future-version fixtures or current snapshots; search exact current/future assertions before modifying. Historic fixtures must retain their true original versions.
- Reusable verifier should cover all three types, foreign-owner and viewer-grant isolation, type mismatch, duplicate add, remove/delete media preservation, recycle hiding/restoration, restart persistence, migration from genuine schema9, backup including new tables and offline reset preserving album rows.
- Browser checks should use real endpoints for create/rename/add/remove/delete, item detail picker, image navigation, empty/error states, keyboard/focus and four required widths/both themes.

## External references

- None required. Existing Go standard-library HTTP + SQLite and Vue 3/strict TypeScript suffice; dependency versions come from current repository manifests.

## Caveats / Not Found

- No existing manual media album data model or feature was found. Existing Collection naming means resource acquisition; JMComic upstream album IDs are unrelated.
- CodeGraph successfully located `listItems` and migration functions, but its index does not include all newer helper names. Direct `rg` and file reads were used to fill gaps and verify current line positions.
- All line references describe the research baseline and may shift during implementation. This document is design evidence, not acceptance evidence.
