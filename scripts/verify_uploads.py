"""通过隔离实际服务验证四类本地上传、分片、恢复、权限与原阅读接口。"""

from __future__ import annotations

import sys

if __name__ == '__main__':
    sys.dont_write_bytecode = True

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import hashlib
import json
from pathlib import Path
import platform
import re
import secrets
import shutil
import sqlite3
import struct
import subprocess
import time
import traceback
from typing import Any
import urllib.error
import urllib.request
import uuid
import zipfile
import zlib

from verify import Client, business_json, generate_password, make_epub, make_png
from verify_account import AccountHarness, LEGACY_PASSWORDS
from verify_account_offline import run_cli as account_cli, snapshot
from verify_baseline import OwnedProcess, clean_environment, display_path, file_identity, new_run_root, now, reserve_port, source_identity, write_json, wait_ready
from verify_schema import CURRENT_SCHEMA_VERSION, create_legacy_database


MIB: int = 1024 * 1024  # 协议片长采用二进制 MiB。
JSON_LIMIT: int = 65536  # 控制接口始终保留普通六十四 KiB 正文边界。


def operation_id() -> str:
    """为一次明确业务意图生成可重复使用的标准 UUID。"""
    return str(uuid.uuid4())


def local_client(base: str) -> Client:
    """创建禁用外部代理的回环客户端，Cookie 仅在内存保存。"""
    client: Client = Client(base)
    client.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), urllib.request.HTTPCookieProcessor(client.cookies))
    return client


def wire(client: Client, route: str, method: str = 'GET', body: bytes | None = None, headers: dict[str, str] | None = None, user_id: int | None = 1) -> tuple[int, Any, bytes]:
    """发送有界真实 HTTP 请求，错误中不输出正文、凭据或 Cookie。"""
    request_headers: dict[str, str] = {'Origin': client.base}
    if user_id is not None:
        request_headers['X-Qiku-User-ID'] = str(user_id)
    request_headers.update(headers or {})
    request: urllib.request.Request = urllib.request.Request(client.base + route, data=body, headers=request_headers, method=method)
    try:
        response = client.opener.open(request, timeout=60)
    except urllib.error.HTTPError as error:
        response = error
    with response:
        result: bytes = response.read(JSON_LIMIT + 1)
        if len(result) > JSON_LIMIT:
            raise AssertionError('控制接口响应超过验证预算')
        return response.code, response.headers, result


