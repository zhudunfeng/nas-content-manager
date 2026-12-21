# Research: fixed yt-dlp fragment retry and relay range mismatch

- Query: Explain why UAV Huangguo concurrent HLS downloads may remain at the final fragments and identify a minimal protocol fix.
- Scope: mixed; repository relay and the locally installed pinned downloader, with attempted official source verification.
- Date: 2026-12-13
- Baseline: auto / 09dfb95; line references describe the files before this task's implementation.

## Findings

### Files and versions inspected

- `internal/collectionworker/uav.go:29` pins yt-dlp **2026.10.26**. `fetchUAVMedia` at line483 registers a finite relay scope, selects native HLS, sets configured concurrency, and adds `--no-continue` for a fresh acquisition (lines489–525).
- `internal/collectionworker/uav_relay.go:35` accepts only `bytes=<start>-<end>`; `parseUAVRange` at line40 rejects an omitted end. `serveUAVMedia` at lines236–245 returns HTTP400 for that rejected range before requesting the registered upstream resource.
- `internal/collectionworker/download_settings.go:57` maps both ordinary HTTP retries and fragment retries from the runtime settings; these are separate retry layers.
- `.runtime/download-limits-venv/Lib/site-packages/yt_dlp/version.py:3` identifies the installed source as **2026.10.26**, release Git head `c91f8de0bfb3577894abad716eaaa01659e6bd14`. This is an ignored local dependency, not a new project source file.
- The same local package's `downloader/http.py` and `downloader/fragment.py` provide the precise retry behavior below.
- `scripts/verify_uav_resume.py:245` already has a real locked-downloader fixture for explicit retry, but uses three complete local segments and concurrency1. That evidence does not cover an interrupted fragment through the actual Go relay.

### Confirmed protocol mismatch

1. `downloader/http.py:59` checks `continuedl` when determining whether to reuse a pre-existing `.part` at the beginning of an HttpFD invocation.
2. Independently, `http.py:237–246` handles a read/short-body failure by closing the output and setting `ctx.resume_len` to the current partial file size. There is **no `continuedl` guard in this in-process retry path**. Read errors invoke it at lines250–253; a short response invokes it at lines339–341.
3. The next connection uses that offset (`http.py:79–86`). When there was no explicit original byte-range end, the retry request is **`Range: bytes=<partial_size>-`** (`http.py:93–116`).
4. The Go relay rejects this valid open-ended continuation range with400. Raising retries alone cannot make that requested continuation protocol valid.
5. With explicit operation resume enabled, retained partial fragment files can also trigger this range on the next downloader invocation. On a fresh acquisition, a later fragment-level retry may restart that fragment because `continuedl=false`; this can hide a one-time interruption, but does not repair the rejected HTTP retry path. A deterministic regression should set fragment retries0 while leaving HTTP retries positive so the two layers cannot mask each other.

**Precision about `--no-continue`:** `fragment.py:167–174` creates `HttpQuietDownloader` with `**self.params`; `fragment.py:120–121` checks its `continuedl` value before reusing an old fragment partial. Therefore the claim that FragmentFD simply ignores `--no-continue` is incorrect. The defect is the mismatch with HttpFD's **same-invocation recovery**, which still resumes bytes after a read failure.

### Why concurrent execution can look stuck at the end

- `fragment.py:493–501` consumes `ThreadPoolExecutor.map` results in playlist order, then decrypts/appends each fragment. Later fragments can finish while the next required result is still waiting or retrying.
- `fragment.py:242–280` tracks progress from fragment transfer hooks and increments a finished-fragment count. A count near the total is not proof that every required fragment has been appended, or that remux/decode can start.
- Fatal missing-fragment behavior remains enabled by the project's `--abort-on-unavailable-fragments`; changing it to skip fragments would conceal corruption and violate the existing completeness contract.
- These mechanisms explain the symptom and identify an actual protocol defect. They do not establish that every historical production stall had this cause.

### Minimal repair and regression boundary

Support **only an additional single open-ended range `bytes=N-`** for already registered media resources. Preserve the existing bounded-range path and AES key restrictions. Validate the upstream206 `Content-Range`: requested start must match, concrete end/total must be internally consistent, an open-ended response must reach `total-1`, and total/remaining length must stay within the operation's resource budget. Reject wrong ranges, ignored closed ranges, unknown totals, suffix/multiple ranges and over-budget bodies. For an ignored open-ended range, allow a valid full200 without Content-Range so the fixed downloader resets and rewrites its partial fragment. Preserve incomplete framing on short or overlong upstream bodies; do not accept a successful download merely because a header claims completion.

Recommended local fixture:

1. Use the exact pinned downloader library (or the separately verified official executable), real Go relay, finite HLS and concurrency greater than1. Serve distinct segment bodies, interrupt one or more final segments after actual bytes, then correctly serve the requested remainder. Record the actual downloader distribution; a library launcher is not the official standalone EXE.
2. Before the patch, prove the exact open-ended retry reaches the relay and fails400. After the patch, verify the retry is accepted and output bytes/hash match the full ordered segment concatenation. A timer alone or a final process exit is insufficient evidence.
3. Cover `--no-continue` with ordinary retries enabled/fragment retries0, then verified existing-part continuation. Add malformed206/short-body/permanent-failure cases and bounded cancellation. Keep full offline remux/decode/duration validation authoritative.

## External references and verification limits

Official tag references, matching the pinned local version:

- `https://github.com/yt-dlp/yt-dlp/blob/2026.10.26/yt_dlp/downloader/http.py`
- `https://github.com/yt-dlp/yt-dlp/blob/2026.10.26/yt_dlp/downloader/fragment.py`
- `https://github.com/yt-dlp/yt-dlp/blob/2026.10.26/yt_dlp/downloader/hls.py`

Web searches and official raw/GitHub-page opens were attempted but returned no usable tool content. A subsequent in-memory request to the official raw source failed during TLS handshake with WinError10054. Consequently, this research **does not claim successful fresh upstream byte-for-byte verification**. Its executable-source conclusions come from the local package whose version and release head were inspected; the links above identify the exact official files for independent review. No dependency update or external source installation was performed.

## Related specs

- `.trellis/spec/backend/uav-contract.md`: finite HLS relay, exact range/body framing, explicit operation resume, full decode/duration validation and evidence distinctions.
- `.trellis/spec/backend/download-settings-contract.md`: configured retry/concurrency values remain active without weakening protocol or completeness requirements.
- `.trellis/spec/backend/baseline-contract.md`: isolated fixtures, actual assertion/output evidence and no production acceptance claims from local tests.

## Caveats / Not Found

- The parent investigation's current read-only production observation was concurrency1 with13/73 fragments completed, not the historical final-fragment stall. Do not label it a production reproduction of this defect.
- No production downloads, task retries, settings changes or credential reads were performed by this research agent.
- The relay also lacks an independent body-read deadline, but its operation context and downloader socket timeout are separate mechanisms. That observation is outside the confirmed range-mismatch fix; no additional timeout change is proposed here without a dedicated reproduction.
- This document is source research, not a test result. The parent task must record its real pre-/post-patch downloader and Go-relay fixture evidence separately.
