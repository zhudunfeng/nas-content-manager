"""通过隔离真实服务验证上传默认目录、持久开关和断点续传，不依赖 FFmpeg。"""

from __future__ import annotations

import sys

if __name__ == '__main__':
    sys.dont_write_bytecode = True

import argparse
from contextlib import closing
import hashlib
import http.client
import json
import os
from pathlib import Path
import platform
import shutil
import socket
import stat
import struct
import time
import traceback
from typing import Any
from urllib.parse import urlsplit
import zlib

from verify import Client, generate_password, make_png
from verify_baseline import display_path, file_identity, new_run_root, now, sanitize, source_identity, write_json
from verify_uploads import MIB, UploadHarness, api, complete, confirmed, create, detail, freeze, local_client, manifest_rows, operation_id, part, target, transfer, wait_upload, wire


SETTINGS_ROUTE: str = '/api/uploads/settings'  # 管理员应用级上传设置路由。
PAYLOAD_NAMES: tuple[str, ...] = ('data', 'media', 'web', 'upload-volume', 'sources', 'data-uploads')  # 仅允许清理本工具创建的固定夹具目录。
SCENARIOS: tuple[str, ...] = ('defaults', 'unknown-root', 'deployment-off', 'protected-media', 'protected-backup', 'corrupt-settings')  # 每个场景都有独立数据库、端口和目录。


def settings(harness: UploadHarness) -> dict[str, Any]:
    """读取直接 DTO 并拒绝额外字段、错型以及服务器绝对路径泄露。"""
    value: dict[str, Any] = api(harness.client, SETTINGS_ROUTE)
    expected: set[str] = {'revision', 'enabled', 'available', 'reason', 'source'}
    if set(value) != expected or not isinstance(value['revision'], str) or type(value['enabled']) is not bool or type(value['available']) is not bool or not isinstance(value['reason'], str) or value['source'] not in {'saved', 'deployment', 'default'}:
        raise AssertionError('设置接口必须返回固定字段及严格类型的直接对象')
    if str(harness.root).lower() in value['reason'].lower() or harness.root.as_posix().lower() in value['reason'].lower():
        raise AssertionError('设置不可用说明泄露服务器绝对路径')
    return value


def save(harness: UploadHarness, enabled: bool) -> tuple[dict[str, Any], dict[str, Any]]:
    """冻结一次完整设置保存意图，核对保存与完全相同重试返回当前事实。"""
    before: dict[str, Any] = settings(harness)
    body: dict[str, Any] = {'revision': before['revision'], 'requestId': operation_id(), 'enabled': enabled}
    value: dict[str, Any] = api(harness.client, SETTINGS_ROUTE, 'PUT', body)
    repeated: dict[str, Any] = api(harness.client, SETTINGS_ROUTE, 'PUT', body)
    if value != repeated or value['enabled'] != enabled or value['source'] != 'saved' or value['revision'] == before['revision']:
        raise AssertionError('设置保存未生成持久版本或相同请求重试不稳定')
    return value, body


def bootstrap(harness: UploadHarness) -> None:
    """创建仅存于本轮内存的管理员凭据，登录真实隔离服务。"""
    harness.start()
    api(harness.client, '/api/setup', 'POST', {'username': 'upload-settings-admin', 'password': generate_password()}, 201, user_id=None)


def empty_libraries(harness: UploadHarness, label: str) -> None:
    """同时核对 HTTP 与 SQLite，设置读取不得隐式创建媒体库。"""
    libraries: list[dict[str, Any]] = api(harness.client, '/api/libraries')['libraries']
    with closing(harness.database()) as database:
        count: int = database.execute('SELECT COUNT(*) FROM libraries').fetchone()[0]
        version: int = database.execute('PRAGMA user_version').fetchone()[0]
    harness.check(not libraries and count == 0 and version == 12, label + '：设置及能力读取不建库，数据库保持 schema12')


