"""用真实固定依赖核验桥接：下载用离线响应，封面用不转发的回环代理。"""
from __future__ import annotations

import base64
import importlib.metadata
import io
import json
import os
import socket
import subprocess
import sys
from collections.abc import Callable
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any
from unittest.mock import patch
from uuid import uuid4

from project_env import run_cli, verification_directory

if TYPE_CHECKING:
    from jmcomic.jm_client_interface import JmImageResp
    from jmcomic.jm_entity import JmAlbumDetail, JmPhotoDetail

ROOT: Path = Path(__file__).resolve().parents[1]  # 唯一项目根目录。
BASE: Path = ROOT  # main中替换为仓库.runtime下全新验证目录。
jm: Any = None  # 环境初始化后才导入的真实固定JMComic模块。
Image: Any = None  # 环境初始化后才导入的真实Pillow图片实现。
MODE: str = "normal"  # 控制离线元数据和图片响应的固定分支。
DECODED: list[int] = []  # 实际上游解码执行时的分割数。
PROXIES: list[dict[str, str]] = []  # 实际客户端获得的代理配置。
NETWORK_CALLS: list[str] = []  # 任何意外真实传输尝试均记录并失败。
IMAGE_CALLS: list[str] = []  # 真实下载器每次取得离线图片传输响应的记录。
SEARCH_CALLS: list[str] = []  # 真实API客户端实际生成的查询，用于断言筛选透传。
CHAPTER_NODES: list[str] = []  # 空章节场景中按顺序访问的离线候选节点。


def deny_network(*args: Any, **kwargs: Any) -> Any:
    """强制阻止此验证过程的真实 HTTP 或套接字连接。"""
    NETWORK_CALLS.append("blocked")
    raise AssertionError("offline check forbids real network")


def make_album() -> JmAlbumDetail:
    """创建真实上游实体，包含两章四页与不参与路径的危险标题。"""
    reported: int = {"summary-overcount": 7, "summary-partial": 7, "summary-undercount": 2,
                     "summary-zero": 0, "summary-zero-partial": 0, "summary-negative": -1}.get(MODE, 4)
    return jm.JmAlbumDetail("100", "0", "../../离线漫画", [("102", "20", "second"), ("101", "10", "first")],
                            reported, "", "", "0", "0", 0, [], [], ["fixture"], ["测试"])


def get_album(self: Any, value: str) -> JmAlbumDetail:
    """以固定实体替代外部漫画元数据，保留实际客户端生命周期。"""
    assert value == "100"
    return make_album()


def get_photo(self: Any, value: str, *args: Any, **kwargs: Any) -> JmPhotoDetail:
    """返回实际章节实体，让真实 check_photo 补全页数组与图片编号。"""
    assert value in ("101", "102")
    if value == "101" and MODE in ("empty-on-first-node", "empty-on-all-nodes", "wrong-nonempty-count"):
        # 用真实固定依赖的章节解析构造实体，只替换 API 返回内容。
        payload: dict[str, Any] = self.req_api(f"/chapter?id={value}").res_data
        photo: JmPhotoDetail = jm.JmApiAdaptTool.parse_entity(payload, jm.JmPhotoDetail)
        photo.scramble_id = "0"  # 代替独立的上游解码参数请求。
        photo.data_original_domain = "fixture.invalid"
        return photo
    return jm.JmPhotoDetail("103" if MODE == "chapter-alias" and value == "101" else value, "../unsafe", "100", "10" if value == "101" else "20", scramble_id="1" if MODE == "metadata-drift" else "0",
                            page_arr=["00001.png", "00001.png" if MODE == "duplicate-source-page" else "00002.gif" if value == "101" else "00002.png"],
                            data_original_domain="fixture.invalid")


def image_response(self: Any, url: str) -> JmImageResp:
    """只替换图片传输层，真实传输响应仍由上游执行解码和格式转换。"""
    IMAGE_CALLS.append(url)
    if MODE in ("partial", "summary-partial", "summary-zero-partial") and "/102/00002" in url:
        raise RuntimeError("fixture raw source error must never escape protocol")
    target: io.BytesIO = io.BytesIO()
    Image.new("RGB", (16, 20), (45, 90, 130)).save(target, "GIF" if ".gif" in url else "PNG")
    return jm.JmImageResp(SimpleNamespace(content=target.getvalue(), status_code=200, text="", url=url))


def api_response(self: Any, url: str, *args: Any, **kwargs: Any) -> Any:
    """替换搜索和章节 API 的离线响应，保留真实搜索解析与章节节点选择。"""
    if url == "/chapter?id=101":
        node: str = self._pick_domain(self.domain_list)
        CHAPTER_NODES.append(node)
        if MODE == "empty-on-all-nodes" or MODE == "empty-on-first-node" and node == "fixture.invalid":
            images: list[str] = []
        else:
            images = ["00001.png"] if MODE == "wrong-nonempty-count" else ["00001.png", "00002.gif"]
        return SimpleNamespace(encoded_data="fixture", res_data={"name": "../unsafe", "series_id": "100", "tags": "", "id": "101", "images": images, "series": []},
                               resp=SimpleNamespace(request=SimpleNamespace(url=f"https://{node}{url}")))
    if url == "/setting":
        return SimpleNamespace(model_data=jm.AdvancedDict({"jm3_version": jm.JmMagicConstants.APP_VERSION}),
                               resp=SimpleNamespace(cookies={"fixture": "offline"}))
    SEARCH_CALLS.append(url)
    if "search_query=100" in url:
        data: dict[str, Any] = {"total": 1, "redirect_aid": "100", "content": []}
    elif "search_query=empty" in url:
        data = {"total": "0", "content": []}
    else:
        data = {"total": "81", "content": [{"id": "100", "name": "离线漫画", "tags": ["fixture"]}]}
    return SimpleNamespace(model_data=jm.AdvancedDict(data))


