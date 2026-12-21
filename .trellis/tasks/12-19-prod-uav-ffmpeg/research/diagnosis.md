# Production diagnosis

Source evidence: `inventory.json`, `diagnosis.json`, `preflight.json`.

- The affected NAS capability is served by the separate collection worker. Its configured `/usr/bin/ffmpeg` exists and exits zero as UID/GID1000, with1788 stdout bytes; ffprobe and fixed yt-dlp also run.
- FFmpeg exits zero in the same environment allowlist used by `toolEnvironmentForContext`. A new `--check-uav` process passes against the same deployed image and dependencies.
- The long-running worker still reports both web and UAV unavailable; its cached `s.ffmpeg` was cleared by `initWebTools` after a single version-probe failure during the latest system startup. Later capability reads never re-probe it.
- Existing startup logs show the unavailable warning but do not record the probe failure category. Timeout, resource contention or other original process failure cannot be distinguished retrospectively. Do not claim the original cause was conclusively a timeout or that FFmpeg was missing.
- The stdout budget is4096 and the actual version output is1788 bytes; output overflow is not reproduced.
- The production baseline has143 terminal worker operations, no active operations, and the expected data-volume UUID. Other containers must retain their IDs/start times.

Decision: retain strict executable discovery and all validation/network/process boundaries; add at most three FFmpeg startup version probes, cancellation-aware, with safe classified Chinese logs. Keep capabilities immutable after initialization. The production repair image inherits the exact current runtime image and replaces only the worker binary; do not upgrade Python, FFmpeg or other services incidentally.
