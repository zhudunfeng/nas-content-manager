# Service logs and request tracing contract

## 1. Scope / Trigger

Applies to `internal/servicelog`, application/worker/helper HTTP entry points, administrator `GET /api/logs`, frontend API headers and lazy `#logs`. Preserve original slog output, process ownership, request lifecycle and streaming. Do not alter business idempotency IDs, control-pipe JSON or persisted business DTOs to add tracing.

## 2. Signatures

- `New(source,directory string,logger *slog.Logger) (*Store,*slog.Logger)`, `Store.Close() error`, `Store.Query(Query) Result`, `ParseQuery(url.Values) (Query,error)`, `Query.Values() url.Values`, `Merge(Query,...Result) Result`, `SanitizeResult(Result,expectedSource string) (Result,error)`, `DecodeResultJSON([]byte,expectedSource string) (Result,error)` live in `internal/servicelog`.
- `Entry={id,time,source,level,message,traceId,fields}`, `Source={id,name,state,message,retained,oldestAt}`, `Result={entries,sources,truncated,collectedAt}`. Arrays stay arrays, fields stay an object. Fixed sources: `nas`, `collection-worker`, `engine-helper`. Levels: `debug|info|warn|error`. Source state: `ready|memory-only|disabled|unavailable|unsupported`.
- Public admin `GET /api/logs`; worker `GET /v1/logs` retains Bearer authentication; helper `GET /v1/logs` uses its existing private socket. Never add logs to member admission.
- Trace helpers: `TraceID(context.Context) string`, `WithTrace(context.Context,string) context.Context`, `ValidTraceID(string) bool`, `NewTraceID() string`, `Propagate(*http.Request)`, `Middleware(*slog.Logger,http.Handler) http.Handler`, `WriteJSON(http.ResponseWriter,int,any)`, `MarshalJSON(http.ResponseWriter,any) ([]byte,error)`, `StripTraceJSON([]byte) ([]byte,error)`.

## 3. Contracts

### Capture and retention

- Open a fixed `service-logs` directory under the verified service data root only after its existing exclusive lease. Close after complete HTTP handlers (including trace completion logging) and background tasks stop.
- Keep at most2000 records in memory,1024 UTF-8 bytes/message,12 scalar fields,160 bytes/value and4096 encoded bytes/record. Journal is4MiB/file, current plus one rotated file, with bounded recovery. State actual retained history; earlier stdout is not imported automatically.
- Reject links/reparse points and nonregular log files. Never accept a request-supplied file/path/command/container. Do not tail desktop raw logs, tool stderr or Docker daemon logs. Tee the caller's original slog handler with its original level behavior; avoid global logger replacement and collector recursion.
- Sanitize before memory/disk persistence, including inherited attributes and groups. Retain fixed allowlisted scalar field names only; remove free group prefixes and unknown keys because secrets can be embedded in names as well as values. Remove sensitive values, bearer/basic/cookies, URL credentials/query, private paths and token-like content. Unknown objects must not be evaluated through arbitrary Stringer/LogValuer to publish diagnostics. Replace risky content with controlled text. The original handler retains its original fields/groups separately.
- Storage failure degrades explicitly to a memory window while original logging continues. Log query must not stop media serving. Configuration or lease failures before capture begins remain in the original output only.

### Query and aggregation

- Parameters: `source=all|nas|collection-worker|engine-helper` (default all), `level=all|debug|info|warn|error` (default all, exact), `q` (literal case-insensitive over sanitized message/fields, at most200 UTF-8 bytes), `traceId` (exact canonical ID), optional inclusive RFC3339Nano `since`/`until`, `limit` (default100,1–200). Reject unknown/repeated parameters, invalid values and inverted times.
- Newest first, deterministic source/ID tie break and a bounded matching set. Preserve `truncated` when the aggregate or any queried source reached its window, including a legacy source before the main filter. The frontend pages only the returned set. Users narrow filters when truncated.
- Remote queries each use2-second context and1MiB body limit. `DecodeResultJSON` checks raw complete required DTO keys, exact casing, duplicates, unknown keys and nulls before typed validation; a typed zero-value result alone cannot distinguish missing required bool/number/string fields. Revalidate source, times, IDs, levels and field/size bounds, then sanitize again. An unrelated200 object is not a valid empty source. Older missing routes are unsupported, offline/invalid sources unavailable; preserve other results.
- No business lock/DB transaction spans remote queries. Queries never install/start services or modify settings. A retained query completion record appears after its response and can be found in a later query.

