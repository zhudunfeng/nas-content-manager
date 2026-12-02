# Research: UAV upstream video capability and integration contract

- Query: Inventory all UAV-Downloader video search/download, anonymous/session, mirror/provider/quality and URL-only capabilities; compare fixed 3.8.4 with current HEAD.
- Scope: mixed; official upstream source plus installed fixed private runtime and current NAS bridge.
- Date: 2026-12-01 (Asia/Shanghai).

## Findings

### Source identity and upgrade decision

- Official repository: https://github.com/Alos21750/UAV-Downloader . `web.run` was attempted on the repository and raw pyproject but yielded an empty tool response; official HTTPS responses were independently retrieved through the project environment.
- Current default branch `master` points to **aa3fdd5ffd46d29f36eafaa6d433cdd2559864cb**, version **3.8.7**. The repository homepage embedded `currentOid` and raw `pyproject.toml` establish these values. GitHub API was rate limited (403), so it was not used as evidence.
- Current commit archive: https://codeload.github.com/Alos21750/UAV-Downloader/tar.gz/aa3fdd5ffd46d29f36eafaa6d433cdd2559864cb ; fetched size **1,972,574 bytes**, SHA256 **a04aa3fc0ecc817bd91558e2053a09542bf01cd16b39c204fd50554aca12892d**.
- Existing project identity remains **3.8.4**, commit **d40f09457fbd38dd7dc94580637242afafaf3939**, source archive SHA256 **88934f8920f836b064212a6d997a0eedb9a8149e38d112569d8c766dae208b41**. Source reference: https://github.com/Alos21750/UAV-Downloader/tree/d40f09457fbd38dd7dc94580637242afafaf3939 . Independently fetched the official fixed archive (**1,952,930 bytes**) and confirmed this exact SHA256; all ten Python site modules plus `core/config.py` byte-match the installed source under `.runtime/tools/uav-private/runtimes/uav/Lib/site-packages/uav_downloader/`. This proves the inspected source bytes, not full native-runtime readiness (the existing manifest/bridge probe remains authoritative for that).
- License **Apache-2.0**; pyproject author **ALOS**, alos21750@users.noreply.github.com. Preserve LICENSE and original source attribution. `upstream-source/LICENSE` is the inspected current license.
- **Keep fixed 3.8.4 for this feature.** Current `core/config.py`, `sites/hanime1.py`, `sites/jabletv.py`, `sites/__init__.py`, both legacy adapter modules and CLI headless module are byte-identical to the existing installed fixed package. New auth, mirror or quality implementation is not required from 3.8.7.
- Huangguo's anonymous endpoint **already exists in 3.8.4**. Diff against current HEAD changes only `SiteHuangguo.playlist_auth_params = ('sig',)` for upstream HLS cache fingerprinting. SupJav similarly adds `('t','s')`, cache ownership/retirement changes and `_hls_source_name` assignment; its metadata/provider resolver is unchanged. MissAV additionally rejects category slugs `fc2` and `1pondo`. The new base downloader changes concern upstream segment-cache ownership and cancellation; NAS uses its own locked downloader and publication gates.
- Upgrading would change provenance checks in Python bridge, Go constants, runtime verifier, source/derived-wheel manifests, Windows bootstrap payload/recipe/current selection identity, fixed Docker build materials and release inventories. This cost brings no required search/auth/provider feature for this task.

### Featured site capability matrix (all present in 3.8.4)