def verify_access(harness: UploadHarness) -> tuple[Client, int]:
    """验证匿名、成员、跨站、账号绑定及另一管理员的真实会话边界。"""
    current: dict[str, Any] = settings(harness)
    request: dict[str, Any] = {'revision': current['revision'], 'requestId': operation_id(), 'enabled': False}
    anonymous: Client = local_client(harness.client.base)
    for method in ('GET', 'PUT'):
        api(anonymous, SETTINGS_ROUTE, method, request if method == 'PUT' else None, 401, user_id=None)
    harness.check(True, '权限：匿名读取和保存设置均返回401')
    accounts: dict[str, tuple[Client, int]] = {}
    for role in ('viewer', 'admin'):
        password: str = generate_password()
        row: dict[str, Any] = api(harness.client, '/api/users', 'POST', {'username': 'settings-' + role, 'password': password, 'role': role, 'libraryIds': []}, 201)['user']
        client: Client = local_client(harness.client.base)
        api(client, '/api/login', 'POST', {'username': row['username'], 'password': password}, user_id=None)
        accounts[role] = (client, row['id'])
    viewer, viewer_id = accounts['viewer']
    for method in ('GET', 'PUT'):
        api(viewer, SETTINGS_ROUTE, method, request if method == 'PUT' else None, 403, user_id=viewer_id)
        api(harness.client, SETTINGS_ROUTE, method, request if method == 'PUT' else None, 401, user_id=viewer_id)
    api(harness.client, SETTINGS_ROUTE, 'PUT', request, 403, headers={'Origin': 'https://foreign.invalid'})
    harness.check(settings(harness)['revision'] == request['revision'], '权限：普通成员403、错账号绑定401和跨站保存403均不修改设置')
    return accounts['admin']


def verify_strict(harness: UploadHarness) -> None:
    """发送原始重复键、缺失、错型、空值、尾随正文及六十四 KiB 边界。"""
    before: dict[str, Any] = settings(harness)
    body: dict[str, Any] = {'revision': before['revision'], 'requestId': operation_id(), 'enabled': True}
    encoded: bytes = json.dumps(body, separators=(',', ':')).encode('ascii')
    cases: list[tuple[str, bytes]] = [
        ('空正文', b''), ('对象缺字段', b'{}'), ('顶层空值', b'null'), ('顶层数组', b'[]'),
        ('未知字段', json.dumps(dict(body, root='invalid')).encode()),
        ('重复开关字段', encoded[:-1] + b',"enabled":false}'),
        ('重复版本字段', encoded[:-1] + b',"revision":"initial"}'),
        ('重复请求字段', encoded[:-1] + b',"requestId":"' + body['requestId'].encode() + b'"}'),
        ('尾随对象', encoded + b'{}'), ('非法JSON', b'{'),
        ('非法请求编号', json.dumps(dict(body, requestId='invalid')).encode()),
        ('非法版本', json.dumps(dict(body, revision='invalid')).encode()),
    ]
    for field in ('revision', 'requestId', 'enabled'):
        missing: dict[str, Any] = dict(body)
        del missing[field]
        cases.append((field + '缺失', json.dumps(missing).encode()))
        cases.append((field + '空值', json.dumps(dict(body, **{field: None})).encode()))
        cases.append((field + '错型', json.dumps(dict(body, **{field: 1})).encode()))
    cases.append(('历史像素字段空值', json.dumps(dict(body, maxImagePixels=None)).encode()))
    cases.append(('历史像素字段错型', json.dumps(dict(body, maxImagePixels='80000000')).encode()))
    cases.append(('历史像素字段小数', json.dumps(dict(body, maxImagePixels=1.5)).encode()))
    cases.append(('重复历史像素字段', encoded[:-1] + b',"maxImagePixels":1,"maxImagePixels":2}'))
    cases.append(('开关字符串', json.dumps(dict(body, enabled='false')).encode()))
    for label, raw in cases:
        code, _, _ = wire(harness.client, SETTINGS_ROUTE, 'PUT', raw, {'Content-Type': 'application/json'})
        harness.check(code == 400, '严格输入：' + label + '返回400')
    stale: bytes = json.dumps(dict(body, revision=operation_id()), separators=(',', ':')).encode('ascii')
    code, _, _ = wire(harness.client, SETTINGS_ROUTE, 'PUT', stale + b' ' * (65536 - len(stale)), {'Content-Type': 'application/json'})
    harness.check(code == 409, '正文边界：65536字节仍按有效JSON校验并返回版本冲突')
    code, _, _ = wire(harness.client, SETTINGS_ROUTE, 'PUT', encoded + b' ' * (65537 - len(encoded)), {'Content-Type': 'application/json'})
    harness.check(code == 413 and settings(harness) == before, '正文边界：65537字节返回413，所有非法输入保留原设置')


