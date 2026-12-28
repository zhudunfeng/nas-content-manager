# Video series contract

## 1. Scope / Trigger

Applies to `video_series_*.go`, shared `indexItem` integration, acquisition metadata, schema12, item DTO projections, and the series browser/editor/reader UI. Reuse the existing `video` type, item identity, publication gates and source-byte endpoints. Public library metadata is independent of private media albums.

## 2. Signatures

| API | Exact contract |
| --- | --- |
| `GET /api/video-series?libraryId&q&page&pageSize` | `{series:VideoSeries[],total,page,pageSize}` |
| `GET /api/video-series/{id}?seasonNumber&q&page&pageSize` | `{series,seasons:[{seasonNumber,episodeCount}],items:Item[],total,page,pageSize}` |
| `PATCH /api/video-series/{id}` | `{title,revision}` → `{series}` |
| `GET /api/items/{id}/episode` | `{episode:VideoEpisode|null,previousItemId:number|null,nextItemId:number|null}` |
| `PUT /api/items/{id}/episode` | `{seriesTitle,seasonNumber,episodeNumber,episodeTitle}` → `{item}` |
| `DELETE /api/items/{id}/episode` | No body → `{item}`; durable manual exclusion |

- `Item.episode` is null or `{seriesId,seriesTitle,seasonNumber,episodeNumber,episodeTitle,metadataSource:'auto'|'manual'}`. `VideoSeries` contains `id,libraryId,title,revision,episodeCount,seasonCount,coverUrl,updatedAt`.
- `Download.series` is null or `{title,seasonNumber}`. All three `POST /api/downloads` sources accept optional series for video only; multipart encodes the object in its same-named scalar field. Omission preserves old clients.
- Schema12 adds STRICT `video_series(id,library_id,title,normalized_title,revision,created_at,updated_at)`, `video_episodes(item_id,series_id,season_number,episode_number,episode_title,metadata_source)` and `video_download_series(download_id,title,season_number)`. `series_id=NULL` with manual source is a persisted exclusion. Preserve historical schemas1–11.

## 3. Contracts

