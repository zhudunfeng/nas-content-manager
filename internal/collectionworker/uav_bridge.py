"""固定UAV搜索与解析协议。"""
from __future__ import annotations

import contextlib
import hashlib
import importlib.metadata
import json
import math
import os
import re
import sys
import time
import unicodedata
from typing import Any, Callable
from urllib.parse import parse_qs, quote, urljoin, urlsplit

VERSION = "3.8.8"  # 唯一允许的上游包版本。
COMMIT = "cf41621c10555786632c2d95eb97d7059677ce47"  # 构建时核验的源码提交。
SOURCE_SHA256 = "5ced962b77af987c859cbe671a235d24a51451c2d9448e9664faa76bb09f13bd"  # 固定源码摘要。
MAX_RESPONSE = 4 << 20  # 单次响应字节上限。
MAX_MANIFEST = 512 << 10  # 有限HLS清单字节上限。
HUANGGUO_PAGE_SIZE = 100  # 黄果逻辑页单集上限。
HUANGGUO_MAX_LISTINGS = 10  # 逻辑页重建的列表上限。
HUANGGUO_MAX_SERIES = 100  # 重建含跳过页的作品上限。
HUANGGUO_MAX_EPISODES = 5000  # 重建检查的实际单集上限。
HUANGGUO_SEARCH_SECONDS = 22  # 列表、详情与重试共享秒数。
HUANGGUO_SEARCH_DEADLINE: float | None = None  # 单请求截止时间，结束恢复。
NAS_PRIVATE_ALLOWED: bool = False  # 来源私网授权；目标仍由认证代理核验。
SLUG = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,199}\Z")  # 不含路径的编号白名单。
EMPTY_MARKERS = ("no results", "no videos found", "nothing found", "沒有找到", "没有找到", "未找到", "無搜尋結果", "没有搜索结果")  # 明确的站点空搜索文案。
HLS_TAGS = frozenset({"#EXTM3U", "#EXTINF", "#EXT-X-VERSION", "#EXT-X-TARGETDURATION", "#EXT-X-MEDIA-SEQUENCE", "#EXT-X-DISCONTINUITY-SEQUENCE", "#EXT-X-PLAYLIST-TYPE", "#EXT-X-ENDLIST", "#EXT-X-KEY", "#EXT-X-MAP", "#EXT-X-BYTERANGE", "#EXT-X-DISCONTINUITY", "#EXT-X-PROGRAM-DATE-TIME", "#EXT-X-DATERANGE", "#EXT-X-INDEPENDENT-SEGMENTS", "#EXT-X-ALLOW-CACHE", "#EXT-X-STREAM-INF"})  # 有限完整HLS标签白名单。
SITE_HOSTS: dict[str, tuple[str, ...]] = {
    "jable": ("jable.tv", "fs1.app"), "missav": ("missav.ai", "missav.ws", "missav123.com", "missav.live"),
    "hanime1": ("hanime1.me", "www.hanime1.me"), "huangguo": ("huangguoai.com", "www.huangguoai.com"), "supjav": ("supjav.com",),
    "jableorg": ("www.jable.org",), "thisav": ("www.thisav.org",), "pigav": ("www.pigav.org",), "porn5f": ("www.porn5f.org",),
    "tube85": ("www.85tube.org",), "porn91": ("www.91porn.best",), "pornbest": ("www.pornbest.org",), "javdblive": ("www.javdb.live",),
    "hanimexyz": ("www.hanime.xyz",), "porntw": ("www.porntw.com",), "pornjp": ("www.pornjp.org",), "pornhk": ("www.pornhk.org",),
    "pornhoho": ("www.pornhoho.com",), "pornnvr": ("www.pornnvr.me",), "video01": ("www.video01.org",), "pornlulu": ("www.pornlulu.com",),
    "mien321": ("www.mien321.cc",), "aapp11": ("www.aapp11.life",), "seselah": ("www.seselah.com",), "xjishi": ("forum.xjishi.site",),
}  # 固定入口精确域名。
LEGACY_CLASSES: dict[str, str] = {
    "jableorg": "SiteJableOrg", "thisav": "SiteThisAV", "pigav": "SitePigAV", "porn5f": "SitePorn5F", "tube85": "Site85Tube", "porn91": "Site91Porn", "pornbest": "SitePornBest",
    "javdblive": "SiteJavdbLive", "hanimexyz": "SiteHAnimeXYZ", "porntw": "SitePornTW", "pornjp": "SitePornJP", "pornhk": "SitePornHK", "pornhoho": "SitePornHoHo", "pornnvr": "SitePornNVR", "video01": "SiteVideo01", "pornlulu": "SitePornLuLu", "mien321": "SiteMIEN321", "aapp11": "SiteAApp11", "seselah": "SiteSeselah", "xjishi": "SiteXJISHI",
}  # 固定兼容适配器类名。
RESOLUTIONS = frozenset({"highest", "lowest", "1080", "720", "480", "360"})  # 目标画质；数值为高度上限。
ROUTES = ("EVS", "FST", "VAS", "LUC", "VOE", "TV", "ST")  # SupJav固定播放线路顺序。
ACCESS_FAILURE: str = ""  # 单请求安全认证诊断。
RUNTIME_FIELDS: dict[str, tuple[int, int, int]] = {
    "keywordCharacters": (120, 1, 2000),  # 查询字符预算。
    "searchPages": (1000, 1, 100000),  # 查询页码预算。
    "searchItems": (100, 1, 1000),  # 查询结果数量预算。
    "uavSearchSeconds": (30, 1, 86300),  # 搜索与候选线路解析最长等待秒数。
    "uavSocketSeconds": (20, 1, 3600),  # 视频网络等待秒数。
    "uavManifestBytes": (524288, 1024, 8388608),  # 原始和规范HLS字节预算。
    "uavFragments": (20000, 1, 200000),  # 有限完整HLS片段预算。
    "uavManifestDepth": (4, 1, 32),  # HLS嵌套解析层数。
    "uavOutputBytes": (1048576, 4096, 33554432),  # 桥接JSON输出字节预算。
    "hgPageSize": (100, 1, 1000),  # 黄果逻辑页真实单集数量。
    "hgListings": (10, 1, 1000),  # 重建搜索页最多列表数。
    "hgSeries": (100, 1, 10000),  # 搜索展开作品数量。
    "hgEpisodes": (5000, 1, 1000000),  # 含跳过页的实际检查集数。
    "hgSeriesEpisodes": (1000, 1, 100000),  # 单作品实际剧集预算。
    "hgSearchSeconds": (22, 1, 86200),  # 黄果展开总秒数。
    "hgRequestSeconds": (12, 1, 3600),  # 黄果元数据单请求秒数。
    "hgResponseBytes": (4194304, 1024, 67108864),  # 黄果页面和初始JSON字节预算。
    "hgPlaybackBytes": (262144, 1024, 8388608),  # 匿名播放JSON字节预算。
    "hgTransientRetries": (2, 0, 100),  # 暂时网络失败额外重试次数。
    "hgRetryAfterSeconds": (10, 0, 3600),  # 重试等待秒数上限。
}  # 固定范围由共享服务端契约同步。
RUNTIME: dict[str, int] = {key: field[0] for key, field in RUNTIME_FIELDS.items()}  # 本次隔离运行快照。


def configure_runtime(value: object) -> None:
    """重新校验并应用可信数值快照，协议和来源授权不属于配置。"""
    global RUNTIME, MAX_RESPONSE, MAX_MANIFEST, HUANGGUO_PAGE_SIZE, HUANGGUO_MAX_LISTINGS, HUANGGUO_MAX_SERIES, HUANGGUO_MAX_EPISODES, HUANGGUO_SEARCH_SECONDS
    if not isinstance(value, dict) or set(value) - set(RUNTIME_FIELDS) or any(type(item) is not int for item in value.values()):
        raise ValueError("请求格式无效")
    selected: dict[str, int] = {}
    for key, (default, minimum, maximum) in RUNTIME_FIELDS.items():
        item: Any = value.get(key, default)
        if type(item) is not int or not minimum <= item <= maximum:
            raise ValueError("请求格式无效")
        selected[key] = item
    RUNTIME = selected
    MAX_RESPONSE, MAX_MANIFEST = selected["hgResponseBytes"], selected["uavManifestBytes"]
    HUANGGUO_PAGE_SIZE, HUANGGUO_MAX_LISTINGS = selected["hgPageSize"], selected["hgListings"]
    HUANGGUO_MAX_SERIES, HUANGGUO_MAX_EPISODES = selected["hgSeries"], selected["hgEpisodes"]
    HUANGGUO_SEARCH_SECONDS = selected["hgSearchSeconds"]


