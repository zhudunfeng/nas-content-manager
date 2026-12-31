# Frontend application contract

## 1. Scope / Trigger

Automatic comic grouping and chapter/version navigation additionally follow the [Comic series contract](../backend/comic-series-contract.md). Only the comic category uses the server's mixed item/series projection; original Item endpoints, favorites, private albums and chapter-local progress retain their semantics.

Comic details show the public series membership alongside the private album picker. Administrators can search and select a same-library series in the original dialog and append the current item as a chapter. Reconcile uncertain writes with the original chapter endpoint, and refresh the comic projection after confirmation. The JMComic dialog resolves its target before requesting incremental preview; display chapter exclusions and invalidate unsubmitted selections when the target changes.

Applies to `web/**`, new API consumers, reader behavior, and responsive/theme changes. The app is a media library called 栖库, not a marketing site or an analytics dashboard.

## 2. Signatures

- `api<T>(path: string, method: string = 'GET', body?: unknown, signal?: AbortSignal): Promise<T>` in `src/api.ts` prefixes `/api`, sends same-origin credentials, and raises `ApiError`.
- `errorMessage(error: unknown): string` supplies readable errors; `isAbort(error: unknown): boolean` distinguishes intentional cancellation.
- `validNewPassword(password: string): boolean` and `newPasswordHint: string` in `src/password.ts` define validation for setup and a changed password, with a Chinese accessible hint; keep them consistent with Go `auth.go`. Login and current-password reauthentication retain legacy compatibility.
- DTOs are defined in `src/types.ts` and follow `docs/api.md`.
- `UserRole = 'admin' | 'viewer'`; `FamilySharing.vue` owns the bounded admin-only account/grant form. `session.ts` provides `sessionGeneration()`, `bindSessionUser(id)`, `sessionUserID()`, `invalidateSession()`, `assertCurrentSession(expected)` and `broadcastSessionChange()`.
- `PasswordInput.vue` accepts a required string `v-model`, optional `disabled: boolean` (default false) and `secretLabel: string` (default `密码`); forwards remaining native input attributes/events to the actual input.
- Development API entry points are `/api/**` and `/healthz` on the Vite origin (normally `NET_URL_0009`); `web/vite.config.ts` forwards them to `NET_URL_0002` while preserving the original browser Host.
- Collection DTOs, bounded batch constants and safe state/action labels are in `src/types.ts` and `src/collection.ts`. `CollectionCenter.vue` owns collection views and delegates one native dialog at a time.
- Download views use `DownloadCenter.vue`, `AddDownloadDialog.vue`, `DownloadDetailDialog.vue` and the typed multipart helper in `api.ts`; see the backend download contract for upload/selection budgets and publication behavior.
- `ReaderDialog.vue` owns media/reading sessions. `LibraryDialog.vue` selects already mounted directories. `DialogShell.vue` owns the native modal lifecycle and focus restoration.
- `ComicPageImage.vue` receives `page: ComicPage`, `total: number` and `eager: boolean`, and emits `loaded`/`failed` only for its current node. `enqueueComicImage(request): ComicImageTicket` in `comic-image-queue.ts` schedules native image requests with a device-configured concurrency from 1–3, defaulting to 1; tickets support priority changes and cancellation. The queue starts explicit current-page requests before near-viewport requests. Lowering the limit does not abort started browser requests, which retain their slots until actual load/error. Unmounted active nodes suppress business callbacks and clear their source only after settlement.
- `fetchEpub(url: string, signal: AbortSignal): Promise<ArrayBuffer>` and `sanitizeEpubSection(output: string, section: Section): void` isolate the one bounded full-book download workflow.

## 3. Contracts

- Administrators reach `#content-tasks` from the existing desktop content-management navigation or the mobile More dialog. The route mounts only for administrators. Filter and paginate the persisted content task projection, cancel superseded requests, and pause polling while hidden. Keep a stale result visibly marked on refresh failure. Selection or recovery opens the existing task and uses its existing authorization and revision controls. The single-result shortcut reopens through the authorized media reader. Multi-result shortcuts land at the original task's imported items.

- `ComicSeriesPanel.vue` uses `detail.series.coverUrl` in the work header. The API derives it from the first readable chapter in the complete directory and that chapter's preferred version. Chapter searches, empty search results and pagination keep the same cover unless the refreshed summary changes its URL. Show a placeholder if the image cannot load and keep the chapter controls available. The reader directory hides the cover with the rest of the work header.

- Original-file saving follows [Browser download contract](./browser-download-contract.md): large files use bounded sequential Range and local writable streams where supported; smaller files and unavailable capabilities use native download management. Keep the per-request SQLite snapshot independent.

- Personal comic/video/image albums follow [Media album contract](../backend/media-album-contract.md). `MediaAlbums.vue` owns `#albums` list/member/single-modal flows; `ItemAlbumPicker.vue` embeds same-type selection and inline creation in existing item details. Both roles retain this personal navigation. Bind requests to the account generation and cancel superseded requests; uncertain writes require read reconciliation. Reuse `DialogShell`, `MediaCard` and `ReaderDialog`, and pass the current album page to image previous/next. Do not substitute the main library results or nest native modals.
- Image cards and details use the same authenticated `Item.coverUrl`; the full-size viewer uses the separate original-file preview variant. If decoding an image detail cover fails, show the inline placeholder and clear that state when the details cover URL changes. Verify the actual decoded image dimensions for all three views: a generated SVG placeholder also fires a successful browser `load` event.

- Administrator content deletion, `RecycleBin.vue` and `RecycleSettings.vue` follow [Content recycle](../backend/recycle-contract.md). Settings mount on both administrator settings and recycle pages, persist revisioned days1..3650 through SQLite, explain new-entry-only expiry, and read back conflict/unknown outcomes before another edit. The settings card is the authoritative retention display; delayed list responses must not overwrite it with older days. Preserve session cancellation, native confirmations, safe cancel focus and per-item clear-failure reporting.

