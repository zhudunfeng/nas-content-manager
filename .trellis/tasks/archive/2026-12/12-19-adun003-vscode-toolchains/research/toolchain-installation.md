# Research: code-server ARM64 development toolchains

- Query: Install SDKMAN!, nvm, uv and voidint/g with usable Java 21, Node 24, Python 3.13 and Go defaults in the existing code-server image, keeping HOME persistent and the root filesystem read-only.
- Scope: mixed; official upstream documentation/release artifacts and the existing deployment contract. No remote operations performed by this researcher.
- Date: 2026-12-14 (client date context). Network responses and selected release metadata actually observed December 19, 2026; the Python build below is dated December 15. These are observations of returned artifacts, not claims they existed on the client-context date.

## Files found and related specs

- `deploy/vscode/compose.yaml`: UID1000 service, persistent HOME/workspace, root read-only and bounded tmpfs. Existing `HOME: /home/coder`, `create_host_path: false`, `mem_limit: 2g` and private network must remain. Implementation was already updating this file while research ran, so line numbers reflect the concurrent snapshot.
- `.trellis/spec/backend/oci-vscode-contract.md:18`: preserve the entire HOME and keep direct data-volume binds. Line19 requires derivative images for system packages and forbids privilege/socket expansion; line47 defines persistence/container-isolation verification.
- `docs/oci-vscode-deployment.md:17`: only prepare and adjust ownership for this service's directories. Line19 explains why system dependencies belong in the image; line74 covers limited editor rollback.
- `.trellis/workflow.md`: research must be persisted; preserve private transport details exclusively in ignored local records, using `ssh instabox` elsewhere.

## Findings

### Approach selection

1. **Image seed restored to final HOME (recommended):** install at the actual runtime paths under `/home/coder` during the image build, move the completed manager directories to an image-only seed outside HOME, then copy absent managed entries into the mounted HOME as UID1000. This keeps writable per-user managers and avoids bind mounts hiding the image installation. Restore to the identical final paths so absolute links and Python sysconfig fixups remain valid. Preserve existing manager directories, user shell files and defaults; stage new directories before publication and stop on incompatible partial state.
2. **Read-only managers under `/opt`:** small startup work, but nvm/g/SDKMAN operations write next to their installations and SDKMAN/g defaults are symlink changes. Making these trees read-only compromises requested normal management commands; making them new persistent mounts adds unnecessary boundaries.
3. **Download on container startup:** simple image but depends on network at every fresh bootstrap, adds minutes of outage and mutable version resolution. Avoid for this deployment.

Implementation convergence: `deploy/vscode/install-toolchains.sh` and `toolchains.env` use checked fixed SDKMAN broker ZIPs, checked Temurin/Node/Go archives in their managers' standard directories, `uv python install --default 3.13.18` from uv0.14.0's built-in metadata, and a HOME seed. `var/candidates` is fetched only during build and its observed hash is recorded in the build manifest. The implementation intentionally keeps uv/uvx immutable in `/usr/local/bin`; managed Python and subsequent user tool installs remain in persistent HOME. Developer manager self-updates therefore differ: uv itself is upgraded through the image, while its Python/tool state stays writable.

Build system prerequisites include `bash`, `curl`, CA certificates, `zip`, `unzip`, `tar`, `xz-utils`, `sed` and development compiler tooling for native language packages. Install system dependencies only in the derivative image. Runtime user directories and caches belong in the persistent HOME; `/tmp` remains bounded. Resource limits stay unchanged, so project builds should use bounded parallelism.

### Verified fixed artifacts

These are selected, explicitly observed versions, not a promise of automatic latest-version tracking. SHA256 values below came from upstream checksum files or direct downloaded SDKMAN release bytes. Every value must be independently enforced by the build; record actual final versions in deployment evidence.