def png_source(harness: UploadHarness, padding_mib: int = 8) -> Path:
    """生成超过默认片长的有效 PNG，以实际字节覆盖关闭后的缺片续传。"""
    path: Path = harness.sources / ('真实分片照片' + str(padding_mib) + '.png')
    make_png(path, 17, 128, 96)
    original: bytes = path.read_bytes()
    text: bytes = b'upload-settings\x00' + b'x' * (padding_mib * MIB + 137)
    chunk: bytes = struct.pack('>I', len(text)) + b'tEXt' + text + struct.pack('>I', zlib.crc32(b'tEXt' + text))
    path.write_bytes(original[:-12] + chunk + original[-12:])
    return path


def disable_during_part(harness: UploadHarness, upload: dict[str, Any], file: dict[str, Any], data: bytes) -> tuple[dict[str, Any], dict[str, Any]]:
    """暂停实际片正文，等服务端接收文件出现后关闭，再补完正文验证最终确认闸门。"""
    address = urlsplit(harness.client.base)
    if address.hostname != '127.0.0.1' or address.port is None or len(data) < 256:
        raise AssertionError('在途分片只允许本轮回环实例及明确长度的两段正文')
    route: str = '/api/uploads/' + upload['id'] + '/files/' + file['id'] + '/parts/1'
    headers: list[tuple[str, str]] = [
        ('Host', address.netloc), ('Origin', harness.client.base), ('X-Qiku-User-ID', '1'),
        ('Content-Type', 'application/octet-stream'), ('Content-Length', str(len(data))),
        ('X-Qiku-Part-SHA256', hashlib.sha256(data).hexdigest()), ('Connection', 'close'),
        ('Cookie', '; '.join(cookie.name + '=' + cookie.value for cookie in harness.client.cookies)),
    ]
    receiving: Path = harness.volume / 'staging' / upload['id'] / 'receiving'
    with socket.create_connection((address.hostname, address.port), timeout=10) as connection:
        connection.sendall(('PUT ' + route + ' HTTP/1.1\r\n' + '\r\n'.join(name + ': ' + value for name, value in headers) + '\r\n\r\n').encode('ascii'))
        connection.sendall(data[:128])
        deadline: float = time.monotonic() + 5
        while time.monotonic() < deadline and not list(receiving.glob('receipt-*')):
            time.sleep(0.01)
        harness.check(bool(list(receiving.glob('receipt-*'))), '在途分片：真实连接已创建接收临时文件，正文尚未发送完成')
        # 开关必须能够在正文暂停期间完成，不允许由大请求长期占据设置写锁。
        off, request = save(harness, False)
        connection.sendall(data[128:])
        with http.client.HTTPResponse(connection) as response:
            response.begin()
            raw: bytes = response.read(65537)
            harness.check(response.status == 503 and len(raw) <= 65536 and '关闭' in json.loads(raw).get('error', ''), '在途分片：正文读取期间关闭后，完整正文也返回503且拒绝最终确认')
    return off, request