- The administrator `UploadSettingsCard.vue` owns the app-persisted local-upload switch through `/api/uploads/settings`; do not expose or submit an image pixel budget. Freeze the switch with the original revision/request ID after an unknown save result. Uploads no longer parse image dimensions or decode bodies; readers and thumbnails retain their own processing boundaries.
- The administrator's `LocalUploadCenter` ships with the page entry and mounts only when first opened. Opening the dialog immediately displays capability-check progress while `GET /api/uploads/capabilities` runs. A fresh check clears the previous capability result. Timeout after ten seconds and ordinary request failures provide a retry in the same dialog. Closing cancels only that check, and reopening starts a fresh one. The confirmed same-page upload queue stays mounted until the account changes.

- Use Vue composition state and computed values; no extra global state framework in v1. Keep server state authoritative, requery after mutation, and persist personal state through APIs.
- Administrator background-job polling in `useLibraryWorkspace` uses one single-flight request and schedules each next check after the previous check completes. Poll at 10 seconds while any job is queued or running and 30 seconds while idle. Periodic active checks read only `/jobs`; when the last active job ends, refresh libraries, stats, and the currently refreshable catalogue once. Clear the timer and abort an in-flight job read while the page is hidden, then check immediately when it becomes visible. Explicit job actions retain their immediate metadata refresh.
- Family sharing follows [the backend contract](../backend/family-sharing-contract.md). Only admins mount global libraries/jobs/collection/downloads/settings/backup management. Viewers retain content navigation, own-account security and granted-library counts, with an explicit no-grants empty state. Admin account creation defaults to viewer/no grants; primary-ID1 role/disable controls are disabled; edits carry the original revision and uncertain/conflict writes require a fact refresh rather than replay.
- Every logout/expiry/login invalidates the account generation and clears all account-derived lists, filters, stats, dialogs, errors and polling. `api`, `apiMultipart`, EPUB fetch and reader progress capture the generation and the public page-bound `X-Qiku-User-ID`; after every async boundary, stale success/401/network failures become aborts without touching a newer session. Reader invalidation aborts in-flight saves, drops queued snapshots and prevents unmount/pagehide final saves for the previous account; normal close still flushes the final snapshot. Device theme/font preferences remain device-wide.
- Cross-tab `qiku-session-change` storage events contain only a random event stamp. On shared-Cookie change other tabs clear the old UI and await explicit login. No local/session storage credentials or account business-state cache. The server binding header check remains necessary when storage events are delayed/disabled; the header is not authentication. Every newly added API/reader fetch must preserve these boundaries.
- Development proxy entries must use explicit `{ target: 'NET_URL_0002', changeOrigin: false }` objects for both `/api` and `/healthz`, with Chinese comments for each option. Vite's string shorthand enables `changeOrigin: true`, rewriting Host to the backend port while leaving Origin at the frontend port; the backend then correctly rejects an apparent foreign-origin mutation. Preserve Host, Origin, Sec-Fetch-Site, cookies, method and body together. Never fix this mismatch by rewriting/removing Origin, allowing arbitrary CORS, disabling backend CSRF protection, or trusting forwarded headers in the backend.
- `ApiError.status === 401` dispatches `session-expired`. Auth failure returns to login; never silently keep a dead session displayed as active.
- Validate new credentials on setup (`status.setupRequired`) and the account password-change form as 10–72 characters exclusively from U+0021–U+007E (equivalent UTF-8 byte count via `TextEncoder`) with all four ASCII classes `A–Z`, `a–z`, `0–9`, and printable punctuation (U+0021–002F / U+003A–0040 / U+005B–0060 / U+007B–007E). Reject Chinese, fullwidth characters, whitespace, controls and emoji even alongside all required classes. Do not trim/truncate passwords or change confirmation matching. Link the visible `newPasswordHint` to each new-password input with `aria-describedby`; keep this complexity rule and hint off login/current-password reauthentication so existing accounts, including Chinese passwords, remain usable. The backend remains authoritative.
- Use `PasswordInput` for authentication/confirmation passwords and masked external API credentials. Each field starts hidden, toggles only its own `password`/`text` type, and resets to hidden when cleared or remounted. Key the external credential component by service so switching service restores masking even when the old value is already empty and assigning the same empty string cannot trigger a watcher. Preserve model, validation, autocomplete, hint association and submission values. Associate visible labels through input `for`/`id` without enclosing the toggle button in the label. The local SVG toggle uses `type=button`, a Chinese action label/title and `aria-pressed`, follows disabled state, retains visible keyboard focus and a 44px target, and reserves input padding. Do not store/log visibility or credential values, fetch saved credentials for reveal, or submit on toggle.
- `AccountSecurity.vue` mounts only within the existing settings layout. Keep separate accessible forms for password change and revoke-others; use `current-password` autocomplete for current/reverification inputs and `new-password` for new/confirmation. Current-password validation checks at most 72 UTF-8 bytes without adding complexity or nonempty requirements. Clear every temporary password and restore masking after a completed request, on leaving settings and on unmount, including errors; never persist these values. `clearSecrets()` advances a local `secretReset` key shared by the four input component keys: an already-empty field may have been revealed, so assigning `''` again does not trigger its model watcher and cannot alone restore masking. Keep IDs, labels and hint associations on the recreated native inputs.
- Account session reads use one `AbortController` and a generation guard. Refresh starts at the first raw batch; manual continuation replaces the current bounded batch, without infinite accumulation or automatic empty-page chasing. The actual current session is separately pinned by the DTO. Keep list errors independent from mutation errors; display random-ID order and client-category limitations rather than claiming recent-login ordering or trusted devices.
- Account sensitive writes share one busy state. Disable competing password/revocation operations, cancel stale reads and requery after successful non-current revocation. A successful password change/current revocation clears secrets before emitting App's existing session-cleanup event. Conflict409 performs only a read refresh; unknown network outcomes offer read-only confirmation, never automatic mutation replay. `ApiError.retryAfterSeconds` accepts only integer 1..300 from `Retry-After`; it is a display hint, not a retry timer.
- Reuse `DialogShell` for current-session revocation and explain the logout consequence. Native modal tests must prohibit focus on page background controls and confirm Escape restoration. Chromium may legitimately move Tab focus to browser chrome (`document.hasFocus() === false`, active element `BODY`); do not mistake that for interactive background focus or rewrite the shared dialog to satisfy an incorrect test.
- Abort superseded list/reader requests, debounce search, preserve the list position when closing a reader, and clear timers/observers/media on unmount.
- Video follows [Video playback contract](./video-playback-contract.md): `VideoPlayer.vue` owns native/MSE transport and controls, while `ReaderDialog` owns the original progress queue. Native video/audio use `/api/items/{id}/file`, `preload=metadata`, and direct browser byte requests. FLV/TS/M2TS may load a bounded-buffer MSE transmuxer on demand; sequential TS and unindexed FLV must not overwrite saved progress. Never fetch full audio/video into Blob/ArrayBuffer. Music uses the shared Item `duration` and optional cover; format support is determined by the browser.
- Video/music use seconds, comics zero-based pages, TXT zero-based paragraphs, and EPUB CFI in `Progress.locator`. Preserve these units across UI/API. Media progress must not be written before metadata restoration is complete; early close/error cannot overwrite a saved position with zero. Closing must pause, clear src, and release the player.
- Comic reading starts in continuous mode unless a chapter continuation explicitly supplies a reading mode. Continuous reading defaults to 300 pages per group. Its labeled numeric toolbar setting accepts integers 1..1000, keeps an edit draft separate from the applied size, and reports invalid input beside the field without changing the active group or saved preference. Persist only this device preference in localStorage; missing/invalid values fall back to 300 and unavailable storage must not prevent reading. Changing the size retains the current zero-based book page and selects its containing group.
- Keep the comic size draft a string by explicitly reading `HTMLInputElement.value` in the input handler. Vue implicitly coerces `v-model` on `type="number"` to a number even without `.number`; a `ref<string>` declaration does not prevent that runtime conversion. Safe storage reads and writes must cover all preferences initialized by the reader, including font size, line height and paper color.
- Continuous previous/next actions and disabled states use the current group start, not the visible page changed by scrolling. Disconnect obsolete progress observers before changing groups, mode or size; reject stale callbacks/async navigation, then restore the intended page and observe the new DOM. Preserve lazy image loading and the existing account-generation progress boundary. Each page number belongs at the actual image's lower-right edge in single/double/continuous and RTL layouts; a 50%-width double-page slot is not an image anchor. Use readable semantic theme colors and avoid a second live announcement of the image alt page number.
- Explicit comic navigation retains its target until trusted vertical wheel/touch, scrollbar or scrolling-key intent. Programmatic scroll events and lazy-image layout changes must not replace that page. Image loads realign the target after `nextTick`, merging work into one animation frame; after user scrolling, derive progress from actual visible geometry and recognize the last short image when the body reaches its end. Cancel pending frames on new navigation, close and account invalidation.
- Comic image requests use a separate budget from group DOM size. Observe images against `.reader-body` with a 600px vertical preload margin; only near images or the explicit current page enter the shared queue, which defaults to one active request and supports a device-local limit of one to three. Assign the original same-origin URL directly to the actual `img` only after admission, forcing eager loading at that point so native lazy loading cannot hold the slot without starting. Do not prefetch into another Image/Blob. Cancel queued nodes on unmount; an active detached node retains its native listeners until real load/error before freeing the slot, suppressing obsolete business callbacks. Loaded-placeholder state belongs to the actual node; metadata retry replaces the node and reads it again. Native `loading=lazy` alone does not enforce the server's four-reader limit.
- On viewports at most 700px wide, or in landscape at most 540px tall, the comic-only toolbar starts collapsed. The native 44px “展开阅读工具栏/收起阅读工具栏” button lives in the existing reader header row and announces its state via `aria-expanded` and `aria-controls`. The collapsed group takes no space and excludes the reading settings, chapter controls and any open chapter directory from focus; close, content errors, current page and the footer's previous/next remain available. Desktop keeps the original controls visible without a disclosure button. The disclosure state belongs to the mounted reader only.
- Opening and closing the comic toolbar changes available height, not the loaded pages, chapter directory state or saved page. While only the layout changes, continuous progress stays at the current page until actual scroll intent inside the focusable reading body or explicit navigation. Keyboard activation in the header/toolbar is not a body scroll. Keep expanded controls in a bounded scroll region; at viewport heights 500px or less the reading settings stay on one scrollable row, with usable body height even when the error/info panel is active.
- Normal progress saves allow one in-flight request and one latest pending snapshot; merge intermediate positions instead of accumulating a Promise per event. Each write has a four-second timeout. Close releases the media immediately, then awaits the in-flight and latest final save. `pagehide` starts a keepalive request immediately, without waiting for the queue; unloading remains best effort, without a server-side ordering or delivery guarantee.
- EPUB uses a dynamic local import, scripts disabled, sanitized sections, restrictive CSP, and archive preflight limits: 64 MiB download, 5000 entries, 32 MiB/entry, 256 MiB expanded total. No untrusted content may request application endpoints or remote resources.
- ZIP preflight selects the last EOCD signature and requires its comment to end at EOF, both disk numbers to be zero, both entry counts to agree without ZIP64 sentinels, and `centralOffset + centralSize === eocdOffset`. Walk the actual directory byte boundary, not the untrusted declared count; check each record boundary, actual count, encryption/size limits, and non-overlapping local header/data ranges before JSZip.
- `fetchEpub` awaits native streaming inflation of every entry before JSZip. Count actual bytes against the declared, per-entry and aggregate limits without retaining expanded output; feed at most 1 KiB compressed chunks, yield and propagate cancellation. A browser without safe raw-DEFLATE streaming gets an explicit unsupported message, with no unbounded fallback. JSZip only checks size mismatch after emitting output and cannot provide this resource boundary alone.
- EPUB binary input uses `book.open(buffer, "binary")`; `"epub"` selects a URL path and can incorrectly fetch SPA HTML. Keep the rendition host mounted while the async book load is busy, and bound parsing with an abort-aware timeout.
- `fetchEpub` must dispatch the same `session-expired` event as the API client on HTTP 401.
- Keep library/stat/job load failures separate from list results. A successful list request cannot erase a metadata error or turn unavailable metadata into an empty-library success state.
- Directory browsing aborts the previous request and only accepts the latest request result; disable submission while it loads.
- Use text interpolation for titles/TXT; never `v-html` raw content. Media URLs come from the same-origin backend.
- Theme values live in semantic CSS variables. Dark graphite/teal and light neutral/teal; system fonts and SVG icons are local. Respect reduced motion and visible focus.
- Desktop has sidebar/global search; mobile has at most five primary bottom entries (home/video/music/image/more). The native More dialog exposes all content types and management with focus restoration. Music cards/artwork are square, keeping the existing semantic theme and local icons. Readers are immersive, maintain usable touch controls, and do not leave background scroll unlocked.
- Empty/loading/errors are distinct, with explicit actions. Do not create fake records to make a new library look populated.
- `ViewName` may include downloads; `ContentType` stays the five existing media types. Download center is in the desktop sidebar and mobile More dialog. Keep the five mobile bottom entries.
- Download status/transfer/import are independent; offline views label old snapshots and suppress live speed/ETA claims. Selection uses actual engine file IDs and manifestVersion. Do not enable confirmation until the entire paginated selectable manifest has loaded; clear it on version changes. Confirmed selection is locked. Every add/action retries with its original requestId, and optimistic actions include revision.
- Poll with one in-flight request, schedule the next after completion, abort on unmount/filter changes and discard stale responses. Detail and list requests must not overwrite newer data. Return imported Item objects through the existing reader lifecycle rather than adding another media player.
- Restored management/download hashes must wait for the app session before privileged metadata/settings requests. Disabling downloads stops mutations and engine coordination but still loads local historical tasks and read-only details.
- `TorrentSearchDialog.vue` uses the typed Torznab DTOs and manual submission, aborts superseded requests and rejects late responses. Distinguish unconfigured, initial, empty, partial failure, all failed and expired states; sort/page the bounded snapshot locally (20 rows/page). Unknown numbers remain unknown. Use text interpolation, never links or HTML from a source. See the [torrent search contract](../backend/torrent-search-contract.md).
- Selecting a search result first unmounts the search modal, then opens `AddDownloadDialog` after `nextTick`. Its optional `searchResult` prop sends only `searchResultId` through the original confirmation flow. Preserve the requestId on retry and reset it on result/type/library changes. Engine offline allows searching but disables adding with a reason. Do not nest native dialogs or add mobile navigation entries.
- `EngineStatusCards` and `EngineSetupDialog` distinguish helper availability, resource presence, runtime and actual app readiness. See [engine bootstrap contract](../backend/engine-bootstrap-contract.md). No GET/open action installs engines. Never preselect qB notice; persist exact requestId/revision across uncertain POST retries. Clear task events/cursor atomically when task ID changes; a404 clears a stale recovery ID. Layer progress needs a real denominator, never an overall percentage. Search→engine management closes the first native modal before opening the next; retain focus restoration, one in-flight polling request, hidden-page pause and stale-response guards.
- External connection uses three main steps: select service → enter address/credential → test connection. No API-version selector; optional completion-directory mapping stays folded. `CollectionExternalPanel.vue` owns one native management dialog and shared confirmation/action recovery; `CollectionMoviePilotWorkflow.vue` is embedded in it. Preserve the external application entry and independent completed-directory preview/import.
- Fixed component deployment is embedded in the same source dialog: connect existing or deploy → unchecked storage notice → actual task progress → first configuration → prefilled API connection. Keep container readiness separate from API connectivity, retain UUIDs after lost responses, reject late service responses and never add a nested modal/form. NET_HOST_0023 configuration entries require a local host browser; remote users get forwarding instructions. See the [component deployment contract](../backend/collection-component-contract.md).
- Render only capabilities returned by the server. MoviePilot basic subscriptions and exact3.2.8 six-stage workflow are distinct. Search metadata then releases, explicitly confirm a download/subscription; never perform write operations merely by opening the panel. Only opaque server choice IDs go into workflow mutations. Changing file, target, TMDB ID or media type clears the old plan and scrape confirmation. Accepted actions invalidate consumed choices.
- Organization exposes only `organizeAllowed===true` targets and previews fixed copy without automatic scrape. Scrape requires a separate unchecked overwrite acknowledgement. Label refresh as “刷新 MoviePilot 媒体库索引” and explain that it syncs configured media-server indexes, without implying Emby/Plex filesystem scan or local NAS import. Keep external receipt, external completion and local import separate.
- Keep one stable UUID for the same pending intent after a lost response. An uncertain action offers read-only reconciliation or explicit external-check acknowledgement recorded as `unconfirmed`; never relabel it succeeded. Actual HTTP503 retains old lists as snapshots and remains distinct from empty success. Stale revision409 requires reopening/reloading, without dispatching the obsolete confirmation. Download state labels accept controlled Chinese values; unknown states retain explicit pause/continue choices.
- When collection creation returns `409` with a valid `existingTaskId`, unmount the submit dialog and read/open that original task. The new request UUID remains unaccepted and must never be aliased, retried, cancelled or emitted as `created`. If reading the original fails, retain the ID and offer read-only reread; batch rows with this response are marked existing and excluded from resubmission. Other `409` responses omit this navigation path.

