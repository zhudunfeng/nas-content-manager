# n8n deployment configuration review

Reviewed on 2026-12-12 against `../prd.md`, `n8n-deployment.md`, the task check context and `.trellis/spec/backend/runtime-contract.md`.

## Findings (fixed)

No configuration defect requiring a deployment-file change was identified in the reviewed snapshot. The reviewer did not modify deployment files, live services or browser state because the root agent was performing live acceptance concurrently.

## Findings / acceptance follow-up

- `deploy/compose.yaml` deliberately has no launcher healthcheck for `task-runners`. Therefore Compose's `--wait` success and its textual `Healthy` progress line are not sufficient evidence that the external launcher has connected and can execute code. The root agent must record a direct launcher `/healthz` check, broker connectivity and/or a bounded real Code smoke. Without an execution smoke, state explicitly that actual Code execution remains unverified.
- `.runtime/deploy/n8n-20261212/bootstrap.secret` is a temporary plaintext transfer asset. Delete this exact file after its final use, retaining the user's `.trellis/local/n8n-bootstrap.txt`, so the PRD's single local plaintext-copy contract is true at handoff.
- Verify the bootstrap gate with anonymous empty requests at canonical, case-varied, trailing-slash and percent-encoded owner-setup paths. Protecting `/setup` alone would be insufficient; the current case-insensitive `rest/+owner` regex correctly covers the normal API route. This is a live acceptance item, not an identified bypass.

These follow-ups were sent to the root agent before completion of this review. No additional user decision is required.

## Configuration assessment

- PostgreSQL18 data path is explicitly `/var/lib/postgresql/data` and covered by a persistent named volume. The initialization script creates an independent non-superuser `n8n` role and gives it ownership of its own database, allowing migrations without superuser access.
- `/home/node/.n8n` has a persistent named volume. Database password, encryption key and runner token are freshly generated once in protected server files; the preparation script refuses to overwrite an existing deployment.
- The selected official application and runner versions match3.5.6 and are resolved to pulled ARM64 digests by the preparation step. PostgreSQL also uses its actual pulled digest.
- None of the three services publishes a host port. Only n8n joins the dedicated Caddy proxy network; PostgreSQL and task runners remain on the project backend network.
- The task runner receives only its broker token, uses UID65532, read-only root, bounded writable `/tmp`, no extra mounts, no capabilities and `no-new-privileges`. Database password and encryption key are not injected into it.
- Caddy's n8n site overwrites `X-Forwarded-For` with the socket peer and fixes forwarded host/protocol. `N8N_PROXY_HOPS=1` matches this actual forwarded chain. The documented consequence is that n8n sees the Cloudflare peer IP instead of the original client address. The existing NAS and MoviePilot sites do not acquire new proxy-trust settings.
- Bootstrap access uses a server-side bcrypt hash referenced through Caddy's environment. The signup API and page are protected while ordinary login and webhook paths remain outside the gate. No owner account or personal details are invented.
- Proxy publication compares baseline files, validates the candidate before switching, preserves existing certificate storage and existing non-proxy container identities, and restores both old proxy files on application failure.
- Configuration parameters and script functions have Chinese comments; Python function parameters and returns are typed. Secrets and real SSH connection values are absent from the reviewed deploy files.

## Verification

- Python AST syntax: **pass, 3/3** for `prepare.py`, `proxy.py`, `start.py`, executed through `python -B scripts/project_env.py -- ...`.
- YAML parsing and deployment invariants: **pass** with installed PyYAML. Checked service identities, unpublished ports, no privileged mode, persistent data destinations, one-hop proxy setting, runner identity/read-only state/secret-file boundary and dedicated proxy network name.
- POSIX shell syntax: **pass**, Git `sh.exe -n deploy/init-db.sh` through the project environment wrapper.
- POSIX script line endings: **pass**, LF shebang and no CRLF.
- Whitespace checks: **pass**, `git diff --check`.
- Go/TypeScript lint/typecheck and product tests: **not applicable / not run**, because this task changes deployment configuration and temporary operational scripts rather than application source.
- Actual remote readiness, TLS, DNS, persistence, bootstrap path cases and browser rendering: owned by the root agent's live acceptance evidence; not claimed by this static review.

## Spec sync

The task should add a concise existing-runtime-contract scenario for independent Compose services behind the shared Caddy, matching proxy-hop normalization, persistent encryption keys and first-owner API protection. Operational maintenance should preserve both n8n data volumes and its secret files; never use `down -v` or regenerate the encryption key on an existing database.
