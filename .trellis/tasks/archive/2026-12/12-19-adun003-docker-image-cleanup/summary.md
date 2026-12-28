# ADUN003 latest-only Docker image cleanup

## Actual delivery

OCI CLI and remote IMDS both verified ADUN003. The user explicitly clarified that only the latest deployed versions should remain, so unused rollback images were included in the deletion plan rather than archived again. No service was upgraded: "latest" here means the currently deployed selected image for each service.

Removed17 unused image records from32, leaving exactly15 images referenced by the15 existing containers/effective Compose services. The removed set includes obsolete NAS/worker versions, candidate/build-check images, superseded code-server toolchain attempts, its unused base image record and hello-world. Current images, tags/digests and layers remain verified. Old local rollback image handles referenced in historical deployment reports no longer exist; do not rerun old rollback scripts without first rebuilding/loading their exact image. Historical source/state backups and evidence were preserved.

All15 original container IDs/images/start times/configuration remain unchanged. Configured health checks are healthy; web/local/JMComic/UAV capabilities remain available. Both NAS domains, code-server and n8n source HTTPS and public endpoints return200 in the final no-proxy probe. Docker volumes, media, databases, source backups, networks and build caches were not deletion targets. No Docker daemon restart, container restart, reboot or application deployment occurred.

## Storage result

Nominal deleted image-size sum is17,717,969,577 bytes and must not be called reclaimed disk capacity: shared layers are counted repeatedly. The immediate measured root available space changed from23,200,481,280 to23,196,880,896 bytes (about3.6MB lower during normal service activity), with no meaningful physical-space gain established. Current `df -h` reports root49G / used27G / available22G, data98G / used8.1G / available90G.

Docker now reports15 images/15 active, image storage9.482GB, and196 build-cache records totaling5.375GB. Before image deletion much of that cache storage was shared with named images; deleting image records exposed more cache-only reclaimable layers. Image removal does not authorize or imply builder-cache pruning. Cache cleanup would be a separate scoped request. No claim of physical bytes freed is made.

## Evidence

- `oci-identity.json`: successful authenticated OCI instance query, ADUN003 RUNNING; `inventory.json`: remote IMDS identity, expected data UUID, original containers/images and initial disk usage.
- `plan.json`: initial conservative plan, superseded by user's latest-only clarification. `plan-latest.json`: final frozen17-delete/15-protect plan SHA256 `39187b834bccff1757b4f99d2f36d93316c746593af73b527910a77435b8d29c`.
- `apply.json`: all17 actual exact removals with Docker responses, `--no-prune`, no force. Its `passed:false` remains preserved: the final strict `Mounts` array comparison failed because Docker reordered records. All deletions had already completed; none was repeated.
- `verification.json`: independent read-only proof of exact remaining image set, all original container identities/start times/config and complete mount-record equality by destination, image layer/tag/digest preservation, unchanged Compose/watch files and active plugin capability. Array-order observations remain visible separately.
- `final-probe.json`: local NAS health, normal-CA origin HTTPS and all four public endpoints200 with explicit no-proxy transport. The first verification's default urllib transport yielded403 via inherited proxy; the final diagnostic bypassed that proxy without changing infrastructure or application configuration.
- Scripts live ignored under `.runtime/ops/image_cleanup_*.py`. Full raw configurations/logs remain private on server at `/opt/nas-content-manager/.runtime/ops/docker-image-cleanup`. Use `ssh instabox`; actual connection values remain only in the ignored local record.

## Reusable decisions and constraints

Protect actual runtime plus effective Compose references, including `.env` overlay order. A single container's config-file label can describe a partial invocation; recompute each project's true current entry. Compare unordered inspect collections semantically. Freeze exact deletion membership, reject new references, never force image removal and never repeat completed deletion merely to satisfy a flawed verification assertion. Distinguish image identities, shared layers, cache storage and filesystem deltas. Durable rules are recorded in `.trellis/spec/backend/runtime-contract.md`.

The request is complete. Build-cache reclamation, registry upgrades and old state-backup cleanup were outside this task. No Git commit/archive was requested or performed.
