# Research: reference player and local streaming design

- Query: Compare the supplied VideoPlayer.vue with this repository and identify a deliverable MP4/FLV/HLS streaming design that preserves authenticated local playback and progress.
- Scope: mixed, read-only code inspection plus upstream primary documentation
- Date: 2026-12-10

## Findings

### Existing executable contracts

- `web/src/components/ReaderDialog.vue:91` derives the actual HTMLMediaElement; `:92` constructs the extensionless `/api/items/{id}/file`. Format detection must use `Item.relativePath` and `Item.mime`, not URL suffixes or loose `stream`/`live` keywords.
- `web/src/components/ReaderDialog.vue:236` rejects progress until metadata is restored, readyState is valid, seeking is false and both seconds and duration are finite. `:252` binds saves to the opening account generation and `X-Qiku-User-ID`; `:276` retains one in-flight save and one latest pending snapshot. Normal close snapshots before releasing media (`:309`); session invalidation drops old work (`:322`). Preserve this owner rather than adding a second progress persistence layer.
- `web/src/components/ReaderDialog.vue:526` restores finite saved seconds once. Retry currently resets `mediaRestored` and calls `load()` (`:546`), which can restore the original Item position instead of the latest retry position; a new component should remember only a valid current restored position before resetting its source.
- `web/src/components/ReaderDialog.vue:331` pauses, removes src and calls load on release. An MSE adapter needs unload/detach/destroy before the same native release, guarded against late dynamic-import completion.
- `internal/app/media.go:40` authorizes with `requestItem`, bounds simultaneous streams to 16, opens a root-confined regular source and serves it via `http.ServeContent` (`:77`). This already provides MP4 progressive Range/HEAD playback without a whole-file JavaScript fetch. `:63` uses private/no-store caching and the indexed MIME. No new proxy is needed.
- `internal/app/jobs.go:476` currently scans `.mp4,.m4v,.mkv,.webm,.mov,.avi,.ts,.m2ts,.mpg,.mpeg`; FLV and M3U8 are absent. FLV support therefore needs the scanner allowlist and stable `video/x-flv` MIME as well as the client adapter. TS/M2TS already map to `video/mp2t` (`:497`). `web/src/types.ts:85` already exposes MIME and relativePath; no DTO/schema change is required.
- `internal/app/server.go:258` registers only the authenticated item file route. `:344` applies session binding and member route admission, while `internal/app/items.go:162` enforces item visibility. Newly added streaming routes would need both route admission and current item ACL checks; local FLV can reuse the existing file route.

### What to reuse from the supplied component

Source: `E:/vscodeProjects/crazy-comic-project/crazy-comic/src/components/VideoPlayer.vue`; its package.json declares xgplayer and mp4/hls/flv packages at `^3.0.23`.

- Useful product behavior: loading, buffering and seeking indicators; actionable retry; playback rate; native fullscreen/volume/pause; optional collapsed playback information.
- Do not copy loose HLS detection at `:243-245`: this project's endpoint has no extension and arbitrary titles/paths can contain `stream`.
- Do not copy TS routing into Mp4Plugin (`:295`): a TS transport stream is not an MP4 container. Native MP4 Range playback needs no MP4 transmuxing plugin.
- Do not copy support-check failures that still install the unsupported plugin (`:265-266`, `:275-276`). Explicitly detect required MSE capability and show an actionable compatibility message.
- Do not copy the interval at `:599` without ownership: no clearInterval occurs on source change, retry or unmount. Prefer media events for metrics; any polling timer must be cleared on every release.
- Do not copy raw URL logs (`:361`, `:374`, `:432`) or the Logger's indefinitely growing array. Use bounded Chinese business logs without file paths, URLs, cookies or upstream error bodies.
- Buffered-ahead means the range containing currentTime minus currentTime. Total buffered length divided by duration is a separate metric; disjoint seek ranges must not be presented as contiguous buffered-ahead.

### Primary documentation checked

The web tool was invoked for official documentation queries/open requests but returned no content in this child session. The following official upstream raw documents were therefore read directly with bounded Python urllib requests through `python -B scripts/project_env.py -- ...`; the returned documentation text was inspected. These are main-branch observations on the research date, not a verified installed-package release contract. Match the implementation to its lockfile-selected package version/types.

