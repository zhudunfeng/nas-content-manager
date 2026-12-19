"""通过自有实际应用验证三类个人合集、迁移、权限、回收与数据库备份。"""

from __future__ import annotations

import argparse
from contextlib import closing
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import sys
import traceback
from typing import Any
from urllib.parse import quote

from verify import Client, generate_password, make_png
from verify_account import AccountHarness, LEGACY_PASSWORDS
from verify_account_offline import run_cli as account_cli, snapshot
from verify_baseline import file_identity, new_run_root, write_json
from verify_recycle import add_library, check, request
from verify_schema import CURRENT_SCHEMA_VERSION, create_legacy_database


def fixture(harness: AccountHarness) -> dict[str, Any]:
    """构造真实PNG、漫画目录和H264视频，再通过原入库入口取得内容编号。"""
    ffmpeg: str | None = shutil.which('ffmpeg')
    if ffmpeg is None:
        raise RuntimeError('合集视频验收需要现有FFmpeg')
    libraries: dict[str, int] = {}  # 本轮三类媒体及类型拒绝夹具的库编号。
    for kind in ('image', 'comic', 'video', 'novel'):
        directory: Path = harness.root / 'media' / kind
        directory.mkdir()
        if kind == 'image':
            for number in range(1, 55):
                make_png(directory / ('照片' + str(number).zfill(2) + '.png'), number, 160, 120)
        elif kind == 'comic':
            for number in (1, 2):
                make_png(directory / ('漫画' + str(number)) / '1.png', number, 160, 240)
                make_png(directory / ('漫画' + str(number)) / '2.png', number + 2, 160, 240)
        elif kind == 'video':
            video: Path = directory / '视频1.mp4'
            subprocess.run([ffmpeg, '-hide_banner', '-loglevel', 'error', '-f', 'lavfi', '-i', 'testsrc2=size=160x120:rate=12', '-t', '2', '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', str(video)], check=True, capture_output=True, timeout=20)
            shutil.copyfile(video, directory / '视频2.mp4')
        else:
            (directory / '小说.txt').write_text('合集类型边界验证。\n第二段。', encoding='utf-8')
        libraries[kind] = add_library(harness, kind + '合集验证库', kind, directory)
    items: dict[str, list[dict[str, Any]]] = {kind: request(harness.client, '/api/items?type=' + kind + '&sort=title&pageSize=96')['items'] for kind in libraries}
    if any(len(items[kind]) != count for kind, count in (('image', 54), ('comic', 2), ('video', 2), ('novel', 1))):
        raise AssertionError('真实三类媒体入库数量不匹配')
    return {'libraries': libraries, 'items': items}


