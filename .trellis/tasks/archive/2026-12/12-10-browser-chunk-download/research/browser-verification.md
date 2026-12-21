# Browser download verification

## Actual result

- 2026-12-10: `python -B scripts/project_env.py -- python -B scripts/verify_browser_download.py --binary .runtime/bin/nas.exe` passed **38 assertions**.
- Service and browser were isolated on a random loopback port. The verifier used the final frontend build `index-DDf_6Sfl.js`; full artifact identities are retained in `../verification/browser-final-result.json`.
- Safe assertion text: `../verification/browser-final-assertions.json`.

## Evidence and limits

- Actual Go media admission, HEAD, versioned Range and Edge fetch were exercised for a **65 MiB + 137 byte** deterministic file. Nine sequential writes, offsets, final short range, fixed 8 MiB maximum write and full byte identity were checked. Verification read the target back in 1 MiB slices.
- The browser used a real OPFS `FileSystemFileHandle` and `FileSystemWritableFileStream`. Only the system save-picker was replaced. Its replacement was called with active user activation and before HEAD. This proves application timing and actual browser file writes; it does not claim the operating-system picker UI was operated.
- A real browser native small-file download retained its Chinese filename and exact bytes.
- Explicitly controlled cases: one503/current-piece retry; unexpected200, wrong range, missing version,409, oversized body, short body, write rejection, close rejection; cancellation during backoff and pending reads; old401 after account-generation invalidation. Failed writes preserved the pre-existing target sentinel, and no protocol-invalid piece was written.
- Closing content details preserved the active task and exposed global cancellation.375/768/1024/1440 widths in dark/light themes had no horizontal page overflow; cancel controls retained44px height and keyboard focus/activation.
- No unhandled browser script error occurred. This is Windows Edge loopback evidence, not NAS throughput, Linux, Firefox/Safari, native system-picker UI or arbitrary browser compatibility acceptance.

## Initial run and correction

- Initial run passed25 assertions and then failed in the verifier's `wait_for_function` expression form. It did not establish a product defect. The wait now supplies an explicit function; the complete final run passed38 assertions without a product change for that issue.
- Original partial result and assertions remain in `../verification/browser-initial-result.json` and `../verification/browser-initial-assertions.json`.

## Generated files and cleanup handoff

- Persistent reusable verifier: `scripts/verify_browser_download.py`.
- Temporary run roots, both browser contexts and owned application processes already closed:
  - `.runtime/verify/browser-download-20261210T031038038002Z-ffd837`
  - `.runtime/verify/browser-download-20261210T031433421771Z-bb5b73`
- Both roots have been removed after preserving the evidence. They contained only this verifier's generated media, isolated database, copied frontend, sanitized application logs and native download result. See `../verification/cleanup.json` for deletion and absence checks. No existing build cache or other task directory was removed.
- Browser profiles and OPFS reside in Playwright-owned temporary contexts and were closed with the browser; no standalone profile was created by this verifier.
- No temporary unit-test source was created. The persistent verifier and compact task evidence are intentional deliverables.
