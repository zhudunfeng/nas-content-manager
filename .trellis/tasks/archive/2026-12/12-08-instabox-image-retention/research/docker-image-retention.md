# Research: Docker local image retention by repository

- Query: Determine local Docker CLI behavior for selecting one newest image per repository while preserving deployed service images.
- Scope: mixed; project Compose and Docker CLI documentation/source, with no production calls.
- Date: 2026-12-08 (Asia/Shanghai).

## Findings

### Project context and related specs

- `deploy/compose.instabox.yaml:6,26,33` sets the exact app, engine helper, and worker tags. `compose.downloads.qbittorrent.yaml:6` and `compose.search.jackett.yaml:6` use digest-pinned images. An image can be operationally significant even when its tag does not sort highest.
- `docs/instabox-deployment.md:60,89` documents the maintenance entry point and dependence on exact image identities for rollback. An unused older local image may be the only local rollback copy.
- `.trellis/spec/backend/engine-bootstrap-contract.md:73` prohibits global prune in remote Docker tests and calls for identifying exact resources before deletion. Verify this script against a Docker mock or isolated daemon, without deleting anything in production. `.trellis/spec/backend/collection-contract.md:44` describes the combined deployment.

### Inventory and ranking

- [Docker image ls](../../../../../local/markdown-network-endpoints.md#net_url_0444) exposes `.Repository`, `.Tag`, `.Digest`, `.ID`, and `.CreatedAt` in formatted output. Use `--no-trunc` so candidate IDs can be compared to the exact IDs reported by inspect. Render with explicit tabs and no table header. Do not group all `<none>` repositories together; an untagged and undigested image has no repository to rank.
- [Docker CLI v29.8.2 formatter source](../../../../../local/markdown-network-endpoints.md#net_url_0445) converts `.CreatedAt` from the daemon's epoch seconds to a client-local timestamp, and emits one row per tag/digest combination within a repository; it can emit digest-only rows as well. Deduplicate, group by the full repository string, keep one distinct image ID per repository, and preserve its tags and digests. Compare normalized timestamps (`LC_ALL=C TZ=UTC0` for canonical `.CreatedAt` ordering, or parse to UTC); use a deterministic ID tie-break if precision is equal. If exact times matter, [docker image inspect](../../../../../local/markdown-network-endpoints.md#net_url_0446) exposes `.Created`, which can have fractional seconds; raw RFC3339Nano strings with optional fractions require normalization before lexical comparison. The creation time is the image metadata's build time, not the local pull date, and a `latest` tag is not proof of either.
- Docker CLI prints registry host/port as part of `.Repository`. Build a tag reference from `repository:tag` or a digest reference from `repository@digest`; never split the full reference at its first colon.

### Protection and removal

- [docker container ls](../../../../../local/markdown-network-endpoints.md#net_url_0447) only shows running containers by default. Enumerate all (`--all --quiet --no-trunc`), then [docker container inspect](../../../../../local/markdown-network-endpoints.md#net_url_0448) with `{{.Image}}` to record the immutable image ID, including stopped containers and containers whose original tag has been reassigned. Skip all references for a container's image ID, because Docker can remove an individual tag of a running image with multiple references even without `--force` ([classic Moby v29.8.2 implementation](../../../../../local/markdown-network-endpoints.md#net_url_0449)).
- [docker image rm](../../../../../local/markdown-network-endpoints.md#net_url_0450) removes tagged/digest references and deletes the actual image when no references or blockers remain. Use exact references and `--no-prune`, without `--force`, to avoid removing other repositories' aliases or untagged parent images. Classic Moby implicitly removes remaining same-repository digest references after the last same-repository tag is removed. Moby's [containerd v29.8.2 implementation](../../../../../local/markdown-network-endpoints.md#net_url_0451) can remove all applicable same-repository tags on direct digest removal. Plan tag deletion before any digest cleanup; handle digest-only repository/image tuples explicitly or refresh digests after removing tags. One image shared by two repositories may stay physically present after one reference is removed; shared layers may also limit space reclaimed. Registry artifacts are unaffected.
- Inspect each deletion candidate's current `.Id` and compare to the planned ID immediately before removing it; stop or skip safely on change, error, ambiguous output or a new container reference. The CLI does not provide an atomic conditional tag removal; run in a maintenance window without concurrent image pulls, builds, container creation, or retagging. If the image engine lists the same reference for ambiguous distinct platform images, fail closed or protect all of them rather than guessing.
- [docker compose config --images](../../../../../local/markdown-network-endpoints.md#net_url_0452) can enumerate this checkout's Compose image references if the operator needs to protect pinned images before containers exist. It cannot discover every inactive Compose project on a host. If providing an explicit keep option, protect the resolved image ID to avoid removing a same-image digest pin as a side effect of tag removal.

## Caveats / Not Found

- The Docker CLI does not implement a built-in per-repository keep-newest operation. Broad prune has a different retention rule and should not be used to implement this maintenance operation.
- Removing genuinely dangling images is a separate path from repository ranking. Do not infer eligibility from `--all` intermediates or the `dangling=true` filter alone: [classic Moby's listing implementation](../../../../../local/markdown-network-endpoints.md#net_url_0453) can report digest-only entries under the dangling filter. Check both `.RepoTags` and `.RepoDigests` are empty immediately before removing a full ID without `--force`; ID deletion also has a check/use window.
- BuildKit GC, volumes, containers, and registry cleanup are outside the retention operation. Existing containers or explicit pins may leave multiple image IDs in a repository. Parent-agent inventory reported Docker Engine 29.8.2; no actual deletion or space recovery on Instabox was exercised by this research.

> `NET_` 网络端点与来源见[本地记录](../../../../../local/markdown-network-endpoints.md)。
