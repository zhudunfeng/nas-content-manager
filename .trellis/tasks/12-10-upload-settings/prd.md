# Local upload defaults and administrator settings

## Authorized requirement

The user requested: “优化本地上传功能，默认启用，是否启用可在前端配置”. Implement now, retaining four-media chunk upload behavior.

## Delivery

- Local upload is enabled by default. Native startup chooses a dedicated sibling directory `<canonical DataDir>-uploads` when no root is configured. Only that automatic directory may be created; explicit roots retain existing ownership and isolation checks. Docker has a dedicated persistent upload volume at `/uploads`.
- Administrators can enable/disable uploads in the existing capability settings page in CLI, Docker and desktop deployments. Save persists across restart and takes effect without restarting the service. Saved application preference overrides the initial `NAS_UPLOAD_ENABLED` fallback; upload root and size limits remain deployment configuration.
- Expose separate strict administrator GET/PUT `/api/uploads/settings`, returning enabled preference, actual availability, sanitized reason, revision and source. PUT requires revision, stable requestId and boolean enabled. Reject malformed/unknown/duplicate/null input, stale revisions and reused IDs with changed intent. Bound persisted receipts and preserve identical retries after lost responses and restart.
- Saving off prevents further upload mutation/publication while preserving acknowledged chunks, existing uploads and published media. Enabling resumes valid pending work. No settings read creates media libraries or installs dependencies. Runtime access must be race safe; root handles remain valid for in-flight work.
- The page displays effective availability separately from the chosen enabled preference, independent of the existing desktop-only host configuration. Preserve the original capability save/apply behavior. Show actionable disabled/unavailable reasons in the upload center.

## Verification

- Isolated API checks: clean defaults, default root safety, disabled fallback, persistence precedence/restart, CAS/idempotency, strict input, authentication/role boundary, off blocks writes, on resumes chunks/publication, existing media stays readable.
- Browser: actual settings save/reload/toggle, pending/error behavior, mobile and desktop layout, light/dark.
- Existing upload integration and capability regressions where applicable; Go vet/test/build and frontend typecheck/build.
- Keep reusable integration verifiers, remove task-generated temporary unit test sources, preserve schema12.

## Boundaries

No deployment, Git commit or task archive. No real private SSH connection values in artifacts. Existing read-only media mounts and original desktop host configuration ownership remain intact.