def verify_lifecycle(harness: UploadHarness, second_admin: tuple[Client, int]) -> None:
    """关闭传输后保留分片，真实重启验证保存优先级，重新启用并发布原图。"""
    destination: dict[str, Any] = target(harness, 'image')
    source: Path = png_source(harness)
    rows: list[dict[str, Any]] = manifest_rows({'真实两片照片.png': source})
    upload: dict[str, Any] = create(harness, destination, rows, '设置开关与真实续传')
    frozen, files = freeze(harness, upload, rows)
    file: dict[str, Any] = files[0]
    harness.check(file['partCount'] == 2 and frozen['chunkBytes'] == 8 * MIB, '续传：有效PNG实际分为八MiB整片与短尾片')
    with source.open('rb') as stream:
        first: bytes = stream.read(frozen['chunkBytes'])
        tail: bytes = stream.read(frozen['chunkBytes'])
    part(harness.client, upload['id'], file['id'], 0, first)
    acknowledged: list[dict[str, Any]] = confirmed(harness, upload['id'], file['id'])
    off, off_request = disable_during_part(harness, upload, file, tail)
    harness.check(not off['available'] and bool(off['reason']) and not api(harness.client, '/api/uploads/capabilities')['enabled'], '开关：保存关闭立即反映实际不可用和中文说明')
    api(harness.client, '/api/uploads/targets', 'POST', {'requestId': operation_id(), 'contentType': 'comic'}, 503)
    api(harness.client, '/api/uploads', 'POST', {'requestId': operation_id(), 'targetId': destination['id'], 'contentType': 'image', 'fileCount': 1, 'totalBytes': source.stat().st_size, 'title': '关闭拒绝'}, 503)
    part(harness.client, upload['id'], file['id'], 1, tail, 503)
    current: dict[str, Any] = detail(harness, upload['id'])
    api(harness.client, '/api/uploads/' + upload['id'] + '/complete', 'POST', {'revision': current['revision'], 'requestId': operation_id()}, 503)
    harness.check(current['state'] == 'receiving' and current['confirmedBytes'] == len(first) and confirmed(harness, upload['id'], file['id']) == acknowledged, '关闭：准备目标、创建、发片和发布均503，原确认片及接收状态保留')
    api(harness.client, SETTINGS_ROUTE, 'PUT', dict(off_request, enabled=True), 409)
    api(harness.client, SETTINGS_ROUTE, 'PUT', dict(off_request, requestId=operation_id()), 409)
    foreign, foreign_id = second_admin
    api(foreign, SETTINGS_ROUTE, 'PUT', off_request, 409, user_id=foreign_id)
    harness.check(settings(harness) == off, '并发控制：同编号改意图、过期版本和跨管理员重放均409')
    harness.stop()
    harness.overrides['NAS_UPLOAD_ENABLED'] = 'true'
    harness.start()
    harness.check(settings(harness) == off and confirmed(harness, upload['id'], file['id']) == acknowledged, '重启：保存关闭覆盖环境true，原确认分片仍可读取')
    harness.check(api(harness.client, SETTINGS_ROUTE, 'PUT', off_request) == off, '幂等：关闭请求的完全相同重试跨真实重启成功')
    on, on_request = save(harness, True)
    harness.check(on['available'] and not on['reason'], '开关：重新启用立即恢复原上传根可用性')
    harness.check(api(harness.client, SETTINGS_ROUTE, 'PUT', off_request) == on and settings(harness) == on, '幂等：旧成功请求重放返回当前快照，不撤销后来启用')
    harness.stop()
    harness.overrides['NAS_UPLOAD_ENABLED'] = 'false'
    harness.start()
    harness.check(settings(harness) == on and api(harness.client, SETTINGS_ROUTE, 'PUT', on_request) == on, '重启：保存启用覆盖环境false，启用请求重试保持同一版本')
    harness.check(confirmed(harness, upload['id'], file['id']) == acknowledged, '恢复：两次真实重启后首片摘要与确认事实一致')
    part(harness.client, upload['id'], file['id'], 1, tail)
    published: dict[str, Any] = complete(harness, upload['id'], 1)
    endpoint: str = '/api/items/' + str(published['itemIds'][0]) + '/file'
    code, _, content = harness.client.request(endpoint)
    harness.check(code == 200 and content == source.read_bytes(), '发布：补传原短尾片后真实入库，原文件接口逐字节等于源PNG')
    save(harness, False)
    code, _, content = harness.client.request(endpoint)
    harness.check(code == 200 and hashlib.sha256(content).digest() == hashlib.sha256(source.read_bytes()).digest(), '已发布内容：再次关闭上传后原媒体接口仍可读取完整PNG')


