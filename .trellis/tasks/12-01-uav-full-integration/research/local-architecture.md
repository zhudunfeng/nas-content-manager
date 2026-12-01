# Research: UAV local integration architecture

- Query: Map the current UAV search, preview, durable download, private credentials, runtime and verification paths, and identify the changes needed for authenticated/anonymous access and user-selectable playback routes.
- Scope: internal
- Date: 2026-12-01
- Method: Read the current Trellis task/workflow and UAV contracts; use `codegraph query uav`, `codegraph query prepareCollectionExternal` and `codegraph query requestPreview` first, then targeted source reads and `rg` for fields. Commands inherited `. ./scripts/project-env.ps1` where running CodeGraph. No product files changed.

## Findings

### Existing capability and missing surface

The current adapter supports exactly `jable`, `missav`, `hanime1`, `huangguo` and `supjav`. It supports anonymous keyword search, metadata preview and one selected video/episode download, then the shared publication and library scan. It always asks the upstream crawler for `resolution="highest"`. SupJav has an internal ordered failover across EVS/FST/VAS/LUC/VOE/TV/ST, but neither a route list nor an explicit route choice is exposed to the browser. No source credential, Cookie, site login, authentication mode, resolution choice or direct canonical-ID input exists in the current dialog.

This is confirmed by `internal/collectioncontract/uav.go:13` (`UAVSearchRequest` has only site/query/page), `internal/collectionworker/uav_bridge.py:351` (resolve), `internal/collectionworker/uav_bridge.py:360` (highest resolution), and `web/src/components/CollectionUAVDialog.vue:33` (fixed default site).

### Files found and responsibilities