- Same-library normalized titles identify one series; different libraries never merge. Preserve multiple file versions at one season/episode; avoid a unique coordinate constraint that would drop valid media or fail an entire scan. Permanent item/library deletion cascades metadata, while recycle/restore retains relations.
- Series title1–160 and episode title0–240 Unicode characters, trimmed and free of controls. Season0–999, episode1–9999. Metadata JSON remains strict64KiB, including duplicate/missing/null/unknown/type rejection. Pagination defaults48 and caps96; large series must not be silently truncated into an apparent complete list.
- Shared scanner identification occurs after stable item upsert and before import coverage is declared. Explicit download title/season override parsed values; manual correction/exclusion override all automatic metadata. Parse only unambiguous single-episode markers or clear season-directory context; do not use file index, date, resolution or unrelated numeric product IDs as episode numbers. Source-title fallback must not conceal ambiguous filename markers.
- Startup backfill processes bounded batches of already indexed video metadata. Never read complete media files, hold a cursor while issuing nested queries on the single connection, or perform filesystem scanning inside schema migration. Manual relations and series renames survive later scans/backfill.
- Download bindings are stored atomically with accepted task creation and compared on same-request retries. Cover JSON magnet, multipart torrent and cached-search duplicate paths, including restart/cache expiry. Series metadata is never a publication authorization; retain selected manifest, size/mtime validation, ready gate and actual indexed coverage.
- Every read enforces live SQL library grants, active recycle exclusion, video type and nonmissing status. Counts, covers, detail and navigation use consistent visibility. Explicitly allow new GET routes for viewers, keep public metadata writes administrator-only, and revalidate the actual session/account within mutations.
- Series counts, covers, season summaries, totals and item pages share one SQL publication predicate before `LIMIT/OFFSET`: a path under any current or historical managed root must match an exact published file from the current selected download manifest, ready collection file list or published upload manifest, including indexed size/mtime. Include historical upload targets even if no live upload remains, and do not confuse an unrelated task sharing the root with the task owning the file. Ordinary library paths remain eligible. This is a projection of persisted publication facts, not a per-request filesystem scan: episode context, navigation, covers and source reads still apply the existing physical file/mtime/symlink/mount gate. External filesystem changes can remain in indexed metadata until reconciliation; source bytes never derive authorization from a series record.
- `readVideoSeriesPage` materializes the authorized series candidates and their publication result for each detail read. Expand selected ready collection manifests once, then reuse the visible episode set for the summary, seasons, filtered total and ordered page IDs. Hydrate those page IDs with `readPageItemsByID` in the same read-only snapshot. Preserve the complete season summary and match total on empty or out-of-range item pages.
- `GET /api/video-series` derives the total and page summaries from one current SQLite snapshot. Libraries intersecting current or historical managed roots use the same published episode projection as detail. For a library disjoint from all those roots, check that a visible episode exists before paginating and aggregate episodes only for the returned page. Preserve `updated_at DESC,id DESC`, cover order `(season_number,episode_number,item_id)`, and the total on out-of-range pages. Verify lists with both normal and managed libraries, including a publication freeze and revoked account access.
- Detail `q` is an optional, trimmed UTF-8 keyword (maximum 300 bytes; blank means no filter). Whole-coordinate forms such as `S02E03`, `2x03`, `第 2 季 · 第 3 集`, `S02`, `E03`, and `特别篇 · 第 3 集` match indexed numbers rather than the release name; bare digits also match the episode number. Other queries match a literal substring of episode title, media title, or basename, with ASCII case folded; a standalone `特别篇` also matches season 0. A supplied `seasonNumber` intersects with `q`; omit it for cross-season search. Filter before counting and paginating, ordered by season, episode, and item ID. `total` counts matches; `series` and `seasons` retain the full visible-series statistics. Read summary, season groups, count and result rows in one read-only transaction per request. Never log the raw keyword.
- The same `VideoEpisodeList` search dropdown is used in series detail and player selection, with an independent 24-item result page. It keeps the original selected season and browse page, announces loading/empty/error states, and distinguishes file versions. Pagination and retry move focus to the results region before disabling or replacing the initiating button. Escape restores input focus, outside interaction dismisses, and only activating a playable result runs the existing handoff.
- Next/previous means the next different `(seasonNumber,episodeNumber)` coordinate across the whole series, including page and season boundaries. Deterministically choose an available file version; same-coordinate versions remain selectable through the list. Last episode never wraps. Recheck the chosen original item before playback.
- `videoNeighborItemIDs` reads bounded batches for both directions in one initial SQL query. Continue only the unresolved direction, keeping the `(season,episode,item_id)` cursor and ascending item ID order among equivalent files on either side. Close rows before physical checks and share the request-local publication gate for the current video and all candidates. Check that each candidate is still a regular file within the authorized library even before the next scan discovers a missing original. Preserve storage errors separately from unavailable files.
- UI uses account-bound, aborted/generation-protected API requests. Switching episodes snapshots/flushes old progress, releases the old media immediately, then emits navigation. Open the new item only after current-session checks and suppress late competing navigations. Actual automatic continuation carries playback intent and calls `play()` after metadata/resume restoration; handle browser rejection with a manual-play hint. Do not weaken sequential TS/unindexed-FLV progress rules.
- Automatic continuation responds to the current video's real `ended` event, a visible next coordinate and the user's switch. Manual next/previous/selection work independently. Keep per-item/per-account progress and original media endpoints, formats and auth. No new configuration, dependencies, transcode service or automatic subscription is added.
- Current snapshot head is15 with37 required core tables, including the additional [comic-series tables](./comic-series-contract.md) and scan-scope table. Exact STRICT/ordinary/complete-nonhidden-declared-field probes include all three video-series tables. Offline reset explicitly supports5–14, validates video-series tables at12–14 and comic-series tables at13–14, preserves all business rows and performs no backfill/recovery. Current schema15 is rejected. Do not automatically widen maintenance support through the runtime constant.

