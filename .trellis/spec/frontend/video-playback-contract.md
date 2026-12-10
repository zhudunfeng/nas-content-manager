# Video playback contract

## 1. Scope / Trigger

Video-series navigation additionally follows [Video series](../backend/video-series-contract.md): flush the old per-item progress queue and release old media before navigation, carry playback intent to the replacement item and call play only after metadata/resume restoration. Keep the existing sequential-format restrictions and account-generation checks.

Applies to local video playback, format admission, browser transmuxing, retries and seconds-based resume. `VideoPlayer.vue` owns presentation and media transport; `ReaderDialog.vue` retains the only progress queue. The supplied reference player guided the user experience, without adding arbitrary URLs or server transcoding.

## 2. Signatures

- `VideoPlayer` receives `{item: Item}`; its file URL is always `/api/items/${item.id}/file`.
- Exposed lifecycle: `getMedia(): HTMLVideoElement | null`, `release(): void`, `retry(): void`.
- `ready(media)` reports the actual current node; `resetting(position: number | null)` closes the parent's restoration gate before cleanup; `restorable(enabled: boolean, confirmed: boolean)` controls safe progress admission and reports whether format capabilities are settled. Native media and sequential TS/M2TS confirm immediately; adapted FLV reports `false,false` until its current `MEDIA_INFO` observes keyframe-index presence, then reports `indexed,true`. `status(message)` and `error(message)` contain fixed Chinese user messages. Metadata/duration/time/pause/seeked/ended events feed the existing reader lifecycle.
- `matchesType(kind, path)` additionally accepts case-insensitive `.flv`; `fileMIME(path)` returns `video/x-flv`. TS/M2TS retain `video/mp2t`. There are no new routes, DTO fields or database versions.

## 3. Contracts

- Series automatic continuation freezes the enabled preference at the entrance to the current video's natural `ended` handler, before awaiting progress persistence. Enabling the preference while that old handler is waiting must not retroactively authorize a transition. After each asynchronous save/context read, still check the current preference and session/item lifecycle so disabling continuation cancels it. Manual episode navigation remains independent. Verify these boundaries with real natural ending and an explicitly controlled progress-response delay, including waiting for both final pause/ended progress responses before asserting no transition.

- Determine format from indexed `Item.relativePath`/`mime`; the authenticated extensionless file URL cannot identify a container. Never infer HLS from arbitrary `stream` or `live` text.
- Native MP4/etc retain direct source, `preload=metadata`, `playsinline`, native controls and browser byte Range. Never fetch an entire source into a Blob/ArrayBuffer.
- FLV/TS/M2TS that lack native support dynamically import the lockfile-selected `mpegts.js`. It transmuxes into MSE without transcoding. MSE's internal object URL is allowed; an entire-file Blob fetch is not.
- Adapter source remains same-origin with credentials and the opening `X-Qiku-User-ID`. Chinese diagnostics replace upstream raw logging. A current 401 dispatches `session-expired`; old generations cannot log out a newer account.
- MSE has a 128 KiB initial stash, lazy forward buffering at 30 seconds/recover at 10 seconds, and automatic backward cleanup above 60 seconds retaining 30 seconds. These are buffering targets, not an absolute whole-process memory bound.
- FLV seek/resume requires observed `MEDIA_INFO.hasKeyframesIndex === true`. Until confirmed, progress is disabled. Unindexed FLV and TS/M2TS MSE are sequential from the beginning; they must not restore or overwrite the existing saved position. Keep the limitation visible, shortcut seek disabled and native seek controls hidden; provide explicit play/pause and mute controls.
- Automatic episode playback waits for confirmed restoration capability. Indexed FLV must restore its saved position and finish the actual seek before calling `play()`, even when `loadedmetadata` precedes `MEDIA_INFO`. Confirmed sequential media may start after metadata without a finite duration; it still cannot save or restore seconds-based progress. A premature `false` capability must not consume the pending automatic-play intent.
- Reader snapshots stay in seconds, require finite positive duration and completed metadata restoration, reject pending seeks, and retain one in-flight plus one latest queued save. Retry preserves the latest valid position rather than the initial Item snapshot. Failure/cleanup must close restoration admission before reset events can write zero.
- Each initialization owns a new media node and generation. After every async import, reject a released/unmounted/stale-account generation. Release cancels the one-shot waiting timer, unloads/detaches/destroys the adapter, pauses and clears the source, and exits owned fullscreen/picture-in-picture. Normal close snapshots first; account invalidation drops old saves.
- A failed adapter must ignore late media-info/error callbacks so it cannot reopen restoration admission or expire another connection. Fullscreen/PiP requests capture their connection generation; if entry succeeds after release/retry, exit the owned old presentation, and suppress stale failure notices.
- `mpegts.js@1.8.2` leaves a delayed unbuffered-seek poll alive after `SeekingHandler.destroy()` nulls its media node. `web/build/mpegts-lifecycle.ts` applies a narrow build-time compatibility fix: clear `_seek_request_record_clocktime` before upstream destruction so the existing poll guard returns. Production Vite pre-transform and development esbuild prebundle share one function; require the fixed package version, full original SHA256 and a single exact replacement point, and fail production if the entry was not transformed. Never modify `node_modules`, swallow global exceptions, or monkey-patch private runtime fields. Upgrading the dependency requires re-reviewing/removing this compatibility fix and its digest.
- Metrics use media events, not recurring intervals. Buffered-ahead measures only the range containing currentTime; total buffered percentage is separate. Unknown/nonfinite durations display a readable unknown value. A 30-second wait offers manual reconnect without automatic request replay.
- Keep 44px custom controls, semantic theme variables, reduced-motion behavior and native DialogShell focus. Fullscreen and picture-in-picture are feature-detected and require a user gesture.

