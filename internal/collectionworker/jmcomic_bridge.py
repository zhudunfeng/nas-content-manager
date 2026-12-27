"""通过固定 JSON 协议调用受控 JMComic，不加载外部脚本、YAML 或账号。"""

from __future__ import annotations

import base64
import contextlib
from datetime import datetime, timezone
import hashlib
import importlib.metadata
from io import BytesIO
import json
import logging
import os
from pathlib import Path
import re
import stat
import sys
import threading
import time
import unicodedata
from typing import Any
from urllib.parse import urlsplit
import warnings


VERSION: str = "2.7.12"  # 唯一通过固定适配协议核验的上游版本。
MAX_FILES: int = 10000  # 执行端允许的绝对图片数上限。
MAX_CHAPTERS: int = 10000  # 完整漫画目录的章节数预算。
COVER_INPUT_BYTES: int = 2 << 20  # 单次封面上游响应最多2 MiB。
COVER_INPUT_PIXELS: int = 4000000  # 封面解码最多400万像素，且不超过设置中的单图预算。
COVER_OUTPUT_BYTES: int = 192 << 10  # JPEG输出最多192 KiB，与Go契约一致。
COVER_EDGE: int = 640  # 缩略图最大边长，与Go契约一致。
MAX_PIXELS: int = 40000000  # 单张图片的最大像素数，限制异常解码开销。
CHAPTER_ATTEMPTS: int = 4  # 章节接口返回空图片列表时，最多调用原客户端四次。
ATOMIC_RETRIES: int = 20  # Windows短暂只读句柄竞争时的原子替换重试次数。
ATOMIC_RETRY_SECONDS: float = 0.01  # 每次原子替换竞争等待10毫秒，最多等待200毫秒。
ALBUM_ID: re.Pattern[str] = re.compile(r"[1-9][0-9]{0,11}\Z")  # 严格正整数编号。
RUNTIME_FIELDS: dict[str, tuple[int, int, int]] = {
    "keywordCharacters": (120, 1, 2000),  # 查询Unicode字符预算。
    "searchPages": (1000, 1, 100000),  # 查询页码预算。
    "searchItems": (100, 1, 1000),  # 单页结果预算。
    "jmCataloguePages": (10000, 1, 100000),  # 完整目录页数预算。
    "jmCatalogueChapters": (10000, 1, 100000),  # 完整目录章节预算。
    "jmPhotoConcurrent": (1, 1, 32),  # 同时处理章节数量。
    "jmImageConcurrent": (1, 1, 32),  # 每章同时下载图片数量。
    "jmRequestSeconds": (20, 1, 3600),  # 单次请求超时秒数。
    "jmRequestRetries": (1, 0, 100),  # 请求额外重试次数。
    "jmEmptyChapterAttempts": (4, 1, 100),  # 空目录尝试次数。
    "jmImagePixels": (40000000, 1, 400000000),  # 单图宽乘高预算。
    "jmReusePages": (1, 0, 1),  # 仅复用重验通过页面的开关。
    "jmTags": (20, 0, 1000),  # 每项搜索标签数量。
    "jmInputBytes": (16384, 16384, 1048576),  # 桥接请求字节预算。
    "jmOutputBytes": (262144, 4096, 16777216),  # 桥接响应字节预算。
    "jmCheckpointBytes": (4194304, 4096, 67108864),  # 私密页面凭据字节预算。
}  # 仅固定数字配置可传入上游选项。
RUNTIME: dict[str, int] = {key: field[0] for key, field in RUNTIME_FIELDS.items()}  # 本进程独立运行快照。


def configure_runtime(value: object) -> None:
    """校验可信数值并重新生成默认快照，避免直接调用时跨任务残留。"""
    global RUNTIME, MAX_FILES, MAX_CHAPTERS, MAX_PIXELS, CHAPTER_ATTEMPTS
    if not isinstance(value, dict) or set(value) - set(RUNTIME_FIELDS) or any(type(item) is not int for item in value.values()):
        raise ValueError("invalid request")
    selected: dict[str, int] = {}
    for key, (default, minimum, maximum) in RUNTIME_FIELDS.items():
        selected[key] = integer(value.get(key, default), minimum, maximum)
    RUNTIME = selected
    MAX_FILES = selected["jmCataloguePages"]
    MAX_CHAPTERS = selected["jmCatalogueChapters"]
    MAX_PIXELS = selected["jmImagePixels"]
    CHAPTER_ATTEMPTS = selected["jmEmptyChapterAttempts"]


def album_id(value: object) -> str:
    """只接受没有前导零、地址或命令语义的漫画编号。"""
    if not isinstance(value, str) or ALBUM_ID.fullmatch(value) is None:
        raise ValueError("invalid album")
    return value


def integer(value: object, minimum: int, maximum: int) -> int:
    """拒绝布尔值及超出明确业务预算的整数。"""
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError("invalid number")
    return value


def text(value: object, maximum: int) -> str:
    """把上游展示元信息收敛为有界且没有控制字符的纯文本。"""
    return "".join(ch for ch in str(value) if ch.isprintable()).strip()[:maximum]


