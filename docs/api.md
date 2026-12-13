# First-release API contract

This contract is shared by the Go service and Vue application. JSON uses camelCase. All media endpoints require the same-origin session cookie. Errors use `{ "error": "Chinese user-facing explanation" }` and a meaningful HTTP status. Array fields are always arrays, never null.

## Shared types

- `ContentType`: `video | image | comic | novel | music`.
- `User`: `{ id: number, username: string, role: 'admin' | 'viewer' }`.
- `ManagedUser`: `User` plus `{ disabled: boolean, libraryIds: number[], revision: number }`. Only administrators receive the management list; an empty member grant list means no access.
- `Library`: `{ id: number, name: string, type: ContentType, path: string, status: string, itemCount: number, lastScannedAt: string }`.
- `Progress`: `{ position: number, total: number, locator: string, updatedAt: string }`. Position means seconds for video/music, page index for comic, paragraph index for TXT; locator stores EPUB location or reader-specific state.
- `Item`: `{ id: number, libraryId: number, title: string, type: ContentType, relativePath: string, size: number, mime: string, coverUrl: string, addedAt: string, updatedAt: string, missing: boolean, favorite: boolean, tags: string[], progress: Progress | null, duration: number, width: number, height: number }`.
  `duration` is audio/video duration in seconds (zero until probing succeeds). Music reuses this field. Optional downloads add separate tables through an additive v1→v2 migration, even when disabled.
- `Job`: `{ id: number, libraryId: number, kind: string, status: string, processed: number, message: string, createdAt: string, updatedAt: string }`. Status is `queued | running | completed | failed | cancelled`.

## Video series

`Item` additionally contains `episode: VideoEpisode | null`; standalone videos and other media have null. `VideoEpisode` is `{seriesId:number,seriesTitle:string,seasonNumber:number,episodeNumber:number,episodeTitle:string,metadataSource:'auto'|'manual'}`. `VideoSeries` is `{id:number,libraryId:number,title:string,revision:number,episodeCount:number,seasonCount:number,coverUrl:string,updatedAt:string}`.

| Endpoint | Input / result |
| --- | --- |
| `GET /api/video-series?page=1&pageSize=48` | Optional `libraryId` and `q` filters; `{series:VideoSeries[],total,page,pageSize}` |
| `GET /api/video-series/{id}?page=1&pageSize=48` | Optional integer `seasonNumber`; `{series,seasons:[{seasonNumber,episodeCount}],items:Item[],total,page,pageSize}` |
| `PATCH /api/video-series/{id}` | Admin; `{title:string,revision:number}` → `{series}` |
| `GET /api/items/{id}/episode` | `{episode:VideoEpisode|null,previousItemId:number|null,nextItemId:number|null}` |
| `PUT /api/items/{id}/episode` | Admin; `{seriesTitle:string,seasonNumber:number,episodeNumber:number,episodeTitle:string}` → `{item}` |
| `DELETE /api/items/{id}/episode` | Admin; no body → `{item}`, persists manual exclusion without deleting source media |

Titles are trimmed,1–160 Unicode characters; episode titles0–240; controls are rejected. Season0–999 (0 represents specials), episode1–9999. Pagination is bounded, defaults to48, maximum96. Metadata writes use strict JSON under64KiB. Rename requires the original positive revision; stale or same-library title collisions return409. Missing or unauthorized resources return404; viewer writes return403. Read routes project live library grants, recycle exclusion and nonmissing videos. Same-title series in separate libraries are independent. Multiple files at the same season/episode remain available; previous/next selects a different season/episode coordinate across all pages. Individual favorites and progress remain on the original item.

Automatic identification accepts unambiguous named `S01E02`, `1x02`, Chinese season/episode markers and explicit season-directory context. Ambiguous combined episodes, dates and resolution tokens do not create fabricated episode numbers. Manual changes/exclusion survive rescans; renaming a series preserves its existing members. Bounded startup metadata backfill includes existing indexed videos without reading their complete source bytes. Series counts, covers, seasons and pages filter managed publication facts before pagination; frozen, unselected or stale indexed versions are excluded. Original source access still performs the existing filesystem-aware gate.

`POST /api/downloads` accepts optional `series:{title:string,seasonNumber:number}` for video only; torrent multipart uses a `series` field containing that JSON object. `Download.series` returns this object or null. Magnet, torrent and search-result routes freeze and compare the same intent for retries, including retries after restart or search-cache expiry. Existing publication, selected-file and actual scanner-coverage gates remain mandatory. File naming determines episode numbers; explicit title/season override automatic values. Other acquisition paths reuse shared scanner naming without changing their submission protocols.

Schema12 adds STRICT `video_series`, `video_episodes`, `video_download_series`; snapshots include all33 required core tables and exact new-table probes. Offline account maintenance explicitly accepts12 and preserves these rows. See [usage](video-series.md) and the [executable contract](../.trellis/spec/backend/video-series-contract.md).

## Authentication

- `GET /api/status` → `{ setupRequired: boolean, user: User | null, version: string }`.
- `POST /api/setup` body `{ username: string, password: string }` →201 `{ user: User }`; first admin only, sets session cookie. New passwords must be 10–72 characters from U+0021–U+007E (the same count in UTF-8 bytes) and contain all four ASCII categories: uppercase `A–Z`, lowercase `a–z`, digits `0–9`, and printable punctuation (for example `!@#$%`). Reject Chinese, fullwidth characters, whitespace, control characters and emoji even when all four required classes are otherwise present. Passwords are never trimmed or truncated. Invalid passwords return400 `{ error: string }` with the Chinese rule hint and do not create an account.
- `POST /api/login` same body/result; matches the stored password without applying the new setup complexity rule, preserving existing account access. `POST /api/logout` → `{ ok: true }`.
- Mutations reject foreign origins, use HttpOnly SameSite cookies, and never embed credentials into media URLs.
- `NAS_PUBLIC_ORIGIN` optionally fixes the complete browser origin when a reverse proxy rewrites Host. It accepts one HTTP(S) origin without credentials, paths, queries or fragments. With this setting, a supplied Origin must match it exactly, including scheme and port; without it, valid HTTP(S) origins retain the direct Host comparison. `Sec-Fetch-Site: cross-site` always fails. Forwarded headers never establish trust. A CLI request without Origin remains compatible. Rejections return403 before business handlers; an allowed empty setup JSON returns400 without creating an administrator.
- The browser may send `X-Qiku-User-ID` to bind a protected request to the public user ID of the page that started it. If present, exactly one canonical decimal value must match the actual authenticated Cookie user; mismatch returns401. This header grants no authority; omitting it remains compatible with older clients. Browser API calls, EPUB fetches and progress saves use it to prevent an old tab from writing as the new Cookie user.

## Content recycle bin

All recycle routes require an administrator; a viewer receives403. Mutations preserve existing same-origin and page-account binding checks. Content IDs resolve server-owned indexed paths, never caller-supplied disk paths. Removing a library retains its existing index-only meaning.

| Endpoint | Body / result |
| --- | --- |
| `DELETE /api/items/{id}` | Move the indexed entity into its same-volume recycle directory → `{ok:true}` |
| `GET /api/recycle-bin?page=1` | `{entries:RecycleEntry[],total:number,page:number,pageSize:50,retentionDays:number}`; page1..1000000 |
| `POST /api/recycle-bin/{id}/restore` | Restore original path without overwrite → `{ok:true}` |
| `POST /api/recycle-bin/clear` | `{confirm:true}` → `{removed:number,failed:number}` across all current pages |
| `GET /api/recycle-bin/settings` | `{retentionDays:number,revision:number}` |
| `PUT /api/recycle-bin/settings` | Exact required `{retentionDays:number,revision:number}` → same DTO with incremented revision |

`RecycleEntry` contains `{id,title,libraryName,relativePath,size,deletedAt,expiresAt,state,error?}`. UTC times use RFC3339Nano. States are `moving`, `ready`, `restoring`, `purging`; only ready, unexpired entries with their original library may restore. Absolute paths, payload tokens and file identities are private. Item IDs and personal state survive recycling and restoration; permanent purge removes them. Active recycle entries are hidden from all content/media/cover/reader/list/search/stats and scans.

Retention defaults to30 days and is configured in the administrator settings/recycle pages. Accept integer days1..3650 and positive int64 revision below MaxInt64. Settings writes reject missing, null, duplicate, extra, wrongly cased or wrongly typed fields and trailing data. Stale revision returns409; invalid input400. SQLite persistence takes effect without restart for subsequent deletions only; existing expiry timestamps stay unchanged. No retention environment variable is required.

Missing item/entry returns404. Busy scanning, unsafe/unpublished/overlapping/changed content, destination conflicts, expiry, purging or removed original libraries return409 with a Chinese explanation. Published download/collection media may be recycled; per-file removal facts survive permanent purge, exclude only those files from publication/import, and are revoked after successful restoration. Writes still require a writable mount. Clear requires explicit true confirmation; per-entry failures remain recorded and count in `failed`. Unknown storage failure is safe500. The worker reconciles interrupted operations at startup and checks expiry hourly. A database-only backup contains records/settings and cannot restore the media payload. See [Recycle bin usage](recycle-bin.md).

## Personal media albums

Both administrator and viewer accounts manage their own comic/video/image albums. Albums are private to their owner, including against other administrators. This is independent of resource acquisition (`collection_*`).

