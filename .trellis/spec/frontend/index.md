# Frontend Development Guidelines

> Best practices for frontend development in this project.

---

## Overview

The first release uses Vue 3 SFCs, strict TypeScript, Vite, and local CSS/SVG. The concrete application contract below takes precedence over the older unfilled topic templates.

## Pre-Development Checklist

For the service monitor view, also read [NAS monitoring contract](../backend/monitor-contract.md).
For the service logs view or HTTP trace headers, also read [Service logs and tracing](../backend/logging-guidelines.md).

1. Read [Application contract](./app-contract.md), `docs/api.md`, and the task's visual design.
2. Inspect actual neighboring components, shared types, and API helpers.
3. Preserve Chinese method/field/config comments, explicit types, and accessible controls.
   Use the [directory structure](./directory-structure.md) to locate the owning page, component, or feature package.
4. For the JMComic search/download dialog and its source form, also read [JMComic plugin contract](../backend/jmcomic-contract.md); preserve stable submission IDs and metadata invalidation.
5. For UAV video search/download, also read [UAV plugin contract](../backend/uav-contract.md) and [UAV access contract](../backend/uav-access-contract.md); preserve single-episode IDs, expiring metadata, secret cleanup, response generations and stable submission UUIDs across access/mirror/provider/quality/URL selections.
6. For family accounts, grants, member navigation or account switching, also read [Family sharing contract](../backend/family-sharing-contract.md); verify server ACL as well as UI admission, per-account async generations and shared-Cookie binding.
7. For capabilities, remembered targets, attention, subscription templates or completed-directory mappings, read [Automation contract](../backend/automation-contract.md) and [Capability settings](../backend/capability-settings-contract.md). Preserve frozen submission identities, write-only secrets and actual runtime/import facts.

8. For content deletion, recycle management or retention settings, read [Content recycle contract](../backend/recycle-contract.md).
9. For personal comic/video/image albums, read [Media album contract](../backend/media-album-contract.md), including owner/session isolation and image page context.
10. For video controls, FLV/TS/M2TS adapters, buffering or resume, read [Video playback contract](./video-playback-contract.md).
11. For UAV/JMComic source NAS authorization, read [Plugin private network contract](../backend/plugin-private-network-contract.md); preserve explicit checkbox state, type-switch reset and server-only injection into searches/previews/tasks.
12. For saving original files to the user's computer, read [Browser download contract](./browser-download-contract.md); preserve bounded chunks, destination commit, session binding and native compatibility.
13. For local uploads, read [Local upload contract](../backend/upload-contract.md); preserve the two-slot queue, HTTP-compatible bounded hashing, full acknowledged-part verification on reselection and distinct publication/import states.
14. For video-series browsing, episode correction or automatic next-episode playback, read [Video series contract](../backend/video-series-contract.md) and retain the original player/progress lifecycle.

14. For the download runtime card and dynamic source/search/batch budgets, read [Download runtime settings](../backend/download-settings-contract.md).
15. For automatic comic grouping, chapter/version pages and previous/next chapter navigation, read [Comic series contract](../backend/comic-series-contract.md).

## Quality Check

Run `npm --prefix web run build`, which already includes `typecheck`; use `npm --prefix web run typecheck` alone when only a type check is needed. Do not execute both for the same build. For UI/reader changes, check real endpoints in a browser at 375/768/1024/1440 widths, both themes, error/empty states, keyboard/dialog behavior, and reader progress. See `docs/verification.md` for actual executed coverage.

---

## Guidelines Index

| Guide | Description | Status |
|-------|-------------|--------|
| [NAS monitoring contract](../backend/monitor-contract.md) | Administrator monitor, true zero/unknown metrics, stale snapshots and polling cleanup | Implemented locally; target pending |
| [Comic series contract](../backend/comic-series-contract.md) | Automatic comic list entries, chapter/version pages and original-reader progress handoff | Implemented locally; target pending |
| [Video series contract](../backend/video-series-contract.md) | Library-local series, season/episode navigation and account-bound playback continuation | Implemented locally; target pending |
| [Local upload contract](../backend/upload-contract.md) | Four media upload entry points, persistent session queue, bounded hashing and verified source reselection | Implemented locally; target pending |
| [Browser download contract](./browser-download-contract.md) | Bounded original-file chunks, local writes, session-safe native fallback and commit lifecycle | Implemented locally; target pending |
| [Media album contract](../backend/media-album-contract.md) | Personal same-type album views, details picker and original readers | Implemented locally; target pending |
| [Application contract](./app-contract.md) | Actual state, API, readers, safety, responsive interaction | Implemented |
| [Video playback contract](./video-playback-contract.md) | Native Range, lazy MSE, sequential TS, retry/resume and cleanup | Implemented locally; target pending |
| [Automation contract](../backend/automation-contract.md) | Capabilities, target preferences, attention, templates and completed-directory import | Implemented locally; target pending |
| [Directory Structure](./directory-structure.md) | Page, component, feature, router, session, type, and stylesheet ownership | Implemented |
| [Component Guidelines](./component-guidelines.md) | Component patterns, props, composition | To fill |
| [Hook Guidelines](./hook-guidelines.md) | Custom hooks, data fetching patterns | To fill |
| [State Management](./state-management.md) | Local state, global state, server state | To fill |
| [Quality Guidelines](./quality-guidelines.md) | Code standards, forbidden patterns | To fill |
| [Type Safety](./type-safety.md) | Type patterns, validation | To fill |

---

## How to Fill These Guidelines

For each guideline file:

1. Document your project's **actual conventions** (not ideals)
2. Include **code examples** from your codebase
3. List **forbidden patterns** and why
4. Add **common mistakes** your team has made

The goal is to help AI assistants and new team members understand how YOUR project works.

---

**Language**: All documentation should be written in **English**.
