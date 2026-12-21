# Research: n8n deployment on the existing OCI Compose host

- Query: Verify the current official stable release, PostgreSQL, task runners, reverse proxy, health, persistence and first-owner setup.
- Scope: mixed; external official sources and existing deployment records.
- Date: 2026-12-12 (Asia/Shanghai).

## Findings

### Verified release and container sources

- GitHub `releases/latest` resolves to `n8n@3.5.6`; the release page reports `3.5.6 (2026-12-10)` and publication `2026-12-10T08:42:07Z`. The official Docker installation documentation independently shows stable `3.5.6`, beta `3.6.1`. Use **3.5.6**, not beta, `latest`, or an old remembered 1.x/2.x version.
- Official hosting example uses `docker.n8n.io/n8nio/n8n:${N8N_VERSION}` and `n8nio/runners:${N8N_VERSION}`. Pull those exact versions and record/pin the successfully retrieved architecture-compatible image digests.
- n8n 3.0 requires Docker-based deployment; npm installation is no longer supported.

### PostgreSQL and persistence

- Official database page supports PostgreSQL **17/18** and compatibility version **16** (16 support expected to end with PostgreSQL19.1 in February2027). Run a current minor version within the chosen major. The current official `withPostgres` example uses `postgres:18`.
- If using PostgreSQL18 with the traditional `/var/lib/postgresql/data` volume destination, explicitly set `PGDATA=/var/lib/postgresql/data`. PG18 changed its default directory; do not assume the old destination alone persists it.
- Use a dedicated database and a non-superuser application role that owns its tables and can perform migrations. PostgreSQL5432 is internal only.
- Set `DB_TYPE=postgresdb`, `DB_POSTGRESDB_HOST=<private service DNS>`, `DB_POSTGRESDB_PORT=5432`, `DB_POSTGRESDB_DATABASE=n8n`, `DB_POSTGRESDB_USER=<app role>`, `DB_POSTGRESDB_PASSWORD=<secret>`, optionally explicit `DB_POSTGRESDB_SCHEMA=public`.
- Persist `/home/node/.n8n` even with PostgreSQL: it still stores encryption/configuration and filesystem binary data. Persist PostgreSQL data independently. Use `N8N_ENFORCE_SETTINGS_FILE_PERMISSIONS=true`.
- Generate a strong `N8N_ENCRYPTION_KEY`, for example 32 random bytes represented as hex, before first startup and keep it unchanged. Losing the key makes saved credentials unrecoverable; arbitrarily replacing it on an existing database prevents startup. Back up database, persistent n8n folder and encryption key together, with a separate protected key copy.

### Task runners

- Production instances should use external task runners. Internal mode is deprecated from n8n3.0 and shares the main process user and credential access.
- Main environment: `N8N_RUNNERS_MODE=external`, `N8N_RUNNERS_BROKER_LISTEN_ADDRESS=0.0.0.0`, `N8N_RUNNERS_AUTH_TOKEN=<strong shared secret>`.
- Runner environment: `N8N_RUNNERS_TASK_BROKER_URI=http://<n8n service DNS>:5679`, `N8N_RUNNERS_AUTH_TOKEN=<same secret>`.
- **Runner image version must match main n8n version (3.5.6).** `N8N_RUNNERS_ENABLED` has been deprecated since2.0, so omit it. Old examples also contain `N8N_NATIVE_PYTHON_RUNNER`; do not copy obsolete toggles into a new3.x deployment.
- Runner image does **not** support `_FILE` secret variables. Use an explicitly mapped environment value from a protected server file; do not give the runner the database password or encryption key.
- Broker5679 and runner health5680 must stay private. Launcher health is `http://127.0.0.1:5680/healthz`; broker health is `http://<n8n service DNS>:5679/healthz`.
- Official hardening options include unprivileged UID65532, read-only root filesystem with writable `/tmp`, and no unnecessary mounts or module allowlists. Validate the chosen image/runtime options instead of assuming distroless includes shell/wget.
- The current expanded Compose guide includes an optional AI Assistant sandbox, privileged Docker-in-Docker and SearXNG. **These are separate from ordinary workflow Code task runners and are not required for this user's n8n deployment.** Do not introduce the privileged sandbox onto this shared NAS host.