### JMComic advanced flow

Each search result in `CollectionJMComicDialog` exposes **查看封面** alongside
**选择并预览**. Search and pagination return text and IDs without prefetching
covers. On explicit action, fetch one image from the current source and album
ID, independent of download targets, selection and preview state. Reuse the
single open cover panel and its inline retry. Cancel a pending result cover on
search, filter or source changes, paging, mode changes and dialog closure.
Keep the existing preview-bound cover for manual and batch downloads.

`CollectionJMComicAddressFields` is embedded in the source dialog. Populate all
six address categories from saved `jmcomicAddresses` or the server's
`jmcomicAddressDefaults`; default API discovery and image auto-update are on.
Keep editable configuration separate from `jmcomicAddressStatus`, which shows
actual API/image candidates and update time. Explicit refresh uses the saved
source, is disabled for unsaved edits, and must not overwrite the draft. Preserve
the last successful observation on error; reject late source/session responses,
cancel on unmount and clear account state. No GET/open action triggers discovery.
Source toggles preserve address configuration. Reset affects only the draft,
and saving applies to new searches/previews while accepted tasks remain frozen.

`CollectionSourceDialog` exposes the JMComic-only `jmcomicMaxPages` numeric
setting, labeled in Chinese with an explanation that it limits the sum of
selected chapter pages per task. New defaults and maximum use current download settings (`jmDefaultPages`/`jmCataloguePages`), initially1500/10000; save through
source CRUD and populate the saved value on edit. Clear hidden page settings on
type changes; other kinds must not submit this field. Full PATCH enable toggles
preserve it. Preview shows server `jmcomic.maxPages` as the actual enforced
limit, including a lower legacy worker ceiling, and never treats a local source
value as authority for task submission. An edit requires a fresh preview;
accepted/uncertain submissions retain their frozen bodies and UUIDs.