| Component | Selected version / ARM64 file | SHA256 |
|---|---|---|
| SDKMAN! shell CLI | `5.24.1`, broker CLI ZIP | `4f81e288a7fa11708546253a8f551a4612b4444816360e7494831b7d370ac18c` |
| SDKMAN! native | `0.8.1`, broker Linux ARM64 ZIP | `d4cd5fbcf8b0f08e1cf241c41856ea4ea14248e64e002c0d830d74438fecc7e4` |
| nvm | `v0.40.3`, GitHub tag source archive | `5f4d6aaa04a177dc93c985e31dbc411ab6b8c6e1e21d8015dbc1372625fcd1d0` |
| uv | `0.14.0`, `uv-aarch64-unknown-linux-gnu.tar.gz` | `8c02faed8eca1fba99194a9ee56c4795ff78d894bb28559cc2898257d7a88fef` |
| g | `v1.8.0`, `g1.8.0.linux-arm64.tar.gz` | `e9da22cba66e0984a3d4c5a6504e659be8e1f199e3c4c334f5128e57a8a306b0` |
| Temurin Java | SDKMAN identifier `21.0.13.0+9-tem`, `OpenJDK21U-jdk_aarch64_linux_hotspot_21.0.13_9.tar.gz` | `e3522e707fc7dbe2a72c30746b1e7068301a0213ecd213d4491f35a14eb55578` |
| Node.js | `v24.24.0`, `node-v24.24.0-linux-arm64.tar.xz` | `1d72b6c0f94bed300f455af7a57c373b1b899cf6768c51176b336a200db5de31` |
| Python | `3.13.18`, GNU ARM64 CPython install-only stripped build `20261215` | `6ba18019c976442543df14609e3c8d32943a85dff417900cea3fc9290a61748d` |
| Go | `1.27.5`, `go1.27.5.linux-arm64.tar.gz` | `6646f0fca41f88090aef3ebbfc2b93a80b33c329f16f8a140302809eea0ebbdb` |

### SDKMAN! installation and layout

Official installation requires Bash, zip, unzip and curl. The installer accepts `ci=true&rcupdate=false`, allowing noninteractive setup without touching shell profiles. Its checked script was17474 bytes with SHA256 `48c9776546188a211316b6e8245eb27dc27e003fd2bbab5b3713995b9c4a0609` on two fetches, but that endpoint remains mutable; prefer fixed broker release ZIPs.

The CLI ZIP contains `sdkman-5.24.1/{bin,src,contrib}`; native ZIP contains `sdkman-cli-native-0.8.1-aarch64-unknown-linux-gnu/libexec/{current,default,help,home,uninstall,version}`. Copy each root's contents into `.sdkman` and retain executable permissions. Create `tmp`, `ext`, `etc`, `var`, `candidates`, and any used archive directory. Required metadata: `var/platform=linuxarm64`, `var/version=5.24.1`, `var/version_native=0.8.1`, and `var/candidates` from build-time `/2/candidates/all` (comma-separated). Broker ZIP init scripts have substituted API URLs; raw source templates contain placeholders and cannot substitute for distribution archives.

Installer CI config uses `sdkman_auto_answer=true`, `sdkman_colour_enable=false`, `sdkman_selfupdate_feature=false`, `sdkman_auto_env=false`, `sdkman_beta_channel=false`, `sdkman_checksum_enable=true`, `sdkman_native_enable=true`, `sdkman_insecure_ssl=false`. Disabling `sdkman_healthcheck_enable` is an intentional deployment refinement to avoid startup network checks. Include Chinese explanations for each config parameter. Source `.sdkman/bin/sdkman-init.sh` to define the `sdk` shell function. Java candidate data on the official ARM64 API includes exact ID `21.0.13.0+9-tem`; prefer that exact ID, not a shortened guess. A checked vendor archive can be placed under `candidates/java/<id>` and selected with `sdk default java <id>`. `JAVA_HOME` and PATH must be available to code-server itself, as well as terminals.

Sources: `https://sdkman.io/install/`; `https://get.sdkman.io?ci=true&rcupdate=false`; `https://api.sdkman.io/2/broker/download/sdkman/install/5.24.1/linuxarm64`; `https://api.sdkman.io/2/broker/download/native/install/0.8.1/linuxarm64`; `https://api.sdkman.io/2/candidates/java/linuxarm64/versions/list?current=&installed=`; `https://github.com/adoptium/temurin21-binaries/releases/download/jdk-21.0.13%2B9/OpenJDK21U-jdk_aarch64_linux_hotspot_21.0.13_9.tar.gz.sha256.txt`.

### nvm / Node

nvm is a sourced shell function. Use `NVM_DIR=$HOME/.nvm`, source `nvm.sh`, and preserve default alias selection. `NVM_SYMLINK_CURRENT=true` makes `nvm use` replace `$NVM_DIR/current` with a symlink to the selected absolute version directory; nvm `v0.40.3/nvm.sh:3912-3913` confirms this behavior. Installation under the final HOME avoids broken links after copying from the image seed. A checked Node archive can populate `.nvm/versions/node/v24.24.0`, then `nvm alias default 24.24.0` and `nvm use` establish selection. Put the selected bin path in the parent editor environment; shell functions alone are invisible to extensions.

Official Node index identifies Node24.24.0 as LTS Krypton, dated December7,2026, with ARM64 binaries. Obtain its checksum from the version-specific SHASUMS file. nvm tag archive is fixed, rather than a mutable install script.

