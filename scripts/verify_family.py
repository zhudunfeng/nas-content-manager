"""隔离真实HTTP与历史SQLite，验证家庭账号、按库授权和个人状态隔离。"""

from __future__ import annotations

import sys

if __name__ == '__main__':
    sys.dont_write_bytecode = True

import argparse
from contextlib import closing
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import secrets
import sqlite3
import time
from typing import Any
import urllib.request
import urllib.parse
import zipfile

from verify import Client, generate_password, make_png
from verify_account import AccountHarness, LEGACY_PASSWORDS
from verify_account_offline import run_cli, snapshot
from verify_baseline import Blocked, file_identity, new_run_root, write_json
from verify_schema import CURRENT_SCHEMA_VERSION, create_legacy_database


class FamilyChecks:
    """为自有实例维护有限客户端、固定中文断言与不含秘密的结果。"""

    def __init__(self, binary: Path, root: Path) -> None:
        """绑定唯一产物与新目录，不读取或连接任何用户业务实例。"""
        self.binary: Path = binary  # 已构建的单一被测后端。
        self.root: Path = root  # 严格位于.runtime/verify的新运行根。
        self.assertions: list[str] = []  # 只保存已成功执行的固定描述。
        self.harnesses: list[AccountHarness] = []  # 负责收尾的自有应用集合。
        self.stage: str = '初始化'  # 失败时仅报告固定阶段，不输出响应或凭据。
        self.secrets: list[bytes] = []  # 维护命令输出扫描所需的仅内存秘密。

    def check(self, condition: bool, label: str) -> None:
        """成功才计数，异常不带HTTP正文、密码或数据库行。"""
        if not condition:
            raise AssertionError(label)
        self.assertions.append(label)
        print('  ✓ ' + label, flush=True)

    def harness(self, name: str) -> AccountHarness:
        """每个场景创建独立目录与受自有进程保护的就绪探针。"""
        harness: AccountHarness = AccountHarness(self.binary, self.root / name, self.assertions)
        self.harnesses.append(harness)
        return harness

    def client(self, harness: AccountHarness) -> Client:
        """为同一隔离端点分配不共享Cookie的家庭成员客户端。"""
        client: Client = Client(harness.client.base)
        client.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), urllib.request.HTTPCookieProcessor(client.cookies))
        return client

    def request(self, client: Client, route: str, method: str = 'GET', body: dict[str, Any] | None = None, expected: int = 200, label: str = '实际请求符合接口状态', headers: dict[str, str] | None = None) -> dict[str, Any]:
        """发起真实同源JSON请求，失败保持固定说明而不泄露输入输出。"""
        code, _, payload = client.request(route, method, body, headers)
        self.check(code == expected, label)
        if payload:
            try:
                value: Any = json.loads(payload)
            except (ValueError, UnicodeError) as error:
                raise AssertionError('接口未返回有效JSON') from error
            self.check(isinstance(value, dict), '接口返回JSON对象')
            return value
        return {}

    def login(self, client: Client, username: str, password: str, role: str = 'viewer') -> None:
        """使用内存凭据建立实际会话并确认公开身份不含敏感字段。"""
        value = self.request(client, '/api/login', 'POST', {'username': username, 'password': password}, label='家庭账号实际登录成功')
        self.check(value.get('user', {}).get('role') == role, '登录响应返回真实角色')
        self.check(set(value.get('user', {})) == {'id', 'username', 'role'}, '登录身份只公开编号名称与角色')
        self.secrets.append(password.encode())
        self.secrets.extend(cookie.value.encode() for cookie in client.cookies)

    def raw_create(self, client: Client, body: bytes) -> int:
        """发送未经字典修正的畸形JSON，验证重复键与类型边界。"""
        request = urllib.request.Request(client.base + '/api/users', data=body, method='POST', headers={'Origin': client.base, 'Content-Type': 'application/json'})
        try:
            response = client.opener.open(request, timeout=10)
        except urllib.error.HTTPError as error:
            response = error
        with response:
            response.read(65537)
            return int(response.code)

    def managed(self, admin: Client, username: str) -> dict[str, Any]:
        """重新读取管理员用户真源，避免使用已经被修改的修订。"""
        users = self.request(admin, '/api/users')['users']
        found = [user for user in users if user['username'] == username]
        self.check(len(found) == 1, '管理员能精确读取目标家庭账号')
        user: dict[str, Any] = found[0]
        self.check(set(user) == {'id', 'username', 'role', 'disabled', 'libraryIds', 'revision'}, '家庭账号管理DTO不包含密码或会话秘密')
        return user

    def update(self, admin: Client, user: dict[str, Any], **changes: Any) -> dict[str, Any]:
        """完整提交带修订的账号状态，不自动重试冲突写入。"""
        body: dict[str, Any] = {key: user[key] for key in ('username', 'role', 'disabled', 'libraryIds', 'revision')}
        body.update(changes)
        return self.request(admin, '/api/users/' + str(user['id']), 'PATCH', body, label='管理员完整更新账号成功')['user']

    def create(self, admin: Client, username: str, password: str, libraries: list[int], role: str = 'viewer') -> dict[str, Any]:
        """由管理员显式创建指定角色与授权范围的新家庭账号。"""
        value = self.request(admin, '/api/users', 'POST', {'username': username, 'password': password, 'role': role, 'libraryIds': libraries}, 201, '管理员创建家庭账号成功')['user']
        self.check(value['role'] == role and value['libraryIds'] == libraries and value['disabled'] is False, '新账号只取得明确配置的角色和库授权')
        self.secrets.append(password.encode())
        return value

    def legacy(self, harness: AccountHarness) -> str:
        """构建真正schema6和旧Cookie/状态，不能通过修改新库版本冒充迁移。"""
        source: Path = harness.root / 'data/library.db'
        create_legacy_database(source, 6)
        media: Path = harness.root / 'media/shared'
        media.mkdir()
        (media / 'shared.txt').write_text('共享故事第一段。\n共享故事第二段。\n共享故事第三段。', encoding='utf-8')
        token: str = secrets.token_hex(32)
        expiry: str = (datetime.now(timezone.utc) + timedelta(days=2)).isoformat(timespec='seconds').replace('+00:00', 'Z')
        with closing(harness.database()) as database:
            database.execute('PRAGMA foreign_keys=ON')
            database.execute('INSERT INTO users(id,username,password_hash,auth_revision) VALUES(1,?,?,5)', ('family-primary', LEGACY_PASSWORDS[0][2]))
            database.execute('INSERT INTO sessions(token_hash,user_id,expires_at,session_id,auth_revision) VALUES(?,1,?,?,5)', (hashlib.sha256(token.encode()).hexdigest(), expiry, secrets.token_hex(16)))
            database.execute("INSERT INTO libraries(id,name,type,path) VALUES(1,'共享书库','novel',?)", (str(media),))
            database.execute("INSERT INTO items(id,library_id,title,type,relative_path,size,mime,added_at,updated_at,mod_time,enrich_state) VALUES(1,1,'共享故事','novel','shared.txt',?,'text/plain',?,?,?,'done')", ((media / 'shared.txt').stat().st_size, '2026-11-29T00:00:00Z', '2026-11-29T00:00:00Z', (media / 'shared.txt').stat().st_mtime_ns))
            database.execute("INSERT INTO user_items(user_id,item_id,favorite,tags) VALUES(1,1,1,'[\"原管理员标签\"]')")
            database.execute("INSERT INTO progress(user_id,item_id,position,total,locator,updated_at) VALUES(1,1,2,3,'legacy-location','2026-11-29T00:00:00Z')")
            database.commit()
            self.check(database.execute('PRAGMA user_version').fetchone() == (6,) and {row[1] for row in database.execute('PRAGMA table_info(users)')} == {'id', 'username', 'password_hash', 'auth_revision'}, '迁移夹具是冻结schema6且确有历史状态和子表外键')
        self.secrets.extend((token.encode(), LEGACY_PASSWORDS[0][1].encode(), LEGACY_PASSWORDS[0][2].encode()))
        return token

    def library(self, harness: AccountHarness, name: str, kind: str, filename: str) -> tuple[int, dict[str, Any]]:
        """通过真实建库和扫描登记媒体，等待有限后台任务结束。"""
        directory: Path = harness.root / 'media' / name
        directory.mkdir()
        target: Path = directory / filename
        if kind == 'image':
            make_png(target, 2, 40, 40)
        elif kind == 'comic':
            page: Path = directory.parent / 'page.png'
            make_png(page, 4, 40, 40)
            with zipfile.ZipFile(target, 'w') as book:
                book.write(page, '1.png')
        elif kind == 'video':
            target.write_bytes(bytes(range(256)))
        else:
            target.write_text('只有授权成员可以阅读的隔离文本。\n第二段内容。', encoding='utf-8')
        library = self.request(harness.client, '/api/libraries', 'POST', {'name': name, 'type': kind, 'path': str(directory)}, 201, '管理员通过实际接口创建媒体库')['library']
        deadline: float = time.monotonic() + 20
        while time.monotonic() < deadline:
            code, _, raw = harness.client.request('/api/jobs')
            if code == 200 and not any(job['status'] in ('running', 'queued') for job in json.loads(raw)['jobs']):
                break
            time.sleep(0.05)
        else:
            raise AssertionError('隔离媒体扫描未在预算内完成')
        items = self.request(harness.client, '/api/items?libraryId=' + str(library['id']))['items']
        self.check(len(items) == 1, '真实扫描发现唯一隔离样本')
        return int(library['id']), items[0]

    def verify(self) -> None:
        """依次验证历史迁移、授权、状态隔离、撤销、重启和离线找回。"""
        self.stage = '首次设置'
        fresh = self.harness('fresh')
        fresh.start()
        password: str = generate_password()
        value = self.request(fresh.client, '/api/setup', 'POST', {'username': 'fresh-primary', 'password': password}, 201, '新安装首次设置仍创建主管理员')
        self.check(value['user']['id'] == 1 and value['user']['role'] == 'admin', '首次设置身份是编号一管理员')
        fresh.stop()

        self.stage = '真实历史迁移'
        harness = self.harness('legacy-and-family')
        old_token: str = self.legacy(harness)
        harness.start()
        code, _, raw = harness.client.request('/api/status', headers={'Cookie': 'nas_session=' + old_token})
        self.check(code == 200 and json.loads(raw)['user']['role'] == 'admin', '真实schema6升级当前头后旧Cookie继续属于原管理员')
        self.login(harness.client, 'family-primary', LEGACY_PASSWORDS[0][1], 'admin')
        item = self.request(harness.client, '/api/items/1')['item']
        self.check(item['favorite'] and item['tags'] == ['原管理员标签'] and item['progress']['position'] == 2, '迁移保留管理员原收藏标签进度且不改项目编号')
        with closing(harness.database()) as database:
            self.check(database.execute('PRAGMA user_version').fetchone() == (CURRENT_SCHEMA_VERSION,) and database.execute('PRAGMA integrity_check').fetchone() == ('ok',) and database.execute('PRAGMA foreign_key_check').fetchone() is None, '真实迁移达到schema12且外键和完整性一致')
            self.check(database.execute('SELECT password_hash,auth_revision,role,disabled FROM users WHERE id=1').fetchone() == (LEGACY_PASSWORDS[0][2], 5, 'admin', 0), '迁移不重置旧密码和凭据修订')
        image_id, image = self.library(harness, '图片家庭库', 'image', 'family.png')
        comic_id, comic = self.library(harness, '漫画家庭库', 'comic', 'family.cbz')
        secret_id, hidden = self.library(harness, '私有未授权库', 'novel', 'private-sentinel.txt')
        video_id, video = self.library(harness, '视频家庭库', 'video', 'protocol-only.mp4')
        shared_libraries: list[int] = sorted([1, image_id, video_id])
        member_password: str = generate_password()
        second_password: str = generate_password()
        alpha = self.create(harness.client, 'family-alpha', member_password, shared_libraries)
        beta = self.create(harness.client, 'family-beta', second_password, [1, comic_id])
        empty = self.create(harness.client, 'family-empty', generate_password(), [])
        other_admin_password: str = generate_password()
        other_admin = self.create(harness.client, 'family-admin-two', other_admin_password, [], 'admin')
        viewer: Client = self.client(harness)
        second: Client = self.client(harness)
        nobody: Client = self.client(harness)
        manager: Client = self.client(harness)
        self.login(viewer, 'family-alpha', member_password)
        self.login(second, 'family-beta', second_password)
        self.login(manager, 'family-admin-two', other_admin_password, 'admin')
        self.check(self.request(manager, '/api/items')['total'] == 5, '其他管理员无需逐库授权即可访问全部媒体')
        empty_password: str = generate_password()
        empty = self.request(harness.client, '/api/users/' + str(empty['id']) + '/password', 'POST', {'newPassword': empty_password, 'revision': empty['revision']}, label='管理员可单独重置成员密码')['user']
        self.login(nobody, 'family-empty', empty_password)

        self.stage = '库授权与只读边界'
        libraries = self.request(viewer, '/api/libraries')['libraries']
        self.check([value['id'] for value in libraries] == shared_libraries and all(value['path'] == '' for value in libraries), '成员只看到授权库且不接收宿主目录路径')
        self.check(self.request(nobody, '/api/libraries')['libraries'] == [] and self.request(nobody, '/api/items')['total'] == 0 and self.request(nobody, '/api/stats')['total'] == 0, '无授权成员库列表内容列表和统计全部为空')
        self.check(self.request(viewer, '/api/items')['total'] == 3 and self.request(second, '/api/items')['total'] == 2, '不同成员分页总量只统计各自授权内容')
        self.check(self.request(viewer, '/api/stats')['total'] == 3 and self.request(viewer, '/api/stats')['comic'] == 0, '成员分类统计不会泄露未授权类型数量')
        self.check(self.request(viewer, '/api/items?libraryId=' + str(secret_id))['total'] == 0 and self.request(viewer, '/api/items?q=private-sentinel')['total'] == 0, '指定库筛选和全文路径搜索不能发现未授权项目')
        for endpoint in ('', '/file', '/cover', '/text', '/comic', '/pages/0'):
            self.request(viewer, '/api/items/' + str(hidden['id']) + endpoint, expected=404, label='未授权内容及衍生资源直链统一不可见')
        for endpoint in ('/file', '/cover'):
            code, headers, body = viewer.request('/api/items/' + str(hidden['id']) + endpoint, 'HEAD')
            self.check(code == 404 and not body, '未授权媒体HEAD不返回媒体内容或长度')
        self.request(viewer, '/api/items/' + str(comic['id']) + '/comic', expected=404, label='真实未授权漫画目录无法读取')
        self.request(viewer, '/api/items/' + str(comic['id']) + '/pages/0', expected=404, label='真实未授权漫画页无法读取')
        self.check(harness.client.request('/api/items/' + str(comic['id']) + '/pages/0')[0] == 200, '管理员仍可读取未向成员授权的真实漫画页')
        code, image_headers, _ = viewer.request('/api/items/' + str(image['id']) + '/file')
        self.check(code == 200 and image_headers.get('Cache-Control') == 'private, no-store', '成员可读取授权原图且浏览器不复用跨账号缓存')
        for suffix in ('/cover',):
            code, cache_headers, _ = viewer.request('/api/items/' + str(image['id']) + suffix)
            self.check(code == 200 and cache_headers.get('Cache-Control') == 'private, no-store', '封面缓存受账号撤销约束')
        code, cache_headers, _ = harness.client.request('/api/items/' + str(comic['id']) + '/pages/0')
        self.check(code == 200 and cache_headers.get('Cache-Control') == 'private, no-store', '漫画页面禁止跨账号缓存复用')
        code, headers, body = viewer.request('/api/items/' + str(video['id']) + '/file', headers={'Range': 'bytes=100-115'})
        self.check(code == 206 and body == bytes(range(100, 116)) and headers.get('Content-Range') == 'bytes 100-115/256', '授权视频保持精确Range协议，样本不声称可解码')
        for route, method in (('/api/jobs', 'GET'), ('/api/browse', 'GET'), ('/api/settings', 'GET'), ('/api/backup', 'GET'), ('/api/users', 'GET'), ('/api/libraries', 'POST'), ('/api/libraries/1', 'DELETE'), ('/api/libraries/1/scan', 'POST'), ('/api/jobs/1/cancel', 'POST'), ('/api/jobs/1/retry', 'POST'), ('/api/downloads/status', 'GET'), ('/api/downloads', 'POST'), ('/api/torrent-search/status', 'GET'), ('/api/torrent-search', 'POST'), ('/api/collection/capabilities', 'GET'), ('/api/collection/sources', 'POST'), ('/api/engines', 'GET'), ('/api/engines/probe', 'POST'), ('/api/users/1', 'PATCH'), ('/api/users/1/password', 'POST')):
            self.request(viewer, route, method, None if method == 'GET' else {}, 403, '只读成员不能调用全局管理接口')
        for route, method, body in (('/favorite', 'POST', {'favorite': True}), ('/tags', 'PUT', {'tags': ['blocked']}), ('/progress', 'PUT', {'position': 1, 'total': 2, 'locator': ''})):
            self.request(viewer, '/api/items/' + str(hidden['id']) + route, method, body, 404, '未授权个人状态写入被拒绝')

        self.stage = '个人状态隔离'
        for client in (viewer, second):
            initial_item = self.request(client, '/api/items/1')['item']
            self.check(initial_item['favorite'] is False and initial_item['tags'] == [] and initial_item['progress'] is None, '新家庭成员初始收藏标签进度为空且不继承管理员状态')
        for client, tag, position in ((viewer, '甲个人标签', 1), (second, '乙个人标签', 2)):
            self.request(client, '/api/items/1/favorite', 'POST', {'favorite': client is viewer})
            self.request(client, '/api/items/1/tags', 'PUT', {'tags': [tag]})
            self.request(client, '/api/items/1/progress', 'PUT', {'position': position, 'total': 3, 'locator': tag})
        first_item = self.request(viewer, '/api/items/1')['item']
        second_item = self.request(second, '/api/items/1')['item']
        admin_item = self.request(harness.client, '/api/items/1')['item']
        self.check(first_item['favorite'] is True and first_item['tags'] == ['甲个人标签'] and first_item['progress']['position'] == 1, '成员甲收藏标签进度独立保存')
        self.check(second_item['favorite'] is False and second_item['tags'] == ['乙个人标签'] and second_item['progress']['position'] == 2, '成员乙状态不受甲覆盖')
        self.check(admin_item['tags'] == ['原管理员标签'] and admin_item['progress']['locator'] == 'legacy-location', '新成员状态未复制或覆盖原管理员状态')
        self.check(self.request(viewer, '/api/items?favorite=true')['total'] == 1 and self.request(second, '/api/items?favorite=true')['total'] == 0, '收藏筛选按账号隔离')
        self.check(self.request(viewer, '/api/items?q=' + urllib.parse.quote('乙个人标签'))['total'] == 0, '标签搜索不会跨账号命中')

        self.stage = '跨账号旧页面绑定'
        old_binding: dict[str, str] = {'X-Qiku-User-ID': str(alpha['id'])}
        current_binding: dict[str, str] = {'X-Qiku-User-ID': str(beta['id'])}
        self.request(second, '/api/items/1', expected=401, label='旧页面甲身份头不能读取乙Cookie个人内容', headers=old_binding)
        for route, method, body in (('/favorite', 'POST', {'favorite': True}), ('/tags', 'PUT', {'tags': ['旧页面误写']}), ('/progress', 'PUT', {'position': 0, 'total': 3, 'locator': '旧页面误写'})):
            self.request(second, '/api/items/1' + route, method, body, 401, '旧页面甲身份头与乙Cookie冲突时个人状态写入被拒绝', headers=old_binding)
        bound_item = self.request(second, '/api/items/1', headers=current_binding)['item']
        self.check(bound_item['favorite'] is False and bound_item['tags'] == ['乙个人标签'] and bound_item['progress']['position'] == 2 and bound_item['progress']['locator'] == '乙个人标签', '被拒的跨账号旧页面写入没有改变乙成员个人状态')
        self.request(second, '/api/items/1/tags', 'PUT', {'tags': ['乙个人标签']}, label='真实Cookie与绑定身份一致时个人状态仍可正常保存', headers=current_binding)
        code, api_headers, _ = second.request('/api/items/1', headers=current_binding)
        self.check(code == 200 and api_headers.get('Cache-Control') == 'no-store', '账号绑定成功的个人API保留禁止缓存响应头')

        self.stage = '账号管理输入与撤销'
        good: dict[str, Any] = {'username': 'invalid-user', 'password': generate_password(), 'role': 'viewer', 'libraryIds': []}
        for changes in ({'role': 'root'}, {'libraryIds': [999999]}, {'libraryIds': [1, 1]}, {'password': 'weak'}, {'libraryIds': None}, {'disabled': False}):
            self.request(harness.client, '/api/users', 'POST', dict(good, **changes), 400, '管理员输入错误不会创建隐式高权限账号')
        for body in (b'null', b'[]', b'{}', b'{"username":"duplicate","username":"duplicate2","password":"Aa1!abcdef","role":"viewer","libraryIds":[]}', b'{"Username":"wrong-case","password":"Aa1!abcdef","role":"viewer","libraryIds":[]}', b'{"username":"missing-password","role":"viewer","libraryIds":[]}', b'{"username":"typed-user","password":"Aa1!abcdef","role":"viewer","libraryIds":[true]}'):
            self.check(self.raw_create(harness.client, body) == 400, '账号创建严格拒绝重复缺失别名与错误类型JSON')
        self.request(harness.client, '/api/users', 'POST', dict(good, username='family-alpha'), 409, '重复用户名被拒绝')
        primary = self.managed(harness.client, 'family-primary')
        for changes in ({'disabled': True}, {'role': 'viewer'}):
            body = {key: primary[key] for key in ('username', 'role', 'disabled', 'libraryIds', 'revision')}
            self.request(harness.client, '/api/users/1', 'PATCH', dict(body, **changes), 409, '主管理员不能被停用或降级')
        stale: dict[str, Any] = dict(alpha)
        alpha = self.update(harness.client, alpha, libraryIds=[1])
        self.check(viewer.request('/api/items/1')[0] == 401, '修改授权立即撤销目标成员旧会话')
        body = {key: stale[key] for key in ('username', 'role', 'disabled', 'libraryIds', 'revision')}
        self.request(harness.client, '/api/users/' + str(alpha['id']), 'PATCH', body, 409, '陈旧账号修订无法覆盖较新权限')
        self.login(viewer, 'family-alpha', member_password)
        self.request(viewer, '/api/items/' + str(image['id']), expected=404, label='重新登录后被撤销库仍不可访问')
        alpha = self.update(harness.client, alpha, disabled=True)
        self.check(viewer.request('/api/items/1')[0] == 401 and viewer.request('/api/login', 'POST', {'username': 'family-alpha', 'password': member_password})[0] == 401, '停用成员使旧Cookie与正确密码均不能继续使用')
        alpha = self.update(harness.client, alpha, disabled=False)
        self.login(viewer, 'family-alpha', member_password)
        reset: str = generate_password()
        alpha = self.request(harness.client, '/api/users/' + str(alpha['id']) + '/password', 'POST', {'newPassword': reset, 'revision': alpha['revision']}, label='管理员重置家庭成员密码成功')['user']
        self.check(viewer.request('/api/items/1')[0] == 401 and viewer.request('/api/login', 'POST', {'username': 'family-alpha', 'password': member_password})[0] == 401, '重置密码撤销旧会话并拒绝旧密码')
        self.login(viewer, 'family-alpha', reset)
        alpha = self.update(harness.client, alpha, role='admin')
        self.login(viewer, 'family-alpha', reset, 'admin')
        self.check(self.request(viewer, '/api/items')['total'] == 5, '成员提升为管理员后全库授权明确生效')
        alpha = self.update(harness.client, alpha, role='viewer', libraryIds=[1])
        self.login(viewer, 'family-alpha', reset)
        self.request(viewer, '/api/users', expected=403, label='管理员降级后不能继续调用管理接口')

        self.stage = '本人账号与持久化'
        sessions = self.request(second, '/api/account/sessions')
        self.check(sessions['currentSession']['current'] is True, '只读成员可查看本人会话')
        extra_second: Client = self.client(harness)
        self.login(extra_second, 'family-beta', second_password)
        with closing(harness.database()) as database:
            before_account = database.execute('SELECT password_hash,auth_revision FROM users WHERE id=?', (beta['id'],)).fetchone()
        for route, method, body in (('/api/account/sessions', 'GET', None), ('/api/account/password', 'POST', {'currentPassword': second_password, 'newPassword': generate_password()}), ('/api/account/sessions/revoke-others', 'POST', {'currentPassword': second_password}), ('/api/account/sessions/' + sessions['currentSession']['id'], 'DELETE', None)):
            self.request(second, route, method, body, 401, '旧页面身份冲突不能读取或变更新Cookie的本人账号与会话', headers=old_binding)
        with closing(harness.database()) as database:
            self.check(database.execute('SELECT password_hash,auth_revision FROM users WHERE id=?', (beta['id'],)).fetchone() == before_account, '被拒的旧页面本人改密没有改变乙账号密码或凭据修订')
        code, account_headers, _ = second.request('/api/account/sessions', headers=current_binding)
        self.check(code == 200 and account_headers.get('Cache-Control') == 'no-store' and extra_second.request('/api/items/1')[0] == 200, '绑定拒绝不清除真实账号Cookie或其他会话且本人API禁止缓存')
        manager_sessions = self.request(manager, '/api/account/sessions')
        foreign_session: str = manager_sessions['currentSession']['id']
        self.request(second, '/api/account/sessions/' + foreign_session, 'DELETE', label='成员撤销外部账号会话采用幂等空操作')
        self.check(manager.request('/api/users')[0] == 200, '外部账号会话在越权撤销后仍有效')
        replacement: str = generate_password()
        self.request(second, '/api/account/password', 'POST', {'currentPassword': second_password, 'newPassword': replacement}, label='成员可以修改本人密码')
        self.check(second.request('/api/items/1')[0] == 401 and manager.request('/api/users')[0] == 200, '本人改密只撤销本人会话')
        self.login(second, 'family-beta', replacement)
        harness.stop()
        harness.start()
        for client in (viewer, second, manager):
            client.base = harness.client.base
        self.check(self.request(viewer, '/api/items/1')['item']['tags'] == ['甲个人标签'] and self.request(second, '/api/items/1')['item']['tags'] == ['乙个人标签'], '应用重启保留成员会话授权和各自状态')
        self.login(harness.client, 'family-primary', LEGACY_PASSWORDS[0][1], 'admin')
        code, _, backup = harness.client.request('/api/backup')
        self.check(code == 200 and backup.startswith(b'SQLite format 3\x00'), '主管理员仍可下载通过验证的一致快照')
        backup_path: Path = self.root / 'family-snapshot.db'
        backup_path.write_bytes(backup)
        with closing(sqlite3.connect(backup_path.as_uri() + '?mode=ro&immutable=1', uri=True)) as database:
            self.check(database.execute('PRAGMA user_version').fetchone() == (CURRENT_SCHEMA_VERSION,) and database.execute('SELECT count(*) FROM library_grants').fetchone()[0] > 0 and database.execute('PRAGMA foreign_key_check').fetchone() is None, '快照保留schema12家庭账号授权与完整外键')
        harness.stop()
        before = snapshot(harness.root / 'data/library.db')
        new_primary: str = generate_password()
        self.secrets.append(new_primary.encode())
        code, _, _ = run_cli(self.binary, ['account', 'reset-password', '--data-dir', str(harness.root / 'data'), '--password-stdin'], new_primary.encode(), self.secrets, self.root / 'offline-reset.log')
        after = snapshot(harness.root / 'data/library.db')
        before_members = [row for row in before[2]['users'] if row[0] != 1]
        after_members = [row for row in after[2]['users'] if row[0] != 1]
        before_sessions = [row for row in before[2]['sessions'] if row[1] != 1]
        after_sessions = [row for row in after[2]['sessions'] if row[1] != 1]
        self.check(code == 0 and before_members == after_members and before_sessions == after_sessions and all(before[2][table] == after[2][table] for table in before[2] if table not in ('users', 'sessions')), 'schema12多用户离线找回仅变更主管理员并保留其他成员会话与状态')
        harness.start()
        viewer.base = manager.base = harness.client.base
        self.check(viewer.request('/api/items/1')[0] == 200 and manager.request('/api/users')[0] == 200, '离线主管理员重置后其他成员和管理员原Cookie继续有效')
        self.login(harness.client, 'family-primary', new_primary, 'admin')


