# Comic series contract

## 1. Scope / Trigger

Applies to `comic_series_*.go`, JMComic task acceptance/import and historical publication verification, schemas13–14, comic browsing and the original reader's chapter navigation. Preserve original Item/file identity and per-account progress. Public series organization is independent of private media albums. Initial implementation evidence is in `.trellis/tasks/archive/2026-12/12-19-comic-series-plan/`.

## 2. Signatures

| GET API | Response |
| --- | --- |
| `/api/comic-entries?libraryId&q&sort&page&pageSize` | `{entries,total,page,pageSize}`; entries are `{kind:'item',item:Item}` or `{kind:'series',series:ComicSeriesSummary}` |
| `/api/comic-series/{id}?q&page&pageSize` | `{series,chapters:ComicChapter[],total,page,pageSize}` |
| `/api/comic-series/{id}/chapters/{chapterId}/versions?page&pageSize` | Original paginated `{items:Item[],total,page,pageSize}` |
| `/api/items/{id}/chapter` | `{chapter:ComicChapterContext|null,previousItemId:number|null,nextItemId:number|null}` |
| `/api/items/{id}/comic-series-targets?q&page&pageSize` | Admin-only `{current:{id,title}|null,series:[{id,title,chapterCount}],total,page,pageSize}` |

`PUT /api/items/{id}/comic-series` is an admin-only write. It requires exactly `{seriesId:number}` with a positive integer and returns `{series:{id,title}}`.

- `ComicSeriesSummary`: `id,libraryId,title,coverUrl,chapterCount,matchingChapterCount,updatedAt,resumeItemId:number|null,firstItemId,allRead,resumeUnavailable`.
- `ComicChapter`: `chapterId,chapterOrder,chapterTitle,pageCount,versionCount,preferredItemId,item:Item`. `ComicChapterContext`: `seriesId,seriesTitle,chapterId,chapterOrder,chapterTitle,pageCount`.
- Collection task detail can add optional `comicSeriesId` only when one actual readable series meets the two-chapter threshold.
- Schema13 adds STRICT `comic_series`, `comic_task_chapters`, `comic_chapter_items`. Update exact current snapshot probes and independently supported offline maintenance versions alongside startup migration; preserve historical schemas1–12.
- Schema14 rebuilds `comic_chapter_items` with nullable `task_id`, copies existing rows, and restores its indexes in a transaction. A null task reference requires `chapter_id='local-'||item_id`. Snapshots and offline maintenance probe the task column's nullability for the selected schema version.

## 3. Contracts