| File | Existing role | Likely extension |
| --- | --- | --- |
| `internal/collectioncontract/uav.go:13` | Shared fixed-site search request/result and validation | Add reviewed site IDs, authentication/options contracts, bounded metadata/route DTOs and independent validation |
| `internal/collectioncontract/models.go:48` | Private worker `PreviewRequest` | Add optional authenticated access snapshot and route/resolution selectors |
| `internal/collectioncontract/models.go:75` | Private durable `OperationRequest` | Propagate identical optional selections/access snapshot while preserving old serialization |
| `internal/app/collection_models.go:15` | Public `CollectionSource`, private write-only source input | Publish only authentication mode/configured status; accept write-only site credentials and explicit clear |
| `internal/app/collection_api.go:102` | Source save validation and revision update | Validate new UAV-only settings, preserve blank secrets on edit and reject cross-kind inputs |
| `internal/app/collection_store.go:20` | `collectionPrivate` storage including operation and external secret snapshots | Store UAV private access snapshots using the existing private-file boundary |
| `internal/app/collection_store.go:63` | Server-generated UUID private file path | Reuse for immutable source credential references and preview/task snapshots |
| `internal/app/collection_external_store.go:68` | Existing immutable write-only connection pattern | Useful model for safe source secret replacement before DB publication |
| `internal/app/collection_uav.go:10` | Authenticated app search endpoint and source revision recheck | Read source access privately, forward only trusted settings to worker; add metadata/options/auth probe endpoints if needed |
| `internal/app/collection_preview.go:123` | Public preview request validation and worker request creation | Accept selected route/resolution, bind source access privately and freeze selection in preview |
| `internal/app/collection_preview.go:300` | Constructs immutable private operation request after preview | MUST copy each new field exactly; omission breaks later request binding |
| `internal/collectionworker/service.go:29` | Private `savedOperation` and in-memory `savedPreview` | Existing durable secret-safe persistence can hold immutable permitted access; public `Operation` remains separate |
| `internal/collectionworker/service.go:241` | Fixed worker routes | Register only fixed new routes, preserve Bearer auth and no-store behavior |
| `internal/collectionworker/service.go:588` | `requestPreview` reconstructs preview fields from operation | MUST copy every new private field for equality/hash/idempotency consistency |
| `internal/collectionworker/tools.go:133` | Cross-kind validation and budget normalization | Reject authentication/route fields on every other adapter; independently validate UAV selectors |
| `internal/collectionworker/uav.go:38` | One-shot JSON bridge input | Add reviewed private access, metadata action and selectors; increase input bound only if necessary and consistently |
| `internal/collectionworker/uav.go:218` | Worker search with concurrency slot, 30s timeout and sanitization | Apply same source access and fixed site validation; do not log query or secrets |
| `internal/collectionworker/uav.go:268` | Resolve with output URL/header/identity checks | Validate selected route identity and exact resolved route; expose safe labels only |
| `internal/collectionworker/uav.go:317` | Canonical identity hashes site, video ID and safe title | Keep expiring URLs/credentials out; route/resolution should instead bind request intent |
| `internal/collectionworker/uav.go:337` | Download retries SupJav candidate failures | Preserve cleanup/budget accounting; explicit route needs defined fallback behavior |
| `internal/collectionworker/uav_relay.go:86` | Per-hop CDN header recomputation | Keep account secrets scoped; never treat Cookie/Authorization as global media headers |
| `internal/collectionworker/uav_bridge.py:89` | Requests/curl transport interception and fixed proxy | Inject site-scoped authenticated sessions here; handle cross-origin redirects without leaking secrets |
| `internal/collectionworker/uav_bridge.py:185` | Fixed-site search + Huangguo episode expansion | Extend based on upstream site-specific browser interfaces, not arbitrary URL crawling |
| `internal/collectionworker/uav_bridge.py:325` | SupJav route selection and finite manifest probing | Return safe route options and resolve a selected route without exposing URLs |
| `internal/collectionworker/uav_bridge.py:409` | Strict action/input whitelist and provenance probe | Expand whitelist explicitly; retain probe as offline and enforce all bounds |
| `web/src/types.ts:329` | Fixed site union and safe search DTOs | Add typed site/options/access/route metadata consistent with Go |
| `web/src/types.ts:407` | Public source and source-input types | Add write-only credential inputs and safe status fields |
| `web/src/components/CollectionSourceDialog.vue:139` | Source form save; secrets never prefilled | Add authentication mode/site and write-only masked values with explicit removal; clear hidden fields on kind/site changes |
| `web/src/components/CollectionUAVDialog.vue:75` | Search generation/abort and selected preview | Add safe route/resolution selection; selection changes invalidate preview but preserve an already accepted uncertain submission |
| `web/src/components/CollectionCenter.vue:189` | Opens video dialog with source snapshot | Usually only copy changes; source saved event may update mode/status |
| `docs/uav.md`, `docs/api.md:272`, `docs/collection.md:21` | Current user/API guide excludes account/Cookie | Rewrite after actual integration, including authenticated vs anonymous behavior and route semantics |
| `.trellis/spec/backend/uav-contract.md` | Main fixed five-site anonymous adapter contract | Must deliberately update exclusions and signatures after reviewed new capability matrix |
| `.trellis/spec/backend/uav-windows-contract.md` | Immutable runtime/source/desktop contract | Update only if source/dependency changes; bridge-only changes do not justify changing provenance |

### Existing private configuration/storage pattern

- `CollectionSource` is public; it currently has only `HasSecret` for an RSS private address, plus `APIConfigured` for external connections. Treat these flags as metadata rather than reusing their existing meaning silently (`internal/app/collection_models.go:15`).
- `collectionPrivate` is a generic private file DTO with URL, operation request, identity, source revision, worker identity and optional external snapshots (`internal/app/collection_store.go:20`). Files live under `DataDir/collection-secrets/<server-generated UUID>.json`, with 0700 directories, 0600 files, temporary write + sync + rename, and a 2MiB ordinary-file read limit (`collection_store.go:63`, `collection_store.go:72`, `collection_store.go:111`).
- External connections already create a NEW immutable secret UUID in `prepareCollectionExternal` and commit the source reference with the public DB update (`internal/app/collection_external_store.go:68`). This is the better pattern for new credentials: overwriting a source-ID private file before DB commit could change effective credentials if the DB write fails. Either use immutable references or explicitly guarantee atomic binding/version selection.
- Preview private files and accepted task private requests already freeze input. Authenticated execution should freeze the same permitted credential snapshot or immutable secret reference at preview/acceptance, so an unrelated later source edit cannot silently change the accepted task's login/route intent.
- Worker `savedOperation.Request` is persisted only in its private-state directory, with 0600 atomic writes (`internal/collectionworker/service.go:29`, `service.go:519`). Public operation responses contain only `saved.Operation`, never the private request. This separation should remain intact.
- Backup exclusions include `source-secrets` and `worker-state` (`internal/app/backup_format.go:67`); adding authentication should not silently include credentials in ordinary backups.

