# JMComic plugin contract

## 1. Scope / Trigger

Automatic grouping of published chapter Items follows the [Comic series contract](./comic-series-contract.md). Preserve this adapter's original identities, directory layout and publication requirements; task acceptance freezes separate chapter mappings without rewriting private request hashes.

Read this contract for the fixed `jmcomic` collection source, Python bridge,
search API, worker packaging, or comic-image publication. Also read
[Collection contract](collection-contract.md). This is a fixed optional adapter,
not a runtime plugin-upload system. The application does not execute Python.
This adapter adds no separate migration: sources use existing JSON and tasks use existing kinds. The current shared database head is13 under [Comic series](comic-series-contract.md).

## 2. Signatures

```text
POST /api/collection/sources              # existing source CRUD, kind=jmcomic
POST /api/collection/sources/{id}/test     # dependency/shared-root check only
POST /api/collection/sources/{id}/jmcomic/search
GET /api/collection/sources/{id}/jmcomic/covers/{albumId} # administrator, no query -> {jpeg}
POST /api/collection/sources/{id}/jmcomic/addresses/refresh # {} -> {source,jmcomicAddressStatus}
POST /v1/jmcomic/search                   # private authenticated worker API
POST /v1/jmcomic/addresses                # private saved-address observation
POST /v1/jmcomic/cover                    # private {albumId,jmcomicAddresses?,allowPrivate?} -> {jpeg}
GET /api/collection/previews/{id}/jmcomic/cover # administrator, no query -> {jpeg}
POST /api/collection/previews             # {sourceId, albumId, chapterIds?}
GET|DELETE /api/collection/previews/pending/{id} # only the creating admin session
POST /api/collection/tasks                # existing durable task protocol
```

The shared Go contract owns `ValidJMComicAlbumID(string) bool` and
`NormalizeJMComicSearch(*JMComicSearchRequest) error`. New `AlbumID` members on
persisted preview/operation request types MUST use `json:"albumId,omitempty"`:
the empty value must not change hashes for historical operations.

Browser previews opt in with `Prefer: respond-async` so an edge proxy's
single-response timeout does not govern a slow catalogue. The 202 handle is
temporary and session-bound; the ordinary preview ID is issued only after the
same canonical validation and persistence used by synchronous requests.
Bound concurrent/retained handles; cancel on dismissal, inactivity or service
shutdown. Do not reuse a handle as a task ID or loosen any catalogue checks.

## 3. Contracts

### Source, search, preview and task

- Optional source `jmcomicAddresses` is a complete strict object defined in
  `collectioncontract.JMComicAddresses`: `apiDomains`, `imageDomains`,
  `htmlDomains`, `domainServerUrls`, `redirectUrl`, `publicationUrl`,
  `autoUpdateApi`, `autoUpdateImages`. Both update flags default true. Sources
  and capabilities expose this administrator configuration for editing. Omitted
  edits preserve it; absent historical objects preserve dependency defaults.
  Reject null, missing/unknown/duplicate members, wrong types and use on another
  source kind. Each list has at most8 entries; API/images require1, HTML may be
  empty, and discovery URLs require1 when API discovery is on. Domains are bare
  hosts/ports up to253 bytes; endpoints are HTTPS up to1024 bytes without user,
  query or fragment. Total JSON is at most8KiB. DNS/IP admission stays in the
  existing authenticated proxy; custom addresses never grant private access.
- Inject configured addresses from the source into searches/previews and freeze
  them in `OperationRequest`. Optional fields use `omitempty`, preserving legacy
  absent-field JSON/hashes. Public search/preview/task DTOs still reject direct
  address injection. New requests apply saved changes without a restart; accepted
  tasks/retries retain their original configuration.
- `jmcomicAddressStatus:{addresses:JMComicAddresses,updatedAt:RFC3339}` is a
  separate observation on sources/search/worker preview responses, never content
  identity. Validate returned addresses and timestamp before persisting. Explicit
  refresh uses the saved source plus `allowPrivate`, shared search slots and a
  bounded timeout. Source revision/enabled CAS rejects late observations; no
  revision increment for observation, and only strictly newer observations replace
  older ones (equal timestamps are rejected too). The bridge emits UTC microseconds
  to order updates within a second. Address/authorization changes clear them. Failed refresh retains the last
  successful snapshot; GET/list does not initiate discovery. Default discovery
  failure can fall back for search but returns no new observation. The frontend
  shows actual API/image lists and time independently from editable saved values.

- Sources accept a name, enabled flag and explicit `allowPrivate` (default false), under the [plugin NAS private network contract](plugin-private-network-contract.md). Directory, URL,
  external service/connection, and connection-reset fields are
  rejected. The generic form's `outputProfile` is normalized to empty.
