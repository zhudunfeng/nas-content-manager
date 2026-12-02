# Frontend implementation evidence

## Delivered behavior

- `web/src/components/CapabilitySettings.vue` reads the direct `/api/capabilities` DTO, shows native/external ownership, effective/saved/overridden states, prepares a patch of changed non-secret fields and nonempty secrets, and separates save from explicit apply. Editing the ordinary Torznab source clears the higher-priority advanced source file explicitly. Unknown writes retain their exact original revision, UUID, values and apply flag in component memory and expose an original-request retry. Read polling stops in hidden pages.
- `web/src/components/CollectionTargetFields.vue` applies source/mode/type target preferences only to a new intent. It rechecks when a precise preview becomes available or an initial preview leaves its busy state; reading suggestions temporarily gates new submissions. Manual target changes cancel late suggestions. An invalid preference clears both existing-library selection and first-library creation authorization. Editing an existing subscription keeps its explicit saved target.
- Direct BT uses the same validated preference API in `AddDownloadDialog.vue`; its fixed managed-library destination is preserved. Once submission begins, input and request identity remain frozen for uncertain-result recovery.
- `AttentionCenter.vue` presents durable open/resolved/all records, revision-bound acknowledgement and original-business navigation. Acknowledgement does not claim resolution, and lower-revision list responses cannot overwrite a newer acknowledgement.
- `CollectionSubscriptionDialog.vue` defaults new subscriptions to the deterministic SxxExx single-episode template, generates normal media extension selection, folds advanced regular expressions and size limits, and retains explicit automatic authorization. `保存并试运行` closes the editor before opening the existing preview dialog. Unknown subscription saves lock editing and require read reconciliation rather than duplicate creation.
- `AutoImportCenter.vue` offers external-source/authorized-media-root mappings, stability window, explicit first-scan inclusion and explicit enable consent. New mappings are disabled by default; every authorization-field edit clears consent. Counts distinguish accepted tasks from completed import. Unknown saves lock the snapshot and request list reconciliation.
- `App.vue` adds admin-only capability/attention/automatic-import pages, links them from settings and mobile More, and preserves the five primary mobile entries. Source/task/mapping actions carry durable entity IDs to their original business UI. Session cleanup clears every new navigation reference. The shared automation layout is imported directly so a first visit to settings does not depend on a previously loaded management chunk.

## Files owned and changed

- Shared wire and navigation types: `web/src/automation.ts`, `web/src/types.ts`.
- New pages/styles: `web/src/components/CapabilitySettings.vue`, `AttentionCenter.vue`, `AutoImportCenter.vue`, `automation.css`.
- Navigation/integration: `web/src/App.vue`, `web/src/components/CollectionCenter.vue`.
- Target consumers: `web/src/components/CollectionTargetFields.vue`, `AddDownloadDialog.vue`, `CollectionAcquireDialog.vue`, `CollectionJMComicDialog.vue`, `CollectionUAVDialog.vue`, `CollectionPreviewDialog.vue`, `CollectionSubscriptionDialog.vue`.

## Verified by this agent

- `python -B scripts/project_env.py -- npm --prefix web run typecheck`: passed, exit code 0.
- `python -B scripts/project_env.py -- npm --prefix web run build`: passed after all changes, including patch-only capability saves and the direct shared-layout import. Final output compiled 203 modules successfully; entry assets are `index-vkxuRFot.js` and `index-DUXq9uv5.css`.
- `git diff --check -- web/src`: passed; only the repository's LF-to-CRLF normalization notice was printed.
- Wire DTO review against `internal/app/automation_models.go` and `internal/app/capability.go`: frontend names, primitive types, envelopes, revisions and modes agree. Capability source types include both CLI and deployment values.
- No temporary frontend unit-test sources were generated.

## Integration boundaries and follow-up

- The parent owns and runs `scripts/verify_automation_browser.py` for real HTTP/browser checks, both themes and 375/768/1024/1440 viewport coverage. This record alone is not browser acceptance evidence.
- Backend owner confirmed that the automatic BT plan now freezes the candidate episode key/expression and only auto-selects a unique media file whose filename has the same season/episode. Range, season-pack and ambiguous releases continue awaiting selection. See the corresponding backend implementation and verification evidence before claiming end-to-end automatic selection.
- Native desktop capability writes need actual desktop-host or dedicated host-fixture evidence; an external-mode web server is read-only and cannot prove desktop restart/application.
- Real NAS and external production services are outside this agent's checks; accepted mapping tasks are not counted as imported media until the existing backend publishes and scans them.

## Browser-discovered correction

- Real browser run `.runtime/verify/automation-browser-04/result.json` found that local/register/novel preference reuse never sent its GET. A temporary bounded diagnostic reproduced a valid persisted preference from the real API and observed no corresponding browser preference request. This distinguished a UI admission bug from target-path validity or delayed-response handling.
- Root cause: Vue compiles an optional `boolean` prop as a runtime Boolean prop and casts absence to `false`. The original `preferenceEnabled?: boolean` plus `=== false` opt-out check therefore disabled every consumer that omitted the prop. `CollectionTargetFields.vue` now uses `withDefaults(defineProps<Props>(), { preferenceEnabled: true })`; existing subscription edits still pass an explicit `false`.
- Retain this contract for future optional Boolean switches: when omission means enabled, declare an explicit `true` default. An optional TypeScript annotation alone does not preserve `undefined` at the Vue runtime boundary.
- Temporary diagnostic source `.runtime/verify/target_preference_diagnostic.py` is removed after root-cause capture. Parent owns the final full browser rerun and persistent assertion evidence.

## Reusable contracts to retain

- Persist remembered targets server-side; fail closed on invalid remembered destinations and gate new submission while the initial validity check is pending.
- Form defaults may affect only new intent. A response with an unknown write result must not rebuild the request UUID/body or change the original apply flag.
- Display effective, saved, overridden, pending and actually ready states independently. Configuration edits use a true patch to avoid silently copying legacy or deployment settings into a new persistence layer.
- A safe template still requires server-side release ambiguity checks and a filename-to-candidate episode match after metadata arrives; generated regular expressions alone are not sufficient authorization.
- Source specifications: `.trellis/spec/frontend/app-contract.md`, `.trellis/spec/backend/collection-contract.md`, `.trellis/spec/backend/family-sharing-contract.md`, `.trellis/tasks/archive/2026-12/12-02-usability-automation/info.md`.

## Parent final acceptance

- After the optional Boolean correction, final built entry assets are `index-CCYo1dhK.js` and `index-DUXq9uv5.css`; the `CollectionTargetFields` chunk is `CollectionTargetFields.vue_vue_type_script_setup_true_lang-Cq4Ojc7N.js`. Exact names and file hashes are preserved by the frontend identity in the browser report.
- `.runtime/verify/automation-browser-acceptance/result.json` passed51 assertions:46 real application/browser,3 presentation fixtures and2 artifact identities. The frontend aggregate SHA256 is `05b83056b7c2a0989596cfbfa4b80abee3908f719667f90cd6274b142eb4e644`. Source remained frozen after this build.
- The browser exercised actual target lookup, mapping consent and imported item, template save and reasons, attention acknowledgement/deep-link/repair, four widths/two themes/keyboard, real cross-tab logout and viewer admission. Native writable settings have separate19-assertion desktop evidence in the parent `final-validation.md`; controlled UI writes do not stand in for desktop activation.