def main() -> None:
    """要求显式后端产物和新证据根，所有失败仍写真实完成情况。"""
    parser = argparse.ArgumentParser(description='隔离验证家庭共享后端与schema6兼容')
    parser.add_argument('--binary', required=True, help='本次明确构建的主服务产物')
    parser.add_argument('--root', help='仓库.runtime/verify下尚不存在的证据目录')
    args = parser.parse_args()
    binary: Path = Path(args.binary).resolve()
    if not binary.is_file():
        raise Blocked('缺少明确构建的主服务产物')
    root: Path = new_run_root(args.root, 'family')
    checks = FamilyChecks(binary, root)
    passed: bool = False
    cleanup: list[str] = []
    try:
        checks.verify()
        passed = True
    finally:
        for harness in reversed(checks.harnesses):
            try:
                harness.stop()
            except Exception:
                cleanup.append('隔离应用进程收尾失败')
        write_json(root / 'assertions.json', checks.assertions)
        write_json(root / 'result.json', {'passed': passed and not cleanup, 'assertions': len(checks.assertions), 'stage': checks.stage, 'artifact': file_identity(binary), 'schemaVersion': CURRENT_SCHEMA_VERSION, 'coverage': ['real-http', 'true-schema6-migration', 'library-authorization', 'read-only-role', 'personal-state-isolation', 'old-tab-account-binding', 'self-account-binding', 'private-resource-no-store', 'session-revocation', 'restart', 'snapshot', 'multiuser-offline-primary-reset'], 'applicationStarts': sum(harness.starts for harness in checks.harnesses), 'cleanupFailures': cleanup, 'targetNAS': False, 'limits': ['Windows本机隔离应用证据，不代表真实NAS/Linux验收', '视频仅验证字节Range协议，不代表解码或吞吐', 'AccountHarness使用自有进程回收，不作为正常优雅停服或原始日志秘密扫描证据']})
        if cleanup:
            raise AssertionError('家庭共享验证收尾失败')
    print('家庭共享集成验证通过：' + str(len(checks.assertions)) + ' 项断言', flush=True)


if __name__ == '__main__':
    from project_env import run_cli as run_project_cli

    raise SystemExit(run_project_cli(main))