def access_options(input_data: dict[str, Any]) -> dict[str, Any]:
    """核验私有选项与精确域名会话。"""
    raw_options = input_data.get("uavOptions")
    options = {} if raw_options is None else raw_options
    site = str(input_data.get("site", ""))
    if not isinstance(options, dict) or set(options) - {"accessMode", "mirror", "route", "resolution", "auth"}:
        raise ValueError("视频访问选项无效")
    if any(not isinstance(options[key], str) for key in ("accessMode", "mirror", "route", "resolution") if key in options):
        raise ValueError("视频访问选项字段类型无效")
    mode = options.get("accessMode") or "anonymous"
    mirror = options.get("mirror") or ""
    route = options.get("route") or "auto"
    resolution = options.get("resolution") or "highest"
    if mode not in {"anonymous", "authenticated", "auto"} or mirror and mirror not in SITE_HOSTS.get(site, ()) or route not in ("auto", *ROUTES) or route != "auto" and site != "supjav" or resolution not in RESOLUTIONS:
        raise ValueError("视频访问模式、镜像、线路或画质无效")
    raw_auth = options.get("auth")
    auth = [] if raw_auth is None else raw_auth
    if not isinstance(auth, list) or len(auth) > len(SITE_HOSTS.get(site, ())):
        raise ValueError("视频会话配置超过允许范围")
    entries: dict[str, dict[str, str]] = {}
    for entry in auth:
        if not isinstance(entry, dict) or set(entry) != {"host", "cookie", "userAgent"}:
            raise ValueError("视频会话字段无效")
        host, cookie, ua = entry["host"], entry["cookie"], entry["userAgent"]
        if not all(isinstance(value, str) for value in (host, cookie, ua)) or host not in SITE_HOSTS.get(site, ()) or host in entries or not re.fullmatch(r"cf_clearance=[A-Za-z0-9._~+/%=-]{1,2048}", cookie) or not 1 <= len(ua) <= 512 or any(ord(char) < 32 or ord(char) > 126 for char in ua):
            raise ValueError("视频会话域名或内容无效")
        value = cookie.removeprefix("cf_clearance=")
        if mirror and host != mirror:
            raise ValueError("视频会话与当前镜像不匹配")
        entries[host] = {"cookie": value, "ua": ua}
    if mode == "anonymous" and entries:
        raise ValueError("匿名模式不能携带保存的会话")
    if mode == "authenticated" and (not entries or mirror and mirror not in entries):
        raise ValueError("当前站点或镜像尚未配置有效会话")
    return {"accessMode": mode, "mirror": mirror, "route": route, "resolution": resolution, "auth": entries}


def legacy_url(site: str, raw_url: str, video_id: str) -> str:
    """核验固定兼容入口与地址摘要。"""
    parsed = urlsplit(http_url(raw_url))
    if site not in LEGACY_CLASSES or parsed.scheme != "https" or parsed.netloc not in SITE_HOSTS[site] or len(raw_url) > 2048 or any(ord(char) < 33 or ord(char) > 126 for char in raw_url) or "%" in raw_url or "\\" in raw_url or "//" in parsed.path or any(part in {".", ".."} for part in parsed.path.split("/")) or raw_url.endswith("?"):
        raise ValueError("视频兼容站点链接不受支持")
    pattern = r"/[0-9]+\.html"
    if site == "pornbest":
        pattern = r"/[0-9]+"
    elif site in {"video01", "pornlulu"}:
        pattern = (r"/mp4/" if site == "video01" else r"/v/") + r"[A-Za-z0-9_-][A-Za-z0-9._/-]{0,399}"
    elif site == "mien321":
        pattern = r"/index\.php/vodplay/[A-Za-z0-9_-][A-Za-z0-9_/-]{0,399}\.html"
    elif site == "aapp11":
        pattern = r"/index\.php/vod/play/id/[0-9]+/[A-Za-z0-9_-][A-Za-z0-9_/-]{0,399}\.html"
    elif site == "seselah":
        pattern = r"/v/[0-9]+/[A-Za-z0-9_-][A-Za-z0-9._/-]{0,399}"
    elif site == "xjishi":
        pattern = r"/detail\.html"
    if not re.fullmatch(pattern, parsed.path) or (not re.fullmatch(r"id=[0-9]{1,18}", parsed.query) if site == "xjishi" else bool(parsed.query)) or hashlib.sha256(raw_url.encode()).hexdigest() != video_id:
        raise ValueError("视频兼容站点编号或路径无效")
    return raw_url


def clean_text(value: Any, limit: int = 300) -> str:
    """清理公开文本的URL与控制字符。"""
    text = str(value or "")
    text = " ".join("".join(ch for ch in text if not unicodedata.category(ch).startswith("C")).split())[:limit]
    return "视频媒体" if "://" in text else text


def valid_id(site: str, value: str) -> bool:
    """核验站点规范编号。"""
    if site in LEGACY_CLASSES:
        return re.fullmatch(r"[0-9a-f]{64}", value) is not None
    if site in {"hanime1", "supjav"}:
        return re.fullmatch(r"[1-9][0-9]{0,11}", value) is not None
    if site == "huangguo":
        match = re.fullmatch(r"huangguo-([1-9][0-9]{0,18})-ep-([1-9][0-9]{0,9})", value)
        return bool(match and int(match[1]) <= 9223372036854775807 and int(match[2]) <= 2147483647)
    if not SLUG.fullmatch(value):
        return False
    if site == "jable":
        return value == value.lower()
    return site == "missav" and value.lower() not in {"fc2", "1pondo"} and re.search(r"[0-9]", value) is not None and re.fullmatch(r"dm[0-9]+", value, re.I) is None


def http_url(value: str) -> str:
    """核验媒体地址语法；实际目标由父代理核验。"""
    parsed = urlsplit(value)
    if len(value) > 8192 or any(ch in value for ch in "\r\n\x00") or parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username is not None or parsed.password is not None or parsed.fragment or parsed.port == 0 or parsed.port not in {None, 80, 443} and not NAS_PRIVATE_ALLOWED:
        raise ValueError("媒体地址不允许")
    return value


def configure_network(allow_private: bool, huangguo: Any) -> None:
    """协调黄果前置检查与私网授权。"""
    global NAS_PRIVATE_ALLOWED
    NAS_PRIVATE_ALLOWED = allow_private
    # 恢复原检查器，避免授权残留。
    original: dict[str, Any] = huangguo.__dict__.setdefault("_nas_network", {name: getattr(huangguo, name) for name in ("_parts", "_public_https_url", "_verify_public_destination")})
    huangguo.__dict__.update(original)
    if not allow_private:
        return

    def https_parts(value: str) -> Any:
        """校验HTTPS媒体语法。"""
        if not isinstance(value, str) or re.search(r"[\s\\\x00-\x1f\x7f]", value):
            return None
        try:
            parsed = urlsplit(http_url(value))
            return parsed if parsed.scheme == "https" else None
        except ValueError:
            return None

    def permitted_https(value: str) -> bool:
        """只检查语法，目标交由代理。"""
        return https_parts(value) is not None

    def verify_destination(value: str) -> None:
        """保持HTTPS限制。"""
        if not permitted_https(value):
            raise ValueError("Huangguo requires a public HTTPS destination")

    huangguo._parts = https_parts
    huangguo._public_https_url = permitted_https
    huangguo._verify_public_destination = verify_destination


def canonical_url(site: str, video_id: str) -> str:
    """从固定站点与编号生成入口。"""
    if not valid_id(site, video_id):
        raise ValueError("视频编号无效")
    if site == "huangguo":
        match = re.fullmatch(r"huangguo-([0-9]+)-ep-([0-9]+)", video_id)
        return f"https://huangguoai.com/video/{match[1]}/" + (f"ep-{match[2]}/" if match[2] != "1" else "")
    return {"jable": f"https://jable.tv/videos/{video_id}/", "missav": f"https://missav.ai/{video_id}", "hanime1": f"https://hanime1.me/watch?v={video_id}", "supjav": f"https://supjav.com/{video_id}.html"}[site]


def item_id(site: str, value: str) -> str:
    """核验搜索链接并提取规范编号。"""
    parsed = urlsplit(value)
    hosts = {"jable": {"jable.tv", "fs1.app"}, "missav": {"missav.ai", "missav.ws", "missav.live", "missav123.com"}, "hanime1": {"hanime1.me", "www.hanime1.me"}, "huangguo": {"huangguoai.com", "www.huangguoai.com"}, "supjav": {"supjav.com"}}
    if parsed.scheme != "https" or parsed.hostname not in hosts[site] or parsed.username or parsed.password or parsed.port not in {None, 443} or parsed.fragment:
        raise ValueError("搜索链接来源异常")
    if site == "supjav":
        match = re.fullmatch(r"/(?:(?:zh|ja)/)?([1-9][0-9]{0,11})\.html", parsed.path)
        video_id = match[1] if match and not parsed.query else ""
    elif site == "huangguo":
        from uav_downloader.core.video_identity import huangguo_video_code
        video_id = huangguo_video_code(value)
    elif site == "hanime1":
        query = parse_qs(parsed.query)
        video_id = query.get("v", [""])[0] if parsed.path == "/watch" and len(query.get("v", [])) == 1 else ""
    else:
        video_id = parsed.path.rstrip("/").rsplit("/", 1)[-1]
        if site == "jable" and parsed.path != f"/videos/{video_id}/":
            raise ValueError("搜索视频路径异常")
    if not valid_id(site, video_id):
        raise ValueError("搜索视频编号异常")
    return video_id


def huangguo_request_timeout() -> float:
    """黄果搜索传输服从剩余时限。"""
    if HUANGGUO_SEARCH_DEADLINE is None:
        return float(RUNTIME["hgRequestSeconds"])
    remaining: float = HUANGGUO_SEARCH_DEADLINE - time.monotonic()
    if remaining <= 0:
        raise TimeoutError("黄果搜索展开超时")
    return min(float(RUNTIME["hgRequestSeconds"]), remaining)