| NAS site | Upstream classes | Search/browse | Video URL | Media/lines | Authentication capability |
| --- | --- | --- | --- | --- | --- |
| jable | `SiteJableTV`, `SiteJableTV_Backup`, `JableTVBrowser`, `JableTVList` | `fetch_page`; keyword URL `/search/?q=...&from=...`; categories/pagination/list extraction | `https://jable.tv/videos/<slug>/`; backup host `fs1.app` | HLS; global variant preference | Anonymous; mirror fetch can use a caller supplied valid per-host `cf_clearance` + User-Agent, then anonymous trial |
| missav | `SiteMissAV`, `MissAVBrowser` | `search`, `fetch_page`, `page_url`, category feeds | `https://missav.ai/<slug>`; official allowlist mirrors below | HLS; global variant preference | Same mirror-session override; no account/password login |
| supjav | `SiteSupJav`, `SupJavBrowser` | `search`, `search_url`, `fetch_page`, `page_url`, categories, optional language | `https://supjav.com/[zh/|ja/]<positive-id>.html` | HLS providers **EVS, FST, VAS, LUC, VOE, TV**, followed by progressive MP4 **ST**; source-specific Referer/Origin | Same mirror-session override; independent providers can themselves refuse access |
| hanime1 | `SiteHanime1`, `Hanime1Browser` | `search`, `search_url`, `fetch_page`, `page_url`, categories | `https://hanime1.me/watch?v=<positive-id>` | Progressive MP4 sources; selected by resolution | Anonymous fingerprint session; homepage primes XSRF/session cookies automatically; no site-account login |
| huangguo | `SiteHuangguo`, `HuangguoBrowser` | `search`, `search_url`, `fetch_page`, `page_url`; actual series episodes expanded with cancellation/deadline support | `https://huangguoai.com/video/<series>/` = episode 1; `/ep-<episode>/` for later episodes | Finite MPEG-TS HLS; fresh anonymous playback endpoint and exact-origin CDN headers | Explicit anonymous API; source says no account/challenge solving/private encrypted API |

The distinction between authenticated and nonauthenticated access is **valid browser session/clearance versus anonymous requests**. There is no upstream password login, membership purchase, VIP API or paywall-access implementation to port. Do not label Cookie input as an implemented account login. Huangguo public endpoint uses signed media/CDN values, but those transient values are not a user login.

### Complete legacy URL-only adapter matrix

Upstream registry `sites/__init__.py:19-40` exposes these **20** compatibility classes. They have **no search browser, category or pagination interface**. Expose their fixed URL input in NAS, clearly describe URL-only support, and do not fabricate a search API. Their source modules are byte-identical between 3.8.4 and 3.8.7.

| Suggested fixed site key | Class | Strict canonical input shape | Upstream implementation |
| --- | --- | --- | --- |
| jableorg | `SiteJableOrg` | `https://www.jable.org/<digits>.html` | `legacy/sites_91porn.py:27` |
| thisav | `SiteThisAV` | `https://www.thisav.org/<digits>.html` | same:31 |
| pigav | `SitePigAV` | `https://www.pigav.org/<digits>.html` | same:35 |
| porn5f | `SitePorn5F` | `https://www.porn5f.org/<digits>.html` | same:39 |
| tube85 | `Site85Tube` | `https://www.85tube.org/<digits>.html` | same:43 |
| porn91 | `Site91Porn` | `https://www.91porn.best/<digits>.html` | same:47 |
| pornbest | `SitePornBest` | `https://www.pornbest.org/<digits>` | same:51 |
| javdblive | `SiteJavdbLive` | `https://www.javdb.live/<digits>.html` | `legacy/sites_javdb.py:10` |
| hanimexyz | `SiteHAnimeXYZ` | `https://www.hanime.xyz/<digits>.html` | same:34 |
| porntw | `SitePornTW` | `https://www.porntw.com/<digits>.html` | same:38 |
| pornjp | `SitePornJP` | `https://www.pornjp.org/<digits>.html` | same:42 |
| pornhk | `SitePornHK` | `https://www.pornhk.org/<digits>.html` | same:46 |
| pornhoho | `SitePornHoHo` | `https://www.pornhoho.com/<digits>.html` | same:50 |
| pornnvr | `SitePornNVR` | `https://www.pornnvr.me/<digits>.html` | same:54 |
| video01 | `SiteVideo01` | `https://www.video01.org/mp4/<bounded safe path>` | same:58 |
| pornlulu | `SitePornLuLu` | `https://www.pornlulu.com/v/<bounded safe path>` | same:62 |
| mien321 | `SiteMIEN321` | `https://www.mien321.cc/index.php/vodplay/<bounded safe slug>.html` | same:68 |
| aapp11 | `SiteAApp11` | `https://www.aapp11.life/index.php/vod/play/id/<digits>/<bounded safe slug>.html` | same:91 |
| seselah | `SiteSeselah` | `https://www.seselah.com/v/<digits>/<bounded safe slug>` | same:116 |
| xjishi | `SiteXJISHI` | `https://forum.xjishi.site/detail.html?id=<digits>` | same:137 |