## 4. Validation & Error Matrix

| Condition | Behavior |
| --- | --- |
| Native compatible container | Direct original source/Range |
| FLV with observed index | MSE plus seconds-based seek/resume |
| FLV without index / TS MSE | Explicit sequential playback, no progress mutation |
| Unsupported MSE or codec | Fixed Chinese compatibility explanation, original download and reconnect |
| Network/timeout/503 | Actionable manual reconnect; no automatic replay |
| Current MSE401 | Existing session expiry flow |
| Old async import/event | Ignore; never attach or write progress |
| Close before valid restoration | Preserve old saved position |
| Browser denies fullscreen/PiP | Local readable notice, playback remains usable |

## 5. Good / Base / Bad Cases

- Base: MP4 opens at saved3s, seeks to7s, retries at7s, then closes and saves7s through the original queue.
- Good: indexed FLV is scanned, fetched with account binding, decoded via MSE and reopened at its actual saved position.
- Bad: apply MP4 plugins to TS, pretend TS static seeking works, or index M3U8 without a controlled playlist/segment route. HLS delivery remains a separate feature.

## 6. Tests Required

- Run strict Vue typecheck/build and Go vet/test/build when scanner/MIME changes.
- `scripts/verify_video_player.py` uses actual isolated application, FFmpeg MP4/indexed-FLV/TS and installed Chromium; assert actual decoded dimensions/time advancement, real Range bytes, resume/retry/early close, adapter account binding and cleanup.
- Exercise 375/768/1024/1440 widths, both themes, keyboard/modal behavior and error recovery. Distinguish injected503/waiting events from actual decoder/network behavior. Record target NAS and Safari/mobile limitations truthfully.
- Verify both the production chunk and forced development prebundle contain the fixed-version destruction guard. Assert changed source digest and an omitted production transform are rejected. Regress real FLV playback/resume/close and a controlled empty-buffer native `seeking` event followed immediately by close; wait beyond the poll window and assert no unhandled page error. Label the forced empty buffer as controlled coverage; a public player API seek alone bypasses that native-seeking path.

## 7. Wrong vs Correct

Wrong: `if (url.includes('stream')) useHls()` on `/api/items/42/file`; correct: inspect the indexed container and choose direct native media or the corresponding adapter.

Wrong: `setInterval(updateMetrics, 1000)` without per-instance cleanup; correct: update from current-node media events and clear the owned one-shot waiting timer on every release.

Wrong: restore TS MSE at saved6s then write a fake resume position; correct: explain sequential playback and preserve the stored6s without progress writes.

Wrong: interpret the initial adapted-FLV `restorable=false` as a confirmed unindexed file and call `play()` at zero; correct: wait for `confirmed=true`, restore indexed FLV to its saved position, and start only after `seeked`.