| Endpoint | Exact input / result |
| --- | --- |
| `GET /api/albums?type=comic&itemId=1` | Both filters optional; `{albums:MediaAlbum[]}`, at most200 |
| `POST /api/albums` | `{name:string,type:'comic'|'video'|'image'}` →201 `{album:MediaAlbum}` |
| `PATCH /api/albums/{id}` | `{name:string,revision:number}` →200 `{album:MediaAlbum}` |
| `DELETE /api/albums/{id}` | No body →200 `{ok:true}` |
| `PUT /api/albums/{id}/items/{itemId}` | No body; idempotent add →200 `{ok:true}` |
| `DELETE /api/albums/{id}/items/{itemId}` | No body; idempotent remove →200 `{ok:true}` |
| `GET /api/items?albumId=1` | Original `{items,total,page,pageSize}` with album ownership and existing search/pagination filters |

`MediaAlbum` is `{id:number,name:string,type:'comic'|'video'|'image',revision:number,itemCount:number,coverUrl:string,containsItem:boolean,createdAt:string,updatedAt:string}`. Times use UTC RFC3339Nano. Counts, covers, item membership and pages apply live library grants and recycle exclusion. No visible members means count0 and empty cover URL; `containsItem` defaults false without an authorized query item. Revocation/recycling preserves hidden relations, regrant/restore reveals them, and permanent item removal cascades them.

Names are trimmed1–80 Unicode code points without controls. Types cannot change; duplicate names are allowed. Maximum200 albums per account across all types. Rename requires a positive original int64 revision below MaxInt64. Create/rename use strict exact-key family JSON validation within64KiB, rejecting missing/unknown/duplicate/null/wrong-type/trailing fields. IDs use canonical positive int64 decimals. Invalid input or cross-type add/remove returns400; foreign/missing album or unauthorized/recycled/missing media404; stale revision/capacity409; unexpected storage failure fixed Chinese500. Existing same-origin/session binding protections apply. Unknown write results require GET reconciliation before a new decision.

Deleting an album or removing a member preserves original media, favorites, tags and progress. One item may join multiple same-type albums. UI entry is `我的合集` in the desktop sidebar or mobile More, with an embedded same-type picker in item details. Original readers/players are reused; image navigation stays within the current album member page. Schema10 adds two STRICT tables with no new environment setting or dependency.

## Family sharing

Administrators manage all libraries and accounts. Viewers can browse/search/play/read/download authorized originals and maintain their own favorites, tags and progress. They cannot manage libraries, background jobs, collection/download tasks, engines, system settings, backups or other accounts. No public signup is offered. Administrators implicitly access all present/future libraries; viewers start with no access and require an explicit grant for every library, including newly created libraries.

| Endpoint (admin only) | Exact JSON / result |
| --- | --- |
| `GET /api/users` | `{ users: ManagedUser[] }` |
| `POST /api/users` | `{ username: string, password: string, role: 'admin'|'viewer', libraryIds: number[] }` →201 `{ user: ManagedUser }` |
| `PATCH /api/users/{id}` | `{ username: string, role: 'admin'|'viewer', disabled: boolean, libraryIds: number[], revision: number }` →200 `{ user: ManagedUser }` |
| `POST /api/users/{id}/password` | `{ newPassword: string, revision: number }` →200 `{ user: ManagedUser }` |

Management writes use a strict single JSON object within64KiB: all fields required, exact case-sensitive names/types, no duplicate/unknown/null fields or trailing content. Usernames use the existing2–40 character rule; passwords use the setup policy. At most64 accounts and256 explicit library grants per account are accepted. The UI sends an empty grant array for administrators because their access is implicit. Invalid input or unknown library is400, incompatible media type415, oversized body413, missing target404, stale revision/duplicate username/capacity/protected-primary mutation409, unauthorized session401 and nonadministrator403. Storage failure is a fixed safe503.

Every account edit (including grants, role and enablement) or management password reset advances that account's revision and revokes all its sessions. Management writes revalidate the real administrator session in the same short transaction; clients must not replay uncertain writes automatically. Primary administrator ID1 cannot be disabled or demoted; additional administrators are supported. Disabled users cannot log in. Regranting a library restores access to that user's retained personal state, without copying another user's state. The schema6→7 migration preserves old account IDs, password hashes, sessions and state; schema7 adds roles, enablement and `library_grants`.

## Account security

These routes use the actual signed-in user's Cookie, for either role. No request may choose the acting user/session. They preserve the same-origin write protection and 64 KiB limit. Account JSON is stricter than legacy routes: a single object with every exact camelCase field is required; unknown, duplicate (including Unicode-escaped aliases), differently cased, missing, null/nonstring fields, nested values and trailing data are rejected. Password bytes are never trimmed or truncated. Current passwords use only the existing 72 UTF-8-byte upper bound, without new complexity/character restrictions, so legacy weak/Chinese values can be upgraded. New passwords use the setup ASCII/four-class policy.

Known account JSON lengths above 64 KiB return413 before parsing or bcrypt. Only this rejection branch may discard at most 64 KiB plus one overflow byte under a local250 ms read deadline so Go can perform its native limited-body connection close; unsupported deadlines skip this read, and failures keep an expired deadline. Expect-bearing requests are never read by this branch and receive no100 Continue; unknown-length JSON retains the normal decoder limit. Go's native close can add a500 ms connection cleanup delay. These local bounds leave ordinary request cleanup and media timeouts unchanged; clients must still handle transport failures without automatically replaying sensitive mutations.

- `AccountSession`: `{ id: string, current: boolean, clientBrowser: 'unknown'|'chrome'|'edge'|'firefox'|'safari'|'opera'|'other', clientOS: 'unknown'|'windows'|'macos'|'linux'|'android'|'ios'|'other', createdAt: string|null, expiresAt: string }`. ID is an independent random 32-character lowercase hexadecimal public identifier, never a bearer token or token-derived value. Times use RFC3339Nano; historical creation times remain null and historical client categories remain unknown. Client categories are display hints, not trusted device identities. No token, hash, IP or raw UA is returned.
- `GET /api/account/sessions?limit=20&cursor=v1.<lowerhex32>` → `{ currentSession: AccountSession, items: AccountSession[], nextCursor: string|null }`. `currentSession` is pinned separately with `current=true` from the real Cookie; `items` contains only other valid sessions with `current=false`. Default limit is20, accepted range1–100. Cursor is omitted initially or exactly `v1.` followed by32 lowercase hexadecimal characters. Unknown/repeated/empty query values are400. Ordering is `session_id ASC` (random ID order), not recent-login order. The server reads at most `limit+1` raw indexed rows, consumes the first `limit`, and uses one timestamp to filter expired/invalid/old-revision/current rows. If a lookahead exists, cursor is the last **consumed raw row**, even when no items were emitted; otherwise null. An empty items batch with non-null cursor can be continued manually. Deleted cursor rows remain valid keyset boundaries. No total/pages, automatic page filling, cross-request snapshot, or unlimited accumulated history is promised; refresh from the start to see concurrently inserted IDs before the current boundary.
- `POST /api/account/password` exact body `{ currentPassword: string, newPassword: string }` →200 `{ requiresLogin: true }`. Confirmation is local UI only. After bcrypt outside the transaction, a short transaction rechecks account/session, conditionally changes the hash, increments credential revision and deletes all user sessions atomically. Only successful commit clears the Cookie; log in with the new password. Do not automatically replay an uncertain mutation response.
- `DELETE /api/account/sessions/{sessionId}` →200 `{ requiresLogin: boolean }`. ID must match the public lowercase32-hex format. For an authenticated actor, unknown/already revoked targets are idempotent success and queries are scoped to the actor. `requiresLogin` is true only for the actual current session, then the Cookie is cleared. A repeated request carrying that now-dead Cookie is401.
- `POST /api/account/sessions/revoke-others` exact body `{ currentPassword: string }` →200 `{ requiresLogin: false, revokedCount: number }`. Preserve the actual current session and delete all other user session records, including expired/old-revision rows. Count is the transaction's actual deleted-row count, **not an active-device count**; no other records returns zero.

Wrong current passwords return400 with fixed Chinese `当前密码不正确`, leaving the Cookie intact. Missing/revoked/expired entry authentication is401; foreign writes403, invalid fields/ID/query400, media type415 and oversized input413. After admission, transactions compare user ID/hash/revision **before** checking current-session existence/expiry: changed credentials409 take priority; the same account snapshot with a revoked/expired session is401. Context cancellation and actual expiry are checked again immediately before commit; failures roll back. Commit invalidates new requests using revoked sessions; media streams already admitted may complete.

Password changes and revoke-others share separate in-memory reauthentication budgets: per account12 admitted bcrypt comparisons per5 minutes and per actual session6 per5 minutes. Both successful and failed comparisons consume budget; syntax/new-password-policy failures do not. Rejected requests increment neither budget nor extend their fixed window. Successful reauthentication/login, new session IDs and credential revision changes do not clear the account budget.429 includes integer `Retry-After` rounded up within1–300 seconds. Expired keys are purged; at most2048 total account/session keys are retained, with conservative rejection at capacity. These limits are process-local and do not survive restart.

### Offline account recovery

`nas account reset-password --data-dir <existing-directory> [--password-stdin]` is a local maintenance command, dispatched before service configuration or networking. Stop the instance first: maintenance holds the same canonical-directory OS lease, opens only an existing ordinary local `library.db`, and explicitly supports schemas5 through12 without migration, account creation, jobs/recovery or cache cleanup. Historical5/6 require the unique valid ID1 administrator; schemas7 through12 select primary enabled admin ID1 while preserving other users. It rechecks the exact preflight user version as well as schema/credential snapshots in a short transaction, replaces that administrator's hash, increments their revision and deletes only their sessions atomically. A change between supported versions still fails. Backup, automation, recycle, album, upload and video-series rows are preserved; their applicable structure checks do not run recovery or prepare storage roots. It never accepts a password in argv or environment.

