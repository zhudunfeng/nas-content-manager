# code-server Java / Node / Python / Go toolchains

## Goal

Extend the existing ADUN003 code-server deployment with SDKMAN!, nvm, uv and voidint/g, including usable default Java 21, Node.js 24, Python 3.13 and a verified stable Go toolchain. User confirmed voidint/g. Build and deploy directly on OCI with Docker Compose.

## Requirements

- Maintain a reproducible derivative of the already pinned official ARM64 code-server image.
- Include managers and default runtimes in the image; new and already persistent HOME directories must work without hiding image tools behind the HOME bind mount.
- SDKMAN!, nvm, uv and g must work in the integrated Bash terminal; executable language tools must be visible to editor extensions.
- Preserve user code, HOME, credentials, existing shell configuration, TLS/domain and all other containers.
- Keep UID1000, read-only root, current limits and mount/network boundaries. User-installed additional tool versions and caches persist on the data disk.
- Only recreate code-server. Do not restart Docker, reboot or modify Caddy/DNS.
- Record pinned versions, deployment and functional evidence without credentials or real SSH connection values. Use `ssh instabox`.

## Acceptance

- [x] Official installation references and selected versions recorded in research.
- [x] Build succeeds on native ARM64; compose validates.
- [x] Clean HOME and existing HOME expose all four managers; installer/init is repeatable and preserves user files.
- [x] Java compile/run, Node run, uv Python execution/venv and Go compile/run pass as UID1000 under the deployed filesystem restrictions.
- [x] An editor recreation retains independent HOME/workspace probes and installed user state.
- [x] Public HTTPS/login/WebSocket remain functional and other container IDs/start times are unchanged.
- [x] Documentation/spec and sanitized evidence updated; no generated unit test classes retained.

## Decision

Use an image containing a versioned seed outside `/home/coder`, copied once into manager-specific user directories by a nonprivileged bootstrap. Missing files and the completion marker publish atomically without clobbering; incomplete shell hooks and incompatible ordinary path types fail while preserving user data. This provides preinstalled defaults while preserving writable per-user version managers. The editor and Bash source the same environment; stable image PATH entries support processes without shell initialization. See `summary.md` and actual reports for acceptance.

## Out of Scope

Project repositories, IDE extensions, public development ports, language servers, extra system services and resource limit increases.

## Research References

- `research/toolchain-installation.md`

## Sources

- `deploy/vscode/compose.yaml`
- `docs/oci-vscode-deployment.md`
- `.trellis/spec/backend/oci-vscode-contract.md`
- `.trellis/tasks/archive/2026-12/12-19-adun003-vscode/summary.md`