def verify_api(harness: AccountHarness, evidence: list[str], data: dict[str, Any]) -> dict[str, int]:
    """覆盖合集生命周期、幂等成员、实时ACL、回收保留、分页及重启。"""
    admin: Client = harness.client
    albums: dict[str, int] = {}  # 本轮保留给浏览器与备份验证的合集。
    anonymous: Client = Client(admin.base)
    request(anonymous, '/api/albums', expected=401)
    check(evidence, request(admin, '/api/albums')['albums'] == [], '匿名不能读取合集，首次登录返回真实空数组')
    for body in ({'name': '', 'type': 'image'}, {'name': '  ', 'type': 'image'}, {'name': '长' * 81, 'type': 'comic'}, {'name': '错误', 'type': 'music'}, {'name': '错误', 'type': 'novel'}, {'name': '错误', 'type': 'mixed'}, {'name': None, 'type': 'image'}, {'name': '缺少类型'}, {'name': '额外', 'type': 'image', 'extra': True}):
        request(admin, '/api/albums', 'POST', body, 400)
    for raw in (b'{"name":"a","name":"b","type":"image"}', b'{"name":"a","type":"image"}{}', b'{"Name":"a","type":"image"}'):
        if harness.raw_request('/api/albums', raw)[0] != 400:
            raise AssertionError('合集严格JSON边界未拒绝')
    request(admin, '/api/albums?type=novel', expected=400)
    check(evidence, request(admin, '/api/albums')['albums'] == [], '空白、超长、错误类型、缺失、重复、未知与尾随JSON均拒绝且没有副作用')
    for kind in ('comic', 'video', 'image'):
        album = request(admin, '/api/albums', 'POST', {'name': '  ' + kind + '我的合集  ', 'type': kind}, 201)['album']
        album_id: int = int(album['id'])
        albums[kind] = album_id
        check(evidence, album['name'] == kind + '我的合集' and album['type'] == kind and album['itemCount'] == 0 and not album['coverUrl'] and album['revision'] == 1, kind + '空合集可创建并返回精确基础状态')
        for item in data['items'][kind][:2]:
            route: str = '/api/albums/' + str(album_id) + '/items/' + str(item['id'])
            request(admin, route, 'PUT')
            request(admin, route, 'PUT')
        row = request(admin, '/api/albums?type=' + kind)['albums'][0]
        check(evidence, row['itemCount'] == 2 and bool(row['coverUrl']) and not row['containsItem'], kind + '重复加入幂等且封面、可见计数准确')
        item_id: int = data['items'][kind][0]['id']
        memberships = request(admin, '/api/albums?type=' + kind + '&itemId=' + str(item_id))['albums']
        check(evidence, memberships[0]['containsItem'] and request(admin, '/api/items?albumId=' + str(album_id))['total'] == 2, kind + '成员关系与原媒体分页读取一致')
        other_type: str = 'image' if kind != 'image' else 'video'
        request(admin, '/api/albums/' + str(album_id) + '/items/' + str(data['items'][other_type][0]['id']), 'PUT', expected=400)
        check(evidence, request(admin, '/api/albums?type=' + kind)['albums'][0]['itemCount'] == 2, kind + '跨类型添加被拒绝且原成员不变')
    image_id: int = data['items']['image'][0]['id']
    album_id = albums['image']
    row = request(admin, '/api/albums?type=image')['albums'][0]
    renamed = request(admin, '/api/albums/' + str(album_id), 'PATCH', {'name': '旅行照片', 'revision': row['revision']})['album']
    request(admin, '/api/albums/' + str(album_id), 'PATCH', {'name': '旧改名', 'revision': row['revision']}, 409)
    check(evidence, renamed['name'] == '旅行照片' and renamed['revision'] > row['revision'], '改名持久化并拒绝旧修订覆盖')
    duplicate = request(admin, '/api/albums', 'POST', {'name': '同媒体另一个合集', 'type': 'image'}, 201)['album']
    member_route: str = '/api/albums/' + str(duplicate['id']) + '/items/' + str(image_id)
    request(admin, member_route, 'PUT')
    check(evidence, sum(row['containsItem'] for row in request(admin, '/api/albums?itemId=' + str(image_id))['albums']) == 2, '同一媒体可以属于多个同类型合集')
    request(admin, member_route, 'DELETE')
    request(admin, member_route, 'DELETE')
    request(admin, '/api/albums/' + str(duplicate['id']), 'DELETE')
    check(evidence, request(admin, '/api/items/' + str(image_id))['item']['id'] == image_id, '幂等移除成员与删除合集后原媒体保持可访问')
    original: bytes = (harness.root / 'media/image/照片01.png').read_bytes()
    code, _, payload = admin.request('/api/items/' + str(image_id) + '/file')
    check(evidence, code == 200 and payload == original, '删除合集后原始图片字节完全不变')
    paged = request(admin, '/api/albums', 'POST', {'name': '分页照片', 'type': 'image'}, 201)['album']
    for item in data['items']['image']:
        request(admin, '/api/albums/' + str(paged['id']) + '/items/' + str(item['id']), 'PUT')
    first = request(admin, '/api/items?albumId=' + str(paged['id']) + '&page=1&pageSize=48')
    second = request(admin, '/api/items?albumId=' + str(paged['id']) + '&page=2&pageSize=48')
    check(evidence, first['total'] == second['total'] == 54 and len(first['items']) == 48 and len(second['items']) == 6 and len({item['id'] for item in first['items'] + second['items']}) == 54, '合集成员分页总数准确且两页没有重复或遗漏')
    filtered = request(admin, '/api/items?albumId=' + str(paged['id']) + '&q=' + quote('照片01'))
    check(evidence, filtered['total'] == 1 and filtered['items'][0]['id'] == image_id, '合集筛选与原标题搜索可组合')
    request(admin, '/api/albums/' + str(paged['id']), 'DELETE')
    password: str = generate_password()
    user = request(admin, '/api/users', 'POST', {'username': 'albums-viewer', 'password': password, 'role': 'viewer', 'libraryIds': [data['libraries']['image']]}, 201)['user']
    viewer: Client = Client(admin.base)
    request(viewer, '/api/login', 'POST', {'username': 'albums-viewer', 'password': password})
    check(evidence, request(viewer, '/api/albums')['albums'] == [], '成员账号初始合集与管理员隔离')
    own = request(viewer, '/api/albums', 'POST', {'name': '成员照片', 'type': 'image'}, 201)['album']
    own_route: str = '/api/albums/' + str(own['id'])
    request(viewer, own_route + '/items/' + str(image_id), 'PUT')
    for client, foreign in ((viewer, album_id), (admin, own['id'])):
        request(client, '/api/items?albumId=' + str(foreign), expected=404)
        request(client, '/api/albums/' + str(foreign), 'PATCH', {'name': '不能覆盖', 'revision': 1}, 404)
        request(client, '/api/albums/' + str(foreign), 'DELETE', expected=404)
        request(client, '/api/albums/' + str(foreign) + '/items/' + str(image_id), 'PUT', expected=404)
        request(client, '/api/albums/' + str(foreign) + '/items/' + str(image_id), 'DELETE', expected=404)
    request(viewer, '/api/albums?itemId=' + str(data['items']['video'][0]['id']), expected=404)
    check(evidence, request(viewer, '/api/albums')['albums'][0]['itemCount'] == 1, '管理员和成员均不能猜编号读写对方合集，未授权媒体也不能探测成员关系')
    no_grants = request(admin, '/api/users/' + str(user['id']), 'PATCH', {'username': user['username'], 'role': 'viewer', 'disabled': False, 'libraryIds': [], 'revision': user['revision']})['user']
    request(viewer, '/api/login', 'POST', {'username': 'albums-viewer', 'password': password})
    hidden = request(viewer, '/api/albums')['albums'][0]
    request(viewer, own_route + '/items/' + str(image_id), 'PUT', expected=404)
    check(evidence, hidden['itemCount'] == 0 and not hidden['coverUrl'] and request(viewer, '/api/items?albumId=' + str(own['id']))['total'] == 0, '撤销库授权后合集计数、封面与成员同步隐藏')
    request(admin, '/api/users/' + str(user['id']), 'PATCH', {'username': user['username'], 'role': 'viewer', 'disabled': False, 'libraryIds': [data['libraries']['image']], 'revision': no_grants['revision']})
    request(viewer, '/api/login', 'POST', {'username': 'albums-viewer', 'password': password})
    check(evidence, request(viewer, '/api/albums')['albums'][0]['itemCount'] == 1, '重新授权后保留的原合集关系恢复可见')
    request(admin, '/api/items/' + str(image_id), 'DELETE')
    entry = request(admin, '/api/recycle-bin')['entries'][0]
    request(admin, '/api/albums/' + str(album_id) + '/items/' + str(image_id), 'PUT', expected=404)
    check(evidence, request(admin, '/api/albums?type=image')['albums'][0]['itemCount'] == 1 and request(viewer, '/api/albums')['albums'][0]['itemCount'] == 0, '回收后所有账号的合集计数均排除该媒体')
    request(admin, '/api/recycle-bin/' + str(entry['id']) + '/restore', 'POST', {})
    check(evidence, request(viewer, '/api/albums')['albums'][0]['itemCount'] == 1 and (harness.root / 'media/image/照片01.png').read_bytes() == original, '回收恢复后成员关系和原字节保留')
    request(admin, '/api/albums', 'POST', {'name': '跨站禁止', 'type': 'image'}, expected=201)
    code, _, _ = admin.request('/api/albums', 'POST', {'name': '拒绝', 'type': 'image'}, {'Origin': 'https://foreign.invalid'})
    check(evidence, code == 403, '跨站合集写入在统一安全层拒绝')
    harness.stop()
    harness.start()
    check(evidence, request(admin, '/api/items?albumId=' + str(album_id))['total'] == 2 and any(row['name'] == '旅行照片' for row in request(admin, '/api/albums')['albums']), '实际服务重启后合集名称及成员关系保持')
    return albums