def verify_receipts(harness: UploadHarness) -> None:
    """制造超出回执上限的真实保存，校验文件边界和跨重启最近请求重放。"""
    requests: list[dict[str, Any]] = []
    for index in range(35):
        _, request = save(harness, index % 2 == 0)
        requests.append(request)
    state_path: Path = harness.root / 'data/upload-settings.json'
    state: dict[str, Any] = json.loads(state_path.read_text(encoding='utf-8'))
    receipts: list[dict[str, Any]] = state['receipts']
    harness.check(len(receipts) == 32 and state_path.stat().st_size <= 16 * 1024 and [row['input']['requestId'] for row in receipts] == [request['requestId'] for request in requests[-32:]], '回执：35次保存只持久保留最近32条，文件不超过十六KiB')
    before: dict[str, Any] = settings(harness)
    harness.stop()
    harness.start()
    harness.check(settings(harness) == before and api(harness.client, SETTINGS_ROUTE, 'PUT', requests[-1]) == before and api(harness.client, SETTINGS_ROUTE, 'PUT', requests[-2]) == before, '回执：最近请求跨重启可重试，较早保留请求不回退当前快照')
    api(harness.client, SETTINGS_ROUTE, 'PUT', requests[0], 409)
    api(harness.client, SETTINGS_ROUTE, 'PUT', dict(requests[-1], enabled=not requests[-1]['enabled']), 409)
    harness.check(settings(harness) == before, '回执：淘汰请求按过期版本冲突，保留编号改意图仍409')


def verify_legacy_settings(harness: UploadHarness) -> None:
    """核对废弃像素字段的历史持久状态、完整回执及旧页面兼容。"""
    before: dict[str, Any] = settings(harness)
    body: dict[str, Any] = {'revision': before['revision'], 'requestId': operation_id(), 'enabled': False, 'maxImagePixels': 400_000_000}
    accepted: dict[str, Any] = api(harness.client, SETTINGS_ROUTE, 'PUT', body)
    harness.check(accepted == settings(harness) and not accepted['enabled'], '兼容：旧页面仍可保存开关，当前响应不再提供像素配置')
    harness.stop()
    state_path: Path = harness.root / 'data/upload-settings.json'
    state: dict[str, Any] = json.loads(state_path.read_text(encoding='utf-8'))
    state['maxImagePixels'] = 400_000_000
    state_path.write_text(json.dumps(state, separators=(',', ':')), encoding='utf-8')
    harness.start()
    restored: dict[str, Any] = settings(harness)
    harness.check(restored == accepted and api(harness.client, SETTINGS_ROUTE, 'PUT', body) == restored, '兼容：带旧像素字段及嵌套回执的持久文件正常加载，跨重启原请求精确重试')
    api(harness.client, SETTINGS_ROUTE, 'PUT', dict(body, maxImagePixels=80_000_000), 409)
    without_pixels: dict[str, Any] = dict(body)
    without_pixels.pop('maxImagePixels')
    api(harness.client, SETTINGS_ROUTE, 'PUT', without_pixels, 409)
    harness.check(settings(harness) == restored, '兼容：同编号更改或省略历史像素字段仍为不同意图，返回409且不修改开关')
    legacy: dict[str, Any] = {'revision': restored['revision'], 'requestId': operation_id(), 'enabled': True, 'maxImagePixels': 400_000_001}
    value: dict[str, Any] = api(harness.client, SETTINGS_ROUTE, 'PUT', legacy)
    harness.check(value['enabled'] and api(harness.client, SETTINGS_ROUTE, 'PUT', legacy) == value, '取消限制：旧字段超过旧上限及步进仍可保存开关，不再验证像素预算')
    latest, latest_body = save(harness, False)
    harness.stop()
    saved: dict[str, Any] = json.loads(state_path.read_text(encoding='utf-8'))
    harness.check('maxImagePixels' not in saved and saved['receipts'][-1]['input'] == latest_body and any(receipt['input'] == body for receipt in saved['receipts']), '兼容：新保存去掉顶层像素配置且保留历史回执原意图')
    harness.start()
    harness.check(settings(harness) == latest and api(harness.client, SETTINGS_ROUTE, 'PUT', legacy) == latest and not settings(harness)['enabled'], '兼容：迁移后跨重启重放旧回执只返回当前快照，不恢复历史开关')


