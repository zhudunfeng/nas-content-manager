# Independent latest-only image cleanup review

## Findings (fixed)

No additional implementation fixes were needed. This reviewer changed only this review document.

The first apply command completed all17 image deletions, then its postcondition incorrectly required Docker's `Mounts` array order to remain identical. The main agent retained that failed `apply.json` and used a separate read-only verifier comparing complete mount records by destination. No deletion was repeated. The original failed status must remain visible and must not be described as an initially passing apply run.

## Findings (not fixed)

No blocker remains for the user's completed image-only request. Actual filesystem reclamation was not established: root available bytes were3,600,384 lower during the observation window. BuildKit still reports5.375GB of cache. The nominal17,717,969,577-byte deleted-image sum contains shared layers and must not be presented as freed capacity.

The user's explicit latest-only clarification authorized removing unused rollback image handles. Historical source/state backups remain, but old rollback scripts cannot assume those image IDs are still loadable locally. No new archive or registry upgrade was required.

The original apply stopped its final checks before reaching its volume/network membership assertions. Reviewed commands delete only explicit image references with `docker image rm --no-prune`; no container, volume, network, builder-cache or service restart command exists in the apply path. Do not claim a separately completed post-delete volume/network membership assertion from that failed apply record.

## Reviewed safety and evidence

- OCI CLI identity and remote IMDS identity both select ADUN003. The remote preflight also checks the known data-volume UUID.
- The final plan protects all existing container image IDs and every actual effective Compose image reference. It loads the current deployment directories and their `.env` overlay selection, avoiding the earlier partial container-label config view.
- The17-delete/15-protect frozen plan replaces the original conservative plan after the user's clarification. The apply code checks its exact SHA256, unchanged configs/watch files/container identities and per-target current image tags/digests/layers and references before removal. It uses no force and no global prune.
- Independently checked exact equality between final planned deletion membership and the17 actual Docker removal results. The final verifier proves exactly15 protected images remain; all15 original container IDs, image identities, start times, Config, HostConfig and complete mount records are preserved. Required configured health checks are healthy and web/local/JMComic/UAV capabilities remain available.
- The first public probe's403 observations remain in `verification.json`. The later direct no-proxy `final-probe.json` reports local NAS health and all four source/public HTTPS endpoints200. This required no infrastructure changes.
- Current protected image layers/tags/digests and effective Compose/watch files remain unchanged. No application code or runtime version was upgraded by this cleanup.
- The task summary and `.trellis/spec/backend/runtime-contract.md` accurately capture the explicit latest-only retention exception, semantic collection comparison and distinction between image deletion and physical space reclamation.

## Verification

Commands ran through `python -B scripts/project_env.py --`.

- Syntax/static check: AST parsing passed for all8 `.runtime/ops/image_cleanup_*.py` scripts.
- Evidence consistency: final17-delete/15-protect membership, failed historical apply status, successful independent verification, OCI identity and four final public200 statuses passed local assertions.
- Formatting: `git diff --check` passed.
- TypeCheck: no project application types changed; no separate Python type checker was claimed.
- Tests: production read-only acceptance evidence reviewed; no Go/product tests or remote deletion commands were rerun for this operational/documentation task.

This review did not deploy, remove resources, commit, archive or change the current task pointer.
