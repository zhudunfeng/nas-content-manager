# Frontend Directory Structure

`web/src/` keeps `main.ts` and `App.vue` at its root. `main.ts` mounts Vue and imports the global stylesheet. `App.vue` assembles the workspace, route views, and cross-page dialogs. `features/workspace/useWorkspace.ts` coordinates session-driven resets and refreshes across those entry points.

| Directory | Responsibility | Example |
| --- | --- | --- |
| `views/<domain>/` | Page entry points for the existing Hash navigation | `views/collection/CollectionView.vue` |
| `components/<domain>/` | Business UI used by pages, modals, playback, and reading | `components/collection/jmcomic/CollectionJMComicSearchPanel.vue` |
| `components/shared/` | UI usable across business domains | `components/shared/DialogShell.vue` |
| `features/<domain>/` | Domain models, API workflows, and composables | `features/catalog/useCatalog.ts` |
| `routers/` | Hash route names, admission, navigation targets, and lazy view imports | `routers/useWorkspaceRouter.ts` |
| `stores/` | Application-wide session and account lifecycle | `stores/session.ts` |
| `types/` | Types shared across several domains | `types/media.ts` |
| `utils/` | Shared HTTP and formatting helpers | `utils/api.ts` |
| `styles/` | Global theme, layout, and cross-component style rules | `styles/index.css` |

Place domain-only types beside the feature that owns their definitions. Import types from their owner using `import type`. Keep page and dialog state local to their component or feature composable. Use observable lifetime boundaries such as session changes and component unmount when extracting request cancellation, timers, and playback cleanup.

Keep page-level components in `views` and name them with the `View.vue` suffix. Extract an independent section or workflow when it can expose a typed interface. Put UI in the owning `components/<domain>/` package and its stateful workflow in `features/<domain>/`. Use `components/shared/` for controls such as dialogs and icons that serve multiple domains.

## Where to start a change

- Navigation and page access → `routers/types.ts`, `routers/navigation.ts`, `routers/useWorkspaceRouter.ts`, and `routers/lazy-views.ts` for lazy views. Follow the page binding in `App.vue` to its view. Preserve existing Hash URLs, role admission, entity handoffs, and lazy imports.
- Catalogue and media actions → `views/catalog/CatalogView.vue` and `components/catalog/MediaDetailsDialog.vue` for UI, `features/catalog/useCatalog.ts` for list projections and filters, and `features/catalog/useMediaActivity.ts` for details, reading handoff, and item writes.
- Readers and playback → `components/reader/` for the dialogue and image stage, `features/reader/` for EPUB and progress, `features/comics/` for comic page state, and `components/video/` plus `features/video/` for video playback.
- Collection plugins → `views/collection/CollectionView.vue` for the page, then matching `components/collection/jmcomic/`, `components/collection/uav/`, `features/collection/jmcomic/`, or `features/collection/uav/` for the workflow being changed.
- Session and identity → `stores/session.ts` for account generation and cross-tab signals, `stores/useAccountSession.ts` for application session transitions, and `features/workspace/useWorkspace.ts` for dispatching reset and refresh to each owning module.

## When moving code across files

- Keep request cancellation, timers, and media cleanup attached to the component or session lifetime that owns them. Keep component inputs and emitted events typed. Check dialog focus after moving an element with a template ref, and check lazy imports and worker entry paths after moving their files.
- Preserve DOM relationships used by global CSS and accessibility controls. Keep the import order in `styles/index.css` and the position of responsive overrides when moving style rules.
- Run `python -B scripts/project_env.py -- npm --prefix web run build`. For moves that affect interactive behavior, check the changed route, dialog, or media workflow in a browser. See the [application contract](./app-contract.md) for behavior and the [frontend check](./index.md#quality-check) for coverage.