ORIGINAL_CLIENT: Any = None  # main中保存真实选项创建客户端实现。
ORIGINAL_DECODE: Any = None  # main中保存真实上游图片重排与保存实现。
ORIGINAL_DOMAINS: Any = None  # 保存真实域名解析以验证自定义配置，不替换解析规则。


def capture_client(self: Any, *args: Any, **kwargs: Any) -> Any:
    """捕获实际客户端的显式代理后仍使用原上游构建逻辑。"""
    PROXIES.append(dict(self.client.postman.meta_data.proxies.src_dict))
    return ORIGINAL_CLIENT(self, *args, **kwargs)


def fixed_domains(self: Any, client_key: str) -> list[str]:
    """省略公网域名发现，确保此脚本不联系真实来源。"""
    return ["fixture.invalid", "backup.invalid"]


def count_decode(cls: Any, count: int, picture: Any, name: str) -> None:
    """记录真实像素解码路径并委托原上游图片算法。"""
    DECODED.append(count)
    ORIGINAL_DECODE(count, picture, name)


def action(namespace: dict[str, Any], request: dict[str, Any], name: str) -> dict[str, Any]:
    """在全新且为空的独占目录执行一次真实桥接协议。"""
    directory: Path = BASE / (name + "-" + str(len(list(BASE.iterdir()))))
    directory.mkdir(parents=True, exist_ok=False)
    os.chdir(directory)
    if request["action"] == "download":
        request["outputDir"] = str(directory)
    return namespace["run"](request)


def resume_action(namespace: dict[str, Any], request: dict[str, Any], directory: Path, checkpoint: Path) -> dict[str, Any]:
    """在原暂存目录执行显式重试，检查点单独位于私密根。"""
    os.chdir(directory)
    return namespace["run"]({**request, "outputDir": str(directory), "checkpointDir": str(checkpoint), "binding": "b" * 64})


def expect_failure(action: Callable[[], object]) -> None:
    """确认受控失败没有被误报为成功。"""
    try:
        action()
    except (ValueError, OSError, jm.JmcomicException):
        return
    raise AssertionError("unsafe bridge result was accepted")


def verify_atomic_replacement(namespace: dict[str, Any]) -> None:
    """注入Windows短暂共享冲突，确认有限重试成功且永久冲突不会无限等待。"""
    original: Any = os.replace
    calls: int = 0
    permanent: bool = False

    def contested(source: Path, target: Path) -> None:
        """用明确次数模拟短暂或持续的只读句柄竞争。"""
        nonlocal calls
        calls += 1
        if permanent or calls <= 3:
            raise PermissionError("simulated bounded share conflict")
        original(source, target)

    target: Path = BASE / "atomic-progress.json"
    try:
        os.replace = contested
        namespace["atomic_json"](target, {"completedPages": 1})
        assert calls == 4 and json.loads(target.read_text()) == {"completedPages": 1}
        calls, permanent = 0, True
        expect_failure(lambda: namespace["atomic_json"](target, {"completedPages": 2}))
        assert calls == namespace["ATOMIC_RETRIES"] and json.loads(target.read_text()) == {"completedPages": 1}
    finally:
        os.replace = original


