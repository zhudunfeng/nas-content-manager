# Comic series contract

## 1. Scope / Trigger

Applies to `comic_series_*.go`, JMComic task acceptance/import and historical publication verification, schema13, comic browsing and the original reader's chapter navigation. Preserve original Item/file identity and per-account progress. Automatic public library organization is independent of private media albums. Implementation verification is recorded in `.trellis/tasks/archive/2026-12/12-19-comic-series-plan/`; target deployment requires separate evidence.

## 2. Signatures

| GET API | Response |
| --- | --- |
| `/api/comic-entries?libraryId&q&sort&page&pageSize` | `{entries,total,page,pageSize}`; entries are `{kind:'item',item:Item}` or `{kind:'series',series:ComicSeriesSummary}` |
| `/api/comic-series/{id}?q&page&pageSize` | `{series,chapters:ComicChapter[],total,page,pageSize}` |
| `/api/comic-series/{id}/chapters/{chapterId}/versions?page&pageSize` | Original paginated `{items:Item[],total,page,pageSize}` |
| `/api/items/{id}/chapter` | `{chapter:ComicChapterContext|null,previousItemId:number|null,nextItemId:number|null}` |

- `ComicSeriesSummary`: `id,libraryId,title,coverUrl,chapterCount,matchingChapterCount,updatedAt,resumeItemId:number|null,firstItemId,allRead,resumeUnavailable`.
- `ComicChapter`: `chapterId,chapterOrder,chapterTitle,pageCount,versionCount,preferredItemId,item:Item`. `ComicChapterContext`: `seriesId,seriesTitle,chapterId,chapterOrder,chapterTitle,pageCount`.
- Collection task detail can add optional `comicSeriesId` only when one actual readable series meets the two-chapter threshold.
- Schema13 adds STRICT `comic_series`, `comic_task_chapters`, `comic_chapter_items`. Update exact current snapshot probes and independently supported offline maintenance versions alongside startup migration; preserve historical schemas1–12.

## 3. Contracts

- Identity is `(library_id,provider='jmcomic',source_id,album_id)`, never display title, numeric directory name, batch ID or task ID. Source rename/disable must not split published media; source deletion must not cascade library metadata. Different libraries and source configurations remain separate.
- Freeze selected `chapter_id,album_id,chapter_order,relative_prefix,chapter_title,page_count,mapping_version` with accepted task insertion. Preserve old private request JSON/hash, request UUID, preview identity and download fingerprint semantics. A request replay cannot rewrite its accepted mapping.
- The current fixed worker uses the original full catalogue ordinal for five-digit chapter directories even with partial selection. Task `itemIds` is not ordered. Match exact task root/prefix and published page coverage to stable indexed directory Items; never derive chapterId from an array index.
- Historical mapping can use the locally persisted frozen preview tied to the original private reference and source, even after preview TTL. Reconstruct the original compatible `jmcomicIdentity` serialization and compare it with `private.Identity`, including normalized selected-chapter order; matching references and page totals alone are insufficient. Missing/ambiguous facts skip with safe Chinese diagnostics and leave ordinary comics readable. Do not refetch the current upstream catalogue to interpret old directories. Close bounded query cursors before nested DB work on the single connection.
- Same chapter may have several original Item versions. Count distinct chapter IDs; prefer the current account's most recently read visible version, otherwise earliest indexed version with deterministic ID ordering. Do not merge personal state. Original Item.title retains the accepted work title; chapter names are separate metadata with ordinal fallback.
- Existing chapter order survives conflicting later snapshots. A newly inserted chapter whose relative position is uncertain remains an ordinary Item rather than silently reordering the work.
- All comic projections first apply current library ACL, active recycle exclusion, comic/nonmissing status and exact publication facts. Directory comics require direct-page aggregate size/mtime validation; a video single-file predicate is insufficient. Original image/cover/source endpoints retain physical path, mount, symlink and file-version gates.
- At least two different readable chapters produce one series entry; one produces a single chapter representative; zero produces no entry. Unassociated ordinary comics remain ordinary Items. Aggregate before search/count/LIMIT/OFFSET. Search matching one visible chapter/tag must not split a work; report matchingChapterCount separately. Counts, covers, versions and navigation share eligibility.
- Default48/max96 pagination is bounded for entries, chapters and versions. Recent/title/progress orders have stable ID tie breaks; progress is account-specific and excludes entries without progress. Latest visible import time orders a series; global Item statistics retain their original meaning.
- Chapter navigation finds a different chapter across the full series, independent of current directory page or search; first/last do not wrap. Reauthorize target Items before use.
- Reader chapter changes snapshot and save old progress, stop old image/observer callbacks and abort stale work before handing off. Save failure retains the current chapter and offers retry. Preserve chapter-local zero-based pages, continuous groups and the shared single-image request queue. There is no implicit end-of-page chapter advance.
- Continue uses current-account original progress; a no-longer-visible recent chapter falls back with a message. Completed works offer rereading the first chapter from zero without resetting other chapter progress. Aggregate completion uses the last zero-based page, not an approximate UI percentage.
- New requests are aborted/generation-bound on account or navigation changes. Only the comic category uses the mixed projection; home, favorites and private albums keep original Items. Series cards must not execute whole-work favorite/delete using their cover Item.
- `comicSeriesError(w http.ResponseWriter, r *http.Request, err error)` treats a read as ordinary cancellation only when the original request is canceled and every leaf of the wrapped/joined error is `context.Canceled`. Stop without response writes or ERROR; DEBUG is permitted. A live request's cancellation error, deadline, mixed cancellation/real failure or database fault keeps500 and diagnostics; missing rows keep404.
- Before expanding directory manifests, `comicSQLTaskContainsItem(itemPath string, taskPath string) string` prefilters normalized Item directories equal to or below task final_path at a complete `/` boundary. Keep direct-image paths, task/root/library identity, ready/selected/current-manifest/removed flags, per-task size sum and maximum mtime equality. This is only a candidate filter; `a` cannot own `ab`. Reuse Windows normalization from `videoSQLPath`.
- `comicSeriesSummaries(ctx context.Context, userID int64, ids []int64, pattern string)` reads at most96 page IDs with bound parameters and the same select/scanner as the single method. Preserve page order through an ID map, fail missing entries consistently, close rows before further single-connection reads and keep eligibility live without cross-request caching.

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
| Migration object conflict or future schema |Rollback/refuse; preserve old data |

