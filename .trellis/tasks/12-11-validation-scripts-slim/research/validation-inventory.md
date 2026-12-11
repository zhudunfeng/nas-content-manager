# Research: verification script inventory and overlap

- Query: 精简 scripts/ 中验证相关脚本，仅保留必要的，防止重复校验。
- Scope: internal; Python AST inventory, actual call sites, CodeGraph symbol/caller lookup, current CI and specs.
- Date: 2026-12-11

## Findings

### Scope and evidence

There are 61 `scripts/verify*.py` files, totaling about 1.67 MB. No runtime integration suite was executed during this research. The files contain real HTTP, SQLite, filesystem, decoder, process lifecycle and browser checks. Similar names do not establish redundant coverage. Most domain scripts import harness helpers without calling the base domain's full suite.

CodeGraph is installed at `D:/adunsoftware/nodejs/codegraph.cmd`. `query self_test`, `query AdvancedCheck`, and `callers run_jmcomic` locate the relevant functions. AST and `rg` supplement its limited dynamic Python call resolution. `.trellis/.current-task` still referred to the previous task when research began; this report follows the explicit parent assignment to this task directory.

### Existing actual orchestration

- `scripts/verify_baseline.py:37` defines nine cases: core, account, downloads, search, engines, external, components, collection and release. It does not enumerate or execute every `verify*.py` file.
- `scripts/verify_baseline.py:715` rejects duplicate or unknown cases before execution. It already prevents `--cases core,core` from running twice.
- `scripts/verify_baseline.py:585` dispatches one child per selected domain; account adds `--offline`, external adds `--workflow`, collection passes the worker binary. Core owns one fresh process and calls `verify.py`. Release runs `verify_release.py --self-test` only.
- `scripts/verify_account.py:26` imports shared clients/harnesses; its optional offline suite is separate coverage. Running `verify_account --offline` and then `verify_account_offline` repeats the offline suite, so documentation should select only the umbrella for full account verification.
- `.github/workflows/cross-platform.yml:75` runs `go vet ./...` and `go test ./...`; development packaging invokes `release.py`, which builds frontend artifacts; a subsequent `verify_release.py --self-test` checks packaging boundaries. CI does not run all domain or browser scripts. Frontend `build` includes typecheck, so a workflow that runs both `npm ... typecheck` and `npm ... build` repeats the type check.

### Concrete overlap in browser invocations

1. `scripts/verify_jmcomic_search_batch.py:381` creates `AdvancedCheck` and invokes `selected_flow`, `page_progress`, and `batch_edges` at lines 384–386. `verify_jmcomic_advanced_browser.py:238` invokes the identical three methods. Running both standalone commands repeats these methods, though advanced browser additionally has `filters`, eight `chapter_layout` variants, and `controlled_titles` at lines 233–237. Deleting either script without moving its remaining cases loses coverage.
2. `scripts/verify_uav_search_batch.py:400` creates `BrowserCheck` and invokes `flow`, `options_and_urls`, and `controlled_edges` at lines 402–404. `verify_uav_browser.py:415` is the original CLI. The batch suite does not cover all original source-session/layout/source-switch checks. One browser entry per plugin with explicit disjoint case selection can preserve these checks without repeating the three overlapping calls.
3. `scripts/verify_uav_progress.py:146` subclasses the same `BrowserCheck` but its progress lifecycle assertions and actual official downloader template checks are distinct. It should not be treated as a duplicate browser suite.

### Files that are helpers or subclass wrappers