- Source `jmcomicMaxPages` is an integer1–current `jmCataloguePages`, initially10000, with new-source default from `jmDefaultPages` (initially1500), stored in the
  existing source JSON. Omitted creation/historical values use1500; omitted full
  edits preserve an existing explicit value. Reject explicit zero, null,
  fractions, strings and values outside the range, and reject this parameter on
  unrelated source kinds. Full PATCH enable toggles must preserve the field.
- Count the sum of selected chapter pages per task, independently for every
  album in a batch. Optional worker capability `jmcomicMaxPages` advertises the
  current independent catalogue-page ceiling; freeze the minimum of source value and worker
  ceiling in existing private request `MaxFiles`. A worker without this field
  falls back to its generic advertised `MaxFiles`. Do not raise generic source
  defaults or silently clamp a displayed source value without exposing the
  effective preview budget. Byte, disk and time ceilings remain independent.
- The full catalogue is bounded by current `jmCataloguePages` and `jmCatalogueChapters` before selection. Both bridges and Go independently check exact summed counts; a partial selection cannot bypass that full-catalogue budget. Input/output/checkpoint, directory/staging and image-pixel budgets are configurable together through [download settings](./download-settings-contract.md). Former numeric limits remain defaults, with mandatory protocol and completeness checks.
- Preview, operation, acquisition, file monitoring, progress, publish/import
  and historical verification honor the separate actual execution budget, falling back to frozen JMComic `MaxFiles` for legacy records, including
  values above the generic default1000. Changing source settings invalidates new
  preview use through source revision, while accepted tasks and retries retain
  their original request/hash; runtime updates use separate ExecutionBudget within the original source page budget. Never reload the live source or
  apply a lower generic file default as a later JMComic publication gate.
- Search request: `{query:string,page:int,orderBy?:string,time?:string}`. Trim query, require 1–current `keywordCharacters` Unicode
  characters, reject control characters. Page0 defaults to1; bound by current `searchPages`.
  Missing filters retain `mr/a`. Whitelist only order `mr|mv|mp|tf` and time
  `a|t|w|m`; do not expose ignored category/subcategory parameters.
- Response: `{query,page,total,totalPages?,hasNext,items:[{albumId,title,tags}]}`. The optional positive `totalPages` comes from the pinned client `page_count`, not the number of items in a returned page. If provided, `hasNext` agrees with `page < totalPages`; zero/omitted retains old semantics. Preserve
  requested query/page, total0–100000000; bound items/tags by current `searchItems`/`jmTags`.
  Empty items/tags are JSON arrays. Display text is bounded plain text.
- `albumId` is a string matching `[1-9][0-9]{0,11}`. Never accept an arbitrary
  upstream URL, YAML, code, proxy, credential, output path, or command argument.
- Preview uses `kind=jmcomic`, `profile=comic`, metadata-only empty file list,
  and an identity bound to album ID, ordered chapter IDs and page count. User
  titles never participate in paths. Preview TTL and source revision still apply.
- Optional `chapterIds` is omitted from legacy JSON/hashes. Empty means full
  album; reject duplicate/unknown IDs, normalize explicit choices into upstream
  chapter order, and carry them through app private request, worker request,
  preview/request hashes, download and completeness validation. Do not add
  mutable selection to task creation. Compute legacy full-album identity from
  its original serialized fields, not the expanded metadata response struct.
  For new records, additionally compare frozen `Preview.JMComic` chapter IDs,
  per-chapter counts and selection before/after download, ignoring display titles.
  This rejects changed chapter distribution even when legacy total/identity remain
  unchanged. Old records without expanded metadata keep the legacy comparison.
- Preview metadata is `jmcomic:{albumId,pageCount,reportedPageCount?:number,maxPages?:number,chapters:[{id,title,pageCount}],
  selectedChapterIds,overBudget?:boolean}`. `pageCount` is selected total.
  An oversized full-album catalogue can return `overBudget:true`; creation and
  acquisition must reject that selection. A bounded smaller selection needs
  a new preview. Metadata/title/chapter output remains bounded by bridge limits.
  `maxPages` reports the actual frozen limit. It is optional for legacy records
  and must not alter the original full-album identity serialization.
- Task creation requires `contentType=comic`, the original preview and a stable
  request UUID. Unknown submission results must retry the identical body.
- Keep the existing state machine, cancel/retry, events, manifest/publication,
  exact import coverage and read authentication. For comic image directories,
  image pages must survive collection type filtering; scanner aggregation then
  creates ordered chapter comics. Do not change global image classification.