- Identity is `(library_id,provider='jmcomic',source_id,album_id)`, never display title, numeric directory name, batch ID or task ID. Source rename/disable must not split published media; source deletion must not cascade library metadata. Different libraries and source configurations remain separate.
- Freeze selected `chapter_id,album_id,chapter_order,relative_prefix,chapter_title,page_count,mapping_version` with accepted task insertion. Preserve old private request JSON/hash, request UUID, preview identity and download fingerprint semantics. A request replay cannot rewrite its accepted mapping.
- The current fixed worker uses the original full catalogue ordinal for five-digit chapter directories even with partial selection. Task `itemIds` is not ordered. Match exact task root/prefix and published page coverage to stable indexed directory Items; never derive chapterId from an array index.
- Historical mapping can use the locally persisted frozen preview tied to the original private reference and source, even after preview TTL. Reconstruct the original compatible `jmcomicIdentity` serialization and compare it with `private.Identity`, including normalized selected-chapter order; matching references and page totals alone are insufficient. Missing/ambiguous facts skip with safe Chinese diagnostics and leave ordinary comics readable. Do not refetch the current upstream catalogue to interpret old directories. Close bounded query cursors before nested DB work on the single connection.
- Same chapter may have several original Item versions. Count distinct chapter IDs; prefer the current account's most recently read visible version, otherwise earliest indexed version with deterministic ID ordering. Do not merge personal state. Original Item.title retains the accepted work title; chapter names are separate metadata with ordinal fallback.
- Manual membership uses a live administrator session, readable original item, same-library target with at least one readable chapter, and unchanged indexed file version. Count pages with the existing archive or directory index. A same-target retry is idempotent; another existing assignment is a conflict. Append after source chapters, retaining manual relative order when a subsequent source chapter moves the manual range forward. Use original item and page endpoints for manual chapters.
- Existing chapter order survives conflicting later snapshots. A newly inserted chapter whose relative position is uncertain remains an ordinary Item rather than silently reordering the work.
- All comic projections first apply current library ACL, active recycle exclusion, comic/nonmissing status and exact publication facts. Directory comics require direct-page aggregate size/mtime validation; a video single-file predicate is insufficient. Original image/cover/source endpoints retain physical path, mount, symlink and file-version gates.
- At least two different readable chapters produce one series entry; one produces a single chapter representative; zero produces no entry. Unassociated ordinary comics remain ordinary Items. Aggregate before search/count/LIMIT/OFFSET. Search matching one visible chapter/tag must not split a work; report matchingChapterCount separately. Counts, covers, versions and navigation share eligibility.
- Default48/max96 pagination is bounded for entries, chapters and versions. Recent/title/progress orders have stable ID tie breaks; progress is account-specific and excludes entries without progress. Latest visible import time orders a series; global Item statistics retain their original meaning.
- Chapter navigation finds a different chapter across the full series, independent of current directory page or search; first/last do not wrap. Reauthorize target Items before use.
- Chapter-version reads scope the visibility projection to the requested chapter before expanding manifests. Use one read-only snapshot for its total, page order and `readPageItemsByID` call. Return404 when no version is visible and an empty item array with the full total for an out-of-range page.
- `comicNeighbors` takes bounded nearby candidates in both directions through the series order index and evaluates their persisted visibility in one SQL projection per batch. Preserve the per-account version preference and continue independently through unavailable versions on either side. Close rows before physical opens. Each open uses the same request-local publication gate and still enforces the current filesystem and library root boundaries.
- Reader chapter changes snapshot and save old progress, stop old image/observer callbacks and abort stale work before handing off. Save failure retains the current chapter and offers retry. Preserve chapter-local zero-based pages, continuous groups and the shared single-image request queue.
- The footer and direction-aware left/right keys first turn within the current chapter. A further turn at an available chapter boundary uses the existing neighbor and original Item endpoints, then opens the next chapter's first page or the previous chapter's last page or spread. This handoff uses the destination's actual page list and carries the applied reading mode, direction and group size. Manual chapter buttons and directory selections use the destination's saved progress. Reaching an edge by scrolling, loading images or holding a repeated arrow key leaves the current chapter open.
- Keep the comic display start independent of its zero-based progress when a page group contains the landing page. Going back into the last double-page spread displays both pages when present and records the actual last page. Turning forward out of a double-page chapter saves its last visible page, including even-count chapters.
- Continue uses current-account original progress; a no-longer-visible recent chapter falls back with a message. Completed works offer rereading the first chapter from zero without resetting other chapter progress. Aggregate completion uses the last zero-based page, not an approximate UI percentage.
- New requests are aborted/generation-bound on account or navigation changes. Only the comic category uses the mixed projection; home, favorites and private albums keep original Items. Series cards must not execute whole-work favorite/delete using their cover Item.
- `comicSeriesError(w http.ResponseWriter, r *http.Request, err error)` treats a read as ordinary cancellation only when the original request is canceled and every leaf of the wrapped/joined error is `context.Canceled`. Stop without response writes or ERROR; DEBUG is permitted. A live request's cancellation error, deadline, mixed cancellation/real failure or database fault keeps500 and diagnostics; missing rows keep404.
- Before expanding directory manifests, `sqlPathContains(path string, parent string) string` prefilters normalized Item directories equal to or below the task final path at a complete `/` boundary. Keep direct-image paths, task/root/library identity, ready/selected/current-manifest/removed flags, and exact per-task size sum and maximum mtime. Reuse Windows normalization from `videoSQLPath`.
- `readComicEntryPage` shares the authorized chapter projection across the mixed list's total, page and card summaries in one SQL statement. `readComicSeriesPage` starts from the requested series using `idx_comic_chapters_order`, checks publication for those original Items, and shares the projection across its summary, matching total and chapter page. Both retain their total on an empty page. `readPageItemsByID` hydrates only the selected originals after the first cursor closes in the same read-only transaction. Preserve SQL page order and bind user, filters, IDs and pagination parameters.
- `comicCollectionDirectoryCTEs` selects ready tasks whose final paths contain eligible candidate directories. Fetch each selected manifest by task ID and expand its JSONB page objects once per projection. Group direct image sizes and timestamps by task and normalized parent directory. Match each candidate to its current library, normalized managed root, owner path boundary, byte sum and maximum modification time. Materialize directory roots for each read and keep the batch predicate equivalent to `comicPublishedItemCondition`.
- Returning from a series restores the existing list page and scroll before starting a refresh. An open series refreshes its directory independently. Reuse account-generation and abort guards on both views.

## 4. Validation & Error Matrix

