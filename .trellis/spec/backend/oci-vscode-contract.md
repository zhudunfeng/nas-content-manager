# OCI browser editor deployment contract

## 1. Scope / Trigger

Applies to the independent ADUN003 code-server Compose project at `/opt/vscode`, exposed through the existing Caddy at `NET_HOST_0003`. It is independent of NAS product templates, state and application rollout. Use `ssh instabox`; real transport values remain only in the ignored connection record.

## 2. Signatures

- Maintained templates: `deploy/vscode/{compose.yaml,vscode.caddy,Dockerfile,.dockerignore,toolchains.env,install-toolchains.sh,bootstrap.py,environment.sh}`; maintenance: `docs/oci-vscode-deployment.md`.
- `sudo docker compose --project-directory /opt/vscode config --quiet` validates configuration.
- `sudo docker compose --project-directory /opt/vscode up -d --no-build --pull never --wait --wait-timeout 180 code-server` updates only the editor.
- `sudo env CODE_SERVER_IMAGE=<new-content-specific-candidate-tag> docker compose --project-directory /opt/vscode build code-server` builds a separate candidate without replacing the running service or retagging the accepted image. Substitute the actual candidate tag before running; validate and record its image ID before updating `.env`.
- `CODE_SERVER_IMAGE: string` identifies the verified developer derivative using a content-specific local tag plus independently verified immutable Docker image ID; `VSCODE_DATA_ROOT: absolute path` defaults to `/mnt/data/vscode_data`. Both require Chinese configuration explanations.
- Fixed derivative base: `codercom/code-server:4.150.0@sha256:7d9dc40e24bc3629179e3faf6902b3878b2947897e1c0ffa57e4f9b4fe201ceb`, ARM64, Code1.150.0. Manager/runtime pins and checksums live in `toolchains.env`; actual derivative image acceptance is recorded in the toolchains task, not inferred from this contract.

## 3. Contracts

- Check the actual `/mnt/data` mount and UUID `d57e6611-b8e4-4ed7-afbf-cdb5e07195c5` before creating or updating service data. Reuse the installed global Docker mount/UUID guard; do not restart Docker or modify NAS identities to maintain this service.
- Direct binds map `vscode_data/home` to `/home/coder` and `vscode_data/workspace` to `/workspace`, both writable and `create_host_path: false`. Preserve the whole HOME, including extensions, settings, caches, credentials and user tools. Only adjust ownership of this service's newly prepared directories.
- Run UID/GID1000 with `/usr/local/bin/vscode-entrypoint` and Docker init; bootstrap eventually execs the explicit `/usr/bin/code-server` command, bypassing fixuid. Root is read-only, HOME/workspace writable, `/tmp` bounded512MiB and executable for compilers, capabilities dropped and no-new-privileges enabled. No Docker socket, host root or NAS data mounts. New system packages require a reviewed derivative image.
- Preinstall SDKMAN!/Java21, nvm/Node24, uv/Python3.13 and voidint/g/Go into the derivative. Since the HOME bind hides image HOME, keep a versioned seed outside HOME and merge missing entries as UID1000. Preserve existing files and symlink version selections, never traverse destination symlink directories. Reject incompatible file/directory types. Publish each new regular seed file through a same-directory temporary file, complete copy/metadata/fsync and atomic no-clobber hard link; an interrupted copy must not leave a truncated final destination that retries would skip. Publish the exact manifest-digest completion marker only after successful merge and shell configuration; reject partial markers. Repeated startup must not rewrite existing user shell contents. A completed marker does not repair user-deleted tools.
- Append a guarded, marked source block to `.bashrc`, `.profile` and an existing `.bash_profile`; retain original bytes and fail on nonregular shell paths. A begin marker without the complete managed block must stop initialization without altering the user's file or claiming completion. Source the same environment before exec so editor extensions inherit the selected tools; immutable image PATH also exposes stable language links. `sdk`/`nvm` are Bash functions, `uv`/`g` executables. Additional versions and caches stay in bound HOME. Do not force user defaults on image upgrade or claim transient shell switches update already running extensions.
- Build context must use a deny-all `.dockerignore` allowing only named build inputs. Exclude `.env`, credentials, `.ops`, HOME and workspace. Build and sandbox verification precede live container replacement; no runtime installation network dependency is allowed.
- Publish no editor host ports. Only Caddy and code-server join external `vscode_proxy`; persist this network in the live NAS HTTPS Compose file. NAS application updates through `scripts/deploy_oci.py` do not overwrite that file or Caddyfile.
- Keep `auth: password`; runtime config stores only Argon2id `hashed-password` with0600/UID1000. Plain access material stays root0600 in `/opt/vscode/secrets/access.json` and local ignored `.trellis/local/vscode-access.txt` with restricted ACL. Never export passwords, cookies, full environment or raw inspect into public evidence.
- Preserve Host and Origin; do not configure wildcard trusted origins. Caddy handles WebSocket upgrade and automatically manages HTTPS; use `Cache-Control: no-store`. Fixed code-server4.150.0 omits Secure in login/logout cookies even behind TLS forwarding. The site therefore uses `header_down Set-Cookie "^(.*)$" "$1; Secure"` within its own reverse_proxy, preserving each upstream value separately.
- Read the live complete Caddyfile before appending the site. Validate with the existing pinned Caddy image and existing n8n secret environment. With `admin off` and an atomically replaced single-file bind, recreate only `nas-https`; retain image, certificate mounts, protected n8n registration and all other site text.