def configure_huangguo(module: Any) -> None:
    """仅替换锁定包中的预算执行函数，保留原身份、授权、控制及解析规则。"""
    import requests
    from bs4 import BeautifulSoup

    module._MAX_SERIES_PER_PAGE = RUNTIME["hgSeries"]
    module._MAX_EPISODES_PER_SERIES = RUNTIME["hgSeriesEpisodes"]
    module._MAX_EPISODES_PER_PAGE = RUNTIME["hgEpisodes"]
    module._MAX_PAGE_EXPANSION_SECONDS = RUNTIME["hgSearchSeconds"]

    def get(url: str, *, header_factory: Any = None, timeout: float = 20, page: bool = False, stream: bool = False) -> Any:
        """逐跳保留固定来源验证，并按可信策略限制暂时失败重试。"""
        session: Any = module._session("page" if page else "media")
        attempt: int = 0
        for _ in range(6):
            module._check_control()
            if page and not (module.canonical_url(url) or module.HuangguoBrowser.is_listing_url(url)):
                raise ValueError("Unsupported Huangguo page redirect")
            module._verify_public_destination(url)
            headers: dict[str, str] = dict(module.config.headers)
            if header_factory:
                headers.update(header_factory(url))
            while True:
                module._check_control()
                control: Any = getattr(module._local, "control", None)
                request_timeout: float = float(RUNTIME["hgRequestSeconds"] if page else RUNTIME["uavSocketSeconds"])
                if control and control["deadline"] is not None:
                    request_timeout = max(0.01, min(request_timeout, control["deadline"] - time.monotonic()))
                try:
                    response: Any = session.get(url, headers=headers, timeout=request_timeout, allow_redirects=False,
                                                stream=page or stream, _nas_response_kind="page" if page else "media", **module._proxy_kwargs())
                except (requests.Timeout, requests.ConnectionError) as error:
                    module._check_control()
                    if isinstance(error, requests.exceptions.SSLError):
                        raise RuntimeError("Huangguo TLS verification failed") from None
                    if not page or attempt >= RUNTIME["hgTransientRetries"]:
                        raise module.HuangguoTransientError() from None
                    module._wait_controlled(min(1 + attempt, RUNTIME["hgRetryAfterSeconds"]))
                    attempt += 1
                    continue
                except requests.RequestException:
                    module._check_control()
                    raise RuntimeError("Huangguo public request failed") from None
                module._check_control_after_response(response)
                if "challenge" in str(response.headers.get("cf-mitigated", "")).lower():
                    response.close()
                    raise module.MirrorsBlockedError("Huangguo requires manual public-site verification")
                if response.status_code not in (408, 425, 429, 500, 502, 503, 504):
                    break
                status: int = response.status_code
                delay: Any = module._retry_after(response.headers.get("Retry-After"))
                response.close()
                if not page or attempt >= RUNTIME["hgTransientRetries"] or delay is not None and delay > RUNTIME["hgRetryAfterSeconds"]:
                    raise module.HuangguoTransientError(status, delay)
                module._wait_controlled(delay if delay is not None else min(1 + attempt, RUNTIME["hgRetryAfterSeconds"]))
                attempt += 1
            if response.status_code in (301, 302, 303, 307, 308):
                location: str = response.headers.get("Location", "")
                response.close()
                if not location:
                    raise ValueError("Huangguo returned an invalid redirect")
                url = urljoin(url, location)
                continue
            if response.status_code == 403:
                response.close()
                raise RuntimeError("Huangguo public access was refused (HTTP 403)")
            return response
        raise ValueError("Huangguo redirect limit exceeded")

    def page_soup(url: str) -> Any:
        """有界读取页面并保留固定挑战页识别。"""
        response: Any = module._get(url, page=True)
        try:
            if response.status_code != 200:
                raise ValueError(f"Huangguo page unavailable (HTTP {response.status_code})")
            chunks: list[bytes] = []
            size: int = 0
            for chunk in response.iter_content(65536):
                module._check_control()
                size += len(chunk)
                if size > RUNTIME["hgResponseBytes"]:
                    raise ValueError("Huangguo page exceeds metadata limit")
                chunks.append(chunk)
            soup: Any = BeautifulSoup(b"".join(chunks), "html.parser")
            title: str = soup.title.get_text(" ", strip=True).lower() if soup.title else ""
            if "just a moment" in title or soup.select_one("#challenge-form"):
                raise module.MirrorsBlockedError("Huangguo requires manual public-site verification")
            return soup
        except requests.RequestException:
            module._check_control()
            raise module.HuangguoTransientError() from None
        finally:
            response.close()

    def initial_data(soup: Any, url: str) -> dict[str, Any]:
        """按页面预算解析初始JSON，严格绑定作品和集号。"""
        script: Any = soup.select_one('script#videoInitialData[type="application/json"]')
        try:
            payload: str = (script.string or script.get_text()) if script else ""
            if len(payload.encode("utf-8")) > RUNTIME["hgResponseBytes"]:
                raise ValueError("payload too large")
            data: Any = json.loads(payload)
            series_id, episode = module._video_parts(url)
            if not isinstance(data, dict) or str(data.get("id")) != series_id or str(data.get("ep")) != str(episode):
                raise ValueError("episode mismatch")
            return data
        except (ValueError, TypeError, AttributeError):
            raise ValueError("Huangguo public episode metadata is invalid") from None

    def playback_data(url: str) -> dict[str, Any]:
        """解析新鲜匿名播放元数据，保留禁止跳转与全部身份校验。"""
        parts: Any = module._video_parts(url)
        if not parts:
            raise ValueError("Unsupported Huangguo episode URL")
        series_id, episode = parts
        if len(series_id) > 19 or int(series_id) > 9223372036854775807 or episode > 2147483647:
            raise ValueError("Huangguo episode identity is out of range")
        endpoint: str = f"{module.HUANGGUO_ROOT}/api/videos/{series_id}/episodes/{episode}/playback"
        session: Any = module._session("playback")
        session.cookies.clear()
        response: Any = None
        try:
            with module._operation(deadline=time.monotonic() + RUNTIME["hgRequestSeconds"]):
                module._verify_public_destination(endpoint)
                module._check_control()
                remaining: float = module._local.control["deadline"] - time.monotonic()
                response = session.post(endpoint, json={}, timeout=max(0.01, min(RUNTIME["hgRequestSeconds"], remaining)),
                                        stream=True, allow_redirects=False, _nas_response_kind="playback",
                                        headers={"User-Agent": module.config.headers["User-Agent"], "Referer": url, "Origin": module.HUANGGUO_ROOT},
                                        **module._proxy_kwargs())
                module._check_control()
                if "challenge" in str(response.headers.get("cf-mitigated", "")).lower():
                    raise module.MirrorsBlockedError("Huangguo requires manual public-site verification")
                status: int = response.status_code
                if status in (401, 403):
                    raise RuntimeError("Huangguo anonymous playback access was refused")
                if status in (408, 425, 429, 500, 502, 503, 504):
                    raise module.HuangguoTransientError(status, module._retry_after(response.headers.get("Retry-After")))
                if status != 200:
                    raise ValueError(f"Huangguo playback metadata unavailable (HTTP {status})")
                chunks: list[bytes] = []
                size: int = 0
                for chunk in response.iter_content(16384):
                    module._check_control()
                    size += len(chunk)
                    if size > RUNTIME["hgPlaybackBytes"]:
                        raise ValueError("Huangguo playback metadata exceeds size limit")
                    chunks.append(chunk)
                try:
                    wrapper: Any = json.loads(b"".join(chunks))
                except (ValueError, UnicodeError):
                    raise ValueError("Huangguo playback metadata is not valid JSON") from None
                if not isinstance(wrapper, dict) or not (wrapper.get("status") == 1 or wrapper.get("code") == 200):
                    raise ValueError("Huangguo anonymous playback metadata was refused")
                data: Any = wrapper.get("data")
                if (not isinstance(data, dict) or str(data.get("id")) != series_id or str(data.get("ep")) != str(episode)
                        or data.get("manifest_method") != "GET" or not isinstance(data.get("streams"), dict) or not isinstance(data.get("cdn"), dict)):
                    raise ValueError("Huangguo playback metadata identity or format is invalid")
                return data
        except requests.exceptions.SSLError:
            raise RuntimeError("Huangguo TLS verification failed") from None
        except (requests.Timeout, requests.ConnectionError):
            raise module.HuangguoTransientError() from None
        except requests.RequestException:
            raise RuntimeError("Huangguo playback metadata request failed") from None
        finally:
            if response is not None:
                response.close()
            session.cookies.clear()

    module._get, module._page_soup = get, page_soup
    module._initial_data, module._playback_data = initial_data, playback_data