Default input requires a real terminal, hidden entry and two confirmations; redirected input requires the explicit `--password-stdin` flag and EOF. Both use the same untrimmed 10–72-byte ASCII/four-class policy. The stdin reader accepts only one password with at most one final LF/CRLF, using a 75-byte bounded read including an overflow sentinel. Terminal input has a sticky 1024 raw non-line-ending-byte budget per prompt; invalid/control/non-ASCII or overflow input cannot become valid through editing. Mode restoration must finish before bcrypt or writes.

Only the exact `nas account reset-password --help` performs resource-free help. Options require separate space-delimited values; equals syntax, duplicates and extra arguments fail. Exit codes: 0 means commit and cleanup succeeded (or help succeeded), 2 usage error, 130 pure precommit cancellation, 1 other failure. A committed change followed by cleanup/output failure must not be interpreted as unchanged. An uncertain transaction result explicitly requires checking the account; never retry automatically. After successful reset, restart normally: the primary administrator's old Cookies/password fail and the new password can log in; other users are preserved. Operational steps, backup/session implications and platform evidence limits: [accounts.md](accounts.md).

## Libraries and background jobs

- `GET /api/libraries` → `{ libraries: Library[] }`; members receive only explicitly granted libraries with an empty `path`. All remaining routes in this section require admin.
- `GET /api/browse?path=...` → `{ path: string, parent: string, entries: { name: string, path: string, isDir: boolean }[], roots: string[] }`; empty path lists configured roots. Only configured media roots may be browsed.
- `POST /api/libraries` body `{ name: string, type: ContentType, path: string }` → `{ library: Library }`; queues initial scan.
- `POST /api/libraries/{id}/scan` → `{ job: Job }`.
- `DELETE /api/libraries/{id}` → `{ ok: true }`; removes the library index, never source media.
- `GET /api/jobs` → `{ jobs: Job[] }`; `POST /api/jobs/{id}/cancel` and `/retry` → `{ ok: true }`.
- Retry returns 409 while a cancelled executor is still stopping, or when another active job owns the same library/content key. Wait for the current executor to finish stopping before retrying.

## Content and personal state

All queries/counts/search/continue-reading/statistics are scoped to current library grants. Missing and ungranted item IDs return the same404, including original files, covers, comic pages, text and personal-state writes. Favorites/tags/progress use the real Cookie user; a client cannot select another owner. Private originals and derivatives return `Cache-Control: private, no-store` so browser caches cannot bypass a later account switch or revocation.

- `GET /api/items?type=&q=&favorite=&libraryId=&page=1&pageSize=48&sort=recent` → `{ items: Item[], total: number, page: number, pageSize: number }`. Sort supports recent, title, progress. Search title/path/tags. Favorite is `true` when enabled.
- `GET /api/items/{id}` → `{ item: Item }`.
- `POST /api/items/{id}/favorite` body `{ favorite: boolean }` → `{ ok: true }`.
- `PUT /api/items/{id}/tags` body `{ tags: string[] }` → `{ ok: true }`.
- `PUT /api/items/{id}/progress` body `{ position: number, total: number, locator: string }` → `{ ok: true }`.
- `GET /api/stats` → `{ total: number, video: number, image: number, comic: number, novel: number, music: number, totalSize: number }`. Every type count is present even when zero.
- `GET /api/items/{id}/file` supports GET/HEAD and byte Range, streams the registered source after permission/path checks.
  Successful responses include `X-Qiku-File-Version` (hex nanosecond mtime and size of the opened file). An optional request header of the same name must have exactly one matching value; empty, repeated or stale values return409 before file bytes. This is a metadata observation, not a content hash or HTTP strong validator; the ETag remains weak. Same-size changes preserving mtime are not detectable. Use the header for sequential browser chunks rather than putting a weak ETag in `If-Range`.
  `?download=1` forces attachment disposition for every file type. Optional `downloadUserId` must be a single canonical decimal equal to the live authenticated user; invalid/mismatched values return401. This public ID binds native downloads from old tabs to their original account and never authenticates a request. Existing Cookie, library ACL, recycle/publication and path checks still apply.
  The browser uses sequential8MiB fragments for originals at least64MiB when secure-context local file writing is supported, with bounded request retry, exact range/length/version validation and a single destination commit. Unsupported capabilities and smaller files retain native download management. Closing the page cancels application-managed transfers; reader closure alone does not. The independent `/api/backup` snapshot is not a stable multi-request object.
- `GET /api/items/{id}/cover` → cached bounded image or a generated SVG cover with escaped title; a missing cover must not repeatedly trigger expensive work.

## Reading

Video libraries also index FLV files case-insensitively with stable `video/x-flv` MIME; TS/M2TS retain `video/mp2t`. All use the existing authorized `GET/HEAD/Range /api/items/{id}/file` route, without a new URL proxy, DTO or schema. The video UI selects format from the indexed relative path/MIME because the file route has no extension. Native MP4/etc playback remains direct; optional browser MSE transmuxing handles FLV/TS/M2TS without downloading the whole source into a Blob. Browser codec support still applies. Indexed FLV supports seek/resume when keyframe metadata exists; unindexed FLV and TS/M2TS MSE playback are sequential from the beginning, hide native seek controls and do not overwrite saved progress. HLS playlists and arbitrary external stream URLs are outside this playback API.

Music libraries index MP3, M4A, AAC, FLAC, OGG, OPUS, WAV and AIF/AIFF files case-insensitively. They use the same list/filter/favorite/tag/progress APIs and authenticated `/file` streaming as video. Stable MIME values are `audio/mpeg`, `audio/mp4`, `audio/aac`, `audio/flac`, `audio/ogg` (OGG/OPUS), `audio/wav`, and `audio/aiff`. Browser codec/container support determines actual playback; no server audio transcoding is offered.

Audio duration and optional embedded artwork are extracted asynchronously with bounded external-tool budgets. Audio without artwork is a successful metadata-only result and receives the music SVG cover; unchanged rescans do not repeatedly enqueue artwork jobs. Failed probing remains visible in jobs and does not prevent file access. Progress uses seconds with an empty locator.

- `GET /api/items/{id}/comic` → `{ pages: { index: number, name: string, url: string }[] }`. Image-directory comic and CBZ supported; natural sort; page index is zero-based.
- `GET /api/items/{id}/pages/{index}` → a bounded image from the registered directory/archive. Never unpack arbitrary archive paths to disk.
- `GET /api/items/{id}/text?encoding=` → `{ title: string, paragraphs: string[], chapters: { title: string, index: number }[], truncated: boolean }`. Bounded TXT parsing, UTF-8/GB18030; unsupported huge input gets an explicit error rather than unbounded allocation.
- EPUB is served from `/file` and read by the bundled EPUB component with scripts disabled; same session used for its download. Save EPUB location in progress.locator.

## Maintenance

- `GET /api/settings` → `{ version: string, dataDir: string, mediaRoots: string[], scanIntervalMinutes: number, cacheMaxBytes: number, ffmpegAvailable: boolean, ffprobeAvailable: boolean }` (admin only).
- `GET /api/backup` → consistent SQLite snapshot download, verified read-only before headers: current schema head12/core structure (33 required tables, including family user/grant, automation, recycle, album and upload probes), exact page length, SQLite integrity and foreign keys, followed by streaming SHA-256. The five backup tables must be STRICT with exact declared columns/types, no hidden columns and both singletons; recycle, album and upload tables also require exact STRICT structure checks. This is a narrow structure probe, not proof of every DDL constraint. Administrator authentication, `application/vnd.sqlite3`, local-time `nas-library-YYYYMMDD-HHMMSS.db` naming and native `ServeContent` behavior remain unchanged. HEAD also generates a snapshot; concurrent generation/download returns409 until cleanup completes. Free-space precheck failures return507; generation or validation failures return fixed Chinese500 responses. Each request generates its own temporary snapshot, so this is not a stable cross-request resumable object. Schema-6 storage alone adds no policy/history/scheduling API or persistent root.
- Snapshot scope is **database-only**. The DB contains sensitive indexes, password/session hashes and private references and must be kept private. It excludes external source-secret/helper/worker identity files, component volumes, download payloads, media and original user assets. This slice adds no persistent history, scheduler, manifest endpoint, UI or offline verification/recovery-preparation command; a same-disk export is not off-site disaster recovery. See [snapshot implementation contract](../.trellis/spec/backend/backup-contract.md).
- `NAS_BACKUP_DIR` and the package-internal root/publication protocol add no public route in S03.2.2; local independent acceptance is complete and real Linux/NAS validation remains pending. They do not initialize the persistent root during ordinary startup or change this synchronous download API. See [root/publication contract](../.trellis/spec/backend/backup-publish-contract.md).
- Restoration must preserve current data and use a separate stopped, isolated directory; source files and other recovery materials remain independent. A snapshot also preserves its then-valid sessions. The explicit session-revoking recovery-preparation workflow is pending S03.3: this slice's read-only snapshot checks do not revoke sessions or authorize exposing a restored copy.
- `/healthz` is unauthenticated and returns `{ status: "ok" }` only after storage initialization.

## Optional BT downloads

`ContentType` remains the five media types. Download tasks are independent of scan/enrichment jobs. Every endpoint below requires the existing administrator session and mutation origin checks. The browser never receives the engine URL, password, SID, raw torrent or magnet. Engine authentication failures are module errors, not application-session 401 responses.

