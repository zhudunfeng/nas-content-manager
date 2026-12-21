# Verification evidence

Date: 2026-12-10 (Asia/Shanghai).

## Python bridge

- Command: `python -B scripts/project_env.py -- .runtime/python/jmcomic-verify/Scripts/python.exe -B scripts/verify_jmcomic_bridge.py`
- Result: passed with pinned `jmcomic==2.7.12`, actual isolated subprocess probe, real client/downloader hooks and image decoding.
- Coverage includes selected chapter completeness, page/file/byte limits, retained-page limits, bounded progress, verified retry reuse, corrupt checkpoint rejection, partial failure, metadata drift and safe error categories.
- Transport substitutes domain discovery, album/chapter metadata, search and image responses; zero real network calls. This is offline bridge evidence, not live-site or NAS acceptance.
- Report: `.runtime/verify/jmcomic-real-bridge-30cf8c00bc4c432f9ff9e5dfb31a5867/report.json`.

## Application and worker integration

All commands used `python -B scripts/project_env.py -- ...`. Both binaries were built from the current source into `.runtime/bin/jmcomic-page-budget/` using `go build` for `./cmd/nas` and `./cmd/nas-collection-worker`.

| Verification | Actual result | Local evidence |
| --- | --- | --- |
| `python -B scripts/verify_jmcomic_page_budget.py --binary .runtime/bin/jmcomic-page-budget/nas.exe --worker-binary .runtime/bin/jmcomic-page-budget/nas-collection-worker.exe` | 34 assertions passed | `.runtime/verify/jmcomic-page-budget-20261210T045034970839Z-ce3abf/result.json` |
| `python -B scripts/verify_jmcomic.py` with the same binary arguments | 102 assertions passed | `.runtime/verify/jmcomic-20261210T045130697753Z-f12fc4/result.json` |
| `python -B scripts/verify_jmcomic_advanced.py` with the same binary arguments | 148 assertions passed | `.runtime/verify/jmcomic-advanced-20261210T045130701946Z-b9f643/result.json` |
| Independent legacy-response compatibility scenario | 4 assertions passed | `.runtime/verify/jmcomic-legacy-worker-review-20261210T045543983187Z-1ab1de/result.json`; details in `review.md` |

The budget regression uses actual application/worker processes with a controlled upstream protocol tool. It proves new and historical source defaults, exact 1500/default 1501 boundaries, strict invalid-input rejection, custom 1/1600/10000 settings, ordinary-source limits, source revision invalidation, original accepted request/hash on retry, and persisted settings after restart. A full 1500-image JPEG task passes worker publication, application validation, media import and authenticated final-page reading, including after the source budget is reduced and both services restart. Image bytes come from the protocol fixture, not a live JMComic site.

The compatibility proxy removes the new optional capability and preview field from current worker responses. It verifies fallback to the advertised generic ceiling and successful bounded acquisition; it does not run an archived worker release.

## Browser regression

- Rebuilt the frontend after the final accessible-label adjustment: `python -B scripts/project_env.py -- powershell -NoProfile -Command "npm --prefix web run build"` passed, including `vue-tsc --noEmit` and Vite production build.
- `python -B scripts/verify_jmcomic_browser.py --info .runtime/verify/jmcomic-page-budget-browser-20261210/browser.json`: **44 assertions passed**. Evidence: `.runtime/verify/jmcomic-page-budget-browser-20261210/browser-125849/result.json` and adjacent screenshots. The real form defaults to 1500, saves 2000, reloads that value for editing, changes it to 1750, preserves it through disable/enable, and displays the actual 1750-page preview limit. Includes actual import/reader flow and 375/768/1024/1440 widths in both themes.
- `python -B scripts/verify_jmcomic_search_batch.py` with the same binary arguments: **71 assertions passed**. Evidence: `.runtime/verify/jmcomic-search-batch-20261210T045849930562Z-be494b/result.json`. Includes search selection, responsive layout, batch acquisition/import, selected chapters and progress regression. The service uses a byte-for-byte copy of the final frontend build.
- Browser tools were launched through the project environment wrapper and used isolated local accounts/services. Controlled response cases are identified separately in their reports.

## Static checks and review

- `go vet ./...`, `go test ./...`, app/worker builds, frontend typecheck/build and `git diff --check` passed. Go packages currently have no persistent unit-test files; behavioral acceptance comes from the integrations above.
- Independent reviewer found no outstanding implementation defects; see `review.md`.
- Generated temporary compatibility test/tool source was removed. No new temporary `_test.go` classes remain; reusable Python integration/browser harnesses are retained.

## Corrected verification attempts

- The first browser run could not find the exact concise numeric label because its explanatory span formed part of the accessible name. The label and help are now separate with `aria-describedby`; the final 44-assertion run passed.
- The first search-batch run assumed its initial source was selected despite source ordering. The harness now explicitly selects its initial source before testing a switch; the final 71-assertion run passed.

## Acceptance boundary

All evidence is local and offline with controlled upstream data. No live-site download, target NAS, Docker deployment or throughput acceptance was performed. The owned persistent browser service was shut down after verification. No commit, push or deployment was performed.
