# Implementation contract and ownership

## Scope and authorization

The user selected all five slices on 2026-12-02. Implement them through the existing app, desktop controller and collection/download machinery. No extra confirmation gate, onboarding wizard, backup scheduler or outbound notification channel.

## Integration design

- Use incremental SQLite schema8 for durable target preferences, attention records and explicit completed-directory mappings/discoveries. Preserve historical schema definitions and synchronize current-head snapshot probes and offline-account support.
- Automation routes use `/api/automation`. The backend design in `research/automation-implementation.md` is authoritative once written. Target preference keys include source, mode and content type; defaults only affect new intent. Validate actual type/path again before dispatch.
- Attention derives from existing source/task/download/job facts, persists one identity per problem and resolves only when the underlying fact changes. Acknowledgement is not completion.
- Completed-directory mappings are explicit, disabled by default unless deliberately enabled, and pin canonical authorized roots. Stable file facts feed existing readonly register previews/tasks under a durable request ID; no second acquisition worker or HTTP self-calls.
- Capability configuration is injected by a typed desktop-host interface through `app.RunOptions`. HTTP handlers remain within app authentication/CSRF boundaries. Configuration saves and restart/application cannot synchronously wait for the serving handler to stop. Return effective/saved/override/pending states separately and keep secrets write-only. CLI/container mode reports its actual limitations.
- The subscription template covers deterministic SxxExx single-episode releases, retains advanced rules and the existing dry run. Baseline fetch does not backfill history automatically.

## Ownership during implementation

- Automation implementer: new `internal/app/automation*.go`, relevant collection/download helpers, `store.go`, schema/snapshot/offline-account compatibility and `scripts/verify_automation.py`. Does not edit `server.go` or frontend.
- Frontend implementer: `web/src/**` for all five flows, shared types and target preference consumers. Coordinates wire DTOs with both backend owners.
- Capability implementer/reviewer: `internal/desktop/**` and new `internal/app/capability*.go`. Reports required `server.go` fields/options/routes to parent.
- Parent: `internal/app/server.go` integration, existing verifier current-head expectations, Trellis/context, docs/spec, end-to-end verification and final fixes. Shared-file edits must be coordinated first.

All agents share the checkout; do not revert other edits. Production methods/configuration/entity fields retain Chinese comments and typed signatures. Commands run through `python -B scripts/project_env.py -- ...`.

## Verification

Run Go vet/test/build, frontend typecheck/build, affected desktop compilation, isolated automation/API/browser workflows, migration/snapshot/offline-account regressions and existing collection/download checks as appropriate. Temporary newly generated unit-test source files are removed after execution. Retain reproducible integration scripts and record fixture versus real platform/live-service limits.