def install_transport(proxy: str, config: Any, options: dict[str, Any] | None = None, site: str = "") -> list[Any]:
    """强制代理、响应预算与逐跳精确域名会话。"""
    import requests
    from curl_cffi import requests as curl_requests

    parsed = urlsplit(proxy)
    if parsed.scheme != "http" or parsed.hostname != "127.0.0.1" or not parsed.port or parsed.username != "worker" or not parsed.password or parsed.path not in {"", "/"} or parsed.query or parsed.fragment:
        raise ValueError("缺少受控公网代理")
    proxies = {"http": proxy, "https": proxy, "all": proxy}
    responses: list[Any] = []

    def proxy_kwargs() -> dict[str, dict[str, str]]:
        """覆盖上游直连配置。"""
        return {"proxies": dict(proxies)}

    config.proxy_request_kwargs = proxy_kwargs
    config.RATE_LIMIT_WAITS = {}
    options = options or {"accessMode": "anonymous", "mirror": "", "auth": {}}
    mode = options["accessMode"]
    entries = options["auth"]
    mirror = options["mirror"]

    def request_timeout(previous: Any) -> float:
        """应用单请求策略，并保留黄果操作域已有的更短截止时间。"""
        if site == "huangguo":
            limit: float = float(max(RUNTIME["hgRequestSeconds"], RUNTIME["uavSocketSeconds"]))
            if type(previous) in {int, float} and previous > 0:
                limit = min(limit, previous)
        else:
            limit = float(RUNTIME["hgRequestSeconds"] if site == "" else RUNTIME["uavSocketSeconds"])
        if HUANGGUO_SEARCH_DEADLINE is not None:
            limit = min(limit, huangguo_request_timeout())
        return limit
    # 只修改进程内配置。
    config.CF_OVERRIDES = dict(entries) if mode != "anonymous" else {}
    if site in config.MIRRORS:
        candidates = [mirror] if mirror else list(SITE_HOSTS[site])
        if mode == "authenticated" or mode == "auto" and entries:
            candidates = [host for host in candidates if host in entries]
        config.MIRRORS[site] = candidates
    original_request = requests.sessions.Session.request

    def scoped_request(session: Any, url: str, original: dict[str, Any]) -> dict[str, Any]:
        """按精确域名重建会话头。"""
        result = dict(original)
        saved_agents = {entry["ua"] for entry in entries.values()}
        headers = {key: value for key, value in dict(result.get("headers") or {}).items() if str(key).lower() not in {"cookie", "authorization", "proxy-authorization"} and not (str(key).lower() == "user-agent" and value in saved_agents)}
        for key in list(session.headers):
            if str(key).lower() in {"cookie", "authorization", "proxy-authorization"} or str(key).lower() == "user-agent" and session.headers[key] in saved_agents:
                del session.headers[key]
        # 不继承显式认证值。
        result.pop("cookies", None)
        jar = session.cookies
        if isinstance(jar, requests.cookies.RequestsCookieJar):
            for cookie in list(jar):
                if cookie.name == "cf_clearance":
                    jar.clear(cookie.domain, cookie.path, cookie.name)
        elif hasattr(jar, "delete"):
            jar.delete("cf_clearance")
        parsed_url = urlsplit(url)
        host = parsed_url.hostname or ""
        # 黄果播放接口始终匿名。
        anonymous_api = site == "huangguo" and parsed_url.path.startswith("/api/videos/")
        entry = entries.get(host) if mode != "anonymous" and not anonymous_api and parsed_url.scheme == "https" else None
        if entry:
            # 由请求库合并临时会话与同站引导 Cookie，避免手写头覆盖或重复发送。
            result["cookies"] = {"cf_clearance": entry["cookie"]}
            headers["User-Agent"] = entry["ua"]
        result["headers"] = headers
        return result

    def selected_url(url: str, redirect: bool = False) -> str:
        """限制所选镜像与认证入口。"""
        parsed_url = urlsplit(http_url(url))
        if parsed_url.hostname in SITE_HOSTS.get(site, ()) and (parsed_url.scheme != "https" or parsed_url.port not in {None, 443}):
            raise ValueError("视频站点入口不允许降级协议或切换端口")
        if mirror and parsed_url.hostname in SITE_HOSTS.get(site, ()):
            if redirect and parsed_url.hostname != mirror:
                raise ValueError("指定镜像跳转到其他入口，未切换线路")
            return parsed_url._replace(netloc=mirror).geturl()
        if mode != "anonymous" and entries and parsed_url.hostname in SITE_HOSTS.get(site, ()) and parsed_url.hostname not in entries:
            if redirect:
                raise ValueError("站点跳转到没有会话的入口，未改用匿名访问")
            return parsed_url._replace(netloc=next(iter(entries))).geturl()
        return url

    def check_access(sent: dict[str, Any], response: Any) -> None:
        """仅在本跳确实发送了保存的会话时记录会话拒绝。"""
        global ACCESS_FAILURE
        if sent.get("cookies"):
            content = bytes(response.content[:3000]).lower()
            if int(response.status_code) in {401, 403} or "challenge" in str(response.headers.get("cf-mitigated", "")).lower() or b"cf_chl_" in content or b"cf-browser-verification" in content or b"just a moment" in content:
                ACCESS_FAILURE = "黄果站点会话已失效或被拒绝（HG-S031），请更新当前域名的会话后重试" if site == "huangguo" else "保存的视频会话已失效或被站点拒绝，请更新当前域名的会话后重试"
                raise ValueError(ACCESS_FAILURE)

    def next_redirect(response: Any) -> str:
        """核验逐跳重定向地址。"""
        if int(response.status_code) in {301, 302, 303, 307, 308} and response.headers.get("Location"):
            return http_url(urljoin(str(response.url), str(response.headers["Location"])))
        return ""

    def scoped_cookie_jar(session: Any, url: str) -> Callable[[], None]:
        """外域请求临时隔离源站Cookie。"""
        parsed_url = urlsplit(url)
        blocked = parsed_url.hostname not in SITE_HOSTS.get(site, ()) or site == "huangguo" and parsed_url.path.startswith("/api/videos/")
        jar = getattr(session.cookies, "jar", session.cookies)

        def source_cookie(cookie: Any) -> bool:
            """识别覆盖源站的域Cookie。"""
            domain = str(cookie.domain or "").lower().lstrip(".")
            return not domain or any(host == domain or host.endswith("." + domain) for host in SITE_HOSTS.get(site, ()))

        saved = [cookie for cookie in jar if blocked and cookie.name != "cf_clearance" and source_cookie(cookie)]
        for cookie in saved:
            jar.clear(cookie.domain, cookie.path, cookie.name)

        def restore() -> None:
            """清除外域污染并恢复源站会话。"""
            if blocked:
                for cookie in list(jar):
                    if source_cookie(cookie):
                        jar.clear(cookie.domain, cookie.path, cookie.name)
                for cookie in saved:
                    jar.set_cookie(cookie)

        return restore

    def request(session: Any, method: str, url: str, **kwargs: Any) -> Any:
        """有界读取requests响应。"""
        session.trust_env = False
        response_kind: Any = kwargs.pop("_nas_response_kind", "")
        byte_limit: int = {"page": MAX_RESPONSE, "playback": RUNTIME["hgPlaybackBytes"], "media": MAX_MANIFEST}.get(response_kind, max(MAX_MANIFEST, MAX_RESPONSE, RUNTIME["hgPlaybackBytes"]))
        follow_redirects = kwargs.pop("allow_redirects", True)
        kwargs.update(proxies=dict(proxies), stream=True, allow_redirects=False)
        url = selected_url(str(url))
        for _ in range(6):
            # 保留黄果剩余时限。
            kwargs["timeout"] = request_timeout(kwargs.get("timeout"))
            restore_cookies = scoped_cookie_jar(session, str(url))
            try:
                sent = scoped_request(session, str(url), kwargs)
                response = original_request(session, method, http_url(str(url)), **sent)
            finally:
                restore_cookies()
            try:
                content = bytearray()
                for chunk in response.iter_content(65536):
                    huangguo_request_timeout()
                    content.extend(chunk)
                    if len(content) > byte_limit:
                        raise ValueError("Huangguo playback metadata exceeds size limit" if response_kind == "playback" else "站点响应超过限制")
                response._content = bytes(content)
                response._content_consumed = True
            finally:
                response.close()
            check_access(sent, response)
            redirected = next_redirect(response) if follow_redirects else ""
            url = selected_url(redirected, True) if redirected else ""
            if not url:
                responses.append(response)
                del responses[:-12]
                return response
        raise ValueError("站点重定向次数超限")

    requests.sessions.Session.request = request
    original_curl = curl_requests.Session.request

    def curl_request(session: Any, method: str, url: str, **kwargs: Any) -> Any:
        """通过curl回调限制解压正文。"""
        kwargs.pop("proxy", None)
        follow_redirects = kwargs.pop("allow_redirects", True)
        kwargs.update(proxies=dict(proxies), stream=False, allow_redirects=False)
        url = selected_url(str(url))
        for _ in range(6):
            content = bytearray()
            kwargs["timeout"] = request_timeout(kwargs.get("timeout"))

            def collect(chunk: bytes) -> int:
                """达到预算即终止接收。"""
                if site == "huangguo":
                    huangguo_request_timeout()
                if len(content) + len(chunk) > max(MAX_MANIFEST, MAX_RESPONSE):
                    raise ValueError("站点响应超过限制")
                content.extend(chunk)
                return len(chunk)

            restore_cookies = scoped_cookie_jar(session, str(url))
            try:
                sent = scoped_request(session, str(url), kwargs)
                response = original_curl(session, method, http_url(str(url)), content_callback=collect, **sent)
            finally:
                restore_cookies()
            response.content = bytes(content)
            check_access(sent, response)
            redirected = next_redirect(response) if follow_redirects else ""
            url = selected_url(redirected, True) if redirected else ""
            if not url:
                responses.append(response)
                del responses[:-12]
                return response
        raise ValueError("站点重定向次数超限")

    curl_requests.Session.request = curl_request
    return responses


