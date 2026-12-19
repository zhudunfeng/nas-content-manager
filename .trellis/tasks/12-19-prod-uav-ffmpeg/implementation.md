# FFmpeg startup-probe implementation

## Delivered source

- `internal/collectionworker/tools.go`: extract `probeVersion` returning the existing safe version plus an error classification. Existing `version` callers retain their string API. Preserve the ten-second per-attempt timeout, 4096-byte stdout limit, 64-KiB stderr limit, ASCII first-line limit of120 bytes, sanitized environment, offline mode and managed process cleanup.
- `internal/collectionworker/uav.go`: startup-only FFmpeg probe allows at most three attempts against the same resolved trusted executable, with250-ms lifecycle-cancellable waits. No runtime polling, late capability mutation, executable fallback, installation or network access. Cancellation and uncertain process cleanup stop retrying. Fixed Chinese logs classify timeout, cancellation, invalid response, process execution and cleanup failure, without logging paths, arguments or raw output. Success records attempt count; exhausted probes retain unavailable capability.
- Original raw and LF-normalized source digests are in `source-before.json`. Production startup's original exact failure was not logged; a specific timeout, output overflow or missing package is not established by the available evidence.

## Executed local checks

All commands ran through `python -B scripts/project_env.py --`.

- `go test ./internal/collectionworker -run TestProdFFmpeg -count=1 -v`: passed after final source edit, package time5.158s. Three top-level tests, thirteen named subtests, plus normal `initWebTools`/fixed yt-dlp version assertions. Real subprocesses exercised healthy startup, first/second-attempt recovery, persistent failure limited to three launches, invalid output remaining unavailable, empty/long/control/non-ASCII/oversized version rejection, safe first-line extraction, cancellation before launch and cancellation/reclamation of a running tool. Logs were checked for absence of test private stderr and executable path.
- `go vet ./internal/collectionworker`: passed before the final explicit no-retry-on-cleanup guard; broader final checks are reported separately.
- `go build -o .runtime/bin/prod-ffmpeg-worker-check.exe ./cmd/nas-collection-worker`: passed before that same final guard; production ARM64 build is separate evidence.
- `gofmt` applied to changed Go files; `git diff --check` passed.
- After final source and temporary-test removal: `go vet ./...`, `go test ./...` and the worker build all passed. The full repository test command reports no test files and proves compilation only; the preceding temporary real-subprocess suite is the behavioral evidence.

The newly generated `prod_ffmpeg_temporary_test.go` (SHA256 `db81445bbdb97f9fa7474ee8257091394bd8020bb2f85a000a7e43d4ccff978c`) was removed after successful execution under the project rule. Existing source/tests were preserved. No deployment, commit, archive or current-task change was performed by the implementer.

## Boundaries

Failed startups can take two additional ten-second probes and two250-ms waits, plus the unchanged process-cleanup bounds; parent lifecycle cancellation remains authoritative. Persistent missing/broken tools still disable video capability. Local Windows subprocess tests do not replace the native ARM64 candidate and production worker capability/media checks.