def verify_address_configuration(namespace: dict[str, Any]) -> None:
    """核验真实上游模块地址覆盖和独立更新开关，不访问任何目标站点。"""
    config: dict[str, Any] = {"apiDomains": ["api.example.com"], "imageDomains": ["images.example.com"],
        "htmlDomains": ["web.example.com"], "domainServerUrls": [], "redirectUrl": "https://entry.example.com/go",
        "publicationUrl": "https://pub.example.com", "autoUpdateApi": False, "autoUpdateImages": False}
    configure: Any = namespace.get("configure_addresses")
    assert callable(configure), "桥接尚未支持动态地址配置"
    previous: dict[str, Any] = {key: getattr(jm.JmModuleConfig, key) for key in (
        "DOMAIN_API_LIST", "DOMAIN_IMAGE_LIST", "DOMAIN_HTML_LIST", "API_URL_DOMAIN_SERVER_LIST",
        "JM_REDIRECT_URL", "JM_PUB_URL", "FLAG_API_CLIENT_AUTO_UPDATE_DOMAIN", "DOMAIN_API_UPDATED_LIST", "APP_HEADERS_TEMPLATE", "APP_HEADERS_IMAGE", "HTML_HEADERS_TEMPLATE")}
    previous_cookies: Any = jm.JmModuleConfig.APP_COOKIES
    proxy_count: int = len(PROXIES)
    previous_domains: Any = jm.JmOption.decide_client_domain
    previous_server: Any = jm.JmApiClient.req_api_domain_server
    previous_api: Any = jm.JmApiClient.req_api

    def updated_nodes(self: Any, url: str) -> list[str]:
        """只替换域名文件的传输解码结果，保留实际发现与替换逻辑。"""
        assert url == "https://nodes.example.com/list"
        return ["updated-api.example.com"]

    def updated_settings(self: Any, url: str, *args: Any, **kwargs: Any) -> Any:
        """提供真实setting解析可读的图床观察，避免任何外部连接。"""
        if url == "/setting":
            return SimpleNamespace(model_data=jm.AdvancedDict({"jm3_version": jm.JmMagicConstants.APP_VERSION, "img_host": "updated-image.example.com"}), resp=SimpleNamespace(cookies={"fixture": "offline"}))
        return previous_api(self, url, *args, **kwargs)
    try:
        assert configure(jm, config) == config
        assert jm.JmModuleConfig.DOMAIN_API_LIST == config["apiDomains"]
        assert jm.JmModuleConfig.DOMAIN_IMAGE_LIST == config["imageDomains"]
        assert jm.JmModuleConfig.DOMAIN_HTML_LIST == config["htmlDomains"]
        assert jm.JmModuleConfig.JM_REDIRECT_URL == config["redirectUrl"]
        assert jm.JmModuleConfig.JM_PUB_URL == config["publicationUrl"]
        assert jm.JmModuleConfig.FLAG_API_CLIENT_AUTO_UPDATE_DOMAIN is False
        assert jm.JmModuleConfig.APP_HEADERS_IMAGE["Referer"] == "https://api.example.com"
        auto: dict[str, Any] = {**config, "autoUpdateApi": True, "domainServerUrls": ["https://nodes.example.com/list"]}
        configure(jm, auto)
        assert jm.JmModuleConfig.FLAG_API_CLIENT_AUTO_UPDATE_DOMAIN is True
        assert jm.JmModuleConfig.API_URL_DOMAIN_SERVER_LIST == auto["domainServerUrls"]
        assert jm.JmModuleConfig.DOMAIN_API_UPDATED_LIST is None
        for invalid in (None, {}, {**config, "apiDomains": ["https://bad.example.com/path"]}, {**config, "autoUpdateApi": None}, {**config, "redirectUrl": "http://entry.example.com"}):
            expect_failure(partial(configure, jm, invalid))
        jm.JmOption.decide_client_domain = ORIGINAL_DOMAINS
        jm.JmApiClient.req_api_domain_server = updated_nodes
        jm.JmApiClient.req_api = updated_settings
        for api_auto, images_auto in ((False, False), (True, True), (True, False), (False, True)):
            jm.JmModuleConfig.APP_COOKIES = None  # 每组模拟独立真实子进程，不复用setting缓存。
            selected: dict[str, Any] = {**config, "autoUpdateApi": api_auto, "autoUpdateImages": images_auto, "domainServerUrls": ["https://nodes.example.com/list"]}
            status: dict[str, Any] = action(namespace, {"action": "addresses", "proxy": "http://user:secret@127.0.0.1:19001", "jmcomicAddresses": selected}, f"addresses-{api_auto}-{images_auto}")
            expected_api: str = "updated-api.example.com" if api_auto else "api.example.com"
            expected_image: str = "updated-image.example.com" if images_auto else "images.example.com"
            assert status["addresses"]["apiDomains"][0] == expected_api
            assert status["addresses"]["imageDomains"][0] == expected_image
            assert status["addresses"]["autoUpdateApi"] is api_auto
            assert status["addresses"]["autoUpdateImages"] is images_auto
            assert len(status["updatedAt"]) == 27 and status["updatedAt"][-8] == "." and status["updatedAt"].endswith("Z"), "实际地址观察必须保留UTC微秒，避免同秒并发排序丢失"
            _, candidates = jm.JmcomicText.parse_jm_media_url("https://original.example.com/media/photos/101/00001.jpg", prefer_original=False)
            assert candidates[0] == expected_image and "original.example.com" not in candidates
        assert PROXIES[proxy_count:] and all(item == {"http": "http://user:secret@127.0.0.1:19001", "https": "http://user:secret@127.0.0.1:19001"} for item in PROXIES[proxy_count:])
    finally:
        del PROXIES[proxy_count:]
        jm.JmOption.decide_client_domain = previous_domains
        jm.JmApiClient.req_api_domain_server = previous_server
        jm.JmApiClient.req_api = previous_api
        jm.JmModuleConfig.APP_COOKIES = previous_cookies
        for key, value in previous.items():
            setattr(jm.JmModuleConfig, key, value)


