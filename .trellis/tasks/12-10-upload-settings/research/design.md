# Settings ownership and default storage

- Existing `CapabilityHost` belongs to the desktop controller. CLI/Docker must continue exposing that host configuration as read-only. The upload switch is app-owned and uses a separate administrator API rendered in the same page.
- A saved application setting overrides the initial environment fallback. The browser edits only the boolean, never the writable root or arbitrary deployment settings.
- Default native storage is a sibling of canonical DataDir. Keeping uploads outside DataDir preserves existing protection, recycle and publication boundaries. Explicit roots remain pre-existing dedicated directories. Docker image creates/chowns `/uploads`; base Compose mounts a separate named volume there, and the optional overlay substitutes a host path at the same target.
- Runtime enabled state cannot be written into immutable `App.config`. Root initialization and final part/publication commits need synchronized ownership. Disabling pauses accepted work without rewriting it into a disk failure.
- Frontend keeps stable revision/requestId/intent after uncertain writes, locks the checkbox, and provides explicit original-request retry. Read state cannot stand in for a write receipt. The separate upload form remains editable in deployment mode without altering the desktop-only form.
- UI guidance: `ui-ux-pro-max` local UX query `loading indicators` matched the Feedback/Loading Indicators rule. Preserve focus, explicit busy feedback, visible field labels and 44px checkbox label target using current theme tokens.

Sources: `internal/app/capability.go`, `upload_runtime.go`, `upload_store.go`, `upload_api.go`, `web/src/components/CapabilitySettings.vue`, `compose.yaml`, `Dockerfile`, `.trellis/spec/backend/{upload,capability-settings}-contract.md`.