def empty_page(response: Any, site: str) -> bool:
    """核验真实空容器或空文案。"""
    from bs4 import BeautifulSoup
    if int(getattr(response, "status_code", 0)) != 200:
        return False
    soup = BeautifulSoup(response.content, "html.parser")
    if site == "huangguo":
        # 黄果空容器即真实空页。
        container = soup.select_one("main .hg-list-page")
        return container is not None and not container.select(".hg-drama-card")
    if site == "supjav":
        return bool(soup.select_one("body.search-no-results, section.no-results")) and not soup.select('div.post a[href*=".html"]')
    selectors = {"jable": "[id^=list_videos]", "hanime1": "#content, #search-result, .search-result, .container", "huangguo": "main, .container, [data-search], .search-results"}
    return bool(soup.select_one(selectors[site])) and any(marker in soup.get_text(" ", strip=True).casefold() for marker in EMPTY_MARKERS)


def huangguo_next_page(soup: Any, current_url: str, expected_url: str) -> str:
    """仅承认同源同词的真实连续续页。"""
    current = urlsplit(current_url)
    expected = urlsplit(expected_url)
    for anchor in soup.select("a[href]"):
        try:
            candidate = urlsplit(urljoin(current_url, str(anchor.get("href", ""))))
            if candidate.scheme == "https" and candidate.hostname == current.hostname and candidate.port in {None, 443} and not candidate.username and not candidate.password and not candidate.query and not candidate.fragment and candidate.path == expected.path:
                return candidate.geturl()
        except ValueError:
            # 坏端口不掩盖合法续页。
            continue
    return ""


def huangguo_search_error(error: Exception, stage: str) -> str:
    """黄果搜索异常仅映射固定诊断。"""
    messages: dict[str, str] = {
        "Huangguo listing layout is unrecognized": "黄果搜索列表结构已变化（HG-S001），请检查站点更新后重试",
        "Huangguo listing exceeds the series safety limit": "黄果搜索作品数超过安全上限（HG-S002），请细化关键词后重试",
        "Huangguo episode list exceeds the safety limit": "黄果单作品超过当前集数预算（HG-S003），请调整预算或改用所需单集链接预览",
        "Huangguo public episode metadata is invalid": "黄果作品公开数据缺失或剧集身份不一致（HG-S004），请更换作品后重试",
        "Huangguo has no public playable episode links": "黄果作品页没有公开可用单集（HG-S005），请更换作品后重试",
        "Huangguo page exceeds metadata limit": "黄果页面超过当前元数据预算（HG-S006），请调整预算或细化关键词后重试",
        "站点响应超过限制": "黄果页面超过当前元数据预算（HG-S006），请调整预算或细化关键词后重试",
        "Huangguo requires a public HTTPS destination": "黄果请求目标不符合公共网络策略（HG-S007），请检查站点入口",
        "Huangguo destination could not be verified": "黄果域名未解析到可验证的公网地址（HG-S008），请检查容器网络与域名解析",
        "Huangguo TLS verification failed": "黄果站点证书验证失败（HG-S009），请检查容器时间和证书环境",
        "Huangguo public request failed": "黄果站点请求未能完成（HG-S010），请检查容器网络后重试",
        "Huangguo public access was refused (HTTP 403)": "黄果站点拒绝访问（HG-S030，HTTP 403），请检查站点访问状态及当前域名会话",
        "Huangguo requires manual public-site verification": "黄果站点要求人工访问验证（HG-S011），请更新当前域名的浏览器会话",
        "Unsupported Huangguo page redirect": "黄果页面跳转离开允许的搜索或作品路径（HG-S012），请检查站点入口变化",
        "Huangguo returned an invalid redirect": "黄果站点返回了不完整跳转（HG-S013），请稍后重新搜索",
        "Huangguo redirect limit exceeded": "黄果站点跳转超过安全次数（HG-S014），请检查站点访问状态",
        "Unsupported Huangguo episode URL": "黄果作品链接不符合规范（HG-S015），请重新搜索后预览",
    }
    message: str = str(error)
    if message in messages:
        return messages[message]
    if isinstance(error, ValueError) and message.startswith("黄果") and safe_bridge_error(error) == message:
        return message
    error_name: str = type(error).__name__.lower()
    if isinstance(error, TimeoutError) or "timeout" in error_name or "deadline" in error_name:
        return "黄果搜索展开超时（HG-S016），请细化关键词后重试"
    if "connection" in error_name:
        return "黄果搜索连接中断（HG-S017），请检查容器网络后重试"
    if "jsondecode" in error_name or "decodeerror" in error_name:
        return "黄果作品公开数据不是有效JSON（HG-S018），请检查站点访问状态"
    status = getattr(error, "status_code", None)
    match = re.fullmatch(r"Huangguo page unavailable \(HTTP ([1-5][0-9]{2})\)", message)
    if match:
        status = int(match[1])
    if isinstance(status, int) and not isinstance(status, bool) and 100 <= status <= 599:
        return f"黄果站点返回 HTTP {status}（HG-S019），请检查站点访问状态"
    if "transient" in error_name:
        return "黄果站点暂时无法连接（HG-S020），请检查容器网络后重试"
    if "mirrorsblocked" in error_name:
        return messages["Huangguo requires manual public-site verification"]
    return {"listing": "黄果读取搜索列表时遇到未识别结构（HG-S021），请检查站点更新后重试", "episodes": "黄果展开作品单集时遇到未识别结构（HG-S022），请检查站点更新后重试", "pagination": "黄果核对连续分页链接时失败（HG-S023），请检查站点更新后重试"}[stage]


def search_huangguo(query: str, page: int, module: Any, responses: list[Any]) -> dict[str, Any]:
    """从真实单集有界重建逻辑页。"""
    global HUANGGUO_SEARCH_DEADLINE
    browser = module.HuangguoBrowser
    base_url: str = browser.search_url(query)
    current_url: str = browser.page_url(base_url, 1)
    offset: int = (page - 1) * HUANGGUO_PAGE_SIZE
    if offset >= HUANGGUO_MAX_EPISODES:
        raise ValueError("黄果搜索页数超过展开预算（HG-S026），请细化关键词后重试")
    deadline: float = time.monotonic() + HUANGGUO_SEARCH_SECONDS
    previous_deadline: float | None = HUANGGUO_SEARCH_DEADLINE
    HUANGGUO_SEARCH_DEADLINE = deadline
    seen_series: set[str] = set()
    seen_episodes: set[str] = set()
    inspected_episodes: int = 0
    result: list[dict[str, str]] = []
    stage: str = "listing"
    try:
        # 列表、单集、重试共用时限。
        with module._operation(deadline=deadline):
            for listing_page in range(1, HUANGGUO_MAX_LISTINGS + 1):
                stage = "listing"
                module._check_control()
                soup = module._page_soup(current_url)
                matching: list[Any] = [response for response in responses if urlsplit(str(response.url)).path == urlsplit(current_url).path and int(response.status_code) == 200]
                if not matching:
                    raise ValueError("黄果搜索列表未取得匹配的成功响应（HG-S024），请检查站点跳转后重试")
                actual_url: str = http_url(str(matching[-1].url))
                actual = urlsplit(actual_url)
                if actual.scheme != "https" or actual.hostname not in SITE_HOSTS["huangguo"] or actual.port not in {None, 443} or actual.query or actual.fragment:
                    raise ValueError("黄果搜索列表跳转至未授权来源（HG-S025），请检查站点入口")
                cards: list[dict[str, Any]] = module._parse_videos(soup, actual_url)
                for card in cards:
                    stage = "episodes"
                    module._check_control()
                    root: str = module.canonical_url(str(card.get("url", "")))
                    # 单集别名归一作品根。
                    root = re.sub(r"/ep-[1-9][0-9]*/$", "/", root)
                    if not root or root in seen_series:
                        continue
                    seen_series.add(root)
                    if len(seen_series) > HUANGGUO_MAX_SERIES:
                        raise ValueError("黄果搜索作品过多（HG-S027），请细化关键词后重试")
                    episodes: list[dict[str, Any]] = browser.fetch_episodes(root, deadline=deadline, revision=card.get("_series_revision") or None)
                    inspected_episodes += len(episodes)
                    if inspected_episodes > HUANGGUO_MAX_EPISODES:
                        raise ValueError("黄果搜索分集超过展开预算（HG-S028），请细化关键词后重试")
                    for item in episodes:
                        module._check_control()
                        video_id: str = item_id("huangguo", str(item.get("url", "")))
                        if video_id in seen_episodes:
                            continue
                        seen_episodes.add(video_id)
                        if len(seen_episodes) <= offset:
                            continue
                        if len(result) == HUANGGUO_PAGE_SIZE:
                            # 额外实际单集证明更多页。
                            return {"site": "huangguo", "query": query, "page": page, "hasNext": page < RUNTIME["searchPages"], "items": result}
                        result.append({"videoId": video_id, "title": clean_text(item.get("title")), "duration": clean_text(item.get("duration"), 20)})
                stage = "pagination"
                next_url: str = huangguo_next_page(soup, actual_url, browser.page_url(base_url, listing_page + 1))
                if not next_url:
                    return {"site": "huangguo", "query": query, "page": page, "hasNext": False, "items": result}
                current_url = next_url
            raise ValueError("黄果搜索列表页超过展开预算（HG-S029），请细化关键词后重试")
    except Exception as error:
        raise ValueError(huangguo_search_error(error, stage)) from None
    finally:
        HUANGGUO_SEARCH_DEADLINE = previous_deadline