def verify_processing_toggles(harness: UploadHarness) -> None:
    """受理实际多片PNG整理后连续关闭与启用，验证取消信号不制造持久失败。"""
    if not settings(harness)['enabled']:
        save(harness, True)
    destination: dict[str, Any] = target(harness, 'image')
    source: Path = png_source(harness, 16)
    rows: list[dict[str, Any]] = manifest_rows({'整理切换.png': source})
    upload: dict[str, Any] = create(harness, destination, rows, '整理中连续切换')
    transfer(harness, upload, rows, {'整理切换.png': source})
    current: dict[str, Any] = detail(harness, upload['id'])
    accepted: dict[str, Any] = api(harness.client, '/api/uploads/' + upload['id'] + '/complete', 'POST', {'revision': current['revision'], 'requestId': operation_id()}, 202)['upload']
    harness.check(accepted['state'] == 'processing', '整理切换：真实三片PNG已持久受理并返回processing状态')
    for _ in range(6):
        save(harness, False)
        save(harness, True)
    published: dict[str, Any] = wait_upload(harness, upload['id'], {'published'}, True)
    code, _, content = harness.client.request('/api/items/' + str(published['itemIds'][0]) + '/file')
    harness.check(published['confirmedBytes'] == source.stat().st_size and published['itemCount'] == 1 and code == 200 and content == source.read_bytes(), '整理切换：受理后连续六次关闭再启用，最终真实发布入库且原PNG字节一致')


def verify_default(harness: UploadHarness) -> None:
    """覆盖原生默认根、无隐式建库、权限、严格输入与完整开关生命周期。"""
    harness.check(not harness.volume.exists(), '默认目录：启动前自动上传根尚不存在')
    bootstrap(harness)
    value: dict[str, Any] = settings(harness)
    capabilities: dict[str, Any] = api(harness.client, '/api/uploads/capabilities')
    expected: Path = Path(str((harness.root / 'data').resolve()) + '-uploads')
    protected: tuple[Path, ...] = (harness.root / 'data', harness.root / 'data/backups', harness.root / 'media')
    harness.check(harness.volume.resolve() == expected and harness.volume.is_dir() and (harness.volume / '.qiku-upload-root.json').is_file() and all(not expected.is_relative_to(path.resolve()) and not path.resolve().is_relative_to(expected) for path in protected), '默认目录：安全创建数据目录相邻专属上传根，与数据、备份和媒体根隔离')
    harness.check(value['enabled'] and value['available'] and value['source'] == 'default' and not value['reason'] and capabilities['enabled'] and not capabilities['targets'], '默认状态：未配置开关或根时启用且实际可用，不再返回像素配置且无隐式上传目标')
    for _ in range(3):
        settings(harness)
        api(harness.client, '/api/uploads/capabilities')
    empty_libraries(harness, '默认状态')
    second_admin: tuple[Client, int] = verify_access(harness)
    verify_strict(harness)
    verify_lifecycle(harness, second_admin)
    verify_processing_toggles(harness)
    verify_receipts(harness)
    verify_legacy_settings(harness)


