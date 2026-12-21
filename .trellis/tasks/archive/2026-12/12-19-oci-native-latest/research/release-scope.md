# Research: OCI native release scope and candidate verification

- Query: Determine which owned services need a rebuild for the latest NAS changes and how to verify the new upload pixel setting on OCI without mounting production state.
- Scope: internal repository code, existing deployment evidence and verification harnesses; no remote actions, local build or Git operations by this research agent.
- Date: 2026-12-19, Asia/Shanghai (current client date confirmed by the parent).

## Findings

### Files found

| Path | Purpose |
| --- | --- |
| `cmd/nas/main.go:12` | Main application entry imports `internal/app`. |
| `cmd/nas-collection-worker/main.go:13` | Worker entry imports its own `internal/collectionworker` package. |
| `cmd/nas-engine-helper/main.go:13` | Helper entry imports `internal/enginehelper`. |
| `Dockerfile` | Builds frontend with `npm ci` and `npm run build`, then builds the embedded Go NAS executable. |
| `Dockerfile.collection-worker` | Builds a separate worker executable and installs the pinned Python/media runtime. |
| `internal/app/upload_settings.go:17,28,42` | Response, optional request and persisted `maxImagePixels` fields. |
| `internal/app/upload_settings.go:251–276` | Preserves omitted legacy pixel input, durably saves the setting and then activates the atomic value. |
| `internal/app/upload_validate.go:24,81,204–214` | Passes the active pixel budget into image and CBZ/comic validation. |
| `web/src/components/UploadSettingsCard.vue:29,43,61` | Dirty state, readback and full settings save use the new budget. |
| `web/src/uploads.ts:46` | Frontend settings DTO includes the pixel value. |
| `scripts/verify_upload_settings.py:383` | Runs the existing binary through isolated settings, permissions, durability and legacy scenarios. |
| `scripts/verify_uploads.py:755,907` | Dynamic image/comic pixel checks and selectable real-media/lifecycle suites. |
| `scripts/verify_baseline.py:127,151,411` | Safe scratch-root ownership, environment isolation and best-effort source metadata. |
| `.trellis/tasks/archive/2026-12/12-14-upload-image-pixel-limit/summary.md` | Historical local checks and their explicit limits. |

### Service scope and source identity

The parent inspected `a546716..HEAD` and reported seven changed main application/frontend files plus `internal/collectionworker/uav_relay.go`. The upload changes belong to the NAS image. A local read-only traversal of non-test Go import strings found these conservative internal package closures (includes platform-specific source, so it is an over-approximation rather than a new `go list` build):

- NAS: `cmd/nas`, `internal/app`, `internal/collectioncontract`, `internal/enginecontract`, `internal/externalapi`, `internal/webassets`.
- Worker: `cmd/nas-collection-worker`, `internal/collectionworker`, `internal/collectioncontract`, `internal/collectioncontrol`, `internal/jmcomicruntime`, `internal/privateruntime`, `internal/uavruntime`.
- Helper: `cmd/nas-engine-helper`, `internal/enginehelper`, `internal/enginecontract`.

Neither the worker nor helper imports `internal/app`. Main app upload changes and frontend assets therefore do not themselves require rebuilding those services. Rebuild the NAS image on OCI. Retain the helper when its closure, Dockerfile, dependency locks and relevant build material remain unchanged.

Do **not** infer worker equivalence merely from a file list or its old revision label. The fresh parent inventory reports the deployed worktree `uav_relay.go` differs from the new source, while the running worker image ID still equals the previously accepted patch image. Current local `uav_relay.go` SHA256 is `b90aedc3b31e5f7d72fad015415e9e54bd3fc34daa0c0b1b660bd1dfa8d76b2d`; it exactly matches `.trellis/tasks/archive/2026-12/12-13-oci-huangguo-rollout/source-manifest.json`. That prior task binds the patch to running image `sha256:f5278f59f54e735d26c46e53549bbed3e15d59fd1e6f8637312ad195542df8a7` and service binary SHA256 `f372e8fd7a72365c649d4b2b5126da7f360109d8977e2dea6952e0e398b373f8`.