- `scripts/verify_schema.py:1` has no CLI; it provides `CURRENT_SCHEMA_VERSION` and `create_legacy_database`, imported by many actual suites. Deleting it alone breaks imports and historical migration fixtures. Its frozen DDL extraction is executable fixture construction, not merely source-string assertions.
- `scripts/verify_baseline_selftest.py:172` is called by baseline's `--self-test`; it has real process ownership, timeout, redaction, malformed evidence, and root safety checks. Combining it into baseline changes file organization only; removing its checks loses independent orchestration validation.
- `scripts/verify_jmcomic.py:529` accepts a `harness_type`; `verify_jmcomic_advanced.py:216`, `verify_jmcomic_page_budget.py:106`, and `verify_jmcomic_space.py:74` call this reusable main with different subclasses. Each overrides `run_jmcomic`, so these commands do not execute the base `run_jmcomic` again. They duplicate CLI wrapper structure, not the full base assertions.
- `scripts/verify_uav_full.py:17` subclasses `UAVHarness` with source credentials/options/provider/legacy URL checks. It only calls its own `run_full` and initializes the common harness. It does not call `run_uav`.
- `scripts/verify_backup_store.py:20` reuses `BackupHarness`; its v5 migration/default storage checks are distinct from snapshot lease checks in `verify_backup.py`.
- `scripts/verify_collection_delete_ui.py:190` and `verify_collection_browser.py:251` both attach to `verify_collection --serve` and own browsers. Their assertions differ: controlled deletion/CAS/confirmation versus existing collection paths.
- `scripts/verify_desktop_env.py:23` and `verify_desktop_collection.py:30` reuse desktop helpers, but `.env` precedence and worker ownership cover different behavior.

### Release and runtime boundaries

`verify_release.py:524` imports `fixture_materials` from `verify_ytdlp_runtime.py`; it does **not** call downloader `self_test`. Therefore these two commands are not complete duplicates. Their checks can share one release entry with explicit boundary cases, but deleting the downloader file requires migrating its fixture helper and negative checks. The release console tests also explicitly import/help-check the downloader verifier at lines 336 and 339, which must be updated if the file moves.

`verify_jmcomic_runtime.py` and `verify_uav_runtime.py` both construct small static PE material and cross-check Python/Go admission, but their manifest schemas, package provenance and pinned runtime boundaries differ. Bootstrap scripts operate actual Windows setup/reuse/cancel paths. Bridge scripts execute pinned parser/downloader code with offline transport. These are separate layers; none is replaced by application protocol fixtures.

`verify_uploads_large.py` sends and reads back every byte beyond 4 GiB. It cannot be replaced by `verify.py --large-file`, whose sparse file establishes HTTP offset correctness only. `verify_origin.py` is the deployed proxy admission check, not the isolated app's ordinary Origin assertions.

### Consolidation candidates and tradeoffs

All candidates below mean move unique cases into the surviving module and remove the old CLI file; none is a safe assertion drop by itself.

| Source files | Surviving entry | Boundary preserved |
| --- | --- | --- |
| `verify_schema.py` | `verify.py` or one deliberately named support module | Schema fixtures remain callable; all importers updated |
| `verify_jmcomic_advanced.py`, `verify_jmcomic_page_budget.py`, `verify_jmcomic_space.py` | `verify_jmcomic.py --cases ...` | Disjoint harnesses; separate run roots and counts |
| `verify_uav_full.py` | `verify_uav.py --cases ...` | Access/session/legacy URL matrix retained |
| `verify_collection_delete_ui.py` | `verify_collection_browser.py --cases ...` | Controlled deletion/CAS presentation retained |
| `verify_backup_store.py` | `verify_backup.py --cases ...` | Historical storage migration retained |
| `verify_desktop_env.py` | `verify_desktop_collection.py --cases ...` | `.env` precedence retained |
| `verify_ytdlp_runtime.py` | `verify_release.py --self-test` plus explicit manifest/probe controls if still needed | Downloader negative material checks and fixture helper retained |
| `verify_jmcomic_advanced_browser.py`, `verify_jmcomic_search_batch.py` | `verify_jmcomic_browser.py --cases ...` | Extract shared methods once and execute once; preserve advanced-only cases and basic-only retry/reader cases |
| `verify_uav_search_batch.py` | `verify_uav_browser.py --cases ...` | Basic/session/layout and batch-only cases selected once |

Approach A (least behavior risk): consolidate only thin domain wrappers and browser entries, preserve disjoint cases and change docs to choose one entry. About 12 fewer file entries are possible; exact count depends on whether helper and downloader modes are consolidated. This reduces entry count and repeated CLI/setup code; runtime improvement comes specifically from removing duplicate browser method execution and repeated manual commands.

Approach B (larger redesign): one new universal verifier plus all existing modules as internal plugins. This can route changes and deduplicate domains, but does not itself reduce verifier source count and creates an additional registry/framework to maintain.

