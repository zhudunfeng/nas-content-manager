# Research: NAS HTTPS aliases and origin protection

- Query: Safely serve `nas1.adun01.ccwu.cc` and `nas2.adun01.ccwu.cc` through Caddy to the existing `nas:8090` without breaking login or weakening CSRF checks.
- Scope: mixed, source inspection plus official Caddy documentation; no remote changes.
- Date: 2026-12-14 (user-provided local date).

## Findings

### Selected deployment solution

Use a separate Caddy site for each new alias. Strictly validate that site's complete supplied Origin header collection before converting an admitted alias Origin to the existing canonical origin. Leave absent Origin absent. Preserve the live main application's unique `NAS_PUBLIC_ORIGIN=https://nas.adun01.ccwu.cc`, Secure cookies, direct8090 boundary and pinned image. The deployment owner has verified live Caddy **v2.11.9** in `dns.json`; official source at that exact tag was independently inspected online for the header behavior described below.

This is the selected solution for the present deployment. It avoids rebuilding a main application from local HEAD that includes unrelated changes. It is safe only while the strict gate runs before the conditional conversion on both alias sites; unconditional Origin replacement is forbidden.

### Existing request boundary

- `internal/app/config.go:29,46` defines one optional `PublicOrigin` / `NAS_PUBLIC_ORIGIN`, validated as one complete HTTP(S) origin. Passing a comma-separated list to this variable fails startup; there is no current multi-origin configuration.
- `internal/app/request_origin.go:12` strictly rejects malformed HTTP(S) origins, credentials, appended paths/query/fragments, bad ports, and whitespace/multiple textual origins.
- `internal/app/request_origin.go:36-60` rejects any `Sec-Fetch-Site: cross-site`, repeated Origin headers and malformed values. With explicit PublicOrigin it compares the entire scheme/host/port string. Without it, it compares only `Origin.Host == r.Host`; forwarded headers never create trust. Requests entirely omitting Origin remain accepted for CLI compatibility.
- `internal/app/server.go:285-309` applies this check before routing all non-GET/HEAD/OPTIONS requests, including setup and login. Passing a GET or seeing a login form is insufficient evidence.
- `internal/app/auth.go:61-75` validates empty setup JSON before any database mutation. `POST /api/setup` with `{}` is a useful harmless admission probe: an admitted request returns400 and `用户名需为 2–40 字`; the origin rejection returns403 and `不允许跨站修改请求`. No real credentials are needed and this avoids login limiter consumption.
- `internal/app/auth.go:194` creates host-only Secure/HttpOnly/SameSite=Strict session cookies when `NAS_COOKIE_SECURE=true`. No cookie Domain is set, so the new hostnames require their own login; do not copy sessions between hosts or change cookie scope merely for aliases.

### Caddy behavior

The official reverse_proxy reference says incoming Host is passed to a plain HTTP upstream without modification; the same method and URI are forwarded by default. The automatic Host change documented for HTTPS upstreams since Caddy2.11 does not apply to this HTTP upstream. Each alias can therefore keep its public Host while proxying to `nas:8090`. Reference: https://caddyserver.com/docs/caddyfile/directives/reverse_proxy. Validate the actual adapted configuration before recreation.

### Options

| Option | Behavior and scope | Assessment |
| --- | --- | --- |
| Add Caddy aliases only, keep unique canonical origin | GET renders, browser POST from either alias returns403 | Incomplete; not acceptable as a direct alias deployment |
| Clear `NAS_PUBLIC_ORIGIN`, preserve Host | Aliases can POST; parser/cross-site/foreign-host protections remain, but `http://same-host` Origin passes even on HTTPS | Not equivalent to the existing strict boundary; do not deploy this change alone |
| Alias redirects to existing canonical HTTPS host | Browsers end on the canonical8090-backed service; unique origin and app stay unchanged | Smallest safe configuration-only solution, if hostname redirection is acceptable. Describe this behavior explicitly; it does not retain the alias URL |
| Strict per-alias validation then conditional origin conversion, app unchanged | Keeps alias URLs, full scheme/host/port validation at the gateway, and the original application/direct8090 boundary | **Selected for this deployment**; exact-tag source review and runtime duplicate-header probes are required |
| Add explicit supported origin allowlist in application config | Validates full configured HTTPS origin strings; retains malformed/repeated/cross-site/forwarded-header rejection | Possible future product feature; requires code, origin-boundary checks and a new main app image, so outside this deployment |
| Clear origin plus strict gateway Origin validation | Caddy must reject wrong scheme/host/port and malformed/duplicate headers before app; direct8090 exposure can bypass gateway | More fragile and larger deployment-boundary change than it first appears. Only acceptable after proving every relevant listener and bypass path preserves the desired contract |

