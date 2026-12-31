# OCI n8n HTTPS deployment

## Goal

Deploy the official n8n application on the existing OCI host reached through `ssh instabox`, with a usable HTTPS hostname under the existing Cloudflare zone.

## Requirements

- Default hostname: `NET_HOST_0054`; reuse the existing Cloudflare zone, orange-cloud proxy and Full (strict).
- Use official pinned container images and Docker Compose; choose the current verified stable n8n release.
- Persist the n8n encryption key, application data and a dedicated PostgreSQL database; keep secrets only in protected server files.
- Reuse Caddy on TCPNET_PORT_0006/NET_PORT_0010 and a Docker network; do not publish the application or database directly to the Internet.
- Preserve all existing NAS and MoviePilot services, persistent volumes, configuration and accounts.
- Reuse the existing Chrome login window. Do not create a new Chrome window.
- Confirm editor, webhook URL, health, persistence and existing hostnames; leave owner account setup to the user (explicit user choice).
- Protect the first-owner page and API using a separate bootstrap access password; store its plaintext only in the ignored local file `.trellis/local/n8n-bootstrap.txt` and its bcrypt hash only in the protected server environment. Do not protect normal login or webhooks with that bootstrap gate.

## Acceptance Criteria

- [x] Official release and deployment contracts researched and recorded.
- [x] Database and n8n containers healthy with persistent storage and restart policy.
- [x] Correct proxied DNS record and valid origin TLS certificate.
- [x] Real HTTPS entry renders n8n and passes readiness checks.
- [x] Webhook/editor origin and proxy trust match the actual two-proxy chain.
- [x] Other services remain healthy; rollback and maintenance documented.

## Scope and decisions

This is a self-hosted deployment, not an application-code feature. Use PostgreSQL18 and a single n8n3.5.6 process initially, with the matching official external task runner. Normalize Caddy's forwarded headers and trust exactly one proxy hop; client attribution records the Cloudflare peer rather than an unverified caller-supplied IP. No queue cluster, paid license, workflow import, third-party account connections or owner registration is required. Deployment and DNS writes are authorized by the user request.

## Sources

- `.trellis/spec/backend/runtime-contract.md`
- `.trellis/tasks/archive/2026-12/12-12-moviepilot-https/summary.md`
- `.runtime/deploy/oracle-admin-20261212/remote.py`
- Private connection record: `.trellis/local/instabox-connection.md` (ignored; never upload).

> `NET_` 网络端点与来源见[本地记录](../../../../local/markdown-network-endpoints.md)。