### Binding and idempotency traps

1. New request fields must use `omitempty` and preserve historical field ordering. Other adapter hashes and accepted UUIDs must keep matching their original serialized requests.
2. Update BOTH `internal/app/collection_preview.go:300` and `internal/collectionworker/service.go:588`; these construct new structs field-by-field and will otherwise discard selected route/auth state.
3. `validateRequest` rejects cross-kind selectors before per-kind processing (`internal/collectionworker/tools.go:133`). Add all new UAV selectors/access fields to the same cross-kind boundary.
4. The worker checks already accepted request IDs before expiry in `startHTTP`; preserve this behavior. Client `TaskInput` retains a stable UUID after an uncertain result (`web/src/components/CollectionUAVDialog.vue:125`).
5. Route/resolution changes invalidate a preview BEFORE submission. Once submission outcome is unknown, lock the intent and retry exactly the same body; do not silently switch a route or produce a new request ID.
6. App search rereads the source revision after worker execution (`internal/app/collection_uav.go:66`), preventing late results from an edited/disabled source. Preserve this for metadata/options/auth checks.

### Existing runtime and process boundary

- The trusted embedded bridge is executed with `-I -B -X utf8 -c`, fixed stdin JSON and sanitized output, through `callUAV` (`internal/collectionworker/uav.go:190`). It is not an arbitrary CLI/GUI plugin interface.
- Current bridge input is max8192 bytes and strict keys action/site/query/page/videoId/proxy/sourceOffset. Output is max1MiB; site responses are max4MiB. Extra credential/cookie sizes must fit explicit reviewed limits, or all affected limits must be changed together (`uav_bridge.py:19`, `uav_bridge.py:409`).
- `toolEnvironment` clears inherited user config, HOME/profile/temp, arbitrary proxy credentials and supplies the worker-owned proxy (`internal/collectionworker/tools.go:73`). Never use upstream GUI global credential cache or shared per-user files as authoritative access state.
- Runtime identity is UAV3.8.4 / `d40f09457fbd38dd7dc94580637242afafaf3939` / source SHA256 `88934f8920f836b064212a6d997a0eedb9a8149e38d112569d8c766dae208b41`. This is checked independently in bridge constants/provenance, `internal/uavruntime/contract.json`, runtime loaders, Docker source ADD and build tooling. A bridge adapter extension against already installed modules can retain this pin; a real upstream upgrade requires synchronized new provenance, runtime inventories/bootstrap assets, Docker, notices and fixtures.
- Runtime/build lockfiles: `deploy/uav-requirements.txt`, `deploy/uav-build-requirements.txt`; assemblers: `scripts/uav_runtime.py`, `scripts/uav_bootstrap.py`; native validation: `internal/uavruntime/runtime.go`; immutable bootstrap: `internal/uavbootstrap/`. Do not change all these merely to add a source form field.
- The `probe` action only checks local imports/version/provenance and must remain offline. Authentication validity is a separate bounded online operation, not evidence from capability `available`.

### Authentication and route integration recommendation

Use the existing source + preview/task pipeline. Give a UAV source explicit site-scoped authentication configuration (anonymous/account/Cookie/token only where the upstream supports it), publish only safe configured/mode metadata and keep secret inputs write-only. Use a fixed reviewed per-site access DTO rather than arbitrary headers, proxy overrides, browser execution or generic config dictionaries. The upstream researcher determines exact supported auth fields/sites; this local research does not invent them.

Have metadata/options resolve return safe route IDs/labels, available resolutions and episode metadata without URLs. The browser submits site/video ID + optional reviewed route/resolution; the app injects source credentials privately and the worker revalidates all fields. Persist accepted selections in the immutable task request; choose a clear distinction between automatic route mode (existing bounded fallback) and an explicit route mode (must not silently choose another line unless the user selected fallback).

