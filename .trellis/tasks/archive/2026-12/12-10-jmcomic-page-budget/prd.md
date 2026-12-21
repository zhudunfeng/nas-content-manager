# JMComic chapter page budget

## Goal

Raise the JMComic download chapter-page budget to a default maximum of 1500 pages and expose the budget in the existing frontend configuration.

## Requirements

- Default maximum download budget: 1500 pages.
- Administrators configure `jmcomicMaxPages` in the existing source create/edit dialog, using integers 1–10000 and default 1500. Persist it with the source JSON without a database migration.
- The budget counts the sum of selected chapter pages in one task (each album in a batch has its own budget).
- Introduce an explicit JMComic worker page capability/ceiling of 10000, separate from generic collection file defaults; keep unrelated collection limits unchanged. When talking to an older worker without this capability, use its advertised generic limit and show the effective minimum in the preview.
- Return the effective page budget in JMComic preview metadata so the download dialog displays the actual enforced limit.
- Apply the configured budget consistently to chapter selection, task validation, and worker execution.
- Preserve complete chapter publication; an exceeded budget must produce a clear Chinese error rather than silently truncate downloads.
- Keep legacy configuration compatible and retain Chinese comments, typed values, and business logs. Missing source budget defaults to 1500; legacy full edits that omit the field preserve an existing explicit value. Reject explicit invalid values (including zero/null/fraction/string), and reject this setting on unrelated source kinds.
- Source enable toggles preserve the value. Editing a source invalidates new preview use through its revision; accepted task retries and publication/import use the original frozen budget, including historical tasks.

## Acceptance Criteria

- [x] Missing budget uses 1500 pages through every download stage; 1500 pages are accepted and 1501 are blocked by default.
- [x] A frontend edit persists across list reads and restart and affects subsequent JMComic downloads; toggling enabled state preserves it.
- [x] At least one >1000-page protocol-fixture task completes actual file validation, publication, import and reading.
- [x] A source edit leaves already accepted task retry input and hashes unchanged.
- [x] Invalid values and exact/over-budget boundaries are handled consistently.
- [x] Relevant backend, bridge, and frontend verification passes.
- [x] Generated temporary unit tests are removed after execution.

Acceptance evidence is recorded in `verification.md`, independent review in `review.md`, and reusable delivery notes in `summary.md`. All acceptance used isolated local services and controlled upstream data; live-site/NAS deployment is outside this task.

## Technical Approach

Reuse the source configuration and revision mechanism and the existing immutable private `PreviewRequest.MaxFiles` / `OperationRequest.MaxFiles` transport. Add an optional JMComic-specific worker capability so new installations support the source budget without raising generic limits. Validate published JMComic output against its accepted request budget, preserving all existing byte, raster, identity and completeness checks. Keep the Python bridge's absolute 10000-page guard and its real downloader budget checks.

## Decision (ADR-lite)

- Context: generic application and worker limits both default to 1000, and later publication also reads the generic application limit.
- Decision: configure a source-specific page budget and carry it through the immutable request, with an explicit worker capability and effective preview display.
- Consequences: frontend saves take effect for subsequent previews without restarting processes; generic collection sources keep their prior budgets; old workers remain bounded by their advertised limit. No new dependency or generic capability-settings restart workflow.

## Implementation Plan

1. Add typed source configuration/defaulting/validation and optional worker capability; update preview and frozen publication budget flow.
2. Add the labeled frontend source field and actual-budget preview text, preserving full PATCH behavior and source invalidation.
3. Extend reusable integration/browser fixtures, run relevant regressions, update contracts and record evidence. Remove generated temporary unit-test files.

## Open Questions

- None currently blocking; existing code conventions determine configuration placement and validation.

## Definition of Done

- Implement the complete configuration flow, document the default and semantics, and record actual validation evidence.
- Run project checks with `python -B scripts/project_env.py -- ...`.

## Out of Scope

- Download concurrency, retry policy, deployment, and unrelated local media upload work.

## Research References

- [Repository research](research/jmcomic-page-budget.md) — existing budget gates, configuration precedents, immutable request compatibility and verification entry points.

## Technical Notes

- Keep unrelated task `.trellis/tasks/archive/2026-12/12-10-local-media-upload/` intact.
- Follow `.trellis/spec/backend/jmcomic-contract.md` and the applicable frontend/backend guidelines.
- The user's implementation request supplies authorization to implement this concrete scope; no additional preference decision is blocking.
