# Research: JMComic download error diagnostics

- Query: 按照 UAV 视频错误诊断修复思路，定位 JMComic 下载失败原因在哪些边界被压缩，以及可复用模式和验证缺口。
- Scope: mixed (internal code and specs; no external sources consulted)
- Date: 2026-12-01

## Findings

### Files found

- `internal/collectionworker/jmcomic_bridge.py` — fixed Python bridge for JMComic; its top-level failure handler currently emits a generic stderr line and exits non-zero.
- `internal/collectionworker/jmcomic.go` — invokes the bridge, strictly decodes successful JSON, and handles JMComic search/preview.
- `internal/collectionworker/tools.go` — common process runner intentionally discards raw stderr and returns a generic tool error on non-zero exit.
- `internal/collectionworker/service.go` — persists operation failure messages and currently logs only operation ID and state at completion.
- `internal/app/collection_runtime.go` — maps worker operation states into durable application task messages/events; the failed state replaces the worker's message with generic text.
- `internal/app/collection_worker.go` — existing application-side UAV diagnostic validator and propagation for UAV search/preview errors.
- `internal/collectionworker/uav_bridge.py` and `internal/collectionworker/uav.go` — reference bridge diagnostic production and worker-side extraction pattern.
- `web/src/components/CollectionTaskDialog.vue` — renders `task.message` and durable event messages, including for collection tasks.
- `scripts/verify_jmcomic_bridge.py` — offline real-bridge verifier; currently verifies that a raw exception does not leak, but expects no stdout diagnostic on failure.
- `scripts/verify_jmcomic.py` — real app/worker protocol-fixture verifier; current failure fixture verifies retry behavior, not the diagnostic content.
- `.trellis/spec/backend/jmcomic-contract.md` — JMComic protocol, logging restrictions, error matrix, and required regression evidence.
- `.trellis/spec/backend/uav-contract.md` — detailed safe diagnostic propagation contract used by the UAV implementation.
- `.trellis/spec/backend/collection-contract.md` — shared durable collection task, event, and worker lifecycle contract.

### Current JMComic error flow

1. `jmcomic_bridge.py:421-446` catches bridge exceptions, discards exception details, writes a fixed message to stderr, and exits with code 1.
2. `tools.go:105-129` captures stderr privately but does not return it; any non-zero process result becomes a generic error. This correctly prevents raw upstream output from leaking, but erases safe actionable causes too.
3. `jmcomic.go:166-192` calls `runTool` and only parses stdout as a strict successful response. Unlike `uav.go:callUAV`, it has no `{error}` envelope handling.
4. For an operation failure, `service.go:474-512` stores `safeExecutionError(err)` in `Operation.Message`. Its safety function at `tools.go:648-669` permits bounded Chinese executor-owned text but falls back for URLs, paths, overlong text, and ASCII-only errors.
5. `collection_runtime.go:175-176` replaces any worker failure detail with a fixed application message before persisting the task/event. `CollectionTaskDialog.vue:124,140` already renders the task message and event message, so the existing UI can display a safe propagated reason without a new view.

### UAV pattern to reuse

- `uav_bridge.py:381-406` maps only bounded, Chinese, non-control `ValueError` text that passes URL/path/credential screening; known timeout, connection, HTTP, parser, and validation failures map to fixed Chinese categories; all other errors use a fixed fallback.
- `uav_bridge.py:409-450` suppresses upstream stdout/stderr and emits only the vetted JSON `{error: ...}` envelope to stdout on bridge failure.
- `uav.go:callUAV` extracts the error envelope and re-applies worker-side `safeExecutionError`; `jmcomic.go:callJMComic` currently lacks the corresponding envelope handling.
- `collectionWorkerDiagnostic` in `collection_worker.go:86-116` validates a worker JSON error at the app boundary: bounded message length, Chinese text, and rejection of path/URL delimiters, control characters, and credential markers. UAV search and preview use it before returning API errors and structured `reason` logs.
- UAV's contract at `uav-contract.md:80-81,155,175-177` explicitly requires the same safe reason to survive worker and app boundaries, with fixed fallback behavior and no raw exception, upstream URL, query or credentials in logs/responses. JMComic requires that logs never contain query terms, upstream links, proxy credentials, raw stderr or user authentication at `jmcomic-contract.md:140-141`.

For JMComic acquisition, the analogous path must carry a vetted bridge error through the worker operation message and the app task message/event. The app must validate the operation message before persisting or returning it. Raw stderr should remain private and must not be used as diagnostic input at the application boundary.

### Verification gap

- `verify_jmcomic_bridge.py:286-301` injects a raw fixture exception and asserts non-zero exit, empty stdout, and absence of the raw string in stderr. After adopting a JSON diagnostic envelope, this assertion should instead prove that stdout contains only an allowed safe diagnostic and neither stdout nor stderr includes the raw fixture exception.
- `verify_jmcomic.py:147-149,322-329` makes album `1008` exit non-zero while a flag exists, then confirms explicit retry succeeds. It does not assert the worker operation message, application task message, event message, structured reason log, or unsafe-diagnostic fallback.
- The integration fixture is an offline protocol fixture and the bridge verifier overrides upstream transport. Passing them is not evidence of a live JMComic site download.

## Related specs

- `.trellis/spec/backend/jmcomic-contract.md`
- `.trellis/spec/backend/uav-contract.md`
- `.trellis/spec/backend/collection-contract.md`
- `.trellis/spec/backend/error-handling.md` (currently a template; no executable project-specific error policy is recorded there)
- `.trellis/spec/backend/logging-guidelines.md` (currently a template; the feature contract is the concrete logging authority)

## External references

- No external documentation was consulted. The repository pins and specifies `jmcomic==2.7.12` in `.trellis/spec/backend/jmcomic-contract.md`; this research is about the local error protocol and does not validate external-site behavior.

## Caveats / Not Found

- No raw stderr should be propagated or logged: the existing process runner's suppression is an intentional security boundary. Diagnostics need an explicit vetted JSON protocol.
- The app currently has a diagnostic validator for worker `{error}` responses, not for `Operation.Message`; operation-message validation must be considered separately before surfacing it in task history.
- Frontend layout or interaction changes appear unnecessary for this issue because the dialog already renders the durable message and event stream.
- No implementation or test files were changed during this research.