| Condition | Result |
| --- | --- |
| Missing or stale session |401 |
| Unknown/invisible series, chapter or original Item |404 without existence disclosure |
| Invalid IDs/search/sort/pagination |400, bounded work |
| Canceled request with only cancellation error leaves |Stop promptly; no error response write/ERROR |
| Mixed cancellation/actual failure or live-request deadline/read failure |Preserve server diagnostics and500 |
| Empty eligible result |Empty arrays with correct total; no empty series card |
| Missing frozen chapter mapping |Skip association/backfill; keep original Item and record safe reason |
| Ready revoked, recycled, missing or grant revoked |Remove from count, cover, directory and next/previous consistently |
| Same chapter downloaded in overlapping selections |One counted chapter, all original versions preserved |
| Viewer write / cross-library target / different existing assignment / unreadable original |403 / 404 / 409 / 422 respectively |
| Additional turn at a chapter boundary with no visible neighbor |Stay in the chapter and disable that footer action |
| Failed progress save during a chapter turn |Stay on the current page and restore the chapter action for retry |
| Migration object conflict or future schema |Rollback/refuse; preserve old data |

## 5. Good / Base / Bad Cases

- Good: acquire chapters2 and10 in separate accepted tasks, index both and show one work in order2/10. Recycle one, fall back to a single chapter, restore and show the work again.
- Base: a local CBZ or a one-chapter task retains original Item/read/progress behavior.
- Good: append a readable same-library local comic, then publish a new source chapter that takes the next catalogue ordinal. The local chapter remains readable after the source chapters.
- Bad: merge unrelated matching titles, count duplicate copies as two chapters, group only a frontend page, or let the series relation authorize unpublished images.

## 6. Tests Required

- Reusable `verify_comic_series.py`: real isolated application/worker with controlled upstream protocol, exact publication/import, distinct chapter aggregation, overlapping versions, source/library identity, search/sort/pagination, historical backfill, ready/recycle/missing/ACL and original progress.
- Browser verifier: actual service responses and decoded images, chapter/versions selection, continue/reread and saved API progress, first/last and cross-page navigation, stale/error responses,375/768/1024/1440 and both themes. Separate UI fault injection from acquisition evidence.
- Chapter-edge browser checks cover both directions, target saved progress, even and odd last spreads, RTL, configured continuous groups, the collapsed mobile toolbar and retry after a failed old-chapter save.
- Verify genuine previous-head migration, conflicts/future refusal, exact STRICT/nonhidden structure, current snapshot and offline reset preserving all three tables. Run original core/JMComic/family/recycle/private-album/upload/video-series regressions as appropriate against the final artifact.
- Verify manual join in actual detail, same-target idempotence, same-library authorization, original chapter pages and progress, viewer denial, and nonempty frozen schema13 migration preserving task references.
- Go format/vet/test/build and frontend production build. Remove newly generated temporary unit sources after meaningful execution; retain reusable integration harnesses. Local fixture evidence does not establish actual site or NAS behavior.
- Cancellation checks cover all four read handlers before query and while waiting for the real single SQLite connection, response writes, wrapped/joined cancellation, mixed failure, live-request error/deadline, missing404 and healthy200. Compare the original and aggregate publication predicates on the same database snapshot and compare full lists for filters, sort, progress, ACL and pagination. Exercise ready, recycle and missing states separately. Use the same database, configuration and resource limits when reporting before/after timing and identify fixture provenance. Deployment evidence requires the target's actual configuration. Earlier evidence is in `.trellis/tasks/archive/2026-12/12-19-comic-series-cancel/`.

## 7. Wrong vs Correct

Wrong: infer `chapter_id` from `itemIds[1]`, use a live fetched directory for a historical download, or count every physical chapter copy.

Correct: persist the accepted full-catalogue mapping, bind exact published indexed directories, keep all original Items and count distinct chapter identities after visibility checks.

Wrong: increment only the startup schema constant and declare backup/offline support inherited.

Correct: add exact table probes and explicit maintenance version support with preservation and future-version regressions.

Wrong: invent a download task for a manual chapter. Correct: store `local-<itemId>` with a null task reference and leave the original item's media and personal state in place.

Wrong: treat every `errors.Is(err, context.Canceled)` as harmless, unfold all historical manifests per Item, or use zero-result timing with an extra overlapping root as a production baseline.

Correct: bind cancellation to the original request and all error leaves, prefilter owning tasks while retaining exact publication checks, batch page summaries and compare equal database/configuration/resource conditions with explicit result identities.

Wrong: parse a collection manifest for each indexed chapter, re-run the same visibility query for count, page and summaries, or defer restoring the list until a refresh completes.

Correct: group one manifest expansion by task and direct parent directory, reuse the authorized projection in a single read snapshot, and restore list navigation independently of detail and refresh requests.