- `DownloadStatus`: `{ enabled: boolean, state: string, version: string, webApiVersion: string, lastSyncedAt: string, error: string, canSelectFiles: boolean }`.
- `Download`: `{ id: string, name: string, contentType: ContentType, libraryId: number | null, state: string, engineState: string, importState: string, sizeBytes: number, downloadedBytes: number, downloadSpeed: number, uploadSpeed: number, uploadedBytes: number, ratio: number, peers: number, etaSeconds: number | null, manifestVersion: number, selectionLocked: boolean, revision: number, ready: boolean, archived: boolean, lastSyncedAt: string, lastError: string, createdAt: string, updatedAt: string }`. Speeds are bytes/second; byte counts use safe nonnegative 64-bit values. Unknown ETA is null.
- `DownloadFile`: `{ index: number, path: string, sizeBytes: number, selected: boolean, progress: number }`. Index is the engine file ID; progress is 0–1.

| Endpoint | Input / result |
| --- | --- |
| `GET /api/downloads/status` | `DownloadStatus`; disabled status is readable |
| `POST /api/downloads/connection-test` | `DownloadStatus`; uses fixed server configuration |
| `GET /api/downloads?page=1&pageSize=30&state=&q=` | `{ downloads: Download[], total: number, page: number, pageSize: number }` |
| `POST /api/downloads` | JSON `{ requestId, magnet?, searchResultId?, contentType, createLibrary, libraryId? }` with exactly one source, or multipart one `torrent` file plus the scalar fields without magnet/searchResultId; 202 `{ download: Download }` |
| `GET /api/downloads/{id}` | `{ download: Download }` |
| `GET /api/downloads/{id}/files?page=1&pageSize=100` | `{ files: DownloadFile[], total, page, pageSize, manifestVersion, selectionLocked }` |
| `PUT /api/downloads/{id}/selection` | `{ requestId: string, manifestVersion: number, indices: number[] }`; confirms selection, locks it and starts transfer; 202 `{ download }` |
| `POST /api/downloads/{id}/actions` | `{ requestId: string, revision: number, action: 'start' | 'pause' | 'reconcile' | 'remove' }`; 202 `{ download }` |
| `PUT /api/downloads/{id}/limits` | `{ downloadKiB: number, uploadKiB: number }`; `{ ok: true }`; zero adds no task limit, global limits still apply |
| `POST /api/downloads/{id}/retry-import` | 202 `{ download }`; reuses the downloaded files |
| `GET /api/downloads/{id}/items` | Existing `ItemPage` shape: `{ items, total, page, pageSize }` |

Ordinary JSON remains limited to 64 KiB. Only the exact selection PUT receives 256 KiB for up to 20,000 indices, and the exact torrent multipart POST receives 8 MiB plus 64 KiB envelope; torrent content itself is limited to 8 MiB. No arbitrary URL or client-selected save path is accepted. Duplicate request IDs are idempotent; stale revisions/manifests and externally owned hashes return conflicts.

Download and import state are separate. A successful engine call or 100% progress does not publish files. The coordinator checks stable selected metadata, engine state/location, file sizes and paths, persists ready/version/mtime, then verifies actual scan coverage. Staging, unknown final tasks, frozen tasks, unselected files and changed versions remain blocked in manual/periodic/restart scans, comic pages, covers and direct media reads. Archived publications retain their manifests; task removal always preserves data. Turning the module off does not remove the gate.

Database snapshots include the v2 download tables, but engine configuration/restore data, private submission sources, secrets and download files require separate backup. See `downloads.md` for deployment, recovery and supported engine verification details.

## Optional torrent search

Torznab search uses the existing authenticated session and same-origin mutation checks. It is independent of qB connectivity; only adding a result requires an available download engine. Disabled search performs no external requests and has no schema migration.

- `GET /api/torrent-search/status` → `{ enabled: boolean, sources: { id: string, name: string }[], maxResults: 500, resultTtlSeconds: 600 }`. Sources never include URL or API Key.
- `POST /api/torrent-search` body `{ query: string, sourceId?: string, category?: 'all' | 'video' | 'music' | 'book' }`. Trimmed query is 2–120 Unicode characters without controls. Empty source means all configured sources. The body retains the 64 KiB JSON limit.
- Response `{ results: TorrentSearchResult[], sources: TorrentSearchSourceStatus[], expiresAt: string, truncated: boolean }`. Partial source failure preserves successful results; complete failure returns 502 and a sanitized Chinese error. Disabled is 503, bad input 400, concurrent search saturation 429.
- `TorrentSearchResult`: `{ id: string, title: string, sourceId: string, sourceName: string, sizeBytes: number | null, seeders: number | null, leechers: number | null, publishedAt: string, downloadable: boolean }`. Unknown numeric data is null; invalid publication dates are empty. ID is a server-generated opaque reference, never a provider URL/GUID. No description HTML, API Key, private URL, torrent bytes or magnet is returned.
- `TorrentSearchSourceStatus`: `{ id: string, name: string, state: 'ready' | 'error', error: string }`.

Results are capped at 100 per source and 500 total; the UI sorts and paginates this finite snapshot without repeating the external search. The server retains at most eight batches for ten minutes. Restart, expiry or eviction invalidates unused result IDs; search again if a fresh add receives 404/410.

Adding uses the original `POST /api/downloads` with `searchResultId` instead of magnet. The backend resolves an already cached magnet or a same-origin indexer download proxy, then uses the same torrent validation, durable command registration, file-selection and publication workflow. Arbitrary client URLs, cross-origin HTTP redirects and same-origin non-proxy paths are rejected; a proxy redirect to a valid magnet is supported. Unavailable downloads return 422; failed upstream/invalid torrent is 502, oversized torrent is 413. The 8 MiB torrent bound remains in force.

The `add` operation payload stores only the opaque search result reference. Successful request IDs are checked against this persistent binding before consulting the short-lived search cache, allowing the original request to recover after an app restart without fetching or adding again. Reusing the key for another result or content type returns 409. No credentials or private source URLs are persisted in the operation payload.

Server-only configuration: `NAS_TORRENT_SEARCH_ENABLED=false` and `NAS_TORRENT_SEARCH_SOURCES_FILE`, a maximum 64 KiB strict JSON file `{ sources: [{ id, name, url, apiKey }] }` with 1–8 endpoints. Search has two concurrent global slots, three source slots per request, a ten-second source timeout and twelve-second overall timeout. XML is limited to 2 MiB/source and rejects DTD, malformed/deep structures. Seed resolution has two slots, fifteen seconds and 8 MiB. See `torrent-search.md` for field constraints, deployment and backup boundaries.

## Optional managed engine initialization

Every route uses the existing administrator session and same-origin mutation protection. Ordinary JSON is strictly decoded and limited to64KiB. The app talks only to its configured private Unix socket; it never proxies arbitrary Docker API paths. Safe shared DTO definitions live in `internal/enginecontract/models.go`. Deployment and backup details: `engines.md`.

| Endpoint | Input / result |
| --- | --- |
| `GET /api/engines` | `EngineStatus`; metadata only, no install/start/source query effects |
| `POST /api/engines/probe` | `{}` → refreshed `EngineStatus`; never deploys |
| `POST /api/engines/initializations` | `{ requestId: string, components: ('qbittorrent'|'jackett')[], noticeVersion: string, acceptNotice: boolean }` →202 `EngineTaskResponse` |
| `GET /api/engines/initializations/{id}?afterSequence=0` | `EngineTaskResponse`; nonnegative incremental event cursor |
| `POST /api/engines/initializations/{id}/retry` | `{ requestId: string, revision: number }` →202 `EngineTaskResponse`; requeues only failed steps |
| `POST /api/engines/{component}/start` | `{ requestId: string, revision: number }` →202 `EngineTaskResponse`; starts the original owned container, no replacement installation |
| `POST /api/engines/search/sync-sources` | `{ sourceIds?: string[] }` → `EngineSourceResponse`; managed search only, at most8 safe IDs |

- `EngineStatus`: `{ helper, message, components: EngineComponent[], activeTaskId, noticeVersion, noticeText, setupPort }`. Helper is `ready|unavailable|unsupported|not_enabled`. `setupPort` is the host-loopback Jackett management port, never a generic proxy address.
- `EngineComponent`: `{ id, mode, presence, runtime, readiness, message, revision, canInitialize, canStart }`. Mode is `disabled|external|managed`; presence `unknown|missing|present|conflict`; runtime `unknown|stopped|starting|running|offline`. Readiness additionally distinguishes `not_configured`, `initializing`, `connecting`, `configuration_required`, `ready`, `auth_failed`, `incompatible` and `error`. Treat these dimensions independently and use server-supplied action booleans.
- `EngineTaskResponse`: `{ task: EngineTask, events: EngineEvent[], nextSequence: number, reloadRequired: boolean }`. Events are at most100/request; a retained-history gap requires cursor reload.
- `EngineTask`: `{ id, action, state, revision, components: string[], steps: EngineStep[], createdAt, updatedAt, message }`. Action `initialize|start`; state `queued|running|completed|failed|interrupted`. Timestamps are RFC3339.
- `EngineStep`: `{ component, phase, state, attempt, message, layers: EngineLayer[] }`. State `queued|running|completed|failed`; phase reports the actual stage such as preflight/pulling/preparing/creating/starting/health/publishing/completed. Layer entries `{ id, status, current, total }` contain actual Docker byte counts; unknown total is0. There is no overall percentage.
- `EngineEvent`: `{ sequence, component, level, message, createdAt }`, level `info|error`; controlled Chinese text, never raw engine/Docker logs.
- `EngineSourceResponse`: `{ candidates: { id, name }[], selectedIds: string[], selectionRequired: boolean, state, message }`. State `ready|configuration_required`.0 candidates remains pending;1–8 may activate directly; more than8 returns a selection requirement and preserves the prior active set until an explicit valid selection. Unknown/duplicate selections fail400. Discovery never performs a keyword search.

