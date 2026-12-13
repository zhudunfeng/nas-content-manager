"""离线验证固定下载桥接的可信运行预算，不连接任何真实站点。"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import runpy
import socket
import threading
import time
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

from project_env import ROOT, verification_directory


def expect_rejected(action: Any) -> None:
    """确认预算或类型违规被实际业务函数拒绝。"""
    try:
        action()
    except ValueError:
        return
    raise AssertionError("应拒绝超过配置预算的请求")


def catalogue_checks() -> None:
    """通过真实目录整理函数验证独立章节和页数预算。"""
    bridge: dict[str, Any] = runpy.run_path(str(ROOT / "internal/collectionworker/jmcomic_bridge.py"))
    assert callable(bridge.get("configure_runtime")), "JMComic 缺少运行预算入口"
    configure: Any = bridge["configure_runtime"]
    configure({"jmCatalogueChapters": 1, "jmCataloguePages": 3})

    class Photo:
        """提供固定真实页数的离线章节实体。"""
        photo_id: str = "101"  # 章节编号。
        name: str = "离线章节"  # 章节标题。
        pages: int = 2  # 当前章节真实页数。

        def __len__(self) -> int:
            """返回两页真实目录。"""
            return self.pages

    class Album(list[Photo]):
        """提供完整漫画目录及身份。"""
        album_id: str = "100"  # 漫画编号。
        name: str = "离线漫画"  # 漫画标题。
        page_count: int = 2  # 完整目录总页数。

    client: Any = SimpleNamespace(check_photo=lambda photo: None)
    album: Album = Album([Photo()])
    assert bridge["album_data"](album, client, [])["pageCount"] == 2
    configure({"jmCataloguePages": 1})
    expect_rejected(lambda: bridge["album_data"](album, client, []))
    expect_rejected(lambda: configure({"jmCatalogueChapters": True}))
    expect_rejected(lambda: configure({"arbitrarySetting": 1}))
    configure({})
    assert bridge["album_data"](album, client, [])["pageCount"] == 2
    album[0].pages, album.page_count = 10001, 10001
    expect_rejected(lambda: bridge["album_data"](album, client, []))
    configure({"jmCataloguePages": 10001})
    assert bridge["album_data"](album, client, [])["pageCount"] == 10001


def manifest_checks() -> None:
    """通过真实HLS解析证明分片预算和完整性边界同时生效。"""
    bridge: dict[str, Any] = runpy.run_path(str(ROOT / "internal/collectionworker/uav_bridge.py"))
    assert callable(bridge.get("configure_runtime")), "UAV 缺少运行预算入口"
    configure: Any = bridge["configure_runtime"]
    manifest: str = "#EXTM3U\n#EXT-X-TARGETDURATION:2\n#EXTINF:2,\nhttps://media.example.com/a.ts\n#EXTINF:2,\nhttps://media.example.com/b.ts\n#EXT-X-ENDLIST\n"
    response: Any = SimpleNamespace(status_code=200, content=manifest.encode(), text=manifest, url="https://media.example.com/main.m3u8")
    get: Any = lambda url: response
    configure({"uavFragments": 1})
    expect_rejected(lambda: bridge["resolve_manifest"](response.url, {}, get))
    configure({"uavFragments": 2})
    assert "#EXT-X-ENDLIST" in bridge["resolve_manifest"](response.url, {}, get)[1]
    configure({"hgRequestSeconds": 31})
    assert bridge["huangguo_request_timeout"]() == 31
    configure({})
    assert bridge["huangguo_request_timeout"]() == 12
    expect_rejected(lambda: configure({"uavFragments": -1}))
    expect_rejected(lambda: configure({"uavFragments": True}))
    expect_rejected(lambda: configure({"arbitrarySetting": 1}))


def huangguo_policy_checks() -> None:
    """验证固定黄果解析器内层也读取本次策略而非旧硬编码。"""
    bridge: dict[str, Any] = runpy.run_path(str(ROOT / "internal/collectionworker/uav_bridge.py"))
    assert callable(bridge.get("configure_huangguo")), "黄果深层固定常量尚未接入运行策略"


def jm_downloader_checks() -> dict[str, Any]:
    """沿用真实锁定下载器离线样例，验证多线程完整下载与禁用复用。"""
    import verify_jmcomic_bridge as fixture
    fixture.main()
    fixture.MODE = "normal"
    bridge: dict[str, Any] = runpy.run_path(str(ROOT / "internal/collectionworker/jmcomic_bridge.py"))
    proxy: str = "http://worker:fixture@127.0.0.1:12345"
    search_request: dict[str, Any] = {"action": "search", "query": "x" * 121, "page": 1001, "proxy": proxy}
    expect_rejected(lambda: bridge["run"](search_request))
    search_result: dict[str, Any] = bridge["run"]({**search_request, "runtimeLimits": {"keywordCharacters": 200, "searchPages": 2000, "jmTags": 0}})
    assert search_result["page"] == 1001 and search_result["items"][0]["tags"] == []
    active: int = 0
    peak: int = 0
    lock: Any = threading.Lock()

    def image_response(client: Any, url: str) -> Any:
        """延迟离线图片响应，以观察真实上游下载线程重叠。"""
        nonlocal active, peak
        with lock:
            active += 1
            peak = max(peak, active)
        try:
            time.sleep(0.03)
            return fixture.image_response(client, url)
        finally:
            with lock:
                active -= 1

    fixture.jm.JmApiClient.get_jm_image = image_response
    base: Path = verification_directory() / ("jm-runtime-limits-" + uuid4().hex)
    staging: Path = base / "staging"
    checkpoint: Path = base / "private"
    staging.mkdir(parents=True)
    checkpoint.mkdir()
    request: dict[str, Any] = {"action": "download", "albumId": "100", "maxBytes": 1048576, "maxFiles": 4,
        "proxy": "http://worker:fixture@127.0.0.1:12345", "runtimeLimits": {"jmPhotoConcurrent": 2, "jmImageConcurrent": 2}}
    before: int = len(fixture.IMAGE_CALLS)
    result: dict[str, Any] = fixture.resume_action(bridge, request, staging, checkpoint)
    assert result["files"] == 4 and len(fixture.IMAGE_CALLS) - before == 4 and peak > 1
    progress: dict[str, Any] = json.loads((checkpoint / "progress.json").read_text())
    assert progress["completedPages"] == 4 and progress["reusedPages"] == 0
    before = len(fixture.IMAGE_CALLS)
    fixture.resume_action(bridge, request, staging, checkpoint)
    assert len(fixture.IMAGE_CALLS) == before
    request["runtimeLimits"]["jmReusePages"] = 0
    fixture.resume_action(bridge, request, staging, checkpoint)
    assert len(fixture.IMAGE_CALLS) - before == 4
    assert json.loads((checkpoint / "progress.json").read_text())["reusedPages"] == 0
    fixture.expect_failure(lambda: fixture.action(bridge, {**request, "runtimeLimits": {"jmImagePixels": 100}}, "runtime-pixel-budget"))
    report: dict[str, Any] = {"peakImageRequests": peak, "completePages": result["files"], "reuseDisabledRefetched": 4,
                              "scope": "真实jmcomic==2.7.12下载器；离线图片响应；无站点网络"}
    (base / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return {**report, "evidence": str(base / "report.json")}


def uav_parser_checks() -> dict[str, Any]:
    """用锁定黄果解析器检验页大小、深层集数、响应和重试预算。"""
    import requests
    from curl_cffi import requests as curl_requests
    from uav_downloader.core import config
    from uav_downloader.sites import huangguo
    import verify_uav_bridge as fixture
    bridge: dict[str, Any] = runpy.run_path(str(ROOT / "internal/collectionworker/uav_bridge.py"))
    original_request: Any = requests.sessions.Session.request
    original_curl: Any = curl_requests.Session.request
    original_socket: Any = socket.socket.connect
    original_dns: Any = socket.getaddrinfo
    requests.sessions.Session.request = fixture.transport
    curl_requests.Session.request = fixture.transport
    socket.socket.connect = fixture.deny_network
    socket.getaddrinfo = fixture.fixture_dns
    try:
        fixture.MODE = "huangguo-long-series"
        bridge["configure_runtime"]({"hgPageSize": 30})
        bridge["configure_huangguo"](huangguo)
        responses: list[Any] = bridge["install_transport"]("http://worker:fixture@127.0.0.1:12345", config, site="huangguo")
        huangguo.HuangguoBrowser.clear_metadata_cache()
        result: dict[str, Any] = bridge["search"]({"site": "huangguo", "query": "fixture", "page": 2}, {"huangguo": huangguo}, responses)
        assert len(result["items"]) == 30 and result["hasNext"]
        assert result["items"][0]["videoId"] == "huangguo-42-ep-31"
        bridge["configure_runtime"]({"hgSeriesEpisodes": 100})
        bridge["configure_huangguo"](huangguo)
        huangguo.HuangguoBrowser.clear_metadata_cache()
        expect_rejected(lambda: bridge["search"]({"site": "huangguo", "query": "fixture", "page": 1}, {"huangguo": huangguo}, responses))
        fixture.MODE = "huangguo-too-many-episodes"
        bridge["configure_runtime"]({"hgSeriesEpisodes": 1100, "hgPageSize": 1000, "searchItems": 1000})
        bridge["configure_huangguo"](huangguo)
        huangguo.HuangguoBrowser.clear_metadata_cache()
        result = bridge["search"]({"site": "huangguo", "query": "fixture", "page": 2}, {"huangguo": huangguo}, responses)
        assert len(result["items"]) == 1 and not result["hasNext"] and result["items"][0]["videoId"] == "huangguo-42-ep-1001"
        bridge["configure_runtime"]({"hgResponseBytes": 1024})
        bridge["configure_huangguo"](huangguo)
        huangguo.HuangguoBrowser.clear_metadata_cache()
        expect_rejected(lambda: huangguo._page_soup("https://huangguoai.com/video/42/"))
        fixture.MODE = "normal"
        page_session: Any = huangguo._session("page")
        original_get: Any = page_session.get
        original_wait: Any = huangguo._wait_controlled
        attempts: int = 0
        waits: list[float] = []
        retry_delay: str = "2"

        def transient_response(*args: Any, **kwargs: Any) -> requests.Response:
            """提供真实HTTP状态对象，触发固定客户端的暂时失败分支。"""
            nonlocal attempts
            attempts += 1
            item: requests.Response = requests.Response()
            item.status_code = 503 if attempts < 4 else 200
            item.headers["Retry-After"] = retry_delay
            item._content, item._content_consumed = b"fixture", True
            return item

        page_session.get = transient_response
        huangguo._wait_controlled = waits.append
        try:
            bridge["configure_runtime"]({"hgTransientRetries": 3, "hgRetryAfterSeconds": 2})
            bridge["configure_huangguo"](huangguo)
            assert huangguo._get("https://huangguoai.com/video/42/", page=True).status_code == 200
            assert attempts == 4 and waits == [2, 2, 2]
            attempts, waits = 0, []
            bridge["configure_runtime"]({"hgTransientRetries": 0})
            bridge["configure_huangguo"](huangguo)
            try:
                huangguo._get("https://huangguoai.com/video/42/", page=True)
                raise AssertionError("关闭重试后不应继续请求")
            except huangguo.HuangguoTransientError:
                assert attempts == 1 and waits == []
            attempts, retry_delay = 0, "3"
            bridge["configure_runtime"]({"hgTransientRetries": 3, "hgRetryAfterSeconds": 2})
            bridge["configure_huangguo"](huangguo)
            try:
                huangguo._get("https://huangguoai.com/video/42/", page=True)
                raise AssertionError("超过等待预算不应提前重试")
            except huangguo.HuangguoTransientError:
                assert attempts == 1 and waits == []
        finally:
            page_session.get, huangguo._wait_controlled = original_get, original_wait
        bridge["configure_runtime"]({"hgRequestSeconds": 31, "uavSocketSeconds": 41, "hgPlaybackBytes": 1048576})
        bridge["configure_huangguo"](huangguo)
        begin: int = len(fixture.CALLS)
        huangguo._page_soup("https://huangguoai.com/video/42/ep-3/")
        huangguo._get("https://media.example.com/media.m3u8")
        assert [call["timeout"] for call in fixture.CALLS[begin:]] == [31, 41]
        response: requests.Response = requests.Response()
        response.status_code, response.url = 200, "https://huangguoai.com/api/videos/42/episodes/3/playback"
        wrapper: dict[str, Any] = {"code": 200, "data": {"id": 42, "ep": 3, "manifest_method": "GET", "streams": {}, "cdn": {}, "padding": "x" * 300000}}
        response._content = json.dumps(wrapper).encode()
        response._content_consumed = True
        session: Any = huangguo._session("playback")
        original_post: Any = session.post
        session.post = lambda *args, **kwargs: response
        try:
            assert huangguo._playback_data("https://huangguoai.com/video/42/ep-3/")["ep"] == 3
            bridge["configure_runtime"]({"hgPlaybackBytes": 1024})
            bridge["configure_huangguo"](huangguo)
            expect_rejected(lambda: huangguo._playback_data("https://huangguoai.com/video/42/ep-3/"))
        finally:
            session.post = original_post
        original_soup_get: Any = huangguo._get
        large_page: str = "<html>" + " " * (4 * 1024 * 1024) + "</html>"
        page_response: requests.Response = requests.Response()
        page_response.status_code = 200
        page_response._content, page_response._content_consumed = large_page.encode(), True
        huangguo._get = lambda *args, **kwargs: page_response
        bridge["configure_runtime"]({"hgResponseBytes": 5 * 1024 * 1024})
        try:
            assert huangguo._page_soup("https://huangguoai.com/video/42/") is not None
        finally:
            huangguo._get = original_soup_get
        return {"logicalPageSize": 30, "raisedSeriesEpisodes": 1001, "raisedPlaybackBytes": len(response.content),
                "raisedPageBytes": len(page_response.content), "transientRequestsWithThreeRetries": 4, "metadataAndMediaTimeouts": [31, 41],
                "loweredBudgetsRejected": ["single series episodes", "page response", "playback response", "retry wait"], "realNetworkCalls": 0}
    finally:
        requests.sessions.Session.request, curl_requests.Session.request = original_request, original_curl
        socket.socket.connect, socket.getaddrinfo = original_socket, original_dns


def main() -> None:
    """运行真实桥接函数的无网络可复用验证。"""
    parser: argparse.ArgumentParser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jm-downloader", action="store_true", help="验证真实漫画下载器并发和页面复用策略")
    parser.add_argument("--uav-parser", action="store_true", help="验证真实锁定黄果解析器运行预算")
    args: argparse.Namespace = parser.parse_args()
    catalogue_checks()
    huangguo_policy_checks()
    manifest_checks()
    report: dict[str, Any] = {"basicBudgets": "passed", "scope": "固定桥接离线行为验证；不证明真实站点、Docker或NAS运行"}
    if args.jm_downloader:
        report["jmcomic"] = jm_downloader_checks()
    if args.uav_parser:
        report["huangguo"] = uav_parser_checks()
    evidence: Path = verification_directory() / ("download-bridge-limits-" + uuid4().hex + ".json")
    evidence.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({**report, "evidence": str(evidence)}, ensure_ascii=False))
    print("下载桥接运行预算离线验证通过")


if __name__ == "__main__":
    main()