### Trace ID

- Every incoming HTTP request receives one canonical trace in its `X-Trace-ID` request header, response header and context before authorization. Accept one nonzero32-character lower-case hexadecimal value; regenerate missing/invalid/repeated headers. Correlation metadata never authorizes identity or replaces idempotency keys.
- Browser fetch helpers generate a fresh ID/request using one helper. Preserve binding, Range, keepalive, abort and session guards. Native media/HTML requests receive server IDs; never buffer media merely to set a request header.
- JSON object responses add top-level `traceId` without changing original fields. Arrays/scalars/null, binary/HTML/files keep their shape and carry the response header. Enrich/remove fields with `json.RawMessage`, preserving int64 precision. Add trace before enforcing upload's64KiB final encoding budget; do not add it to each estimated item.
- app→worker/helper fixed calls propagate context trace. Do not forward to arbitrary third-party origins. Strict helper/desktop HTTP decoders validate/remove only top-level trace then retain original unknown-field rejection; older responses without trace remain readable. Control-pipe and stored JSON remain untouched.
- A recorded completion uses controlled Chinese text, trace, method, matched route template, final status and duration. Unknown routes use a fixed label. Apply success-only polling suppression at completion. Never store raw path/query/header/body/panic. Preserve streaming, informational statuses, Flusher, ReaderFrom and ResponseController deadlines; no response buffering.
- Preserve the same request pointer within synchronous middleware/context replacement so ServeMux's matched `Pattern` remains visible to the outer completion logger. Store request accounting includes the outer completion log; close its journal only after that accounting drains. Create the helper journal after first-run volume claim, since an earlier directory would invalidate its empty-volume admission.
- Request business logs use InfoContext/WarnContext/ErrorContext with actual context. Background logs may have empty trace; task/operation IDs associate asynchronous work. A request trace does not promise full post-restart task lineage.
- Existing integration helpers use `verify.business_json` to validate/remove only optional top-level HTTP trace metadata before exact business DTO comparisons. Raw `Client.request` remains untouched so trace-specific checks see the original response. Never strip nested entity keys, control-pipe JSON or persisted fixtures. Readiness still requires exact health business fields and the owned process/static challenge.

### Frontend

- Admin sidebar/mobile More expose logs; monitor links to it without adding a sixth bottom entry. Safe text interpolation, semantic themes, local icons, Chinese labels and44px controls.
- Source, exact level, time preset/custom range, literal keyword and trace filters; explicit query/reset/refresh. Show availability, retention, truncation, loading/empty/errors and stale snapshots distinctly. Clicking a trace applies exact filtering.
- Single request,12-second timeout, cancel/generation checks on submit/unmount/session invalidation. Optional15-second polling defaults off and pauses while hidden. No raw-log persistence. `ApiError.traceId` supports diagnosis without changing established Chinese error text.

## 4. Validation & Error Matrix

| Condition | Expected |
| --- | --- |
| Anonymous / viewer / binding mismatch |401 /403 /401; header and object trace |
| Wrong worker token |401, no records disclosed |
| Invalid/duplicate trace header | New canonical ID, consistent head/body/context |
| Invalid/repeated query parameter |400, no remote lookup |
| Legacy source lacks route | Unsupported with local results retained |
| Source offline/malformed/oversized | Unavailable, bounded work |
| Unsafe/inaccessible journal | Memory-only, no arbitrary file access |
| No matches / background event | Empty entries / empty entry trace |
| Object / array / Range | Trace field+header / header and original shape / header and original bytes |
| Unmount or session change | Cancel, discard late success/error |

## 5. Good / Base / Bad Cases

- With monitoring and worker capability completion logging enabled, a single trace query returns both retained completions from the monitor call.
- Base: worker disabled; admin sees local records and explicit source scope.
- Bad: expose arbitrary stdout tokens; wrap every DTO in a new envelope; add trace to control pipes; trust unrelated200; store raw404 path containing a secret.

## 6. Tests Required

- Run `scripts/verify_service_logs.py` with fresh app/worker/frontend under project_env. Keep real API/browser behavior distinct from controlled failure/long-message/late-response fixtures.
- Assert request/header/body equality, invalid/duplicate IDs,401/403/404, app→worker correlation, exact filters and rejection, real restart recovery/offline-source isolation and known-secret absence in raw DTO/journal.
- Temporary Go checks cover slog attrs/groups/level forwarding, overflow/rotation/recovery/link rejection, strict remote shapes, sanitize bounds, HTTP1xx/status/stream/deadline behavior, int64/array/strict trace compatibility and upload final budget. Remove generated test source after execution; keep reusable integration scripts.
- Run Vue typecheck/production build, Go format/vet/test, app/worker/helper Windows and Linux amd64/arm64 builds. Rerun monitor and core media baseline because middleware touches all HTTP. Cross-build-only helper/Linux evidence is not target runtime evidence.