`CollectionJMComicDialog` keeps one native modal. Search exposes fixed `orderBy`
and `time` enums from the backend contract; filter changes abort old requests and
clear results. Retain legacy query/page defaults. Do not expose ignored categories.

Search uses native labeled checkboxes and an in-memory selection of at most
current `batchItems` (initially10) albums, deduplicated by album ID. Pagination and a
same-condition refresh preserve selection. Keyword/filter/source changes clear
it; source revision changes or disabling/removing the selected source also
invalidate unsubmitted state. Closing/account unmount clears it without storage.
Show count, select-page, clear and a bounded cross-page summary with per-item
removal. Disable select-page with an explanation if all remaining page entries
would exceed the limit; never silently truncate. Keep 44px controls and text-only
long titles. `previewSearchSelection(): Promise<void>` sends only selected IDs
through existing `previewBatch()`; it does not create tasks. Keep single-album
chapter selection available independently.

Direct page navigation uses the same search intent and keeps the previous results
and selected IDs during loading or on an invalid/failed/empty destination page.
Bound the page by `searchPages` and optional `totalPages`; use explicit positive
integer input with a numeric keyboard, preserve focus on request, and do not
submit an intermediate page. Reset pagination and feedback when the search changes.

Single and batch previews offer an explicit cover disclosure, with at most one
expanded image. Opening it uses the authenticated preview route; hiding, replacing
or expiring the preview, source/mode changes and unmount cancel and discard it.
Show loading and retry inline, accept only bounded JPEG data, and never put cover
success or failure in the download eligibility or submission body.