def search(input_data: dict[str, Any], modules: dict[str, Any], responses: list[Any]) -> dict[str, Any]:
    """调用真实解析器并区分空页与坏页。"""
    from bs4 import BeautifulSoup
    site = str(input_data.get("site", ""))
    query = str(input_data.get("query", "")).strip()
    page = input_data.get("page", 1)
    if site not in modules or not 1 <= len(query) <= RUNTIME["keywordCharacters"] or any(unicodedata.category(ch) == "Cc" for ch in query) or not isinstance(page, int) or isinstance(page, bool) or not 1 <= page <= RUNTIME["searchPages"]:
        raise ValueError("搜索参数无效")
    module = modules[site]
    if site == "huangguo":
        return search_huangguo(query, page, module, responses)
    if site == "jable":
        original_fetch = module.fetch_with_mirrors

        def fetch(scraper: Any, url: str, site_key: str, validate: Any, **kwargs: Any) -> Any:
            """补充真实空页验证。"""
            return original_fetch(scraper, url, site_key, lambda response: validate(response) or empty_page(response, site), **kwargs)

        module.fetch_with_mirrors = fetch
    if site == "jable":
        url = f"https://jable.tv/search/?q={quote(query, safe='')}&from={page}"
        browser = module.JableTVBrowser
    elif site == "missav":
        browser = module.MissAVBrowser
        url = browser.page_url(f"https://missav.ai/search/{quote(query, safe='')}", page)
    elif site == "hanime1":
        browser = module.Hanime1Browser
        url = browser.page_url(browser.search_url(query), page)
    elif site == "supjav":
        browser = module.SupJavBrowser
        url = browser.page_url(browser.search_url(query), page)
    items = browser.fetch_page(url)
    candidates = [response for response in responses if urlsplit(str(response.url)).path == urlsplit(url).path and int(response.status_code) == 200]
    if not candidates or not isinstance(items, list) or len(items) > RUNTIME["searchItems"]:
        raise ValueError("站点搜索响应无效")
    response = candidates[-1]
    soup = BeautifulSoup(response.content, "html.parser")
    # 固定 MissAV 解析器只在确认空结果后返回空列表，动态页面会抛出解析错误。
    if not items and site != "missav" and not empty_page(response, site):
        raise ValueError("搜索页面缺少可识别结果或明确空结果")
    result: list[dict[str, str]] = []
    seen: set[str] = set()
    for item in items:
        video_id = item_id(site, str(item.get("url", "")))
        if video_id in seen:
            continue
        seen.add(video_id)
        result.append({"videoId": video_id, "title": clean_text(item.get("title")), "duration": clean_text(item.get("duration"), 20)})
    has_next = False
    for anchor in soup.select("a[href]"):
        candidate = urlsplit(urljoin(str(response.url), str(anchor.get("href", ""))))
        params = parse_qs(candidate.query)
        next_value = params.get("from" if site == "jable" else "page", [""])[0]
        # 真实链接证明下一页。
        if site != "supjav" and candidate.hostname == urlsplit(str(response.url)).hostname and candidate.path == urlsplit(url).path and next_value == str(page + 1):
            has_next = True
        if site == "supjav" and candidate.scheme == "https" and candidate.hostname == "supjav.com" and candidate.path == urlsplit(browser.page_url(browser.search_url(query), page + 1)).path and params.get("s") == [query] and not candidate.fragment and not candidate.username and not candidate.password and candidate.port in {None, 443}:
            has_next = True
    return {"site": site, "query": query, "page": page, "hasNext": has_next and page < RUNTIME["searchPages"], "items": result}


def resolve_manifest(url: str, headers: dict[str, str], media_get: Callable[[str], Any] | None = None, ts_only: bool = False, resolution: str = "highest", huangguo_ts: bool = False) -> tuple[str, str]:
    """按画质有界解析有限完整HLS。"""
    import requests
    import m3u8
    for _ in range(RUNTIME["uavManifestDepth"]):
        if urlsplit(http_url(url)).scheme != "https":
            raise ValueError("HLS仅支持HTTPS清单与资源")
        response = media_get(http_url(url)) if media_get is not None else requests.get(http_url(url), headers=headers)
        if response.status_code in {401, 403}:
            raise ValueError(f"媒体清单请求被来源拒绝（HTTP {response.status_code}），请检查站点或镜像是否可用")
        if response.status_code != 200 or len(response.content) > MAX_MANIFEST or urlsplit(http_url(str(response.url))).scheme != "https":
            raise ValueError("媒体清单不可用")
        text = response.content.decode("utf-8-sig", errors="strict")
        if not text.lstrip().startswith("#EXTM3U"):
            raise ValueError("媒体清单格式无效")
        for line in text.splitlines():
            tag = line.strip().split(":", 1)[0]
            if tag.startswith("#EXT") and tag not in HLS_TAGS:
                raise ValueError("HLS包含未经支持的扩展或不完整清单特性")
        playlist = m3u8.loads(text, uri=str(response.url))
        if playlist.is_variant:
            choices = [entry for entry in playlist.playlists if not entry.stream_info.audio]
            if not choices:
                raise ValueError("暂不支持分离音轨HLS")
            from uav_downloader.sites.base import select_variant
            selected = select_variant(choices, resolution)
            url = http_url(selected.absolute_uri)
            continue
        if not playlist.is_endlist or not playlist.segments or len(playlist.segments) > RUNTIME["uavFragments"]:
            raise ValueError("仅支持有限完整HLS")
        for segment in playlist.segments:
            if segment.gap_tag or segment.parts or segment.duration is None or not math.isfinite(segment.duration) or segment.duration <= 0:
                raise ValueError("HLS包含缺片或非完整片段")
            if urlsplit(http_url(segment.absolute_uri)).scheme != "https":
                raise ValueError("HLS仅支持HTTPS清单与资源")
            if segment.key and segment.key.method not in {"NONE", "AES-128"}:
                raise ValueError("HLS加密方式不支持")
            if segment.key and segment.key.keyformat not in {None, "", "identity"}:
                raise ValueError("HLS非普通AES密钥不支持")
            if segment.key and segment.key.method == "AES-128" and (not segment.key.uri or segment.key.iv and not re.fullmatch(r"0[xX][0-9a-fA-F]{1,32}", segment.key.iv)):
                raise ValueError("HLS普通AES密钥或IV无效")
            if segment.key and segment.key.uri:
                if urlsplit(http_url(segment.key.absolute_uri)).scheme != "https":
                    raise ValueError("HLS仅支持HTTPS清单与资源")
            if segment.init_section:
                if urlsplit(http_url(segment.init_section.absolute_uri)).scheme != "https":
                    raise ValueError("HLS仅支持HTTPS清单与资源")
            if huangguo_ts and (segment.init_section or urlsplit(segment.absolute_uri).path.lower().endswith((".m4s", ".mp4"))):
                raise ValueError("黄果仅支持普通MPEG-TS有限HLS")
            if ts_only and (segment.init_section or segment.byterange or urlsplit(segment.absolute_uri).path.lower().endswith((".m4s", ".mp4"))):
                raise ValueError("SupJav仅支持无字节范围的普通MPEG-TS有限HLS")
        # 父进程登记并重写规范清单URI。
        normalized = playlist.dumps()
        if len(normalized.encode("utf-8")) > MAX_MANIFEST:
            raise ValueError("规范媒体清单超过限制")
        return http_url(str(response.url)), normalized
    raise ValueError("HLS嵌套层级超限")


