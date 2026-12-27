# Frontend Directory Structure

`web/src/main.ts` mounts Vue and imports the global stylesheet. `App.vue` assembles the workspace, route views, and cross-page dialogs. `features/workspace/useWorkspace.ts` coordinates session-driven resets and refreshes across those entry points.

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

Keep page-level components in `views` and name them with the `View.vue` suffix. Extract an independent section or workflow when it can expose a typed interface. Preserve the DOM relationships used by global styles and accessibility controls. When splitting `styles/index.css` or its modules, preserve stylesheet order and responsive overrides. Keep lazy route entries and role checks wired through the workspace.
