# Research: JMComic chapter page budget

- Query: Locate the current page budget and smallest complete frontend-configurable implementation with a default of 1500 pages.
- Scope: internal repository, no external research required
- Date: 2026-12-10

## Findings

### Existing behavior and files

- `internal/app/collection_config.go:13-39`: generic application `CollectionConfig.MaxFiles`, `NAS_COLLECTION_MAX_FILES`, defaults to 1000 and validates 1–10000.
- `internal/collectionworker/config.go:38-39,108`: generic worker file limit `NAS_COLLECTION_WORKER_MAX_FILES`, also default1000 and range1–10000.
- `internal/app/collection_preview.go:239-240`: every worker preview freezes `min(application.MaxFiles, capabilities.MaxFiles)` in `PreviewRequest.MaxFiles`. The JMComic branch starts around252. Merely changing a UI fallback cannot raise this effective limit.
- `internal/collectionworker/tools.go:147-164`: missing worker MaxFiles inherits configured generic limit; larger-than-configured requests are rejected. `service.go:310` advertises that generic ceiling, `service.go:328-329` normalizes operations from preview intent.
- `internal/app/collection_preview.go:320`: private `OperationRequest` retains the exact MaxFiles of the preview. Task creation at404 rejects oversized JMComic metadata. Do not add mutable selection or budget into task submission after preview.
- `internal/collectionworker/jmcomic.go:315-325,359-389`: metadata compares selected total page count with input.MaxFiles and returns OverBudget. Full album and chapter metadata remain bounded by10000. `jmcomicIdentity` preserves old full-album serialized fields; selected metadata keeps ordered chapter IDs and actual per-chapter counts.
- `internal/collectionworker/jmcomic.go:421-471`: acquire rejects frozen over-budget metadata, passes MaxFiles to the bridge, checks downloaded file count equals selected page count, then independently inspects files using the frozen MaxFiles.
- `internal/collectionworker/jmcomic_bridge.py:23,51,182,296-304,352-356,391`: MAX_FILES10000 is an absolute metadata/image ceiling, distinct from per-task request maxFiles. The real downloader enforces the frozen budget before image transfer, for chapter metadata, retained files, decoded pages, checkpoint/progress and final completeness. No algorithmic bridge change is needed if the existing MaxFiles transport is reused.
- `internal/app/collection_worker.go:164-166,212`: output validation currently checks the *live generic application* MaxFiles/MaxBytes. This is a later gate that must be considered for any JMComic-specific cap exceeding1000 or for retry after settings change.
- `internal/app/collection_runtime.go:116,198,218,347`, `collection_import.go:275`, `automation_import.go:175`, `collection_preview.go:419`: callers of output validation, covering initial publication, post-publication recheck, importing, historical verification and non-worker paths. A JMComic-only budget must survive all relevant gates without globally widening unrelated sources.

### Existing configuration patterns

1. Per-source saved public settings: `CollectionSource` / `collectionSourceInput` in `internal/app/collection_models.go:15-57`; CRUD in `collection_api.go:107-278`, JSON body persistence in existing `collection_sources`, readers in `collection_store.go:133-163`. This needs no schema migration. `allowPrivate` is the closest analogy: it is validated, saved, reflected in frontend source form, injected server-side into private preview intent and frozen for retries. Source revision is rechecked after upstream work (`collection_preview.go:332-339`).
2. Per-source refresh interval: `collection_api.go:134-142` defaults and validates `RefreshMinutes`; `CollectionSourceDialog.vue:31` initializes it and source form provides a numeric input with Chinese explanation. This is the simplest numeric configuration precedent.

`web/src/types.ts:483-527` owns source public/input types. `CollectionSourceDialog.vue:22-35,66-83,149-159,198-205` owns defaulting, type-change cleanup, full save body and JMComic explanation. `CollectionCenter.vue:251-253` builds an independent *full PATCH body* to toggle enabled state, so a new page field must be preserved there. `scripts/verify_jmcomic.py:253-258` has another full edit helper; legacy omission should preserve a saved explicit page budget rather than accidentally resetting it.

### Frontend download flow

- `web/src/components/CollectionJMComicDialog.vue:343,431,455`: selected and batch previews expose only a generic over-budget warning today; the current numeric budget is not shown.
- Source editing is the natural persistent admin control: add an explicitly named integer field such as `jmcomicMaxPages`, display default1500, and explain that the sum of selected chapter pages is counted per task/per album. Each batch item is an independent full-album task (maximum10 per batch).
- Publish the effective budget in preview metadata (e.g. optional `maxPages`) if an effective worker/application ceiling can differ from the saved source setting; otherwise display source value with accurate ceiling caveat. New optional wire fields should use `omitempty` in persisted/hash-bearing structs.