def album_data(album: Any, client: Any, selection: list[str]) -> dict[str, Any]:
    """读取真实章节页数并以全本顺序规范化显式选择。"""
    chapters: list[str] = [album_id(str(photo.photo_id)) for photo in album]
    if not chapters or len(chapters) > MAX_CHAPTERS or len(set(chapters)) != len(chapters):
        raise ValueError("invalid chapters")
    if len(set(selection)) != len(selection) or any(aid not in chapters for aid in selection):
        raise ValueError("invalid selection")
    details: list[dict[str, Any]] = []
    pages: int = 0
    for expected_id, photo in zip(chapters, album):
        client.check_photo(photo)
        if (album_id(str(photo.photo_id)) != expected_id or not isinstance(photo.page_arr, list)
                or any(not isinstance(name, str) or not name for name in photo.page_arr)
                or len(set(photo.page_arr)) != len(photo.page_arr)):
            raise ValueError("invalid chapter pages")
        count: int = integer(len(photo), 1, MAX_FILES - pages)
        pages += count
        details.append({"id": expected_id, "title": text(photo.name, 160), "pageCount": count})
    reported_pages: int = integer(album.page_count, 0, MAX_FILES)
    # 来源返回 0 时表示没有可用的全本统计；实际章节仍须逐章验证，不能用统计补造页面。
    result: dict[str, Any] = {
        "albumId": album_id(str(album.album_id)),
        "title": text(album.name, 160),
        "pageCount": pages,
        "chapters": chapters,
        "files": 0,
        "chapterDetails": details,
        "selectedChapterIds": [aid for aid in chapters if not selection or aid in selection],
    }
    if reported_pages and reported_pages != pages:
        result["reportedPageCount"] = reported_pages
    return result


def digest(value: Any) -> str:
    """把受控身份或图片语义转换为不泄露来源地址的固定摘要。"""
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def safe_directory(path: Path) -> None:
    """拒绝任何链接、目录别名或非普通目录。"""
    if not path.is_absolute() or path.is_symlink() or path.resolve(strict=True) != path or not path.is_dir():
        raise ValueError("invalid private directory")


def atomic_json(path: Path, value: Any) -> None:
    """仅在受控私密目录原子替换检查点，临时文件永不进入暂存产物。"""
    safe_directory(path.parent)
    temporary: Path = path.with_suffix(".tmp")
    if temporary.is_symlink() or (temporary.exists() and (not temporary.is_file() or temporary.stat().st_nlink != 1)):
        raise ValueError("invalid checkpoint temporary")
    encoded: str = json.dumps(value, separators=(",", ":"))
    if len(encoded.encode("utf-8")) > RUNTIME["jmCheckpointBytes"]:
        raise ValueError("download budget exceeded")
    descriptor: int = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as output:
        output.write(encoded)
        output.flush()
        os.fsync(output.fileno())
    # Windows读取进度的短暂句柄可能阻止替换；只对权限竞争有限等待，始终保留旧完整快照。
    for attempt in range(ATOMIC_RETRIES):
        try:
            os.replace(temporary, path)
            return
        except PermissionError:
            if attempt + 1 == ATOMIC_RETRIES:
                raise
            time.sleep(ATOMIC_RETRY_SECONDS)


def proxy_address(value: object) -> str:
    """只接受执行端生成的带认证本机 HTTP 代理。"""
    if not isinstance(value, str) or len(value) > 2048:
        raise ValueError("invalid proxy")
    parsed = urlsplit(value)
    if (parsed.scheme != "http" or parsed.hostname != "127.0.0.1"
            or not parsed.username or not parsed.password or not parsed.port
            or parsed.path or parsed.query or parsed.fragment):
        raise ValueError("invalid proxy")
    return value