## 5. Good / Base / Bad Cases

- Good: acquire chapters2 and10 in separate accepted tasks, index both and show one work in order2/10. Recycle one, fall back to a single chapter, restore and show the work again.
- Base: a local CBZ or a one-chapter task retains original Item/read/progress behavior.
- Bad: merge unrelated matching titles, count duplicate copies as two chapters, group only a frontend page, or let the series relation authorize unpublished images.

## 6. Tests Required

- Reusable `verify_comic_series.py`: real isolated application/worker with controlled upstream protocol, exact publication/import, distinct chapter aggregation, overlapping versions, source/library identity, search/sort/pagination, historical backfill, ready/recycle/missing/ACL and original progress.
- Browser verifier: actual service responses and decoded images, chapter/versions selection, continue/reread and saved API progress, first/last and cross-page navigation, stale/error responses,375/768/1024/1440 and both themes. Separate UI fault injection from acquisition evidence.
- Verify genuine previous-head migration, conflicts/future refusal, exact STRICT/nonhidden structure, current snapshot and offline reset preserving all three tables. Run original core/JMComic/family/recycle/private-album/upload/video-series regressions as appropriate against the final artifact.
- Go format/vet/test/build and frontend production build. Remove newly generated temporary unit sources after meaningful execution; retain reusable integration harnesses. Local fixture evidence does not establish actual site or NAS behavior.
- Cancellation checks cover all four read handlers before query and while waiting for the real single SQLite connection, response writes, wrapped/joined cancellation, mixed failure, live-request error/deadline, missing404 and healthy200. Performance changes need old/new publication-predicate Item-set equality on the same read-only clone, optimized complete-response stability and actual-config/resource-controlled timings. Predicate-set equality alone is not an ACL/recycle/missing projection test. Keep exploratory roots separate. Evidence: `.trellis/tasks/archive/2026-12/12-19-comic-series-cancel/`.

## 7. Wrong vs Correct

Wrong: infer `chapter_id` from `itemIds[1]`, use a live fetched directory for a historical download, or count every physical chapter copy.

Correct: persist the accepted full-catalogue mapping, bind exact published indexed directories, keep all original Items and count distinct chapter identities after visibility checks.

Wrong: increment only the startup schema constant and declare backup/offline support inherited.

Correct: add exact table probes and explicit maintenance version support with preservation and future-version regressions.

Wrong: treat every `errors.Is(err, context.Canceled)` as harmless, unfold all historical manifests per Item, or use zero-result timing with an extra overlapping root as a production baseline.

Correct: bind cancellation to the original request and all error leaves, prefilter owning tasks while retaining exact publication checks, batch page summaries and compare equal database/configuration/resource conditions with explicit result identities.