def resolve_supjav(crawler: Any, video_id: str, source_offset: int = 0, route: str = "auto", resolution: str = "highest") -> dict[str, Any]:
    """核验固定线路与实际来源头。"""
    deadline = time.monotonic() + RUNTIME["uavSearchSeconds"]
    sources = list(getattr(crawler, "_hls_sources", []) or [])
    if len(sources) > 6:
        raise ValueError("SupJav播放线路超过允许范围")
    slots = {"EVS": 0, "FST": 1, "VAS": 2, "LUC": 3, "VOE": 4, "TV": 5}
    for name, raw_url, raw_headers in sources:
        if name not in {"EVS", "FST", "VAS", "LUC", "VOE", "TV"} or time.monotonic() >= deadline:
            raise ValueError("SupJav播放线路或解析时限无效")
        if slots[name] < source_offset:
            continue
        if route != "auto" and name != route:
            continue
        try:
            headers = {key: http_url(str(value)) for key, value in dict(raw_headers).items() if key in {"Referer", "Origin"}}
            headers.setdefault("Referer", "https://supjav.com/")
            media_url, manifest = resolve_manifest(http_url(str(raw_url)), headers, ts_only=True, resolution=resolution)
            return {"site": "supjav", "videoId": video_id, "title": clean_text(crawler.target_name()), "mediaUrl": media_url, "headers": headers, "manifest": manifest, "sourceIndex": slots[name]}
        except Exception:
            # 失效线路继续固定候选。
            continue
    direct = getattr(crawler, "_direct_url", None)
    if direct and route in {"auto", "ST"} and source_offset <= 6 and time.monotonic() < deadline:
        return {"site": "supjav", "videoId": video_id, "title": clean_text(crawler.target_name()), "mediaUrl": http_url(str(direct)), "headers": {"Referer": http_url(str(getattr(crawler, "_direct_referer", None) or "https://supjav.com/"))}, "manifest": "", "sourceIndex": 6}
    raise ValueError("指定的SupJav播放线路当前不可用，请切换线路后重新预览" if route != "auto" else "SupJav目前没有可用的受支持播放线路")


def huangguo_resolve_error(error: Exception, stage: str) -> str:
    """黄果预览失败只输出固定阶段诊断。"""
    messages: dict[str, str] = {
        "Huangguo public episode metadata is invalid": "黄果单集公开数据缺失或身份不符（HG-R001），请重新搜索后预览",
        "Huangguo private player sources are not supported": "黄果该单集使用未支持的私有播放器（HG-R002），请更换公开播放资源",
        "Huangguo anonymous playback access was refused": "黄果匿名播放接口拒绝访问（HG-R003），请检查站点访问状态",
        "Huangguo playback metadata exceeds size limit": "黄果播放接口数据超过安全上限（HG-R004），请检查站点更新后重试",
        "Huangguo playback metadata is not valid JSON": "黄果播放接口返回非JSON内容（HG-R005），请检查站点访问状态",
        "Huangguo anonymous playback metadata was refused": "黄果播放接口未授权该单集（HG-R006），请更换单集后重试",
        "Huangguo playback metadata identity or format is invalid": "黄果播放数据的单集身份或字段不符（HG-R007），请重新搜索后预览",
        "Huangguo playback metadata request failed": "黄果播放接口请求未完成（HG-R008），请检查容器网络后重试",
        "Huangguo CDN flags are invalid": "黄果播放数据的CDN开关类型不符（HG-R009），请检查站点更新后重试",
        "Huangguo has no public HTTPS HLS source": "黄果该单集没有公开HTTPS播放清单（HG-R010），请更换单集",
        "Huangguo episode title is missing": "黄果单集标题字段缺失（HG-R011），请更换单集后重试",
        "Huangguo CDN header metadata is invalid": "黄果CDN访问字段缺失或不符合安全约束（HG-R012），请重新预览或检查站点更新",
        "Huangguo requires HTTPS media": "黄果媒体地址未使用允许的HTTPS来源（HG-R013），请更换资源",
        "Huangguo episode identity is out of range": "黄果作品或集号超过支持范围（HG-R014），请重新搜索后预览",
        "Huangguo episode parser rejected the target": "黄果单集解析器未接受当前入口（HG-R015），请重新搜索后预览",
        "HLS仅支持HTTPS清单与资源": "黄果播放清单含非HTTPS资源（HG-R020），请更换单集后重试",
        "媒体清单不可用": "黄果播放清单未返回可用成功响应（HG-R021），请稍后重新预览",
        "媒体清单格式无效": "黄果播放清单不是有效HLS内容（HG-R022），请检查站点访问状态或更换单集",
        "HLS包含未经支持的扩展或不完整清单特性": "黄果清单含未支持的扩展特性（HG-R023），请更换普通完整HLS资源",
        "暂不支持分离音轨HLS": "黄果播放清单需要分离音轨（HG-R024），请更换普通完整HLS资源",
        "仅支持有限完整HLS": "黄果清单未结束、无分片或分片数超限（HG-R025），请更换有限完整单集",
        "HLS包含缺片或非完整片段": "黄果播放清单有缺片或无效时长（HG-R026），请更换单集后重试",
        "HLS加密方式不支持": "黄果清单加密方式未受支持（HG-R027），请更换普通AES或未加密单集",
        "HLS非普通AES密钥不支持": "黄果清单要求非普通AES密钥（HG-R028），请更换单集后重试",
        "HLS普通AES密钥或IV无效": "黄果清单的AES密钥地址或IV无效（HG-R029），请更换单集后重试",
        "黄果仅支持普通MPEG-TS有限HLS": "黄果该单集使用fMP4或初始化片段（HG-R030），请更换普通MPEG-TS单集",
        "规范媒体清单超过限制": "黄果规范化播放清单超过安全上限（HG-R031），请更换较短单集",
        "HLS嵌套层级超限": "黄果播放清单嵌套层级超过上限（HG-R032），请更换直接可用的单集",
        "Huangguo temporarily unavailable (network timeout or connection error); retry later": "黄果预览连接暂时不可用（HG-R054），请检查容器网络后重试",
    }
    message: str = str(error)
    if message in messages:
        return messages[message]
    shared: str = huangguo_search_error(error, "episodes")
    if any(code in shared for code in ("HG-S006", "HG-S007", "HG-S008", "HG-S009", "HG-S010", "HG-S011", "HG-S012", "HG-S013", "HG-S014", "HG-S015", "HG-S030")):
        # 复用固定站点诊断。
        return shared
    error_name: str = type(error).__name__.lower()
    if isinstance(error, TimeoutError) or "timeout" in error_name or "deadline" in error_name:
        return "黄果预览请求超时（HG-R035），请检查容器网络后重试"
    if "connection" in error_name:
        return "黄果预览连接中断（HG-R036），请检查容器网络后重试"
    if isinstance(error, UnicodeError):
        return "黄果播放数据文本编码无效（HG-R034），请检查站点更新后重试"
    if "jsondecode" in error_name or "decodeerror" in error_name:
        return messages["Huangguo playback metadata is not valid JSON"]
    match = re.fullmatch(r"媒体清单请求被来源拒绝（HTTP (401|403)），请检查站点或镜像是否可用", message)
    if match:
        return f"黄果媒体清单拒绝访问（HG-R033，HTTP {match[1]}），请重新预览并检查站点访问状态"
    match = re.fullmatch(r"Huangguo (?:(?:playback metadata|page) unavailable \(HTTP ([1-5][0-9]{2})\)|temporarily unavailable \(HTTP ([1-5][0-9]{2})\); retry later)", message)
    status = int(match[1] or match[2]) if match else getattr(error, "status_code", None)
    if isinstance(status, int) and not isinstance(status, bool) and 100 <= status <= 599:
        return f"黄果预览站点返回 HTTP {status}（HG-R037），请检查站点访问状态"
    if "transient" in error_name:
        return messages["Huangguo temporarily unavailable (network timeout or connection error); retry later"]
    if "mirrorsblocked" in error_name:
        return huangguo_search_error(error, "episodes")
    return {"preparing": "黄果预览入口或选项未通过校验（HG-R038），请重新选择实际单集", "metadata": "黄果读取单集数据时遇到未识别结构（HG-R039），请检查站点更新后重试", "manifest": "黄果解析播放清单时遇到未识别结构（HG-R040），请检查站点更新后重试", "result": "黄果整理预览字段时遇到未识别结构（HG-R041），请检查站点更新后重试"}[stage]


def resolve(input_data: dict[str, Any], modules: dict[str, Any]) -> dict[str, Any]:
    """隔离黄果预览的具体失败阶段。"""
    if input_data.get("site") != "huangguo":
        return resolve_adapter(input_data, modules)
    stage: list[str] = ["preparing"]
    try:
        return resolve_adapter(input_data, modules, stage)
    except Exception as error:
        raise ValueError(huangguo_resolve_error(error, stage[0])) from None