Approach C (delete every non-CI verifier): drastically reduces files but removes unique protocol, migration, process and browser regressions. Current specs explicitly require these cases. No evidence from CI indicates that it supersedes them.

### Complete retention / consolidation mapping

`retain` means distinct coverage exists; `merge` means move cases before deleting the source file. Retain does not mean run for every change.

| File | Disposition | Actual scope |
| --- | --- | --- |
| verify.py | retain | Five media types, auth, scan, personal state, snapshots, HTTP offsets; common client/sample helpers |
| verify_account.py | retain | Credential API, historical account migration; optional offline umbrella |
| verify_account_browser.py | retain | Sessions/account UI, actual backend and controlled responses |
| verify_account_offline.py | retain | Actual maintenance CLI/Console, database preservation, process helpers |
| verify_automation.py | retain | Preferences, subscriptions, attention, completed-directory import |
| verify_automation_browser.py | retain | Corresponding real UI paths |
| verify_backup.py | retain target | Snapshot leases and download/stop behavior |
| verify_backup_store.py | merge into backup | Historical schema5 backup storage and rollback |
| verify_baseline.py | retain | Isolated selected-domain orchestration and target-record validation |
| verify_baseline_selftest.py | retain support | Process/root/redaction/result-evidence safety; not a separate executable CLI |
| verify_browser_download.py | retain | Browser chunks and actual local OPFS writes |
| verify_capabilities.py | retain | Native desktop capability persistence/restart |
| verify_collection.py | retain | App/worker sources, publication/import, deletion backend |
| verify_collection_browser.py | retain target | Collection UI |
| verify_collection_delete_ui.py | merge into collection browser | Confirmation/CAS and controlled deletion UI |
| verify_collection_managed.py | retain | Managed worker private pipe and stop barrier |
| verify_comic_reader.py | retain | Comic grouping/layout/reader progress |
| verify_components.py | retain | Private helper and Docker protocol fixture |
| verify_desktop.py | retain | Windows lifecycle/single instance/native control |
| verify_desktop_collection.py | retain target | Managed plugin lifecycle/process ownership |
| verify_desktop_env.py | merge into desktop collection | Adjacent `.env` and configuration precedence |
| verify_downloads.py | retain | Controlled qB, selection, publication, restart |
| verify_engine_bootstrap.py | retain | Engine admission/helper state |
| verify_external.py | retain | Four external control protocols and workflow |
| verify_family.py | retain | Account role/library ACL/migration |
| verify_family_browser.py | retain | Family browser session/role behavior |
| verify_jmcomic.py | retain target | Core comic app/worker protocol |
| verify_jmcomic_advanced.py | merge into jmcomic | Sort/time/chapter identity/progress |
| verify_jmcomic_advanced_browser.py | merge into jmcomic browser | Filters/chapter layout/selected-flow cases |
| verify_jmcomic_bootstrap.py | retain | Actual Windows runtime setup/cancel/reuse |
| verify_jmcomic_bridge.py | retain | Actual pinned Python parser/image downloader, offline transport |
| verify_jmcomic_browser.py | retain target | Basic/source/reader/retry UI |
| verify_jmcomic_page_budget.py | merge into jmcomic | Configurable page budget and actual 1500-page publication |
| verify_jmcomic_runtime.py | retain | Manifest/provenance/Go/Python/release runtime admission |
| verify_jmcomic_search_batch.py | merge into jmcomic browser | Batch selection; includes three advanced methods already |
| verify_jmcomic_space.py | merge into jmcomic | Real available disk/reserve admission and retry |
| verify_media_albums.py | retain | Album storage/migration/ACL/recycle |
| verify_media_albums_browser.py | retain | Album UI and original readers |
| verify_origin.py | retain | Deployed reverse proxy Origin/Host behavior |
| verify_recycle.py | retain | Physical move/restore/delete/retention and UI |
| verify_release.py | retain target | Archive structure/digest/architecture/distribution boundaries |
| verify_schema.py | merge helper | No CLI, historical migration fixture helper |
| verify_torrent_search.py | retain | Torznab and qB handoff |
| verify_uav.py | retain target | Core video app/worker/FFmpeg protocol fixtures |
| verify_uav_bootstrap.py | retain | Actual Windows video runtime setup/reuse |
| verify_uav_bridge.py | retain | Actual pinned parsers, scopes, HLS/AES/downloader |
| verify_uav_browser.py | retain target | Basic/source session/options/player UI |
| verify_uav_full.py | merge into uav | Session/private snapshot/providers/20 legacy URLs |
| verify_uav_progress.py | retain | Actual progress persistence and official downloader template |
| verify_uav_resume.py | retain | Official downloader resume plus app/worker retry/deletion |
| verify_uav_runtime.py | retain | Video runtime provenance and Go/Python admission |
| verify_uav_search_batch.py | merge into uav browser | Batch selection; includes three original browser methods already |
| verify_upload_settings.py | retain | Defaults, switches, config CAS, active transfer precedence |
| verify_uploads.py | retain | Four formats, chunk strictness, recoverability, ACL, migration |
| verify_uploads_browser.py | retain | Browser queue/reselection/resume/readers |
| verify_uploads_large.py | retain opt-in | Actual >4GiB full network roundtrip and RSS sampling |
| verify_video_player.py | retain | Native/MSE adapters and actual decoding |
| verify_video_series.py | retain | Series scan/download/metadata/migration |
| verify_video_series_browser.py | retain | Natural ended/next-episode and stale progress responses |
| verify_windows_bt.py | retain | Native profile BT/Torznab persistence |
| verify_ytdlp_runtime.py | merge into release | Offline downloader material boundaries, fixture helper |