The parent subsequently reconciled the apparent relay drift: Windows `git archive` had emitted CRLF bytes under the current checkout conversion configuration. The live source (normalized text for this diagnosis), exact `git show HEAD:internal/collectionworker/uav_relay.go` blob bytes and accepted historical manifest all identify the same LF source digest above. The parent will refreeze with `git -c core.autocrlf=false archive` and use a fresh `native-20261219-c9637ee-v2` staging/baseline directory; no staging, build or service change had occurred in the initial attempt. **Final recommended target is NAS only**, contingent on the refrozen manifest confirming the full unchanged worker inputs and existing accepted executable/image.

General decision rules for future updates:

1. If the running worker image/executable matches the accepted patch, and all current worker build inputs match that accepted source manifest, leave the worker running; a stale deployment worktree file alone calls for carefully recorded source synchronization, not necessarily a worker recreation.
2. If a real worker binary/build-input difference remains, build and deploy the worker too. Retain the terminal-operation membership/state checks and authenticated readiness required by the runtime contract.
3. If only the NAS changes, stop/recreate only NAS for its final consistent backup/cutover; do not stop independent worker or helper-managed products merely for convenience. A live-WAL SQLite backup through trusted modern SQLite remains suitable while the application runs; stopped snapshot procedures require every owner of those database files to remain stopped.

Build-input identity must use exact frozen Git blob bytes, not a Windows checkout-dependent newline representation. Explicitly disable automatic line-ending conversion for the archive, hash the archive members and compare the source used in the build against those member digests. Do not globally normalize arbitrary binaries or product source on the server to make hashes pass. A changed archive digest due to CRLF does not itself prove a changed worker binary; preserve the rejected manifest/baseline separately as diagnosis rather than overwriting its evidence.

### Candidate tests can use the built executable directly

`verify_upload_settings.py` accepts `--binary`, optional new `--root` beneath this source tree's `.runtime/verify`, `--evidence-dir`, and `--case`. It invokes the supplied binary and never runs Go/npm. Its `UploadHarness` starts a loopback-only instance with an independent database, media and uploads roots, creates throwaway fixture accounts, and disables real download/search services. Production data, tokens, settings and cookies are unnecessary.

The settings verifier checks:

- Exact settings DTO keys `{revision,enabled,maxImagePixels,available,reason,source}`, strict types and bounds.
- Default80,000,000; accept400,000,000 and preserve it through restart.
- Reject null/string/below-min/above-max/off-step inputs with400 and unchanged settings; min1,000,000, max400,000,000, step1,000,000.
- Administrator boundary, anonymous401/viewer403/account binding/foreign Origin403; no production account is used.
- Revision CAS, changed request-ID409, exact retry and bounded durable receipts.
- Old persisted settings lacking the new field restore the existing enabled preference and default pixel budget. Old enabled-only saves keep the current budget and preserve retry semantics.
- Original default-root isolation, disabled writes, acknowledgement retention, restart, lazy enabling and corrupt-settings fail-closed behavior.

`verify_uploads.py --case lifecycle` additionally covers dynamic lowering to1,000,000, rejection of actual over-budget PNGs as both image and comic scatter input with the correct Chinese error and no publication, and successful under-budget PNG publication/indexing. It also runs four generated media types and original readers. `--case media` provides the dedicated four-media/readers/pagination coverage. The normal lifecycle/media cases require FFmpeg for their generated short video; settings verification explicitly does not.

The main Dockerfile's frontend build already runs the repository's `npm run build` (including its configured Vue/TypeScript checking). A browser interaction rerun would need browser dependencies and is separate evidence; it is not required merely to launch these HTTP suites.

### Use a modern isolated Python runtime, not host Python3.8

The full reusable verifiers call `Path.is_relative_to` in `verify_baseline.py:74,135,142`, `verify_upload_settings.py:299,364` and `verify_uploads.py` cleanup. They also inspect STRICT SQLite schema12. The host's Python3.8/SQLite3.31 cannot run those unchanged suites correctly. Do not monkey-patch the tracked verifier or claim an unsuccessful host invocation passed.

The existing trusted worker runtime is a practical no-download test runner: its Debian Bookworm `/usr/bin/python3` and SQLite should be confirmed at runtime (Python >=3.9 and SQLite >=3.37 are needed for these specific APIs/schema). It also contains FFmpeg. Extract `/app/nas` from the newly built candidate image and verify the extracted executable SHA256 equals the candidate image's executable digest. Then mount:

- The frozen source tree **read-only**, e.g. at `/release`, so the original verifier and imports remain available.
- A separate new task-owned scratch directory **read-write** at `/release/.runtime`; precreate its `tmp` and `verify` children and the source `.runtime` mount point before making the source read-only.
- The candidate executable **read-only**, e.g. `/candidate/nas`.
- No production data, application/worker credentials, Docker socket, media or other product volumes.

Use `--network none` (container loopback remains available for its own test process), no published ports, bounded memory/CPU/pids, a read-only container root and a bounded writable `/tmp` or `TMPDIR` within the scratch directory. If running UID1000, create/chown only these new owned scratch paths for it. Keep `.runtime` mount permissions and UID consistent across all test runs. Set `PYTHONDONTWRITEBYTECODE=1` and task-local `TMPDIR` before starting the process.

Inside that runner, from `/release`, the relevant commands are:

```sh
# Current candidate runtime binary; new fixtures and evidence stay in this runner's scratch mount.
/usr/bin/python3 -B scripts/verify_upload_settings.py --binary /candidate/nas
# Real generated media and image/comic pixel admission; no external services or production volumes.
/usr/bin/python3 -B scripts/verify_uploads.py --binary /candidate/nas --case lifecycle
```

Running `--case media` is optional additional coverage if desired, since lifecycle already executes the four normal media types. Do not run broad/repeated suites only to inflate counts once the relevant checks pass.

No `.git` metadata is required. `source_identity()` gracefully emits an explicit unavailable reason without Git; the outer release manifest/build labels plus actual executable hash bind the source identity. Preserve the raw verifier result and attach the actual OCI ARM64 container context separately. Its generic static `targetNAS=false`/limitations text must not be silently rewritten to manufacture production acceptance.

### Production verification after cutover

Production verification should remain credential-free: normal HTTPS health and frontend hashes through canonical/nas1/nas2, anonymous upload-settings GET/PUT401, existing strict alias Origin matrix, worker authenticated read-only settings/capabilities, and unchanged MoviePilot/n8n health/gate. The isolated candidate suite is the evidence for authenticated new pixel-save behavior; do not change production settings simply to prove the field.

Compare schema12/integrity/FKs and stable account/library/content/source/task facts against the correct cutover snapshot, preserving legitimate normal background progress. Compare existing upload-settings file bytes or semantic state privately; legacy settings may gain the default field in memory without a save, which is expected and must not be mistaken for user preference loss.

## External References / Versions

No external package/API recommendation was needed. Findings are grounded in current repository code, Dockerfiles and the existing accepted deployment manifests. Actual OCI image/tool identities and current source drift must be confirmed by the parent; this research did not contact OCI.

## Related Specs and Historical Evidence

- `.trellis/spec/backend/runtime-contract.md`: updating owned OCI images, stopped/live WAL backup distinction, limited rollout, readiness and strict domain aliases.
- `.trellis/spec/backend/upload-contract.md`: schema12 and dynamic pixel-budget behavior.
- `.trellis/spec/backend/capability-settings-contract.md`: application setting ownership.
- `.trellis/tasks/archive/2026-12/12-14-upload-image-pixel-limit/summary.md`: historical local `go vet`, `go test`, build and frontend build;78 settings,30 media,56 lifecycle,20 browser assertions. These are historical local evidence, not this release's OCI checks.
- `.trellis/tasks/archive/2026-12/12-13-oci-huangguo-rollout/{source-manifest.json,build-result.json,verification.json,summary.md}`: previously accepted worker source/image/executable identity.
- `.trellis/tasks/archive/2026-12/12-19-oci-native-latest/before.json`: initial parent inventory; its apparent relay source drift was diagnosed as archive CRLF conversion, so the parent is collecting a fresh v2 baseline for the corrected exact-byte manifest.

## Caveats / Not Found

- No remote source, running executable or Python/SQLite runtime was inspected by this agent; parent owns live verification.
- No Go/npm build or verifier was run by this research agent; all command descriptions above are proposed execution paths.
- Codegraph exploration was used first, but broad/fuzzy file-name results did not cover the exact dependency question. The listed closures therefore use a narrow static import-string scan of current non-test files, explicitly including platform-specific files rather than asserting a precise platform `go list` result.
- Candidate tests create fixture accounts only inside a brand-new scratch database. Their success does not prove real-user login, real site downloads, media-volume failures, multi-GiB throughput or power-loss recovery.