- Task detail may expose only the validated frozen `albumId`, copied from its
  isolated private request; do not expose private request contents in task lists.
  After a canceled task is confirmed stopped, explicit retry preserves the same
  operation ID, preview binding, selected chapters, page budget and source
  authorization. The worker's bounded failed/canceled retry gate remains final.
- If the worker refuses the original retry, retain its safe diagnostic and let
  task detail reopen the JMComic preview with the original source ID and album
  ID. The user must inspect a fresh preview and explicitly submit a new task;
  never switch sources silently, reuse an expired preview, or submit on open.
- Each imported chapter comic uses the persisted collection task's `title`
  exactly as obtained from the accepted preview. Numeric chapter directories
  (`00001`, `00002`, etc.) remain storage identities, never display names. Do
  not append chapter names or feed upstream titles into filesystem paths.
- Scan title overrides apply only to a matching published `jmcomic` / `comic`
  task with a valid nonempty title. Existing numeric titles are updated in place;
  preserve item IDs, paths, media versions and user favorites/tags/progress.
  Ordinary sources and missing/invalid titles retain their previous behavior.
- Historical completed tasks are eligible for title repair during the existing
  bounded publication verification pass after their files are revalidated.
  Repair only active directory items in the bound compatible library whose
  exact path, summed size and latest page mtime match the published manifest.
  Changed/unpublished files, recycled items and incompatible libraries are
  ineligible. This repair uses persisted task facts without refetching metadata,
  changing scan coverage or requiring an unexpired preview.

### On-demand album cover

- The search result action calls the source cover route with the saved JMComic source ID and a canonical album ID matching `[1-9][0-9]{0,11}`. The preview cover route resolves these IDs from the existing unexpired JMComic preview, with its source revision still enabled. Both routes require an administrator session and accept no query parameters. The source route also rejects `Sec-Fetch-Site: same-site` with or without an `Origin` header. Same-origin browser and authenticated CLI requests that omit origin metadata are supported under the existing origin checks. The source route reads the enabled source without creating or reading download previews or tasks. Recheck the source kind, enablement and revision after the network call. The preview route also rechecks preview binding and expiry.
- Search, pagination and metadata preview issue zero cover requests. One explicit cover action sends one cover request for the current album, with its own loading and retry state. No cover metadata or identity is frozen into the operation. Nothing is published, written to media storage or cached.
- The application injects source network authorization and image host configuration. If image discovery is authorized, a validated latest observation may take priority over configured fallback image hosts, up to eight candidates. The worker accepts only the trusted internal DTO and uses the source-selected authenticated proxy. For each candidate the fixed Python bridge tries the canonical thumbnail and original cover paths; it never follows redirects or accepts a caller-provided URL. Deadlines, shutdown/settings cancellation and concurrency reuse the shared read-only query boundary (at most 20 seconds for a cover, also capped by `jmSearchSeconds`).
- Reject non-200 non-image and truncated or oversized responses. Stop incoming transfer above 2 MiB per read, check input width×height (up to 4 million pixels, capped by `jmImagePixels`), and re-encode a thumbnail at up to 640 px per edge, up to 192 KiB JPEG and within `jmOutputBytes`. Go verifies the bounds and JPEG at both hops. Both responses provide only `jpeg` (Base64 of JPEG); no original upstream headers or URLs. `Cache-Control: no-store` applies on both hops.

### Worker environment and bridge

Windows private-runtime and desktop ownership rules are specified in the
[Windows JMComic contract](./jmcomic-windows-contract.md). In managed or
manifest mode an explicit interpreter must be absolute and invalid explicit
configuration never falls back; ordinary unmanaged CLI tool lookup remains compatible.

| Environment key | Meaning / default |
| --- | --- |
| `NAS_COLLECTION_WORKER_JMCOMIC_ENABLED` | Strict `true`/`false`; native default `false`; dedicated Docker image `true` |
| `NAS_COLLECTION_WORKER_JMCOMIC_PYTHON` | Trusted interpreter; native Linux `python3`, Windows `python`; Docker `/opt/jmcomic/bin/python` |
| `NAS_COLLECTION_WORKER_JMCOMIC_RUNTIME_MANIFEST` | Optional canonical absolute private runtime manifest; managed mode never falls back to PATH |

Pin `jmcomic==2.7.12` and its base dependency closure in
`deploy/jmcomic-requirements.txt`, install with `--only-binary=:all: --no-deps
--require-hashes`, and run `pip check`. Requests never install dependencies.
The Docker image includes `docs/third-party-notices.md` with the upstream MIT
notice. Native distribution does not silently install Python.