## 7. Wrong vs Correct

```go
// 错误：输出原始URL和请求内容会泄露筛选值与凭据。
logger.Info("请求失败", "url", r.URL.String(), "body", input)

// 正确：真实请求上下文关联日志，固定调用显式传播，只返回受控对象。
logger.WarnContext(r.Context(), "请求未完成", "state", "rejected")
servicelog.Propagate(internalRequest)
servicelog.WriteJSON(w, http.StatusBadRequest, map[string]string{"error": "请求参数无效"})
```

## Scenario: Dynamic aggregation and successful polling requests

### 1. Scope / Trigger

Applies to collection of HTTP completion events, historical aggregation and the administrator settings panel inside the logs page.

### 2. Signatures

`GET /api/logs/settings` and `PUT /api/logs/settings` share the application DTO `{revision:string,suppressPolling:boolean,includeCollectionWorker:boolean,includeEngineHelper:boolean,excludedRoutes:string[],includedPollingRoutes:string[]}`. Responses also carry standard trace metadata and a read-only `pollingRoutes:{source:string,path:string}[]` catalogue. Each unique `source:path` in `includedPollingRoutes` restores recording for a built-in route in that service. The server accepts only entries from its own catalogue.

### 3. Contracts

- Default: `initial` revision, built-in suppression enabled, both fixed remote sources eligible, no custom templates. The NAS source is mandatory. Separate collection from aggregation eligibility so pausing a remote query leaves that service's history available after reactivation.
- Apply configuration with one immutable runtime snapshot published after the private settings file is replaced. A read-only query takes a single snapshot for filtering and source selection. Save uses a last-read revision. After an unknown or conflicting save, the UI reads back current values before another write.
- Match the canonical ServeMux route template and a real GET/HEAD with status 2xx or 304. Custom templates are exact `/api/` paths with literal segments or entire parameter segments such as `{id}`, at most32 distinct rules and120 bytes each. Custom rules remain active when built-in suppression is disabled. Never suppress errors, recovering panics, writes or independently emitted business logs.
- Filter retained completion events before the per-source limit where supported. The main service reapplies the policy during aggregation for mixed versions. Older sources can reach their result limit before filtering, so preserve their truncation signal. An exact trace search bypasses historical hiding and still obeys aggregation source selection.
- The main service can send `X-Qiku-Log-Polling: include` to the fixed worker/helper to restore built-in logging on these requests, or send the comma-separated built-in route templates selected for that peer. Only trusted worker requests and the private helper socket can use the header. Incoming public NAS requests cannot override suppression. The unauthenticated worker health probe keeps the fixed capture rule and is omitted from the editable catalogue. Trace headers remain independent.

### 4. Validation & Error Matrix

| Condition | Expected |
| --- | --- |
| Missing DTO fields, invalid or repeated templates | 400 and prior configuration |
| Stale revision | 409 and prior configuration |
| Persistence fails before replacement | 503 and prior runtime configuration |
| Aggregation source unchecked | `disabled`, zero remote calls |
| Legacy remote | Existing response format, main service filters the bounded snapshot |

### 5. Good / Base / Bad Cases

- `GET /api/jobs` 200 skips recording while a 401 on the same route remains visible.
- A normal `GET /api/stats` completion is recorded until its template is added to the custom list.
- Tests should fail if a rejected request can be hidden, a wildcard accepted, or a configuration change removes journal rows.

### 6. Tests Required

Run `scripts/verify_service_logs.py` to assert fresh defaults, remote correlation when enabled, historical filtering at the source limit, trace bypass, a failed settings save, restart, source toggles, permission boundaries and mobile conflict reconciliation. Exercise the common middleware and query matchers for HEAD, 304, failed responses and writes. Record mixed-version and private helper coverage separately from real loopback and NAS evidence.

### 7. Wrong vs Correct

```go
// 错误：请求路径含实际标识，访问过滤不能按原始请求地址匹配。
matchedRoute := request.URL.Path

// 正确：使用路由模板，并在输出前核对实际方法和最终状态。
matchedRoute := request.Pattern
```
