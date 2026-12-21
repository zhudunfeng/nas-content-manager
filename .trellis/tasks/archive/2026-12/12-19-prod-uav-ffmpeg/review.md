# Independent FFmpeg repair review

## Findings (fixed)

None. The reviewed implementation needed no source edits.

## Findings (not fixed)

None blocking the targeted repair. The original boot-time failure category was not logged, so the historical evidence establishes a failed cached startup probe, not a proved timeout, missing package or output overflow.

## Reviewed behavior

- `initWebTools` still resolves the configured executable once through `toolPath`; retries use that same trusted FFmpeg path. Other tool probes retain their existing single-attempt string API through `version`.
- `probeVersion` preserves the ten-second context,4096-byte stdout/64-KiB stderr budgets, sanitized environment, offline invocation,120-byte printable-ASCII first-line validation and managed process cleanup. Empty version text remains unavailable.
- `probeFFmpeg` permits at most three attempts with250-ms cancellation-aware waits. A canceled lifecycle prevents subsequent launches; uncertain process cleanup (`errUAVProcess`) terminates retries immediately. No runtime polling, concurrent capability mutation or fallback executable is introduced.
- Logs contain fixed Chinese messages, safe categories and attempt counts, with no executable path, arguments, raw version output or stderr.
- `New` and `CheckUAV` both provide nonnil lifecycle contexts and loggers before reaching these methods. Existing strict capability and download/remux/decode/network gates remain unchanged.
- Reviewed the isolated build, driver and transport scripts. The build snapshots checked production inputs, patches only the two reviewed worker source files and derives the runtime image from the exact existing image. It does not change running services or publish production source by itself. Production switching and acceptance require separate evidence.
- Failed startup can take two additional ten-second probes plus500 ms of backoff and the existing cleanup budgets. Persistent failures still disable video capability.

## Verification

Independent commands ran through `python -B scripts/project_env.py --`:

- Lint/static analysis: `go vet ./...` passed.
- Go compile/type validation: worker and main NAS builds passed to ignored `.runtime/bin/prod-ffmpeg-review-{worker,nas}.exe` outputs.
- `go test ./...` passed; packages report no retained test files, so this is compilation evidence only.
- `git diff --check` passed. Gofmt-shaped source and Chinese function/config/critical-line comments were reviewed.
- Behavioral regression evidence is the implementer's separately recorded real-subprocess temporary suite in `implementation.md`; this reviewer did not recreate or independently rerun those removed tests.

No source files, production containers, task lifecycle or Git history were changed by the reviewer. Native ARM64 build, production capability and local media assertions are outside this local review and must be reported from actual deployment records. Promote the startup-probe retry boundary and diagnostic limitation into the existing UAV/collection spec as part of final documentation.

## Production operation follow-up review

Reviewed the subsequently prepared ignored `prod_ffmpeg_common.py`, `prod_ffmpeg_candidate.py` and `prod_ffmpeg_rollout.py` before production cutover. No blocking defect or script/source edit was found.

- The isolated candidate uses the exact ARM64 image, no network, no production mounts, UID inherited from the image, dropped capabilities, no-new-privileges, a read-only root and bounded writable tmpfs. It checks authenticated normal-worker capabilities and real generated local remux/full decode, then removes only its fixed candidate container and verifies all original IDs/start times.
- Rollout requires passing candidate/image identity, the original production image, unchanged effective Compose and private baseline configuration. It proves the only proposed Compose change is the worker image and verifies all patched source input hashes.
- The mounted storage checker runs before writes and before stopping the worker. Only terminal operations are admitted; exact operation equality is checked before stop and after a successful worker exit. Source and original configuration backups remain private.
- Only the worker is stopped/recreated with `--no-deps --no-build --pull never`. Secrets/settings hashes, persistent operation business fields, effective storage, runtime boundaries and all unrelated IDs/images/start times are checked afterward.
- Failure recovery restores the original worker source/configuration/image, never an older database or worker state. Exact backup paths match the preflight originals. Source publication uses regular-file writes while the worker is stopped; the Compose file uses same-directory atomic replacement. A host interruption is a separate recovery case, not claimed as a tested rollback.
- Acceptance deliberately excludes `operation.updatedAt` from field comparisons because existing startup refreshes it; this check alone does not prove each refreshed timestamp falls within the startup window and must not be described as byte-identical operation files. New membership/state/content changes still fail the comparison.
- The main NAS remains live and can receive a new user request after worker readiness. Such a new/nonterminal operation makes the preservation assertion fail conservatively; retain that evidence rather than restoring historical task state. No quiesced full-stack business snapshot is claimed.

The parent reported a passing native ARM64 build and candidate; this follow-up is code review of the operation scripts, not an independent execution of those remote stages.
