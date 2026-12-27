# Usability and automation contract

## 1. Scope / Trigger

Applies to `automation*.go`, collection/download targets, subscription templates and Vue consumers. Reuse existing acquisition, publication and scanner services. Configuration follows [Capability settings](capability-settings-contract.md). This introduces no second downloader, notification channel or backup scheduler.

## 2. Signatures

- Incremental schema8 adds `acquisition_target_preferences`, `attention_items`, `collection_import_mappings`, `collection_import_observations`. Keep historical1–9 definitions fixed. Current runtime/snapshot head12 requires33 core tables under [Video series](./video-series-contract.md); offline reset explicitly accepts5/6/7/8/9/10/11/12, rejects13.
- `GET /api/automation/target-preferences?sourceId&mode&contentType[&previewId]` returns `{preference:TargetPreference|null}`. `PUT` accepts the key plus `createLibrary:bool,libraryId:int64,revision:int64,previewId?:string`, returns `{preference}`.
- `GET /api/automation/attention?state=open|resolved|all&page&pageSize` returns `{items:AttentionItem[],total:int,lastRefreshedAt:string,stale:bool}`. `POST /attention/{id}/acknowledge {revision:int64}` returns `{item}`.
- `GET /api/automation/import-mappings` returns `{mappings:ImportMapping[]}`. `POST` creates and `PATCH /{id}` edits. `POST /{id}/run {revision:int64}` returns202 `{mapping}`; it requests observation without skipping gates.
- Mapping input: `sourceId:string,rootId:string,path:string,contentType:string,createLibrary:bool,libraryId:int64,enabled:bool,stableSeconds:int,includeExisting:bool,revision:int64`. Create revision is0.
- `startAutomation()` owns one lifecycle goroutine with a coalesced wake channel and a five-second due-work check; application shutdown waits for it.

## 3. Contracts

All routes require a live administrator session and existing same-origin checks. Viewer navigation must not mount components or issue management reads. Retain account/session cancellation and async generations.

Preferences are keyed by user/source/mode/type. Modes are `register/copy/acquire/bt`; direct BT uses source `bt`. Validate actual authorized target path and type, with `previewId` refining exact output-path validation. Register uses the task's precise `FinalPath`, independently retaining source-root identity. New accepted tasks remember frozen intent; old UUID replay cannot overwrite a later default. Deleted targets require an explicit new choice. Permanently bind actual library IDs both on first creation and when reusing a validated existing managed library; deletion cannot revive historic create authorization. Binding must follow original add-request aliases, linked collection request IDs and the frozen subscription request identity, with original `last_request_id` and body comparisons protecting later choices. Late UI suggestions cannot overwrite manual choices or frozen submissions.

After validating a target, `saveTargetPreference` must normalize `libraryId>0` to `createLibrary=false`, including direct BT acceptance that immediately reuses an existing managed library. Persisting both a real ID and create permission would let a later form reconstruct ambiguous intent. Keep the real ID when the target is deleted, return `valid=false`, and require a new explicit selection. `verify_automation.py --scenario direct-bt` separately exercises acceptance, actual import and deletion for this branch; it is not the full suite.

Attention persists entity+cause identity and shared administrator acknowledgement. It links to typed existing controls, never arbitrary commands or URLs. Acknowledgement does not retry or resolve. Fully read all authoritative domains before resolving absent facts; any failure preserves records and sets `stale`. Correlate BT collection/download/job facts to avoid triple reporting.

`GET /api/automation/attention` and the background refresh project the fields needed for all alert domains from one SQLite statement. Healthy task manifests are outside the attention projection. Refresh reads existing open items and resolved items whose identities recur, preserving `firstSeenAt`, revision increments and the acknowledgement reset on recurrence. Source and mapping body decode failures still mark the snapshot `stale`. Verify selection/import/transfer priority, linked job suppression, and stable identity through acknowledgement, resolution and recurrence.

Imports require an explicit external source and completed relative directory under authorized `media-N`. Pin canonical root/directory identity; root reordering or authorization changes block. Preserve reparse/path checks, file/byte budgets, read-only originals and unpublished staging gates.

Default stability is60 seconds, range5–86400, and requires at least two successful observations with unchanged size/mtime manifest. This is a completed-directory heuristic, not proof that arbitrary producers closed files. Default `includeExisting=false` builds a historical baseline; true still requires stability. Ordinary media use file units; direct images within one comic directory form one unit. Failed reads cannot establish baseline or successful absence. Cap64 mappings and10000 observation versions per mapping.

Persist manifest version, original request UUID and accepted task ID. Reconcile that identity after interruption instead of submitting a fresh acquisition. Reuse internal register preview/task services without HTTP self-calls. `acceptedCount` is not import completion: only existing tasks' exact scanner coverage establishes `imported`. Every explicit mapping save creates a new private authorization identity, frozen into each accepted plan. Reading or binding a mapping's actual target requires the same identity, directory and type: an old task retains its own frozen intent without inheriting or modifying a newly authorized mapping. Authorization edits rebuild baseline while retaining accepted identities. Check affected rows before deleting observations or returning a successful revision update; first-library binding can advance the mapping revision outside the discovery mutex.

The SxxExx template emits server-compatible named season/episode captures and a fixed extension selector. Retain advanced editing, review mode, disabled initial rules, explicit automatic consent and first-fetch baseline explanation. Preview retains `{candidates,matched}`; matched counts keyword matches, each `candidate.reason` explains actual safety eligibility even for disabled/manual rules. Season packs, ranges (including `S01E01&02`, `S01E01,02` and `S01E01/02`), duplicate releases, overlapping automatic rules and mismatched/multiple files require review.