def verify_legacy(binary: Path, root: Path, evidence: list[str]) -> None:
    """从冻结DDL构造真正schema9后升级，避免伪造降版本的最新库。"""
    harness: AccountHarness = AccountHarness(binary, root / 'legacy', evidence)
    database_path: Path = harness.root / 'data/library.db'
    create_legacy_database(database_path, 6)
    repository: Path = Path(__file__).resolve().parent.parent
    with closing(harness.database()) as database:
        for version, filename in ((7, 'family_schema.go'), (8, 'automation_schema.go'), (9, 'recycle_schema.go')):
            source: str = (repository / 'internal/app' / filename).read_text(encoding='utf-8')
            schema = re.findall(r'^const schemaV' + str(version) + r' = `([^`]*)`', source, re.MULTILINE)
            if len(schema) != 1:
                raise AssertionError('冻结历史迁移缺失')
            database.executescript(schema[0])
        database.execute('INSERT INTO users(id,username,password_hash,role) VALUES(1,?,?,?)', ('legacy-album', LEGACY_PASSWORDS[0][2], 'admin'))
        database.execute('PRAGMA user_version=9')
        database.commit()
        check(evidence, database.execute("SELECT count(*) FROM sqlite_schema WHERE name IN('media_albums','media_album_items')").fetchone()[0] == 0, '真正schema9迁移夹具不包含合集表')
    try:
        harness.start()
        request(harness.client, '/api/login', 'POST', {'username': 'legacy-album', 'password': LEGACY_PASSWORDS[0][1]})
        album = request(harness.client, '/api/albums', 'POST', {'name': '旧库升级后合集', 'type': 'comic'}, 201)['album']
        with closing(harness.database()) as database:
            check(evidence, database.execute('PRAGMA user_version').fetchone()[0] == CURRENT_SCHEMA_VERSION and database.execute('PRAGMA foreign_key_check').fetchone() is None and album['itemCount'] == 0, 'schema9实际升级到当前头，旧账号仍可登录并创建合集')
    finally:
        harness.stop()


