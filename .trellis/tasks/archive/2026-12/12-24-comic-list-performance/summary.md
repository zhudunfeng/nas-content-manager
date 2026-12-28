# Comic list performance retrospective

## Delivery and decisions

- The comic list shares one SQLite projection across the total, mixed card page and series summaries. The directory runs the same projection scoped to the selected series. Both use a short read-only transaction and batch the original Item data for the selected page. See [comic_series_api.go](../../../../../internal/app/comic_series_api.go) and [comic_series_store.go](../../../../../internal/app/comic_series_store.go).
- Expand each candidate collection task's page manifest once and aggregate by task and normalized direct parent path. Preserve live authorization, root and owner boundaries, ready state and exact byte and timestamp checks. An empty or out-of-range page retains the matching total. See the [comic series contract](../../../../spec/backend/comic-series-contract.md).
- [App.vue](../../../../../web/src/App.vue) restores the current list page and scroll before refreshing it. An open series refreshes its own directory, and opening or leaving it cancels the superseded request. The [browser verifier](../../../../../scripts/verify_comic_series_browser.py) holds both requests to demonstrate independent rendering.

## Verification

- The same isolated SQLite snapshot contained a 401-chapter series with 9,202 pages in one collection manifest. Three default list calls to the original Go handler took 108.59, 112.20 and 111.36 seconds. The updated handler took 0.23, 0.39 and 0.45 seconds. The comparison used one SQLite connection and the two handlers on the same local machine, without network or production mounts. The snapshot and response pairs are in `.runtime/tmp/comic-list-performance.db` and `.runtime/tmp/comic-list-{before,after}/`.
- All 11 complete business responses matched after excluding optional HTTP trace metadata. Cases included default and title/progress sort, large and small series searches, an out-of-range page, a filtered standalone page, and two viewer accounts. A direct per-item versus bulk eligibility comparison on the unexpanded snapshot matched four complete ID sets with 172, 116, 3 and 51 visible rows. The generated Go probe was removed.
- The [comic integration result](../../../.runtime/verify/comic-series-20261224T033818358577Z-ac516e/comic-series-result.json) passed 99 assertions, including live grants, readiness, recycle, missing, chapter versions and pagination. The [browser result](../../../.runtime/verify/comic-series-browser-20261224T034349695287Z-3e5e88/comic-browser-result.json) passed 67 assertions and reported zero unhandled JavaScript errors. The [core baseline](../../../.runtime/verify/baseline-20261224T033948015059Z-dc0467/run-manifest.json) passed 56 assertions. Go vet, test and builds, the Vue/TypeScript production build and the diff whitespace check passed.

## Remaining

Local acceptance is complete. The changes are pending review and have no deployment or live NAS measurements.
