# ADUN003 unused Docker image cleanup

## Goal

Remove obsolete Docker images on OCI instance ADUN003. The user explicitly clarified: keep only the latest deployed versions, including removal of unused rollback images.

## Requirements

- Confirm OCI instance identity and remote IMDS identity; use `ssh instabox` for guest Docker operations.
- Inventory all container image references and effective Compose image references before choosing targets.
- Preserve every existing container image and effective deployment image. Remove unused rollback/candidate/build-check/base/install-test image entries under the explicit latest-only instruction. Do not create new old-image archives.
- Freeze an exact deletion plan with image IDs/references and revalidate it immediately before removal. Use explicit image removal without force or implicit parent pruning.
- Do not stop/recreate services or remove containers, volumes, networks, build caches, source backups or media.
- Record actual freed filesystem space separately from nominal image sizes and verify unchanged service identities/health afterward.

## Acceptance criteria

- [x] OCI/remote identity and inventory recorded without credentials.
- [x] Exact protected/deletion sets reviewed and applied.
- [x] Target removals and actual storage delta reported.
- [x] All original containers and protected images preserved; health/capability checks pass.

## Boundaries

No Git commit/archive, no global prune, no disk migration or Docker daemon restart. Actual connection values stay only in the ignored local record. This task is image maintenance, not an application code change.