def verify_boundary(harness: UploadHarness, name: str) -> None:
    """验证未知默认目录、部署禁用及受保护目录重叠均保持真实磁盘边界。"""
    sentinel: Path = harness.volume / 'sentinel.bin'
    sentinel_bytes: bytes = b'owned-verifier-unknown-root\x00\x17'
    if name == 'unknown-root':
        harness.volume.mkdir()
        sentinel.write_bytes(sentinel_bytes)
    elif name == 'deployment-off':
        harness.overrides['NAS_UPLOAD_ENABLED'] = 'false'
    elif name == 'protected-media':
        harness.volume.mkdir()
        harness.overrides['NAS_MEDIA_ROOTS'] = str(harness.volume)
    elif name == 'protected-backup':
        harness.overrides['NAS_BACKUP_DIR'] = str(harness.volume)
    elif name == 'corrupt-settings':
        (harness.root / 'data/upload-settings.json').write_bytes(b'{"version":1,')
    bootstrap(harness)
    value: dict[str, Any] = settings(harness)
    capabilities: dict[str, Any] = api(harness.client, '/api/uploads/capabilities')
    if name == 'corrupt-settings':
        original: bytes = b'{"version":1,'
        state_path: Path = harness.root / 'data/upload-settings.json'
        harness.check(not value['enabled'] and not value['available'] and bool(value['reason']) and not capabilities['enabled'] and not harness.volume.exists(), '损坏设置：持久JSON损坏时关闭写入且不创建自动根')
        api(harness.client, SETTINGS_ROUTE, 'PUT', {'revision': value['revision'], 'requestId': operation_id(), 'enabled': True}, 503)
        api(harness.client, '/api/uploads/targets', 'POST', {'requestId': operation_id(), 'contentType': 'image'}, 503)
        harness.check(state_path.read_bytes() == original and not harness.volume.exists(), '损坏设置：保存与建目标均503，原损坏文件逐字节保留')
        empty_libraries(harness, '损坏设置')
        return
    if name == 'deployment-off':
        harness.check(not value['enabled'] and not value['available'] and value['source'] == 'deployment' and bool(value['reason']) and not harness.volume.exists(), '部署关闭：显式false不创建自动根，读取设置和能力也不创建')
        empty_libraries(harness, '部署关闭')
        on, _ = save(harness, True)
        harness.check(on['enabled'] and on['available'] and on['source'] == 'saved' and harness.volume.is_dir(), '延迟启用：前端开关保存后安全创建原自动根，保存值覆盖部署false')
        empty_libraries(harness, '延迟启用')
        return
    harness.check(value['enabled'] and not value['available'] and bool(value['reason']) and not capabilities['enabled'] and not (harness.volume / '.qiku-upload-root.json').exists(), name + '：启用偏好与不可用状态分开返回，不接管目录')
    api(harness.client, '/api/uploads/targets', 'POST', {'requestId': operation_id(), 'contentType': 'image'}, 503)
    if name == 'unknown-root':
        harness.check(sentinel.read_bytes() == sentinel_bytes and sorted(path.name for path in harness.volume.iterdir()) == ['sentinel.bin'], '未知目录：原哨兵字节和目录内容完整保留，无标记、暂存或删除')
    elif name == 'protected-media':
        harness.check(not list(harness.volume.iterdir()), '媒体隔离：自动根与媒体根重叠时不创建任何上传文件')
    else:
        harness.check(not harness.volume.exists(), '备份隔离：自动根与备份根重叠时在创建目录前拒绝')
    empty_libraries(harness, name)


def cleanup(root: Path, harnesses: list[UploadHarness]) -> None:
    """停止所有自有进程后，仅清理本轮固定夹具，拒绝链接或重解析目录。"""
    for harness in harnesses:
        harness.stop()
    parent: Path = (Path(__file__).resolve().parent.parent / '.runtime/verify').resolve()
    if root.is_symlink() or not root.resolve().is_relative_to(parent):
        raise RuntimeError('清理运行根不属于本轮verify目录')
    for harness in harnesses:
        if harness.root.name not in SCENARIOS or harness.root.resolve() != root.resolve() / harness.root.name:
            raise RuntimeError('清理场景不属于本轮固定白名单')
        for name in PAYLOAD_NAMES:
            candidate: Path = harness.root / name
            if not os.path.lexists(candidate):
                continue
            if candidate.is_symlink() or getattr(candidate.lstat(), 'st_file_attributes', 0) & 1024:
                raise RuntimeError('清理根包含链接或重解析点，保留现场')
            for current, directories, files in os.walk(candidate, followlinks=False):
                for entry in [Path(current), *(Path(current) / child for child in directories + files)]:
                    metadata: os.stat_result = entry.lstat()
                    if stat.S_ISLNK(metadata.st_mode) or getattr(metadata, 'st_file_attributes', 0) & 1024:
                        raise RuntimeError('清理夹具包含链接或重解析点，保留现场')
            shutil.rmtree(candidate)