### Approach comparison and recommendation

**A: source-specific page setting, reuse private MaxFiles (recommended)**. Default legacy/new JMComic source to1500. Validate integers1–10000; reject JMComic fields for other source kinds. Persist with source JSON, inject its normalized value into private preview MaxFiles, and carry that exact value through accepted task retries. Keep no direct browser maxFiles/worker-policy override on preview/task endpoints. The app/worker generic default1000 gates must be explicitly reconciled: either introduce a JMComic-specific accepted ceiling/capability while keeping generic limits, or raise generic defaults consistently and retain administrator-set lower limits as ceilings. If using a ceiling, frontend must disclose the effective minimum. Publication must validate against the accepted JMComic task budget as well as absolute10000, not a lower live source setting. This needs complete end-to-end validation but avoids new mutable task input and bridge configuration.

**B: global collection maxFiles capability setting**. Raise generic app+worker defaults to1500 and expose their setting through desktop capability configuration. This fits process-wide budget policy but changes all collection kinds, does not naturally provide frontend writes in ordinary CLI/Docker mode (`capability-settings-contract.md` makes those read-only), and introduces runtime restart/activation complexity. Not recommended for a JMComic-focused request.

Do not simply set a UI1500 constant while retaining min(1000,1000), or expose a page field that can never exceed an undisclosed generic ceiling. Do not update old accepted request MaxFiles/hashes when source settings change. An over-budget preview stays metadata-only and allows smaller complete chapter selection; no page truncation.

## Verification

- All commands should be prefixed `python -B scripts/project_env.py --`.
- `go vet ./...`, `go test ./...`, `go build -o .runtime/.../nas.exe ./cmd/nas`, and worker build `./cmd/collection-worker` (verify actual cmd directory before invoking).
- `powershell -NoProfile -Command "npm --prefix web run typecheck"` and same build, because project_env deliberately rejects direct Windows.cmd shims.
- `python -B scripts/verify_jmcomic.py --binary <app> --worker-binary <worker>` and `verify_jmcomic_advanced.py` with same flags: actual app+worker and controlled Go protocol fixture.
- `python -B scripts/verify_jmcomic_bridge.py`: actual pinned jmcomic package, offline transport, real downloader hooks and page/file budget enforcement. Its report explicitly separates controlled transport from real upstream execution.
- `verify_jmcomic_advanced.py:69,134,148` hardcodes the harness's100-file worker/application budgets; `verify_collection.py:122,134` sets both env caps100. `verify_over_budget` expects102 pages to exceed that100. Update these fixtures deliberately if the new semantics make JMComic separate from generic caps; do not silently rewrite unrelated verification meaning.
- Meaningful new checks: missing source budget1500; source save/read/restart; exact1500 accepted and1501 blocked; custom lower/higher budgets; zero/negative/fraction/string/out-of-range rejection or explicitly documented omission default; only-JMComic admission; source toggle preserves setting; source edits invalidate fresh previews; accepted tasks retain original budget after source edits; publication/import with >1000 genuine fixture images; batch budget per album; unchanged old request hash.
- Existing browser verifiers run the real app through `--serve` info files; add frontend create/edit/persist/error and responsive checks there. Existing source form and dialog styles should suffice without a visual redesign.

## Related specs

- `.trellis/spec/backend/jmcomic-contract.md`
- `.trellis/spec/backend/collection-contract.md`
- `.trellis/spec/backend/plugin-private-network-contract.md`
- `.trellis/spec/backend/capability-settings-contract.md`
- `.trellis/spec/frontend/app-contract.md`
- `.trellis/spec/guides/cross-layer-thinking-guide.md`

## Caveats / Not Found

- `.trellis/.current-task` still pointed at local-media-upload during research; output uses the explicitly assigned JMComic task directory and does not alter the older task.
- CodeGraph is installed and indexed. Confirmed `codegraph query jmcomic --limit20` returns actual worker symbols; access through wrapped PowerShell to preserve repository cache/temp environment. Supplemented with rg and direct code reads for precise field flow.
- No upstream behavior, live network, Docker, or NAS claims are established by this research.