### Current references that must move with candidates

- `docs/baseline.md` and `.trellis/spec/backend/baseline-contract.md` define default core, explicit selected domains, independent case usability, exact manifest evidence and no target claims.
- `.trellis/spec/backend/jmcomic-contract.md`, `jmcomic-windows-contract.md`, `uav-contract.md`, `uav-access-contract.md`, `uav-windows-contract.md`, `backup-storage-contract.md`, `upload-contract.md` name verifiers as executable contracts. Update these active documents if entries move; preserve the asserted behavior.
- `verify_release.py:336`, `:339`, `:524` hard-code/import `verify_ytdlp_runtime`.
- Every current `from verify_schema import ...` must update if the schema helper moves. `verify_schema` provides no CLI, so leaving it as support is also legitimate.
- `verify_jmcomic_search_batch.py` imports both original and advanced browser modules; `verify_uav_progress.py` imports original UAV browser class. Merge methods before rewriting these imports.
- `verify_collection_managed.py` imports `FIXTURE_GO` from core JMComic; desktop/bootstrap scripts import reusable functions from desktop/collection modules. Do not remove core targets without checking these edges.
- `docs/verification.md` and `.trellis/tasks/archive/**` contain historical command names and actual evidence. Preserve historical records and add the new invocation mapping separately rather than rewriting them as newly executed verification.

### Related specs

- `.trellis/spec/backend/baseline-contract.md`: actual isolated orchestration, evidence and ownership contract.
- `.trellis/spec/backend/runtime-contract.md`: five-media and proxy admission assertions.
- `.trellis/spec/backend/jmcomic-contract.md`: independent application, bridge, UI and page budget layers.
- `.trellis/spec/backend/uav-contract.md`, `uav-access-contract.md`: protocol, actual pinned upstream/downloader, progress and browser layers.
- `.trellis/spec/backend/cross-platform-contract.md`: desktop/platform and packaging evidence boundaries.
- `.trellis/spec/guides/code-reuse-thinking-guide.md`: search before shared helper changes.

### External references

None required. This is a repository inventory and call-graph analysis, not a choice of new third-party tools or a claim about current external standards.

## Caveats / Not Found

- No purely empty or proven obsolete verifier was found. Every executable candidate has independent checks; a file removal must either migrate them or explicitly accept lost coverage.
- Consolidation count is distinct from work reduction. Putting all checks in a larger file does not remove runtime duplication unless repeated method calls and repeated manual commands are also removed.
- Static call graph tools cannot infer every dynamic class override. AST and source-call inspection verified that JMComic wrapper subclasses replace, rather than append, base execution.
- No live application, Windows native desktop, Docker, browser, upstream site or NAS acceptance was executed during research.
- An earlier chat note incorrectly suggested `verify_release.self_test` calls downloader `self_test`; source inspection corrected this. It only imports downloader fixture material and tests its CLI help.