The embedded bridge is invoked without a shell using `-I -B -X utf8 -c <fixed script>`.
Input is bounded JSON; output is one bounded strict JSON object. `probe` returns
`{version:"2.7.12",protocolVersion:1}` without contacting the site. Other actions
are `search`, `album`, and `download`; only the worker creates their parameters.
On failure, the bridge writes one `{error:string}` JSON object to stdout and exits
successfully; the value must come from fixed Chinese diagnostic categories. The
worker requires exactly one case-sensitive `error` member, rejects unknown or
duplicate members (including escaped-key duplicates and case aliases), accepts
only its mirrored allowlist, and otherwise uses a fixed safe fallback. A
struct decoder with `DisallowUnknownFields` alone does not enforce uniqueness.
Never use raw stderr,
tracebacks, exception text, paths, upstream URLs/responses, queries or credentials
as diagnostic input. Successful action responses retain their existing strict
action-specific schemas and unknown-field rejection.
The worker selects an authenticated loopback proxy using the frozen per-source permission and explicitly
sets it for upstream bootstrap, API and image traffic under the [plugin NAS private network contract](plugin-private-network-contract.md); inherited environment
proxy exclusions cannot grant private-network access.

The bridge fixes `client.impl=api`; configured addresses override the pinned
module's API/image/HTML pools, discovery endpoints and webpage entries inside
the isolated child. Missing configuration retains the shuffled default pool.
The pinned dependency enables API
domain discovery in `JmApiClient.after_init`; a successful discovery replaces
the default pool, while failed discovery retains it. Image hosts may also be
updated from `/setting`. Diagnose target selection from the exact hash-verified
dependency, saved configuration and actual request context: an HTML redirect/publication URL,
a header Referer, or the first default candidate does not prove which node a
running operation contacted. Keep raw upstream URLs out of business logs as
required below. Source evidence: `internal/collectionworker/jmcomic_bridge.py`
and the pinned wheel's `jm_config.py`, `jm_option.py`, `jm_client_impl.py`.
Keep API and image auto-update switches independent: the fixed client's setting
hook retains authentication/version handling while only registering `img_host`
when allowed. Image candidates use configured hosts, without reintroducing the
original image URL host. Derive header Referer values from configured domains.
Both embedded Python bridges use `fixedBridgeProgram`, a zlib/base64 bootstrap
with a24000-character guard. Verify the actual Windows child launch after source
growth; raw `-c <full script>` can exceed CreateProcess limits.

The fixed synchronous API client treats a successful `/chapter` response with
an empty `images` array as a transient node failure. It may call the original
client up to four times for that chapter and records a failed response node only
if it belongs to the original client's candidates. The same authenticated proxy,
upstream transport and caller timeout apply. Persistent empty lists report the
fixed source-response error. A nonempty directory must retain the complete frozen
chapter manifest. An album's source-reported aggregate can disagree with that
manifest: use the complete current chapter catalogue for execution counts and
expose the differing aggregate as described below; never invent missing pages
or describe unlisted pages as downloaded.

Album output retains `{albumId,title,pageCount,chapters:string[],files:int}` and
adds `chapterDetails:[{id,title,pageCount}],selectedChapterIds` and optional
`reportedPageCount` only when the source aggregate differs. Bridge `pageCount`
is the sum of the full current chapter catalogue for identity; public metadata uses the selected
total. Metadata uses `files=0`. Download gets an operation-owned absolute staging directory,
`maxBytes` and `maxFiles`; fixed numeric chapter/page names avoid title traversal.
Use real upstream downloader hooks, finite concurrency, decoded JPEG/GIF pages,
per-image raster validation, budgets, `check_exception=True`, failure collections,
exact selected chapter/page coverage, actual file count, page totals and unchanged
metadata. Upstream `all_success` is insufficient after filtering chapters; verify
the expected selected set independently rather than demanding unselected chapters.
The Go worker independently validates its manifest and raster data before
publication. Partial success, extra non-images and identity drift cannot publish.

### Progress and explicit failed retry

- `Operation` and task detail may include
  `jmcomicProgress:{completedPages,totalPages,bytes,reusedPages}`. Require
  `0<=reusedPages<=completedPages<=totalPages<=MaxFiles`, bounded bytes and no
  regressions within an attempt. Bytes count verified output including reuse;
  preserve final `Operation.Bytes`/`task.bytes` semantics and normal CAS revisions.
- Worker creates `private-state/jmcomic/<operation-id>/` for atomic bounded
  progress/checkpoint snapshots. Never put them in staging (exact media manifest)
  or root `private-state/*.json` (startup operation loader).
- Atomic snapshot replacement may transiently fail while Windows readers hold
  the target. Retry only `PermissionError`, at most 20 attempts separated by
  10ms, then fail; never delete the old valid snapshot to force a replacement.
