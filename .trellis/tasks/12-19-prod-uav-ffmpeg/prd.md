# Production UAV FFmpeg repair

## Goal

Restore the production video plugin reporting that its local FFmpeg validation tool is unavailable. The user authorizes the production repair and necessary targeted deployment.

## Requirements

- Identify the actual execution container, configured executable, loader/library and startup-probe behavior before changing production.
- Repair the underlying cause in maintained source/deployment configuration as applicable, preserving download validation and network restrictions.
- Verify the production worker advertises an available UAV capability and can execute local FFmpeg validation as its normal user.
- Preserve NAS data, authentication, existing sources/tasks and all unrelated services. Validate the mounted data-volume UUID before writes.
- Use `ssh instabox`; connection details remain exclusively in the ignored local connection record.

## Acceptance criteria

- [x] Reproduce and retain a sanitized failure diagnosis.
- [x] Apply the smallest durable repair with a concrete rollback path.
- [x] Pass targeted automated checks and real production capability/local-media checks.
- [x] Record deployed image identity, actual results, boundaries and reusable lessons.

## Scope

No unrelated feature work, toolchain upgrades, storage changes, Docker daemon restart or instance reboot. Generated temporary unit tests are removed after running. No Git commit or archive is requested.

## Context

Initial source: `internal/collectionworker/uav.go:initWebTools`, `uavCapability`; `Dockerfile.collection-worker`; `compose.collection.yaml`; storage contract `.trellis/spec/backend/oci-storage-contract.md`.
