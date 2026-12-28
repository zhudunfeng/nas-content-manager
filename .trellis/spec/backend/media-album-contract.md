# Personal media album contract

## 1. Scope / Trigger

Applies to `media_album_*.go`, `listItems` album filters, schema10, and the `MediaAlbums` / `ItemAlbumPicker` UI. Albums organize existing comic, video or image items for their owner. Resource acquisition remains the separate `collection_*` domain. Both admin and viewer accounts may manage their own albums.

## 2. Signatures

| Endpoint | Request / response |
| --- | --- |
| `GET /api/albums?type=<optional>&itemId=<optional>` | `{albums:MediaAlbum[]}` |
| `POST /api/albums` | `{name:string,type:'comic'|'video'|'image'}` →201 `{album:MediaAlbum}` |
| `PATCH /api/albums/{id}` | `{name:string,revision:number}` →200 `{album:MediaAlbum}` |
| `DELETE /api/albums/{id}` | No body →200 `{ok:true}` |
| `PUT /api/albums/{id}/items/{itemId}` | No body →200 `{ok:true}` |
| `DELETE /api/albums/{id}/items/{itemId}` | No body →200 `{ok:true}` |
| `GET /api/items?albumId=<id>` | Existing `ItemPage`, combined with original search/type/library/pagination filters |

- `mutateMediaAlbum(ctx context.Context, db *sql.DB, actor accountMutationActor, action string, albumID int64, itemID int64, name string, kind string, revision int64) (MediaAlbum,error)` revalidates the actual account/session in the write transaction.
- `schemaV10` adds STRICT `media_albums(id,user_id,name,type,revision,created_at,updated_at)` and `media_album_items(album_id,item_id,added_at)`. Owner/item references cascade; the member composite primary key makes PUT idempotent. Preserve frozen schemas1–9.
- `checkMediaAlbumSchemaStructure(ctx context.Context, reader recycleSchemaReader) error` requires ordinary STRICT tables and exact nonhidden declared field/type sets. Snapshots require current head16 and39 core tables; offline account reset explicitly supports5–14, checks album structure at10–14 and upload structure at11–14 without recovering any upload work. Schemas15–16 remain outside that maintenance support set.

## 3. Contracts

- `MediaAlbum` fields: `id:number`, `name:string`, `type:'comic'|'video'|'image'`, `revision:number`, `itemCount:number`, `coverUrl:string`, `containsItem:boolean`, `createdAt:string`, `updatedAt:string`. Times use UTC RFC3339Nano. Empty visible membership has count0 and empty cover URL. `containsItem` defaults false and requires an authorized `itemId` when queried.
- Trim Unicode whitespace; names contain1–80 Unicode code points and no controls. Type is immutable. Each account has at most200 albums across all three types. Names need not be unique. Rename requires a positive original revision below MaxInt64 and increments it; member changes update time without changing the name revision.
- Create/rename use strict family JSON decoding within64KiB: exact required keys/types, no unknown/missing/duplicate/null/trailing content. IDs are canonical positive int64 decimal strings without signs or leading zeros. No new environment/configuration parameter or dependency is introduced.
- Album ownership is always the authenticated account, including admins. Before member mutations, check live session, ownership, original media ACL, active recycle exclusion and matching type in the same short transaction. Never trust item IDs, public binding headers or a previous UI read as authorization.
- Counts, covers, `containsItem` and member pagination apply live library grants, active recycle and matching type. Revocation/recycling hides members without deleting relations; regrant/restore reveals retained relations. Permanent item removal cascades relations. Deleting an album only deletes its metadata/relations, preserving items, originals, favorites, tags and progress.
- Album summaries use correlated projections. For `GET /api/items?albumId=…`, use a direct owner/type lookup and drive both item count and page from the selected `media_album_items(album_id,item_id)` primary-key range in one read-only snapshot. Apply the original item filters and order to those members. Close and inspect cursor errors before later work on the single SQLite connection.
- `GET /api/albums` first selects the limited, ordered albums of the current account, then derives visible count, cover and `containsItem` for each album from the same membership predicate. Cover order remains `added_at DESC,item_id DESC`, including equal attachment timestamps. When refreshing an open album, its independently authorized member request can finish before the summary request. If the current summary confirms the album is gone, cancel the pending member request and clear that view. Test a delayed summary, a delayed member response after deletion, and a session change during refresh.
- Desktop sidebar and mobile More expose `我的合集` for both roles. Keep the five primary mobile destinations. Members use original details/readers/players; image previous/next uses the current album member page, not unrelated global results. No cross-page autoplay or manual ordering is promised.
- Cancel superseded/unmounted requests, bind every async result to the account generation, and clear account-derived state on session change. Unknown create/rename/delete outcomes require GET reconciliation before a new user decision; never automatically replay them. Detail creation followed by membership is two transactions: preserve a confirmed new album if joining fails and reconcile facts.
- Use a single native modal, explicit Chinese labels, safe delete cancel focus, Escape/focus restoration,44px controls, bounded member/candidate pagination, empty/error/retry states and both themes. An off-page member may still show an add action; server PUT remains idempotent.