Preview metadata includes chapter IDs/titles/counts and selected total. Any chapter
change invalidates the confirmation preview and requires another server preview.
Show an over-budget catalogue read-only and disable task submission; selecting a
smaller subset must still obtain a fresh preview. Never submit chapter choices
through `/tasks` or treat local totals as download authority.

Batch accepts at most 10 unique numeric full-album IDs, uses bounded sequential
preview/submission and shows each result. Freeze an independent complete task body
and UUID before each submit; unknown transport/5xx outcomes retain that body and
lock source/target/mode. Retry it even if preview expired before refreshing any
preview. Keep accepted tasks visible without immediately closing the whole batch,
and never resubmit them. Closing tells users to reconcile in the durable task list.

Source invalidation advances a separate preview generation. Both late success
and late error must be ignored, and an obsolete sequential preview loop must
stop. In a partially frozen batch, invalidate only rows without a frozen input;
preserve original body/UUID and accepted/existing task navigation. Do not abort
or rewrite uncertain task submissions when source metadata refreshes.

Task detail may show a native `<progress>` with verified pages, bytes including
reuse and reused-page count. No invented network speed or ETA. Preserve existing
download/publish/import states, abort/poll lifecycle and optional-worker fallback.
Test real application flows separately from intercepted UI-only failure/expiry
responses, at 375/768/1024/1440 widths in both themes.

### UAV search batches

`CollectionUAVDialog` uses the same `collectionBatchLimit` (10) for in-memory
cross-page search selection. Keep canonical episode/video IDs under one source,
site and option set; titles in the selection are display summaries, while accepted
preview/task titles remain authoritative. Preserve same-query refresh/pagination,
clear unsubmitted selections on query/source/site/mode/access/mirror/route/quality
changes, and never silently truncate a select-page action that exceeds the limit.

Preview selected videos sequentially without creating tasks, then explicitly
confirm one shared video target and submit each row through the existing APIs.
Keep the dialog open on `created`; only `open-task` navigates to durable details.
Each row freezes its complete request and UUID before sending; accepted rows never
resubmit, uncertain rows retry the same body even after expiry, and explicit 409
duplicates only read the original task. Source refresh must reject late preview
success/error and stop obsolete loops while retaining frozen rows and their
results; invalidate only the remaining unsent previews. Preserve single-video
search and URL entry, existing session guards, exact options and native modal.

### UAV task progress

`CollectionTask.uavProgress?:CollectionUAVProgress` is a detail observation with
`stage`, `attempt`, `downloadedBytes`, `totalBytes`, `completedFragments`,
`totalFragments`, `updatedAt`; see the backend UAV contract for field bounds.
Keep final task bytes separate. Use the existing batch “查看任务” and task-list row
to open the same detail; do not start a poll for every list/batch row.

Validate safe nonnegative integer counters, attempt1..7, fragments≤20000,
completed≤total, downloaded≤known total, fixed stage and a finite UTC ISO timestamp.
Prefer exact byte percentage, then exact fragment percentage; if both totals are
zero show downloaded bytes and unknown total. A native indeterminate progress is
allowed only during acquiring/downloading with a healthy query. Existing task
state always overrides the observed stage; terminal/recovery/publish/import states
retain static last statistics and never claim the task was imported from100%.
Hide old progress during queued/dispatching/retrying states.

Reuse existing single-flight foreground polling (active3s, terminal10s), hidden
pause, abort/unmount cleanup and revision guard. Query failure keeps a clearly
marked previous snapshot; successful200 without progress removes the old meter
and explains that progress is unavailable. Preserve JMComic and BT controls.

## 4. Validation & Error Matrix

Collection adds overview/sources/subscriptions/candidates/tasks without adding a sixth mobile navigation entry. Keep query failures independent from successful empty data. Show actual worker/tool readiness; registration roots and worker copy roots are distinct. RSS secrets are write-only. Automatic subscriptions require explicit authorization and complete deterministic rules. Web batches contain at most ten independent sequential previews/submissions; retain each accepted task and retry only failed entries with their original immutable plan and UUID. Never accept tool arguments or cookies in the UI.