def verify_cover(namespace: dict[str, Any], curl_request: Callable[..., Any]) -> dict[str, Any]:
    """用真实 curl 和 Pillow 核验封面解码、回退、传输中止和预算。"""
    from curl_cffi import CurlECode, CurlOpt, requests
    from curl_cffi.curl import CURL_WRITEFUNC_ERROR

    domains: tuple[str, str] = ("cover.fixture.invalid", "fallback.fixture.invalid")  # 不转发的假图床。
    paths: tuple[str, str] = ("/media/albums/100_3x4.jpg", "/media/albums/100.jpg")  # 固定依赖生成的路径。
    urls: tuple[str, ...] = tuple(f"https://{domain}{path}" for domain in domains for path in paths)
    wire_limit: int = 2 << 20  # 单个封面响应最多2 MiB。
    jpeg_limit: int = 192 << 10  # 输出 JPEG 最多192 KiB。
    with Image.new("RGBA", (1280, 640), (40, 80, 120, 160)) as source, io.BytesIO() as output:
        exif: Any = Image.Exif()
        exif[270] = "fixture-only metadata"
        source.save(output, "PNG", exif=exif)
        valid: bytes = output.getvalue()
    with Image.new("L", (2001, 2000)) as source, io.BytesIO() as output:
        source.save(output, "PNG")
        excessive_pixels: bytes = output.getvalue()
    scenario: str = ""  # 每轮只更换代理响应，不替换桥接解码。
    offers: list[str] = []  # curl 传输前的真实 HTTPS 目标。
    wire: list[tuple[str, str, str | None, str | None]] = []  # 代理实际收到的请求。
    curl_errors: list[CurlECode] = []  # curl 真实传输错误码。
    callback_bytes: int = 0  # 流式预算中桥接回调接收的字节。
    callback_aborted: bool = False  # 回调是否拒绝字节预算之外的分块。

    class FixtureProxy(BaseHTTPRequestHandler):
        """仅在回环监听；不进行 DNS 查询、连接图床或转发。"""

        protocol_version = "HTTP/1.1"  # 使用真实 HTTP/1.1 分块报文。

        def log_message(self, format: str, *args: Any) -> None:
            """静默样本请求，避免将合成认证值写入证据。"""

        def do_CONNECT(self) -> None:
            """记录认证 HTTPS 代理握手，但不建立隧道。"""
            wire.append((self.command, self.path, self.headers.get("Proxy-Authorization"), None))
            self.reply(502)

        def do_GET(self) -> None:
            """按预定的绝对 URI 返回合成报文。"""
            wire.append((self.command, self.path, self.headers.get("Proxy-Authorization"), self.headers.get("Accept-Encoding")))
            target: str = "https" + self.path.removeprefix("http")
            if target not in urls:
                self.reply(404)
            elif scenario == "fallback" and target == urls[0]:
                self.reply(302, valid, location=f"http://{domains[0]}/must-not-follow")
            elif scenario == "caps" and target == urls[0]:
                self.reply(200, declared=wire_limit + 1)
            elif scenario == "caps":
                self.reply(200, chunked=True)
            else:
                invalid: bool = scenario == "invalid" or (scenario == "fallback" and target == urls[1])
                payload: bytes = valid[:40] if invalid else excessive_pixels if scenario == "hard-pixels" else valid
                self.reply(200, payload)

        def reply(self, status: int, body: bytes = b"", *, location: str = "", declared: int | None = None, chunked: bool = False) -> None:
            """发送带长度、分块或重定向报文；客户端在触发预算时可主动断开。"""
            try:
                self.send_response(status)
                self.send_header("Connection", "close")
                if location:
                    self.send_header("Location", location)
                if chunked:
                    self.send_header("Transfer-Encoding", "chunked")
                else:
                    self.send_header("Content-Length", str(len(body) if declared is None else declared))
                self.end_headers()
                if chunked:
                    block: bytes = b"x" * 16384
                    for _ in range(wire_limit // len(block)):
                        self.wfile.write(b"4000\r\n" + block + b"\r\n")
                    self.wfile.write(b"1\r\nx\r\n0\r\n\r\n")
                elif body:
                    self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                self.close_connection = True

    def loopback_request(session: Any, method: str, url: str, **kwargs: Any) -> Any:
        """核验原 HTTPS 请求；报文本体场景仅将网络协议换为本地 HTTP。"""
        assert method == "GET" and url in urls
        assert session.proxies == {"all": proxy} and session.trust_env is False
        assert kwargs.get("proxy") is None and kwargs.get("proxies") is None
        assert session.curl_options[CurlOpt.NOPROXY] == b""
        assert session.curl_options[CurlOpt.MAXFILESIZE_LARGE] == wire_limit
        assert kwargs["allow_redirects"] is False and kwargs["timeout"] == 3
        assert kwargs["accept_encoding"] is None and kwargs["headers"]["Accept-Encoding"] == "identity"
        offers.append(url)
        cover_callback: Callable[[bytes], int] = kwargs["content_callback"]

        def observe_chunk(chunk: bytes) -> int:
            """委托桥接回调，记录它在收到多余的分块字节时是否主动中止。"""
            nonlocal callback_bytes, callback_aborted
            received: int = cover_callback(chunk)
            if received == CURL_WRITEFUNC_ERROR:
                assert callback_bytes <= wire_limit < callback_bytes + len(chunk)
                callback_aborted = True
            else:
                assert received == len(chunk)
                callback_bytes += received
            return received

        transport: str = url if scenario == "https-connect" else "http" + url.removeprefix("https")
        native_options: dict[Any, Any] = session.curl_options
        if scenario == "caps" and url == urls[1]:
            # 只在这一次放宽 curl 的长度上限，避免它在桥接回调前拦截分块。
            session.curl_options = {**native_options, CurlOpt.MAXFILESIZE_LARGE: wire_limit + 1024}
            kwargs["content_callback"] = observe_chunk
        try:
            return curl_request(session, method, transport, **kwargs)
        except requests.RequestsError as error:
            curl_errors.append(CurlECode(error.code))
            raise
        finally:
            session.curl_options = native_options

    def exercise(name: str, expected: tuple[str, ...], *, image: bool = False, **overrides: Any) -> int:
        """调用真实 JSON 协议入口并核验响应及回环代理访问顺序。"""
        nonlocal scenario
        scenario = name
        output, diagnostic = io.StringIO(), io.StringIO()
        with (
            io.TextIOWrapper(io.BytesIO(json.dumps({**request, **overrides}).encode("utf-8"))) as incoming,
            patch.object(sys, "stdin", incoming),
            patch.object(sys, "stdout", output),
            patch.object(sys, "stderr", diagnostic),
        ):
            assert namespace["main"]() == 0
        response: dict[str, Any] = json.loads(output.getvalue())
        assert not diagnostic.getvalue() and tuple(offers) == expected, (name, offers, response.get("error"))
        expected_auth: str = "Basic " + base64.b64encode(b"cover:fixture").decode("ascii")
        if name == "https-connect":
            assert wire == [("CONNECT", domains[0] + ":443", expected_auth, None)] * 2, name
        else:
            assert wire == [("GET", "http" + url.removeprefix("https"), expected_auth, "identity") for url in expected], name
        offers.clear()
        wire.clear()
        if not image:
            assert set(response) == {"error"} and response["error"] and "fixture" not in response["error"], name
            return 0
        assert set(response) == {"jpeg"} and len(output.getvalue()) <= 262144, name
        jpeg: bytes = base64.b64decode(response["jpeg"], validate=True)
        assert 0 < len(jpeg) <= jpeg_limit and b"fixture-only metadata" not in jpeg
        with Image.open(io.BytesIO(jpeg), formats=("JPEG",)) as decoded:
            assert decoded.format == "JPEG" and decoded.mode == "RGB" and decoded.size == (640, 320)
            assert not decoded.getexif()
            assert all(abs(actual - wanted) <= 3 for actual, wanted in zip(decoded.getpixel((320, 160)), (40, 80, 120), strict=True))
        return len(jpeg)

    working_directory: Path = Path.cwd()
    initial_files: set[Path] = set(working_directory.iterdir())
    with ThreadingHTTPServer(("127.0.0.1", 0), FixtureProxy) as server:
        proxy: str = f"http://cover:fixture@127.0.0.1:{server.server_port}"  # 单次运行的合成认证代理。
        addresses: dict[str, Any] = {"apiDomains": ["api.fixture.invalid"], "imageDomains": [domains[0]], "htmlDomains": [],
            "domainServerUrls": [], "redirectUrl": "https://web.fixture.invalid/go", "publicationUrl": "https://web.fixture.invalid/pub",
            "autoUpdateApi": False, "autoUpdateImages": False}
        request: dict[str, Any] = {"action": "cover", "albumId": "100", "proxy": proxy, "jmcomicAddresses": addresses}
        worker: Thread = Thread(target=server.serve_forever, name="jmcomic-cover-fixture", daemon=True)
        worker.start()
        try:
            with patch.object(requests.Session, "request", loopback_request), patch.dict(os.environ, {"NO_PROXY": "*"}):
                exercise("https-connect", urls[:2])
                assert len(curl_errors) == 2
                curl_errors.clear()
                jpeg_bytes: int = exercise("success", urls[:1], image=True)
                exercise("fallback", urls[:3], image=True, jmcomicAddresses={**addresses, "imageDomains": list(domains)})
                exercise("invalid", urls[:2])
                assert not curl_errors
                exercise("caps", urls[:2])
                assert curl_errors == [CurlECode.FILESIZE_EXCEEDED, CurlECode.WRITE_ERROR]
                assert callback_bytes == wire_limit and callback_aborted
                cap_errors: list[str] = [error.name for error in curl_errors]
                curl_errors.clear()
                exercise("hard-pixels", urls[:2])
                exercise("runtime-pixels", urls[:2], runtimeLimits={"jmImagePixels": 819199})
                exercise("output-limit", urls[:2], runtimeLimits={"jmOutputBytes": 4096})
                exercise("reject-url", (), url="https://other.fixture.invalid/not-a-cover")
                exercise("reject-id", (), albumId="100/101")
                assert not curl_errors
        finally:
            server.shutdown()
            worker.join(timeout=3)
    assert not worker.is_alive()
    assert working_directory == Path.cwd() and set(working_directory.iterdir()) == initial_files
    return {"transport": "real curl authenticated HTTPS CONNECT; fixture bodies use HTTP on the same loopback proxy",
            "jpegBytes": jpeg_bytes, "jpegSize": [640, 320], "curlLimitErrors": cap_errors,
            "callbackAcceptedBytes": callback_bytes, "callbackAborted": callback_aborted, "wroteFiles": False}


def main() -> None:
    """覆盖真实依赖导入、搜索、重定向、多章解码、部分失败与协议脱敏。"""
    global BASE, MODE, jm, Image, ORIGINAL_CLIENT, ORIGINAL_DECODE, ORIGINAL_DOMAINS
    import curl_cffi.requests
    import jmcomic as jm
    from PIL import Image

    assert importlib.metadata.version("jmcomic") == "2.7.12"
    assert importlib.metadata.version("pillow") == "13.0.0"
    assert importlib.metadata.version("curl-cffi") == "0.17.0"
    BASE = verification_directory() / ("jmcomic-real-bridge-" + uuid4().hex)
    BASE.mkdir(mode=0o700, exist_ok=False)
    ORIGINAL_CLIENT = jm.JmOption.new_jm_client
    ORIGINAL_DECODE = jm.JmImageTool.decode_and_save
    ORIGINAL_DOMAINS = jm.JmOption.decide_client_domain
    source: str = (ROOT / "internal/collectionworker/jmcomic_bridge.py").read_text(encoding="utf-8")
    # 单独子进程不注入替身，真实核验生产使用的隔离启动参数和stdin/stdout协议。
    from fixed_bridge import fixed_bridge_program
    program: str = fixed_bridge_program(source)
    assert len(program) < 24000, "固定桥接必须给Windows命令行预留路径空间"
    probe: subprocess.CompletedProcess[bytes] = subprocess.run(
        [sys.executable, "-I", "-B", "-X", "utf8", "-c", program], input=b'{"action":"probe"}',
        cwd=BASE, capture_output=True, timeout=10, check=True)
    assert json.loads(probe.stdout) == {"version": "2.7.12", "protocolVersion": 1} and not probe.stderr
    original_http: Callable[..., Any] = curl_cffi.requests.Session.request
    curl_cffi.requests.Session.request = deny_network
    socket.create_connection = deny_network
    jm.JmModuleConfig.FLAG_API_CLIENT_AUTO_UPDATE_DOMAIN = False
    jm.JmOption.decide_client_domain = fixed_domains
    jm.JmOption.new_jm_client = capture_client
    jm.JmOption.build_jm_client = capture_client
    jm.JmApiClient.get_album_detail = get_album
    jm.JmApiClient.get_photo_detail = get_photo
    jm.JmApiClient.get_jm_image = image_response
    jm.JmApiClient.req_api = api_response
    jm.JmImageTool.decode_and_save = classmethod(count_decode)
    namespace: dict[str, Any] = {"__name__": "jmcomic_bridge_offline_check"}
    exec(compile(source, "jmcomic_bridge.py", "exec"), namespace)  # noqa: S102 — 只执行仓库内固定桥接源码。
    verify_address_configuration(namespace)
    generic: str = "漫画插件未能完成请求，请检查来源网络、依赖和预算后重试"
    # 使用真实固定依赖的异常类型，验证分类不读取其中的原始地址和响应。
    raw_error: str = "https://private.invalid/path token=fixture-secret"
    for error, message in (
        (ValueError("download budget exceeded"), "漫画下载超过已确认的页面或文件预算，请缩小选择后重试"),
        (ValueError("incomplete download"), "漫画下载未完整，请检查来源或重新选择章节后重试"),
        (RuntimeError("unsupported dependency"), "漫画固定依赖不可用，请检查执行端安装配置"),
        (TimeoutError(raw_error), "漫画来源连接超时，请稍后重试"),
        (jm.RequestRetryAllFailException(raw_error, {}), "漫画来源网络连接失败，请检查网络后重试"),
        (jm.MissingAlbumPhotoException(raw_error, {}), "漫画或章节不存在，请核对编号并重新预览"),
        (jm.JsonResolveFailException(raw_error, {}), "漫画来源响应无法解析，请稍后重试"),
        (jm.PartialDownloadFailedException(raw_error, {}), "漫画下载未完整，请检查来源或重新选择章节后重试"),
        (ValueError(raw_error), generic),
    ):
        assert namespace["safe_error"](error) == message
    proxy: str = "http://worker:fixture@127.0.0.1:12345"
    assert namespace["run"]({"action": "probe"}) == {"version": "2.7.12", "protocolVersion": 1}
    result: dict[str, Any] = action(namespace, {"action": "search", "query": "fixture", "page": 1, "proxy": proxy}, "search")
    assert result["total"] == 81 and result["totalPages"] == 2 and result["hasNext"] and len(result["items"]) == 1
    last_page: dict[str, Any] = action(namespace, {"action": "search", "query": "filters", "page": 2, "orderBy": "mv", "time": "w", "proxy": proxy}, "search-filters")
    assert last_page["page"] == last_page["totalPages"] == 2 and not last_page["hasNext"] and len(last_page["items"]) == 1
    assert "o=mv" in SEARCH_CALLS[-1] and "t=w" in SEARCH_CALLS[-1] and "page=2" in SEARCH_CALLS[-1]
    expect_failure(lambda: action(namespace, {"action": "search", "query": "filters", "page": 1, "orderBy": "tr", "proxy": proxy}, "bad-order"))
    redirect: dict[str, Any] = action(namespace, {"action": "search", "query": "100", "page": 1, "proxy": proxy}, "redirect")
    assert redirect["total"] == redirect["totalPages"] == 1 and not redirect["hasNext"] and redirect["items"][0]["albumId"] == "100"
    empty: dict[str, Any] = action(namespace, {"action": "search", "query": "empty", "page": 1, "proxy": proxy}, "empty")
    assert empty["total"] == empty["totalPages"] == 0 and not empty["hasNext"] and not empty["items"]
    preview: dict[str, Any] = action(namespace, {"action": "album", "albumId": "100", "proxy": proxy}, "album")
    assert preview["chapters"] == ["101", "102"] and preview["pageCount"] == 4
    assert [chapter["pageCount"] for chapter in preview["chapterDetails"]] == [2, 2]
    assert "reportedPageCount" not in preview
    for mode, reported in (("summary-overcount", 7), ("summary-undercount", 2)):
        MODE = mode
        different: dict[str, Any] = action(namespace, {"action": "album", "albumId": "100", "proxy": proxy}, mode)
        assert different["pageCount"] == 4 and different["reportedPageCount"] == reported
        assert sum(chapter["pageCount"] for chapter in different["chapterDetails"]) == 4
    MODE = "summary-zero"
    unreported: dict[str, Any] = action(namespace, {"action": "album", "albumId": "100", "proxy": proxy}, "summary-unreported")
    assert unreported["pageCount"] == 4 and "reportedPageCount" not in unreported
    for mode in ("summary-negative", "duplicate-source-page", "chapter-alias"):
        MODE = mode
        expect_failure(partial(action, namespace, {"action": "album", "albumId": "100", "proxy": proxy}, mode))
    MODE = "normal"
    expect_failure(lambda: action(namespace, {"action": "album", "albumId": "100", "proxy": proxy, "runtimeLimits": {"jmCataloguePages": 3}}, "catalogue-sum-over-budget"))
    # 空节点不产生错误预览，也不能跳过校验；切换后下载仍须完整通过。
    MODE = "empty-on-first-node"
    CHAPTER_NODES.clear()
    recovered: dict[str, Any] = action(namespace, {"action": "album", "albumId": "100", "proxy": proxy}, "album-failover")
    # 两次预览的实际观测时间独立变化，只比较漫画内容与候选地址语义。
    assert {key: value for key, value in recovered.items() if key != "jmcomicAddressStatus"} == {key: value for key, value in preview.items() if key != "jmcomicAddressStatus"}
    assert recovered["jmcomicAddressStatus"]["addresses"] == preview["jmcomicAddressStatus"]["addresses"] and CHAPTER_NODES == ["fixture.invalid", "backup.invalid"]
    CHAPTER_NODES.clear()
    recovered_download: dict[str, Any] = action(namespace, {"action": "download", "albumId": "100", "maxBytes": 1048576, "maxFiles": 4, "proxy": proxy}, "download-failover")
    assert recovered_download["files"] == 4 and CHAPTER_NODES == ["fixture.invalid", "backup.invalid"]
    MODE = "empty-on-all-nodes"
    CHAPTER_NODES.clear()
    try:
        action(namespace, {"action": "album", "albumId": "100", "proxy": proxy}, "incomplete-upstream-chapter")
        raise AssertionError("empty upstream chapter was accepted")
    except ValueError as error:
        assert namespace["safe_error"](error) == "漫画来源响应无法解析，请稍后重试"
    assert CHAPTER_NODES == ["fixture.invalid", "backup.invalid", "fixture.invalid", "backup.invalid"]
    MODE = "wrong-nonempty-count"
    CHAPTER_NODES.clear()
    differing: dict[str, Any] = action(namespace, {"action": "album", "albumId": "100", "proxy": proxy}, "nonempty-directory-summary-difference")
    # 非空目录与来源统计不一致不再等同于下载截断；显式保留统计供应用提示。
    assert differing["pageCount"] == 3 and differing["reportedPageCount"] == 4
    assert CHAPTER_NODES == ["fixture.invalid"]
    MODE = "normal"
    selected: dict[str, Any] = action(namespace, {"action": "download", "albumId": "100", "chapterIds": ["102"], "maxBytes": 1048576, "maxFiles": 2, "proxy": proxy}, "selected")
    assert selected["files"] == 2 and selected["selectedChapterIds"] == ["102"]
    assert sorted(path.relative_to(Path.cwd()).as_posix() for path in Path.cwd().rglob("*.*")) == ["00002/00001.jpg", "00002/00002.jpg"]
    canonical: dict[str, Any] = action(namespace, {"action": "album", "albumId": "100", "chapterIds": ["102", "101"], "proxy": proxy}, "canonical")
    assert canonical["selectedChapterIds"] == ["101", "102"]
    for ids in (["101", "101"], ["999"]):
        expect_failure(partial(action, namespace, {"action": "album", "albumId": "100", "chapterIds": ids, "proxy": proxy}, "bad-chapter"))
    DECODED.clear()
    downloaded: dict[str, Any] = action(namespace, {"action": "download", "albumId": "100", "maxBytes": 1048576, "maxFiles": 4, "proxy": proxy}, "download")
    assert downloaded["files"] == 4 and len(DECODED) == 3 and all(count > 0 for count in DECODED)
    download_dir: Path = Path.cwd()
    files: list[Path] = sorted(download_dir.rglob("*.*"))
    assert [file.relative_to(download_dir).as_posix() for file in files] == ["00001/00001.jpg", "00001/00002.gif", "00002/00001.jpg", "00002/00002.jpg"]
    for file in files:
        with Image.open(file) as picture:
            assert picture.size == (16, 20) and picture.format in ("JPEG", "GIF")
            picture.verify()
    MODE = "summary-overcount"
    differing_download: dict[str, Any] = action(namespace, {"action": "download", "albumId": "100", "maxBytes": 1048576, "maxFiles": 4, "proxy": proxy}, "summary-current-directory-download")
    assert differing_download["files"] == differing_download["pageCount"] == 4 and differing_download["reportedPageCount"] == 7
    MODE = "summary-partial"
    expect_failure(lambda: action(namespace, {"action": "download", "albumId": "100", "maxBytes": 1048576, "maxFiles": 4, "proxy": proxy}, "summary-current-directory-missing-page"))
    MODE = "summary-zero"
    unreported_download: dict[str, Any] = action(namespace, {"action": "download", "albumId": "100", "maxBytes": 1048576, "maxFiles": 4, "proxy": proxy}, "summary-unreported-download")
    assert unreported_download["files"] == unreported_download["pageCount"] == 4 and "reportedPageCount" not in unreported_download
    MODE = "summary-zero-partial"
    expect_failure(lambda: action(namespace, {"action": "download", "albumId": "100", "maxBytes": 1048576, "maxFiles": 4, "proxy": proxy}, "summary-unreported-missing-page"))
    MODE = "partial"
    try:
        action(namespace, {"action": "download", "albumId": "100", "maxBytes": 1048576, "maxFiles": 4, "proxy": proxy}, "partial")
        raise AssertionError("partial success was accepted")
    except (ValueError, jm.JmcomicException) as error:
        assert not isinstance(error, AssertionError)
    MODE = "normal"
    resume_dir: Path = BASE / "resume-staging"
    checkpoint_dir: Path = BASE / "resume-private"
    resume_dir.mkdir()
    checkpoint_dir.mkdir()
    resume_request: dict[str, Any] = {"action": "download", "albumId": "100", "maxBytes": 1048576, "maxFiles": 4, "proxy": proxy}
    MODE = "partial"
    expect_failure(lambda: resume_action(namespace, resume_request, resume_dir, checkpoint_dir))
    partial_progress: dict[str, Any] = json.loads((checkpoint_dir / "progress.json").read_text())
    assert partial_progress["completedPages"] == 3 and partial_progress["totalPages"] == 4
    MODE = "normal"
    before: int = len(IMAGE_CALLS)
    resumed: dict[str, Any] = resume_action(namespace, resume_request, resume_dir, checkpoint_dir)
    progress: dict[str, Any] = json.loads((checkpoint_dir / "progress.json").read_text())
    assert resumed["files"] == 4 and len(IMAGE_CALLS) - before == 1
    assert progress["completedPages"] == 4 and progress["reusedPages"] == 3 and progress["bytes"] > 0
    assert not list(resume_dir.rglob("*.json"))
    # 损坏普通缓存必须重新获取；未登记页面也不能仅凭存在跳过传输。
    (resume_dir / "00001/00001.jpg").write_bytes(b"corrupt")
    receipts: dict[str, Any] = json.loads((checkpoint_dir / "checkpoint.json").read_text())
    receipts["pages"].pop("00002/00001.jpg")
    (checkpoint_dir / "checkpoint.json").write_text(json.dumps(receipts))
    before = len(IMAGE_CALLS)
    resume_action(namespace, resume_request, resume_dir, checkpoint_dir)
    assert len(IMAGE_CALLS) - before == 2
    pristine_receipts: str = (checkpoint_dir / "checkpoint.json").read_text()
    MODE = "metadata-drift"
    expect_failure(lambda: resume_action(namespace, resume_request, resume_dir, checkpoint_dir))
    MODE = "normal"
    expect_failure(lambda: namespace["run"]({**resume_request, "outputDir": str(resume_dir), "checkpointDir": str(checkpoint_dir), "binding": "c" * 64}))
    # 普通内容摘要被修改也不能当缓存命中，必须实际重新取得该页。
    receipts = json.loads(pristine_receipts)
    receipts["pages"]["00001/00001.jpg"]["sha256"] = "0" * 64
    (checkpoint_dir / "checkpoint.json").write_text(json.dumps(receipts))
    before = len(IMAGE_CALLS)
    resume_action(namespace, resume_request, resume_dir, checkpoint_dir)
    assert len(IMAGE_CALLS) - before == 1
    # 暂存中的硬链接和额外sidecar都属于不可信产物，整个尝试必须拒绝。
    page: Path = resume_dir / "00001/00001.jpg"
    outside: Path = BASE / "hardlink-source.jpg"
    page.rename(outside)
    os.link(outside, page)
    expect_failure(lambda: resume_action(namespace, resume_request, resume_dir, checkpoint_dir))
    page.unlink()
    outside.rename(page)
    (resume_dir / "unexpected.json").write_text("{}")
    expect_failure(lambda: resume_action(namespace, resume_request, resume_dir, checkpoint_dir))
    (resume_dir / "unexpected.json").unlink()
    # 修改元信息摘要或请求绑定时拒绝整个尝试，不复用或发布旧页面。
    receipts = json.loads((checkpoint_dir / "checkpoint.json").read_text())
    receipts["metadata"] = "0" * 64
    (checkpoint_dir / "checkpoint.json").write_text(json.dumps(receipts))
    expect_failure(lambda: resume_action(namespace, resume_request, resume_dir, checkpoint_dir))
    (checkpoint_dir / "checkpoint.json").write_text(pristine_receipts)
    expect_failure(lambda: resume_action(namespace, {**resume_request, "maxFiles": 3}, resume_dir, checkpoint_dir))
    expect_failure(lambda: resume_action(namespace, {**resume_request, "maxBytes": 10}, resume_dir, checkpoint_dir))
    assert not NETWORK_CALLS
    for label, byte_limit, file_limit in (("file-budget", 1048576, 3), ("byte-budget", 10, 4)):
        try:
            action(namespace, {"action": "download", "albumId": "100", "maxBytes": byte_limit,
                               "maxFiles": file_limit, "proxy": proxy}, label)
            raise AssertionError("download budget was ignored")
        except (ValueError, jm.JmcomicException) as error:
            assert not isinstance(error, AssertionError)
    MODE = "partial"
    partial_protocol: Path = BASE / "partial-protocol"
    partial_protocol.mkdir()
    os.chdir(partial_protocol)
    original_stdin: Any = sys.stdin
    original_stdout: Any = sys.stdout
    original_stderr: Any = sys.stderr

    # 原始异常可能含路径、上游地址或凭据，协议只能返回固定回退原因。
    def raises_sensitive_error(request: object) -> dict[str, Any]:
        """模拟异常原文包含敏感字段时的桥接边界。"""
        raise ValueError("https://private.invalid/path token=fixture-secret")

    try:
        sys.stdin = io.TextIOWrapper(io.BytesIO(json.dumps({"action": "download", "albumId": "100", "maxBytes": 1048576,
            "maxFiles": 4, "outputDir": str(partial_protocol), "proxy": proxy}).encode()))
        sys.stdout = io.StringIO()
        sys.stderr = io.StringIO()
        assert namespace["main"]() == 0
        assert json.loads(sys.stdout.getvalue()) == {"error": "漫画下载未完整，请检查来源或重新选择章节后重试"}
        assert "fixture raw" not in sys.stdout.getvalue() and sys.stderr.getvalue() == ""

        original_run = namespace["run"]
        namespace["run"] = raises_sensitive_error
        sys.stdin = io.TextIOWrapper(io.BytesIO(b'{"action":"download"}'))
        sys.stdout = io.StringIO()
        assert namespace["main"]() == 0
        assert json.loads(sys.stdout.getvalue()) == {"error": "漫画插件未能完成请求，请检查来源网络、依赖和预算后重试"}
        assert "private.invalid" not in sys.stdout.getvalue() and "fixture-secret" not in sys.stdout.getvalue()
        assert sys.stderr.getvalue() == ""
        namespace["run"] = original_run
    finally:
        sys.stdin, sys.stdout, sys.stderr = original_stdin, original_stdout, original_stderr
    assert PROXIES and all(item == {"http": proxy, "https": proxy} for item in PROXIES)
    assert not NETWORK_CALLS
    verify_atomic_replacement(namespace)
    print("开始核验真实封面解码、回环代理和传输预算")
    client_count: int = len(PROXIES)
    cover: dict[str, Any] = verify_cover(namespace, original_http)
    # 封面不应创建漫画 API 客户端，避免离线元数据替身掩盖额外的上游访问。
    assert not NETWORK_CALLS and len(PROXIES) == client_count
    report: dict[str, Any] = {"dependency": "jmcomic==2.7.12", "realDownloader": True, "isolatedSubprocessProbe": True,
        "cover": {"pillow": "13.0.0", "curlCffi": "0.17.0", **cover, "passed": ["fixed paths and rejected caller URL", "authenticated loopback proxy", "redirect disabled and candidate fallback", "invalid image rejection", "hard/runtime pixel budgets", "bounded JPEG without EXIF and protocol budget"]},
        "realClientConstruction": True, "bootstrapCharacters": len(program), "addressConfiguration": "all four API/image update combinations, real option domain resolution, discovery flow and frontend status envelope", "networkOverridden": ["domain-list transport response", "album/photo metadata", "search response", "image response"],
        "realNetworkCalls": len(NETWORK_CALLS), "passed": ["probe", "search totalPages, last page and actual order/time query", "numeric redirect", "empty search", "album chapter page counts", "bounded current directory and reported total difference", "empty chapter failover and exhausted retry", "duplicate source pages and chapter alias rejection", "canonical selected chapters and selected completeness", "invalid/duplicate selection rejection", "4-page 2-chapter real decode", "gif preservation", "partial rejection with both matching and differing reported totals", "private page progress", "3-page verified resume with only 1 actual image fetch", "corrupt/unreceipted page refetch", "checkpoint metadata digest rejection", "real source semantics and request binding drift rejection", "tampered content digest refetch", "hardlink/sidecar rejection", "retained staging page/byte budget rejection", "file/byte budget rejection", "safe partial-failure protocol error", "explicit proxy binding", "bounded atomic replacement contention retry"]}
    (BASE / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False))
    print("真实桥接离线核验通过，证据：" + str(BASE / "report.json"))


if __name__ == "__main__":
    raise SystemExit(run_cli(main))