def resolve_adapter(input_data: dict[str, Any], modules: dict[str, Any], huangguo_stage: list[str] | None = None) -> dict[str, Any]:
    """实例化固定解析器并核验详情。"""
    site = str(input_data.get("site", ""))
    video_id = str(input_data.get("videoId", ""))
    options = access_options(input_data)
    source_offset = input_data.get("sourceOffset", 0)
    if not isinstance(source_offset, int) or isinstance(source_offset, bool) or not 0 <= source_offset <= 6 or site != "supjav" and "sourceOffset" in input_data:
        raise ValueError("播放线路偏移无效")
    raw_url = str(input_data.get("uavUrl", ""))
    url = legacy_url(site, raw_url, video_id) if site in LEGACY_CLASSES else canonical_url(site, video_id)
    if raw_url and site not in LEGACY_CLASSES:
        if item_id(site, raw_url) != video_id:
            raise ValueError("视频编号与入口链接不匹配")
        url = raw_url
    if options["mirror"]:
        url = urlsplit(url)._replace(netloc=options["mirror"]).geturl()
    classes = {"jable": modules["jable"].SiteJableTV, "missav": modules["missav"].SiteMissAV, "hanime1": modules["hanime1"].SiteHanime1, "huangguo": modules["huangguo"].SiteHuangguo, "supjav": modules["supjav"].SiteSupJav}
    if site == "jable" and urlsplit(url).hostname == "fs1.app":
        classes[site] = modules["jable"].SiteJableTV_Backup
    if site in LEGACY_CLASSES:
        from uav_downloader.sites.legacy import sites_91porn, sites_javdb
        source = sites_91porn if site in {"jableorg", "thisav", "pigav", "porn5f", "tube85", "porn91", "pornbest"} else sites_javdb
        classes[site] = getattr(source, LEGACY_CLASSES[site])
    if site == "supjav" and options["route"] != "auto":
        selected_route = options["route"]

        class SelectedSupJav(modules["supjav"].SiteSupJav):
            """仅解析所选线路。"""

            def _resolve_server(self, scraper: Any, name: str, link: str) -> tuple[str | None, dict[str, str]]:
                """跳过未选择的播放来源。"""
                if name != selected_route:
                    return None, {}
                return super()._resolve_server(scraper, name, link)

        classes[site] = SelectedSupJav
    if huangguo_stage is not None:
        huangguo_stage[0] = "metadata"
    crawler = classes[site](url, savepath=os.getcwd(), silence=True, max_workers=1, resolution=options["resolution"])
    failure = getattr(crawler, "_last_error", None)
    if failure or not crawler.is_url_vaildate():
        if site == "huangguo":
            # 私有异常仅交给固定映射。
            if isinstance(failure, Exception):
                raise failure
            raise ValueError(str(failure or "Huangguo episode parser rejected the target"))
        if isinstance(failure, Exception):
            diagnostic = site_access_error(failure)
            if diagnostic:
                raise ValueError(diagnostic) from None
        if site == "supjav" and options["route"] != "auto":
            raise ValueError("指定的SupJav播放线路当前不可用，请切换线路后重新预览")
        raise ValueError("视频不可用或解析失败")
    if site == "supjav":
        return resolve_supjav(crawler, video_id, source_offset, options["route"], options["resolution"])
    if huangguo_stage is not None:
        huangguo_stage[0] = "manifest"
    direct_url = getattr(crawler, "_direct_url", None)
    media_url = http_url(str(direct_url or getattr(crawler, "_m3u8url", "")))
    headers = {key: http_url(str(value)) for key, value in dict(getattr(crawler, "_extra_headers", {}) or {}).items() if key in {"Referer", "Origin"}}
    headers.setdefault("Referer", url)
    if site == "huangguo":
        headers["Origin"] = "https://huangguoai.com"
    manifest = ""
    if not direct_url or ".m3u8" in urlsplit(media_url).path.lower():
        # Jable CDN沿用固定浏览器传输。
        if site == "jable":
            crawler._extra_headers = headers
        media_get = crawler._media_get if site in {"jable", "huangguo"} else None
        media_url, manifest = resolve_manifest(media_url, headers, media_get, resolution=options["resolution"], huangguo_ts=site == "huangguo")
    if huangguo_stage is not None:
        huangguo_stage[0] = "result"
    result = {"site": site, "videoId": video_id, "title": clean_text(crawler.target_name()), "mediaUrl": media_url, "headers": headers, "manifest": manifest}
    if site == "huangguo" and crawler._cdn:
        host, port = crawler._media_origin
        result["cdn"] = {"origin": "https://" + (f"[{host}]" if ":" in host else host) + (f":{port}" if port != 443 else ""), **crawler._cdn}
    return result


def site_access_error(error: BaseException) -> str:
    """把已知站点访问异常映射到固定诊断，避免输出上游异常正文。"""
    error_name = type(error).__name__.lower()
    if "timeout" in error_name:
        return "视频站点或媒体资源请求超时"
    if any(kind in error_name for kind in ("connection", "proxyerror", "sslerror", "certificateverify", "dnserror")):
        return "视频站点连接失败，请检查当前网络或代理出口"
    # 站点浏览器验证需要独立诊断，不能混为页面结构错误。
    if "mirrorsblocked" in error_name:
        return "视频站点要求浏览器验证或拒绝当前访问，请配置该站点的有效会话后重试"
    if "httperror" in error_name:
        status = getattr(getattr(error, "response", None), "status_code", 0)
        if type(status) is int and 100 <= status <= 599:
            return f"视频站点返回 HTTP {status}，请检查站点访问状态"
        return "视频站点返回 HTTP 错误，请检查站点访问状态"
    if type(error) is RuntimeError:
        # 固定上游镜像聚合器仅包含这些已知片段，输出时重新构造状态码。
        match = re.fullmatch(r"(?:JableTV|MissAV|SupJav|Site): (.+)", str(error))
        if match:
            network = "Network/proxy connection failed; check the app proxy mode and endpoint"
            details = match[1].replace(network, "network").split("; ")
            statuses = [part.removeprefix("HTTP ") for part in details if re.fullmatch(r"HTTP [1-5][0-9]{2}(?:/[1-5][0-9]{2}){0,8}", part)]
            if "network" in details:
                return "视频站点连接失败，请检查当前网络或代理出口"
            if statuses:
                codes = "、".join(statuses[0].split("/"))
                return f"视频站点返回 HTTP {codes}，请检查站点访问状态"
            if "untrusted redirect rejected" in details:
                return "视频站点跳转到未受支持的入口，请检查所选站点或镜像"
    return ""


def safe_bridge_error(error: BaseException) -> str:
    """异常转换为脱敏中文诊断。"""
    if ACCESS_FAILURE:
        return ACCESS_FAILURE
    message = str(error).strip()
    unsafe = re.search(r"(?i)(?:https?://|[a-z]:\\|[/\\]|[?&][a-z0-9_-]{1,32}=|(?:[a-z0-9-]+\.)+[a-z]{2,}|\b(?:token|cookie|password|authorization|secret|signature|sig|auth)\s*[:=])", message)
    has_control = any(unicodedata.category(character).startswith("C") for character in message)
    has_chinese = any("\u4e00" <= character <= "\u9fff" for character in message)
    if isinstance(error, ValueError) and message and len(message.encode("utf-8", errors="replace")) <= 240 and not unsafe and not has_control and has_chinese:
        return message
    diagnostic = site_access_error(error)
    if diagnostic:
        return diagnostic
    error_name = type(error).__name__.lower()
    if "jsondecode" in error_name or "decodeerror" in error_name:
        return "视频站点响应格式无效"
    if "keyerror" in error_name:
        return "视频详情缺少必需字段，页面结构可能已变化"
    if "attributeerror" in error_name:
        return "视频详情页面结构不受支持或已变化"
    if "valueerror" in error_name:
        return "视频资源无效或当前格式不受支持"
    return "视频解析失败，请检查站点页面结构和执行端依赖"


def main() -> None:
    """有界读取请求，只输出固定JSON。"""
    raw = sys.stdin.buffer.read(65537)
    if len(raw) > 65536:
        raise ValueError("请求过大")
    input_data = json.loads(raw)
    if not isinstance(input_data, dict) or set(input_data) - {"action", "site", "query", "page", "videoId", "proxy", "sourceOffset", "uavOptions", "uavUrl", "allowPrivate", "runtimeLimits"} or "sourceOffset" in input_data and input_data.get("action") != "resolve" or type(input_data.get("allowPrivate", False)) is not bool:
        raise ValueError("请求格式无效")
    configure_runtime(input_data.get("runtimeLimits", {}))
    if sys.version_info < (3, 12) or importlib.metadata.version("uav-downloader") != VERSION:
        raise ValueError("固定依赖版本不符")
    provenance = json.loads(importlib.metadata.distribution("uav-downloader").read_text("direct_url.json") or "{}")
    if provenance.get("archive_info", {}).get("hashes", {}).get("sha256") != SOURCE_SHA256:
        raise ValueError("固定源码安装来源不符")
    # 丢弃上游敏感打印。
    with open(os.devnull, "w", encoding="utf-8") as sink, contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
        from uav_downloader.core import config
        from uav_downloader.sites import jabletv, missav, hanime1, huangguo, supjav
        modules = {"jable": jabletv, "missav": missav, "hanime1": hanime1, "huangguo": huangguo, "supjav": supjav}
        if input_data.get("action") == "probe":
            import requests, m3u8, cloudscraper, curl_cffi
            from Crypto.Cipher import AES
            output: dict[str, Any] = {"version": VERSION, "commit": COMMIT, "protocolVersion": 1}
        else:
            configure_network(input_data.get("allowPrivate", False), huangguo)
            configure_huangguo(huangguo)
            options = access_options(input_data)
            responses = install_transport(str(input_data.get("proxy", "")), config, options, str(input_data.get("site", "")))
            if input_data.get("action") == "search":
                output = search(input_data, modules, responses)
            elif input_data.get("action") == "resolve":
                output = resolve(input_data, modules)
            else:
                raise ValueError("动作不允许")
    encoded = json.dumps(output, ensure_ascii=True, separators=(",", ":"))
    if len(encoded) > RUNTIME["uavOutputBytes"]:
        raise ValueError("响应过大")
    sys.stdout.write(encoded)


if __name__ == "__main__":
    try:
        main()
    except BaseException as error:
        # 只输出脱敏诊断JSON。
        sys.stdout.write(json.dumps({"error": safe_bridge_error(error)}, ensure_ascii=True, separators=(",", ":")))
        sys.stdout.flush()