Sources: `https://raw.githubusercontent.com/nvm-sh/nvm/v0.40.3/README.md`; `https://raw.githubusercontent.com/nvm-sh/nvm/v0.40.3/nvm.sh`; `https://github.com/nvm-sh/nvm/archive/refs/tags/v0.40.3.tar.gz`; `https://nodejs.org/dist/index.json`; `https://nodejs.org/dist/v24.24.0/SHASUMS256.txt`.

### uv / Python

Use fixed uv release binaries from the Linux GNU ARM64 archive and verify its adjacent `.sha256`. uv managed Python versions are frozen in each uv release. `uv0.14.0/crates/uv-python-managed/download-metadata.json` explicitly maps `cpython-3.13.18-linux-aarch64-gnu` to the checked artifact above; uv checks its pinned metadata when installing. Select the ordinary GIL build, not the separately listed free-threaded variant.

Set `UV_PYTHON_INSTALL_DIR` in persistent HOME; `UV_PYTHON_BIN_DIR` controls executable links. `uv python install <version>` normally creates only a versioned executable; `--default` additionally creates `python` and `python3`. Install using uv at the final HOME path, rather than manually extracting Python: python-build-standalone contains build-time sysconfig paths that uv fixes during installation. Staging then restoring to the same final path preserves these adjustments. `UV_VENV_RELOCATABLE` only addresses virtual environments and does not promise arbitrary managed-interpreter relocation. Verify venv creation and actual Python execution after copying.

Sources: `https://github.com/astral-sh/uv/releases/tag/0.14.0`; `https://github.com/astral-sh/uv/releases/download/0.14.0/uv-aarch64-unknown-linux-gnu.tar.gz.sha256`; `https://raw.githubusercontent.com/astral-sh/uv/0.14.0/docs/guides/install-python.md`; `https://raw.githubusercontent.com/astral-sh/uv/0.14.0/docs/concepts/python-versions.md`; `https://raw.githubusercontent.com/astral-sh/uv/0.14.0/crates/uv-static/src/env_vars.rs`; `https://raw.githubusercontent.com/astral-sh/uv/0.14.0/crates/uv-python-managed/download-metadata.json`; `https://raw.githubusercontent.com/astral-sh/python-build-standalone/main/docs/quirks.rst`.

### g / Go

Use the stable release binary, not master install.sh. Conventional manager path is `$HOME/.g`; `G_HOME` requires experimental mode and is unnecessary. Source an env file setting `GOROOT=$HOME/.g/go`, default `GOPATH=$HOME/go`, and PATH entries for `.g/bin`, `.g/go/bin`, `$GOPATH/bin`. Preserve any user alias instead of silently deleting it; ensure no preexisting alias blocks the requested `g` command.

Pinned source `v1.8.0/cli/cli.go:39-46` creates `.g/downloads` and `.g/versions`; `cli/install.go:158-185` unpacks to `.g/versions/<version>` and switches `.g/go` using a symlink. `g use 1.27.5` accepts the exact version. One can prepopulate checked Go into `.g/versions/1.27.5` and then run `g use 1.27.5`; no experimental G_HOME is needed. Official Go JSON supplies the ARM64 SHA above. Use official Go metadata/downloads in OCI rather than mainland mirrors unless actual network evidence requires a change.

Sources: `https://raw.githubusercontent.com/voidint/g/v1.8.0/README.md`; `https://raw.githubusercontent.com/voidint/g/v1.8.0/cli/cli.go`; `https://raw.githubusercontent.com/voidint/g/v1.8.0/cli/install.go`; `https://raw.githubusercontent.com/voidint/g/v1.8.0/cli/use.go`; `https://github.com/voidint/g/releases/download/v1.8.0/sha256sum.txt`; `https://go.dev/dl/?mode=json`; `https://go.dev/dl/go1.27.5.linux-arm64.tar.gz`.

## Caveats / Not Found

- Direct GitHub API requests returned unauthenticated rate-limit403. Official release HTML redirects, raw tagged sources and release assets remained accessible; SDKMAN native/CLI byte hashes were computed directly. Some Astral docs site requests returned403, so tagged official Markdown/source was used.
- uv0.14.0 has split the former `uv-python` crate into `uv-python-managed` and related crates; old source paths returned404. Do not confuse a missing old path with absent Python support.
- This research did not execute the managers or compile projects. Native image build, seeded startup, terminal/editor PATH, persistence, resource use and actual deployment acceptance require separate evidence.
- Every terminal init must be idempotent and offline. Append one marked source hook while preserving existing Bash/profile content; repeated startup must not reinstall, overwrite user-selected versions or multiply PATH entries.
- First boot seeds must not overwrite preexisting user directories. Future image version upgrades require a documented explicit merge policy; merely publishing a new seed does not update an already populated HOME.
- Do not expose full environment, authentication YAML, private keys, actual SSH transport values, raw Docker inspect or signed redirected download URLs in task artifacts.