Only successful Docker preflight plus exact resource absence means missing. Helper outage, connection/auth failure and conflict do not allow reinstall/takeover. External-mode components never expose managed actions. qB installation requires an actively accepted matching notice version; the client must not precheck it. A complete helper task means deployment/private publication finished; actual module readiness still requires the app adapter to connect.

Same requestId and same operation signature returns the original durable task even if a response was lost. A changed signature or stale revision returns409, different active work429, absent/pruned task404, unavailable helper503, malformed/oversized input400/413. Preserve requestId/revision on network retry; task-state failures are readable with HTTP200 and safe diagnostic events. Browser cancellation does not cancel the durable worker.404 uses a fixed safe explanation so the UI can discard an obsolete recovery ID.

Connection manifests, passwords, API Keys, upstream addresses, Cookie headers and raw XML never appear in these responses. The app atomically refreshes managed connections and preserves its last valid runtime if the helper or a new manifest fails. Source changes invalidate unbound old search-result tokens; existing persisted download request bindings remain recoverable.

## Multi-source collection

All `/api/collection` routes require the existing session and same-origin mutation protection. Ordinary JSON remains strict and limited to 64 KiB. IDs are opaque UUIDs; edits and task actions carry the current `revision`. Lists return empty arrays for successful empty results, while failures retain an HTTP error. Detailed DTO fields are maintained in [the collection API contract](../.trellis/tasks/archive/2026-11/11-19-resource-collection-plan/api-contract.md).

| Endpoint | Input / result |
| --- | --- |
| `GET /capabilities` | Actual tool capabilities, safe worker source IDs, authorized registration roots, worker readiness and reason |
| `GET /settings`, `PUT /settings` | Administrator runtime download policy; GET `{revision,instanceId,values,fields,applying,source}`, PUT strict `{revision,requestId,values}`; no service restart |
| `GET /sources`, `POST /sources`, `PATCH /sources/{id}` | List, create and revise a fixed RSS/web/local/remote/external source; edits require revision |
| `POST /sources/{id}/test` | `{}` → connection result; no acquisition |
| `POST /sources/{id}/refresh` | `{backfill:boolean}` → bounded RSS refresh; first refresh establishes a historical baseline |
| `GET /subscriptions`, `POST /subscriptions`, `PATCH /subscriptions/{id}` | Rule, target, review/automatic mode and explicit selection policy |
| `POST /subscriptions/{id}/preview`, `POST /subscriptions/{id}/run` | `{}` → rule dry run or bounded refresh/evaluation |
| `GET /candidates?sourceId=&page=&pageSize=` | Candidate page with safe title, decision, reason and revision |
| `POST /candidates/{id}/ignore` | `{revision:number}` |
| `POST /candidates/{id}/acquire` | `{requestId,revision,contentType,createLibrary,libraryId}` → 202 durable task linked to the original BT workflow |
| `POST /previews` | `{sourceId,url,path,profile,mode}` → expiring server-bound preview; profile is video/audio, mode register/copy, path relative |
| `POST /tasks` | `{requestId,previewId,contentType,createLibrary,libraryId}` → 202 durable task |
| `GET /tasks?page=&pageSize=&state=`, `GET /tasks/{id}` | Safe task state, independent import state and actual item IDs |
| `GET /tasks/{id}/events` | Bounded persistent Chinese stage events |
| `POST /tasks/{id}/actions` | `{action:'cancel'|'retry'|'retry_import',revision}` |
| `DELETE /tasks/{id}` | `{revision:number}` →200 `{ok:true}`; only stopped, unpublished, unimported non-BT tasks |

All paths above are relative to `/api/collection`. Same accepted request ID and immutable plan returns the original task; conflicting reuse, duplicate resource under a different request ID, or stale revision returns 409. Local registration reads only authorized existing media. Copy/web tasks use the configured worker and shared-root probe, acquire into staging, validate, publish, then scan. `completed` acquisition alone does not mean imported: only actual matching scanner results populate `itemIds`. `retry_import` uses published data without acquiring again. Library deletion clears related non-BT task item IDs and marks import failed, retaining files without silently recreating the library. BT file selection and download actions remain in the original download APIs.

Task detail may include `canDelete:boolean` as a current UI hint; it does not replace server-side state/revision checks. Delete requires the current revision and only accepts `failed|canceled` tasks with no publication, scan job, item IDs, BT download, or candidate association. For worker-owned tasks, the app verifies the frozen worker instance and operation hash, then asks that worker to remove only its matching stopped operation and private staging. Missing operation on the same verified worker is safe; an unavailable/different worker or uncertain cleanup preserves the app task. The database transaction removes task events and task together, releasing `requestId` and `fingerprint`. Read-only local registration removes only its task record; source and published media paths are never deleted. BT/RSS candidate tasks remain managed through Download Center.

RSS URLs and worker request secrets reside in private files outside ordinary SQLite/DTOs. No endpoint accepts shell commands, executable paths, tool arguments, arbitrary remote definitions or web cookies. External applications expose fixed typed management APIs and independently selected completed-media directories. See [collection deployment and recovery](collection.md) for configuration, backups and supported website formats.

### External automation APIs

Source DTOs add `externalService: ''|'moviepilot'|'autobangumi'|'sonarr'|'radarr'` and `apiConfigured:boolean`. Source input accepts write-only `connection?:{baseUrl:string,apiKey:string}` and `clearConnection?:boolean`. Blank connection fields retain same-service credentials. Completion `rootId` is optional for API-enabled sources; actual import still requires an authorized mapped root.

All following routes are relative to `/api/collection/sources/{id}/external` and require the existing session. Public data never includes the API base URL/key, RSS URL, upstream raw errors, torrent context or absolute storage path.

| Endpoint | Input / result |
| --- | --- |
| `POST /test` | `{revision}` → `{info:{service,version,supported,capabilities,message}}` |
| `GET /items?section=resources\|queue\|history&page=1` | Bounded normalized page with detected capabilities; unavailable sections return errors |
| `GET /options` | Existing service root/profile choices; no new remote configuration |
| `GET /lookup?q=` | Servarr metadata choices, no automatic download search |
| `GET /actions` | Latest 30 safe persistent action records |
| `POST /actions` | `{requestId,revision,kind,targetId?,externalId?,title?,mediaType?,season?,rootId?,profileId?,enabled?,rssUrl?,selectionId?,confirmOverwrite?}` → `{action}` |
| `POST /actions/{actionId}/reconcile` | `{}` → read-only evidence, never replays a write |
| `POST /actions/{actionId}/acknowledge` | `{checkedExternally:true}` → records manual `unconfirmed` and unblocks the source |

Actions use `add|monitor|search`; MoviePilot 3.2.8 additionally uses `download|download_start|download_stop|organize|scrape|refresh_library`. An action records `{id,requestId,sourceId,sourceRevision,kind,targetId,state,message,createdAt,updatedAt}`; state is `dispatching|succeeded|failed|uncertain|unconfirmed`. `succeeded` confirms the specifically described receipt, not local import. Same accepted UUID and intent returns the original action even after source revision changes; different intent is 409. New writes require current revision. Unresolved actions block other writes for that source. Restart changes interrupted `dispatching` to `uncertain`, without reissuing upstream requests.

MoviePilot workflow routes below are relative to `/moviepilot`. Replies are `{choices:Choice[],message:string}`, where `Choice={id,title,kind,status,externalId,mediaType,year,season,organizeAllowed}`. `id` is a server-generated UUID bound to source revision and a 15-minute private snapshot. A snapshot accepted by one action cannot be consumed by a new action. Only already-configured local roots and their observed descendants are accepted; these are remote service choices, not local NAS filesystem grants.

| Endpoint | Input / result |
| --- | --- |
| `POST /search` | `{revision,query,mediaType:'movie'|'series'}` → media choices |
| `POST /releases` | `{revision,selectionId}` → resource choices for the selected metadata |
| `GET /downloads` | Single-task download control choices |
| `GET /roots` | Configured download/library root aliases; `organizeAllowed` reflects the no-overwrite policy |
| `POST /files` | `{revision,rootId,parentId?}` → one bounded directory level |
| `POST /organize/preview` | `{revision,fileId,targetId,externalId,mediaType}` → fixed-copy organization plan |
| `POST /scrape/preview` | `{revision,fileId,externalId,mediaType}` → read-only validation, no scraping yet |
| `GET /library` | Fixed `mediaserver_sync` task and observed state |

Workflow actions accept only the matching `selectionId` and, for scraping, mandatory `confirmOverwrite:true`; they reject unrelated raw arguments. Server-side immutable payloads are persisted outside SQLite. Organization rechecks the source file version and configured target policy; scraping covers only one selected supported video file and overwrites metadata/artwork according to MoviePilot. Library refresh synchronizes **MoviePilot's index from configured media servers**; it is not an Emby/Plex disk scan. Exact schemas and protocol boundaries: [external integration contract](../.trellis/tasks/archive/2026-11/11-20-collection-external-api/api-contract.md).

### Component Docker deployment

The app uses the existing administrator session, same-origin checks, strict 64 KiB JSON and its configured private helper socket. Opening the source dialog or reading status never installs anything. Deployment and first-configuration instructions: [components.md](components.md).