## 4. Validation & Error Matrix

| Condition | Result |
| --- | --- |
| Anonymous / stale real session | 401 |
| Foreign write Origin / mismatched page account binding | Unified security rejection before mutation |
| Invalid name/type/ID/query/strict JSON, or cross-type member | 400 |
| Foreign or absent album, unauthorized/recycled/absent item | 404, including administrator guesses of another owner's album |
| Stale rename revision /200-album limit | 409 |
| Duplicate PUT / repeated removal of an authorized same-type item | 200; one/no relation respectively |
| Unexpected storage failure | Fixed Chinese500; internal Chinese business log |
| Schema9 conflicting object / future head13 | Refuse without adopting objects or advancing the head |

## 5. Good / Base / Bad Cases

- Good: add the same image to two personal image albums, revoke its library grant, then regrant. Both relations survive and are invisible while access is absent.
- Base: create an empty comic album, add an indexed comic, rename using the original revision and delete the album. The original comic and reading progress remain usable.
- Bad: use an administrator Cookie to mutate a viewer album, add a video to a comic album, or retry an uncertain POST automatically. Reject ownership/type violations and require read reconciliation.

## 6. Tests Required

- `scripts/verify_media_albums.py --binary <artifact>`: real PNG/comic/H264 scanning, all three CRUD/member paths, strict input, idempotence, multi-membership, pagination/search, both-role ownership, live ACL/recycle restore, exact original bytes, actual restart, genuine schema9 upgrade to current head, schema12 download and offline reset preserving unrelated rows.
- `scripts/verify_media_albums_browser.py --binary <artifact> --web-dir web/dist`: actual UI writes/details/readers, image context, rename/remove/delete cancellation and focus,375/768/1024/1440 and both themes, viewer More entry, script errors and failure reconciliation. Browser fixtures/interceptions must be labelled separately from real backend facts.
- Temporary Go checks: conflicting migration rollback, exact normal/hidden column rejection for both tables, name boundaries and concurrent199→200 capacity. Remove generated test sources after execution per AGENTS.md.
- Run current-head backup/store, family/offline, recycle and original core media regression with actual FFmpeg and5GiB sparse Range; Go vet/compilation/build and Vue strict typecheck/production build. Sparse files prove protocol offsets only. Local evidence does not establish Linux/NAS deployment acceptance.

Instabox deployment acceptance on2026-12-09 separately validated a real production schema9 snapshot in an isolated Docker container and then production head10, both STRICT album tables, no foreign-key violations and preserved accounts/sessions/personal state. See `.trellis/tasks/archive/2026-12/12-09-instabox-latest-deploy-1209/summary.md`. This deployment did not create production albums or repeat browser mutation acceptance; existing local behavior coverage and target rollout evidence remain separate.

## 7. Wrong vs Correct

```text
Wrong: store count/cover at join time and return it after library access is revoked.
Correct: retain the relation but project count/cover/members with live ACL and recycle filters.

Wrong: delete items when deleting an album, or reuse collection_sources for media grouping.
Correct: delete only media_albums and cascading media_album_items; keep original media domains.

Wrong: raise the shared schema constant and assume offline reset supports the new structure.
Correct: explicitly add10 to the maintenance set, probe both STRICT tables and verify unrelated rows survive.
```