def main() -> int:
    """运行独立真实HTTP场景，以唯一文件名保留每次成败证据并回收自有夹具。"""
    parser: argparse.ArgumentParser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', required=True, type=Path, help='本次实际使用的Go服务产物')
    parser.add_argument('--root', help='仓库.runtime/verify下尚不存在的新运行根')
    parser.add_argument('--evidence-dir', type=Path, help='追加唯一运行名的精简结果及断言文件，保留历史失败')
    parser.add_argument('--case', choices=('all', *SCENARIOS), default='all', help='仅执行明确选择的隔离场景，默认全部')
    args: argparse.Namespace = parser.parse_args()
    binary: Path = args.binary.resolve()
    if not binary.is_file():
        parser.error('服务产物不存在')
    root: Path = new_run_root(args.root, 'upload-settings')
    artifact: dict[str, Any] = file_identity(binary)
    verifier: dict[str, Any] = file_identity(Path(__file__).resolve())
    started_at: str = now()
    assertions: list[str] = []  # 仅记录真实完成的中文断言。
    harnesses: list[UploadHarness] = []  # 所有自有服务均在finally中停止。
    selected: list[str] = list(SCENARIOS) if args.case == 'all' else [args.case]
    cases: list[dict[str, Any]] = [{'name': name, 'status': 'not_run', 'passed': False, 'assertions': 0} for name in selected]  # 单独保存各场景状态，未执行不计通过。
    passed: bool = False
    cleanup_failed: bool = False
    failure: str = ''
    failure_assertion: str = ''  # 仅记录经过脱敏的固定断言说明，不记录响应或凭据。
    try:
        for record in cases:
            name: str = record['name']
            record['status'] = 'running'
            before_count: int = len(assertions)
            harness: UploadHarness = UploadHarness(binary, root / name, assertions)
            harnesses.append(harness)
            # 清空继承覆盖以实测原生默认值，不能让基础夹具的显式配置冒充默认。
            harness.overrides.update({'NAS_UPLOAD_ENABLED': '', 'NAS_UPLOAD_ROOT': ''})
            harness.volume = harness.root / 'data-uploads'
            try:
                if name == 'defaults':
                    verify_default(harness)
                else:
                    verify_boundary(harness, name)
                record['passed'] = True
                record['status'] = 'passed'
            finally:
                record['assertions'] = len(assertions) - before_count
                if record['status'] == 'running':
                    record['status'] = 'failed'
                harness.stop()
        if file_identity(binary) != artifact:
            raise AssertionError('验证期间服务产物发生变化，不能绑定单一构建证据')
        passed = True
    except Exception as error:
        failure = type(error).__name__ + ':' + ','.join(str(frame.lineno) for frame in traceback.extract_tb(error.__traceback__))
        print('上传设置验证失败：' + failure, file=sys.stderr, flush=True)
        if isinstance(error, AssertionError):
            failure_assertion = sanitize(str(error))
            print(str(error), file=sys.stderr, flush=True)
    finally:
        try:
            cleanup(root, harnesses)
        except BaseException:
            cleanup_failed = True
        retained: bool = any(os.path.lexists(harness.root / name) for harness in harnesses for name in PAYLOAD_NAMES)
        result: dict[str, Any] = {'passed': passed and not cleanup_failed, 'selectedCase': args.case, 'scenarios': cases, 'assertions': len(assertions), 'startedAt': started_at, 'finishedAt': now(), 'platform': platform.platform(), 'source': source_identity(), 'artifact': artifact, 'verifier': verifier, 'runRoot': display_path(root), 'cleanupFailed': cleanup_failed, 'payloadRetained': retained, 'failure': failure, 'failureAssertion': failure_assertion, 'targetNAS': False, 'limits': ['真实本机回环HTTP、SQLite、PNG分片与进程重启；不代表NAS/Linux/真实代理验收', '未依赖FFmpeg，未执行多GiB吞吐量或断电测试', '整理切换覆盖真实processing受理后快速开关，不强制调度每个内部发布窗口', '浏览器交互、真实ENOSPC和挂载别名攻击由专门场景另验']}
        write_json(root / 'result.json', result)
        write_json(root / 'assertions.json', assertions)
        if args.evidence_dir:
            evidence: Path = args.evidence_dir.resolve()
            evidence.mkdir(parents=True, exist_ok=True)
            write_json(evidence / (root.name + '-result.json'), result)
            write_json(evidence / (root.name + '-assertions.json'), assertions)
    print(('上传设置验证通过：' if passed and not cleanup_failed else '上传设置验证未通过：') + str(len(assertions)) + '项；证据：' + display_path(root), flush=True)
    return 0 if passed and not cleanup_failed else 1


if __name__ == '__main__':
    from project_env import run_cli

    raise SystemExit(run_cli(main))
