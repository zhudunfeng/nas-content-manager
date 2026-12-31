"""真实锁定UAV解析器与原生HLS离线验证；站点传输被固定样例替代。"""
from __future__ import annotations

import base64
import argparse
import codecs
import hashlib
import http.server
import importlib.metadata
import io
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import socket
import subprocess
import sys
import threading
import zlib
from typing import Any
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

from project_env import ROOT, run_cli, verification_directory

MODE: str = "normal"  # 固定传输样例的搜索或媒体失败分支。
CALLS: list[dict[str, Any]] = []  # 只在内存核验请求代理，不持久化秘密。
BASE: Path = ROOT  # main初始化的独占验证目录。


def deny_network(*args: Any, **kwargs: Any) -> Any:
    """真实上游解析期间禁止任何未替换套接字访问。"""
    raise AssertionError("离线解析验证禁止真实网络")


def fixture_dns(host: str, port: int, *args: Any, **kwargs: Any) -> list[tuple[Any, ...]]:
    """只给固定离线域名返回公网样例地址，不替代生产实际连接策略。"""
    assert host in {"huangguoai.com", "media.example.com", "variant.example.com"}
    return [(socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", ("10.0.0.2" if MODE == "nas-private-dns" else "93.184.216.34", port))]


def huangguo_fixture(path: str) -> str:
    """构造真实固定解析器使用的作品列表与实际单集链接，不替代其解析逻辑。"""
    if path.startswith("/search/video/"):
        match = re.fullmatch(r"/search/video/(fixture|42)/(?:([1-9][0-9]*)/)?", path)
        assert match, "黄果仅允许同关键词的连续搜索路径"
        query: str = match[1]
        listing: int = int(match[2] or 1)
        series: list[int] = [42]
        next_url: str = ""
        if MODE == "huangguo-cross-series":
            series = [42, 43]
        elif MODE in {"huangguo-cross-listing", "huangguo-empty-next"}:
            series = [42] if listing == 1 else [42, 43] if MODE == "huangguo-cross-listing" else []
            next_url = f"/search/video/{query}/2/" if listing == 1 else ""
        elif MODE == "huangguo-repeat-listings":
            next_url = f"/search/video/{query}/{listing + 1}/"
        elif MODE == "huangguo-series-budget":
            series = list(range(1, 101)) if listing == 1 else [101]
            next_url = f"/search/video/{query}/2/" if listing == 1 else ""
        elif MODE.startswith("huangguo-invalid-next-"):
            choice: str = MODE.removeprefix("huangguo-invalid-next-")
            next_url = {"query": "/search/video/other/2/", "skip": f"/search/video/{query}/3/", "origin": f"https://foreign.example.com/search/video/{query}/2/", "http": f"http://huangguoai.com/search/video/{query}/2/", "fragment": f"/search/video/{query}/2/#private", "params": f"/search/video/{query}/2/?private=1", "port": f"https://huangguoai.com:8443/search/video/{query}/2/", "bad-port": f"https://huangguoai.com:bad/search/video/{query}/2/", "credentials": f"https://user:private@huangguoai.com/search/video/{query}/2/"}[choice]
        cards: str = ''.join(f'<div class="hg-drama-card"><a class="hg-drama-card__cover-link" href="/video/{number}/' + ('ep-3/' if MODE == "huangguo-cross-listing" and listing == 2 and number == 42 else '') + '"></a><h3 class="hg-drama-card__title"><a>测试剧集</a></h3></div>' for number in series)
        return '<main><section class="hg-list-page"><div class="hg-card-grid">' + cards + '</div>' + (f'<a href="{next_url}">next</a>' if next_url else '') + '</section></main>'
    match = re.fullmatch(r"/video/([1-9][0-9]*)/(?:ep-([1-9][0-9]*)/)?", path)
    assert match, "黄果详情只允许实际规范作品与集号"
    series_id: int = int(match[1])
    episode: int = int(match[2] or 1)
    episodes: Any = (1, 3)
    if MODE in {"huangguo-long-series", "oversized"}:
        episodes = range(1, 151)
    elif MODE in {"huangguo-cross-series", "huangguo-cross-listing"}:
        episodes = range(1, 61)
    elif MODE == "huangguo-empty-next":
        episodes = range(1, 101)
    elif MODE == "huangguo-series-budget":
        episodes = (1,)
    elif MODE == "huangguo-too-many-episodes":
        episodes = range(1, 1002)
    data: dict[str, Any] = {"id": str(series_id), "ep": episode, "title": "测试剧集", "videoSrc": "", "videoApi": "", "videoKey": "", "videoIv": ""}
    if MODE == "huangguo-bad-episode-data":
        data["ep"] = episode + 1
    elif MODE == "huangguo-private-player":
        data["videoApi"] = "unsupported-private-player"
    elif MODE == "huangguo-empty-title":
        data["title"] = ""
    links: str = ''.join(f'<a class="hg-web-play__ep" data-ep-id="{number}" href="/video/{series_id}/' + (f'ep-{number}/' if number != 1 else '') + f'">{number}</a>' for number in episodes)
    # 重复、跨作品和data-ep-id不一致锚点必须仍由真实上游解析器去重或拒绝。
    links += f'<a class="hg-web-play__ep" data-ep-id="1" href="/video/{series_id}/">duplicate</a><a class="hg-web-play__ep" data-ep-id="2" href="/video/999/ep-2/">other series</a><a class="hg-web-play__ep" data-ep-id="4" href="/video/{series_id}/ep-9/">mismatch</a>'
    return '<script id="videoInitialData" type="application/json">' + json.dumps(data) + '</script><div data-web-play>' + links + '</div>'


def transport(session: Any, method: str, url: str, **kwargs: Any) -> Any:
    """仅替代底层HTTP传输，保留上游真实搜索、详情与m3u8解析。"""
    import requests
    assert kwargs["proxies"]["https"].startswith("http://worker:fixture@127.0.0.1:")
    assert kwargs["allow_redirects"] is False
    CALLS.append({"url": url, "method": method.upper(), "headers": dict(kwargs.get("headers", {})), "sessionHeaders": dict(session.headers), "cookies": dict(kwargs.get("cookies", {})), "timeout": kwargs.get("timeout")})
    parsed = urlsplit(url)
    site = "jable" if parsed.hostname in {"jable.tv", "fs1.app"} else "missav" if str(parsed.hostname).startswith("missav") else "huangguo" if parsed.hostname == "huangguoai.com" else "supjav" if parsed.hostname == "supjav.com" else "hanime1"
    query = parse_qs(parsed.query)
    search_page = "/search" in parsed.path or site == "supjav" and "s" in query
    status: int = 200
    headers: dict[str, str] = {"Content-Type": "text/html; charset=utf-8"}
    if MODE == "auth-refused" and parsed.hostname in {"jable.tv", "fs1.app"}:
        status, body = 403, "just a moment"
    elif MODE == "site-challenge":
        status, body, headers["cf-mitigated"] = 503, "just a moment", "challenge"
    elif MODE == "site-http-error":
        status, body = 403, "normal upstream refusal"
    elif MODE == "site-connection-error":
        from curl_cffi.requests.exceptions import ProxyError
        raise ProxyError("https://fixture.invalid/private?token=fixture-secret")
    elif parsed.path == "/scoped-redirect":
        status, body, headers["Location"] = 302, "redirect", "https://media.example.com/scoped-final"
    elif parsed.path == "/mirror-redirect":
        status, body, headers["Location"] = 302, "redirect", "https://jable.tv/scoped-final"
    elif parsed.path == "/downgrade-redirect":
        status, body, headers["Location"] = 302, "redirect", "http://fs1.app/scoped-final"
    elif parsed.path == "/scoped-final":
        body = "scoped-final"
    elif MODE == "legacy" and parsed.path.endswith(".m3u8"):
        body = '#EXTM3U\n#EXT-X-TARGETDURATION:1\n#EXTINF:1,\nsegment.ts\n#EXT-X-ENDLIST\n'
    elif MODE == "legacy":
        if parsed.hostname in {"www.jable.org", "www.thisav.org", "www.pigav.org", "www.porn5f.org", "www.85tube.org", "www.91porn.best", "www.pornbest.org"}:
            body = '<meta name="keywords" content="兼容视频,fixture">\n{"thumbnail":"/fixture/t.jpg"}\nvar cover="https://p.media.cccdn.xyz/";'
        elif parsed.hostname == "www.mien321.cc":
            body = 'https://media.example.com/legacy-media.m3u8' if parsed.path.startswith("/addons/") else '<p class="group-title">one</p><p class="group-title">two</p><p class="group-title">兼容视频</p><script>{,"url":"fixture","url_next":""}</script>'
        elif parsed.hostname == "www.aapp11.life":
            body = 'https://media.example.com/legacy-media.m3u8' if parsed.path.startswith("/addons/") else '<div class="title">one</div><div class="title">two</div><div class="title"><h1>兼容视频</h1></div><script>{"url":"%66%69%78%74%75%72%65"}</script>'
        elif parsed.hostname == "www.seselah.com":
            encoded = ''.join('%' + format(char, '02x') for char in b'legacy-media.m3u8')
            body = '<meta property="og:title" content="兼容视频">\n<meta property="og:image" content="https://media.example.com/image.jpg"/>\n<script>unescape(\'' + encoded + '\')</script>'
        elif parsed.hostname == "forum.xjishi.site":
            assert method.upper() == "POST" and parsed.path == "/sixvideo/video/relatePage" and kwargs.get("json") == {"id": "123"}
            body = '{"main":{"id":123,"localPath":"fixture","videoTitle":"兼容视频","localImageFile":"image.jpg","localVideoFileHigh":"legacy-media.m3u8","unused":0}}'
        else:
            body = '<meta name="keywords" content="兼容视频,fixture">\n{"thumbnail":"https://media.example.com/image.jpg"}\nvar source="m3u8|legacy-media|com|example|media|src";'
    elif parsed.hostname == "lk1.supremejav.com":
        name = query["c"][0][::-1]
        assert name in {"EVS", "FST", "VAS", "LUC", "VOE", "TV", "ST"}
        url = f"https://{name.lower()}.example.com/e/{name}"
        if name in {"EVS", "LUC"}:
            body = "<script>eval(function(p,a,c,k,e,d){}('source=https://media.example.com/" + name.lower() + ".m3u8',36,0,''.split('|')))</script>"
        elif name == "FST":
            body = '<script>var links={"hls4":"https://media.example.com/fst.txt"}; player({sources:[{file:links.hls4,type:"hls"}]});</script>'
        elif name == "VAS":
            body = '<script>fetch("/api/stream")</script>'
        elif name == "VOE":
            data = base64.b64encode(json.dumps({"source": "https://media.example.com/voe.m3u8"}).encode()).decode()[::-1]
            shifted = ''.join(chr(ord(char) + 3) for char in data)
            encoded = codecs.encode(base64.b64encode(shifted.encode()).decode(), 'rot13')
            body = '<script type="application/json">' + json.dumps([encoded]) + '</script>'
        elif name == "TV":
            body = 'var urlPlay="https://media.example.com/tv.m3u8";'
        else:
            body = "getElementById('robotlink').innerHTML = '//' + ('xxxmedia.example.com/get_video?id=fixture').substring(3);" if MODE != "supjav-all-failed" else "unavailable"
    elif parsed.hostname == "vas.example.com" and parsed.path == "/api/stream":
        assert method.upper() == "POST" and kwargs.get("json") == {"filecode": "VAS", "device": "web", "codecs": []}
        body = json.dumps({"streaming_url": "https://media.example.com/vas.m3u8"})
    elif parsed.path == "/redirect-fixture":
        body = "intermediate-body-must-not-mix"
        status, headers["Location"] = 302, "https://media.example.com/final-fixture"
    elif parsed.path == "/final-fixture":
        body = "final-body-only"
    elif parsed.path.startswith("/api/videos/"):
        assert method.upper() == "POST" and kwargs.get("json") == {} and not session.cookies
        assert not kwargs.get("cookies")
        assert not any(key.lower() in {"cookie", "authorization"} for key in kwargs["headers"])
        data = {"id": 42, "ep": 3, "manifest_method": "GET", "streams": {"main": "https://media.example.com/hg-master.m3u8?sig=PRIVATE-UAV-SIGNATURE"}, "cdn": {"m3u8Enabled": True, "otherEnabled": False, "authKey": "x-cdn-auth", "authValue": "PRIVATE-UAV-CDN", "app": "150"}}
        if MODE in {"nas-private-ipv4", "nas-private-ipv6"}:
            origin: str = "127.0.0.1:8443" if MODE == "nas-private-ipv4" else "[fd00::10]:9443"
            data["streams"]["main"] = f"https://{origin}/hg-master.m3u8?sig=PRIVATE-UAV-SIGNATURE"
        if MODE == "playback-identity":
            data["ep"] = 1
        if MODE == "playback-flags":
            data["cdn"]["otherEnabled"] = "true"
        if MODE == "playback-cdn-invalid":
            data["cdn"]["authKey"] = "unsupported"
        if MODE == "playback-no-hls":
            data["streams"]["main"] = "https://media.example.com/direct.mp4"
        body = json.dumps({"code": 200, "data": data})
        if MODE == "playback-invalid-json":
            body = "upstream-non-json-private-body"
        if MODE == "playback-refused":
            status, body = 403, "upstream-private-refusal"
        if MODE == "playback-state":
            body = '{"code":400}'
        if MODE == "playback-redirect":
            status, headers["Location"] = 302, "https://media.example.com/forbidden-playback-redirect"
    elif MODE in {"jable-cdn-browser", "jable-cdn-refused"} and parsed.hostname == "media.example.com" and (not kwargs.get("content_callback") or MODE == "jable-cdn-refused"):
        status, body = 403, "forbidden"
    elif parsed.hostname in {"media.example.com", "variant.example.com", "127.0.0.1", "fd00::10"}:
        if "master" in parsed.path:
            variant = 'https://variant.example.com/media.m3u8' if parsed.path.startswith('/hg-') else 'media.m3u8'
            if MODE in {"nas-private-ipv4", "nas-private-ipv6"}:
                variant = 'https://[fd00::10]:9443/media.m3u8' if MODE == "nas-private-ipv4" else 'https://127.0.0.1:8443/media.m3u8'
            body = '#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=100000\n' + variant + '\n'
            if MODE == "quality":
                body = '#EXTM3U\n' + ''.join(f'#EXT-X-STREAM-INF:BANDWIDTH={height * 1000},RESOLUTION={height * 2}x{height}\nq-{height}.m3u8\n' for height in (360, 480, 720, 1080))
        else:
            body = '#EXTM3U\n#EXT-X-TARGETDURATION:1\n#EXTINF:1,\nsegment.ts\n' + ('' if MODE == "live" else '#EXT-X-ENDLIST\n')
            if MODE in {"supjav-direct", "supjav-all-failed"} or MODE == "supjav-fallback" and parsed.path == "/evs.m3u8":
                body = "unsupported provider media"
            elif MODE == "supjav-byterange":
                body = body.replace('#EXTINF', '#EXT-X-BYTERANGE:188@0\n#EXTINF')
            elif MODE == "supjav-aes":
                body = body.replace('#EXTINF', '#EXT-X-KEY:METHOD=AES-128,URI="media.key",IV=0x1\n#EXTINF')
            if MODE == "gap":
                body = body.replace('#EXTINF', '#EXT-X-GAP\n#EXTINF')
            elif MODE == "parts":
                body = body.replace('#EXTINF', '#EXT-X-PART:DURATION=0.5,URI="part.ts"\n#EXTINF')
            elif MODE == "drm":
                body = body.replace('#EXTINF', '#EXT-X-KEY:METHOD=SAMPLE-AES,URI="media.key"\n#EXTINF')
            elif MODE == "keyformat":
                body = body.replace('#EXTINF', '#EXT-X-KEY:METHOD=AES-128,URI="media.key",KEYFORMAT="unsupported"\n#EXTINF')
            elif MODE == "init":
                body = body.replace('#EXTINF', '#EXT-X-MAP:URI="init.mp4"\n#EXTINF')
            elif MODE in {"skip", "server-control", "part-inf", "preload-hint", "rendition-report", "session-key", "content-steering", "external-audio", "unknown-tag"}:
                tag = {"skip": '#EXT-X-SKIP:SKIPPED-SEGMENTS=5', "server-control": '#EXT-X-SERVER-CONTROL:CAN-SKIP-UNTIL=12', "part-inf": '#EXT-X-PART-INF:PART-TARGET=0.5', "preload-hint": '#EXT-X-PRELOAD-HINT:TYPE=PART,URI="next.ts"', "rendition-report": '#EXT-X-RENDITION-REPORT:URI="other.m3u8"', "session-key": '#EXT-X-SESSION-KEY:METHOD=AES-128,URI="key.bin"', "content-steering": '#EXT-X-CONTENT-STEERING:SERVER-URI="steering.json"', "external-audio": '#EXT-X-MEDIA:TYPE=AUDIO,GROUP-ID="audio",URI="audio.m3u8"', "unknown-tag": '#EXT-X-UNREVIEWED:VALUE=1'}[MODE]
                body = body.replace('#EXTINF', tag + '\n#EXTINF')
            elif MODE == "http-segment":
                body = body.replace('segment.ts', 'http://media.example.com/segment.ts')
    elif search_page and MODE == "broken":
        body = '<html><body>unexpected upstream layout</body></html>'
    elif search_page and MODE == "empty":
        body = '<main><section class="hg-list-page"></section></main>' if site == "huangguo" else '<body class="search-no-results"><section class="no-results">Nothing found</section></body>' if site in {"missav", "supjav"} else '<main class="container grid"><div id="list_videos_common_videos_list">No videos found</div></main>'
    elif search_page and site == "supjav":
        assert parsed.path == "/page/2/" and query.get("s") == ["fixture"]
        body = '<div class="post"><a href="https://supjav.com/zh/123.html" title="测试视频">测试视频</a></div><a href="/page/3/?s=fixture">next</a>'
        if MODE == "supjav-wrong-page":
            body = body.replace('/page/3/?s=fixture', '/page/3/?s=other')
        elif MODE == "supjav-legacy-page":
            body = body.replace('/page/3/?s=fixture', '?s=fixture&page=3')
        elif MODE == "supjav-fragment-page":
            body = body.replace('/page/3/?s=fixture', '/page/3/?s=fixture#other')
    elif search_page and site == "huangguo":
        body = huangguo_fixture(parsed.path)
    elif search_page and site == "jable":
        assert query.get("from") == ["2"]
        body = '<div id="list_videos_common_videos_list"><div class="video-img-box"><div class="detail"><h6><a href="https://jable.tv/videos/test-123/">测试视频</a></h6></div><span class="label">01:02</span></div></div><a href="?q=fixture&from=3">next</a>'
    elif search_page and site == "missav":
        assert query.get("page") == ["2"]
        body = '<div class="thumbnail"><a href="https://missav.ai/en/test-123"><img alt="测试视频"></a></div><a href="?page=3">next</a>'
        if MODE in {"missav-dynamic", "missav-dynamic-with-card"}:
            # 客户端推荐占位和隐藏空态不能伪装成服务端可用的搜索结果。
            shell = '<h1>Search result of fixture</h1><div x-init="recombee.SearchItems"><template x-for="item in recommendItems"><div class="thumbnail"><a href="/en/test-456">占位结果</a></div></template><div class="no-results" x-show="loaded">Nothing found</div></div>'
            body = shell + body if MODE == "missav-dynamic-with-card" else shell
    elif search_page:
        assert query.get("page") == ["2"]
        body = '<div class="video-item-container"><a class="video-link" href="/watch?v=123"></a><div class="title">测试视频</div><div class="duration">01:02</div></div><a href="?query=fixture&page=3">next</a>'
    elif site == "supjav":
        names = [MODE.removeprefix("supjav-only-")] if MODE.startswith("supjav-only-") else ["EVS", "FST", "VAS", "LUC", "VOE", "TV", "ST"]
        if MODE == "supjav-byterange":
            names = ["EVS"]
        body = '<h1>测试视频</h1>' + ''.join(f'<a class="btn-server" data-link="{name}">{name}</a>' for name in names)
    elif site == "huangguo":
        body = huangguo_fixture(parsed.path)
    elif site == "hanime1" and parsed.path == "/":
        body = '<html><body>home</body></html>'
    elif site == "hanime1":
        body = '<html><head><meta property="og:title" content="测试视频"></head><body><h3 class="video-details-wrapper">测试视频</h3><video><source src="https://media.example.com/video-1080p.mp4"></video></body></html>'
    else:
        body = '<meta property="og:title" content="测试视频"><meta property="og:image" content="https://media.example.com/image.jpg"><script>var source="https://media.example.com/master.m3u8";</script>'
        if site == "missav":
            body = body.replace('var source="https://media.example.com/master.m3u8";', "eval(function(p,a,c,k,e,d){}('source=https://media.example.com/master.m3u8',36,0,''.split('|')))")
    content = body.encode("utf-8")
    if kwargs.get("content_callback"):
        from curl_cffi.requests import Response
        response = Response()
    else:
        response = requests.Response()
    assert method.upper() == "GET" or parsed.path.startswith("/api/videos/") or parsed.path in {"/api/stream", "/sixvideo/video/relatePage"}
    response.status_code = status
    response.url = url
    response.encoding = "utf-8"
    response.headers = headers
    response.raw = io.BytesIO(content)
    if kwargs.get("content_callback"):
        kwargs["content_callback"](content)
        response.content = b""
    return response


def huangguo_pagination_checks(namespace: dict[str, Any], modules: dict[str, Any], responses: list[Any]) -> dict[str, int]:
    """核验超过100集的可达分页、真实续页、工作预算和具体脱敏诊断。"""
    global MODE
    browser = modules["huangguo"].HuangguoBrowser
    bridge_globals: dict[str, Any] = namespace["search_huangguo"].__globals__
    counts: dict[str, int] = {"boundedPages": 0, "rejectedNextLinks": 0, "budgets": 0, "diagnostics": 0}
    try:
        for mode, expected in (("huangguo-long-series", [f"huangguo-42-ep-{number}" for number in range(1, 151)]), ("huangguo-cross-series", [f"huangguo-{series}-ep-{number}" for series in (42, 43) for number in range(1, 61)]), ("huangguo-cross-listing", [f"huangguo-{series}-ep-{number}" for series in (42, 43) for number in range(1, 61)])):
            MODE = mode
            selected: list[str] = []
            for page in (1, 2, 3):
                browser.clear_metadata_cache()
                output: dict[str, Any] = namespace["search"]({"site": "huangguo", "query": "fixture", "page": page}, modules, responses)
                assert output["page"] == page and len(output["items"]) <= 100
                assert output["hasNext"] == (page == 1)
                selected.extend(item["videoId"] for item in output["items"])
                assert "://" not in json.dumps(output)
                counts["boundedPages"] += 1
            assert selected == expected and len(selected) == len(set(selected)), "后续实际单集不得重复或丢失"
        MODE = "huangguo-cross-listing"
        browser.clear_metadata_cache()
        previous_series: int = bridge_globals["HUANGGUO_MAX_SERIES"]
        bridge_globals["HUANGGUO_MAX_SERIES"] = 2
        try:
            numeric: dict[str, Any] = namespace["search"]({"site": "huangguo", "query": "42", "page": 2}, modules, responses)
        finally:
            bridge_globals["HUANGGUO_MAX_SERIES"] = previous_series
        assert len(numeric["items"]) == 20 and not numeric["hasNext"], "数字关键词不能当作上游页码"
        assert bridge_globals["HUANGGUO_SEARCH_DEADLINE"] is None, "搜索结束须恢复操作域截止时间"
        counts["boundedPages"] += 1
        MODE = "huangguo-empty-next"
        browser.clear_metadata_cache()
        exact: dict[str, Any] = namespace["search"]({"site": "huangguo", "query": "fixture", "page": 1}, modules, responses)
        assert len(exact["items"]) == 100 and not exact["hasNext"], "恰100条不能由数量推测更多"
        counts["boundedPages"] += 1
        for choice in ("query", "skip", "origin", "http", "fragment", "params", "port", "bad-port", "credentials"):
            MODE = "huangguo-invalid-next-" + choice
            browser.clear_metadata_cache()
            start: int = len(CALLS)
            output = namespace["search"]({"site": "huangguo", "query": "fixture", "page": 1}, modules, responses)
            assert len(output["items"]) == 2 and not output["hasNext"]
            assert sum("/search/video/" in call["url"] for call in CALLS[start:]) == 1
            counts["rejectedNextLinks"] += 1
        for mode, marker in (("huangguo-repeat-listings", "列表页"), ("huangguo-series-budget", "作品过多"), ("huangguo-too-many-episodes", "当前集数预算")):
            MODE = mode
            browser.clear_metadata_cache()
            start = len(CALLS)
            try:
                namespace["search"]({"site": "huangguo", "query": "fixture", "page": 1}, modules, responses)
                raise AssertionError("黄果搜索突破实际工作上限")
            except ValueError as error:
                assert marker in str(error) and "通用" not in str(error) and len(str(error).encode()) <= 240
            if mode == "huangguo-repeat-listings":
                assert sum("/search/video/" in call["url"] for call in CALLS[start:]) == 10
                assert sum("/video/42/" in call["url"] for call in CALLS[start:]) == 1, "重复作品不能反复展开"
            counts["budgets"] += 1
        for key, value, mode, page, marker in (("HUANGGUO_MAX_EPISODES", 110, "huangguo-cross-series", 2, "分集超过"), ("HUANGGUO_SEARCH_SECONDS", -1, "normal", 1, "超时"), ("HUANGGUO_MAX_EPISODES", 5000, "normal", 51, "页数超过")):
            previous: Any = bridge_globals[key]
            bridge_globals[key] = value
            MODE = mode
            browser.clear_metadata_cache()
            start = len(CALLS)
            try:
                try:
                    namespace["search"]({"site": "huangguo", "query": "fixture", "page": page}, modules, responses)
                    raise AssertionError("黄果预算或共享截止时间被忽略")
                except ValueError as error:
                    assert marker in str(error) and len(str(error).encode()) <= 240
                if key == "HUANGGUO_SEARCH_SECONDS" or page == 51:
                    assert len(CALLS) == start, "超时或过深页必须在联网前拒绝"
                counts["budgets"] += 1
            finally:
                bridge_globals[key] = previous
        MODE = "normal"
        browser.clear_metadata_cache()
        previous_seconds: int = bridge_globals["HUANGGUO_SEARCH_SECONDS"]
        bridge_globals["HUANGGUO_SEARCH_SECONDS"] = 0.5
        start = len(CALLS)
        try:
            output = namespace["search"]({"site": "huangguo", "query": "fixture", "page": 1}, modules, responses)
            assert len(output["items"]) == 2
            assert CALLS[start:] and all(0 < call["timeout"] <= 0.5 for call in CALLS[start:]), "传输必须保留更短的搜索截止余量"
            assert bridge_globals["HUANGGUO_SEARCH_DEADLINE"] is None
            counts["budgets"] += 1
        finally:
            bridge_globals["HUANGGUO_SEARCH_SECONDS"] = previous_seconds
        errors: tuple[tuple[Exception, str], ...] = ((ValueError("Huangguo listing layout is unrecognized"), "HG-S001"), (ValueError("Huangguo listing exceeds the series safety limit"), "HG-S002"), (ValueError("Huangguo episode list exceeds the safety limit"), "HG-S003"), (ValueError("Huangguo public episode metadata is invalid"), "HG-S004"), (ValueError("Huangguo has no public playable episode links"), "HG-S005"), (ValueError("Huangguo page exceeds metadata limit"), "HG-S006"), (ValueError("Huangguo requires a public HTTPS destination"), "HG-S007"), (ValueError("Huangguo destination could not be verified"), "HG-S008"), (RuntimeError("Huangguo TLS verification failed"), "HG-S009"), (RuntimeError("Huangguo public request failed"), "HG-S010"), (RuntimeError("Huangguo public access was refused (HTTP 403)"), "HTTP 403"), (RuntimeError("Huangguo requires manual public-site verification"), "HG-S011"), (ValueError("Unsupported Huangguo page redirect"), "HG-S012"), (ValueError("Huangguo returned an invalid redirect"), "HG-S013"), (ValueError("Huangguo redirect limit exceeded"), "HG-S014"), (ValueError("Unsupported Huangguo episode URL"), "HG-S015"), (TimeoutError("private timeout"), "HG-S016"), (ConnectionError("https://private.example.com?token=secret"), "HG-S017"), (json.JSONDecodeError("private", "", 0), "HG-S018"), (ValueError("Huangguo page unavailable (HTTP 503)"), "HG-S019"), (ValueError("黄果路径 /private-state/token=secret"), "HG-S021"))
        for error, marker in errors:
            diagnostic: str = namespace["huangguo_search_error"](error, "listing")
            assert marker in diagnostic and len(diagnostic.encode()) <= 240
            assert namespace["safe_bridge_error"](ValueError(diagnostic)) == diagnostic
            assert not any(private in diagnostic for private in ("private", "secret", "://", "返回格式不正确", "视频资源无效或当前格式不受支持"))
            counts["diagnostics"] += 1
        for error, stage, marker in ((modules["huangguo"].HuangguoTransientError(), "listing", "HG-S020"), (modules["huangguo"].HuangguoTransientError(429), "listing", "HTTP 429"), (RuntimeError("private"), "episodes", "HG-S022"), (RuntimeError("private"), "pagination", "HG-S023"), (ValueError("站点响应超过限制"), "listing", "HG-S006")):
            diagnostic = namespace["huangguo_search_error"](error, stage)
            assert marker in diagnostic and len(diagnostic.encode()) <= 240
            assert namespace["safe_bridge_error"](ValueError(diagnostic)) == diagnostic
            assert "private" not in diagnostic
            counts["diagnostics"] += 1
        previous_page: Any = modules["huangguo"]._page_soup

        def unknown_page(url: str) -> Any:
            """模拟未知结构并确认原异常正文不会穿透搜索诊断边界。"""
            raise RuntimeError("https://private.example.com?token=secret")

        modules["huangguo"]._page_soup = unknown_page
        try:
            try:
                namespace["search"]({"site": "huangguo", "query": "fixture", "page": 1}, modules, responses)
                raise AssertionError("未知错误未被搜索阶段隔离")
            except ValueError as error:
                assert "HG-S021" in str(error) and "private" not in str(error)
                counts["diagnostics"] += 1
        finally:
            modules["huangguo"]._page_soup = previous_page
        return counts
    finally:
        MODE = "normal"
        browser.clear_metadata_cache()


def huangguo_resolve_diagnostic_checks(namespace: dict[str, Any], modules: dict[str, Any]) -> dict[str, int]:
    """经真实单集解析与媒体校验验证具体失败，并阻止未知异常正文泄漏。"""
    global MODE
    counts: dict[str, int] = {"actualFailures": 0, "stageDiagnostics": 0}
    try:
        for mode, marker in (("playback-redirect", "HG-R037"), ("playback-identity", "HG-R007"), ("playback-flags", "HG-R009"), ("playback-cdn-invalid", "HG-R012"), ("playback-no-hls", "HG-R010"), ("playback-invalid-json", "HG-R005"), ("playback-refused", "HG-R003"), ("playback-state", "HG-R006"), ("huangguo-bad-episode-data", "HG-R001"), ("huangguo-private-player", "HG-R002"), ("huangguo-empty-title", "HG-R011"), ("init", "HG-R030"), ("live", "HG-R025"), ("gap", "HG-R023"), ("skip", "HG-R023"), ("drm", "HG-R027"), ("keyformat", "HG-R028"), ("http-segment", "HG-R020")):
            MODE = mode
            try:
                namespace["resolve"]({"site": "huangguo", "videoId": "huangguo-42-ep-3"}, modules)
                raise AssertionError("黄果故障未能按实际解析分支拒绝：" + mode)
            except ValueError as error:
                diagnostic: str = str(error)
                assert marker in diagnostic and len(diagnostic.encode()) <= 240, diagnostic
                assert namespace["safe_bridge_error"](error) == diagnostic
                assert not any(private in diagnostic for private in ("private", "://", "视频不可用或解析失败", "视频资源无效或当前格式不受支持"))
                counts["actualFailures"] += 1
        for stage, marker in (("preparing", "HG-R038"), ("metadata", "HG-R039"), ("manifest", "HG-R040"), ("result", "HG-R041")):
            diagnostic = namespace["huangguo_resolve_error"](RuntimeError("https://private.example.com?token=secret"), stage)
            assert marker in diagnostic and namespace["safe_bridge_error"](ValueError(diagnostic)) == diagnostic
            assert len(diagnostic.encode()) <= 240 and "private" not in diagnostic
            counts["stageDiagnostics"] += 1
        for error, marker in ((TimeoutError("private"), "HG-R035"), (ConnectionError("private"), "HG-R036"), (UnicodeDecodeError("utf-8", b"\xff", 0, 1, "private"), "HG-R034"), (modules["huangguo"].HuangguoTransientError(), "HG-R054"), (modules["huangguo"].HuangguoTransientError(429), "HTTP 429"), (ValueError("媒体清单请求被来源拒绝（HTTP 403），请检查站点或镜像是否可用"), "HG-R033")):
            diagnostic = namespace["huangguo_resolve_error"](error, "manifest")
            assert marker in diagnostic and namespace["safe_bridge_error"](ValueError(diagnostic)) == diagnostic
            assert len(diagnostic.encode()) <= 240 and "private" not in diagnostic
            counts["stageDiagnostics"] += 1
        return counts
    finally:
        MODE = "normal"


def bridge_checks() -> dict[str, Any]:
    """核验真实隔离探测、五站搜索/详情、明确空结果与坏页失败。"""
    global MODE
    import requests
    from curl_cffi import requests as curl_requests
    from uav_downloader.core import config
    from uav_downloader.sites import jabletv, missav, hanime1, huangguo, supjav
    from uav_downloader.sites.base import MirrorsBlockedError

    source = ROOT / "internal/collectionworker/uav_bridge.py"
    from fixed_bridge import fixed_bridge_program
    program: str = fixed_bridge_program(source if isinstance(source, str) else source.read_text(encoding="utf-8"))
    assert len(program) < 24000, "固定桥接程序必须为Windows命令行保留解释器路径空间"
    probe = subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", "-c", program], input=b'{"action":"probe"}', capture_output=True, cwd=BASE, timeout=20, check=True)
    assert json.loads(probe.stdout) == {
        "version": "3.8.8",
        "commit": "cf41621c10555786632c2d95eb97d7059677ce47",
        "protocolVersion": 1,
    } and not probe.stderr
    for private in (False, True, 0, 1, "true", None, [], {}):
        probe = subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", "-c", program], input=json.dumps({"action": "probe", "allowPrivate": private}).encode(), capture_output=True, cwd=BASE, timeout=20)
        assert not probe.stderr
        assert ("version" in json.loads(probe.stdout)) == (type(private) is bool), "私网授权仅接受精确布尔类型"
    namespace = runpy.run_path(str(source), run_name="uav_offline_verification")
    namespace["configure_huangguo"](huangguo)
    original_request = requests.sessions.Session.request
    original_curl = curl_requests.Session.request
    original_socket = socket.socket.connect
    original_dns = socket.getaddrinfo
    requests.sessions.Session.request = transport
    curl_requests.Session.request = transport
    socket.socket.connect = deny_network
    socket.getaddrinfo = fixture_dns
    modules = {"jable": jabletv, "missav": missav, "hanime1": hanime1, "huangguo": huangguo, "supjav": supjav}
    counts = {"diagnostic": 0, "search": 0, "resolve": 0, "empty": 0, "bad": 0, "transportRedirect": 0, "supjavProvider": 0, "supjavFallback": 0, "supjavPagination": 0, "supjavInput": 0}
    try:
        safe_bridge_error = namespace["safe_bridge_error"]
        assert safe_bridge_error(ValueError("视频站点拒绝了当前视频编号")) == "视频站点拒绝了当前视频编号"
        counts["diagnostic"] += 1
        unsafe_diagnostic: str = safe_bridge_error(ValueError("视频详情失败，位置 /private-state/token=fixture-secret"))
        assert "/private-state/" not in unsafe_diagnostic and "fixture-secret" not in unsafe_diagnostic
        counts["diagnostic"] += 1
        controlled_diagnostic: str = safe_bridge_error(ValueError("视频详情失败\x1b[31m"))
        assert "\x1b" not in controlled_diagnostic
        counts["diagnostic"] += 1
        assert safe_bridge_error(TimeoutError("fixture timeout")) == "视频站点或媒体资源请求超时"
        counts["diagnostic"] += 1
        blocked_diagnostic: str = safe_bridge_error(MirrorsBlockedError("https://fixture.invalid/private"))
        assert blocked_diagnostic == "视频站点要求浏览器验证或拒绝当前访问，请配置该站点的有效会话后重试"
        assert len(blocked_diagnostic.encode("utf-8")) <= 240 and "://" not in blocked_diagnostic
        counts["diagnostic"] += 1
        responses = namespace["install_transport"]("http://worker:fixture@127.0.0.1:12345", config)
        for site in modules:
            MODE = "normal"
            huangguo.HuangguoBrowser.clear_metadata_cache()
            result = namespace["search"]({"site": site, "query": "fixture", "page": 1 if site == "huangguo" else 2}, modules, responses)
            assert len(result["items"]) == (2 if site == "huangguo" else 1) and result["hasNext"] == (site != "huangguo") and "://" not in json.dumps(result, ensure_ascii=False)
            if site == "huangguo":
                assert [item["videoId"] for item in result["items"]] == ["huangguo-42-ep-1", "huangguo-42-ep-3"]
            counts["search"] += 1
            resolved = namespace["resolve"]({"site": site, "videoId": "huangguo-42-ep-3" if site == "huangguo" else "123" if site in {"hanime1", "supjav"} else "test-123"}, modules)
            assert resolved["mediaUrl"].startswith("https://variant.example.com/" if site == "huangguo" else "https://media.example.com/")
            assert bool(resolved["manifest"]) == (site != "hanime1")
            if site == "huangguo":
                assert resolved["cdn"]["origin"] == "https://media.example.com" and resolved["cdn"]["other"] is False
                origin_call = next(call for call in CALLS if "/hg-master" in call["url"])
                variant_call = next(call for call in CALLS if "variant.example.com" in call["url"])
                assert origin_call["headers"].get("x-cdn-auth") == "PRIVATE-UAV-CDN"
                assert "x-cdn-auth" not in variant_call["headers"]
                assert "x-cdn-auth" not in resolved["headers"]
            counts["resolve"] += 1
            MODE = "empty"
            empty = namespace["search"]({"site": site, "query": "fixture", "page": 2}, modules, responses)
            assert empty["items"] == [] and not empty["hasNext"]
            counts["empty"] += 1
            MODE = "broken"
            try:
                namespace["search"]({"site": site, "query": "fixture", "page": 2}, modules, responses)
                raise AssertionError("坏页被错误接受")
            except (ValueError, RuntimeError):
                counts["bad"] += 1
        with_card = {"site": "missav", "query": "fixture", "page": 2}
        MODE = "missav-dynamic-with-card"
        assert [item["videoId"] for item in namespace["search"](with_card, modules, responses)["items"]] == ["test-123"]
        MODE = "missav-dynamic"
        try:
            namespace["search"](with_card, modules, responses)
        except RuntimeError as error:
            assert "JavaScript-only" in str(error)
        else:
            raise AssertionError("MissAV动态占位页被当作已完成搜索")
        counts["missavDynamicListing"] = 2
        for category in ("fc2", "FC2", "1pondo", "1PONDO"):
            assert not namespace["valid_id"]("missav", category)
        assert namespace["valid_id"]("missav", "fc2-123")
        counts["missavID"] = 5
        for index, provider in enumerate(("EVS", "FST", "VAS", "LUC", "VOE", "TV", "ST")):
            MODE = "supjav-only-" + provider
            resolved = namespace["resolve"]({"site": "supjav", "videoId": "123"}, modules)
            assert resolved["sourceIndex"] == index and bool(resolved["manifest"]) == (provider != "ST")
            assert resolved["headers"]["Referer"] == ("https://supjav.com/" if provider == "TV" else f"https://{provider.lower()}.example.com/e/{provider}")
            if provider == "FST":
                assert resolved["mediaUrl"].endswith("fst.txt")
            counts["supjavProvider"] += 1
        for MODE, expected in (("supjav-fallback", 1), ("supjav-direct", 6), ("supjav-aes", 0)):
            resolved = namespace["resolve"]({"site": "supjav", "videoId": "123"}, modules)
            assert resolved["sourceIndex"] == expected
            if MODE == "supjav-aes":
                assert "METHOD=AES-128" in resolved["manifest"]
            counts["supjavFallback"] += 1
        MODE = "normal"
        for offset in range(7):
            resolved = namespace["resolve"]({"site": "supjav", "videoId": "123", "sourceOffset": offset}, modules)
            assert resolved["sourceIndex"] == offset
            counts["supjavFallback"] += 1
        for MODE in ("supjav-all-failed", "supjav-byterange"):
            try:
                namespace["resolve"]({"site": "supjav", "videoId": "123"}, modules)
                raise AssertionError("SupJav坏线路或字节范围被接受")
            except ValueError:
                counts["bad"] += 1
        for MODE in ("supjav-wrong-page", "supjav-legacy-page", "supjav-fragment-page"):
            result = namespace["search"]({"site": "supjav", "query": "fixture", "page": 2}, modules, responses)
            assert not result["hasNext"]
            counts["supjavPagination"] += 1
        for offset in (-1, 7, True, "1", None):
            try:
                namespace["resolve"]({"site": "supjav", "videoId": "123", "sourceOffset": offset}, modules)
                raise AssertionError("SupJav异常线路偏移被接受")
            except ValueError:
                counts["supjavInput"] += 1
        for site in ("jable", "missav", "hanime1", "huangguo"):
            try:
                namespace["resolve"]({"site": site, "videoId": "123", "sourceOffset": 0}, modules)
                raise AssertionError("其它站点显式线路偏移被接受")
            except ValueError:
                counts["supjavInput"] += 1
        for video_id in ("0", "01", "1234567890123", "-1", "123.html"):
            assert not namespace["valid_id"]("supjav", video_id)
            counts["supjavInput"] += 1
        for video_id in ("1", "123456789012"):
            assert namespace["valid_id"]("supjav", video_id)
            assert namespace["canonical_url"]("supjav", video_id) == "https://supjav.com/" + video_id + ".html"
            counts["supjavInput"] += 1
        assert namespace["item_id"]("supjav", "https://supjav.com/ja/123.html") == "123"
        for invalid_url in ("https://supjav.com/123.html?token=private", "https://supjav.com/category/123.html", "https://foreign.example.com/123.html"):
            try:
                namespace["item_id"]("supjav", invalid_url)
                raise AssertionError("SupJav异常链接被接受")
            except ValueError:
                counts["bad"] += 1
        for MODE in ("live", "gap", "parts", "drm", "keyformat", "skip", "server-control", "part-inf", "preload-hint", "rendition-report", "session-key", "content-steering", "external-audio", "unknown-tag", "http-segment"):
            try:
                namespace["resolve_manifest"]("https://media.example.com/media.m3u8", {})
                raise AssertionError("不完整或非标准清单被错误接受：" + MODE)
            except ValueError:
                counts["bad"] += 1
        counts["huangguoResolve"] = huangguo_resolve_diagnostic_checks(namespace, modules)
        assert not any("forbidden-playback-redirect" in call["url"] for call in CALLS)
        counts["huangguoPagination"] = huangguo_pagination_checks(namespace, modules, responses)
        MODE = "normal"
        for session in (requests.Session(), curl_requests.Session()):
            assert session.get("https://media.example.com/redirect-fixture").content == b"final-body-only"
            assert session.get("https://media.example.com/redirect-fixture", allow_redirects=False).status_code == 302
            session.close()
            counts["transportRedirect"] += 1
        for site, invalid in (("jable", "../x"), ("missav", "dm123"), ("missav", "DM123"), ("missav", "new"), ("hanime1", "01"), ("huangguo", "42"), ("huangguo", "huangguo-42-ep-0"), ("huangguo", "huangguo-42-ep-2147483648")):
            assert not namespace["valid_id"](site, invalid)
        assert CALLS
        counts["privateNetwork"] = private_network_checks(namespace, modules, config)
        counts["bootstrapCharacters"] = len(program)
        counts["privateEnvelopeTypes"] = 8
        counts["access"] = access_checks(namespace, modules, config)
        counts["cookieScope"] = cookie_scope_checks(namespace, config, original_request)
    finally:
        requests.sessions.Session.request = original_request
        curl_requests.Session.request = original_curl
        socket.socket.connect = original_socket
        socket.getaddrinfo = original_dns
    counts["cookieWire"] = cookie_wire_checks(namespace, config)
    return counts


def private_network_checks(namespace: dict[str, Any], modules: dict[str, Any], config: Any) -> dict[str, int]:
    """用真实黄果解析器验证授权媒体端口、代理强制使用及默认策略恢复。"""
    global MODE
    import requests
    from curl_cffi import requests as curl_requests

    module: Any = modules["huangguo"]
    configure: Any = namespace["configure_network"]
    saved: dict[str, Any] = {name: getattr(module, name) for name in ("_parts", "_public_https_url", "_verify_public_destination")}
    counts: dict[str, int] = {"defaultDenied": 0, "authorizedSyntax": 0, "invalidSyntax": 0, "fixedEntry": 0, "privateResolve": 0, "restored": 0}
    valid: tuple[str, ...] = ("https://127.0.0.1:8443/media.m3u8", "https://10.0.0.2:8080/media.m3u8", "https://[fd00::10]:9443/media.m3u8", "https://nas.local:5001/media.m3u8")
    original_dns: Any = socket.getaddrinfo
    try:
        configure(False, module)
        for value in valid:
            assert not module._public_https_url(value)
            try:
                namespace["http_url"](value)
                raise AssertionError("默认策略接受了自定义媒体端口")
            except ValueError:
                counts["defaultDenied"] += 1
        configure(True, module)
        socket.getaddrinfo = deny_network
        for value in valid:
            assert namespace["http_url"](value) == value and module._public_https_url(value)
            module._verify_public_destination(value)
            counts["authorizedSyntax"] += 1
        for value in ("http://127.0.0.1:8080/media.m3u8", "https://127.0.0.1:0/media.m3u8", "https://127.0.0.1:65536/media.m3u8", "https://nas.local:bad/media.m3u8", "https://user:secret@nas.local/media.m3u8", "https://@nas.local/media.m3u8", "https://nas.local/media.m3u8#secret", "https://nas.local\\media.m3u8", "https://nas.local/\tmedia.m3u8", "file:///private/media.m3u8"):
            assert not module._public_https_url(value), "授权不能放宽HTTPS媒体语法"
            counts["invalidSyntax"] += 1
        for MODE, origin, target in (("nas-private-ipv4", "https://127.0.0.1:8443", "https://[fd00::10]:9443"), ("nas-private-ipv6", "https://[fd00::10]:9443", "https://127.0.0.1:8443")):
            CALLS.clear()
            requests.sessions.Session.request = transport
            curl_requests.Session.request = transport
            namespace["install_transport"]("http://worker:fixture@127.0.0.1:12345", config, site="huangguo")
            module.HuangguoBrowser.clear_metadata_cache()
            result: dict[str, Any] = namespace["resolve"]({"site": "huangguo", "videoId": "huangguo-42-ep-3"}, modules)
            assert result["cdn"]["origin"] == origin and result["mediaUrl"] == target + "/media.m3u8"
            master_call: dict[str, Any] = next(call for call in CALLS if "hg-master" in call["url"])
            variant_call: dict[str, Any] = next(call for call in CALLS if call["url"] == target + "/media.m3u8")
            assert master_call["headers"].get("x-cdn-auth") == "PRIVATE-UAV-CDN"
            assert "x-cdn-auth" not in variant_call["headers"] and "x-cdn-auth" not in result["headers"]
            counts["privateResolve"] += 1
        for value in ("https://huangguoai.com:8443/video/42/ep-3/", "https://nas.local/video/42/ep-3/"):
            try:
                namespace["item_id"]("huangguo", value)
                raise AssertionError("私网授权扩大了固定站点入口")
            except ValueError:
                counts["fixedEntry"] += 1
        for stack in (requests, curl_requests):
            before: int = len(CALLS)
            with stack.Session() as session:
                try:
                    session.get("https://huangguoai.com:8443/video/42/ep-3/")
                    raise AssertionError("授权后的传输接受了固定站点自定义端口")
                except ValueError:
                    counts["fixedEntry"] += 1
            assert len(CALLS) == before
        configure(False, module)
        assert all(getattr(module, name) is original for name, original in saved.items())
        for value in valid:
            assert not module._public_https_url(value)
            counts["restored"] += 1
        socket.getaddrinfo = fixture_dns
        MODE = "normal"
        module._verify_public_destination("https://media.example.com/media.m3u8")
        MODE = "nas-private-dns"
        try:
            module._verify_public_destination("https://media.example.com/media.m3u8")
            raise AssertionError("恢复默认后仍接受私网DNS答案")
        except ValueError:
            counts["restored"] += 1
    finally:
        MODE = "normal"
        socket.getaddrinfo = original_dns
        configure(False, module)
    return counts


def access_checks(namespace: dict[str, Any], modules: dict[str, Any], config: Any) -> dict[str, int]:
    """核验固定解析器的认证隔离、手动选择、画质和全部兼容站点。"""
    global MODE
    import requests
    from curl_cffi import requests as curl_requests

    counts = {"scopedStacks": 0, "anonymousStacks": 0, "authenticatedSearch": 0, "authenticatedResolve": 0, "authRejected": 0, "mirror": 0, "manualRoute": 0, "quality": 0, "legacy": 0, "legacyRejected": 0, "optionRejected": 0}
    saved_mirrors = {key: list(value) for key, value in config.MIRRORS.items()}
    saved_overrides = dict(config.CF_OVERRIDES)
    bridge_globals = namespace["access_options"].__globals__
    session_entry = {"host": "fs1.app", "cookie": "cf_clearance=PRIVATE-FIXTURE-SESSION", "userAgent": "PRIVATE-FIXTURE-AGENT"}

    def install(site: str, selected: dict[str, Any] | None = None) -> list[Any]:
        """每个样例重新安装生产传输边界，避免嵌套补丁影响结果。"""
        CALLS.clear()
        bridge_globals["ACCESS_FAILURE"] = ""
        requests.sessions.Session.request = transport
        curl_requests.Session.request = transport
        config.MIRRORS = {key: list(value) for key, value in saved_mirrors.items()}
        normalized = namespace["access_options"]({"site": site, "uavOptions": selected})
        return namespace["install_transport"]("http://worker:fixture@127.0.0.1:12345", config, normalized, site)

    try:
        MODE = "normal"
        for stack in (requests, curl_requests):
            for mode in ("auto", "authenticated"):
                install("jable", {"accessMode": mode, "auth": [session_entry]})
                with stack.Session() as session:
                    session.headers["Cookie"] = "cf_clearance=PRIVATE-STALE-COOKIE"
                    session.headers["Authorization"] = "PRIVATE-STALE-AUTH"
                    session.headers["User-Agent"] = session_entry["userAgent"]
                    session.cookies.set("cf_clearance", "PRIVATE-PARENT-COOKIE", domain=".jable.tv")
                    response = session.get("https://jable.tv/scoped-redirect", headers={"Cookie": "PRIVATE-EXPLICIT", "User-Agent": session_entry["userAgent"]})
                    assert response.content == b"scoped-final"
                assert len(CALLS) == 2 and urlsplit(CALLS[0]["url"]).hostname == "fs1.app"
                assert CALLS[0]["cookies"] == {"cf_clearance": session_entry["cookie"].removeprefix("cf_clearance=")}
                assert "Cookie" not in CALLS[0]["headers"] and CALLS[0]["headers"].get("User-Agent") == session_entry["userAgent"]
                assert not CALLS[1]["cookies"] and "PRIVATE" not in json.dumps(CALLS[1]["headers"]) + json.dumps(CALLS[1]["sessionHeaders"])
                counts["scopedStacks"] += 1
            install("jable")
            with stack.Session() as session:
                session.headers["Cookie"] = "PRIVATE-STALE"
                session.cookies.set("cf_clearance", "PRIVATE-JAR", domain=".jable.tv")
                session.get("https://jable.tv/scoped-final", cookies={"cf_clearance": "PRIVATE-EXPLICIT"})
                assert not CALLS[0]["cookies"] and not any("PRIVATE" in str(value) for value in CALLS[0]["headers"].values()) and not session.cookies.get("cf_clearance")
            counts["anonymousStacks"] += 1
            for mode in ("auto", "authenticated"):
                install("jable", {"accessMode": mode, "auth": [session_entry]})
                try:
                    with stack.Session() as session:
                        session.get("https://fs1.app/mirror-redirect")
                    raise AssertionError("认证访问跨到无会话镜像")
                except ValueError:
                    assert len(CALLS) == 1
                    counts["authRejected"] += 1
                install("jable", {"accessMode": mode, "auth": [session_entry]})
                try:
                    with stack.Session() as session:
                        session.get("https://fs1.app/downgrade-redirect")
                    raise AssertionError("认证访问降级到HTTP匿名请求")
                except ValueError:
                    assert len(CALLS) == 1
                    counts["authRejected"] += 1
            install("jable", {"mirror": "fs1.app"})
            try:
                with stack.Session() as session:
                    session.get("https://jable.tv/mirror-redirect")
                raise AssertionError("手动镜像被重定向切换")
            except ValueError:
                assert len(CALLS) == 1 and urlsplit(CALLS[0]["url"]).hostname == "fs1.app"
                counts["mirror"] += 1

        for mode in ("auto", "authenticated"):
            MODE = "auth-refused"
            options = {"accessMode": mode, "auth": [session_entry]}
            responses = install("jable", options)
            try:
                namespace["search"]({"site": "jable", "query": "fixture", "page": 2, "uavOptions": options}, modules, responses)
                raise AssertionError("失效会话被错误接受")
            except (ValueError, RuntimeError) as error:
                assert "会话已失效" in namespace["safe_bridge_error"](error)
                assert CALLS and all(urlsplit(call["url"]).hostname == "fs1.app" and call["cookies"] == {"cf_clearance": session_entry["cookie"].removeprefix("cf_clearance=")} for call in CALLS)
                counts["authRejected"] += 1

        MODE = "normal"
        options = {"mirror": "fs1.app"}
        responses = install("jable", options)
        namespace["search"]({"site": "jable", "query": "fixture", "page": 2, "uavOptions": options}, modules, responses)
        namespace["resolve"]({"site": "jable", "videoId": "test-123", "uavOptions": options}, modules)
        assert all(urlsplit(call["url"]).hostname != "jable.tv" for call in CALLS)
        counts["mirror"] += 2

        options = {"accessMode": "authenticated", "mirror": "fs1.app", "auth": [session_entry]}
        MODE = "jable-cdn-browser"
        install("jable", options)
        result = namespace["resolve"]({"site": "jable", "videoId": "test-123", "uavOptions": options}, modules)
        assert "#EXT-X-ENDLIST" in result["manifest"] and set(result["headers"]) == {"Referer"}
        calls = [call for call in CALLS if urlsplit(call["url"]).hostname == "media.example.com"]
        assert len(calls) == 2 and all(not call["cookies"] and call["headers"].get("Referer") == "https://fs1.app/videos/test-123/" and "PRIVATE-FIXTURE" not in str(call["headers"]) + str(call["sessionHeaders"]) for call in calls)
        MODE = "jable-cdn-refused"
        install("jable", options)
        try:
            namespace["resolve"]({"site": "jable", "videoId": "test-123", "uavOptions": options}, modules)
            raise AssertionError("Jable CDN 拒绝访问时不应返回成功预览")
        except ValueError as error:
            diagnostic = namespace["safe_bridge_error"](error)
            assert "HTTP 403" in diagnostic and "media.example.com" not in diagnostic
        counts["jableCDN"] = 2
        MODE = "normal"

        options = {"accessMode": "authenticated", "auth": [{**session_entry, "host": "www.hanime1.me"}]}
        install("hanime1", options)
        namespace["resolve"]({"site": "hanime1", "videoId": "123", "uavOptions": options}, modules)
        assert CALLS and all(urlsplit(call["url"]).hostname == "www.hanime1.me" for call in CALLS)
        counts["mirror"] += 1
        options = {"accessMode": "authenticated", "auth": [{**session_entry, "host": "huangguoai.com"}]}
        install("huangguo", options)
        namespace["resolve"]({"site": "huangguo", "videoId": "huangguo-42-ep-3", "uavOptions": options}, modules)
        assert any("/api/videos/" in call["url"] for call in CALLS)
        assert all(not call["cookies"] and "Cookie" not in call["headers"] and "PRIVATE-FIXTURE-AGENT" not in str(call["headers"]) for call in CALLS if "/api/videos/" in call["url"] or urlsplit(call["url"]).hostname != "huangguoai.com")
        counts["scopedStacks"] += 1
        MODE = "playback-refused"
        install("huangguo", options)
        try:
            namespace["resolve"]({"site": "huangguo", "videoId": "huangguo-42-ep-3", "uavOptions": options}, modules)
            raise AssertionError("黄果匿名播放拒绝被错误接受")
        except ValueError as error:
            diagnostic = namespace["safe_bridge_error"](error)
            assert "HG-R003" in diagnostic and "会话已失效" not in diagnostic
            assert not bridge_globals["ACCESS_FAILURE"]
        counts["anonymousHuangguoRefusal"] = 1

        counts["siteAccessDiagnostics"] = 0
        for MODE, site, video_id, expected in (("site-challenge", "jable", "test-123", "浏览器验证"),
                                               ("site-challenge", "hanime1", "123", "浏览器验证"),
                                               ("site-http-error", "supjav", "123", "HTTP 403"),
                                               ("site-connection-error", "missav", "test-123", "网络或代理")):
            responses = install(site)
            for action, call in (("resolve", {"site": site, "videoId": video_id}), ("search", {"site": site, "query": "fixture", "page": 2})):
                try:
                    if action == "resolve":
                        namespace["resolve"](call, modules)
                    else:
                        namespace["search"](call, modules, responses)
                    raise AssertionError("站点访问失败被错误接受")
                except Exception as error:
                    diagnostic = namespace["safe_bridge_error"](error)
                    assert expected in diagnostic and "fixture" not in diagnostic and "://" not in diagnostic, diagnostic
                counts["siteAccessDiagnostics"] += 1

        MODE = "normal"
        for site in modules:
            for mode in ("auto", "authenticated"):
                options = {"accessMode": mode, "auth": [{**session_entry, "host": namespace["SITE_HOSTS"][site][0]}]}
                responses = install(site, options)
                modules["huangguo"].HuangguoBrowser.clear_metadata_cache()
                result = namespace["search"]({"site": site, "query": "fixture", "page": 1 if site == "huangguo" else 2, "uavOptions": options}, modules, responses)
                assert result["items"]
                counts["authenticatedSearch"] += 1
                video_id = "huangguo-42-ep-3" if site == "huangguo" else "123" if site in {"hanime1", "supjav"} else "test-123"
                result = namespace["resolve"]({"site": site, "videoId": video_id, "uavOptions": options}, modules)
                assert result["videoId"] == video_id
                counts["authenticatedResolve"] += 1
                for call in CALLS:
                    source_request = urlsplit(call["url"]).hostname in namespace["SITE_HOSTS"][site] and "/api/videos/" not in call["url"]
                    if source_request:
                        assert call["cookies"] == {"cf_clearance": session_entry["cookie"].removeprefix("cf_clearance=")}
                    else:
                        assert not call["cookies"] and "PRIVATE-FIXTURE" not in str(call["headers"]) + str(call["sessionHeaders"])

        install("supjav")
        for index, route in enumerate(("EVS", "FST", "VAS", "LUC", "VOE", "TV", "ST")):
            CALLS.clear()
            result = namespace["resolve"]({"site": "supjav", "videoId": "123", "uavOptions": {"route": route}}, modules)
            assert result["sourceIndex"] == index
            providers = [call for call in CALLS if urlsplit(call["url"]).hostname == "lk1.supremejav.com"]
            assert len(providers) == 1 and parse_qs(urlsplit(providers[0]["url"]).query).get("c") == [route[::-1]]
            counts["manualRoute"] += 1
        for MODE, route in (("supjav-only-EVS", "FST"), ("supjav-fallback", "EVS"), ("supjav-direct", "EVS")):
            try:
                namespace["resolve"]({"site": "supjav", "videoId": "123", "uavOptions": {"route": route}}, modules)
                raise AssertionError("手动线路自动切换到其他来源")
            except ValueError as error:
                assert "指定的SupJav" in str(error)
                counts["manualRoute"] += 1

        MODE = "quality"
        install("jable")
        for resolution, expected in (("highest", 1080), ("lowest", 360), ("1080", 1080), ("720", 720), ("480", 480), ("360", 360)):
            media_url, manifest = namespace["resolve_manifest"]("https://media.example.com/master.m3u8", {}, resolution=resolution)
            assert media_url.endswith(f"q-{expected}.m3u8") and "#EXT-X-ENDLIST" in manifest
            result = namespace["resolve"]({"site": "jable", "videoId": "test-123", "uavOptions": {"resolution": resolution}}, modules)
            assert result["mediaUrl"].endswith(f"q-{expected}.m3u8")
            counts["quality"] += 2

        MODE = "legacy"
        for site, hosts in namespace["SITE_HOSTS"].items():
            if site not in namespace["LEGACY_CLASSES"]:
                continue
            path = {"pornbest": "/123", "video01": "/mp4/fixture/123.html", "pornlulu": "/v/fixture/123.html", "mien321": "/index.php/vodplay/123/sid/1/nid/1.html", "aapp11": "/index.php/vod/play/id/123/sid/1/nid/1.html", "seselah": "/v/123/fixture/part.html", "xjishi": "/detail.html?id=123"}.get(site, "/123.html")
            raw_url = "https://" + hosts[0] + path
            video_id = hashlib.sha256(raw_url.encode()).hexdigest()
            install(site)
            result = namespace["resolve"]({"site": site, "videoId": video_id, "uavUrl": raw_url}, modules)
            assert result["site"] == site and result["videoId"] == video_id and result["title"] == "兼容视频" and "#EXT-X-ENDLIST" in result["manifest"]
            counts["legacy"] += 1
            for invalid in (raw_url.replace("https://", "http://"), raw_url + "#fragment", raw_url.replace(hosts[0], "foreign.example.com"), raw_url + ("&" if "?" in raw_url else "?") + "extra=1"):
                try:
                    namespace["legacy_url"](site, invalid, hashlib.sha256(invalid.encode()).hexdigest())
                    raise AssertionError("兼容入口越界被接受")
                except ValueError:
                    counts["legacyRejected"] += 1

        for options in ({"accessMode": "authenticated"}, {"mirror": "foreign.example.com"}, {"route": "FST"}, {"resolution": "2160"}, {"accessMode": False}, {"auth": False}, {"accessMode": "auto", "auth": [{**session_entry, "cookie": "other=secret"}]}, {"accessMode": "auto", "auth": [{**session_entry, "cookie": "cf_clearance=ok;other=secret"}]}, {"accessMode": "auto", "auth": [{**session_entry, "userAgent": "agent\r\nInjected: x"}]}, {"accessMode": "auto", "auth": [session_entry, session_entry]}, {"accessMode": "auto", "mirror": "jable.tv", "auth": [session_entry]}):
            try:
                namespace["access_options"]({"site": "jable", "uavOptions": options})
                raise AssertionError("无效访问选项被接受")
            except ValueError:
                counts["optionRejected"] += 1
        maximum = {**session_entry, "cookie": "cf_clearance=" + "a" * 2048}
        assert namespace["access_options"]({"site": "jable", "uavOptions": {"accessMode": "auto", "auth": [maximum]}})["auth"]["fs1.app"]["cookie"] == "a" * 2048
        return counts
    finally:
        bridge_globals["ACCESS_FAILURE"] = ""
        config.MIRRORS = saved_mirrors
        config.CF_OVERRIDES = saved_overrides
        MODE = "normal"


def cookie_scope_checks(namespace: dict[str, Any], config: Any, real_request: Any) -> dict[str, int]:
    """核验真实requests准备的Cookie及curl输入CookieJar的隔离。"""
    import requests
    from curl_cffi import requests as curl_requests

    previous_request = requests.sessions.Session.request
    previous_send = requests.sessions.Session.send
    previous_curl = curl_requests.Session.request
    previous_mirrors = {key: list(value) for key, value in config.MIRRORS.items()}
    previous_overrides = dict(config.CF_OVERRIDES)
    seen: list[tuple[str, str]] = []

    def fixture_response(session: Any, url: str, cookie: str, curl: bool = False, **kwargs: Any) -> Any:
        """仅替换最后发送，模拟媒体子域尝试改写源站父域会话。"""
        seen.append((url, cookie))
        response = curl_requests.Response() if curl else requests.Response()
        response.status_code = 200
        response.url = url
        response.headers = {}
        if url.endswith("/start"):
            response.status_code = 302
            response.headers["Location"] = "https://cdn.jable.tv/redirect"
        elif url.endswith("/redirect"):
            # 模拟合法子域响应写父域Cookie；边界必须同时拒绝其污染后续源站请求。
            session.cookies.set("PHPSESSID", "FIXTURE-POISON", domain=".jable.tv")
            session.cookies.set("media_session", "FIXTURE-MEDIA", domain=".cdn.jable.tv")
            response.status_code = 302
            response.headers["Location"] = "https://jable.tv/final"
        if curl:
            kwargs["content_callback"](b"fixture")
            response.content = b""
        else:
            response._content = b"fixture"
            response._content_consumed = True
        return response

    def send(session: Any, prepared: Any, **kwargs: Any) -> Any:
        """保留requests真实prepare过程，仅观察最终PreparedRequest的Cookie头。"""
        return fixture_response(session, prepared.url, prepared.headers.get("Cookie", ""))

    def curl_send(session: Any, method: str, url: str, **kwargs: Any) -> Any:
        """观察生产过滤后的curl CookieJar，使用标准jar的实际域匹配组装头。"""
        probe = requests.Session()
        probe.cookies = requests.cookies.RequestsCookieJar()
        for cookie in session.cookies.jar:
            probe.cookies.set_cookie(cookie)
        prepared = probe.prepare_request(requests.Request(method, url, headers=kwargs.get("headers"), cookies=kwargs.get("cookies")))
        probe.close()
        return fixture_response(session, url, prepared.headers.get("Cookie", ""), curl=True, **kwargs)

    try:
        for stack in (requests, curl_requests):
            seen.clear()
            requests.sessions.Session.request = real_request
            requests.sessions.Session.send = send
            curl_requests.Session.request = curl_send
            selected = {"accessMode": "authenticated", "auth": [{"host": "jable.tv", "cookie": "cf_clearance=FIXTURE-SAVED", "userAgent": "FIXTURE-AGENT"}]}
            options = namespace["access_options"]({"site": "jable", "uavOptions": selected})
            namespace["install_transport"]("http://worker:fixture@127.0.0.1:12345", config, options, "jable")
            with stack.Session() as session:
                session.cookies.set("PHPSESSID", "FIXTURE-SOURCE", domain=".jable.tv")
                session.cookies.set("XSRF-TOKEN", "FIXTURE-XSRF", domain=".jable.tv")
                assert session.get("https://jable.tv/start").content == b"fixture"
                session.get("https://cdn.jable.tv/again")
                session.get("https://jable.tv/again")
                assert session.cookies.get("PHPSESSID") == "FIXTURE-SOURCE"
            assert len(seen) == 5
            assert all("PHPSESSID=FIXTURE-SOURCE" in cookie and "XSRF-TOKEN=FIXTURE-XSRF" in cookie for url, cookie in seen if urlsplit(url).hostname == "jable.tv")
            assert all(cookie.count("cf_clearance=FIXTURE-SAVED") == 1 for url, cookie in seen if urlsplit(url).hostname == "jable.tv")
            assert all(not any(value in cookie for value in ("FIXTURE-SOURCE", "FIXTURE-XSRF", "FIXTURE-POISON", "FIXTURE-SAVED")) for url, cookie in seen if urlsplit(url).hostname == "cdn.jable.tv")
            assert "media_session=FIXTURE-MEDIA" in seen[3][1]
        return {"requestsPreparedRequests": 5, "curlJarScopes": 5, "sourceRestored": 2, "foreignPoisonRejected": 2, "realNetwork": 0}
    finally:
        requests.sessions.Session.request = previous_request
        requests.sessions.Session.send = previous_send
        curl_requests.Session.request = previous_curl
        config.MIRRORS = previous_mirrors
        config.CF_OVERRIDES = previous_overrides


def cookie_wire_checks(namespace: dict[str, Any], config: Any) -> dict[str, int]:
    """用真实 Requests 与 curl 经回环代理核验最终 Cookie 报文。"""
    import requests
    from curl_cffi import requests as curl_requests

    seen: list[tuple[str, list[str]]] = []  # 只在内存中观察样例 Cookie。
    site = "hanime1.me"  # 固定入口，仅由测试代理接收。
    embed = "media.example.com"  # 模拟无会话的异域媒体。
    original_requests = requests.Session.request
    original_curl = curl_requests.Session.request
    mirrors = config.MIRRORS.copy()
    overrides = config.CF_OVERRIDES
    waits = config.RATE_LIMIT_WAITS
    proxy_kwargs = config.proxy_request_kwargs

    class CookieProxy(http.server.BaseHTTPRequestHandler):
        """返回固定响应，保持请求不离开回环。"""

        def do_GET(self) -> None:
            """记录最终 Cookie 报文并在首页响应中建立会话。"""
            target = urlsplit(self.path)
            seen.append((target.hostname or "", self.headers.get_all("Cookie", [])))
            self.send_response(200)
            if target.path == "/":
                self.send_header("Set-Cookie", "PHPSESSID=fixture-session; Path=/")
                self.send_header("Set-Cookie", "XSRF-TOKEN=fixture-xsrf; Path=/")
            self.send_header("Content-Length", "2")
            self.end_headers()
            self.wfile.write(b"ok")

        def log_message(self, format: str, *args: Any) -> None:
            """隐藏原始请求日志。"""

    def loopback_transport(transport: Any) -> Any:
        """只替换传输协议，让真实客户端在测试代理发送 HTTP 报文。"""
        def request(session: Any, method: str, url: str, **kwargs: Any) -> Any:
            """仅允许预期站点和模拟媒体域名。"""
            assert urlsplit(url).hostname in {site, embed} and url.startswith("https://")
            response = transport(session, method, "http" + url[5:], **kwargs)
            response.url = url
            return response

        return request

    with http.server.ThreadingHTTPServer(("127.0.0.1", 0), CookieProxy) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        proxy = f"http://worker:fixture@127.0.0.1:{server.server_port}"
        try:
            requests.Session.request = loopback_transport(original_requests)
            curl_requests.Session.request = loopback_transport(original_curl)
            chosen = {"accessMode": "authenticated", "auth": [{"host": site, "cookie": "cf_clearance=fixture-saved", "userAgent": "fixture-browser"}]}
            options = namespace["access_options"]({"site": "hanime1", "uavOptions": chosen})
            namespace["install_transport"](proxy, config, options, "hanime1")
            for stack in (requests, curl_requests):
                seen.clear()
                with stack.Session() as session:
                    assert session.get(f"https://{site}/").content == b"ok"
                    assert session.get(f"https://{site}/search?query=fixture").content == b"ok"
                    assert session.get(f"https://{embed}/video").content == b"ok"
                assert len(seen) == 3 and seen[0] == (site, ["cf_clearance=fixture-saved"]) and seen[2] == (embed, [])
                assert seen[1][0] == site and len(seen[1][1]) == 1
                assert sorted(seen[1][1][0].split("; ")) == ["PHPSESSID=fixture-session", "XSRF-TOKEN=fixture-xsrf", "cf_clearance=fixture-saved"]
        finally:
            server.shutdown()
            thread.join(timeout=5)
            requests.Session.request = original_requests
            curl_requests.Session.request = original_curl
            config.MIRRORS = mirrors
            config.CF_OVERRIDES = overrides
            config.RATE_LIMIT_WAITS = waits
            config.proxy_request_kwargs = proxy_kwargs
    return {"requests": 3, "curl": 3, "foreignHostWithoutCookie": 2}


class HLSHandler(http.server.BaseHTTPRequestHandler):
    """只为本次原生下载器验证提供有限片段与失败样例。"""

    def do_GET(self) -> None:
        """按固定路径发送样例媒体，记录请求用于识别非预期下载行为。"""
        path = urlsplit(self.path).path
        self.server.requests_seen.append(path)
        if path in {"/segment.ts", "/encrypted.ts", "/key.bin"}:
            body = (BASE / path[1:]).read_bytes()
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_error(404)

    def log_message(self, format: str, *args: Any) -> None:
        """禁止HTTP默认日志记录临时请求信息。"""
        return


def hls_checks(downloader: Path | None = None, media_tool: Path | None = None) -> dict[str, Any]:
    """用真实锁定yt-dlp和FFmpeg核验内联清单、缺片、DRM及回退隔离。"""
    if downloader is None:
        assert importlib.metadata.version("yt-dlp") == "2026.10.26"
        invocation = [sys.executable, "-I", "-B", "-X", "utf8", "-m", "yt_dlp"]
    else:
        from release import digest
        from ytdlp_runtime import EXE_SHA256, VERSION

        downloader = downloader.resolve(strict=True)
        assert digest(downloader) == EXE_SHA256, "独立下载器不是固定官方材料"
        invocation = [str(downloader)]
        version = subprocess.run([*invocation, "--ignore-config", "--no-plugin-dirs", "--no-js-runtimes", "--no-remote-components", "--version"], capture_output=True, check=True, timeout=30)
        assert version.stdout.decode("utf-8").strip() == VERSION
    ffmpeg = str(media_tool.resolve(strict=True)) if media_tool else shutil.which("ffmpeg")
    assert ffmpeg, "离线HLS验证需要FFmpeg"
    subprocess.run([ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i", "color=c=blue:s=64x64:d=1", "-c:v", "mpeg2video", "-f", "mpegts", str(BASE / "segment.ts")], check=True, capture_output=True, timeout=20)
    from Crypto.Cipher import AES
    key = bytes(range(16))
    source = (BASE / "segment.ts").read_bytes()
    padding = 16 - len(source) % 16
    (BASE / "key.bin").write_bytes(key)
    (BASE / "encrypted.ts").write_bytes(AES.new(key, AES.MODE_CBC, iv=bytes(16)).encrypt(source + bytes([padding]) * padding))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), HLSHandler)
    server.requests_seen = []
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_port}"
    manifest = '#EXTM3U\n#EXT-X-TARGETDURATION:1\n#EXTINF:1,\nsegment.ts\n#EXT-X-ENDLIST\n'
    command = [*invocation, "--ignore-config", "--no-plugin-dirs", "--no-js-runtimes", "--no-remote-components", "--no-playlist", "--no-cache-dir", "--no-warnings", "--no-progress", "--retries", "0", "--fragment-retries", "0", "--abort-on-unavailable-fragments", "--downloader", "native", "--load-info-json", "-", "--fixup", "never", "--ffmpeg-location", str(BASE / ".no-network-ffmpeg"), "--no-continue", "--no-overwrites", "--output", "media.download"]
    try:
        results: dict[str, Any] = {}
        for name in ("normal", "aes128", "missing", "unsupported"):
            directory = BASE / name
            directory.mkdir()
            playlist = manifest.replace("segment.ts", "missing.ts") if name == "missing" else manifest
            if name == "unsupported":
                playlist = playlist.replace("#EXTINF", '#EXT-X-KEY:METHOD=SAMPLE-AES,URI="key.bin"\n#EXTINF')
            if name == "aes128":
                playlist = playlist.replace("segment.ts", "encrypted.ts").replace("#EXTINF", '#EXT-X-KEY:METHOD=AES-128,URI="key.bin",IV=0x00000000000000000000000000000000\n#EXTINF')
            info = {"id": "123", "title": "fixture", "url": base + "/never-fetched.m3u8", "protocol": "m3u8_native", "ext": "mp4", "extractor_key": "UAV", "is_live": False, "hls_media_playlist_data": playlist}
            env = dict(os.environ)
            for key in list(env):
                if "proxy" in key.lower():
                    del env[key]
            completed = subprocess.run(command, input=json.dumps(info).encode(), capture_output=True, cwd=directory, env=env, timeout=30)
            assert (completed.returncode == 0) == (name in {"normal", "aes128"}), name
            results[name] = completed.returncode
            if name in {"normal", "aes128"}:
                decoded = subprocess.run([ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-nostats", "-progress", "pipe:1", "-stats_period", "86400", "-xerror", "-protocol_whitelist", "file,pipe,crypto,data", "-i", str(directory / "media.download"), "-map", "0:v:0", "-f", "null", "-"], check=True, capture_output=True, timeout=20)
                assert b"progress=end" in decoded.stdout and any(int(match) > 0 for match in re.findall(rb"frame=([0-9]+)", decoded.stdout))
        assert "/never-fetched.m3u8" not in server.requests_seen and server.requests_seen.count("/key.bin") == 1
        return {"exitCodes": results, "requests": server.requests_seen, "inlineManifest": True, "networkFFmpegFallback": False, "aes128": True, "decodedFrames": True, "downloaderKind": "official-windows-exe" if downloader else "python-module"}
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def main() -> None:
    """运行真实解析与本机媒体回归并保存不含秘密的验证报告。"""
    global BASE
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ytdlp", type=Path, help="可选的固定官方Windows下载器EXE；省略使用当前解释器锁定模块")
    parser.add_argument("--ffmpeg", type=Path, help="生成和解码离线样例的真实FFmpeg路径；省略从受信测试环境查找")
    args = parser.parse_args()
    BASE = verification_directory() / ("uav-real-bridge-" + uuid4().hex)
    BASE.mkdir(mode=0o700)
    result = {"bridge": bridge_checks(), "hls": hls_checks(args.ytdlp, args.ffmpeg), "scope": "真实固定包解析+替代站点传输+真实本机原生HLS；不证明公网可用或Docker运行"}
    (BASE / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    raise SystemExit(run_cli(main))