Collection acquisition and import states remain separate; only server item IDs enable media navigation. `retry_import` must never be described as re-downloading. BT selection/actions jump into the existing download details, and imported media returns through App's shared detail/reader lifecycle. Unmount the current native dialog and await `nextTick` before opening another. Guard delayed dry-run responses from creating nested dialogs. Pause polling while hidden and retain higher revisions when list/detail responses overlap.

`CollectionTaskDialog.vue` displays the complete server `CollectionTask.id` under
the task title with the label “任务 ID”. Keep it selectable and allow wrapping on
narrow screens so error reports can include the exact task identity. Preserve
the ID when detail reads fail and the previous snapshot remains visible.

Collection task retry includes explicitly canceled non-BT tasks and keeps the
original operation identity. JMComic detail may show only its validated
`albumId`; after a failed retry, “重新预览漫画” closes the task dialog before
opening the existing JMComic dialog with the same source ID and album ID. Keep
the original source selected even when it is unavailable, explain that state,
and require an explicit preview and submit. Opening the dialog never creates a
new task or silently switches to another source.

| Condition | Behavior |
| --- | --- |
| setupRequired | Create first administrator; then offer directory selection |
| New password missing any required class, outside length limits or containing anything outside U+0021–U+007E | Show `newPasswordHint`; do not submit setup |
| Existing-account login with a password that fails new complexity | Send original password to login; let stored-hash matching decide |
| Password/credential reveal or hide; clear or reopen | Toggle only the selected field without submitting; clear/remount restores hidden state, disabled blocks editing and toggle |
| Request failure | Chinese error and retry/action; do not silently show empty success |
| Same-origin mutation through the Vite development proxy | Preserve browser Host and Origin; return the backend route's normal status, without a false cross-site 403 |
| Foreign Origin, another frontend port in Origin, or Sec-Fetch-Site=cross-site through the proxy | Preserve rejection: backend returns 403 with the Chinese cross-site error |
| Obsolete aborted request | Ignore its error, do not overwrite current data |
| JMComic empty search selection / full 10-album selection | Disable preview when empty; at the cap still allow deselecting existing entries |
| JMComic source revision/availability changes during preview | Clear selection and unsubmitted preview; ignore late success/error and stop obsolete preview loops; preserve frozen task input |
| UAV empty selection / 10-video cap / page exceeds remaining slots | Disable empty preview and additional selections; keep deselection available; reject whole-page selection without silently truncating |
| UAV row preview fails or expires before its first submission | Keep other rows usable; require a fresh preview only for that unsent row |
| UAV batch response is lost after server acceptance | Retain the complete `CollectionTaskInput` and UUID; retry only uncertain rows, including after preview expiry |
| UAV duplicate returns explicit 409 `existingTaskId`, but reading that task fails | Retain the original task ID and offer read retry; never POST the unaccepted new plan again |
| UAV totals unknown / only fragment total known | Show bytes and indeterminate meter / labeled fragment percentage; never use estimated byte totals |
| UAV detail query fails / succeeds without progress | Mark prior snapshot / remove old meter and explain unavailability |
| Wrong current password on account mutation | Keep the actual login on HTTP400, show its field error and clear all temporary password inputs after the request |
| Account credential conflict409 | Clear secrets and refresh only read state; do not automatically repeat a sensitive write |
| Account reauthentication429 | Show bounded `Retry-After` seconds when present; no automatic retry or persistent secret timer |
| Password change/current-session revocation succeeds | Clear secrets before invoking App's existing session cleanup and show the explicit re-login message |
| Empty account batch with non-null cursor | Keep the explicit continuation; never auto-fetch until a valid item appears |
| Native media error | Explain format/codec limits; no invented transcode promise |
| Missing/offline source | Display server error and recovery action |
| Invalid/large EPUB or unsupported TXT | Explicit limit message, clean up partial session |
| Empty, fractional, zero, negative or greater-than-1000 comic group draft | Associate a Chinese field error; preserve applied group size, current page and saved preference |
| Missing/corrupt comic size preference or denied reader storage access | Use default 300; keep reader usable, and retain valid changes for this session when writes fail |
| Comic page load fails; metadata retry returns fresh pages | Show Chinese error/retry, replace the failed native image node, retain the global page and re-enter the bounded queue |
| Reader closed / route changed | Save latest progress, release media, abort fetches |
| Session expires while open | Return to auth and close privileged content |

## 5. Good / Base / Bad Cases

- Good: create account, add real directory, open scanned comic, switch direction/mode, close, reopen at saved page.
- Comic base: a 605-page book uses groups 0..299, 300..599 and 600..604. Changing size to250 at page604 retains page604 and displays group500..604. Bad: derive the next group from visible page299 plus300, accept fractional size2.5, or let lazy layout move an explicit page299 jump to page297.
- Base: browse/search/filter/favorite/tag in either theme at all target widths without horizontal overflow.
- JMComic base: select one result on each of two pages, preview the same two IDs, confirm once and observe two durable tasks/imported comics. Bad: pagination clears selection, a source refresh revives an obsolete preview, or a lost submit response causes a new UUID.
- UAV base: select two canonical video IDs across pages, preview each under the same options, confirm once and observe two tasks/imported videos whose titles equal the accepted previews. Good: one failed preview leaves the other actionable. Bad: treating Huangguo episodes as one series or using a search-summary title as the import title.
- Development proxy base: same-origin POST/PUT/PATCH/DELETE to an intentionally absent `/api/...` route returns the backend's 404, proving the request passed source validation without changing real data. Bad: replacing Origin with a foreign origin or setting Sec-Fetch-Site=cross-site still returns 403.
- Password cases: `Aa1!abcdef` meets the 10-byte minimum; `Aa1!中文` fails even though it is 10 UTF-8 bytes and contains all classes; an existing weak or Chinese password must reach `/api/login` without a setup-policy error.
- Reveal base: password and confirmation remain independent, repeated mouse/Enter/Space toggles preserve the original string, and clearing/reopening returns to `type=password`. Disabled API credentials have a disabled toggle; no reveal action creates a network mutation.
- Bad: book contains scripts/forms/external URLs, malformed ZIP central directory, or a video lacks supported codecs. Reject or explain within the reader; never execute content or silently claim success.

## 6. Tests Required

- For local upload entry changes, open the native dialog with keyboard and pointer while holding the capability response. Verify progress, a ten-second timeout, a successful retry, and cancellation on close without lost confirmed uploads. A page with its initial assets loaded must not need to fetch a separate upload-dialog module on click.