| Endpoint | Input / result |
| --- | --- |
| `GET /api/collection/components` | `CollectionStatus`; four fixed products and actual helper/runtime capability |
| `POST /api/collection/components/deploy` | `{requestId,component,templateVersion,noticeVersion,acceptNotice}` → 202 `EngineTaskResponse` |
| `POST /api/collection/components/{component}/start` | `{requestId,revision}` → 202 `EngineTaskResponse`; only starts the original owned container |
| `GET /api/collection/components/tasks/{id}?afterSequence=0` | `EngineTaskResponse`; bounded incremental events |
| `POST /api/collection/components/tasks/{id}/retry` | `{requestId,revision}` → 202 `EngineTaskResponse`; retries the original failed deployment/start task |

`component` is exactly `moviepilot|autobangumi|sonarr|radarr`. Deploy requires template `collection-2026-11-20.1`, notice `collection-storage-v1` and explicit `acceptNotice:true`; unchecked or outdated authorization returns 409. It accepts no image/command/port/mount overrides.

`CollectionStatus = {helper,message,templateVersion,noticeVersion,noticeText,activeTaskId,components:CollectionComponent[]}`. Each component is `{id,name,version,presence,runtime,readiness,message,revision,canDeploy,canStart,setupPort,serviceUrl,latestTaskId}`. Presence is `unknown|missing|present|conflict`, runtime `unknown|stopped|starting|running`, readiness `not_configured|starting|configuration_required|error`. Helper is `ready|unavailable|unsupported|not_enabled`. Actions follow the returned permission booleans. `serviceUrl` contains no credentials and is available only after the owned running component passes its bounded anonymous HTTP probe. It is an internal platform address, not a public browser proxy or proof of API authentication. `setupPort` is bound only on Docker-host loopback.

Task response fields match the managed-engine DTOs above; collection task actions are `deploy|start`. Persistent UUID binding survives lost responses and helper restart. Same accepted intent returns its original task; changed intent or stale revision is 409, different active work 429, absent/pruned/out-of-scope task 404 and unavailable execution 503. A failed task returns its snapshot with HTTP 200. These task endpoints cannot read/retry qB/Jackett or stop-all work, and old engine routes cannot deploy these new products.

`ENGINE_COLLECTION_ENABLED` defaults false. Linux managed Compose and desktop schema-v3 overlays enable it. Four products use separate owned private configuration volumes and explicitly authorized `/downloads` plus `/data` mounts; app can register only the read-only `/collection-media/library` subtree. GET never creates/adopts volumes. Conflict stops deployment without takeover. Components still require their own initial setup and the existing authenticated source test; container completion does not activate external business capabilities or import media. Exact executable contract and validation cases: [component deployment contract](../.trellis/spec/backend/collection-component-contract.md).

For `POST /api/collection/tasks`, a real duplicate fingerprint returns `409` with `existingTaskId` set to the already persisted public task UUID. The client may GET that task and use its normal retry action. The new request UUID is never accepted as an alias; request-ID conflicts, expired previews and other validation conflicts do not include `existingTaskId`.

## Optional JMComic comic plugin

The fixed `jmcomic` source kind uses the existing authenticated collection API and does not add a schema migration. Source configuration uses `name`, `enabled`, `allowPrivate:boolean` (default false), `jmcomicMaxPages:number` (integer1–10000, default1500), and optional `jmcomicAddresses`. Missing page budget on creation or in historical source JSON uses1500; omitting it in a full edit preserves an existing value. Explicit zero, null, fractional, string and out-of-range values are invalid, and the field is reserved for JMComic sources. Account, Python/YAML, executable, proxy and output-directory overrides remain forbidden. Capability `kind:'jmcomic'` reports actual optional worker readiness. Missing plugin dependencies do not disable other collection types.

`GET /api/collection/capabilities` includes `jmcomicAddressDefaults`. A complete `jmcomicAddresses` object contains `apiDomains:string[]`, `imageDomains:string[]`, `htmlDomains:string[]`, `domainServerUrls:string[]`, `redirectUrl:string`, `publicationUrl:string`, `autoUpdateApi:boolean`, and `autoUpdateImages:boolean`. Both automatic updates default true. Domain lists use bare hosts/optional ports; URL fields require HTTPS without credentials, query or fragment. Each list has at most8 entries; API/image lists require at least1, HTML may be empty, and discovery URLs may be empty only when API discovery is disabled. Host/URL length limits are253/1024 characters; the complete object is at most8KiB. Reject missing/unknown/duplicate/null fields, invalid types, duplicate addresses and configuration on non-JMComic sources. Omitted source edits retain the old object; historical absent objects retain upstream defaults. The app injects the saved object into searches/previews and freezes it in accepted task requests; public search/preview/task bodies cannot override it.

`POST /api/collection/sources/{id}/jmcomic/addresses/refresh` accepts only `{}` and returns `{source,jmcomicAddressStatus}`. It uses the saved source and network authorization to create a real worker client. Status is `{addresses:JMComicAddresses,updatedAt:string}` and reports actual discovered API/image candidates, independently of saved configuration. Successful searches/previews also persist this optional source observation. It does not increment source revision or change request/content identity. Address or authorization edits clear the observation; failed refreshes retain the last successful snapshot, and a source revision change during refresh returns409. GET/list does not trigger network discovery. Default discovery failure can still use the upstream fallback pool for search, but cannot overwrite the last successful address observation. Old workers that lack the new protocol must be upgraded together with the application.

- `POST /api/collection/sources/{id}/jmcomic/search` body `{query:string,page:number,orderBy?:'mr'|'mv'|'mp'|'tf',time?:'a'|'t'|'w'|'m'}` → `{query,page,total,hasNext,items:[{albumId:string,title:string,tags:string[]}]}`. Query is trimmed, requires 1–120 Unicode characters and rejects controls. Page 0 defaults to 1; valid pages are 1–1000. Missing filters retain newest/all (`mr/a`); the fixed enums mean newest/views/page count/likes and all/today/week/month. Unknown values are rejected; no category filter is exposed. Only an enabled JMComic source can search. Results contain text and numeric IDs, without upstream links or image URLs. Empty success returns `items:[]`; unavailable or failed upstream requests return a Chinese error.
- Existing `POST /api/collection/previews` additionally accepts `{sourceId,albumId:string,chapterIds?:string[]}` for this source; IDs must match `[1-9][0-9]{0,11}`. Omitted/empty chapter selection means the full album; duplicates and unknown chapters are rejected. Explicit selections normalize into upstream chapter order and bind immutable preview/task identity. The server selects `kind:'jmcomic',profile:'comic'`. The usual `{preview:CollectionPreview}` binds canonical album identity, source revision, worker identity, budgets and expiry. Search/preview do not download page images.
- The preview may include `jmcomic:{albumId,pageCount,maxPages?:number,chapters:[{id,title,pageCount}],selectedChapterIds,overBudget?:boolean}`. Top-level `jmcomic.pageCount` counts selected pages across all selected chapters in this task; `maxPages` is its actual enforced page budget. Each album in a batch has an independent budget. A full-album catalogue may exceed that budget and return `overBudget:true` for chapter selection; such a preview cannot create an operation/task or acquire files. Selecting fewer chapters requires a fresh preview. Source edits invalidate unaccepted previews through the existing revision check, while accepted operations retain their frozen budget on retry and publication.
- Existing `POST /api/collection/tasks` accepts the original `{requestId,previewId,contentType:'comic',createLibrary,libraryId}`. Other content types are rejected. A preview may have no files before acquisition; download completeness, actual raster files and budget facts are validated before normal publication/import.
- Task detail may include `jmcomicProgress:{completedPages,totalPages,bytes,reusedPages}`. Counters describe verified pages in the current attempt; bytes include reused images and are not network traffic. This optional observation does not change task revision, persisted `task.bytes`, publication authority or list availability while the worker is offline.
- Existing task events, cancel/retry/import retry and item/comic/page APIs apply. A confirmed canceled task may explicitly resume against the same worker operation ID and frozen plan; the executor must still accept its failed/canceled retry gate. Accepted UUID retries return the original task, including after preview expiry; conflicting intent returns 409. JMComic detail may include the validated frozen `albumId`; task lists do not expose the private request. If retry is refused, task detail can reopen a fresh preview with the original source and album ID, but the user must inspect and submit it explicitly. Search multi-selection and manual ID entry both batch at most 10 full albums through these same independent task APIs with one frozen body/UUID per item; selecting or previewing results never submits a task. Failed downloads may explicitly retry with verified page reuse bound to the same operation; this is not byte-range resume. Changed metadata, invalid images or untrusted checkpoint data cannot bypass the final manifest/publication checks.
- Imported chapter comic items use the persisted task `title` from the accepted preview exactly, while their numeric `relativePath` values remain unchanged. Rescans and bounded verification of historical published tasks repair old numeric display titles only for valid covered items, preserving item IDs and user state. No request or response fields are added.

The private worker adds authenticated `POST /v1/jmcomic/search` and optional `albumId`/`chapterIds` fields to preview/operation requests. Optional worker capability `jmcomicMaxPages` advertises its independent10000-page ceiling; the application freezes the minimum of that ceiling and the source value in the existing private `maxFiles` field. Older workers without the capability retain their advertised generic `maxFiles` ceiling. Generic source file defaults remain unchanged. Omit empty values when serializing original operation types, preserving their existing hashes and legacy full-album identity. Worker-generated progress/checkpoints live under `private-state/jmcomic/<operation-id>/`, outside media staging and root operation JSON records. Enable/configuration and dependency installation: [jmcomic.md](jmcomic.md).

## Optional UAV video plugin