## 4. Validation & Error Matrix

| Condition | Result |
| --- | --- |
| Anonymous or invalid actual session |401 |
| Viewer metadata write or foreign-origin mutation |403 |
| Missing/inaccessible/recycled item or invisible series |404 |
| Invalid JSON, title, season/episode, ID, search parameter or pagination |400; incompatible content type415 |
| Stale rename revision or normalized-title collision |409 |
| Same accepted download UUID with changed series intent |409; retain original binding |
| Ambiguous/multi-episode/unrecognized filename |Ordinary video remains indexed and playable |
| Manual exclusion followed by scan/restart |Keep null episode; do not recreate relation |
| Conflicting migration object or future schema |Refuse and preserve prior schema/rows |

## 5. Good / Base / Bad Cases

- Good: select two files from a three-episode torrent, publish and index both, browse season4 using an explicit title/season override, play the first and naturally continue to the second. The unselected third file stays behind the existing publication gate.
- Base: an existing `剧名.S01E01.mp4` and `剧名.S02E01.mp4` join one library-local series; standalone movies remain normal videos. Correct one to season0 and remove another's association, then rescan without overwriting those choices.
- Bad: treat `电影.2026.1080p.mp4` as episode2026, automatically advance to another encode of the same episode, expose a hidden library via its cover/count, or use a changed search retry to rewrite original metadata.

## 6. Tests Required

- `scripts/verify_video_series.py`: actual app/SQLite/short H264+AAC, controlled qB protocol download→selection→publication→scan→series/Range/progress, multi-season and101-episode pagination, cross-season search/count/order and visibility, different versions, correction/exclusion/rename, missing/recycle/ACL, restart, genuine frozen11 migration, conflict/future rollback, exact snapshot and offline preservation. Controlled qB does not establish real peers or BT throughput.
- `scripts/verify_video_series_browser.py`: actual frontend/backend download form, browse, season selection, keyboard and pointer search dropdown, correction, original playback, natural ended→next with progressing decoded frames, manual controls, off/last behavior, responsive375/768/1024/1440 and both themes, viewer admission and no unhandled exceptions. The permanent ended-intent regression delays delivery of already-persisted final progress responses, then tests off→on, on→off and on→on; wait for both pause/ended response deliveries before asserting no navigation. See the [player lifecycle contract](../frontend/video-playback-contract.md). Label injected failures and progress-response delays separately from real decoding/ending.
- Temporary Go checks for conservative parsing and numeric boundaries, schema conflicts/structure probes and manual priority; execute and remove newly generated unit sources per AGENTS.md. Existing integration harnesses remain reusable.
- Publication regression must cover download/collection/upload frozen and unknown files, unselected and old download manifest versions, size/mtime discrepancies, shared roots, historical upload roots, no empty series, full pages/totals/seasons/cover consistency and immediate `ready` revocation. Keep direct ledger fixtures labeled as such rather than claiming an actual acquisition run.
- Run Go format/vet/test/build, Vue typecheck/production build and relevant original core/downloads/backup/store/offline/family/recycle/album/upload regression against the same final artifact. Empty `go test` proves compilation only. Bind evidence to binary and frontend digests; local Windows evidence does not establish NAS deployment.

## 7. Wrong vs Correct

Wrong: create a second player/progress table for series, fetch the entire show without a page limit, or renumber downloaded files by manifest array position.

Correct: keep original item/file/progress identity, paginate actual indexed episodes, and navigate through a live authorized different-coordinate query.

Wrong: delete the episode relation on manual exclusion and let the next rescan infer it again, or only change the startup schema head.

Correct: persist an explicit manual exclusion, preserve it during backfill, and update independent snapshot/offline probes and future-version regression fixtures.