These are **source registration**, not proof of live site availability. `website_pattern` uses permissive historical regexes (`.+`, some nonanchored patterns). NAS must independently parse HTTPS, fixed exact hostname, safe bounded path/ID and exact expected query; reject userinfo, custom ports, fragments, controls, traversal and extra query parameters before instantiating the exact mapped class. Do not route arbitrary URLs through upstream `create_site` as the public boundary.

All inherit `M3U8Crawler` and resolve `_targetName`, `_m3u8url`, optional `_imageUrl`. None exposes account login or multiple user-selectable named providers. `SiteCCCDNXYZ` derives a `.m3u8` from page metadata/thumbnail; `SiteJavdbLive` derives HLS from packed pipe-separated values; MIEN321/AApp11 request fixed player-addon pages; Seselah decodes a percent-encoded HLS path; XJISHI posts to its fixed relatePage endpoint and derives a fixed CDN HLS path. Resolve metadata in the bridge and retain NAS finite-HLS/relay/downloader gates.

### Portable interfaces and implementation recommendations

1. **Mirror selection**: `core/config.py:15-19` has fixed host lists: Jable `jable.tv,fs1.app`; MissAV `missav.ai,missav.ws,missav123.com,missav.live`; SupJav `supjav.com`. `sites/base.py:177-271` `fetch_with_mirrors` orders original allowed host → sticky active host → remaining hosts; retries transport once; optionally waits on 429; rejects off-allowlist final hosts. For a manual strict host choice, canonicalize requests to that host and restrict the per-process mirror list to that host. For automatic mode preserve all fixed hosts. A mere reordered list is insufficient because original host is prioritized.
2. **Session credentials**: `core/config.py:807` `get_cf_override(host)`; `:818` `set_cf_override(host,cookie,ua)`; mutable `CF_OVERRIDES` dictionary stores `{cookie,ua}`. **Do not call the setter from the isolated bridge**: it persists a preference file. Set reviewed in-memory per-host entries instead. `fetch_with_mirrors` applies override cookie/UA first, then a plain trial (`sites/base.py:206-215`). A UI can support anonymous or supplied valid session values; absence/expiration remains an explicit actionable error, not automatic access rights.
3. **Credential redirect scope is critical**: current NAS `install_transport` (`internal/collectionworker/uav_bridge.py:89`) manually follows redirects while reusing kwargs. If adding Cookie/auth headers, reconstruct them for every hop from **exact initial site host**, and remove explicit `cookies` / Cookie / Authorization on any foreign host. Never transfer site cookies to embed/CDN hosts or downloaded media. The parent process must not persist secrets in public source/task JSON. Existing request/body/log redaction remains authoritative.
4. **Provider choice**: `SiteSupJav.get_url_infos` (`sites/supjav.py:401` in 3.8.4) resolves all fixed named providers independently. `_hls_sources` is `(name,url,headers)`; ST uses `_direct_url` and `_direct_referer`. Existing NAS `resolve_supjav` (`internal/collectionworker/uav_bridge.py:325`) already has offset fallback. Add stable named provider selection `auto|EVS|FST|VAS|LUC|VOE|TV|ST`; strict manual choice should not silently take another provider. Automatic mode should retain current bounded candidate fallback and cleanup rules. The provider availability list may safely expose names, never signed URLs.
5. **Resolution**: `VALID_RESOLUTION_PREFS={'highest','lowest','1080','720','480','360'}`; `sites/base.py:457` `select_variant(playlists,pref)` selects highest/lowest, or best ≤ target else lowest available. HLS unknown heights fall back to bandwidth. Hanime1 `_select_source` (`sites/hanime1.py:193`) has the same target-or-below policy for MP4; use crawler `resolution=` or set only per-process state. NAS `resolve_manifest` currently chooses bandwidth automatically, so it must honor the requested preference independently. Avoid calling persistent config setters.
6. **Huangguo**: `_playback_data` (`sites/huangguo.py:376`) posts JSON `{}` to `/api/videos/{series}/episodes/{episode}/playback`, explicitly clears session cookies, does not follow API redirects, validates matching identity, fresh main HLS and CDN metadata. This code is already in the fixed 3.8.4 package. Preserve anonymous behavior and existing CDN exact-origin header recomputation. Root = EP1; never invent missing episodes.
7. **Search result contract**: all five browser interfaces return public metadata with title/url and other optional fields; NAS should continue canonicalizing to safe site/video IDs, with actual hasNext evidence and deadline/count limits. Legacy input is a detail/preview action, not a failed search or empty results response.
8. **End-to-end selection**: bind mirror/provider/quality selection to preview snapshots, source revisions and retry identity. Re-resolve signed URLs at download time; store selectors and credential references, never media URLs. Changing a selector must invalidate UI preview/submission state. Keep cancellation, worker budgets, safe publication, whole-file remux/decode and stable submission UUID behavior.