The fixed optional `uav` source kind reuses collection source/task storage and introduces no separate database migration; the current shared head is7. Sources accept `name`, `enabled`, `allowPrivate:boolean` (default false) and optional write-only `uavAuth:[{host,cookie,userAgent}]` or `clearUAVAuth:true`. Omission preserves the existing session list; a supplied list replaces it. Public source objects expose only `uavAuthHosts?:string[]` for saved sessions. Sessions are immutable private snapshots bound transactionally to the source revision, reusing the existing private-reference table. Arbitrary URLs, paths, executable/header/proxy overrides and external connections remain rejected. Capability `kind:'uav'` requires the fixed Python bridge, yt-dlp and FFmpeg. Capability probing does not contact a video site.

For both fixed plugins, source POST/full PATCH stores `allowPrivate` and source GET returns it. The app injects this permission into private search/preview/operation requests; public search, preview and task bodies cannot supply it. Authorized operations may reach RFC1918, IPv6 ULA and loopback HTTP(S) on valid custom ports; public destinations remain limited to80/443. Every connection checks all DNS answers and pins an approved IP. Reserved, link-local and metadata targets (including `fd00:ec2::254`) remain blocked. Generic web collection remains public-only. Fresh searches/previews use current source permission; accepted tasks and explicit retries retain the original frozen permission. False/absent private fields are omitted to preserve historical request hashes. Both app and worker must be updated; this does not create Docker routing or DNS. See [plugin private network contract](../.trellis/spec/backend/plugin-private-network-contract.md).

- `POST /api/collection/sources/{id}/uav/search` takes `{site:'jable'|'missav'|'hanime1'|'huangguo'|'supjav',query:string,page:number}` and returns `{site,query,page,hasNext,items:[{videoId:string,title:string,duration:string}]}`. Query is trimmed and requires 1–120 Unicode characters without controls; page 0 defaults to 1, valid range 1–1000. There is no authoritative `total`. Results expose text and IDs only, without thumbnails, media URLs or credentials. Empty success is `items:[]`; transport/parser errors are failures.
- Existing `POST /api/collection/previews` takes `{sourceId,uavSite,videoId}` and fixes `kind:'uav',profile:'video'`. Jable IDs are lowercase ASCII slugs up to 200 characters; MissAV IDs are ASCII slugs containing a digit except category `dm` followed only by digits; Hanime1 and SupJav IDs match `[1-9][0-9]{0,11}`. Huangguo IDs are `huangguo-<series>-ep-<episode>` with positive decimal values and no leading zeros (series ≤9223372036854775807, episode ≤2147483647). Each ID selects one actual episode; a bare series ID is invalid. URLs and path components are not IDs. Preview is metadata-only (`files:[]`), with the original source revision, worker identity, budget, canonical content identity and expiry binding. UAV search/preview titles have a 1200-byte UTF-8 validation budget and existing worker safe-title normalization; other preview kinds retain their original limit.
- Imported UAV video item titles equal the valid accepted task title; the controlled file path remains `media.mp4`. Rescanning, retrying import or the bounded published-file verification corrects historical file-name titles in place, preserving item IDs and personal state without another acquisition. This requires the existing exact publication/version and active-item checks.
- The UAV search UI can select at most 10 canonical video/episode IDs across pages under the same source/site/options. It reads independent previews sequentially, then explicitly confirms a shared video target and submits one existing task request per row. There is no new batch endpoint: every row keeps its original complete task body/UUID for uncertain-result recovery, never resubmits accepted tasks, and treats explicit 409 `existingTaskId` as read-only navigation. Search-summary titles are not task authority.
- `GET /api/collection/tasks/{id}` may include `uavProgress:{stage,attempt,downloadedBytes,totalBytes,completedFragments,totalFragments,updatedAt}`. Stages are `resolving/downloading/remuxing/validating/ready`; attempt is the current acquisition's candidate1..7. Totals of0 mean unknown; byte totals are exact, fragment counters are bounded by20000. Live bytes are independent of final task `bytes`, revision and publication/import state. Detail uses a2-second worker read bound to the immutable operation ID/kind/hash; offline or invalid progress leaves normal durable detail without this optional field. Lists do not query each worker operation. Retry clears progress; candidate fallback increments attempt and resets counts. The UI polls active visible details every3seconds, prefers exact bytes then fragment percentage, and shows bytes without a fabricated percentage when both totals are unknown.
- Existing `POST /api/collection/tasks` takes `{requestId,previewId,contentType:'video',createLibrary,libraryId}`. Other content types are rejected. Unknown submission results retry the identical UUID/body. Actual worker-owned native HTTP/HLS acquisition, offline MP4 remux, full decode and independent manifest/publication checks must succeed before import.
- Existing task events, cancellation, retry/import retry and authenticated item/file Range APIs apply. A disabled/missing plugin or offline worker preserves existing published video playback.

Search and preview additionally accept `uavOptions?:{accessMode?:'anonymous'|'auto'|'authenticated',mirror?:string,route?:'auto'|'EVS'|'FST'|'VAS'|'LUC'|'VOE'|'TV'|'ST',resolution?:'highest'|'lowest'|'1080'|'720'|'480'|'360'}`. Empty/default values preserve anonymous access, automatic mirrors/providers and highest quality. A mirror is an exact fixed host for the selected adapter; named providers are SupJav-only. Explicit mirrors/providers never silently substitute another choice. Resolution targets select the best available height at or below the target, otherwise the lowest; unknown heights use bandwidth.

The public preview also accepts `uavUrl` for a fixed HTTPS single-video entry. Featured-site URLs normalize to their existing video IDs. Twenty legacy adapters are URL-only: `jableorg,thisav,pigav,porn5f,tube85,porn91,pornbest,javdblive,hanimexyz,porntw,pornjp,pornhk,pornhoho,pornnvr,video01,pornlulu,mien321,aapp11,seselah,xjishi`; their stable `videoId` is SHA256 of the validated canonical URL. Search on these adapters returns400. Their exact host/path rules are in [UAV access contract](../.trellis/spec/backend/uav-access-contract.md). This registers upstream compatibility parsers, without asserting live availability.

Source sessions accept exactly one bounded `cf_clearance=...` Cookie and a matching printable User-Agent per allowed host. Anonymous mode never reads or sends saved sessions. Authenticated mode requires a matching saved session; auto uses matching sessions when present, otherwise anonymous. A selected session rejected by the source does not silently downgrade to anonymous. Public search/preview reject an `auth` member inside `uavOptions`, including an empty array or null. Only the backend injects matching per-site/per-mirror `auth:[{host,cookie,userAgent}]` into the private worker request; redirects and media/embed/CDN requests do not inherit foreign-host cookies. Huangguo's anonymous playback API retains its no-Cookie behavior.

The private authenticated worker adds `POST /v1/uav/search`; preview/operation requests gain `uavSite,omitempty`, `videoId,omitempty`, `uavUrl,omitempty` and `uavOptions,omitempty`, preserving old serialized hashes when absent. Source revisions and the private preview/operation snapshots bind all selections and sessions. Accepted tasks keep their original snapshot across source edits and restarts; accepted UUID retries remain authoritative. The fixed bridge exposes `probe`, `search` and `resolve` only and never invokes the upstream queue/downloader. Deployment and fixed source/dependency identity: [uav.md](uav.md).

SupJav IDs match `[1-9][0-9]{0,11}` and select one canonical `https://supjav.com/<id>.html` video. The fixed bridge considers EVS/FST/VAS/LUC/VOE/TV HLS and then ST progressive MP4, retaining each candidate's own Referer. Private `sourceOffset`/`sourceIndex` fields only support bounded worker-side fallback; they are not accepted public search, preview or task fields and are not persisted. SupJav HLS rejects init maps/fMP4 and byte ranges. After native decryption, local TS normalization removes recognized bounded PNG wrappers before the original offline decode and duration checks.

Huangguo search expands actual episodes within a 22-second deadline and a 100-result bound; overflow is an explicit error, not a truncated successful page. Its private resolve result may include scoped CDN metadata. Only registered finite-playlist resources are relayed through the worker's authenticated proxy; each HTTPS redirect rechecks public-address policy and the original exact origin/resource header scope. CDN values and signed media URLs never enter public responses or durable task metadata. The relay does not change generic web acquisition rules.

## Capabilities and automation

These endpoints require an administrator; ordinary viewers receive403. Existing same-origin checks apply to writes. Detailed lifecycle contracts are in `.trellis/spec/backend/capability-settings-contract.md` and `.trellis/spec/backend/automation-contract.md`; user instructions are in [automation.md](automation.md).

