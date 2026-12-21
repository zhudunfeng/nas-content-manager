# Capability settings contract

## Scope and ownership

`internal/app/capability.go` owns the administrator API and public DTOs. The
optional typed `CapabilityHost` is injected through `RunOptions`; the desktop
controller implements it. Ordinary CLI and Docker service processes expose a
truthful read-only deployment view. They cannot write another process's profile,
modify compose/environment files, or operate arbitrary host commands.

The same page renders independent worker-owned [download runtime settings](./download-settings-contract.md) through `/api/collection/settings`. They are editable without host restart in desktop, CLI and Docker modes. Do not route them through CapabilityHost or profile apply.

The same frontend page also renders app-owned local upload settings via the
separate `/api/uploads/settings` API. The enable switch is editable by
administrators in every deployment mode and takes effect immediately. Upload
image pixel limits and their frontend setting have been removed; the app-owned
switch is not a `CapabilityHost` field and does not widen the host configuration API. See
the [upload contract](./upload-contract.md) for persistence and runtime gating.

GET is a local snapshot. It performs no network check, dependency installation,
secret materialization, or process restart. Plugin states use the existing
desktop worker capability and initialization state; a completed installer never
substitutes for a ready worker. Search configuration, RSS/source history, and
actual connection readiness remain distinct states.

## HTTP contract

- `GET /api/capabilities` returns `CapabilitySettings` directly.
- `PUT /api/capabilities` accepts exactly
  `{revision:string, requestId:string, values:Record<string,string>, apply:boolean}`.
  The top level and nested patch reject duplicate keys, unknown keys, nulls,
  invalid types and additional objects. The normal 64-KiB JSON limit applies.
  A stale revision or a reused UUID with different intent returns409. Unknown
  responses must retry the exact original UUID and complete body.
- `POST /api/capabilities/check` accepts `{}` and checks the currently active
  qBittorrent, Torznab and collection connections. It never applies saved values,
  installs a dependency, restarts a service, or acquires media. Worker detection
  reuses the existing authenticated capability and bounded directory challenge;
  Torznab uses the existing bounded search adapter. Per-source RSS/external
  connection tests remain in the existing collection source APIs.
- All routes use the default-deny administrator session boundary and existing
  same-origin request checks. Viewer access is403; unauthenticated access is401.

`CapabilitySettings` is
`{revision,mode,editable,message,restartPending,fields:[],states:[]}`.
Each fixed field includes key, Chinese label/description, group, type, options,
effective value, saved value, configured flag, source and overridden flag.
Secret value/savedValue are always empty; only configured presence is public.
Each state includes kind, name, state and a sanitized Chinese reason.

Fixed keys are `collectionMode`, `comicEnabled`, `videoEnabled`, `downloadMode`,
`downloadRoot`, `downloadEngineRoot`, `qbURL`, `qbUsername`, `qbPassword`,
`searchMode`, `searchSourcesFile`, `sourceName`, `sourceURL`, `sourceAPIKey`,
`workerURL`, `workerToken`, `workerReadRoot`, `workerAllowHTTP`. Secrets are
`qbPassword`, `sourceAPIKey`, `workerToken`; blank/omitted secrets preserve prior
values. Do not trim password bytes. Changing a connection address or qB username
requires a fresh corresponding secret, including when the old connection came
from legacy `bt.json`. Native download/search only offer disabled/external;
managed Docker installation continues using its existing helper API.

## Persistence, activation and precedence

The desktop profile owns `capabilities-private/owner.json`, bounded strict
`state.json` schema1, and revision-named secret/source files. Reject links,
aliases, unknown directory ownership and nonregular targets before modifying
permissions. Preserve desktop.json schema2 and legacy bt.json schema1.

Save versioned immutable secret/source files first, validate through the shared
`app.LoadConfigWithLookup` and existing path/publication gates, and atomically
replace state.json last. Failure preserves the previous configuration pointer.
Only saving does not mutate the running connection's password or source file.
Ordinary single-source Torznab input produces a private standard sources JSON;
the optional advanced sourcesFile retains its original supported format.

`apply:false` only saves. For `apply:true`, the handler sends and flushes the
successful response before requesting the existing controller command queue.
It must not synchronously wait for its own HTTP service to stop. There is one
serialized lifecycle owner, no second scheduler or executor. Repeated application
of the same accepted revision does not restart again. New saves are refused while
an application is queued. Keep at most32 persisted request receipts and prune
only fixed revision-named private files, preserving the active revision and
receipt references. A process restart loads saved settings as expected.

Explicit CLI collection mode remains above process environment, then the
executable-adjacent .env snapshot, then saved capability/legacy configuration,
then defaults. Track process versus dotenv source when merging, rather than
guessing later. Present-but-empty environment values mask lower sources. Legacy
NAS_DOWNLOAD_ENABLED/NAS_TORRENT_SEARCH_ENABLED keep priority over saved mode.
Internal restarts do not reread .env or mutate global environment. Use the same
capability lookup for managed worker startup and both dependency final probes.

## Verification

Use `python -B scripts/project_env.py -- ...` for all commands.
`scripts/verify_capabilities.py --binary <desktop.exe>` runs a real Windows
desktop against local qB/Torznab fixtures. It verifies read-only GET, explicit
save/apply separation, real activation and restart recovery, process/dotenv/CLI
sources, no secret disclosure, request idempotency/CAS, credential identity
changes, invalid-root atomic rollback and bounded connection checks.

Temporary Go tests cover persistence, lookup precedence, pending versus active
secret references, rejected configuration, CAS and duplicate lifecycle commands;
remove newly generated unit sources after execution. Run Go vet/build/tests and
frontend checks as the enclosing task requires. Controlled local fixtures do not
prove clean Windows packaging, real providers/peers, Linux/Docker, or target NAS
acceptance.

## Validation and error matrix

| Condition | Required result |
| --- | --- |
| Missing session / viewer session | 401 / 403 before reading private settings |
| Write through CLI or Docker deployment | 409; deployment retains configuration ownership |
| Unknown, duplicate, null or nontext values | 400; no persistence or restart |
| Stale revision / same UUID with changed intent | 409; retain the accepted configuration |
| Changed connection identity without fresh secret | Reject the complete save; retain the old pointer |
| Invalid root or private-file write failure | No partial activation; previous state remains readable |
| Unknown HTTP result | Retain the original revision, UUID, values and apply flag for reconciliation |

## Good, base and bad cases

- Good: save a changed qB connection with a fresh password, inspect saved versus effective state, then explicitly apply and verify the restarted connection.
- Base: saving an unrelated field with blank secret values preserves existing secrets and does not restart the service.
- Bad: change the service identity while silently retaining its old credential, or label a saved configuration as active before the controller restarts.

## Wrong versus correct

```typescript
// 错误：结果不确定后生成新请求，丢失原应用意图。
await save({ ...intent, requestId: crypto.randomUUID(), apply: false })
// 正确：重用冻结的完整请求，依赖服务端幂等回执完成对账。
await save(frozenIntent)
```

Wrong: wait for service shutdown inside the request being served. Correct: send and flush the accepted response before enqueueing the existing serialized controller restart.
