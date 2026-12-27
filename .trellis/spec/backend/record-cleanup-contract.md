# Scheduled record cleanup

## 1. Scope / Trigger

Administrator-configured retention for background jobs, the NAS service's sanitized journal, and resource collection history. Apply this contract when changing the schedule, any cleanup target, or any business reference to a cleanable record.

## 2. Signatures

`GET /api/maintenance/cleanup` returns `{revision, timezone, policies}`. `PUT` at the same path accepts `{revision:string, policies:CleanupPolicy[]}` and returns the current view. Each policy has `{id, enabled, weekday, time, retentionDays}`. Views add `{nextRun, lastRun}`. `nextRun` is a timestamp or `null`. `lastRun` is `null` or `{startedAt, finishedAt, removed, failed, error}`. Timestamps include the service's local offset at the corresponding instant. HTTP object responses also carry the usual trace metadata.

`(*servicelog.Store).PruneBefore(cutoff time.Time) (int64, error)` owns the local NAS journal cleanup. The application calls it alongside its SQLite cleanup targets and records the outcome even when one target fails.

## 3. Contracts

- Policy IDs are `jobs`, `nas-logs`, and `collection`, each exactly once. The date selector accepts `-1` daily or `0..6` Sunday through Saturday. Time is zero-padded local `HH:mm`. Retention accepts `1..3650` whole 24-hour periods before the actual start. Fresh policies are disabled with `03:00` and 30 days.
- Schedules use the service's local time zone. A nonexistent DST time is skipped and an ambiguous time uses the earlier occurrence. Startup schedules strictly future runs, so missed offline runs are skipped. Saving supersedes unclaimed plans and preserves a previously scheduled time when only retention changes. A claimed run can finish with its captured rule. One run per policy may be in flight. Different policies can run together.
- Settings and last results use fixed private `record-cleanup-settings.json` and `record-cleanup-results.json` under the leased data root. Save compares the submitted revision before publication and activates only published content. Unreadable configuration defaults to disabled. Last results update independently of settings revisions. Shutdown cancels the workers and waits before closing SQLite and the journal.
- Job cleanup checks `updated_at` for `completed|failed|cancelled`. Reuse the `App.mu` lifecycle lock and exclude installed executor handles. Preserve all downloaded, collected or uploaded job references, including archived download rows and a `scan:<id>` upload stage. Reverse references are checked in the delete statement. Invalid historical timestamps are retained.
- Collection cleanup checks old `failed|canceled`, unpublished, unimported, non-BT, unbound tasks and holds the existing per-task deletion reservation during worker checks. RSS and download bindings, automated-import observations, and comic chapter references protect the task. For worker-owned failures, the existing flow verifies the original instance, immutable operation and isolated staging before SQLite deletion. The transaction rechecks the snapshot and references, deletes the task with its events, and releases the task's request ID and fingerprint. Collection `completed/imported` rows retain publication and idempotency facts. Only their old, unlinked process events are removed. Active, linked and reconciliation-required tasks retain their history.
- NAS log cleanup uses the journal mutex and writes synced sibling replacements for the current and rotated fixed files. It retains recent valid lines and unknown-format lines, prunes the query window, and resumes bounded append and rotation. Counts deduplicate log IDs across memory and files. A replacement or reopen failure can produce a partial result. Original process output, container logs, worker and helper journals are outside this scope.
- Use bounded SQLite batches and network deadlines. Result counts include deleted jobs, individual collection task records or standalone events, and unique removed journal IDs. Failed counts include individual collection task failures and failed cleanup steps. Results expose safe Chinese messages and completion details are recorded in the NAS service log.

## 4. Validation & Error Matrix

| Condition | Outcome |
| --- | --- |
| Anonymous, member, or foreign write origin | 401 or 403 before cleanup settings access |
| Unsupported media type or invalid/incomplete JSON object | 415 or 400, no settings change |
| Stale revision | 409, reload through GET before saving again |
| Unsafe or failed configuration file publication | 503 with prior policy still active |
| Published file with unconfirmed directory sync | Current revision reflects the published settings and diagnostic logs record the sync failure |
| Missing/changed worker, unsafe staging, newer task snapshot | Keep the task and show a partial cleanup result |

## 5. Good / Base / Bad Cases

- Good. Enable jobs at 03:15 daily and collection on Sunday at 04:00. Both next-run timestamps update immediately and remain configured after restart.
- Base. Fresh install and upgrade both keep all three rules disabled. Replacing only retention for an enabled policy preserves its next scheduled time.
- Bad. A cancelled job still has an executor, a download still references the scan, or a task still authorizes media publication. Keep the operational record even if its timestamp is old.

## 6. Tests Required

- In an isolated service, verify admin and member access, validation and stale revisions, publishing without restart, a real minute boundary, and settings/result persistence across restart.
- Exercise recently updated and referenced jobs, a cancelled job with an active executor, imported and reconciliation-required collection tasks, an expired safe failure, an unconfirmed worker operation, and both retained NAS journal files. Observe the browser settings status at 375/768/1024/1440 in both themes.
- Run the core, collection, and service-log regression flows, `go vet ./...`, `go test ./...`, the NAS build, and the frontend production build under the project environment. Remove temporary unit-test sources after execution.

## 7. Wrong vs Correct

- Wrong. Delete every `completed` collection task by update time, or truncate the entire journal file based on its modification date.
- Correct. Retain authoritative collection records, age out eligible events, and validate the timestamp of each bounded journal entry before replacing a fixed journal file.