## 4. Validation & Error Matrix

| Condition | Result |
| --- | --- |
| Anonymous / viewer | 401 /403 |
| Invalid mode/type/path/window | 400 safe Chinese explanation |
| Stale revision | 409; reread before new intent |
| Deleted target / changed canonical root or source | Invalid preference or blocked mapping; no silent new library |
| Changed manifest | Reset stability; no early dispatch |
| Observation/projection read failure | Preserve prior facts; blocked reason or `stale=true` |
| Acknowledge | Persist only acknowledgement/revision |
| Explicit run | 202; retains stability and acceptance dedup |
| Future schema13 | Refuse startup/offline reset |

## 5. Good/Base/Bad Cases

- Good: authorize a completed directory, observe an unchanged text file twice over5 seconds, accept one register task, wait for actual item IDs.
- Base: a fresh dialog receives the valid last same-source/mode/type library. An old request retry leaves the newer default unchanged.
- Bad: reassign `media-0`, delete a target, rename the completed directory or modify a stabilizing file. Block instead of guessing a path or recreating a deleted library.
- Bad: acknowledge an offline mapping and call it resolved. Only repaired underlying facts resolve it.

## 6. Tests Required

Use `scripts/project_env.py` for Go vet/test/build and frontend typecheck/build. Execute and then remove new temporary unit-test sources per user instruction; retain reusable integration scripts.

`verify_automation.py` covers genuine7→8 migration/rollback, persistence, target path/type/CAS/replay/delete, attention dedup/ack/recovery, stability/baseline/version changes, deleted targets/root identity, actual registered item coverage and restart. Snapshot/offline/family suites cover compatibility.

`verify_automation_browser.py` covers real CLI capability read/check, template saved/dry-run reasons, explicit mapping create/edit and actual import, preferred target, acknowledge/deep-link/repair,375/768/1024/1440 themes, dialog keyboard and viewer admission. Native writable save/apply uses `verify_capabilities.py`. Run existing collection/download/family/snapshot regressions for shared boundaries. Record exact artifacts and actual results; task status is not evidence. Distinguish isolated protocol fixtures from live service/NAS acceptance.

## 7. Wrong vs Correct

```typescript
// 错误：迟到偏好覆盖用户选择及冻结请求。
libraryId.value = (await loadPreference()).libraryId
// 正确：请求身份、手选状态和提交锁共同决定是否仍可建议。
if (!request.signal.aborted && current === request && !touched && !props.disabled) {
  emit('update:libraryId', result.preference.libraryId)
}
```

Wrong: increment imported counts after a successful directory scan. Correct: persist acceptance and read the existing task's exact scanner coverage; show acceptance and import separately.

## Scenario: Content task overview and continuation

### 1. Scope / Trigger

Applies to the administrator's acquisition overview, the home task summary and the account-scoped continuation shelves. The overview reads durable facts without invoking the engine, worker or scanner.

### 2. Signatures

- `GET /api/content-tasks?phase=active|attention|ready&page=1` returns `{tasks,total,page,pageSize}`. Phase defaults to `active`, and page size is20. Each item includes `kind,id,title,contentType,state,importState,message,updatedAt` and optionally `openItemId`. See [API](../../../docs/api.md#content-tasks).
- `GET /api/items?sort=continue&type=&page=1&pageSize=6` uses existing item DTOs and authorization. It filters unfinished, non-missing, non-image progress before pagination. Comic pages and TXT positions remain zero-based.

### 3. Contracts

- A linked live BT record represents its collection task. An archived linked record may still be represented by a completed collection task with confirmed publication and an accessible index.
- Ready requires confirmed publication, confirmed import and at least one visible index in the correct target library. Count and page share one database statement with deterministic update-time ordering. Project a singleton media ID only when there is exactly one visible result for that task. File and reader routes continue to recheck current access and publication gates.
- Active covers acquisition and import work. Attention covers explicit selection, paused transfer and recoverable errors. Canceled or unsupported unknown states do not claim progress or success. Continue queries are scoped by actor and granted library.
- Only administrators mount the overview and the periodic query. Successful overview polls are built-in log suppression candidates. Failures remain recorded.

### 4. Validation & Error Matrix

| Condition | Result |
| --- | --- |
| Anonymous or viewer requests the overview | 401 or 403 |
| Invalid or repeated phase/page, including an out-of-range page number | 400 |
| Valid page beyond the available results | Empty tasks and the same total |
| Published and indexed but all results marked missing or recycled | No ready row |
| Media availability changes after rendering | Existing authorized media endpoint decides the result |

### 5. Good / Base / Bad Cases

- A pending BT selection appears once in Attention and opens its original selection controls.
- One result provides a direct reader entry. Multiple results enter the original task's imported item area.
- A historical completed item does not consume a continuation slot. Newer completed items cannot displace older unfinished progress at pagination boundaries.

### 6. Tests Required

Exercise the real task endpoint with both roles, actual scan coverage, a paused or pending-selection task, single and multiple results, and a member's unfinished progress. Verify browser navigation in the four supported widths and both themes. Run collection, media, household and log regressions. Record protocol fixtures separately from target NAS evidence.

### 7. Wrong vs Correct

Treating completed transfer as playable can expose an empty or unverified item list. Use the stored publication and scanner facts and resolve the selected result through the current authenticated media route.