- Detail progress is optional observational data. Bind it to the expected worker
  operation ID, kind and request hash; unavailable progress must not fail the
  normal task/history response or authorize publication. Avoid filesystem hashing
  or network I/O under the worker's global mutex.
- Only explicit retry of a confirmed stopped failed/canceled operation may reuse
  operation-owned completed pages.
  Preserve active-process, cancellation and recovery-required rules. Retaining
  staging requires consistent handling in both retry cleanup and acquire setup;
  other source kinds keep their original empty-directory behavior.
- `POST /v1/operations/{id}/retry` allows one extra explicit recovery after
  the standard three attempts for JMComic only: the operation must be failed
  with the old fixed directory error, have a frozen catalogue, and have no
  progress, output files, bytes, published directory, checkpoint directory or
  staging entries. The fourth attempt keeps the original request and preview
  and passes normal acquisition checks. A fifth attempt is never allowed.
- Checkpoints bind immutable request, album/chapter/page identity and fixed paths,
  size and SHA256. Before reuse, verify current metadata and reopen ordinary
  raster files with original path/link/root checks. Existence alone is not trust.
  Untrusted/changed content must fail or safely reacquire under owned cleanup;
  never widen budgets per attempt. No generic cache path or byte-range resume.
- Batch is frontend orchestration of at most 10 independent full-album tasks;
  one frozen body/UUID per item, sequential bounded requests, separate accepted,
  failed and unknown outcomes. Unknown results retry original input before preview
  refresh, including after expiry; successes must not be submitted again.

Logs report Chinese business events, IDs and bounded counts; never log search
terms, upstream links, proxy credentials, raw stderr or user authentication.
For failed JMComic acquisitions, the worker logs the operation ID and accepted
safe reason, persists that same reason in `Operation.Message`, and the app
revalidates that message before saving it to the durable task/event. Other source
kinds retain their existing application failure messages. The existing task UI
renders the durable message and requires no JMComic-specific error surface.

## 4. Validation & Error Matrix

| Condition | Expected result |
| --- | --- |
| Missing application session / worker token | 401 |
| Cross-origin application write | 403 |
| Invalid query/page/ID, unknown JSON member, forbidden source parameter | 400 |
| Invalid filter, malformed/duplicate chapter or chapter IDs on another source kind | 400 |
| Explicit null/zero/fraction/string/out-of-range source page budget or page setting on another source kind | 400; no saved mutation |
| Missing historical/new source page budget | Default1500; omitted edits preserve an explicit saved value |
| Selected total exactly at the frozen page budget | Eligible for ordinary complete acquisition |
| Well-formed but unknown chapter in upstream catalogue | 422 |
| Missing or wrong-kind source | 404 |
| Invalid/null/incomplete/duplicate address object | 400, no saved mutation |
| Address refresh during source edit | 409, no stale observation replacement |
| Failed discovery, invalid status or timestamp | 502 for explicit refresh; retain last successful observation |
| Disabled source or changed revision after search | 409 |
| Worker search concurrency exhausted | 429 |
| Plugin disabled or dependency unavailable | 503, other worker capabilities remain available |
| Failed/malformed upstream response | 502, never a successful empty result |
| Upstream chapter repeatedly returns an empty image list | Fixed source-response diagnostic; no preview or acquisition from the empty list |
| Three failed attempts with the old catalogue diagnostic and no output or checkpoints | One explicit retry of the original JMComic operation; reject a fifth attempt or any unsafe staging |
| Unsafe/malformed JMComic bridge error envelope, repeated `error`, or `error`/`Error` aliases | Fixed safe diagnostic; no raw content in logs, task state or events |
| Partial pages, corrupt/non-image output, changed identity, exceeded budget | Failed operation, no published/imported item |
| Valid published comic with numeric chapter directory | Item title equals the accepted task title; path remains numeric |
| Historical active item with exact manifest coverage and old numeric title | Repair title in place during rescan or bounded publication verification |
| Empty/invalid task title, changed files, wrong library or recycled item | No title override or historical title repair |
| Over-budget catalogue | Read-only preview; task/operation creation 422; acquisition rejected |
| Untrusted checkpoint or metadata drift on retry | Reject reuse or safely reacquire; never publish partial output |
| Cancellation | Stop owned process tree; no staging publication |

Cover-specific checks: anonymous/member 401/403; a cross-site request or a source cover request with same-site Fetch Metadata 403; extra query parameters or an invalid direct album ID 400; a missing or non-JMComic source/preview 404; expired preview or a disabled/changed source 409; unavailable/older worker 503; query slots exhausted 429; invalid/missing upstream cover 502. None of these outcomes changes download state.

## 5. Good / Base / Bad Cases