- `GET /api/capabilities` returns `{revision,mode,editable,message,restartPending,fields,states}`. Fields include `key,label,group,type,description,value,savedValue,configured,source,overridden,options`; states include `kind,name,state,reason`. Secrets have empty values and only expose configured status. Reading does not install, connect or acquire.
- `PUT /api/capabilities` accepts `{revision:string,requestId:UUID,values:Record<string,string>,apply:boolean}` as a fixed-key patch. Supported keys: `collectionMode,comicEnabled,videoEnabled,downloadMode,downloadRoot,downloadEngineRoot,qbURL,qbUsername,qbPassword,searchMode,searchSourcesFile,sourceName,sourceURL,sourceAPIKey,workerURL,workerToken,workerReadRoot,workerAllowHTTP`. Missing/empty secrets preserve prior values; changing connection identity requires new credentials. Native desktop saves private revisions; `apply:true` responds before scheduling controlled restart. CLI/container configuration is readonly. Stale revision or reused UUID with different intent returns409. Saved, overridden, pending, connected and ready are separate facts.
- `POST /api/capabilities/check {}` checks current effective configuration and returns the same settings object. It does not apply form drafts or install dependencies.
- `GET /api/automation/target-preferences?sourceId&mode&contentType[&previewId]` returns `{preference|null}`. `PUT` accepts `{sourceId,mode,contentType,createLibrary,libraryId,revision,previewId?}` and returns `{preference}`. Modes are `register/copy/acquire/bt`; direct BT uses source `bt`. Preference fields additionally include `valid,reason,updatedAt`. The server checks actual path/type, and old accepted-request replay cannot replace newer defaults.
- `GET /api/automation/attention?state=open|resolved|all&page&pageSize` returns `{items,total,lastRefreshedAt,stale}`. Each item includes `id,entityKind,entityId,causeCode,state,acknowledged,revision,message,firstSeenAt,lastSeenAt,resolvedAt,actions`. Typed actions contain `kind,label,entityId,revision`. `POST /api/automation/attention/{id}/acknowledge {revision}` returns `{item}`; acknowledgement neither retries nor resolves the underlying fact. Failed fact reads retain prior issues with `stale:true`.
- `GET /api/automation/import-mappings` returns `{mappings}`. `POST` creates (201) and `PATCH /api/automation/import-mappings/{id}` edits (200), accepting `{sourceId,rootId,path,contentType,createLibrary,libraryId,enabled,stableSeconds,includeExisting,revision}`. Creation revision is0. Output additionally includes `id,sourceRevision,state,lastSuccessAt,lastError,nextRunAt,pendingCount,acceptedCount,updatedAt`. `POST /api/automation/import-mappings/{id}/run {revision}` returns202 `{mapping}` and requests one bounded check.

Mappings explicitly authorize an external completed directory under an existing media root. The default60-second window accepts5–86400 and requires two successful unchanged size/mtime observations. Default `includeExisting:false` establishes a baseline. This heuristic does not prove arbitrary producers have closed files. Roots are pinned canonically; changed/deleted targets block instead of silently creating libraries. Accepted counts refer to original collection tasks; only actual scanner coverage establishes import completion. Schema8 persists preferences, attention, mappings and observations and current snapshots include all four tables; offline reset explicitly supports5/6/7/8/9/10/11/12 while rejecting13, preserving recycle, album, upload and video-series rows without executing their workflows.

Subscription creation keeps the existing API. The UI's SxxExx template generates named season/episode capture and extension selection. Preview still returns `{candidates,matched}`: matched is the number of keyword matches, while each `candidate.reason` explains baseline, season/range ambiguity, duplicate releases, competing automatic rules or the remaining unique-file/episode checks. First successful source refresh establishes history and does not auto-backfill.

## Local media uploads

Uploads require an administrator and a dedicated writable root. They are enabled by default; administrators can save an immediate enable/disable preference in the frontend capability settings in every deployment mode. All control requests use strict JSON within64KiB and the existing session, origin and account-binding checks. The server never accepts a browser-supplied destination path. See [deployment and user instructions](uploads.md) and the executable [upload contract](../.trellis/spec/backend/upload-contract.md).

| Method and route | Request / response |
| --- | --- |
| `GET /api/uploads/capabilities` | Flat `{enabled,reason,chunkBytes,maxFileBytes,maxBatchBytes,maxFiles,maxConcurrency,targets,supportedTypes}` |
| `GET /api/uploads/settings` | Flat `{revision,enabled,available,reason,source}`; preference and actual readiness are separate |
| `PUT /api/uploads/settings` | Exactly `{revision,requestId,enabled}` →200 current settings; application-owned persistent hot switch |
| `POST /api/uploads/targets` | `{requestId,contentType}` →200/201 `{target}`; one managed library per type |
| `POST /api/uploads` | `{requestId,targetId,contentType,fileCount,totalBytes,title}` →201 `{upload}`, identical retry200 |
| `PUT /api/uploads/{id}/manifest/{page}` | Zero-based sequential pages, `{files:[{clientFileId,relativePath,sizeBytes,lastModifiedMs}]}`; maximum64 files/page |
| `POST /api/uploads/{id}/seal` | `{revision,manifestHash}` →200 `{upload}` |
| `GET /api/uploads?cursor&pageSize` | `{uploads,nextCursor}`; only current owner's sessions, maximum100/page |
| `GET /api/uploads/{id}` | `{upload}` |
| `GET /api/uploads/{id}/items?cursor&pageSize` | `{itemIds,nextCursor,total}`; offset cursor, maximum100/page |
| `GET /api/uploads/{id}/files?cursor&pageSize` | `{files,nextCursor}`; maximum100/page |
| `GET /api/uploads/{id}/files/{fileId}/parts?cursor&pageSize` | `{parts,nextCursor}`; maximum256/page |
| `PUT /api/uploads/{id}/files/{fileId}/parts/{index}` | Raw `application/octet-stream`, lowercase `X-Qiku-Part-SHA256`; exact frozen part length |
| `POST /api/uploads/{id}/complete` | `{revision,requestId}` →202 `{upload}`; background validation, merge and publication |
| `POST /api/uploads/{id}/cancel` | Same control fields; never deletes published media |
| `POST /api/uploads/{id}/retry-processing` | Same fields; retries a permitted recoverable processing failure |
| `POST /api/uploads/{id}/retry-import` | Same fields; retries indexing of a published batch after import failure |

`contentType` is `video|comic|novel|image`. `requestId` is a canonical UUID, reused for the same intent. Target `id` and file `id` are opaque strings. Manifest digest is SHA256 of entries sorted by `clientFileId` in UTF-8 byte order, each UTF-8 encoded as `clientFileId + NUL + relativePath + NUL + decimal(sizeBytes) + NUL + decimal(lastModifiedMs) + LF`. Send lowercase hexadecimal. A retry cannot change its intent, page or sealed digest. Unsafe paths, case/Unicode collisions, unsupported formats and mismatched declarations are rejected.

Upload settings use a string revision and a boolean enabled. Source is `default`, `deployment` or `saved`; an existing saved preference overrides the initial `NAS_UPLOAD_ENABLED` fallback (default true). The native automatic root is `<canonical DataDir>-uploads`; the default Docker deployment uses a separate persistent `/uploads` volume. Explicit root configuration still requires a pre-existing dedicated directory. No schema migration is added by these settings. Stale revision and reused requestId with changed intent return409; unknown results must retry the exact original body. Disabling preserves acknowledged parts, upload states and published media; enabling resumes eligible processing. The separate upload settings API does not grant CLI/Docker permission to modify desktop-owned `/api/capabilities` host configuration.

Upload facts include `id,contentType,title,targetId,libraryId,state,stage,importState,revision,fileCount,totalBytes,confirmedBytes,chunkBytes,expiresAt,error,itemIds,itemCount,createdAt,updatedAt`. Inline `itemIds` contains at most100 IDs; use the items endpoint to read all actual covered IDs. Transmission states are `manifesting,receiving,processing,publishing,published,failed,blocked,recovery_required,cancelling,cancelled,expired`; import states are `pending,queued,scanning,imported,failed`. `confirmedBytes` records durable part acknowledgements. `published` does not mean indexed: only actual scanner coverage returns `importState:imported` and the corresponding `itemIds`.

Default chunk size is8MiB, including one-part small files; current sessions freeze this size. The browser permits two sending requests across its queue and rehashes all acknowledged parts after source reselection. Only the exact binary route has the larger body budget and180-second read deadline. Common errors:400 malformed fields/indices,409 conflicting intent/revision/state,415 incorrect binary type,422 hash/length/content failure,429 concurrency/session limits,503 unavailable root and507 insufficient capacity. Async processing failures are durable upload facts. All original readers and scans share the publication gate, including when uploads are later disabled.

Schema11 adds five STRICT upload tables. Current snapshots include their ledger, while uploaded bodies remain on the separately backed-up upload volume. Offline account maintenance explicitly validates heads5–12 and preserves upload state without running its workers.

## Release boundary

Deliver five content workflows, including music. Large-file direct playback/Range is required. The player does not provide HLS delivery, live remux or hardware acceleration; the optional UAV acquisition adapter separately supports finite native HTTP/HLS download with offline MP4 remux and validation. Audio transcoding, playlists/lyrics, CBR/PDF and AI remain optional later capabilities, and the UI must explain unsupported audio/video formats rather than silently pretend they work. No fabricated demo records appear in real libraries.

### Download runtime settings

`GET|PUT /api/collection/settings` proxies the authenticated worker `/v1/settings`. `DownloadLimitFields` is the authoritative66-field integer/switch catalogue; ranges, defaults, groups, units and Chinese explanations are returned by GET. Save a complete map with current revision and canonical UUID. Reject unknown/duplicate/null/noninteger fields, invalid linked budgets, stale revision and changed UUID reuse. Settings remain within64KiB; `POST /api/collection/previews` and worker previews/operations may use the configured `jmInputBytes` up to1MiB. Search/page/result limits and the previously documented numeric defaults follow current settings; protocol/identity/integrity restrictions remain mandatory.

Save atomically persists before activation. Existing JMComic/UAV phases safely stop and resume the original operation without consuming manual Attempts. `applying` is the count of phases awaiting transition, not import success. New capabilities include optional `downloadLimits`/`settingsRevision`; operations may add independent `executionBudget` without changing OperationRequest/hash. Published tasks retain the effective budget for future access after settings decrease. Unaccepted previews require the current setting revision; accepted UUID reconciliation is preserved. Detailed contracts and verification: [download runtime settings](../.trellis/spec/backend/download-settings-contract.md).