- Strict vue-tsc and production Vite build.
- Family browser checks use real account creation/edit/grants/disable/reset, viewer own-account navigation, no-grants empty state and two-member isolation. Test375/768/1024/1440 in both themes,44px controls and masked/cleared passwords. Real multi-tab logout must clear old data. Label delayed old401/progress intercepts as presentation fixtures, not real server rejections; bind results to final Go and frontend digests and inspect actual screenshots.
- After browser viewport changes, wait for actual layout/paint (two requestAnimationFrame callbacks) before recording geometry; keep strict overflow limits and failure diagnostics. Scope content-count assertions to the intended shelf/grid because continued and recently-added shelves can legitimately repeat one item. Async session checks must cover caller success/catch side effects, especially logout notifications and state clearing, not only API response parsing.
- Password input changes require browser checks of login/setup/confirmation and the real external-source dialog at 375/768/1024/1440 in both themes. Assert initial mask, independent reversible toggles, unchanged value/attributes, clear/remount reset, service-switch reset for empty and nonempty revealed credentials, disabled, exact label/hint associations, keyboard focus and activation, 44px targets, reserved text padding, no overflow and no unintended submission. API fixtures may safely inspect original submission values and retained setup validation without modifying user data; report them as UI evidence rather than real authentication/backend success. Remove temporary test sources after recording results.
- Proxy configuration changes require real Vite-to-Go HTTP checks for same-origin mutations, foreign-Origin rejection, same-host/different-port rejection, cross-site fetch rejection, API reads and healthz. Use intentionally absent API routes on existing user instances to avoid data mutations; an isolated Vite/upstream fixture must additionally assert unchanged Host, Origin, Sec-Fetch-Site, cookie and body for both proxy prefixes. Keep generated fixtures under `.runtime/verify/`, stop only owned processes and remove temporary test sources after recording results.
- Collection browser coverage includes real source create/edit, local preview→task→actual imported item, RSS candidate→original BT detail, empty/error/partial states, fixed request retries, four widths and both themes, modal focus/Escape and five mobile bottom entries. Controlled route responses test presentation only and must not be reported as real webpage acquisition.
- JMComic search-selection checks cover cross-page retention/removal, same-condition refresh, condition/source invalidation, empty/10-item limits, whole-page overflow, keyboard labels and preview-only admission. Confirm two real independent tasks/imported comics with canonical titles and readable images; drop an actual accepted response and assert same-body/UUID retry with exactly one download per album. Delay preview success/error across a real source revision refresh and assert stale metadata/error suppression and stopped obsolete batch loops. Keep manual IDs and chapter selection regressions.
- UAV search-batch checks use `scripts/verify_uav_search_batch.py`: cover the same bounded selection and source-race matrix, partial previews, per-row duplicate read recovery, shared access/mirror/route/quality options and unmount cleanup. Confirm two actual independent tasks, exact imported titles, authenticated Range and playback; lose an accepted response and verify one download per ID after an expired-preview retry. Retain single-video, five-site and compatibility-URL regressions; label upstream protocol and controlled UI fixtures separately.
- UAV progress checks use `scripts/verify_uav_progress.py`: real detail polling, known bytes/fragments/unknown total, reopen/reload, worker disconnect, four widths and both themes. Independently test setup computations for invalid data, terminal/recovery precedence, stale revision, absent200 snapshot, failed query and unchanged polling intervals. Keep protocol fixture and actual official downloader evidence separate.
- Collection dialogs retain body padding matching the existing library form (26px desktop,18px mobile). An overflow assertion alone does not catch edge-flush fields or buttons; inspect actual screenshots after modal layout changes.
- External browser coverage includes all six MoviePilot workflows, three-step connection, four-service capability differences, stable UUID recovery, stale revision/plan invalidation, offline recovery and single-modal focus/Escape. Test 375/768/1024/1440 in both themes. Distinguish route-intercepted presentation fixtures from real application→adapter→local protocol fixture evidence; neither proves a real user instance.
- Password rules use the same boundary/category matrix as Go, including all ASCII punctuation and invalid Chinese/supplementary Han/fullwidth/whitespace/control/emoji additions, especially trailing LF and CRLF. Browser checks must show weak and Chinese setup blocked without a POST, valid ASCII setup returning201, logout/login preserving input, no setup hint on login, accessible hint association and no hint overflow at all target widths/themes.
- Account browser checks use two actual contexts, real login-generated pagination, wrong-current400 preserving login, specified/current/other revocation and password change invalidating old cookies. Reveal an empty field in the other form, submit a real failing password request and verify all four recreated inputs are empty and masked; a test that only clears nonempty values misses the unchanged-model boundary. Route fixtures for empty continuations,503,409,429, delayed reads and uncertain network outcomes are presentation evidence only. Count them separately, clear secrets before screenshots, inspect original in-memory console/DTO/storage without persisting raw secret-bearing diagnostics, and bind results to both binary and copied frontend asset identity.
- Browser workflow for initial setup/login, directory browser, all five content types, favorites/tags, jobs, settings/backup, logout.
- Save/reopen progress for video/music/comic/TXT/EPUB; check request errors and console output. Music additionally needs early-close/error without losing progress, direct byte requests, no audio src after close, and reachable mobile More entries. Delay progress responses to assert one normal in-flight write, coalescing to the latest seek position, immediate source release on close, and immediate keepalive dispatch during pagehide.
- Comic grouping changes require a real scanned comic with more than 600 pages: assert all indices in 0..299, 300..599 and a short final group; next/previous from the middle or end of a group; cross-group jump; size-change retention through the actual native number input; valid 1/1000 boundaries; invalid empty/zero/negative/fraction/oversized drafts; device preference reload and corrupt/unavailable storage fallback. Verify explicit jumps remain stable through image loads, real user scrolling releases them, and scrolling to a short final image records it. Verify the actual saved API progress, not only the footer. At 375/768/1024/1440 widths and both themes, measure page-number rectangles against varied-aspect image rectangles in all modes, including RTL double pages, inspect screenshots, and check keyboard inputs do not trigger navigation.
- Comic toolbar checks use a real comic and a real chapter directory: 375px portrait starts collapsed; keyboard Enter/Space and touch can reopen and hide both groups; collapsing increases `.reader-body` height without changing the current page; 768px desktop restores always-visible controls, and 844×390 landscape remains usable.
- Image-queue checks cover current-page priority, one native active request, queued cancellation, active cancellation waiting for real completion, stale callback suppression, exactly-once settlement and metadata retry. Normal real-service grouping must produce no image HTTP errors/503. Temporarily remove an owned fixture's final page to exercise the actual 422 error, usable 844×390 layout and successful retry after restoring it; do not claim that intentional error as an unexplained product failure or a route mock.
- EPUB regressions cover a valid book, 5001 actual entries with EOCD counts forged to 1, truncated directory records, ZIP64/split/encrypted archives, invalid local offsets, declared/actual expansion budgets, abort, and download HTTP 401. JSZip tolerates mismatched directory counts, so a successful library parse is not sufficient validation.
- At widths 375/768/1024/1440 inspect overflow, navigation, modal sizing, large/long titles, touch controls, light/dark themes, visible keyboard focus, and reduced motion.
- Check that opening video triggers Range streaming, not a whole-file fetch, and closing removes the source.
- Download flows require delayed/failed pagination, non-contiguous IDs, 20,000-file confirmation within 256 KiB, idempotent retry, locked read-only selection, offline snapshots, imported item navigation, mobile More and both themes at all target widths.
- Search flows require cancellation/late-response isolation, nullable metadata, partial/empty/all-failed states, local sorting/pagination, expiry disabling, stable add retries, focus restoration and a real application result-to-selection handoff. Source credentials and private links must be absent from browser responses and console output.

