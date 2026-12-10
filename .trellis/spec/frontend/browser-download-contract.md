# Browser original download contract

## 1. Scope / Trigger

Applies to saving an authorized original from item details, readers and playback error controls to the user's computer. BT/collection acquisition and the per-request database snapshot are separate workflows.

## 2. Signatures

- Reuse `GET/HEAD /api/items/{id}/file` with the existing authenticated Cookie and public `X-Qiku-User-ID` binding.
- Successful file responses expose `X-Qiku-File-Version: <hex mtime-nanoseconds>-<hex size>` from the actual opened file handle.
- Optional request `X-Qiku-File-Version` must have exactly one value matching the current observation; mismatch, empty or repeated values return409 before any file bytes.
- Native downloads use `/api/items/{id}/file?download=1&downloadUserId=<canonical public user ID>`. `download=1` forces attachment for all types. Present `downloadUserId` must be a single canonical value equal to the actual Cookie user; invalid/mismatched values return401. Neither value is authentication or grants access.

## 3. Contracts

- File selection remains subject to current media ACL, publication/recycle gates and `os.OpenRoot`. GET without new parameters retains existing playback behavior. Preserve weak `W/"mtime-size"` ETags; the observation token is not a strong validator or a cryptographic byte identity. Same-size modifications preserving nanosecond mtime remain undetectable.
- At64MiB and above, capability-detect secure-context `showSaveFilePicker`, call it synchronously within the click handler before the first await, then HEAD for authoritative size/range/version. Indexed Item.size only selects the strategy. Do not run HEAD before invoking the picker or start a native download when the picker is cancelled.
- At most one application-managed local download. Request sequential8MiB byte ranges; use at most one bounded chunk buffer, explicit positioned writes and confirmed-write progress. Never concatenate the entire file or call full-response `blob()`/`arrayBuffer()`.
- Each chunk must be206 with exact Content-Range, total, Content-Length, version and bounded actual body length. Reject compressed responses, ignored Range200 and protocol mismatch. Do not consume a full fallback response after failure.
- Requests have a60-second budget and at most three attempts, with500/1000ms abortable backoff for recoverable network/status failures. Retry the current fragment without advancing confirmed progress. Disk/permission/commit failures do not become network retries.
- Only close the destination after every fragment is confirmed. Failure/cancellation aborts the temporary writable; do not report completion before close succeeds. An already dispatched browser commit cannot be withdrawn with an application-generation check.
- Every asynchronous boundary checks the original session generation, cancellation and public user binding. Each fetch sends same-origin credentials and the original user header. Old401/network failures cannot expire or overwrite a newer session.
- Closing a reader/details leaves the global download running; session-changing and pagehide cancel it. Release readers, listeners, timers and writable references. Do not persist file handles, business state, credentials or progress in browser storage.
- Small files and absent secure picker capability retain native browser downloads with account binding and attachment disposition. Clearly describe native ownership of progress; do not claim application-controlled segmentation in that mode. `/api/backup` creates a different temporary snapshot per request and must not use this protocol.
- Reuse existing semantic colors, local SVGs and controls. Provide accessible progress, readable status, cancel and error actions within a native modal as well as the main page; no nested native modal. Directory comics have no downloadable original single file.

## 4. Validation & Error Matrix

| Condition | Result |
| --- | --- |
| Missing Cookie / revoked grant | Existing401/404; no byte delivery |
| Current file observation differs / malformed version header |409; abort download, explicit restart |
| Native account binding differs or is repeated/empty/noncanonical |401; no file bytes |
| Valid bounded same-version Range |206 with exact range, length and observed version |
|200, wrong range/length/version, compressed or oversized body |Protocol error; abort destination |
| Recoverable request failure |Retry only current chunk within attempt/time budgets |
| Local write or close failure |Error, never completion; attempt abort |
| Picker cancel / user cancel / old session |Abort without automatic native download |
| Small file / unavailable picker |Browser-managed native attachment download |

## 5. Good/Base/Bad Cases

- Good:65MiB plus a short tail downloads in sequential8MiB ranges, writes exact offsets and commits identical bytes.
- Base: playback keeps native64-bit Range; small image downloads through the browser download manager.
- Bad: file mtime changes between chunks or a proxy ignores Range. Reject instead of concatenating unrelated/full payloads.

## 6. Tests Required

- `scripts/verify.py --large-file`: version HEAD, exact fragment reconstruction, same-second mtime conflict, invalid version/native binding, original auth and greater-than4GiB offset behavior.
- Browser integration: real same-origin file requests and writable stream via a clearly documented controlled picker handle; exact completed bytes, fragment boundaries, retry, cancellation, protocol errors, session cleanup and native fallback. Keep simulated picker/fault evidence distinct from actual operating-system picker acceptance.
- Responsive375/768/1024/1440 and both semantic themes; native modal keyboard controls and nearby cancellation.
- Frontend typecheck/build, backend vet/test/build. Empty Go test packages prove compilation only. Remove newly generated temporary unit-test sources after execution, preserve reusable integration verifiers and task evidence.

## 7. Wrong vs Correct

Wrong: send the weak ETag in If-Range, accept a200 fallback and append it to earlier fragments, then construct a full-file Blob.

Correct: send the application observation precondition, require exact206 headers/body bounds, write a single bounded fragment at its offset and publish only after every fragment succeeds.
