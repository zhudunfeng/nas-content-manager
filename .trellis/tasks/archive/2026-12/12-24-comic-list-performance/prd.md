# Optimize the comic list for large series

## Requirements

- Render the mixed comic list from paginated card summaries. Request the chapter directory only for the open series.
- Avoid reparsing a large collection task's page manifest once per chapter and avoid repeated whole-library aggregation for one list response.
- Preserve exact publication eligibility, account and library access, missing and recycle exclusion, distinct chapter counts, preferred versions, cover choice, personal progress, search and stable sorting.
- Preserve the established API and schema. Keep list data available when returning from a series, with account changes and stale request cancellation still enforced.

## Acceptance

- [x] Compare complete business response bodies on the same isolated database before and after the change. Include a large directory manifest, a small series, standalone comics, search, sorting, and pagination.
- [x] Verify original comic series integration, including grants, ready/recycle/missing, versions, reader navigation, and generated image reads.
- [x] Verify in a browser that the list shows mixed cards without requesting a chapter directory, and that returning from a pending chapter request restores the list.
- [x] Run Go vet/test/build and the frontend production build. Remove task-generated unit test sources after execution.

See [the task summary](summary.md) for measured results and local evidence.