### Strictly validated deployment-only origin translation

The security invariant is: for a request received by a particular alias site, either Origin is absent and remains absent, or there is exactly one full Origin equal to that site's approved HTTPS origin. Every other supplied Origin is rejected before it can be converted. Only an admitted exact alias Origin is translated to the existing canonical origin. Fetch Metadata is preserved; the app still scans all supplied Sec-Fetch-Site fields and comma-separated tokens and rejects any cross-site token. All protected routes retain actual Cookie authentication and account binding. The gate must reject sibling alias/canonical origins as well as arbitrary foreign origins; only this specific site is trusted for that request.

**Do not use the normal header matcher alone to decide a unique valid Origin.** Official Caddy v2.11.9 `modules/caddyhttp/matchers.go`, `matchHeaders`, loops through all actual header values and succeeds when any one matches. `header_regexp` likewise tests values one by one. Thus `header Origin https://alias` followed by replacement could admit `Origin: https://alias` plus `Origin: https://foreign.invalid`, hiding the extra origin from the app.

Instead, Caddy's official v2.11.9 `modules/caddyhttp/replacer.go` request-header placeholder implementation reads the entire canonical header-value slice and returns `strings.Join(vals, ",")`. A CEL equality check on `{http.request.header.Origin}` therefore checks the complete joined field, rejecting actual duplicate fields (including double-valid values or a valid value plus empty field), comma lists and malformed variants. Distinguish absent and explicitly empty Origin with a separate presence matcher; both placeholders alone evaluate to empty text. `header Origin *` matches a present empty value because the normal header matcher treats `*` as matching any actual value. Absence does not match.

Illustrative single-site candidate, requiring adaptation validation and HTTP behavior probes with the deployed pinned **Caddy v2.11.9** before acceptance:

```caddy
# 新别名站点只允许自己的完整HTTPS来源，保留缺省Origin命令行兼容。
nas1.adun01.ccwu.cc {
    # 保留站点原有压缩行为。
    encode zstd gzip
    # 显式路由顺序保证先拒绝不合法来源，再转换已验证的来源。
    route {
        # Origin存在时，整个头值集合必须精确等于当前别名；重复头会合并为带逗号文本而失败。
        @bad_alias_origin {
            header Origin *
            not expression `{http.request.header.Origin} == 'https://nas1.adun01.ccwu.cc'`
        }
        # 非当前HTTPS别名来源在网关直接拒绝，不能进入后续转换。
        respond @bad_alias_origin `{"error":"不允许跨站修改请求"}` 403
        # 只有严格唯一且完整相等的Origin才能转换，缺失头不会命中。
        @exact_alias_origin expression `{http.request.header.Origin} == 'https://nas1.adun01.ccwu.cc'`
        # 应用继续使用原唯一公网来源；本行只转换前面已验证的别名来源。
        request_header @exact_alias_origin Origin https://nas.adun01.ccwu.cc
        # 保留请求Host、Cookie、Fetch Metadata和业务鉴权，连接现有8090应用。
        reverse_proxy nas:8090
    }
}
```

Create a separate corresponding nas2 site, substituting only the exact hostname in that site. Never use a broad subdomain regex or combined dynamic host strings without equivalent proofs. Keep canonical NAS, MoviePilot, n8n and private health sites unchanged. The candidate above rejects invalid supplied Origin on every method, which is stricter than the app's mutation-only check; document this site behavior and verify relevant GET/media delivery. JSON content type can be set explicitly for the gateway rejection if acceptance tooling parses JSON; Caddy's default response type is not an application JSON guarantee.

Required production-safe probes, through the actual origin and public edge where practical: absent Origin ->400; exactly matching alias ->400; wrong scheme/port, foreign/canonical/sibling Origin, empty/null, comma and space lists, path/query/fragment/userinfo ->403; two actual Origin fields in both orders, two equal allowed fields, and allowed+empty in both orders ->403. A valid alias Origin plus `Sec-Fetch-Site: cross-site` must still yield the app403. Forwarded-header spoofing must not change admission. The original canonical and direct8090 behavior must be unchanged.

Official implementation references at the deployed version, independently fetched from the official tagged sources:

- https://github.com/caddyserver/caddy/blob/v2.11.9/modules/caddyhttp/matchers.go — any-value match semantics; `*` matches an empty supplied value.
- https://github.com/caddyserver/caddy/blob/v2.11.9/modules/caddyhttp/replacer.go — full header-value slice joined with comma.
- https://github.com/caddyserver/caddy/blob/v2.11.9/modules/caddyhttp/headers/caddyfile.go — `request_header` supports a request matcher.

These sources were read directly from the official repository; actual Caddy adaptation and HTTP tests remain mandatory because no deployment runtime was available to this research agent.

### Unknown Host and HTTP considerations

Use explicit Caddy hostname sites, not a catch-all proxy. Verify unknown Host is not routed to the NAS application through80/443. Keep HTTP-to-HTTPS behavior and test a wrong `http://` Origin over HTTPS still returns403. An HTTPS redirect alone does not make the app's empty-origin fallback scheme-aware.

Public direct8090 is a separate path. In the selected solution its application's exact canonical PublicOrigin check is unchanged, so callers cannot bypass the new alias gate by reaching8090: alias Origin is still rejected there. Do not clear PublicOrigin or change direct8090 bindings as part of this alias rollout.

Do not unconditionally rewrite browser Origin to the canonical hostname. The selected gateway converts only a strictly admitted complete alias Origin; the preceding exact validation is part of the security contract and must remain ordered ahead of conversion. Removing it or replacing it with any-value header matching would introduce a CSRF admission bypass.

### Production acceptance without credentials or data changes

For canonical plus both aliases, collect before/after `/api/status`, successful `/healthz`, HTML and referenced static assets using normal TLS verification. Send empty setup JSON and require no Set-Cookie:

1. Exact target HTTPS Origin with `Sec-Fetch-Site: same-origin` ->400 parameter error.
2. Same exact Origin without Fetch Metadata ->400; entirely omitted Origin ->400 (CLI contract).
3. `http://` same host, wrong port, foreign host, null/empty Origin, userinfo/path/query/fragment ->403.
4. Two actual Origin header fields and combined-origin text ->403; include an allowed value before and after a foreign value to catch normalization mistakes.
5. Exact allowed Origin plus cross-site Fetch Metadata ->403.
6. Foreign Origin plus forged `Forwarded`, `X-Forwarded-Host`, `X-Forwarded-Proto` ->403.
7. The alias gate rejects a canonical or sibling alias Origin; per-site equality is enforced before conversion.
8. Status response unchanged, no account/session created, protected no-cookie endpoint still401; preserve existing data and container identities outside the narrowly changed services.

`scripts/verify_origin.py:main` already covers most of these with harmless empty setup requests and proves unchanged status; it assumes one configured origin per invocation and can be executed once per target. It does not send actual duplicate Origin header fields, so add a low-level HTTP probe for that boundary if the implementation changes. A native browser empty setup fetch is separately required by the runtime contract. Do not use user credentials merely to claim deployment acceptance.

## Files Found

- `internal/app/config.go` — configuration, unique origin and strict validation.
- `internal/app/request_origin.go` — parser and same-origin decision.
- `internal/app/server.go` — global mutation middleware before handlers.
- `internal/app/auth.go` — harmless setup validation and host-only secure session cookie.
- `scripts/verify_origin.py` — existing production-safe origin acceptance harness.
- `.trellis/tasks/archive/2026-12/12-12-cloudflare-nas-https/deploy/compose.https.yaml` — historical HTTPS environment overlay; read current remote file before editing.

## Related Specs

- `.trellis/spec/backend/runtime-contract.md:25,65-86,112` — exact scheme/port matching, malformed/duplicate rejection, no forwarded-header trust, real public mutation verification.
- `.trellis/spec/backend/runtime-contract.md`, Cloudflare HTTPS scenario — effective public origin and Secure cookie, Caddy validation/recreation, persistent certificate volumes and existing sites.
- `.trellis/spec/backend/account-contract.md` — preserve users/sessions and use actual cookies only for explicitly authorized account operations.
- `.trellis/spec/backend/family-sharing-contract.md` — account binding and host cookie behavior must not be weakened.
- `docs/api.md:43` — public origin API/deployment contract.

## Caveats / Not Found

- Live Caddy v2.11.9 and the older pinned main image were reported by the deployment owner; see task `dns.json` for runtime evidence. This research independently verified official source at that tag, but did not perform remote deployment or browser probes.
- No supported explicit multi-origin configuration currently exists in the inspected code; adding one is product code work rather than a DNS-only change.
- Acceptance of direct alias write support requires the complete gateway boundary probes above; source review alone is not runtime acceptance evidence.