## 4. Validation & Error Matrix

| Observation | Required behavior |
|---|---|
| Missing/wrong data UUID, occupied unknown directory, or symlink root | Stop before creating or replacing data |
| Unknown network or effective Compose changes outside the new proxy network | Stop before publishing |
| Compose2.35 adds external-network `ipam: {}` | Accept only the empty semantic value; reject nonempty IPAM or other unexpected fields |
| Candidate validation failure | Preserve live proxy and diagnostics |
| Post-publish assertion failure | Restore only if live files still match the exact candidate; preserve failure evidence |
| Later manual proxy changes | Merge the narrow site/network change; never blindly restore the historical full file |
| Healthy process but login/asset/WS checks fail | Incomplete deployment; health200 alone is insufficient |
| Cloudflare rewrites nonce scripts with Rocket Loader | Disable it only for this hostname, then repeat editor validation |
| Legitimate workbench JS exceeds a probe's body limit | Record the failed check; use a reviewed finite larger budget, never bypass response verification |
| HOME bind hides preinstalled tools | Initialize from versioned image seed outside HOME; do not remove the HOME bind |
| Existing user default differs from image default | Preserve user files/selections and validate their chosen configuration; do not overwrite aliases |
| Download checksum mismatch or incomplete seed copy | Stop build/start before marking complete; preserve failure evidence |
| Runtime rollback to original image | Restore Compose entrypoint and image together; shell source blocks must tolerate missing image environment script |

## 5. Good / Base / Bad Cases

Good: pinned image, real data binds, authenticated same-origin101, foreign-origin403, Secure cookies and unchanged other services. Base: independent password login with an empty persistent workspace and preinstalled language tools; repositories, extensions and additional tool versions remain user choices. Bad: expose8080 publicly, disable authentication, mount Docker socket by default, retain only a workspace while losing HOME, or claim UI rendering from health checks.

## 6. Tests Required

Validate effective Compose, architecture/version, actual mount device/inode identity and UID write access. Check normal-CA origin/public HTTPS, HTTP308 preserving query, anonymous editor302, wrong-password rejection, correct login302 and editor200, all referenced same-origin assets, no Rocket Loader rewrite, authenticated WebSocket101, anonymous401 and foreign-origin403. Verify login and logout Cookie Secure/HttpOnly and successful cookie clearing. A raw101 proves protocol upgrade, not a fully initialized development session.

Recreate only the editor after writing random probes as UID1000; confirm code/HOME bytes, configuration and extensions-directory identity survive, then remove only unchanged probes. Compare environment by key/value and mounts by destination, not array order. Check all original non-proxy container IDs/start times and configured health checks. Preserve failed attempts separately. Actual evidence is `.trellis/tasks/archive/2026-12/12-19-adun003-vscode/{provision,proxy,secure-cookie,persistence,verification,runtime}.json`.

For toolchain changes, test a clean isolated HOME using `--network none` with the deployed read-only root, UID1000 and resource limits. Compile/run Java and Go, execute Node/npm, create an offline uv Python3.13 venv with working SSL/SQLite, and resolve tool executables without an interactive shell. Verify sdk/nvm in interactive Bash, user shell edits survive repeated startup, actual existing HOME works, and a subsequent recreation preserves installed manager state. Toolchain task evidence must separately record actual image ID, source hashes, sandbox/rollout/persistence/public checks and all unchanged other containers.

## 7. Wrong vs Correct

Wrong: treat forwarded HTTPS as proof the upstream generated Secure cookies, or replace a live Caddyfile using an older task snapshot. Correct: inspect real login/logout headers, fix the narrow domain proxy response when required, validate the full current configuration with existing secrets, and compare actual runtime facts after the limited recreation. Sources: task `research/code-server.md`, deployment JSON and `summary.md`.

Wrong: install managers into Dockerfile HOME and expect them to survive a bind mount; fix an unavailable tool by granting root or deleting HOME. Correct: build verified tools into a seed outside HOME, initialize only missing files as UID1000, preserve user version choices, and prove compiler/manager behavior in the actual constrained container.

> `NET_` 网络端点与来源见[本地记录](../../local/markdown-network-endpoints.md)。