### Public URL and reverse proxy

Recommended main configuration for the selected release:

```dotenv
# 对外公开的完整编辑器地址。
N8N_EDITOR_BASE_URL=https://n8n.adun01.ccwu.cc/
# 对外公开的Webhook根地址；替代旧WEBHOOK_URL。
N8N_WEBHOOK_URL=https://n8n.adun01.ccwu.cc/
# 公开域名，不包含协议或路径。
N8N_HOST=n8n.adun01.ccwu.cc
# 用户访问所用协议；Caddy终止TLS并转发内部HTTP。
N8N_PROTOCOL=https
# 内部HTTP监听端口，不直接发布到公网。
N8N_PORT=5678
# 调度任务时区。
GENERIC_TIMEZONE=Asia/Shanghai
# 进程与脚本的系统时区。
TZ=Asia/Shanghai
```

- `N8N_WEBHOOK_URL` is supported since2.30.0; old `WEBHOOK_URL` is deprecated from2.35.0. Prefer the current name.
- `N8N_PROXY_HOPS` counts the **trusted forwarded chain n8n actually receives**, not merely boxes in an architecture drawing. With complete Cloudflare→Caddy forwarded chain use2; with deliberate normalization at Caddy to a single trusted hop use1. Verify actual headers and forged-header behavior.
- Last proxy must supply correct `X-Forwarded-For`, `X-Forwarded-Host`, `X-Forwarded-Proto`. Caddy sets these automatically, but **by default ignores incoming forwarded values to prevent spoofing**. Therefore simply setting hops2 without configuring Caddy's Cloudflare trust is incorrect.
- Caddy's official `reverse_proxy` documentation recommends global `servers > trusted_proxies` configured with upstream CDN CIDRs. Do not trust arbitrary caller-supplied `CF-Connecting-IP` or `X-Forwarded-For` on a directly reachable origin. Cloudflare appends to XFF, so use strict/right-to-left trust parsing or explicit validated normalization; preserve the trust boundary.
- Site-scoped Caddy syntax is `reverse_proxy <upstream> { trusted_proxies <CIDRs...> }` (no `static` keyword there; global syntax differs). This confines the trust change to n8n. Another valid explicit policy is `header_up X-Forwarded-For {remote_host}` with hops1, which trusts only Caddy and sacrifices the original client IP behind Cloudflare. Test whichever policy is selected rather than combining contradictory hop settings.
- Preserve n8n's normal authentication, secure cookie default and form sandbox. Caddy already supports WebSockets; n8n defaults `N8N_PUSH_BACKEND=websocket`.
- Expose only existing Caddy80/443; no new OCI ingress rule for5678/5432/5679/5680 is necessary.

### Health and owner setup

- Main `/healthz`:200 means process reachable, **does not prove database status**.
- Main `/healthz/readiness`:200 proves database connected and migrated, ready for traffic. Main health endpoints are enabled by default; no metrics/queue flag needed. `/metrics` is disabled by default and unnecessary here.
- `pg_isready -h localhost -U <admin> -d <database>` is the official PostgreSQL Compose health pattern; additionally query through the application role to verify permissions/schema.
- First normal browser visit shows owner signup. SMTP is optional; without SMTP, password reset emails do not work. Basic auth/JWT and `N8N_USER_MANAGEMENT_DISABLED` are removed since1.0.
- The official deployment supports environment-provisioned owner since2.17.0 via `N8N_INSTANCE_OWNER_MANAGED_BY_ENV=true`, owner email/name and a **bcrypt hash** in `N8N_INSTANCE_OWNER_PASSWORD_HASH` (plaintext is invalid). This overwrites and locks that user's details on every startup while enabled, so it is a deliberate managed-owner mode rather than a harmless one-time setup flag.
- Do not register a user using guessed personal details. Public first-owner signup is claimable until completed; use an explicit bootstrap decision before exposing an unclaimed instance. Preserve the distinction between service deployment verified and owner registration/workflow execution pending.
- Tagged3.5.6 `packages/cli/src/controllers/owner.controller.ts` confirms owner setup is an unauthenticated POST at `/owner/setup` under the REST prefix (normally `/rest/owner/setup`). Protecting only the browser GET `/setup` does not prevent first-owner takeover through the API. If a temporary bootstrap gate is selected, cover the setup API as well as the setup page; ordinary login and webhook routes can remain unaffected. A Caddy path policy must account for Express's case/trailing-slash handling if matching narrowly.