def api(client: Client, route: str, method: str = 'GET', body: dict[str, Any] | None = None, expected: int | tuple[int, ...] = 200, user_id: int | None = 1, headers: dict[str, str] | None = None) -> dict[str, Any]:
    """断言固定状态并解析有界 JSON，允许明确列举的幂等返回码。"""
    encoded: bytes | None = None if body is None else json.dumps(body, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    request_headers: dict[str, str] = dict(headers or {})
    if encoded is not None:
        request_headers['Content-Type'] = 'application/json'
    code, response_headers, raw = wire(client, route, method, encoded, request_headers, user_id)
    statuses: tuple[int, ...] = (expected,) if isinstance(expected, int) else expected
    if code not in statuses:
        raise AssertionError(method + ' ' + route.split('?')[0] + '：预期状态 ' + str(statuses) + '，实际 ' + str(code))
    result: Any = json.loads(raw) if raw else {}
    if not isinstance(result, dict):
        raise AssertionError('上传控制响应不是对象')
    return business_json(result, response_headers)


class UploadHarness(AccountHarness):
    """使用已有进程所有权工具，额外隔离上传卷和可控故障配置。"""

    def __init__(self, binary: Path, root: Path, assertions: list[str]) -> None:
        """创建本轮媒体、数据和上传卷，禁止继承真实业务环境。"""
        super().__init__(binary, root, assertions)
        self.volume: Path = root / 'upload-volume'  # 与普通媒体及数据库完全独立的上传根。
        self.sources: Path = root / 'sources'  # 仅由本工具生成的源文件。
        self.overrides: dict[str, str] = {}  # 单个故障场景显式配置，不修改用户环境。
        self.volume.mkdir()
        self.sources.mkdir()

    def start(self) -> None:
        """启动显式开启上传的回环实例，并验证本实例专属就绪探针。"""
        if self.owned is not None:
            raise RuntimeError('隔离实例已启动')
        listener = reserve_port(0)
        port: int = int(listener.getsockname()[1])
        self.client.base = 'http://127.0.0.1:' + str(port)
        environment: dict[str, str] = clean_environment()
        environment.update({
            'NAS_ADDR': '127.0.0.1:' + str(port),  # 只监听本次回环端口。
            'NAS_DATA_DIR': str(self.root / 'data'),  # 仅使用本次独立 SQLite。
            'NAS_MEDIA_ROOTS': str(self.root / 'media'),  # 普通只读媒体根不接收上传。
            'NAS_WEB_DIR': str(self.root / 'web'),  # 使用随机内容的静态就绪探针。
            'NAS_SCAN_INTERVAL_MINUTES': '60',  # 验收不依赖频繁定时扫描。
            'NAS_MIN_FREE_MB': '0',  # 小型夹具不沿用生产下载预留。
            'NAS_COOKIE_SECURE': 'false',  # 回环 HTTP 专用测试 Cookie。
            'NAS_DOWNLOAD_MODE': 'disabled',  # 不连接真实下载器。
            'NAS_TORRENT_SEARCH_MODE': 'disabled',  # 不访问真实外部搜索。
            'NAS_UPLOAD_ENABLED': 'true',  # 仅本隔离实例显式开启上传。
            'NAS_UPLOAD_ROOT': str(self.volume),  # 只允许写入本工具创建的独立目录。
            'NAS_UPLOAD_CHUNK_MIB': '8',  # 验证默认八 MiB 冻结片长。
            'NAS_UPLOAD_MIN_FREE_GIB': '0',  # 常规夹具不要求额外生产保底。
            'NAS_UPLOAD_MAX_ACTIVE_PER_USER': '20',  # 有界并行草稿覆盖分页和失败路径。
            'NAS_UPLOAD_MAX_ACTIVE': '40',  # 故障夹具仍具有明确全局上限。
        })
        environment.update(self.overrides)
        self.starts += 1
        try:
            listener.close()
            self.owned = OwnedProcess([str(self.binary)], environment, self.root / 'logs' / ('application-' + str(self.starts) + '.log'))
            wait_ready(self.owned, self.client.base, self.marker, self.challenge, 20)
        finally:
            listener.close()


def target(harness: UploadHarness, kind: str) -> dict[str, Any]:
    """显式准备一种受管库，并核对相同请求的稳定目标。"""
    body: dict[str, str] = {'requestId': operation_id(), 'contentType': kind}
    first: dict[str, Any] = api(harness.client, '/api/uploads/targets', 'POST', body, (200, 201))['target']
    second: dict[str, Any] = api(harness.client, '/api/uploads/targets', 'POST', body, (200, 201))['target']
    harness.check(first == second and first['contentType'] == kind and bool(first['libraryId']), kind + '：显式准备与同键重试绑定同一个受管库')
    return first


def create(harness: UploadHarness, destination: dict[str, Any], rows: list[dict[str, Any]], title: str = '上传验证') -> dict[str, Any]:
    """创建单类型会话，重复相同意图验证响应丢失后的幂等性。"""
    body: dict[str, Any] = {'requestId': operation_id(), 'targetId': destination['id'], 'contentType': destination['contentType'], 'fileCount': len(rows), 'totalBytes': sum(row['sizeBytes'] for row in rows), 'title': title}
    first: dict[str, Any] = api(harness.client, '/api/uploads', 'POST', body, 201)['upload']
    again: dict[str, Any] = api(harness.client, '/api/uploads', 'POST', body, (200, 201))['upload']
    if first['id'] != again['id']:
        raise AssertionError('相同创建意图产生不同会话')
    changed: dict[str, Any] = dict(body, title=title + '冲突')
    api(harness.client, '/api/uploads', 'POST', changed, 409)
    return first


def manifest_rows(sources: dict[str, Path]) -> list[dict[str, Any]]:
    """按固定字段顺序构造清单，修改时间仅用于候选匹配提示。"""
    return [{'clientFileId': 'file-' + str(index), 'relativePath': relative, 'sizeBytes': path.stat().st_size, 'lastModifiedMs': path.stat().st_mtime_ns // 1000000} for index, (relative, path) in enumerate(sources.items())]


def manifest_hash(rows: list[dict[str, Any]]) -> str:
    """计算协议规范清单摘要，字段与顺序必须匹配服务端冻结编码。"""
    digest = hashlib.sha256()
    for row in sorted(rows, key=lambda entry: entry['clientFileId']):
        digest.update((row['clientFileId'] + '\x00' + row['relativePath'] + '\x00' + str(row['sizeBytes']) + '\x00' + str(row['lastModifiedMs']) + '\n').encode('utf-8'))
    return digest.hexdigest()


def detail(harness: UploadHarness, upload_id: str) -> dict[str, Any]:
    """读取当前所有者的轻量持久事实。"""
    return api(harness.client, '/api/uploads/' + upload_id)['upload']


def file_pages(harness: UploadHarness, upload_id: str, size: int = 100) -> list[dict[str, Any]]:
    """显式遍历有界文件页，拒绝重复游标和重复文件。"""
    rows: list[dict[str, Any]] = []
    cursor: str = ''
    seen: set[str] = set()
    while True:
        page: dict[str, Any] = api(harness.client, '/api/uploads/' + upload_id + '/files?pageSize=' + str(size) + ('&cursor=' + cursor if cursor else ''))
        rows.extend(page['files'])
        next_cursor: str | None = page['nextCursor']
        if not next_cursor:
            break
        if next_cursor in seen:
            raise AssertionError('文件分页游标没有前进')
        seen.add(next_cursor)
        cursor = next_cursor
    if len({row['id'] for row in rows}) != len(rows):
        raise AssertionError('文件分页出现重复编号')
    return rows


def item_pages(harness: UploadHarness, upload_id: str, expected: int) -> list[int]:
    """按独立入库分页核对全部编号，轻量详情截断后仍不能丢失尾部条目。"""
    items: list[int] = []
    cursor: str = ''
    seen: set[str] = set()
    while True:
        page: dict[str, Any] = api(harness.client, '/api/uploads/' + upload_id + '/items?pageSize=31' + ('&cursor=' + cursor if cursor else ''))
        if page['total'] != expected or len(page['itemIds']) > 31:
            raise AssertionError('入库条目分页总量或页长不符合实际覆盖')
        items.extend(page['itemIds'])
        next_cursor: str | None = page['nextCursor']
        if not next_cursor:
            break
        if next_cursor in seen:
            raise AssertionError('入库条目分页游标没有前进')
        seen.add(next_cursor)
        cursor = next_cursor
    if len(items) != expected or len(set(items)) != expected:
        raise AssertionError('入库条目分页出现重复或遗漏')
    return items


def freeze(harness: UploadHarness, upload: dict[str, Any], rows: list[dict[str, Any]]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """登记小清单页并封存，重试相同页与封存不得更改原意图。"""
    route: str = '/api/uploads/' + upload['id']
    for offset in range(0, len(rows), 64):
        body: dict[str, Any] = {'files': rows[offset:offset + 64]}
        path: str = route + '/manifest/' + str(offset // 64)
        api(harness.client, path, 'PUT', body, 201)
        api(harness.client, path, 'PUT', body)
    current: dict[str, Any] = detail(harness, upload['id'])
    body = {'revision': current['revision'], 'manifestHash': manifest_hash(rows)}
    frozen: dict[str, Any] = api(harness.client, route + '/seal', 'POST', body)['upload']
    retried: dict[str, Any] = api(harness.client, route + '/seal', 'POST', body)['upload']
    if frozen['id'] != retried['id'] or frozen['state'] != 'receiving':
        raise AssertionError('清单封存未进入可接收状态或未保持幂等')
    api(harness.client, route + '/seal', 'POST', dict(body, manifestHash='0' * 64), 409)
    return frozen, file_pages(harness, upload['id'])


def part(client: Client, upload_id: str, file_id: str, index: int, data: bytes, expected: int | tuple[int, ...] = 201, digest: str | None = None, user_id: int = 1, content_type: str = 'application/octet-stream') -> dict[str, Any]:
    """发送单片实际字节；验证只保存有界片，不将整部视频载入内存。"""
    route: str = '/api/uploads/' + upload_id + '/files/' + file_id + '/parts/' + str(index)
    code, _, raw = wire(client, route, 'PUT', data, {'Content-Type': content_type, 'X-Qiku-Part-SHA256': digest if digest is not None else hashlib.sha256(data).hexdigest()}, user_id)
    statuses: tuple[int, ...] = (expected,) if isinstance(expected, int) else expected
    if code not in statuses:
        raise AssertionError('分片 ' + str(index) + '：预期状态 ' + str(statuses) + '，实际 ' + str(code))
    return json.loads(raw) if raw else {}


def confirmed(harness: UploadHarness, upload_id: str, file_id: str) -> list[dict[str, Any]]:
    """读取当前文件已持久确认的分片账本。"""
    return api(harness.client, '/api/uploads/' + upload_id + '/files/' + file_id + '/parts?pageSize=256')['parts']


def wait_upload(harness: UploadHarness, upload_id: str, states: set[str], imported: bool = False, timeout: float = 40.0) -> dict[str, Any]:
    """有界等待实际后台发布及入库，失败不冒充完成。"""
    deadline: float = time.monotonic() + timeout
    while time.monotonic() < deadline:
        upload: dict[str, Any] = detail(harness, upload_id)
        if upload['state'] in states and (not imported or upload['importState'] == 'imported'):
            return upload
        if upload['state'] == 'published' and 'published' not in states:
            raise AssertionError('应拒绝的上传已发布')
        if upload['state'] in {'failed', 'blocked', 'recovery_required', 'expired'} and upload['state'] not in states:
            raise AssertionError('后台上传进入异常状态：' + upload['state'] + '/' + upload['importState'])
        time.sleep(0.1)
    raise AssertionError('上传后台状态等待超过预算')


def cancel(harness: UploadHarness, upload_id: str) -> dict[str, Any]:
    """显式取消未发布会话，等待服务端停止接收和清理。"""
    upload: dict[str, Any] = detail(harness, upload_id)
    body: dict[str, Any] = {'revision': upload['revision'], 'requestId': operation_id()}
    api(harness.client, '/api/uploads/' + upload_id + '/cancel', 'POST', body, (200, 202))
    return wait_upload(harness, upload_id, {'cancelled'})


def wait_for_scan_idle(harness: UploadHarness) -> None:
    """等目标库创建期扫描结束，避免把既有全量任务误判为上传触发。"""
    deadline: float = time.monotonic() + 30
    while time.monotonic() < deadline:
        jobs: list[dict[str, Any]] = harness.client.json('/api/jobs')['jobs']
        if not any(job['kind'] == 'scan' and job['status'] in {'queued', 'running'} for job in jobs):
            return
        time.sleep(0.05)
    raise AssertionError('上传入库前的媒体库初始化扫描未收敛')


def verify_incremental_upload_scan(harness: UploadHarness, upload: dict[str, Any], prior_scan_ids: set[int], probe_relative: str) -> None:
    """核对上传安排的扫描轮次只消费增量目录且未登记范围外探针。"""
    deadline: float = time.monotonic() + 10
    scan_job: dict[str, Any] | None = None
    while time.monotonic() < deadline:
        with closing(harness.database()) as database:
            rows: list[tuple[int, str, int]] = database.execute("SELECT id,status,processed FROM jobs WHERE library_id=? AND kind='scan' ORDER BY id", (upload['libraryId'],)).fetchall()
        candidates = [row for row in rows if int(row[0]) not in prior_scan_ids]
        if candidates:
            newest = candidates[-1]
            scan_job = {'id': int(newest[0]), 'status': newest[1], 'processed': int(newest[2])}
            if scan_job['status'] == 'completed':
                break
        time.sleep(0.05)
    if scan_job is None or scan_job['status'] != 'completed':
        raise AssertionError('上传目标扫描任务未完成或没有新建扫描任务')
    with closing(harness.database()) as database:
        probe_count: int = int(database.execute('SELECT count(*) FROM items WHERE library_id=? AND relative_path=?', (upload['libraryId'], probe_relative)).fetchone()[0])
    if scan_job['processed'] != upload['itemCount'] or probe_count != 0:
        raise AssertionError('上传入库扫描执行了全量范围或登记了目标目录之外的条目')
    harness.check(True, upload['contentType'] + '：入库扫描只执行即时增量目录并登记目标条目')


def complete(harness: UploadHarness, upload_id: str, expected_items: int) -> dict[str, Any]:
    """只领取异步工作，等真实条目覆盖后才认定入库完成。"""
    wait_for_scan_idle(harness)
    upload: dict[str, Any] = detail(harness, upload_id)
    with closing(harness.database()) as database:
        prior_scan_ids: set[int] = {int(row[0]) for row in database.execute("SELECT id FROM jobs WHERE library_id=? AND kind='scan'", (upload['libraryId'],)).fetchall()}
        library_row: tuple[str,] | None = database.execute('SELECT path FROM libraries WHERE id=?', (upload['libraryId'],)).fetchone()
    if library_row is None:
        raise AssertionError('上传目标媒体库不存在')
    extensions: dict[str, str] = {'image': '.png', 'comic': '.cbz', 'novel': '.txt', 'video': '.mp4'}
    library_path: Path = Path(library_row[0])
    probe_name: str = '__upload_incremental_scope_probe_' + uuid.uuid4().hex + extensions[upload['contentType']]
    probe_path: Path = library_path / probe_name
    probe_path.write_bytes('范围外增量验证探针'.encode('utf-8'))
    probe_relative: str = probe_name
    body: dict[str, Any] = {'revision': upload['revision'], 'requestId': operation_id()}
    api(harness.client, '/api/uploads/' + upload_id + '/complete', 'POST', body, 202)
    api(harness.client, '/api/uploads/' + upload_id + '/complete', 'POST', body, (200, 202))
    published: dict[str, Any] = wait_upload(harness, upload_id, {'published'}, True)
    ids: list[int] = item_pages(harness, upload_id, expected_items)
    harness.check(published['itemCount'] == expected_items and published['itemIds'] == ids[:100] and published['confirmedBytes'] == published['totalBytes'], published['contentType'] + '：确认字节、发布状态及真实条目覆盖全部一致')
    verify_incremental_upload_scan(harness, published, prior_scan_ids, probe_relative)
    return dict(published, itemIds=ids)


def transfer(harness: UploadHarness, upload: dict[str, Any], rows: list[dict[str, Any]], sources: dict[str, Path]) -> list[dict[str, Any]]:
    """流式读取每个源文件片段并核对持久确认总量。"""
    frozen, files = freeze(harness, upload, rows)
    for file in files:
        with sources[file['relativePath']].open('rb') as stream:
            for index in range(file['partCount']):
                data: bytes = stream.read(frozen['chunkBytes'])
                part(harness.client, upload['id'], file['id'], index, data)
    actual: dict[str, Any] = detail(harness, upload['id'])
    if actual['confirmedBytes'] != sum(row['sizeBytes'] for row in rows):
        raise AssertionError('持久确认字节与源清单总量不同')
    return files


def fixtures(harness: UploadHarness) -> dict[str, dict[str, Path]]:
    """生成真实 PNG、CBZ、漫画目录、TXT、EPUB 和短 H264 视频。"""
    ffmpeg: str | None = shutil.which('ffmpeg')
    if ffmpeg is None:
        raise RuntimeError('四类上传验收需要本机已有 FFmpeg')
    png: Path = harness.sources / '照片.png'
    make_png(png, 1, 160, 120)
    pages: list[Path] = []
    for index in (1, 2, 10):
        page: Path = harness.sources / ('页' + str(index) + '.png')
        make_png(page, index, 160, 240)
        pages.append(page)
    archive: Path = harness.sources / '自然页序.cbz'
    with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED) as book:
        for index, page in zip((1, 2, 10), pages):
            book.write(page, str(index) + '.png')
    txt: Path = harness.sources / '中文故事.txt'
    txt.write_text('第一章 上传\n本地上传保留完整中文。\n第二段验证阅读器。', encoding='utf-8')
    gb: Path = harness.sources / '旧编码.txt'
    gb.write_bytes('第一章 旧编码\n城市中的中文故事。'.encode('gb18030'))
    epub: Path = harness.sources / '海边.epub'
    make_epub(epub)
    video: Path = harness.sources / '真实视频.MP4'
    subprocess.run([ffmpeg, '-hide_banner', '-loglevel', 'error', '-f', 'lavfi', '-i', 'testsrc2=size=160x120:rate=12', '-t', '1', '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', str(video)], check=True, capture_output=True, timeout=20)
    return {'image': {'照片.png': png}, 'comic': {'自然页序.cbz': archive, '作品/第01话/1.png': pages[0], '作品/第01话/2.png': pages[1], '作品/第01话/10.png': pages[2], '作品/第02话/1.png': pages[1]}, 'novel': {'中文故事.txt': txt, '旧编码.txt': gb, '海边.epub': epub}, 'video': {'真实视频.MP4': video}}


def verify_readers(harness: UploadHarness, upload: dict[str, Any], sources: dict[str, Path]) -> None:
    """用原媒体详情、文件 Range、漫画页和小说阅读接口验证成品。"""
    kind: str = upload['contentType']
    rows: list[dict[str, Any]] = [api(harness.client, '/api/items/' + str(item_id))['item'] for item_id in upload['itemIds']]
    harness.check(all(row['type'] == kind and row['libraryId'] == upload['libraryId'] for row in rows), kind + '：上传实际条目仍由原媒体库和权限模型提供')
    for row in rows:
        route: str = '/api/items/' + str(row['id'])
        relative: str = next((name for name in sources if row['relativePath'].endswith('/' + name) or row['relativePath'] == name), '')
        if relative:
            original: bytes = sources[relative].read_bytes()
            code, _, body = harness.client.request(route + '/file')
            harness.check(code == 200 and body == original, kind + '：原文件接口返回与上传源完全相同的字节')
            if kind == 'video':
                code, headers, body = harness.client.request(route + '/file', headers={'Range': 'bytes=17-80'})
                harness.check(code == 206 and body == original[17:81] and headers['Content-Range'] == 'bytes 17-80/' + str(len(original)), '视频：原播放 Range 精确返回实际 MP4 字节')
        if kind == 'comic':
            pages: list[dict[str, Any]] = api(harness.client, route + '/comic')['pages']
            expected: int = 1 if row['relativePath'].endswith('第02话') else 3
            harness.check(len(pages) == expected and (expected == 1 or '10' in pages[2]['name']), '漫画：CBZ 和章节目录按自然页序读取真实页数')
            code, _, body = harness.client.request(pages[0]['url'])
            harness.check(code == 200 and body.startswith(b'\x89PNG\r\n\x1a\n'), '漫画：原页面接口输出真实 PNG')
        if kind == 'novel' and relative.endswith('.txt'):
            text: dict[str, Any] = api(harness.client, route + '/text' + ('?encoding=gb18030' if relative == '旧编码.txt' else ''))
            harness.check('中文' in ''.join(text['paragraphs']) and not text['truncated'], '小说：UTF-8 或 GB18030 正文通过原阅读接口完整解析')


def verify_avi_conversion(harness: UploadHarness, destination: dict[str, Any], password: str) -> None:
    """使用真实FFmpeg验证AVI上传只发布MP4，并保留已有条目的个人状态。"""
    ffmpeg = shutil.which('ffmpeg')
    ffprobe = shutil.which('ffprobe')
    if not ffmpeg or not ffprobe:
        raise RuntimeError('AVI验收需要本机FFmpeg和FFprobe')
    source = harness.sources / 'AVI自动转换.AVI'
    subprocess.run([ffmpeg, '-hide_banner', '-loglevel', 'error', '-f', 'lavfi', '-i', 'testsrc2=size=160x120:rate=12', '-t', '1', '-c:v', 'mpeg4', str(source)], check=True)
    relative_avi: str = '旧上传/AVI自动转换.AVI'
    relative_mp4: str = '旧上传/AVI自动转换.mp4'
    rows = manifest_rows({relative_avi: source})
    upload = create(harness, destination, rows, 'AVI自动转换')
    transfer(harness, upload, rows, {relative_avi: source})
    published = complete(harness, upload['id'], 1)
    uploaded = api(harness.client, '/api/items/' + str(published['itemIds'][0]))['item']
    published_root = harness.volume / 'complete' / 'video' / upload['id']
    output = published_root / relative_mp4
    old_avi = published_root / relative_avi
    probe = json.loads(subprocess.check_output([ffprobe, '-v', 'error', '-show_entries', 'stream=codec_type,codec_name', '-of', 'json', str(output)]))
    codecs = {(stream.get('codec_type'), stream.get('codec_name')) for stream in probe.get('streams', [])}
    harness.check(uploaded['relativePath'] == upload['id'] + '/' + relative_mp4 and output.exists() and not old_avi.exists() and ('video', 'h264') in codecs, 'AVI：上传后只发布可播放H.264 MP4并移除AVI')
    verify_published_avi_conversion(harness, uploaded['id'], upload['id'], source, old_avi, output, relative_avi, relative_mp4, password)

    ordinary = harness.root / 'media' / 'avi-existing'
    ordinary.mkdir(parents=True, exist_ok=True)
    existing = ordinary / '已有视频.AVI'
    shutil.copyfile(source, existing)
    library = api(harness.client, '/api/libraries', 'POST', {'name': 'AVI已有视频', 'type': 'video', 'path': str(ordinary)}, 201)['library']
    item = None
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        entries = api(harness.client, '/api/items?libraryId=' + str(library['id']) + '&type=video')['items']
        if entries:
            item = entries[0]
            break
        time.sleep(.2)
    if item is None:
        raise AssertionError('已有AVI扫描未完成')
    item_id = item['id']
    api(harness.client, '/api/items/' + str(item_id) + '/favorite', 'POST', {'favorite': True})
    api(harness.client, '/api/items/' + str(item_id) + '/tags', 'PUT', {'tags': ['保留']})
    api(harness.client, '/api/items/' + str(item_id) + '/progress', 'PUT', {'position': .5, 'total': 1., 'locator': ''})
    api(harness.client, '/api/items/' + str(item_id) + '/convert-mp4', 'POST', {}, 202)
    converted = None
    deadline = time.monotonic() + 40
    while time.monotonic() < deadline:
        converted = api(harness.client, '/api/items/' + str(item_id))['item']
        if converted['relativePath'].lower().endswith('.mp4'):
            break
        time.sleep(.2)
    harness.check(converted is not None and converted['relativePath'].lower().endswith('.mp4') and converted['id'] == item_id and converted['favorite'] and converted['tags'] == ['保留'] and converted['progress'] is not None and not existing.exists() and existing.with_suffix('.mp4').exists(), 'AVI：已有条目原地替换MP4且保留编号、收藏、标签和进度')


def verify_published_avi_conversion(harness: UploadHarness, item_id: int, upload_id: str, source: Path, old_avi: Path, output: Path, relative_avi: str, relative_mp4: str, password: str) -> None:
    """复现旧版上传后的手动转码与历史错误路径，验证重启后的真实字节读取。"""
    item_route: str = '/api/items/' + str(item_id)
    indexed_mp4: str = upload_id + '/' + relative_mp4
    login: dict[str, str] = {'username': 'uploads-admin', 'password': password}
    harness.stop()
    output.unlink()
    shutil.copyfile(source, old_avi)
    source_info = old_avi.stat()
    with closing(harness.database()) as database, database:
        (file_id,) = database.execute('SELECT id FROM upload_files WHERE upload_id=? AND relative_path=?', (upload_id, relative_avi)).fetchone()
        database.execute('DELETE FROM upload_file_outputs WHERE file_id=?', (file_id,))
        database.execute('UPDATE upload_files SET mod_time=? WHERE id=?', (source_info.st_mtime_ns, file_id))
        database.execute("UPDATE items SET relative_path=?,size=?,mod_time=?,mime='video/x-msvideo',enrich_state='ready' WHERE id=?",
                         (upload_id + '/' + relative_avi, source_info.st_size, source_info.st_mtime_ns, item_id))
    harness.start()
    api(harness.client, '/api/login', 'POST', login, user_id=None)
    job = api(harness.client, item_route + '/convert-mp4', 'POST', None, 202)['job']
    status: str = ''
    deadline = time.monotonic() + 40
    while time.monotonic() < deadline:
        with closing(harness.database()) as database:
            (status,) = database.execute('SELECT status FROM jobs WHERE id=?', (job['id'],)).fetchone()
        if status in ('failed', 'cancelled', 'completed'):
            break
        time.sleep(.2)
    harness.check(status == 'completed' and not old_avi.exists(), '旧上传AVI：手动转码完成并替换原文件')
    produced: bytes = output.read_bytes()
    code, headers, body = wire(harness.client, item_route + '/file', headers={'Range': 'bytes=17-80'})
    harness.check(code == 206 and headers['Content-Type'] == 'video/mp4' and body == produced[17:81],
                  '旧上传AVI：转换后的原条目可通过认证Range读取正确MP4字节，实际状态=' + str(code))

    harness.stop()
    with closing(harness.database()) as database, database:
        database.execute('PRAGMA foreign_keys=ON')
        # 模拟旧版本写下的多余批次前缀，以及后续扫描将条目标为缺失。
        database.execute('UPDATE upload_file_outputs SET relative_path=? WHERE file_id=?', (indexed_mp4, file_id))
        database.execute('UPDATE items SET missing=1 WHERE id=?', (item_id,))
        # 先固定一个错误摘要，再确认任务到期后只凭上传账本正确版本恢复。
        database.execute('DELETE FROM jobs WHERE id=?', (job['id'],))
        database.execute('UPDATE upload_file_outputs SET sha256=? WHERE file_id=?', ('0' * 64, file_id))
    harness.start()
    api(harness.client, '/api/login', 'POST', login, user_id=None)
    deadline = time.monotonic() + 15
    while harness.owned is not None and not any('历史上传MP4待核对' in line for line in harness.owned.tail):
        if time.monotonic() >= deadline:
            raise AssertionError('历史MP4摘要不一致的校验未完成')
        time.sleep(.2)
    code, _, _ = wire(harness.client, item_route + '/file', headers={'Range': 'bytes=17-80'})
    harness.check(code == 404, '历史MP4：摘要不一致时不恢复发布权限')
    harness.stop()
    with closing(harness.database()) as database, database:
        database.execute('UPDATE upload_file_outputs SET sha256=? WHERE file_id=?', (hashlib.sha256(produced).hexdigest(), file_id))
    harness.start()
    api(harness.client, '/api/login', 'POST', login, user_id=None)
    deadline = time.monotonic() + 15
    while True:
        code, headers, body = wire(harness.client, item_route + '/file', headers={'Range': 'bytes=17-80'})
        if code != 404 or time.monotonic() >= deadline:
            break
        time.sleep(.2)
    harness.check(code == 206 and headers['Content-Range'] == 'bytes 17-80/' + str(len(produced)) and body == produced[17:81],
                  '历史MP4：旧账本修复后原条目可播放，文件字节保持一致')
    code, _, _ = wire(local_client(harness.client.base), item_route + '/file', headers={'Range': 'bytes=17-80'}, user_id=None)
    harness.check(code == 401, '历史MP4：匿名请求仍无法读取文件')
    with closing(harness.database()) as database:
        ledger = database.execute('SELECT relative_path,size_bytes,sha256,mod_time FROM upload_file_outputs WHERE file_id=?', (file_id,)).fetchone()
        item = database.execute('SELECT relative_path,missing FROM items WHERE id=?', (item_id,)).fetchone()
    harness.check(ledger == (relative_mp4, len(produced), hashlib.sha256(produced).hexdigest(), output.stat().st_mtime_ns)
                  and item == (indexed_mp4, 0), '历史MP4：发布账本持久修复，保留条目编号和成品身份')


def verify_item_paging(harness: UploadHarness, destination: dict[str, Any], png: Path) -> None:
    """实际发布超过详情编号上限的图片，确认独立分页能找回并读取最后一项。"""
    sources: dict[str, Path] = {'分页条目' + str(index).zfill(3) + '.png': png for index in range(101)}
    rows: list[dict[str, Any]] = manifest_rows(sources)
    upload: dict[str, Any] = create(harness, destination, rows, '101真实入库条目')
    transfer(harness, upload, rows, sources)
    published: dict[str, Any] = complete(harness, upload['id'], 101)
    current: dict[str, Any] = detail(harness, upload['id'])
    code, _, content = harness.client.request('/api/items/' + str(published['itemIds'][-1]) + '/file')
    harness.check(current['itemCount'] == 101 and len(current['itemIds']) == 100 and code == 200 and content == png.read_bytes(), '分页：101张图片真实入库，详情保留100编号，独立分页覆盖全部并可读取尾部原图')


def verify_permissions(harness: UploadHarness, upload: dict[str, Any], file: dict[str, Any]) -> None:
    """验证真实 Cookie、同源、角色、当前账号绑定及其他管理员所有权。"""
    anonymous: Client = local_client(harness.client.base)
    api(anonymous, '/api/uploads/capabilities', expected=401, user_id=None)
    accounts: dict[str, tuple[Client, int]] = {}
    for role in ('viewer', 'admin'):
        password: str = generate_password()
        row: dict[str, Any] = api(harness.client, '/api/users', 'POST', {'username': 'upload-' + role, 'password': password, 'role': role, 'libraryIds': []}, 201)['user']
        client: Client = local_client(harness.client.base)
        api(client, '/api/login', 'POST', {'username': row['username'], 'password': password}, user_id=None)
        accounts[role] = (client, row['id'])
    viewer, viewer_id = accounts['viewer']
    foreign, foreign_id = accounts['admin']
    api(viewer, '/api/uploads/capabilities', expected=403, user_id=viewer_id)
    api(foreign, '/api/uploads/' + upload['id'], expected=404, user_id=foreign_id)
    api(foreign, '/api/uploads/' + upload['id'] + '/files', expected=404, user_id=foreign_id)
    api(foreign, '/api/uploads/' + upload['id'] + '/files/' + file['id'] + '/parts', expected=404, user_id=foreign_id)
    listing: dict[str, Any] = api(foreign, '/api/uploads', user_id=foreign_id)
    harness.check(not listing['uploads'], '权限：匿名、普通成员和其他管理员不能读取本人的上传事实或片摘要')
    part(foreign, upload['id'], file['id'], 0, b'x', 404, user_id=foreign_id)
    api(harness.client, '/api/uploads/' + upload['id'], expected=401, user_id=foreign_id)
    api(harness.client, '/api/uploads/targets', 'POST', {'requestId': operation_id(), 'contentType': 'image'}, 403, headers={'Origin': 'https://foreign.invalid'})
    harness.check(detail(harness, upload['id'])['confirmedBytes'] == 0, '权限：跨账号绑定、跨站写和猜编号发片均无确认副作用')


def verify_protocol(harness: UploadHarness, destination: dict[str, Any], png: Path) -> dict[str, Any]:
    """覆盖实际多片、乱序、同片竞争、拒绝预算和进程重启恢复。"""
    large: Path = harness.sources / '多片照片.png'
    original: bytes = png.read_bytes()
    text: bytes = b'upload-verification\x00' + b'x' * (16 * MIB + 137)
    ancillary: bytes = struct.pack('>I', len(text)) + b'tEXt' + text + struct.pack('>I', zlib.crc32(b'tEXt' + text))
    large.write_bytes(original[:-12] + ancillary + original[-12:])
    sources: dict[str, Path] = {'多片照片.png': large}
    rows: list[dict[str, Any]] = manifest_rows(sources)
    upload: dict[str, Any] = create(harness, destination, rows, '分片与恢复')
    frozen, files = freeze(harness, upload, rows)
    file: dict[str, Any] = files[0]
    harness.check(frozen['chunkBytes'] == 8 * MIB and file['partCount'] == 3, '分片：真实有效 PNG 按默认八 MiB 分为两整片和短尾片')
    verify_permissions(harness, frozen, file)
    with large.open('rb') as stream:
        first: bytes = stream.read(frozen['chunkBytes'])
        second: bytes = stream.read(frozen['chunkBytes'])
        tail: bytes = stream.read(frozen['chunkBytes'])
    for index, data, expected, digest, content_type in ((0, first[:-1], (400, 413, 422), None, 'application/octet-stream'), (2, tail + b'x', (400, 413, 422), None, 'application/octet-stream'), (2, tail, 422, '0' * 64, 'application/octet-stream'), (2, tail, 400, 'A' * 64, 'application/octet-stream'), (2, tail, 415, None, 'text/plain')):
        part(harness.client, upload['id'], file['id'], index, data, expected, digest, content_type=content_type)
    part(harness.client, upload['id'], file['id'], -1, b'x', 400)
    part(harness.client, upload['id'], file['id'], 3, b'x', 400)
    api(harness.client, '/api/uploads/' + upload['id'] + '/complete', 'POST', {'revision': frozen['revision'], 'requestId': operation_id()}, 409)
    harness.check(detail(harness, upload['id'])['confirmedBytes'] == 0 and confirmed(harness, upload['id'], file['id']) == [], '分片：短长正文、错误摘要/类型/序号和未完成发布均拒绝且不累计')
    part(harness.client, upload['id'], file['id'], 2, tail)
    part(harness.client, upload['id'], file['id'], 2, tail, 200)
    corrupted: bytes = bytes([tail[0] ^ 1]) + tail[1:]
    part(harness.client, upload['id'], file['id'], 2, corrupted, 422, hashlib.sha256(tail).hexdigest())
    part(harness.client, upload['id'], file['id'], 2, corrupted, 409)
    cookie: str = '; '.join(item.name + '=' + item.value for item in harness.client.cookies)
    peers: list[Client] = [local_client(harness.client.base), local_client(harness.client.base)]
    for peer in peers:
        peer.opener.addheaders = [('Cookie', cookie)]
    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [executor.submit(part, peer, upload['id'], file['id'], 1, second, (200, 201)) for peer in peers]
        for future in futures:
            future.result(timeout=60)
    before: list[dict[str, Any]] = confirmed(harness, upload['id'], file['id'])
    harness.check({row['index'] for row in before} == {1, 2} and detail(harness, upload['id'])['confirmedBytes'] == len(second) + len(tail), '分片：乱序、响应丢失重试及同片竞争只确认一次且不能覆盖不同正文')
    harness.stop()
    harness.overrides['NAS_UPLOAD_CHUNK_MIB'] = '1'
    harness.start()
    after: list[dict[str, Any]] = confirmed(harness, upload['id'], file['id'])
    harness.check(after == before and detail(harness, upload['id'])['chunkBytes'] == 8 * MIB, '恢复：真实进程终止并重启后持久片账本保留，旧会话片长冻结')
    part(harness.client, upload['id'], file['id'], 0, first)
    result: dict[str, Any] = complete(harness, upload['id'], 1)
    verify_readers(harness, result, sources)
    harness.overrides.pop('NAS_UPLOAD_CHUNK_MIB')
    return result


def verify_manifest(harness: UploadHarness, destination: dict[str, Any], png: Path) -> None:
    """验证分页清单、严格控制 JSON、相对路径及规范碰撞边界。"""
    key: bytes = operation_id().encode('ascii')
    for index, raw in enumerate((b'null', b'[]', b'{}', b'{"contentType":"image","requestId":null}', b'{"contentType":"image","requestId":"' + key + b'","extra":1}', b'{"contentType":"image","contentType":"video","requestId":"' + key + b'"}', b'{"ContentType":"image","requestId":"' + key + b'"}', b'{"contentType":"image","requestId":"' + key + b'"}{}')):
        code, _, _ = wire(harness.client, '/api/uploads/targets', 'POST', raw, {'Content-Type': 'application/json'})
        if code != 400:
            raise AssertionError('严格上传 JSON 未拒绝第' + str(index) + '个非法形状，实际状态' + str(code))
    oversized: bytes = b'{"contentType":"image","requestId":"' + key + b'"}' + b' ' * JSON_LIMIT
    code, _, _ = wire(harness.client, '/api/uploads/targets', 'POST', oversized, {'Content-Type': 'application/json'})
    if code not in (400, 413):
        raise AssertionError('普通 JSON 正文上限因上传而放大')
    harness.check(True, '清单：控制接口拒绝空值、缺失、未知、重复、大小写别名和尾随 JSON')
    sources: dict[str, Path] = {'分页' + str(index).zfill(3) + '.png': png for index in range(65)}
    rows: list[dict[str, Any]] = manifest_rows(sources)
    upload: dict[str, Any] = create(harness, destination, rows, '分页清单')
    route: str = '/api/uploads/' + upload['id']
    api(harness.client, route + '/manifest/0', 'PUT', {'files': rows}, 400)
    api(harness.client, route + '/manifest/1', 'PUT', {'files': rows[64:]}, (400, 409))
    api(harness.client, route + '/manifest/0', 'PUT', {'files': rows[:64]}, 201)
    api(harness.client, route + '/manifest/0', 'PUT', {'files': rows[:64]})
    changed: list[dict[str, Any]] = [dict(row) for row in rows[:64]]
    changed[0]['relativePath'] = '冲突.png'
    api(harness.client, route + '/manifest/0', 'PUT', {'files': changed}, 409)
    current: dict[str, Any] = detail(harness, upload['id'])
    api(harness.client, route + '/seal', 'POST', {'revision': current['revision'], 'manifestHash': manifest_hash(rows)}, 409)
    api(harness.client, route + '/manifest/1', 'PUT', {'files': rows[64:]}, 201)
    current = detail(harness, upload['id'])
    api(harness.client, route + '/seal', 'POST', {'revision': current['revision'], 'manifestHash': '0' * 64}, 409)
    api(harness.client, route + '/seal', 'POST', {'revision': current['revision'], 'manifestHash': manifest_hash(rows)})
    actual: list[dict[str, Any]] = file_pages(harness, upload['id'], 7)
    harness.check(len(actual) == 65 and {row['clientFileId'] for row in actual} == {row['clientFileId'] for row in rows}, '清单：两页登记、同页幂等、漏页/改页/错误摘要拒绝，文件小页完整无重复')
    cancel(harness, upload['id'])
    scaled_sources: dict[str, Path] = {'规模' + str(index).zfill(5) + '.png': png for index in range(10000)}
    scaled_rows: list[dict[str, Any]] = manifest_rows(scaled_sources)
    scaled: dict[str, Any] = create(harness, destination, scaled_rows, '万文件有界清单')
    _, scaled_files = freeze(harness, scaled, scaled_rows)
    harness.check(len(scaled_files) == 10000 and {file['clientFileId'] for file in scaled_files} == {row['clientFileId'] for row in scaled_rows}, '清单：10000文件分157小页登记和响应丢失重试，响应有界且封存及100项分页无遗漏')
    cancel(harness, scaled['id'])
    long_sources: dict[str, Path] = {'&' * 200 + '/' + 'b' * 200 + '/' + str(index).zfill(4) + '&' * 102 + '.png': png for index in range(129)}
    long_rows: list[dict[str, Any]] = manifest_rows(long_sources)
    for index, row in enumerate(long_rows):
        row['clientFileId'] = 'c' * 124 + str(index).zfill(4)
    long_upload: dict[str, Any] = create(harness, destination, long_rows, '最长路径响应预算')
    _, long_files = freeze(harness, long_upload, long_rows)
    harness.check(len(long_files) == 129 and {file['relativePath'] for file in long_files} == set(long_sources), '清单：含HTML转义字符的512字节路径与128字节编号，129文件首次/重试及读取分页完整且实际响应不超过64KiB')
    cancel(harness, long_upload['id'])
    unsafe: tuple[str, ...] = ('../escape.png', '/absolute.png', 'C:/escape.png', '//server/share.png', 'a//b.png', 'a/./b.png', 'COM1.png', 'trailing./page.png', 'bad\x01.png', 'a' * 201 + '.png', '/'.join(['deep'] * 17) + '/page.png')
    for relative in unsafe:
        rows = [{'clientFileId': 'unsafe', 'relativePath': relative, 'sizeBytes': png.stat().st_size, 'lastModifiedMs': 0}]
        upload = create(harness, destination, rows, '路径拒绝')
        api(harness.client, '/api/uploads/' + upload['id'] + '/manifest/0', 'PUT', {'files': rows}, (400, 413))
        cancel(harness, upload['id'])
    for names in (('Page.png', 'page.PNG'), ('caf\u00e9.png', 'cafe\u0301.png')):
        rows = [{'clientFileId': str(index), 'relativePath': name, 'sizeBytes': png.stat().st_size, 'lastModifiedMs': 0} for index, name in enumerate(names)]
        upload = create(harness, destination, rows, '碰撞拒绝')
        api(harness.client, '/api/uploads/' + upload['id'] + '/manifest/0', 'PUT', {'files': rows}, (400, 409))
        cancel(harness, upload['id'])
    harness.check(not (harness.root / 'escape.png').exists(), '路径：越界、绝对、UNC、驱动器、危险名、超深及大小写/NFC碰撞在写入前拒绝')


def verify_boundaries(harness: UploadHarness, destination: dict[str, Any]) -> None:
    """不分配大正文地验证片数边界和超过四 GiB 的尾片索引。"""
    chunk: int = 8 * MIB
    for length in (1, chunk - 1, chunk, chunk + 1, 2 * chunk, 4 * 1024 ** 3 + 123):
        rows: list[dict[str, Any]] = [{'clientFileId': 'boundary', 'relativePath': '协议样本.mp4', 'sizeBytes': length, 'lastModifiedMs': 0}]
        upload: dict[str, Any] = create(harness, destination, rows, '协议边界')
        frozen, files = freeze(harness, upload, rows)
        file: dict[str, Any] = files[0]
        expected_parts: int = (length + frozen['chunkBytes'] - 1) // frozen['chunkBytes']
        if file['partCount'] != expected_parts:
            raise AssertionError('边界片数不匹配')
        if length > 4 * 1024 ** 3:
            tail: bytes = b't' * 123
            part(harness.client, upload['id'], file['id'], expected_parts - 1, tail)
            actual: list[dict[str, Any]] = confirmed(harness, upload['id'], file['id'])
            harness.check(len(actual) == 1 and actual[0]['index'] == 512 and actual[0]['sizeBytes'] == 123 and actual[0]['sha256'] == hashlib.sha256(tail).hexdigest(), '大偏移：声明超过四 GiB 的会话精确接收第512片短尾；未传整文件且未宣称可播放')
        cancelled: dict[str, Any] = cancel(harness, upload['id'])
        if cancelled['state'] != 'cancelled':
            raise AssertionError('边界样本取消失败')
    harness.check(True, '片长：1字节、整片前后、整片倍数及四 GiB 尾部均有准确分片计数')


def verify_missing_part(harness: UploadHarness, destination: dict[str, Any], sources: dict[str, Path]) -> None:
    """模拟数据库恢复后确认片缺失，要求重启对账撤销确认或明确阻塞。"""
    rows: list[dict[str, Any]] = manifest_rows(sources)
    upload: dict[str, Any] = create(harness, destination, rows, '确认片缺失')
    files: list[dict[str, Any]] = transfer(harness, upload, rows, sources)
    previous_revision: int = detail(harness, upload['id'])['revision']
    harness.stop()
    receipt: Path = harness.volume / 'staging' / upload['id'] / 'parts' / (files[0]['id'] + '-0')
    if not receipt.is_file() or not receipt.resolve().is_relative_to(harness.volume.resolve()):
        raise AssertionError('缺失故障只能作用于本轮实际确认片')
    receipt.unlink()
    harness.start()
    deadline: float = time.monotonic() + 8
    while True:
        actual: dict[str, Any] = detail(harness, upload['id'])
        if actual['state'] in {'failed', 'blocked', 'recovery_required'} or actual['state'] == 'receiving' and actual['confirmedBytes'] == 0:
            break
        if time.monotonic() >= deadline:
            raise AssertionError('重启后仍把磁盘缺失的片记为完整持久确认')
        time.sleep(0.1)
    harness.check(not actual['itemIds'] and actual['importState'] != 'imported' and actual['revision'] > previous_revision, '恢复：账本确认而片正文缺失时，真实重启撤销确认或明确阻塞并推进控制版本，不冒进发布')
    cancel(harness, upload['id'])


def verify_import_retry(harness: UploadHarness, destination: dict[str, Any], sources: dict[str, Path]) -> None:
    """让实际扫描插入失败，再只重试入库，证明不重传或重新发布原成品。"""
    rows: list[dict[str, Any]] = manifest_rows(sources)
    upload: dict[str, Any] = create(harness, destination, rows, '仅重试入库')
    transfer(harness, upload, rows, sources)
    with closing(harness.database()) as database:
        database.execute("CREATE TRIGGER verify_upload_import_failure BEFORE INSERT ON items WHEN NEW.library_id=" + str(int(destination['libraryId'])) + " BEGIN SELECT RAISE(FAIL,'隔离上传扫描故障夹具'); END")
        database.commit()
    try:
        current: dict[str, Any] = detail(harness, upload['id'])
        api(harness.client, '/api/uploads/' + upload['id'] + '/complete', 'POST', {'revision': current['revision'], 'requestId': operation_id()}, 202)
        deadline: float = time.monotonic() + 25
        while True:
            current = detail(harness, upload['id'])
            if current['state'] == 'published' and current['importState'] == 'failed':
                break
            if current['importState'] == 'imported' or time.monotonic() > deadline:
                raise AssertionError('实际扫描故障未形成可重试入库失败')
            time.sleep(0.1)
    finally:
        with closing(harness.database()) as database:
            database.execute('DROP TRIGGER IF EXISTS verify_upload_import_failure')
            database.commit()
    final: Path = harness.volume / 'complete/image' / upload['id'] / next(iter(sources))
    before = final.stat()
    before_files: list[dict[str, Any]] = file_pages(harness, upload['id'])
    harness.check(not current['itemIds'] and final.is_file(), '入库：真实扫描失败只标记入库失败，已发布成品和确认分片账本仍保留')
    retry: dict[str, Any] = api(harness.client, '/api/uploads/' + upload['id'] + '/retry-import', 'POST', {'revision': current['revision'], 'requestId': operation_id()}, 202)['upload']
    api(harness.client, '/api/uploads/' + upload['id'] + '/retry-import', 'POST', {'revision': retry['revision'], 'requestId': operation_id()}, 409)
    imported: dict[str, Any] = wait_upload(harness, upload['id'], {'published'}, True)
    after = final.stat()
    harness.check(len(imported['itemIds']) == 1 and (before.st_ino, before.st_size, before.st_mtime_ns) == (after.st_ino, after.st_size, after.st_mtime_ns) and before_files == file_pages(harness, upload['id']), '入库：仅重试建立新扫描并确认实际覆盖，禁止扫描中重复调度且未改写原成品或重传')
    verify_readers(harness, imported, sources)


def verify_unknown_staging(harness: UploadHarness, destination: dict[str, Any], sources: dict[str, Path]) -> None:
    """在有账本会话目录加入自有未知哨兵，取消不能误删不在归属清单中的文件。"""
    rows: list[dict[str, Any]] = manifest_rows(sources)
    upload: dict[str, Any] = create(harness, destination, rows, '未知暂存条目保护')
    freeze(harness, upload, rows)
    sentinel: Path = harness.volume / 'staging' / upload['id'] / 'unknown-preserve.txt'
    payload: bytes = b'verify-upload-unowned-sentinel'
    sentinel.write_bytes(payload)
    current: dict[str, Any] = detail(harness, upload['id'])
    api(harness.client, '/api/uploads/' + upload['id'] + '/cancel', 'POST', {'revision': current['revision'], 'requestId': operation_id()}, 202)
    deadline: float = time.monotonic() + 8
    try:
        while True:
            current = detail(harness, upload['id'])
            try:
                intact: bool = sentinel.is_file() and sentinel.read_bytes() == payload
            except OSError:
                intact = False
            if not intact:
                raise AssertionError('取消误删或改写未知暂存条目')
            if current['state'] in {'blocked', 'failed', 'recovery_required'} and current['error']:
                break
            if time.monotonic() > deadline:
                raise AssertionError('未知暂存条目未形成明确保护状态')
            time.sleep(0.1)
        harness.check(True, '清理：有账本UUID内出现未知条目时取消明确阻塞，保留未知哨兵且不递归误删')
    finally:
        if sentinel.is_file() and sentinel.read_bytes() == payload:
            sentinel.unlink()
    cancel(harness, upload['id'])


def verify_replaced_staging(harness: UploadHarness, destination: dict[str, Any], sources: dict[str, Path]) -> None:
    """替换为同名普通会话目录后，即使片文件名合法也不能自动接管或清理。"""
    rows: list[dict[str, Any]] = manifest_rows(sources)
    upload: dict[str, Any] = create(harness, destination, rows, '替换暂存目录保护')
    files: list[dict[str, Any]] = transfer(harness, upload, rows, sources)
    staging: Path = harness.volume / 'staging' / upload['id']
    original: Path = harness.sources / ('目录身份原始暂存-' + upload['id'])
    previous_identity: int = staging.stat().st_ino
    staging.rename(original)
    staging.mkdir()
    copied_metadata: dict[Path, bytes] = {}  # 复制本轮服务生成的少量根标记，不能仅以标记存在冒充目录身份。
    for entry in original.iterdir():
        if entry.is_file() and not entry.is_symlink() and entry.stat().st_size <= JSON_LIMIT:
            value: bytes = entry.read_bytes()
            copied: Path = staging / entry.name
            copied.write_bytes(value)
            copied_metadata[copied] = value
    parts: Path = staging / 'parts'
    parts.mkdir()
    sentinel: Path = parts / (files[0]['id'] + '-0')
    payload: bytes = b'verify-upload-foreign-replacement-part'
    sentinel.write_bytes(payload)
    if staging.stat().st_ino == previous_identity:
        raise AssertionError('目录替换夹具未改变真实目录身份')
    try:
        current: dict[str, Any] = detail(harness, upload['id'])
        api(harness.client, '/api/uploads/' + upload['id'] + '/cancel', 'POST', {'revision': current['revision'], 'requestId': operation_id()}, 202)
        current = wait_upload(harness, upload['id'], {'cancelled', 'blocked', 'failed', 'recovery_required'})
        try:
            preserved: bool = sentinel.is_file() and sentinel.read_bytes() == payload
        except OSError:
            preserved = False
        harness.check(current['state'] != 'cancelled' and bool(current['error']) and preserved and original.is_dir(), '清理：会话目录真实身份被替换后，即使片名称合法也明确阻塞并保留新旧两套目录')
    finally:
        # 只移除本方法新建且内容吻合的替换哨兵和空目录，再归还保留的原目录。
        if sentinel.is_file() and sentinel.read_bytes() == payload:
            sentinel.unlink()
        if parts.is_dir() and not any(parts.iterdir()):
            parts.rmdir()
        for copied, value in copied_metadata.items():
            if copied.is_file() and copied.read_bytes() == value:
                copied.unlink()
        if staging.is_dir() and not any(staging.iterdir()):
            staging.rmdir()
        if original.is_dir() and not staging.exists():
            original.rename(staging)
    cancel(harness, upload['id'])


def verify_failure_lifecycle(harness: UploadHarness, destinations: dict[str, dict[str, Any]], sources: dict[str, dict[str, Path]], published: dict[str, Any]) -> None:
    """验证正文失败不发布、目标删除阻塞、取消清理、到期和停用后历史可读。"""
    invalid_sources: list[tuple[str, Path]] = []  # 坏正文与有效媒体使用相同真实传输链路。
    for name, package in (('损坏书籍目录.epub', '<package><metadata>'), ('缺少阅读书脊.epub', '<package xmlns="http://www.idpf.org/2007/opf" version="3.0"><metadata/><manifest/></package>')):
        bad = harness.sources / name
        with zipfile.ZipFile(bad, 'w') as book:
            book.writestr('mimetype', 'application/epub+zip', compress_type=zipfile.ZIP_STORED)
            book.writestr('META-INF/container.xml', '<?xml version="1.0"?><container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles></container>')
            book.writestr('OEBPS/content.opf', package)
        invalid_sources.append(('novel', bad))
    damaged_cbz: Path = harness.sources / '校验码损坏.cbz'
    with zipfile.ZipFile(damaged_cbz, 'w', compression=zipfile.ZIP_STORED) as book:
        book.writestr('1.png', next(iter(sources['image'].values())).read_bytes())
    with zipfile.ZipFile(damaged_cbz) as book:
        entry: zipfile.ZipInfo = book.infolist()[0]
        data_offset: int = entry.header_offset + 30 + len(entry.filename.encode('utf-8')) + len(entry.extra)
    damaged_bytes: bytearray = bytearray(damaged_cbz.read_bytes())
    # 保留PNG签名，仅破坏页正文，使实际读尽时必须检查ZIP CRC。
    damaged_bytes[data_offset + 24] ^= 1
    damaged_cbz.write_bytes(damaged_bytes)
    invalid_sources.append(('comic', damaged_cbz))
    for kind, bad in invalid_sources:
        name = bad.name
        rows: list[dict[str, Any]] = manifest_rows({name: bad})
        upload: dict[str, Any] = create(harness, destinations[kind], rows, '损坏内容')
        transfer(harness, upload, rows, {name: bad})
        current: dict[str, Any] = detail(harness, upload['id'])
        api(harness.client, '/api/uploads/' + upload['id'] + '/complete', 'POST', {'revision': current['revision'], 'requestId': operation_id()}, 202)
        failed: dict[str, Any] = wait_upload(harness, upload['id'], {'failed', 'blocked', 'recovery_required'})
        harness.check(not failed['itemIds'] and failed['importState'] != 'imported' and not (harness.volume / 'complete' / kind / upload['id']).exists(), '失败：' + name + '不发布、不入库且不产生可读成品')
        cancel(harness, upload['id'])
    verify_unrestricted_image_upload(harness, destinations, next(iter(sources['image'].values())))
    verify_import_retry(harness, destinations['image'], sources['image'])
    current = detail(harness, published['id'])
    result: dict[str, Any] = api(harness.client, '/api/uploads/' + published['id'] + '/cancel', 'POST', {'revision': current['revision'], 'requestId': operation_id()})['upload']
    code, _, payload = harness.client.request('/api/items/' + str(published['itemIds'][0]) + '/file')
    harness.check(result['state'] == 'published' and code == 200 and payload.startswith(b'\x89PNG'), '取消：已经发布的成品返回发布事实，不能作为临时数据删除')
    rows = manifest_rows(sources['video'])
    upload = create(harness, destinations['video'], rows, '删除目标')
    _, files = freeze(harness, upload, rows)
    api(harness.client, '/api/libraries/' + str(destinations['video']['libraryId']), 'DELETE')
    first: Path = next(iter(sources['video'].values()))
    part(harness.client, upload['id'], files[0]['id'], 0, first.read_bytes(), (409, 503))
    harness.check(not any(row['id'] == destinations['video']['libraryId'] for row in api(harness.client, '/api/libraries')['libraries']), '目标：传输中删库后新写阻塞且不偷偷重建媒体库')
    cancel(harness, upload['id'])
    rows = manifest_rows(sources['image'])
    expiring: dict[str, Any] = create(harness, destinations['image'], rows, '到期会话')
    _, files = freeze(harness, expiring, rows)
    image_bytes: bytes = next(iter(sources['image'].values())).read_bytes()
    part(harness.client, expiring['id'], files[0]['id'], 0, image_bytes)
    harness.stop()
    with closing(harness.database()) as database:
        database.execute("UPDATE uploads SET expires_at='2000-01-01T00:00:00Z' WHERE id=?", (expiring['id'],))
        database.commit()
    harness.start()
    expired: dict[str, Any] = wait_upload(harness, expiring['id'], {'expired'})
    harness.check(not expired['itemIds'] and not (harness.volume / 'staging' / expiring['id']).exists(), '清理：过期故障夹具在真实重启后只清理未发布会话')
    # 明确保存关闭，随后重启并覆盖环境开关时才能验证部署关闭边界。
    save_upload_enabled(harness, False)
    harness.stop()
    harness.overrides['NAS_UPLOAD_ENABLED'] = 'false'
    harness.start()
    capabilities: dict[str, Any] = api(harness.client, '/api/uploads/capabilities')
    api(harness.client, '/api/uploads/targets', 'POST', {'requestId': operation_id(), 'contentType': 'image'}, 503)
    code, _, body = harness.client.request('/api/items/' + str(published['itemIds'][0]) + '/file')
    harness.check(not capabilities['enabled'] and code == 200 and body.startswith(b'\x89PNG'), '停用：拒绝新上传，历史已发布图片仍通过原权限和门禁读取')
    harness.stop()
    harness.overrides.pop('NAS_UPLOAD_ENABLED')
    if shutil.disk_usage(harness.volume).free < 1024 ** 4:
        # 先恢复保存开关，再单独重启注入容量保底，避免关闭偏好把预期507遮蔽为503。
        harness.start()
        save_upload_enabled(harness, True)
        harness.stop()
        harness.overrides['NAS_UPLOAD_MIN_FREE_GIB'] = '1024'
        harness.start()
        rows = manifest_rows(sources['image'])
        before_count: int
        with closing(harness.database()) as database:
            before_count = database.execute('SELECT COUNT(*) FROM uploads').fetchone()[0]
        body: dict[str, Any] = {'requestId': operation_id(), 'targetId': destinations['image']['id'], 'contentType': 'image', 'fileCount': len(rows), 'totalBytes': sum(row['sizeBytes'] for row in rows), 'title': '空间拒绝'}
        api(harness.client, '/api/uploads', 'POST', body, 507)
        with closing(harness.database()) as database:
            after_count: int = database.execute('SELECT COUNT(*) FROM uploads').fetchone()[0]
        harness.check(before_count == after_count, '容量：显式保底超过卷空闲量时创建返回507，未创建会话或确认正文')


def save_upload_enabled(harness: UploadHarness, enabled: bool) -> dict[str, Any]:
    """通过管理员设置API保存并精确重试上传开关，不再发送像素配置。"""
    before: dict[str, Any] = api(harness.client, '/api/uploads/settings')
    body: dict[str, Any] = {'revision': before['revision'], 'requestId': operation_id(), 'enabled': enabled}
    value: dict[str, Any] = api(harness.client, '/api/uploads/settings', 'PUT', body)
    repeated: dict[str, Any] = api(harness.client, '/api/uploads/settings', 'PUT', body)
    if value != repeated or value['enabled'] != enabled or 'maxImagePixels' in value:
        raise AssertionError('上传开关保存或相同请求重试不稳定，或仍提供像素配置')
    return value


def verify_unrestricted_image_upload(harness: UploadHarness, destinations: dict[str, dict[str, Any]], png: Path) -> None:
    """以小型正文夹具验证图片、散图和CBZ不再嗅探格式、解析尺寸或完整解码。"""
    before: dict[str, Any] = api(harness.client, '/api/uploads/settings')
    legacy: dict[str, Any] = {'revision': before['revision'], 'requestId': operation_id(), 'enabled': True, 'maxImagePixels': 1_000_000}
    api(harness.client, '/api/uploads/settings', 'PUT', legacy)
    truncated: Path = harness.sources / '只有合法图片头.png'
    truncated.write_bytes(png.read_bytes()[:33])
    enormous: Path = harness.sources / '五十亿像素头.png'
    ihdr: bytes = b'IHDR' + struct.pack('>IIBBBBB', 100_000, 50_000, 8, 2, 0, 0, 0)
    enormous.write_bytes(b'\x89PNG\r\n\x1a\n' + struct.pack('>I', 13) + ihdr + struct.pack('>I', zlib.crc32(ihdr)))
    invalid_dimensions: Path = harness.sources / '无法解析尺寸.png'
    invalid_dimensions.write_bytes(b'\x89PNG\r\n\x1a\n' + b'invalid image body')
    mismatched: Path = harness.sources / 'PNG正文JPG后缀.jpg'
    mismatched.write_bytes(png.read_bytes())
    heic: Path = harness.sources / 'HEIC正文JPG后缀.jpg'
    heic.write_bytes(bytes.fromhex('00000018667479706865696300000000686569636d696631') + b'bounded HEIC-header admission fixture')
    unsigned: Path = harness.sources / '没有图片签名.png'
    unsigned.write_bytes(b'not a raster image')
    fixture_pages: tuple[Path, ...] = (truncated, enormous, invalid_dimensions, mismatched, heic, unsigned)
    archive: Path = harness.sources / '不解码漫画.cbz'
    with zipfile.ZipFile(archive, 'w', compression=zipfile.ZIP_STORED) as book:
        for index, page in enumerate(fixture_pages):
            book.write(page, str(index + 1) + page.suffix)
    scenarios: list[tuple[str, str, Path]] = [
        (kind, ('作品/第01话/' if kind == 'comic' else '') + source.name, source)
        for kind in ('image', 'comic') for source in fixture_pages
    ]
    scenarios.append(('comic', archive.name, archive))
    # HEIC头与损坏正文是小型准入夹具，并非可显示图片；验证原字节保留，不承诺预览或解码能力。
    for kind, name, source in scenarios:
        rows: list[dict[str, Any]] = manifest_rows({name: source})
        upload: dict[str, Any] = create(harness, destinations[kind], rows, '取消图片格式、解码和像素限制')
        transfer(harness, upload, rows, {name: source})
        current: dict[str, Any] = detail(harness, upload['id'])
        api(harness.client, '/api/uploads/' + upload['id'] + '/complete', 'POST', {'revision': current['revision'], 'requestId': operation_id()}, 202)
        published: dict[str, Any] = wait_upload(harness, upload['id'], {'published'}, True)
        route: str = '/api/items/' + str(published['itemIds'][0])
        content_route: str = route + '/file'
        if kind == 'comic' and source.suffix.lower() != '.cbz':
            # 漫画散图按章节目录入库，原字节从页面接口读取。
            pages: list[dict[str, Any]] = api(harness.client, route + '/comic')['pages']
            if len(pages) != 1:
                raise AssertionError('漫画散图夹具未按一个章节页面入库')
            content_route = pages[0]['url']
        code, _, content = harness.client.request(content_route)
        harness.check(published['itemCount'] == 1 and code == 200 and content == source.read_bytes(), '取消限制：' + kind + '的' + source.name + '实际发布入库并保留原字节，格式、正文和旧像素设置不再拦截')
        if source.suffix.lower() == '.cbz':
            archive_pages: list[dict[str, Any]] = api(harness.client, route + '/comic')['pages']
            if len(archive_pages) != len(fixture_pages):
                raise AssertionError('CBZ夹具未完整保留全部原始页面')
            for page, original in zip(archive_pages, fixture_pages, strict=True):
                page_code, _, page_bytes = harness.client.request(page['url'])
                harness.check(page_code == 200 and page_bytes == original.read_bytes(), '取消限制：CBZ原页面接口保留' + original.name + '的原字节')
    for kind in ('image', 'comic'):
        rows = [{'clientFileId': 'oversized-image', 'relativePath': '超过32MiB.png', 'sizeBytes': 32 * MIB + 1, 'lastModifiedMs': 0}]
        upload = create(harness, destinations[kind], rows, '保留图片大小限制')
        api(harness.client, '/api/uploads/' + upload['id'] + '/manifest/0', 'PUT', {'files': rows}, (400, 413))
        harness.check(detail(harness, upload['id'])['confirmedBytes'] == 0, '保留限制：' + kind + '超过32MiB的图片声明在传输前仍被拒绝')
        cancel(harness, upload['id'])
    save_upload_enabled(harness, True)


def verify_backup_offline(harness: UploadHarness, password: str) -> None:
    """核对非空上传账本的真实快照和停机维护，逐表比较全部非账号行。"""
    upload_tables: tuple[str, ...] = ('upload_targets', 'uploads', 'upload_manifest_pages', 'upload_files', 'upload_parts', 'upload_file_outputs')
    before = snapshot(harness.root / 'data/library.db')
    harness.check(before[0] == CURRENT_SCHEMA_VERSION and all(before[2][name] for name in upload_tables[:5]) and not before[2]['upload_file_outputs'] and not before[2]['video_transcode_outputs'], '兼容：当前schema包含上传MP4与已有视频恢复表，普通上传账本有真实业务记录')
    code, _, payload = harness.client.request('/api/backup')
    if code != 200 or not payload.startswith(b'SQLite format 3\x00'):
        raise AssertionError('非空上传账本无法通过实际快照下载检查')
    backup: Path = harness.root / 'data/verified-upload-backup.db'
    backup.write_bytes(payload)
    saved = snapshot(backup)
    with closing(sqlite3.connect(backup)) as database:
        valid: bool = database.execute('PRAGMA integrity_check').fetchone()[0] == 'ok' and database.execute('PRAGMA foreign_key_check').fetchone() is None
    harness.check(valid and saved[0] == CURRENT_SCHEMA_VERSION and all(saved[2][name] == before[2][name] for name in upload_tables) and saved[2]['video_transcode_outputs'] == before[2]['video_transcode_outputs'], '兼容：实际下载的当前schema快照完整保留上传账本及两张MP4转码事实表')
    harness.stop()
    stopped = snapshot(harness.root / 'data/library.db')
    # 离线维护仍显式限制到schema14，当前schema16只能拒绝并保持数据库原样。
    result, _, _ = account_cli(harness.binary, ['account', 'reset-password', '--data-dir', str(harness.root / 'data'), '--password-stdin'], generate_password().encode(), [password.encode()], harness.root / 'logs/offline-reset.log')
    after = snapshot(harness.root / 'data/library.db')
    harness.check(result == 1 and stopped == after, '兼容：实际当前schema离线改密按维护兼容边界拒绝且数据库原样保留')
    harness.start()
    api(harness.client, '/api/login', 'POST', {'username': 'uploads-admin', 'password': password}, user_id=None)
    harness.check(bool(api(harness.client, '/api/uploads')['uploads']), '兼容：离线维护拒绝后原密码可真实登录，原上传会话仍由原账号读取')


def frozen_schema10(harness: UploadHarness) -> str:
    """仅使用冻结v1至v10 DDL构造真实旧库和非空媒体、账号及个人数据。"""
    database_path: Path = harness.root / 'data/library.db'
    create_legacy_database(database_path, 6)
    repository: Path = Path(__file__).resolve().parent.parent
    token: str = secrets.token_hex(32)
    image: Path = harness.root / 'media/历史图片.png'
    make_png(image, 9, 160, 120)
    with closing(harness.database()) as database:
        for version, filename in ((7, 'family_schema.go'), (8, 'automation_schema.go'), (9, 'recycle_schema.go'), (10, 'media_album_schema.go')):
            source: str = (repository / 'internal/app' / filename).read_text(encoding='utf-8')
            schema: list[str] = re.findall(r'^const schemaV' + str(version) + r' = `([^`]*)`', source, re.MULTILINE)
            if len(schema) != 1:
                raise AssertionError('冻结历史迁移缺失或不唯一')
            database.executescript(schema[0])
        database.execute("INSERT INTO users(id,username,password_hash,role) VALUES(1,'legacy-uploads',?,'admin')", (LEGACY_PASSWORDS[0][2],))
        database.execute("INSERT INTO users(id,username,password_hash,role) VALUES(2,'legacy-viewer',?,'viewer')", (LEGACY_PASSWORDS[0][2],))
        database.execute("INSERT INTO libraries(id,name,type,path) VALUES(1,'历史图片库','image',?)", (str(harness.root / 'media'),))
        database.execute("INSERT INTO items(id,library_id,title,type,relative_path,size,mime,added_at,updated_at,mod_time,enrich_state,width,height) VALUES(1,1,'历史图片','image','历史图片.png',?,'image/png','2026-12-01T00:00:00Z','2026-12-01T00:00:00Z',?,'done',160,120)", (image.stat().st_size, image.stat().st_mtime_ns))
        database.execute('INSERT INTO library_grants(user_id,library_id) VALUES(2,1)')
        database.execute("INSERT INTO user_items(user_id,item_id,favorite,tags) VALUES(1,1,1,'[\"历史标签\"]')")
        database.execute("INSERT INTO progress(user_id,item_id,position,total,locator,updated_at) VALUES(1,1,2,10,'image:2','2026-12-01T00:00:00Z')")
        database.execute("INSERT INTO media_albums(id,user_id,name,type,revision,created_at,updated_at) VALUES(1,1,'历史合集','image',3,'2026-12-01T00:00:00Z','2026-12-01T00:00:00Z')")
        database.execute("INSERT INTO media_album_items(album_id,item_id,added_at) VALUES(1,1,'2026-12-01T00:00:00Z')")
        database.execute("INSERT INTO sessions(token_hash,user_id,expires_at,session_id,created_at,client_browser,client_os,auth_revision) VALUES(?,1,'2030-12-01T00:00:00Z',?,'2026-12-01T00:00:00Z','chrome','windows',0)", (hashlib.sha256(token.encode()).hexdigest(), secrets.token_hex(16)))
        database.execute('PRAGMA user_version=10')
        database.commit()
        if database.execute('PRAGMA foreign_key_check').fetchone() is not None or database.execute("SELECT count(*) FROM sqlite_schema WHERE name='uploads'").fetchone()[0] != 0:
            raise AssertionError('冻结schema10夹具错误包含新上传表或违反外键')
    return token


def rejected_start(harness: UploadHarness) -> bool:
    """只把自有服务明确非零退出记作拒绝，不能把就绪超时误当迁移保护。"""
    rejected: bool = False
    try:
        harness.start()
    except Exception:
        rejected = harness.owned is not None and harness.owned.process.poll() is not None and harness.owned.process.returncode != 0
    finally:
        harness.stop()
    return rejected


def verify_migrations(binary: Path, root: Path, assertions: list[str]) -> None:
    """验证真实schema10升级、故意冲突的事务回滚及schema17未来版本拒绝。"""
    migration: UploadHarness = UploadHarness(binary, root / 'migration', assertions)
    token: str = frozen_schema10(migration)
    before = snapshot(migration.root / 'data/library.db')
    try:
        migration.start()
        after = snapshot(migration.root / 'data/library.db')
        migration.check(after[0] == CURRENT_SCHEMA_VERSION and all(after[2][name] == rows for name, rows in before[2].items()), '迁移：冻结v1至v10构造的真实非空旧库升级当前头，全部历史表原行保持')
        item: dict[str, Any] = api(migration.client, '/api/items/1', headers={'Cookie': 'nas_session=' + token})['item']
        albums: list[dict[str, Any]] = api(migration.client, '/api/albums', headers={'Cookie': 'nas_session=' + token})['albums']
        migration.check(item['favorite'] and item['tags'] == ['历史标签'] and item['progress']['position'] == 2 and albums[0]['revision'] == 3 and albums[0]['itemCount'] == 1, '迁移：旧Cookie仍有效，收藏、标签、进度与合集可通过原接口读取')
        api(migration.client, '/api/login', 'POST', {'username': 'legacy-viewer', 'password': LEGACY_PASSWORDS[0][1]}, user_id=None)
        visible: dict[str, Any] = api(migration.client, '/api/items/1', user_id=2)['item']
        api(migration.client, '/api/uploads/capabilities', expected=403, user_id=2)
        migration.check(visible['id'] == 1 and not visible['favorite'], '迁移：历史成员按原家庭授权读取媒体，个人状态与管理员隔离且不能使用上传管理接口')
        with closing(migration.database()) as database:
            strict_tables: int = database.execute("SELECT COUNT(*) FROM pragma_table_list WHERE name IN ('upload_targets','uploads','upload_manifest_pages','upload_files','upload_parts') AND strict=1").fetchone()[0]
            migration.check(strict_tables == 5 and database.execute('PRAGMA foreign_key_check').fetchone() is None, '迁移：新增五张上传STRICT表及全部历史外键真实有效')
    finally:
        migration.stop()
    conflict: UploadHarness = UploadHarness(binary, root / 'schema-conflict', assertions)
    frozen_schema10(conflict)
    with closing(conflict.database()) as database:
        database.execute('CREATE TABLE upload_files(sentinel TEXT NOT NULL) STRICT')
        database.execute("INSERT INTO upload_files VALUES('不能接管的外来表')")
        database.commit()
    conflict_before = snapshot(conflict.root / 'data/library.db')
    refused: bool = rejected_start(conflict)
    conflict.check(refused and snapshot(conflict.root / 'data/library.db') == conflict_before, '迁移：中途遇外来upload_files冲突时服务拒绝，头10、前置新表及全部旧数据完整回滚')
    future: UploadHarness = UploadHarness(binary, root / 'schema-future', assertions)
    frozen_schema10(future)
    with closing(future.database()) as database:
        database.execute('PRAGMA user_version=' + str(CURRENT_SCHEMA_VERSION + 1))
        database.commit()
    future_before = snapshot(future.root / 'data/library.db')
    refused = rejected_start(future)
    future.check(refused and snapshot(future.root / 'data/library.db') == future_before, '迁移：未来schema头被真实服务拒绝，数据库结构与所有业务行原样保留')


def cleanup_payload(root: Path, application_name: str = 'application') -> None:
    """确认新建运行根归属后清理本轮数据库和媒体，只保留精简 JSON 与日志。"""
    if application_name not in ('application', 'migration', 'schema-conflict', 'schema-future'):
        raise RuntimeError('清理场景名称不在固定白名单中')
    application: Path = root / application_name
    expected: Path = root.resolve() / application_name
    if not application.exists():
        return
    if not root.resolve().is_relative_to((Path(__file__).resolve().parent.parent / '.runtime/verify').resolve()) or application.resolve() != expected:
        raise RuntimeError('清理路径不属于本轮隔离根')
    for name in ('data', 'data-uploads', 'media', 'web', 'upload-volume', 'sources'):
        candidate: Path = application / name
        if candidate.exists():
            if candidate.is_symlink() or getattr(candidate.lstat(), 'st_file_attributes', 0) & 1024:
                raise RuntimeError('清理目标不是本轮普通目录')
            shutil.rmtree(candidate)


def main() -> int:
    """绑定明确构建产物，执行真实验收并始终停止自有进程和清理媒体。"""
    parser: argparse.ArgumentParser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', required=True, type=Path, help='明确指定本轮构建的 Go 主服务产物')
    parser.add_argument('--root', help='仓库 .runtime/verify 下尚不存在的新运行目录')
    parser.add_argument('--evidence-dir', type=Path, help='可选精简证据目录，只写结果与断言，不复制凭据和媒体')
    parser.add_argument('--keep-payload', action='store_true', help='诊断失败时显式保留本轮媒体和 SQLite，默认自动清理')
    parser.add_argument('--case', choices=('all', 'manifest', 'boundaries', 'protocol', 'media', 'lifecycle', 'schema'), default='all', help='仅运行明确选择的场景，结果记录选择范围；默认全部')
    args: argparse.Namespace = parser.parse_args()
    binary: Path = args.binary.resolve()
    if not binary.is_file():
        parser.error('主服务产物不存在')
    root: Path = new_run_root(args.root, 'uploads')
    assertions: list[str] = []  # 只记录实际通过的固定中文断言。
    harness: UploadHarness = UploadHarness(binary, root / 'application', assertions)
    identity: dict[str, Any] = file_identity(binary)  # 验收始终绑定单一 SHA256 产物。
    started_at: str = now()  # 使用带时区的真实运行时间。
    samples: dict[str, dict[str, int]] = {}  # 只保存生成样本的逻辑名与字节数。
    password: str = generate_password()  # 本轮隔离主账号密码仅保留内存。
    passed: bool = False
    cleanup_failed: bool = False
    failure: str = ''
    try:
        harness.start()
        api(harness.client, '/api/setup', 'POST', {'username': 'uploads-admin', 'password': password}, 201, user_id=None)
        capabilities: dict[str, Any] = api(harness.client, '/api/uploads/capabilities')
        harness.check(capabilities['enabled'], '前置：真实隔离应用显式开启上传，未连接远端或真实下载器')
        destinations: dict[str, dict[str, Any]] = {kind: target(harness, kind) for kind in ('image', 'comic', 'novel', 'video')}
        data: dict[str, dict[str, Path]] = fixtures(harness)
        samples = {kind: {name: path.stat().st_size for name, path in files.items()} for kind, files in data.items()}
        if args.case in ('all', 'manifest'):
            verify_manifest(harness, destinations['image'], data['image']['照片.png'])
        if args.case in ('all', 'boundaries'):
            verify_boundaries(harness, destinations['video'])
        main_image: dict[str, Any] | None = None
        if args.case in ('all', 'protocol', 'lifecycle'):
            main_image = verify_protocol(harness, destinations['image'], data['image']['照片.png'])
        if args.case in ('all', 'media', 'lifecycle'):
            for kind, expected in (('image', 1), ('comic', 3), ('novel', 3), ('video', 1)):
                rows: list[dict[str, Any]] = manifest_rows(data[kind])
                upload: dict[str, Any] = create(harness, destinations[kind], rows, kind + '真实媒体')
                transfer(harness, upload, rows, data[kind])
                result: dict[str, Any] = complete(harness, upload['id'], expected)
                verify_readers(harness, result, data[kind])
            verify_avi_conversion(harness, destinations['video'], password)
        if args.case in ('all', 'media'):
            verify_item_paging(harness, destinations['image'], data['image']['照片.png'])
        if args.case in ('all', 'lifecycle'):
            if main_image is None:
                raise AssertionError('生命周期场景缺少真实已发布前置')
            verify_missing_part(harness, destinations['image'], data['image'])
            verify_unknown_staging(harness, destinations['image'], data['image'])
            verify_replaced_staging(harness, destinations['image'], data['image'])
            verify_failure_lifecycle(harness, destinations, data, main_image)
        if args.case == 'schema':
            rows = manifest_rows(data['image'])
            upload = create(harness, destinations['image'], rows, '兼容验收非空账本')
            transfer(harness, upload, rows, data['image'])
            complete(harness, upload['id'], 1)
        if args.case in ('all', 'schema'):
            verify_backup_offline(harness, password)
            verify_migrations(binary, root, assertions)
        passed = True
    except Exception as error:
        failure = type(error).__name__ + ':' + ','.join(str(frame.lineno) for frame in traceback.extract_tb(error.__traceback__))
        print('上传验收失败：' + failure, file=sys.stderr, flush=True)
        if isinstance(error, AssertionError):
            print(str(error), file=sys.stderr, flush=True)
    finally:
        try:
            harness.stop()
            if not args.keep_payload:
                for application_name in ('application', 'migration', 'schema-conflict', 'schema-future'):
                    cleanup_payload(root, application_name)
        except BaseException:
            cleanup_failed = True
        payload_retained: bool = any((root / application_name / name).exists() for application_name in ('application', 'migration', 'schema-conflict', 'schema-future') for name in ('data', 'data-uploads', 'media', 'web', 'upload-volume', 'sources'))
        result_document: dict[str, Any] = {'passed': passed and not cleanup_failed, 'selectedCase': args.case, 'assertions': len(assertions), 'startedAt': started_at, 'finishedAt': now(), 'platform': platform.platform(), 'source': source_identity(), 'verifier': file_identity(Path(__file__).resolve()), 'artifact': identity, 'runRoot': display_path(root), 'samples': samples, 'cleanupFailed': cleanup_failed, 'payloadRetained': payload_retained, 'failure': failure, 'targetNAS': False, 'limits': ['真实本机隔离 HTTP、SQLite 和四类小型媒体，不代表 NAS/Linux/真实代理验收', '四 GiB 项仅发送末片验证大偏移，未执行整部多 GiB 传输和性能测量', '实际进程停止重启不等同于机器掉电或所有持久化窗口注入', '本脚本不验证浏览器队列、只读文件系统、真实 ENOSPC 或挂载别名攻击']}
        write_json(root / 'assertions.json', assertions)
        write_json(root / 'result.json', result_document)
        if args.evidence_dir:
            evidence: Path = args.evidence_dir.resolve()
            evidence.mkdir(parents=True, exist_ok=True)
            prefix: str = 'uploads' if args.case == 'all' else 'uploads-' + args.case
            write_json(evidence / (prefix + '-result.json'), result_document)
            write_json(evidence / (prefix + '-assertions.json'), assertions)
    print(('上传验证通过：' if passed and not cleanup_failed else '上传验证未完成：') + str(len(assertions)) + '项；证据：' + str(root), flush=True)
    return 0 if passed and not cleanup_failed else 1


if __name__ == '__main__':
    from project_env import run_cli

    raise SystemExit(run_cli(main))