- Good: preview two books without fetching covers; explicitly display one, then display the other while keeping the same confirmation metadata. Base: omit `totalPages` for an older worker and use the configured page limit; retain prior results on an empty destination page. Bad: infer total pages from the last visible result count or reuse a cover across two previews.

- Good: search page 1, preview a selected string ID, confirm a comic library,
  acquire all chapters, validate, publish, scan, and read authenticated images.
- Base: plugin disabled or missing Python; collection history and existing comic
  readers remain available. No database migration or dependency installation.
- Bad: pass a URL as ID, change comic content type to video, retry with a modified
  UUID body, or mark three of four pages as complete. Reject each at its boundary.
- Good selected: preview a large catalogue, choose a budget-valid subset, obtain
  a new preview and import only its complete chapters. Base: old query/page and
  omitted selection keep legacy behavior and hashes. Bad: change selection after
  preview, duplicate IDs or fake 100% progress; none can authorize publication.
- Good budget: configure2000 pages on a JMComic source and publish a complete
  task above1000 pages while ordinary sources keep their generic file limit.
  Base: missing source budget1500, or an old worker's lower advertised ceiling
  shown as the effective preview limit. Bad: change a live source to expand or
  shrink an accepted operation, or silently truncate a1501-page default selection.

## 6. Tests Required

- `verify_jmcomic.py` core and `verify_jmcomic_browser.py --case cover-jump`: validate cover authorization, source/expiry checks and result scope, lazy single/batch loading, retry, cancellation and direct page requests with unchanged filters/selection; assert failure leaves prior results and downloading stays independent. `verify_jmcomic_bridge.py` checks the real pinned bridge image handling on local fixtures, separately from worker protocol fixtures.
- For the search result action, count zero cover requests during search and pagination, one request on click and zero preview/task requests from that click. Check that a late response after a source revision change is discarded, and exercise both cover routes.

- `verify_jmcomic.py --case address-settings`: address defaults, create/edit/read,
  strict rejection, source toggles, refresh observation/config separation,
  search/preview server injection, old preview invalidation, frozen accepted
  download/retry, restart and delayed-refresh CAS. Keep the fixture SHA256-only
  address call records separate from real bridge evidence.
- `verify_jmcomic_browser.py --case address-settings`: all address fields,
  default enabled flags, persistence/default reset, independent actual values and
  timestamp, dirty-form refresh admission, error retention, eight width/theme
  combinations and Escape focus restoration.
- `verify_jmcomic_bridge.py`: real locked dependency and all four API/image
  update combinations with only domain-file/setting transport substituted;
  actual option resolution, node replacement and image candidates. Execute the
  compressed child probe and preserve the command-length guard.

- `scripts/verify_jmcomic.py`: real app and worker with a protocol tool fixture;
  assert auth/origin, paging/empty/error, validation, fixed source rules,
  metadata-only preview, comic-only tasks, identical retry, one download,
  complete four-image import/read, invalid output isolation, retry/cancel,
  restart persistence, current shared schema, disabled/missing/offline capability and local
  task compatibility. Assert that accepted download diagnostics match across
  operation/task/event and both Chinese failure logs; an unsafe or malformed
  error envelope, duplicate keys and case aliases must fall back and cannot
  publish. Assert exact task/item title equality for single/multiple chapters,
  display punctuation without path renaming, rescan correction and automatic
  historical repair after restart, preserving IDs and personal state. This fixture does **not**
  execute the Python bridge.
- `scripts/verify_jmcomic_bridge.py`: exercise the embedded bridge with the installed pinned upstream package and
  controlled offline transport: real search entities, downloader hooks, image
  conversion, partial failure, budgets and fixed path ordering. Assert fixed
  chapter-node failover for transient empty arrays, bounded exhaustion and
  explicit aggregate/catalogue mismatch reporting without extra node retries,
  while missing frozen pages and catalogue drift still fail. Assert fixed
  exception categories using actual dependency exception types, a single safe
  error JSON response, and no raw exception content on stdout/stderr. Record precisely
  where transport is substituted. Probe/import alone is insufficient.
- `scripts/verify_jmcomic.py --case advanced`: real app/worker with a protocol fixture;
  assert filter whitelist/defaults, canonical selected identity, selected output,
  oversized catalogue gate, bounded progress, failures/retry and legacy hashes.
  Real bridge checks separately prove actual hooks, selected completeness,
  verified reuse and corrupt/checkpoint/metadata rejection without live traffic.
- `scripts/verify_jmcomic.py --case page-budget` additionally covers source defaults and strict invalid
  input, create/edit/read/restart, full PATCH preservation, source revision
  invalidation and accepted frozen retry/hash. Check exact1500/default1501,
  custom lower/higher values and legacy worker fallback, and publish/import/read
  more than1000 real fixture images through both services. Keep fixture evidence
  distinct from real upstream transfer.
