# OCI n8n deployment implementation plan

**Goal:** Make official n8n available at `NET_URL_0492` on the existing OCI host.

**Architecture:** Separate `/opt/n8n` Compose project with PostgreSQL, n8n and the matching external task runner. A dedicated proxy network connects n8n to the existing Caddy. Persistent volumes and protected secret files survive recreation. Existing NAS application code is untouched.

**Spec:** `prd.md`; deployment research in `research/n8n-deployment.md`.

## Steps

- [x] Capture existing container identities, Caddy configuration, resource capacity and DNS.
- [x] Create a proxied n8n A record using the existing logged-in Chrome window.
- [x] Verify official stable release and pull official ARM64 images; pin actual immutable digests.
- [x] Prepare reviewed Compose, environment template and additive Caddy configuration. Validate configurations before starting services. Keep database, broker and application ports unpublished.
- [x] Generate fresh server-only secrets once; initialize persistent storage and start the new stack. Confirm database migration/readiness and runner connectivity.
- [x] Back up existing Caddy files; add the dedicated proxy network and n8n site; validate and recreate only the proxy. Restore old files and proxy on failed application.
- [x] Check normal CA verification for origin TLS, real Cloudflare health/editor/assets, public callback origins and persistence after n8n recreation; compare all pre-existing service identities.
- [x] Open the delivered site in the existing Chrome window, leave owner setup to the user, and record actual evidence, maintenance and rollback instructions.

## Boundaries

No database/media/certificate deletion; no `down -v`, global cleanup, image upgrades of existing services, workflow integrations, owner password selection, Git commit or task archive. Real SSH connection values are confined to the ignored local record. Deployment scripts remain in ignored `.runtime/`; reviewable non-secret configuration and evidence remain in this task directory.

> `NET_` 网络端点与来源见[本地记录](../../../../local/markdown-network-endpoints.md)。
