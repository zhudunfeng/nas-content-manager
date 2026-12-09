# UAV progress frontend implementation

## Delivered

- Added `CollectionUAVProgressStage` and `CollectionUAVProgress` in `web/src/types.ts`, plus an optional `CollectionTask.uavProgress` detail snapshot. All fields have Chinese comments and explicit types.
- `CollectionTaskDialog.vue` reuses the existing foreground-only 3-second active poll, 10-second terminal poll, abort lifecycle and task revision guard. No additional per-row polling was introduced.
- Video detail shows the authoritative task phase above the observational download snapshot. The download meter uses exact bytes first, then known fragment count. Unknown totals show downloaded bytes and an indeterminate native progress element only while the task is acquiring/downloading and the task query is healthy.
- Failed, canceled, recovery, publication and import phases override the snapshot stage. Known counters remain readable as the last download statistics; unknown-total snapshots do not keep an indeterminate meter in those states.
- A failed detail request keeps the last successful snapshot with an explicit warning. A successful detail response without `uavProgress` replaces the old snapshot and explains that progress is unavailable or not reported yet.
- Snapshot validation rejects unsafe/negative counters, attempts outside 1..7, unsupported stages, fragment overflow/inconsistency, bytes above known exact total, and invalid UTC timestamps.
- Existing list and batch “查看任务” entries remain unchanged. Their explanatory hints now identify download progress in task detail. Existing JMComic and BT controls remain intact.

## Changed files

- `web/src/types.ts`
- `web/src/components/CollectionTaskDialog.vue`
- `web/src/components/CollectionUAVDialog.vue` (one hint)
- `web/src/components/CollectionCenter.vue` (one hint)

## Verification

- `python -B scripts/project_env.py -- npm.cmd --prefix web run typecheck`: passed.
- `git diff --check -- web/src/types.ts web/src/components/CollectionTaskDialog.vue web/src/components/CollectionUAVDialog.vue web/src/components/CollectionCenter.vue`: passed; Git reports the existing LF/CRLF normalization notice only.
- No temporary unit-test source was created.
- Production build, real isolated app/worker progress verification and responsive/theme/browser acceptance remain owned by the root task, rather than claimed by this implementation note.