- `scripts/verify_jmcomic_browser.py`: real application flow at
  375/768/1024/1440 widths, light/dark themes, no overflow, one dialog,
  Escape/focus restoration, search states, preview invalidation, fixed comic
  target, task handoff and real reader page load. Mark intercepted UI-only
  submission/expiry/concurrency responses separately from backend evidence.
- `scripts/verify_jmcomic_browser.py --case advanced`: filters reset/stale isolation,
  selection invalidation, oversized catalogue, independent batch errors/unknown
  UUID retries, real progress/handoff/read and multi-width dual-theme layout.
- `scripts/verify_jmcomic.py --case space`: actual available-space/reserve
  admission and frozen retry. The default API/browser case is `core`; select
  one case per isolated run. Search-batch runs only its own selection cases;
  it must not repeat advanced selected-flow/progress/batch-edge checks.
- Select affected collection/core/release regressions once, following the
  [baseline contract](./baseline-contract.md); do not repeat the same domain
  through both standalone and baseline entries. Reuse Go vet/test/build and Vue
  build results for unchanged artifacts; Vue build already includes typecheck.
  Remove only temporary unit tests generated for this task.
  Do not describe fixture, wheel-resolution or cross-build results as live-site,
  Docker or physical NAS acceptance.

## 7. Wrong vs Correct

Wrong: return an upstream URL or prefetch a cover during preview creation. Correct: resolve the current authenticated preview and return only a validated thumbnail when the user chooses to see it.

Wrong: expose a free-form Python/YAML/URL plugin configuration, trust the
downloader's return value as complete, and import every file in staging.

Correct: accept a validated album ID, run the fixed isolated bridge through the
controlled proxy, compare preview identity and all page counts, independently
validate actual raster files, and use the original durable publication gate.

Wrong: derive a JMComic display name from `filepath.Base(chapterPath)`, rename
the chapter directory with upstream text, or update every comic item globally.

Correct: use the accepted task title only for its validated published directory
items; retain numeric paths and update existing titles without replacing rows.

Wrong: return a traceback or arbitrary exception text, or replace every failed
operation message with a generic app hint after the worker has classified it.

Correct: map known errors to fixed Chinese categories, strictly validate the
error-only envelope and worker allowlist, then revalidate the operation message
at the app boundary before persisting the same safe reason in task/event/logs.

Wrong: display1500 in a browser while preview normalization or publication
still uses the generic1000-file cap; read the current source budget on retry.

Correct: display the effective preview limit, carry it in immutable `MaxFiles`
through legacy gates; new runtime updates retain the original Request/hash while using a separately persisted actual ExecutionBudget for all execution/publication gates.

## Scenario: Source aggregate differs from the current chapter catalogue

### 1. Scope / Trigger

JMComic's album `total_photos` and the complete chapter `images` catalogue can
disagree. Live metadata for1498282 reported185 while its one current chapter
listed182. This proves an inconsistency; it does not establish why three pages
are absent or that the original work contains only182 pages.

### 2. Signatures

The bridge album response and shared `JMComicMetadata` may include
`reportedPageCount?:number`. It describes the full album's source aggregate,
not the selected chapter count. The application creates fixed Chinese notices
in the existing public `CollectionPreview.warnings` array.

### 3. Contracts

- Fetch and validate every chapter before computing the full current catalogue
  sum. Each chapter is nonempty, has the expected identity and remains bounded;
  validate both the source aggregate and catalogue against the full budgets.
- Use the current catalogue sum for bridge `pageCount`, frozen identity and all
  execution/publication checks. The public `pageCount` remains the selected sum.
  An upstream total of zero is an unreported aggregate: omit `reportedPageCount`
  and use the fully validated, nonempty chapter catalogue. Negative or over-budget
  aggregates remain invalid. This does not relax the per-source download budget.
  Emit `reportedPageCount` only on an actual aggregate/catalogue discrepancy;
  omit it for matching/legacy data so ordinary historical identity bytes remain
  compatible. Compare the source aggregate to the full chapter sum even when
  the user selects a subset.
- Show both numbers and explain that this acquisition includes only the current
  frozen catalogue and cannot confirm unlisted pages. Generate that notice from
  validated numbers, not arbitrary upstream warning text. Display it in single
  and batch previews and log only fixed reasons, IDs and counts.
- Execution must refetch and match the frozen complete chapter distribution and
  selection. Every expected selected page must pass existing raster, byte,
  checkpoint, manifest and publication checks. A successful result proves full
  acquisition of that frozen catalogue, never acquisition of unlisted pages.
