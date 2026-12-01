# UAV worker integration and verification

Date: 2026-12-01. Scope: worker and the fixed Python bridge; this document records executed local evidence, not live-site or NAS/Docker acceptance.

## Delivered

- `internal/collectionworker/uav.go`: private `uavOptions`/`uavUrl` forwarding for search, preview and acquisition; explicit authenticated mode requires a matching session; fixed SupJav route validates the returned provider slot and suppresses later candidate retry.
- `internal/collectionworker/tools.go`, `service.go`: canonical URL/ID admission, selection validation, immutable preview/request binding and propagation.
- `internal/collectionworker/uav_bridge.py`: exact-host saved clearance/UA, anonymous/auto/authenticated access, fixed mirror rewrites with restricted fallback, HTTPS downgrade rejection, highest/lowest/1080/720/480/360, seven fixed SupJav providers, and all20 URL-only upstream legacy classes. A fixed provider invokes only that provider's upstream resolver.
- `scripts/verify_uav_bridge.py`: reusable actual pinned-parser regression with replaced transport, strict selections and legacy admission, both HTTP stack scopes, plus the existing real locked native downloader and FFmpeg HLS regression. The quality agent added real requests `PreparedRequest`/curl jar regression for non-clearance source Cookie scope and foreign-response poisoning.
- Source/runtime/downloader pins remain unchanged: UAV3.8.4, commit `d40f09457fbd38dd7dc94580637242afafaf3939`, original source SHA256 `88934f8920f836b064212a6d997a0eedb9a8149e38d112569d8c766dae208b41`.

## Windows command-line correction

The expanded bridge exceeded Windows'32767-character process command-line limit when sent directly as `python -c <source>`; this was reproduced as `WinError206` before the correction.

`uavBridgeProgram` now derives a fixed zlib/Base64 bootstrap only from the embedded source. It reads no external script, preserves `-I -B -X utf8`, and leaves all user input on bounded stdin JSON. A24000-character hard budget reserves command-line space for the interpreter's absolute path and fixed arguments. The real-parser harness uses the same fixed bootstrap shape.

Temporary Go tests ran successfully using:

```powershell
python -B scripts/project_env.py -- go test ./internal/collectionworker -run TestUAV -v
```

- `TestUAVProgramBudget`: zlib/Base64 round-trip equaled embedded source; actual private Windows interpreter completed `Service.callUAV` probe with expected version/commit/protocol. At that checkpoint source39833bytes became a17766-byte bootstrap. Later scope fixes grew source to42671bytes and the compact program to approximately18.3KB, still below the24KB gate; the final parser run also executes an actual isolated compressed probe.
- `TestUAVFrozenSelection`: real safe multi-segment AApp11 URL canonicalized to a64-character SHA identity; requestPreview kept URL/options; changing the private selection changed request hash; historical nil options serialized byte-for-byte identically; explicit authentication without credentials and anonymous credentials failed validation.
- The newly generated `internal/collectionworker/uav_full_temporary_test.go` was deleted after execution per AGENTS.md. No temporary test source remains in the worker directory.

## Executed checks

All tool/build/test commands used `python -B scripts/project_env.py -- ...`; controlled caches and temporary files stayed under repository `.runtime/`.

```powershell
python -B scripts/project_env.py -- .tools/go/bin/gofmt.exe -w internal/collectionworker/uav.go internal/collectionworker/tools.go internal/collectionworker/service.go
python -B scripts/project_env.py -- go test ./internal/collectionworker
python -B scripts/project_env.py -- go vet ./internal/collectionworker
git diff --check -- internal/collectionworker scripts/verify_uav_bridge.py
```

All passed. A final Python AST parse of both bridge and harness also passed. `go test` without the temporary tests is a compile/package check because this directory has no retained unit test files.

Actual parser/downloader command (the isolated private interpreter requires explicitly adding the trusted scripts directory):

```powershell
python -B scripts/project_env.py -- .runtime/tools/uav-private/runtimes/uav/python.exe -B -c "import runpy,sys; sys.path.insert(0,'scripts'); sys.argv=['scripts/verify_uav_bridge.py','--ytdlp','.runtime/tools/uav-windows/yt-dlp.exe','--ffmpeg','.runtime/verify/windows-uav-local-repair/stage/tools/ffmpeg.exe']; runpy.run_path(sys.argv[0],run_name='__main__')"
```

Expanded parser checkpoint passed five anonymous searches/resolutions, five clear empty results,30 malformed/unsupported cases, both redirect stacks, all seven provider parsers,10 automatic fallback cases,16 SupJav input boundaries, ten authenticated/auto searches and ten resolutions,20 actual legacy classes and80 invalid legacy URL rejections, all six master-playlist choices at both manifest and crawler levels, and fixed provider request isolation. Earlier complete HLS run proved normal/AES128 success, missing fragment/unsupported encryption failure, positive FFmpeg decoded frames and no network FFmpeg fallback.

Final consolidated parser/HLS run executed by the independent quality agent exited0 and is recorded at `.runtime/verify/uav-real-bridge-f19c1157b5544aa0a4e810b0f5d9d369/result.json`. It includes all latest production changes:10 authentication rejection/no-downgrade cases; requests5 actual PreparedRequest observations and curl5 real jar-scope observations; source-state restoration2 and rejected foreign-response poisoning2; all20 legacy parsers; all manual providers/quality choices; and real native normal/AES128 success plus missing-fragment/DRM rejection. Positive FFmpeg decoded frames and absence of network FFmpeg fallback remain asserted. The final run's site-transport phase opens zero real public-network sockets.

## Boundaries and follow-up

- Replaced site transport is explicit fixture evidence. It executes the actual fixed upstream page, addon, unescape, embedded-provider and HLS parsers; it does not prove that any current public site is reachable or that a real saved session is valid.
- Authentication means the upstream exact-host `cf_clearance` and User-Agent workflow. Username/password login and membership/paid access are outside this upstream capability.
- All old adapters are URL-only; no keyword search has been invented. Real sites may change or disappear independently of the fixed parser.
- Main-service persistence, public secret rejection, browser lifecycle, complete durable task/import and packaged Docker/NAS acceptance are verified by the parent task's separate evidence.
- Long-term contracts: `.trellis/spec/backend/uav-contract.md` and `uav-access-contract.md`; upstream inventory and rationale: `research/upstream-capabilities.md`; local architecture: `research/local-architecture.md`.