- mpegts.js official README: `https://github.com/xqq/mpegts.js/blob/master/README.md`. It transmuxes MPEG2-TS/FLV into fragmented MP4 for HTML video/MSE. It explicitly lists static MPEG2-TS file seeking as unsupported, and lists MPEG2 video as unsupported. It describes iOS 17.1+ ManagedMediaSource support. Browser codec support remains a separate requirement.
- mpegts.js official API: `https://github.com/xqq/mpegts.js/blob/master/docs/api.md`. `createPlayer(MediaDataSource, Config)` accepts `type`, `isLive`, `cors`, `withCredentials`, `duration` in milliseconds and `url`; Config exposes `seekType:'range'`, `rangeLoadZeroStart`, additional `headers`, `lazyLoad`, `lazyLoadMaxDuration`, `lazyLoadRecoverDuration`, `autoCleanupSourceBuffer`, `autoCleanupMaxBackwardDuration` and `autoCleanupMinBackwardDuration`. It exposes `isSupported`, `getFeatureList`, ERROR/metadata events and `unload`, `detachMediaElement`, `destroy` lifecycle operations. These provide bounded forward/backward buffering and session-bound requests; no full-media Blob download is required.
- hls.js official README: `https://github.com/video-dev/hls.js/blob/master/README.md`. HLS.js streams VOD/live TS and fragmented MP4 assets into a normal video element using MSE/MMS; native browser decoding is still required. It does not make arbitrary local playlists accessible through this app's item API.
- xgplayer official README: `https://github.com/bytedance/xgplayer/blob/main/README.md`. It provides composable UI and optional streaming packages; all extra lifecycle and media delivery requirements above remain application responsibilities. Its entire UI is unnecessary for retaining this app's current native video/reader integration.

### Feasible approaches and recommendation

1. **Recommended for this authorized local-first scope: native MP4/WebM/etc plus a lazy FLV MSE adapter.** Extract reusable video presentation with loading/buffering/seek/error/retry and playback information, retain native controls and the current progress owner, and dynamically import mpegts only for indexed FLV. Add FLV scanning/MIME. Use bounded lazy loading and backward cleanup, same-origin credentials and the opening user header. Use static/VOD configuration for local FLV, and preserve finite-duration progress. Ordinary MP4 keeps its direct source/Range flow and incurs no streaming-library import.
2. **Optional TS/M2TS sequential MSE compatibility:** use an explicit `mpegts`/`m2ts` adapter only when native support is unavailable. Mark it as sequential playback from the beginning; static TS seeking is unsupported upstream. Do not restore or persist resume progress as if random seek were guaranteed. Keep the native fallback/clear warning available. This is a compatibility improvement with an explicit limitation, not a general TS VOD solution.
3. **Future local HLS package support:** add an authenticated, item-root-confined playlist/resource delivery contract, then load with native Safari HLS or lazy hls.js. Just adding `.m3u8` to the scanner and a frontend plugin is incomplete: relative segments from `/api/items/{id}/file` resolve to nonexistent `/api/items/{id}/segment.ts`. A robust package implementation must map all child playlists, EXT-X-MAP, EXT-X-KEY and segments through current ACL, reject external URLs/absolute paths/traversal, bound playlist bytes/depth/count and recheck source identity. Standalone segment files should not become duplicate top-level library videos. This is additional server-side scope; it is not required for MP4 progressive streaming or local FLV support.

### Implementation guardrails

- Reuse DialogShell and the current ReaderDialog save queue/account boundary. Keep the media DOM alive for snapshot/release until normal close captures final progress.
- Component callbacks should expose the actual video element or explicit valid snapshots. Retry must not emit an early pause/timeupdate that writes zero while restoration is pending.
- Cancel/ignore old source generations after every async import; a closed or invalidated reader must never attach an adapter later. Clear event handlers and timers and destroy requests on retry, source change, close, unmount and account change.
- Custom FLV requests should carry the opening user header and same-origin credentials. Status 401 should raise the existing session-expired path without logging error payloads. Native media remains Cookie-authenticated as before.
- Never preload entire source bytes into Blob/ArrayBuffer. MSE's temporary native object URL is normal adapter plumbing; the forbidden operation is retaining the full source file in JavaScript.
- `canPlayType()` is advisory; codec/container errors need a Chinese explanation and compatible-download fallback, never an invented server transcode promise.
- Provide visible status text as well as an overlay, avoid blocking native controls during prolonged buffer waits, and check 44px touch targets and focus in both themes.

## Related specs

- `.trellis/spec/frontend/app-contract.md`: native media direct byte requests, progress restoration/queue, account-generation boundaries, source cleanup, responsive accessibility.
- `.trellis/spec/backend/runtime-contract.md`: authorized media, int64 Range/HEAD, no compression/full media reads/global short write timeout, source preservation.
- `.trellis/spec/backend/family-sharing-contract.md`: default-deny member routes, item/library ACL and page-bound session headers.
- `docs/api.md`: Item MIME/path, authenticated file route and seconds-based progress.

## Caveats / Not Found

- No executable local HLS package/resource endpoint, M3U8 index support or FLV index support exists before this change.
- The three requested codegraph queries were attempted through its actual Node shim. ReaderDialog was found; `serveFile` and `detectType` returned no symbols, so direct rg/read inspection supplied the actual `file` and `matchesType` functions.
- This research did not execute playback or install dependencies. It does not claim target NAS deployment, iOS acceptance, full FLV codec coverage or static TS seeking.
- No external URL entry, arbitrary proxy, live source or transcoder is introduced by the recommended scope. A user request to add local HLS/live URLs should trigger explicit server delivery design and targeted tests.