- Do not silently turn an already accepted task into a different catalogue or
  rewrite its immutable request. Existing mismatch failures require a new user
  preview and submission; ordinary explicit retry rules still apply.
- For JMComic preview422, preserve the existing bounded safe Chinese diagnostic
  at the app boundary and log it. Unsafe messages and unrelated source types
  retain their fallback behavior.

### 4. Validation & Error Matrix

| Condition | Result |
| --- | --- |
| Aggregate and full catalogue match | Existing metadata shape and identity; no mismatch notice |
| Valid185 aggregate and182 current catalogue | Preview182, source aggregate185 and visible uncertainty notice |
| Zero aggregate and2000 valid pages in the current catalogue | Preview2000, no reported aggregate; download still requires a sufficient budget and all frozen pages |
| Subset selected from a matching full catalogue | Selected count without a false aggregate discrepancy |
| Empty chapter, invalid/duplicate/aliased ID or either full budget exceeded | Reject without a usable preview |
| Changed frozen chapter distribution, incomplete or corrupted output | Fail without publication |
| Safe/unsafe JMComic preview error | Preserve safe Chinese category / fixed fallback |

### 5. Good / Base / Bad Cases

Good: inspect the185/182 notice, explicitly submit the182-page current catalogue
and publish only after all182 frozen pages pass. Base: matching counts preserve
old behavior. Bad: label182 files as proof of the original185 pages, infer ads or
deleted pages without evidence, fabricate three pages or drop missing frozen
pages from the manifest.

### 6. Tests Required

Cover aggregate differences in both directions, selected/full catalogue counts,
optional-field compatibility, invalid reported counts, full-budget admission,
visible single/batch notices, safe422 propagation and actual missing frozen-page
failure. Retain partial/corrupt/checkpoint/metadata-drift coverage. Separate
offline fixture image acquisition from live metadata-only preview evidence;
no real user media download is implied by a successful1498282 preview.

### 7. Wrong vs Correct

Wrong: equate an inconsistent album summary with proven truncation, then replace
the cause with a generic unsupported-resource error; or silently accept a lower
count as proof that the original work is complete. Correct: expose the difference
and bind explicit acquisition to every page of the complete current catalogue.
Evidence and the consciously revised completeness meaning are recorded in
`.trellis/tasks/archive/2026-12/12-19-comic-preview-1498282/{prd.md,reproduction.json,research/page-count-contract.md}`.

## Scenario: Download only new chapters

### 1. Scope / Trigger

The single, selected and batch JMComic dialogs request incremental previews for the selected acquisition target.

### 2. Signatures

`POST /api/collection/previews` accepts `incremental:true` and optional `libraryId:number` for JMComic. Zero or omitted resolves to the managed `complete` comic library. The public response adds `jmcomicIncremental:{libraryId,excludedChapterIds,pendingChapterIds?,noNewChapters}`. The worker continues to use its existing explicit `chapterIds` protocol.

### 3. Contracts

- Scope coverage to the configured source, album, chapter ID and normalized actual target library path. Completed coverage requires an indexed nonmissing, nonrecycled directory, exact direct-page manifest count, bytes and modification version, and a ready/imported task. Outstanding tasks include reconciliation and published tasks waiting for an import retry. Hand-added chapters do not establish source identity.
- Intersect the original selection with missing IDs in catalogue order. If trimming a nonempty plan, freeze it via the worker's existing chapter preview and verify the ordered full chapter IDs and page distribution across both metadata reads. Use only remaining chapters for the page budget. Empty plans are displayable and use zero selected pages.
- Recheck target and coverage while holding the existing task submission lock. Apply UUID replay first. Include source and target in incremental fingerprints; legacy explicit previews retain their original fingerprints. A retry uses the original chapter list and cannot overlap another active or published task for that target.

### 4. Validation & Error Matrix

| Condition | Result |
| --- | --- |
| All selected chapters already covered or reserved | Metadata preview with `noNewChapters:true`, task submission409 |
| Frozen target or coverage changed |409, request a new preview |
| Worker returns inconsistent catalogue or identity |409 for catalogue drift, 502 for invalid identity |

### 5. Good / Base / Bad Cases

With chapters11 and12 published, a preview of catalogue11/12/13 sends only13 to acquisition. A different source with the same album number retains its own coverage. Selecting only covered chapters yields a zero-page preview.

### 6. Tests Required

`verify_comic_series.py` checks two-to-three chapter growth, worker invocation with only the new ID, source separation, stable old Items, empty submission refusal and stale concurrent preview refusal. The browser verifier checks single and batch selection using the actual local application.

### 7. Wrong vs Correct

Wrong: remove downloaded chapters from the catalogue before validating an accepted preview. Correct: retain the full ordered catalogue and freeze only the subset sent to acquisition.