def configure_addresses(jmcomic: Any, value: object) -> dict[str, Any]:
    """应用由服务端校验的完整地址快照，依赖模块仅在本次隔离子进程内修改。"""
    fields: set[str] = {"apiDomains", "imageDomains", "htmlDomains", "domainServerUrls", "redirectUrl", "publicationUrl", "autoUpdateApi", "autoUpdateImages"}
    if not isinstance(value, dict) or set(value) != fields or len(json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")) > 8192:
        raise ValueError("invalid addresses")
    for key in ("autoUpdateApi", "autoUpdateImages"):
        if type(value[key]) is not bool:
            raise ValueError("invalid addresses")
    for key in ("apiDomains", "imageDomains", "htmlDomains", "domainServerUrls"):
        entries: object = value[key]
        if (not isinstance(entries, list) or len(entries) > 8
                or (key in ("apiDomains", "imageDomains") or key == "domainServerUrls" and value["autoUpdateApi"]) and not entries):
            raise ValueError("invalid addresses")
        if any(not isinstance(entry, str) for entry in entries) or len({entry.lower() for entry in entries}) != len(entries):
            raise ValueError("invalid addresses")
        for entry in entries:
            validate_address(entry, key == "domainServerUrls")
    for key in ("redirectUrl", "publicationUrl"):
        validate_address(value[key], True)
    config: Any = jmcomic.JmModuleConfig
    config.DOMAIN_API_LIST = list(value["apiDomains"])
    config.DOMAIN_IMAGE_LIST = list(value["imageDomains"])
    config.DOMAIN_HTML_LIST = list(value["htmlDomains"])
    config.API_URL_DOMAIN_SERVER_LIST = list(value["domainServerUrls"])
    config.JM_REDIRECT_URL, config.JM_PUB_URL = value["redirectUrl"], value["publicationUrl"]
    config.DOMAIN_API_UPDATED_LIST = None  # 地址发现缓存不跨本次配置复用。
    config.FLAG_API_CLIENT_AUTO_UPDATE_DOMAIN = value["autoUpdateApi"]
    config.APP_HEADERS_TEMPLATE = {**config.APP_HEADERS_TEMPLATE, "Referer": "https://" + value["apiDomains"][0]}
    config.APP_HEADERS_IMAGE = {**config.APP_HEADERS_IMAGE, "Referer": "https://" + value["apiDomains"][0]}
    config.HTML_HEADERS_TEMPLATE = {**config.HTML_HEADERS_TEMPLATE, "referer": "https://" + (value["htmlDomains"][0] if value["htmlDomains"] else urlsplit(value["redirectUrl"]).netloc) + "/"}
    return value


def validate_address(value: object, endpoint: bool) -> None:
    """再次核验桥接协议地址语法；真正DNS与IP权限仍由认证代理执行。"""
    if not isinstance(value, str) or not value or value != value.strip() or len(value) > (1024 if endpoint else 253) or re.search(r"[\s\\\x00-\x1f]", value):
        raise ValueError("invalid addresses")
    parsed: Any = urlsplit(value if endpoint else "https://" + value)
    if parsed.scheme != "https" or parsed.username is not None or parsed.password is not None or parsed.query or parsed.fragment or "#" in value or "?" in value or not parsed.hostname:
        raise ValueError("invalid addresses")
    if not endpoint and (parsed.path or parsed.netloc != value):
        raise ValueError("invalid addresses")
    if parsed.port is not None and not 1 <= parsed.port <= 65535:
        raise ValueError("invalid addresses")


def address_status(jmcomic: Any, client: Any, settings: dict[str, Any] | None) -> dict[str, Any] | None:
    """返回有界实际地址观察，展示更新结果，不参与资源内容身份。"""
    config: Any = jmcomic.JmModuleConfig
    if config.FLAG_API_CLIENT_AUTO_UPDATE_DOMAIN and config.DOMAIN_API_UPDATED_LIST == []:
        return None  # API发现失败仍可用默认节点搜索，但不能覆盖上次成功更新事实。
    addresses: dict[str, Any] = {"apiDomains": list(client.domain_list), "imageDomains": list(config.DOMAIN_IMAGE_LIST)[:8],
        "htmlDomains": list(config.DOMAIN_HTML_LIST or []), "domainServerUrls": list(config.API_URL_DOMAIN_SERVER_LIST),
        "redirectUrl": config.JM_REDIRECT_URL, "publicationUrl": config.JM_PUB_URL,
        "autoUpdateApi": settings["autoUpdateApi"] if settings else config.FLAG_API_CLIENT_AUTO_UPDATE_DOMAIN,
        "autoUpdateImages": settings["autoUpdateImages"] if settings else config.FLAG_API_CLIENT_AUTO_UPDATE_DOMAIN}
    # 上游返回的节点也必须符合有限结构，禁止原始任意响应直接回显。
    for key in ("apiDomains", "imageDomains"):
        if not 1 <= len(addresses[key]) <= 8:
            raise ValueError("invalid addresses")
        for entry in addresses[key]:
            validate_address(entry, False)
    # 保留UTC微秒供控制面排序，同秒内后到的旧快照不能因时间截断而覆盖新值。
    return {"addresses": addresses, "updatedAt": datetime.now(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")}


def read_cover(jmcomic: Any, aid: str, proxy: str) -> dict[str, str]:
    """通过来源图床和受控代理读取单张封面，归一化为小尺寸JPEG。"""
    from curl_cffi import CurlOpt, requests
    from curl_cffi.curl import CURL_WRITEFUNC_ERROR
    from PIL import Image

    output_limit: int = min(COVER_OUTPUT_BYTES, (RUNTIME["jmOutputBytes"] - 64) // 4 * 3)
    options: dict[Any, Any] = {CurlOpt.NOPROXY: b"", CurlOpt.MAXFILESIZE_LARGE: COVER_INPUT_BYTES}
    headers: dict[str, str] = {**jmcomic.JmModuleConfig.APP_HEADERS_IMAGE, "Accept-Encoding": "identity"}
    with requests.Session(trust_env=False, proxy=proxy, curl_options=options) as session:
        for domain in jmcomic.JmModuleConfig.DOMAIN_IMAGE_LIST[:8]:
            validate_address(domain, False)
            for size in ("_3x4", ""):
                incoming: bytearray = bytearray()

                def receive(chunk: bytes) -> int:
                    """限制无长度或分块响应；超限时立即中止传输。"""
                    if len(incoming) + len(chunk) > COVER_INPUT_BYTES:
                        return CURL_WRITEFUNC_ERROR
                    incoming.extend(chunk)
                    return len(chunk)

                url: str = jmcomic.JmcomicText.get_album_cover_url(aid, image_domain=domain, size=size)
                try:
                    # 禁止跳转；不接收浏览器给出的地址，也不直接连接图床。
                    response = session.get(url, headers=headers, accept_encoding=None, allow_redirects=False,
                                           timeout=min(3, RUNTIME["jmRequestSeconds"]), content_callback=receive)
                    if response.status_code != 200 or not incoming:
                        continue
                    with Image.open(BytesIO(incoming), formats=("JPEG", "PNG", "WEBP")) as image:
                        if image.width * image.height > min(COVER_INPUT_PIXELS, MAX_PIXELS):
                            continue
                        image.thumbnail((COVER_EDGE, COVER_EDGE))
                        with image.convert("RGB") as normalized:
                            # 仅重编码像素，不把源文件、EXIF或地址传回浏览器。
                            for quality in (82, 65, 45):
                                with BytesIO() as result:
                                    normalized.save(result, format="JPEG", quality=quality)
                                    if result.tell() <= output_limit:
                                        return {"jpeg": base64.b64encode(result.getvalue()).decode("ascii")}
                except (requests.RequestsError, OSError, ValueError, Image.DecompressionBombError, Image.DecompressionBombWarning):
                    continue
    raise ValueError("cover unavailable")


def run(request: dict[str, Any]) -> dict[str, Any]:
    """用固定选项调度探测、搜索、预览或完整漫画下载。"""
    configure_runtime(request.get("runtimeLimits", {}))
    request = {key: value for key, value in request.items() if key != "runtimeLimits"}
    settings_lock: Any = threading.RLock()  # 保护上游进程内地址发现开关。
    # 导入和上游日志均被外层重定向，只有最后的协议 JSON 可以写入标准输出。
    import jmcomic
    from PIL import Image

    if importlib.metadata.version("jmcomic") != VERSION:
        raise RuntimeError("unsupported dependency")
    jmcomic.disable_jm_log()
    Image.MAX_IMAGE_PIXELS = MAX_PIXELS
    warnings.simplefilter("error", Image.DecompressionBombWarning)
    action: object = request.get("action")
    if action == "probe":
        if set(request) != {"action"}:
            raise ValueError("invalid probe")
        return {"version": VERSION, "protocolVersion": 1}

    settings: dict[str, Any] | None = configure_addresses(jmcomic, request["jmcomicAddresses"]) if "jmcomicAddresses" in request else None

    class FixedApiClient(jmcomic.JmApiClient):
        """沿用固定 API 客户端，在真实章节返回空目录时有限切换节点。"""

        def setting(self) -> jmcomic.JmApiResp:
            """将图床更新与API发现开关分离，保持上游认证和版本处理。"""
            if settings is None:
                return super().setting()
            with settings_lock:
                previous: bool = jmcomic.JmModuleConfig.FLAG_API_CLIENT_AUTO_UPDATE_DOMAIN
                jmcomic.JmModuleConfig.FLAG_API_CLIENT_AUTO_UPDATE_DOMAIN = False
                try:
                    response: jmcomic.JmApiResp = super().setting()
                finally:
                    jmcomic.JmModuleConfig.FLAG_API_CLIENT_AUTO_UPDATE_DOMAIN = previous
                if settings["autoUpdateImages"]:
                    jmcomic.JmModuleConfig.register_image_domain(response.model_data.get("img_host", None))
                    jmcomic.JmModuleConfig.DOMAIN_IMAGE_LIST = jmcomic.JmModuleConfig.DOMAIN_IMAGE_LIST[:8]
                return response

        def req_api(self, url: str, get: bool = True, require_success: bool = True, **kwargs: Any) -> jmcomic.JmApiResp:
            """仅重试成功响应中的空章节，不重试或掩盖不匹配的非空目录。"""
            if urlsplit(url).path != self.API_CHAPTER or not get or not require_success:
                return super().req_api(url, get, require_success, **kwargs)
            for attempt in range(CHAPTER_ATTEMPTS):
                response: jmcomic.JmApiResp = super().req_api(url, get, require_success, **kwargs)
                if not response.encoded_data:
                    return response  # 保留上游的缺失章节诊断。
                payload: Any = response.res_data
                images: object = payload.get("images") if isinstance(payload, dict) else None
                if images != []:
                    return response
                # 只对上游既有候选记一次失败，让下次请求沿用原客户端的节点选择与受控代理。
                if attempt + 1 < CHAPTER_ATTEMPTS:
                    node: str = urlsplit(response.resp.request.url).netloc
                    if node in self.domain_list:
                        self._record_domain_failure(node)
            raise ValueError("empty chapter pages")

    # 仅替换此独立桥接进程内固定 api 实现，保留上游类型、认证和域名发现行为。
    jmcomic.JmModuleConfig.register_client(FixedApiClient)
    proxy: str = proxy_address(request.get("proxy"))
    # 初始化域名发现与实际 API、图床请求都显式绑定同一受控代理。
    proxies: dict[str, str] = {"http": proxy, "https": proxy}
    jmcomic.JmModuleConfig.DEFAULT_PROXIES = proxies
    if action == "cover":
        required_cover: set[str] = {"action", "albumId", "proxy"}
        if not required_cover <= set(request) or set(request) - required_cover - {"jmcomicAddresses"}:
            raise ValueError("invalid cover request")
        return read_cover(jmcomic, album_id(request.get("albumId")), proxy)
    base: Path = Path.cwd()
    maximum: int = MAX_FILES
    max_bytes: int = 0
    requested_id: str = ""
    selection: list[str] = []  # 空选择保留旧协议的全本下载语义。
    checkpoint: Path | None = None  # 检查点只能位于执行端私密目录。
    binding: str = ""  # 绑定本操作请求与预览的不可逆摘要。
    if action in ("album", "download"):
        requested_id = album_id(request.get("albumId"))
        raw_selection: object = request.get("chapterIds", [])
        if not isinstance(raw_selection, list) or len(raw_selection) > MAX_CHAPTERS:
            raise ValueError("invalid selection")
        selection = [album_id(value) for value in raw_selection]
        if len(set(selection)) != len(selection):
            raise ValueError("duplicate chapter")
    if action == "download":
        maximum = integer(request.get("maxFiles"), 1, MAX_FILES)
        max_bytes = integer(request.get("maxBytes"), 1, 1 << 40)
        directory: object = request.get("outputDir")
        if not isinstance(directory, str) or not Path(directory).is_absolute():
            raise ValueError("invalid output")
        base = Path(directory)
        safe_directory(base)
        if base != Path.cwd().resolve():
            raise ValueError("invalid staging")
        if "checkpointDir" in request:
            checkpoint = Path(str(request["checkpointDir"]))
            safe_directory(checkpoint)
            if checkpoint == base or checkpoint.is_relative_to(base) or base.is_relative_to(checkpoint):
                raise ValueError("checkpoint intersects staging")
            binding = str(request.get("binding", ""))
            if re.fullmatch(r"[a-f0-9]{64}", binding) is None:
                raise ValueError("invalid binding")
        elif any(base.iterdir()):
            raise ValueError("resume without checkpoint")

    class FixedOption(jmcomic.JmOption):
        """固定数字目录和图片名，任何上游标题均不参与文件系统路径。"""

        chapter_order: dict[str, int] = {}  # 当前完整漫画的章节编号与连续顺序。

        def decide_image_save_dir(self, photo: Any, ensure_exists: bool = True) -> str:
            """把章节编号映射为本操作根目录内的固定数字子目录。"""
            index: int = self.chapter_order[album_id(str(photo.photo_id))]
            target: Path = base / f"{index:05d}"
            if ensure_exists:
                target.mkdir(mode=0o700, exist_ok=True)
            if target.is_symlink() or target.resolve() != target:
                raise ValueError("invalid chapter path")
            return str(target)

        def decide_image_filename(self, image: Any) -> str:
            """使用章节内真实页序号生成稳定文件名。"""
            return f"{integer(image.index, 1, maximum):05d}"

        def decide_image_suffix(self, image: Any) -> str:
            """保留动图，其余图片解码后统一保存为可独立核验的 JPEG。"""
            return ".gif" if image.is_gif else ".jpg"

    option: FixedOption = FixedOption.construct({
        "log": False,  # 关闭可能包含来源地址、关键词和标题的上游日志。
        "auth": {},  # 不提供账号、Cookie 或环境变量认证配置。
        "dir_rule": {"rule": "Bd", "base_dir": str(base)},  # 固定独占暂存根。
        "download": {
            "cache": False,  # 仅由下载钩子完成摘要和真实图片复核后逐页启用复用。
            "threading": {"image": RUNTIME["jmImageConcurrent"], "photo": RUNTIME["jmPhotoConcurrent"]},  # 可信快照控制两层并发。
            "image": {"decode": True, "suffix": ".jpg"},  # 解码原始页并固定图片格式。
        },
        "client": {
            "impl": "api",  # 仅使用核验过的 API 客户端。
            "cache": False,  # 不把用户查询写入跨任务缓存。
            "retry_times": RUNTIME["jmRequestRetries"],  # 有限重试，生命周期另由执行端取消控制。
            "postman": {
                "type": "curl_cffi",  # 仅允许锁定依赖中的固定 HTTP 实现。
                "meta_data": {"proxies": proxies, "timeout": RUNTIME["jmRequestSeconds"]},  # 请求预算与受控代理。
            },
        },
        "plugins": {"dependencies_strategy": "failed-fast"},  # 禁止运行时自动安装依赖。
    })
    if action == "search":
        if not {"action", "query", "page", "proxy"} <= set(request) or set(request) - {"action", "query", "page", "proxy", "orderBy", "time", "jmcomicAddresses"}:
            raise ValueError("invalid search")
        query: object = request.get("query")
        page: int = integer(request.get("page"), 1, RUNTIME["searchPages"])
        if (not isinstance(query, str) or not 1 <= len(query) <= RUNTIME["keywordCharacters"]
                or query != query.strip() or any(unicodedata.category(ch) == "Cc" for ch in query)):
            raise ValueError("invalid query")
        order: object = request.get("orderBy", "mr")
        period: object = request.get("time", "a")
        if order not in ("mr", "mv", "mp", "tf") or period not in ("a", "t", "w", "m"):
            raise ValueError("invalid search filter")
        client: Any = option.new_jm_client()
        result: Any = client.search_site(query, page=page, order_by=order, time=period)
        items: list[dict[str, Any]] = []
        for aid, title, tags in result.iter_id_title_tag():
            if len(items) == RUNTIME["searchItems"]:
                raise ValueError("too many results")
            items.append({"albumId": album_id(str(aid)), "title": text(title, 160),
                          "tags": [text(tag, 160) for tag in list(tags)[:RUNTIME["jmTags"]]]})
        total_pages: int = integer(result.page_count, 0, 100000000)
        return {"query": query, "page": page, "total": integer(result.total, 0, 100000000),
                "totalPages": total_pages, "hasNext": page < total_pages, "items": items,
                "jmcomicAddressStatus": address_status(jmcomic, client, settings)}
    if action == "addresses":
        if set(request) - {"action", "proxy", "jmcomicAddresses"}:
            raise ValueError("invalid request")
        client: Any = option.new_jm_client()
        if jmcomic.JmModuleConfig.FLAG_API_CLIENT_AUTO_UPDATE_DOMAIN and not jmcomic.JmModuleConfig.DOMAIN_API_UPDATED_LIST:
            raise ValueError("address discovery failed")
        return address_status(jmcomic, client, settings)
    if action == "album":
        if not {"action", "albumId", "proxy"} <= set(request) or set(request) - {"action", "albumId", "proxy", "chapterIds", "jmcomicAddresses"}:
            raise ValueError("invalid album request")
        client: Any = option.new_jm_client()
        metadata: dict[str, Any] = album_data(client.get_album_detail(requested_id), client, selection)
        metadata["jmcomicAddressStatus"] = address_status(jmcomic, client, settings)
        return metadata
    required: set[str] = {"action", "albumId", "outputDir", "maxBytes", "maxFiles", "proxy"}
    if action != "download" or not required <= set(request) or set(request) - required - {"chapterIds", "checkpointDir", "binding", "jmcomicAddresses"}:
        raise ValueError("invalid action")
    if ("checkpointDir" in request) != ("binding" in request):
        raise ValueError("incomplete checkpoint request")

    class FixedDownloader(jmcomic.JmDownloader):
        """逐章逐页核验预算和解码结果，拒绝任何部分成功产物。"""

        def __init__(self, fixed_option: FixedOption) -> None:
            """为一次完整漫画下载初始化独立计数与客户端。"""
            self.files: int = 0  # 真实完成并验证的图片数。
            self.bytes: int = 0  # 已验证图片的累计字节数。
            self.photo_pages: int = 0  # 章节元数据实际声明的页数之和。
            self.paths: set[str] = set()  # 防止图片顺序或路径重复覆盖。
            self.metadata: dict[str, Any] = {}  # 下载前绑定的完整漫画身份。
            self.expected: dict[str, str] = {}  # 每个固定输出路径对应的来源语义摘要。
            self.receipts: dict[str, Any] = {}  # 仅保存真实验证通过的页面凭据。
            self.completed: set[str] = set()  # 本次已验证完成的相对页面集合。
            self.total: int = 0  # 本次冻结选择要求的完整页数。
            self.reused: int = 0  # 本次复用且重新验证的页面数。
            self.metadata_hash: str = ""  # 全本与选章元信息绑定摘要。
            self.state_lock: Any = threading.RLock()  # 串行保护累计计数、可信页面和原子快照。
            super().__init__(fixed_option)

        def before_album(self, album: Any) -> None:
            """在传输图片之前验证完整漫画身份和页数预算。"""
            self.metadata = album_data(album, self.client, selection)
            if self.metadata["albumId"] != requested_id:
                raise ValueError("album alias forbidden")
            option.chapter_order = {aid: i + 1 for i, aid in enumerate(self.metadata["chapters"])}
            selected: list[str] = self.metadata["selectedChapterIds"]
            self.total = sum(chapter["pageCount"] for chapter in self.metadata["chapterDetails"] if chapter["id"] in selected)
            if self.total > maximum:
                raise ValueError("selected page budget exceeded")
            # 预先绑定每页来源语义；文件名存在从来不是可信缓存的依据。
            for photo in album:
                if str(photo.photo_id) not in selected:
                    continue
                self.client.check_photo(photo)
                for picture in photo:
                    relative: str = f"{option.chapter_order[str(photo.photo_id)]:05d}/{picture.index:05d}" + (".gif" if picture.is_gif else ".jpg")
                    if relative in self.expected:
                        raise ValueError("duplicate expected page")
                    self.expected[relative] = digest([str(photo.photo_id), picture.index, str(picture.scramble_id), picture.img_url, picture.query_params])
            if len(self.expected) != self.total:
                raise ValueError("invalid expected pages")
            identity: dict[str, Any] = {key: value for key, value in self.metadata.items() if key != "title"}
            identity["chapterDetails"] = [{"id": chapter["id"], "pageCount": chapter["pageCount"]} for chapter in self.metadata["chapterDetails"]]
            self.metadata_hash = digest([identity, self.expected])
            if checkpoint is not None:
                receipt_path: Path = checkpoint / "checkpoint.json"
                if receipt_path.exists() or receipt_path.is_symlink():
                    if receipt_path.is_symlink() or not receipt_path.is_file() or receipt_path.stat().st_nlink != 1 or receipt_path.stat().st_size > RUNTIME["jmCheckpointBytes"]:
                        raise ValueError("invalid checkpoint")
                    saved: Any = json.loads(receipt_path.read_text(encoding="utf-8"))
                    if (not isinstance(saved, dict) or set(saved) != {"binding", "metadata", "pages"}
                            or saved["binding"] != binding or saved["metadata"] != self.metadata_hash
                            or not isinstance(saved["pages"], dict) or len(saved["pages"]) > self.total):
                        raise ValueError("checkpoint identity drift")
                    self.receipts = saved["pages"]
                    if any(key not in self.expected for key in self.receipts):
                        raise ValueError("unexpected checkpoint page")
            for path in base.rglob("*"):
                if path.is_symlink() or path.resolve() != path:
                    raise ValueError("linked staging entry")
                relative = path.relative_to(base).as_posix()
                if path.is_dir():
                    if not any(key.startswith(relative + "/") for key in self.expected):
                        raise ValueError("unexpected chapter directory")
                elif not path.is_file() or path.stat().st_nlink != 1 or relative not in self.expected:
                    raise ValueError("unexpected staging file")
            self.save_progress()
            super().before_album(album)

        def do_filter(self, detail: Any) -> Any:
            """仅过滤章节集合，保留选中章节的全部图片。"""
            if detail.is_album():
                return [photo for photo in detail if str(photo.photo_id) in self.metadata["selectedChapterIds"]]
            return detail

        def before_photo(self, photo: Any) -> None:
            """在每章开始前检查实际页数，防止隐含超量下载。"""
            with self.state_lock:
                self.photo_pages += integer(len(photo), 1, maximum)
                expected_count: int = next(chapter["pageCount"] for chapter in self.metadata["chapterDetails"] if chapter["id"] == str(photo.photo_id))
                if str(photo.photo_id) not in self.metadata["selectedChapterIds"] or len(photo) != expected_count or self.photo_pages > self.total:
                    raise ValueError("page budget exceeded")
                super().before_photo(photo)

        def before_image(self, image: Any, img_save_path: str) -> None:
            """保证每页只写入一次固定根内路径。"""
            with self.state_lock:
                if img_save_path in self.paths or not Path(img_save_path).is_relative_to(base):
                    raise ValueError("duplicate image")
                self.paths.add(img_save_path)
                target: Path = Path(img_save_path)
                relative: str = target.relative_to(base).as_posix()
                if relative not in self.expected:
                    raise ValueError("unselected image")
                image.cache = False
                if target.exists() or target.is_symlink():
                    # 先检查链接与真实文件，再允许上游跳过传输；损坏普通文件重新取得。
                    receipt: Any = self.receipts.get(relative)
                    info: os.stat_result = target.lstat()
                    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or target.resolve() != target:
                        raise ValueError("invalid cache file")
                    try:
                        actual: dict[str, Any] = self.inspect_image(target)
                        trusted: bool = isinstance(receipt, dict) and receipt == {"source": self.expected[relative], **actual}
                    except Exception:
                        trusted = False
                    if trusted and RUNTIME["jmReusePages"]:
                        image.cache = True
                        image.exists = True
                        self.reused += 1
                    else:
                        target.unlink()
                        self.receipts.pop(relative, None)
                        image.exists = False
                super().before_image(image, img_save_path)

        def after_image(self, image: Any, img_save_path: str) -> None:
            """逐页验证实际图片与磁盘预算，通过后才记录下载成功。"""
            with self.state_lock:
                target: Path = Path(img_save_path)
                actual: dict[str, Any] = self.inspect_image(target)
                relative: str = target.relative_to(base).as_posix()
                if relative in self.completed:
                    raise ValueError("duplicate completion")
                self.files += 1
                self.bytes += actual["size"]
                if self.files > self.total or self.bytes > max_bytes:
                    raise ValueError("download budget exceeded")
                self.completed.add(relative)
                self.receipts[relative] = {"source": self.expected[relative], **actual}
                self.save_progress()
                super().after_image(image, img_save_path)

        def inspect_image(self, target: Path) -> dict[str, Any]:
            """独立核验普通文件、真实栅格及内容摘要，供下载和复用共用。"""
            info: os.stat_result = target.lstat()
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or target.resolve() != target or not 1 <= info.st_size <= max_bytes:
                raise ValueError("invalid image file")
            with Image.open(target) as picture:
                if (picture.format not in ("JPEG", "GIF") or picture.width < 1 or picture.height < 1
                        or picture.width * picture.height > MAX_PIXELS):
                    raise ValueError("invalid raster image")
                picture.verify()
            content: Any = hashlib.sha256()
            with target.open("rb") as source:
                while chunk := source.read(1024 * 1024):
                    content.update(chunk)
            content_hash: str = content.hexdigest()
            return {"size": info.st_size, "sha256": content_hash}

        def save_progress(self) -> None:
            """在私密根保存可信页面凭据与无敏感信息的进度快照。"""
            with self.state_lock:
                if checkpoint is not None:
                    atomic_json(checkpoint / "checkpoint.json", {"binding": binding, "metadata": self.metadata_hash, "pages": self.receipts})
                    atomic_json(checkpoint / "progress.json", {"completedPages": self.files, "totalPages": self.total,
                                "bytes": self.bytes, "reusedPages": self.reused})

    result: Any = jmcomic.download_album(requested_id, option, FixedDownloader,
                                        check_exception=True, login=False)
    album, downloader = result
    metadata: dict[str, Any] = album_data(album, downloader.client, selection)
    successful: dict[Any, Any] = downloader.download_success_dict.get(album, {})
    if (downloader.download_failed_image or downloader.download_failed_photo
            or {str(photo.photo_id) for photo in successful} != set(metadata["selectedChapterIds"])
            or any(len(images) != len(photo) for photo, images in successful.items())
            or downloader.completed != set(downloader.expected)
            or downloader.files != downloader.total or downloader.photo_pages != downloader.total
            or downloader.metadata != metadata):
        raise ValueError("incomplete download")
    metadata["files"] = downloader.files
    return metadata


def safe_error(error: BaseException) -> str:
    """将桥接异常映射成固定中文诊断，不回传异常原文或上下文。"""
    generic: str = "漫画插件未能完成请求，请检查来源网络、依赖和预算后重试"
    name: str = type(error).__name__
    if isinstance(error, ImportError):
        return "漫画固定依赖不可用，请检查执行端安装配置"
    if isinstance(error, TimeoutError) or name in {"Timeout", "ConnectTimeout", "ReadTimeout"}:
        return "漫画来源连接超时，请稍后重试"
    if isinstance(error, ConnectionError) or name in {"ConnectionError", "ProxyError", "SSLError", "RequestRetryAllFailException"}:
        return "漫画来源网络连接失败，请检查网络后重试"
    if name == "MissingAlbumPhotoException":
        return "漫画或章节不存在，请核对编号并重新预览"
    if name in {"JsonResolveFailException", "RegularNotMatchException", "ResponseUnexpectedException"}:
        return "漫画来源响应无法解析，请稍后重试"
    if name == "PartialDownloadFailedException":
        return "漫画下载未完整，请检查来源或重新选择章节后重试"
    if name == "HTTPError":
        return "漫画来源暂时拒绝请求，请稍后重试或检查访问权限"
    if isinstance(error, OSError):
        return "漫画暂存目录不可用，请检查执行端权限和磁盘空间"
    if type(error) is RuntimeError and error.args == ("unsupported dependency",):
        return "漫画固定依赖不可用，请检查执行端安装配置"
    if type(error) is not ValueError:
        return generic

    reason: str = str(error)
    if reason in {"page budget exceeded", "selected page budget exceeded", "download budget exceeded", "too many results"}:
        return "漫画下载超过已确认的页面或文件预算，请缩小选择后重试"
    if reason in {"incomplete download", "incomplete checkpoint request"}:
        return "漫画下载未完整，请检查来源或重新选择章节后重试"
    if reason == "empty chapter pages":
        return "漫画来源响应无法解析，请稍后重试"
    if reason in {"invalid album", "invalid number", "invalid chapters", "invalid chapter pages", "invalid selection", "inconsistent chapter pages", "invalid expected pages", "album alias forbidden", "checkpoint identity drift", "unexpected checkpoint page", "unselected image", "duplicate chapter", "duplicate expected page", "duplicate image", "duplicate completion"}:
        return "漫画目录信息无效，请重新预览后重试"
    if reason == "invalid proxy":
        return "漫画执行端网络代理不可用，请检查运行配置"
    if reason == "address discovery failed":
        return "漫画来源网络连接失败，请检查网络后重试"
    if reason in {"request too large", "invalid request", "invalid probe", "invalid search", "invalid query", "invalid search filter", "invalid album request", "invalid action", "response too large", "invalid binding", "invalid addresses"}:
        return "漫画请求参数无效，请重新预览后重试"
    return generic


def main() -> int:
    """保留唯一有界 JSON 输出，错误只返回固定中文诊断。"""
    output: Any = sys.stdout
    logging.disable(logging.CRITICAL)
    try:
        raw: bytes = sys.stdin.buffer.read(1048577)
        if len(raw) > 1048576:
            raise ValueError("request too large")
        request: object = json.loads(raw)
        if not isinstance(request, dict):
            raise ValueError("invalid request")
        configure_runtime(request.get("runtimeLimits", {}))
        if len(raw) > RUNTIME["jmInputBytes"]:
            raise ValueError("request too large")
        # 使用丢弃流，避免上游调试输出在内存中无限积累。
        with open(os.devnull, "w", encoding="utf-8") as sink:
            with contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
                response: dict[str, Any] = run(request)
        encoded: str = json.dumps(response, ensure_ascii=True, separators=(",", ":"))
        if len(encoded) > RUNTIME["jmOutputBytes"]:
            raise ValueError("response too large")
        output.write(encoded)
        output.flush()
        return 0
    except Exception as error:
        encoded = json.dumps({"error": safe_error(error)}, ensure_ascii=True, separators=(",", ":"))
        output.write(encoded)
        output.flush()
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