def verify_backup_offline(harness: AccountHarness, evidence: list[str], root: Path, password: str) -> None:
    """下载实际检查后的快照，停服维护主账号并比较全部非账号业务行。"""
    code, _, payload = harness.client.request('/api/backup')
    check(evidence, code == 200 and payload.startswith(b'SQLite format 3\x00'), '当前schema快照通过实际服务检查并下载')
    target: Path = root / 'verified-albums.db'
    target.write_bytes(payload)
    with closing(sqlite3.connect(target)) as database:
        check(evidence, database.execute('PRAGMA user_version').fetchone()[0] == CURRENT_SCHEMA_VERSION and database.execute('SELECT count(*) FROM media_albums').fetchone()[0] >= 4 and database.execute('SELECT count(*) FROM media_album_items').fetchone()[0] >= 7 and database.execute('PRAGMA integrity_check').fetchone()[0] == 'ok', '快照包含两张合集表、全部成员关系与完整数据库')
    harness.stop()
    before = snapshot(harness.root / 'data/library.db')
    new_password: str = generate_password()
    result, _, _ = account_cli(harness.binary, ['account', 'reset-password', '--data-dir', str(harness.root / 'data'), '--password-stdin'], new_password.encode(), [password.encode(), new_password.encode()], root / 'offline-reset.log')
    after = snapshot(harness.root / 'data/library.db')
    check(evidence, result == 0 and before[:2] == after[:2] and all(before[2][table] == after[2][table] for table in before[2] if table not in ('users', 'sessions')), '当前schema离线改密保留全部非账号业务数据及合集关系')
    harness.start()
    request(harness.client, '/api/login', 'POST', {'username': 'albums-admin', 'password': new_password})
    check(evidence, len(request(harness.client, '/api/albums')['albums']) >= 4, '离线维护后新密码实际登录且合集仍可读取')


def main() -> int:
    """在仓库隔离根绑定单一产物，运行验收并始终回收自己的应用进程。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', required=True, type=Path, help='明确指定本轮Go主服务产物')
    parser.add_argument('--root', help='仓库.runtime/verify下尚不存在的证据目录')
    args = parser.parse_args()
    binary: Path = args.binary.resolve()
    if not binary.is_file():
        parser.error('主服务产物不存在')
    root: Path = new_run_root(args.root, 'media-albums')
    evidence: list[str] = []  # 仅持久化实际通过的固定中文说明。
    harness: AccountHarness = AccountHarness(binary, root / 'application', evidence)
    password: str = generate_password()
    passed: bool = False
    cleanup_failed: bool = False
    failure: str = ''
    try:
        harness.start()
        request(harness.client, '/api/setup', 'POST', {'username': 'albums-admin', 'password': password}, 201)
        data: dict[str, Any] = fixture(harness)
        verify_api(harness, evidence, data)
        verify_backup_offline(harness, evidence, root, password)
        verify_legacy(binary, root, evidence)
        passed = True
    except Exception as error:
        failure = type(error).__name__ + ':' + ','.join(str(frame.lineno) for frame in traceback.extract_tb(error.__traceback__))
        print('合集验收失败：' + failure, file=sys.stderr, flush=True)
    finally:
        try:
            harness.stop()
        except BaseException:
            cleanup_failed = True
        write_json(root / 'assertions.json', evidence)
        write_json(root / 'result.json', {'passed': passed and not cleanup_failed, 'assertions': len(evidence), 'artifact': file_identity(binary), 'cleanupFailed': cleanup_failed, 'failure': failure, 'targetNAS': False, 'limits': ['真实本机隔离HTTP、SQLite和媒体，不代表NAS/Linux部署验收', '自有进程树回收不等同于优雅停止证据']})
    print(('合集验证通过：' if passed and not cleanup_failed else '合集验证未完成：') + str(len(evidence)) + '项；证据：' + str(root), flush=True)
    return 0 if passed and not cleanup_failed else 1


if __name__ == '__main__':
    from project_env import run_cli

    raise SystemExit(run_cli(main))