Record executed evidence and remaining device limitations in `docs/verification.md`. Browser checks are not a substitute for real NAS throughput measurements.

## 7. Wrong vs Correct

UAV batches: wrong — emit `open-task` for the first accepted row, recreate an
uncertain row's input, or POST again after an explicit duplicate. Correct — emit
`created` to refresh the list while keeping the batch mounted, retry the same
frozen `CollectionTaskInput`, and only GET the returned `existingTaskId`.

JMComic selection: wrong — call `invalidateSearch()` on every page change, or
refresh an unknown task's preview/UUID after its response is lost. Correct —
call `clearSearch()` for pagination while retaining the bounded selection, and
retry the frozen original task input. Source refresh uses a preview generation
for success/catch/loop guards; it invalidates unsent rows without changing frozen
requests.

Comic groups: wrong — use `v-model` on a number input while assuming its runtime draft is always a string, navigate from `visiblePage + groupSize`, or give all 300 images `src` and assume native lazy loading guarantees four-reader compatibility. Correct — read `input.value` explicitly, navigate from `comicStart + delta * groupSize`, and admit direct native image requests through the near-screen single-slot queue.

Development proxy: wrong — `'/api': 'NET_URL_0002'`, because Vite changes Host; correct — `'/api': { target: 'NET_URL_0002', changeOrigin: false }`, preserving the browser origin authority expected by `App.security`. Apply the same explicit options to `/healthz`.

```ts
// 错误：大视频下载完成才可播放，浏览器内存随影片大小增长。
video.src = URL.createObjectURL(await (await fetch(url)).blob())

// 正确：浏览器按需请求原文件，服务端提供鉴权 Range。
video.src = `/api/items/${item.id}/file`
video.preload = 'metadata'
```

Use explicit parameter/return types and Chinese doc comments for named functions; comment entity fields and configuration entries. Avoid `any` and type-safety suppression. Do not erase errors with empty catches; cleanup-only catches must explain their narrow purpose.

`UploadSettingsCard.vue` is an app-owned form in the capability page, independent
of the desktop host form's `editable` flag. Bind separate enabled preference and
actual availability from `/api/uploads/settings`; keep the original
revision/requestId/enabled frozen after an unknown response. Reading the current
snapshot does not resolve that accepted intent; retry the original request.
Explicit conflicts require a reread before new editing. Use a row-oriented
native checkbox label with a44px hit target because global labels default to
column layout. Disabled upload panels close before navigating to this setting.
See the [upload contract](../backend/upload-contract.md).

Optional Boolean props use Vue runtime coercion: omission becomes `false` without an explicit default. When omission must enable behavior, use `withDefaults(defineProps<Props>(), { preferenceEnabled: true })`; a TypeScript `?: boolean` and an `=== false` opt-out check do not preserve `undefined`. `CollectionTargetFields.vue` relies on this default to load suggestions for all ordinary acquisition dialogs, while subscription edits explicitly disable suggestions. Verify actual preference GETs and the applied target in the real dialog, not only the stored API preference.

Password rule example: wrong — `password.length` as a UTF-8 byte count, `\W` as the punctuation rule, or complexity validation on every authentication; correct — `TextEncoder().encode(password).byteLength`, explicit ASCII classes for setup/new-password values, and sending the original current/login password unchanged.

Password reveal: wrong — a default submit button inside a label containing both input and toggle, shared reveal state across fields, or replacing/trimming the bound secret. Correct — a labeled native input in `PasswordInput` with an independent default-hidden state, `type=button` toggle, and unchanged string model.

For the character whitelist, reject any match of `/[^\x21-\x7e]/`. JavaScript `$` can match before a final line terminator, so a positive `^[\x21-\x7e]+$` test alone can accept an otherwise valid password followed by LF; keep explicit trailing-LF/CRLF regression cases.

## Download runtime settings

The capability page includes the independent 66-field administrator card. Follow [download runtime settings](../backend/download-settings-contract.md) for draft/CAS, unknown-write retry, polling, account cleanup and dynamic source/search/batch constraints. Host save/apply restarts use a separate API.

Render the field impact from the server's `description` next to the control and reference it with `aria-describedby`, including the advanced search file. Keep the effect of changing a field and linked validation rules in the registry (`DownloadLimitFields` or `CapabilityFields`), using the linked field's visible Chinese label. Show numeric defaults and ranges from the same metadata. The upload card explains its immediate effect locally. Check that existing task recovery, published content and the host restart boundary are described separately in their relevant controls or cards.

> `NET_` 网络端点与来源见[本地记录](../../local/markdown-network-endpoints.md)。