Site cookies/session tokens require per-origin HTTPS scoping in BOTH requests and curl transport wrappers. Existing transport manually follows redirects while retaining kwargs (`uav_bridge.py:112`, `uav_bridge.py:143`), so a naive global `Cookie` or `Authorization` header could leak on cross-origin hops. Keep credentials in host-scoped cookie jars or recompute/remove sensitive headers per redirect. Login credentials must not be repeated to redirected third-party hosts. Media relay currently permits only Referer/Origin plus a separate precise Huangguo CDN scope; preserve this boundary rather than allowing arbitrary authenticated headers globally.

Authenticated/expired/denied states should become fixed bounded Chinese errors (`safe_bridge_error`, `uav_bridge.py:380`; app sanitizer in `internal/app/collection_worker.go:72`). Do not log raw upstream errors, auth responses, token/Cookie values, media URLs, search queries or titles. Existing safe site/videoId/page/count logs can include safe selected route IDs/mode if useful.

### Verification paths and meaningful additions

| Harness | Existing coverage / intended use |
| --- | --- |
| `scripts/verify_uav.py:157` | Real app + worker protocol, preview/task/import behavior with controlled fake bridge; CLI requires `--binary`, `--worker-binary`, `--ffmpeg`, optional new owned `--root` and `--serve` |
| `scripts/verify_uav_bridge.py:181` | Actual locked upstream classes against offline site fixtures, plus real native HLS/downloader checks; add each auth branch, token denial/expiry, source options, all route selections and redirect secret-scope assertions here |
| `scripts/verify_uav_browser.py:17` | Real isolated app UI, site selection, Unicode search, errors, unknown submissions, responsive/theme and player; requires `--info` from verifier serve mode; add source auth retention/clearing and route-driven preview invalidation |
| `scripts/verify_uav_runtime.py:103` | Go/Python runtime identity/adversarial manifests, optional real manifest `--manifest`; needed if runtime pin/closure changes |
| `scripts/verify_uav_bootstrap.py:79` | Real Windows runtime bootstrap and desktop lifecycle; needed if generated runtime/bootstrap assets change |
| `scripts/verify_collection.py`, `scripts/verify_jmcomic.py` | Existing collection and other plugin compatibility; old request-hash/retry behavior must stay passing |
| `scripts/verify.py` | Base API/storage/media integration regression after cross-layer changes |

Minimum additional contract assertions: blank secret edit retains prior value; explicit clear returns anonymous; unknown/cross-site credential fields rejected; source revision conflict does not mutate active auth; no secrets in public source/preview/task/list/events/diagnostics/logs; authenticated search and later execution use consistent snapshots; all new sites' canonical IDs accepted/rejected independently; explicit route honored and automatic fallback does not reset budgets; changed route invalidates preview; unknown submission retries identical UUID after restart; failed login/expired session gets fixed diagnostic and no publication.

## Related Specs

- `.trellis/spec/backend/uav-contract.md` — bounded identities, private bridge, no URLs/secrets in public records, finite HLS and no-overwrite publication.
- `.trellis/spec/backend/uav-windows-contract.md` — immutable runtime source closure, explicit path rules, desktop process ownership, complete distribution material.
- `.trellis/spec/backend/collection-contract.md` — source revisions, private intent, durable reconciliation and exact scan coverage.
- `.trellis/spec/backend/family-sharing-contract.md` — management routes default admin-only; per-account async state and real-cookie authentication remain required.
- `.trellis/spec/frontend/app-contract.md` — strict Vue/TypeScript types and dialog/async/accessible interaction.

## Caveats / Not Found

- This report does not inspect upstream capabilities or claim that the current five anonymous sites represent all upstream functionality. That is a separate research topic.
- No live site credentials were present/used; no authenticated live-site access or real Docker/NAS run was performed. Offline fixture success cannot be called live acceptance.
- CodeGraph reports stale line numbers for some functions (for example query lists worker `uavSearchHTTP` at218 while the read file currently places the comment at223). Source paths and named symbols are authoritative; implementation should check current line numbers.
- CodeGraph CLI in this environment accepts `query <search> --limit <n>`, but not the guessed `--type` or callers `--depth` flags. Use documented `--help` for further selectors. Windows `rg` file globs must use `-g` under a directory rather than passing paths containing literal `*`.
- No code or generated unit-test source was written, so there are no research-created test files to remove.