## Files found and relevant patterns

- `.trellis/tasks/archive/2026-12/12-12-oci-n8n-https/prd.md`: current task scope and acceptance.
- `.trellis/tasks/archive/2026-12/12-12-moviepilot-https/deploy/Caddyfile:1`: `admin off`, existing NAS/MoviePilot hostnames and private8081 health probe; append n8n without changing existing upstreams.
- `.trellis/tasks/archive/2026-12/12-12-cloudflare-nas-https/deploy/compose.https.yaml:12`: dedicated `nas-https` service uses existing engine network; maintain certificate volumes.
- `.trellis/spec/backend/runtime-contract.md:208`: persistent Caddy config, validate before recreate, Full(strict), unchanged application identities, normal TLS verification.
- `.trellis/spec/guides/private-connection-records-guide.md`: use `ssh instabox`; keep real SSH values and secrets out of evidence and tracked files.

## External references

1. https://github.com/n8n-io/n8n/releases/latest (resolved to https://github.com/n8n-io/n8n/releases/tag/n8n%403.5.6)
2. https://docs.n8n.io/deploy/host-n8n/install-options/install-with-docker.md (marked outdated for installation method, independently reports current stable/beta)
3. https://docs.n8n.io/deploy/host-n8n/install-options/install-using-docker-compose.md
4. https://raw.githubusercontent.com/n8n-io/n8n-hosting/main/docker-compose/withPostgres/docker-compose.yml
5. https://docs.n8n.io/deploy/host-n8n/install-options/production-requirements.md
6. https://docs.n8n.io/deploy/host-n8n/configure-n8n/choose-n8ns-database.md
7. https://docs.n8n.io/deploy/host-n8n/configure-n8n/set-up-task-runners.md
8. https://docs.n8n.io/deploy/host-n8n/configure-n8n/basic-configuration/use-environment-variables/task-runners.md
9. https://docs.n8n.io/deploy/host-n8n/configure-n8n/security/harden-task-runners.md
10. https://raw.githubusercontent.com/n8n-io/task-runner-launcher/main/docs/setup.md
11. https://docs.n8n.io/deploy/host-n8n/configure-n8n/basic-configuration/configuration-examples/configure-webhook-urls-with-reverse-proxy.md
12. https://docs.n8n.io/deploy/host-n8n/configure-n8n/basic-configuration/use-environment-variables/deployment.md
13. https://caddyserver.com/docs/caddyfile/directives/reverse_proxy (official source read from https://raw.githubusercontent.com/caddyserver/website/master/src/docs/markdown/caddyfile/directives/reverse_proxy.md)
14. https://docs.n8n.io/deploy/host-n8n/keep-n8n-running/monitor-n8n.md
15. https://docs.n8n.io/deploy/host-n8n/configure-n8n/basic-configuration/configuration-examples/set-a-custom-encryption-key.md
16. https://docs.n8n.io/deploy/host-n8n/configure-n8n/user-management.md
17. https://raw.githubusercontent.com/n8n-io/n8n/n8n%403.5.6/docker/images/runners/Dockerfile
18. https://raw.githubusercontent.com/n8n-io/n8n/n8n%403.5.6/packages/cli/src/controllers/owner.controller.ts

## Caveats / Not Found

- Research is read-only against public official documentation and local deployment records. No remote host changes, browser operations, new owner account, live webhook, resource test or image pull was performed by this researcher.
- Exact registry image digests and PostgreSQL minor version must be recorded by the deployment agent after successful pull on the target architecture.
- GitHub unauthenticated API was rate limited locally; latest release was confirmed through the GitHub release page redirect plus independent official docs rather than inventing API output.
- Local HTTPS access to caddyserver.com failed normal certificate validation; its official GitHub website source was read instead, without disabling certificate verification.
- Reverse proxy hop count depends on Caddy's selected header policy. Existing site configuration alone does not preserve Cloudflare's original client IP.
