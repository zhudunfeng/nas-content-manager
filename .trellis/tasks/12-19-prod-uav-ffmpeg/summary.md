# NAS production video plugin repair

## Delivered result

The NAS collection worker now advertises available web and UAV capabilities. The production FFmpeg startup probe passed on its first attempt, `--check-uav` passed, and the normal UID1000 completed offline local remux and full decode of a generated sample. Native ARM64 image: `nas-collection-worker:ffmpeg-retry-5fb796d23c10`, ID `sha256:ddbbd02da239a7e808f1d9c5f3209f6cce0728e91e8baf2fd9bd51480c806f77`. Binary SHA256: `a0c304f67a276a3247d06249c0d2d31013d3479525fc3e4e42c3f4213b514613`.

Only the worker container was replaced. All14 other container IDs/images/start times and runtime boundaries remain unchanged, including NAS and code-server. All15 containers run; configured health checks are healthy. Both nas1/nas2 public HTTPS health checks return200 and anonymous capability requests remain401. No production account login or task/media creation was required.

## Cause and reusable decisions

FFmpeg was installed and executable. A startup probe had failed once and cleared the worker's cached tool path; subsequent capability requests retained that result while a fresh diagnostic succeeded. The exact original process failure was not logged, so a timeout/resource-contention diagnosis is not proved. Output overflow was not reproduced: actual version output1788 bytes is below4096.

`probeFFmpeg` now allows at most three startup attempts against the same trusted resolved executable, with250-ms cancellable backoff. `probeVersion` preserves existing per-attempt time/output/environment/ASCII/process boundaries while exposing safe error classification. Cancellation and uncertain process cleanup end retries. Persistent tool failure still disables the capability; no runtime mutation, alternate executable or network bypass was introduced. Contract: `.trellis/spec/backend/uav-contract.md`.

The deployment inherited the exact previous runtime image and added only the worker binary layer. Python, FFmpeg, yt-dlp, container UID, environment, bind paths, networking and NAS storage stayed unchanged. Source publishing updated only `internal/collectionworker/tools.go`, `internal/collectionworker/uav.go` and the existing host overlay's worker image reference. A future deployment must use these maintained source changes; restarting the former image alone can restore readiness temporarily but lacks the retry fix.

## Verification and evidence

- `inventory.json`, `diagnosis.json`, `preflight.json`, `research/diagnosis.md`: running-image reproduction, exact environment diagnostic,143 terminal operations and expected data-volume UUID.
- `implementation.md`, `source-before.json`, `review.md`:13 temporary real-subprocess regression subcases; full Go vet/compile/build; independent review. Newly generated tests were removed after execution. The final all-package test command has no retained test files and is compilation evidence only.
- `build-status.json`: successful native ARM64 build. `candidate.json`: no-network/read-only isolated worker with no production mounts; actual capabilities/remux/decode and unchanged original containers.
- `rollout-final.json`, `verification.json`: actual production image/source/binary identity, all runtime boundaries, capability and local media assertions, public health/authentication. All143 operation business objects remain equal after excluding only `operation.updatedAt`; each refreshed timestamp is proved inside the final startup window. Secrets and runtime settings are unchanged.
- Reviewed scripts are ignored under `.runtime/ops/prod_ffmpeg_*.py`; raw baselines, command logs and backups remain private on the server under `/opt/nas-content-manager/.runtime/ops/prod-uav-ffmpeg`. Access uses `ssh instabox`, with connection values exclusively in the ignored local record.

## Preserved failed attempts and constraints

`build-attempt1.json` retains the Dockerfile failure where BuildKit interpreted a bare local image ID as a registry repository. The corrected build uses a local reference whose resolved ID must exactly match the recorded base. No service was affected by this build failure.

`rollout.json` retains the first cutover's successful capability/media assertions followed by a false-negative direct array comparison of `HostConfig.Mounts`. The script actually restored the old source/config/image. `mount-diagnosis.json` proves both original bind records are identical by destination and differ only in order. The corrected checker compares complete mount records by target and runtime sources/permissions separately. The final cutover is `rollout-final.json`; the first failure was not overwritten.

A final read-only timestamp checker initially failed because the host Python3.8 parser rejects nanosecond fractions. The checker now truncates fractions only for comparison, preserving original evidence timestamps. This did not change the running deployment. Actual remote timestamps are retained; no user-facing date assumption is made from the host clock.

## Rollback and remaining scope

The previous image and original two source files/host overlay are retained. A future rollback must revalidate the mounted storage and idle worker, restore only this patch's source/config/image, then recreate only `nas-collection-worker` using `docker compose up -d --no-deps --no-build --pull never nas-collection-worker`. Never restore old databases or operation state merely to roll back this code patch. The first cutover's automatic rollback was exercised and recorded; no application database/schema migration exists in this repair.

No remaining work for the reported FFmpeg readiness error. Live upstream video search/download, real full-length media, browser rendering and reboot/resource-pressure reproduction were not exercised. Persistent external-site/network errors remain separate from local FFmpeg readiness. No Git commit or archive was requested or performed.