### Existing repository patterns inspected

- `internal/collectionworker/uav_bridge.py:89` — two-stack bounded proxy transport; extend credential scoping here.
- `internal/collectionworker/uav_bridge.py:185` — five-site real search parser with actual episode expansion.
- `internal/collectionworker/uav_bridge.py:269` — finite manifest validation and current bandwidth-only variant selection.
- `internal/collectionworker/uav_bridge.py:325` — SupJav fixed provider candidate fallback.
- `internal/collectionworker/uav_bridge.py:351` — current fixed-site crawler resolution boundary.
- `internal/collectionworker/uav.go:38` / `:49` — private request and media response; CodeGraph query `UAV` locates worker/contract structures.
- `.trellis/spec/backend/uav-contract.md` — current five-site anonymous contract and fixed source identity.
- `.trellis/spec/backend/uav-windows-contract.md` — immutable private runtime/bootstrap/release identity; explains why optional dependency upgrade has broad consequences.

## External References

- Fixed source tree: https://github.com/Alos21750/UAV-Downloader/tree/d40f09457fbd38dd7dc94580637242afafaf3939/src/uav_downloader .
- Current compared tree: https://github.com/Alos21750/UAV-Downloader/tree/aa3fdd5ffd46d29f36eafaa6d433cdd2559864cb/src/uav_downloader .
- Current official README and release notes: https://github.com/Alos21750/UAV-Downloader/blob/aa3fdd5ffd46d29f36eafaa6d433cdd2559864cb/README.en.md .
- Local selected official-source snapshot: `research/upstream-source/` (17 text files; exact current commit from archive above; no code imported/executed).

## Related specs

- `.trellis/spec/backend/uav-contract.md`
- `.trellis/spec/backend/uav-windows-contract.md`
- `.trellis/spec/backend/collection-contract.md`
- `.trellis/spec/backend/family-sharing-contract.md`
- `.trellis/spec/frontend/app-contract.md`

## Caveats / Not Found

- No live-site requests, authenticated account tests or paid-access tests were performed; no credentials were provided. Parser and registry inspection is not runtime availability evidence.
- No upstream account/password authentication or premium/paid bypass exists to port. Valid per-host browser clearance is the actual implemented override.
- The upstream GUI/Watcher includes subscriptions, batch queues, optional partial export, series combination, subtitles/AI and global speed settings. They are not required for the requested per-video search/auth/line/download parity and cannot be described as integrated without separate implementation. NAS already owns queues, task retry and import.
- Legacy adapters are compatibility-only and historically permissive; surface their support level clearly and preserve refusal/error states. No claim that all 20 sites are online.
- New temporary unit-test sources are subject to AGENTS.md cleanup; reusable integration harnesses should remain.
