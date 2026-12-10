"""使用真实隔离应用验证目标偏好、待处理、订阅门禁和外部成品自动入库。"""

from __future__ import annotations

import sys

if __name__ == '__main__':
    sys.dont_write_bytecode = True

import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
import time
from typing import Any, Callable
from urllib.parse import urlencode
import uuid

from verify import Client, generate_password, make_png
from verify_account import AccountHarness, LEGACY_PASSWORDS
from verify_account_offline import run_cli, snapshot
from verify_baseline import OwnedProcess, clean_environment, file_identity, new_run_root, reserve_port, wait_ready, write_json
from verify_collection import Feed
from verify_downloads import FakeQB, Fixture
from verify_schema import CURRENT_SCHEMA_VERSION, create_legacy_database


AUTOMATION_TABLES: tuple[str, ...] = ('acquisition_target_preferences', 'attention_items', 'collection_import_mappings', 'collection_import_observations')  # 四个新增持久域。
EPISODE: str = r'(?i)S(?P<season>[0-9]{1,3})E(?P<episode>[0-9]{1,4})(?:[^0-9]|$)'  # 与产品单集模板一致。
SELECTION: str = r'(?i)[.](mkv|mp4|webm)$'  # 实际清单仍须唯一媒体和季集一致。


class AutomationHarness(AccountHarness):
    """复用进程所有权和随机就绪挑战，不使用用户目录或外部服务。"""

    def __init__(self, binary: Path, root: Path, assertions: list[str]) -> None:
        """准备可控RSS、假qB和两个独立授权根。"""
        super().__init__(binary, root, assertions)
        self.other: Path = root / 'other-media'  # 用于验证根编号重排不能沿用授权。
        self.other.mkdir()

        (root / 'downloads/staging').mkdir(parents=True)
        (root / 'downloads/complete').mkdir()
        self.roots: list[Path] = [root / 'media', self.other, root / 'downloads/complete']  # 每次启动显式指定顺序。
        self.engine: FakeQB = FakeQB(root / 'downloads')  # 仅测试协议，不声明真实qB成功。
        self.feed: Feed = Feed()  # 仅回环RSS来源。
        self.password_file: Path = root / 'qb-password'  # 不在DTO或结果输出的假引擎密码。
        self.password_file.write_text(self.engine.password, encoding='utf-8')
        if os.name != 'nt':
            self.password_file.chmod(0o600)

    def start(self) -> None:
        """以同一数据库和新回环端口重启，外部进程继承项目缓存环境。"""
        if self.owned is not None:
            raise RuntimeError('请先停止隔离实例')
        listener = reserve_port(0)
        port = int(listener.getsockname()[1])
        self.client.base = 'http://127.0.0.1:' + str(port)
        environment = clean_environment()
        environment.update({
            'NAS_ADDR': '127.0.0.1:' + str(port),  # 当前专用回环端口。
            'NAS_DATA_DIR': str(self.root / 'data'),  # 当前隔离数据库。
            'NAS_MEDIA_ROOTS': os.pathsep.join(map(str, self.roots)),  # 仅测试授权根。
            'NAS_WEB_DIR': str(self.root / 'web'),  # 唯一静态就绪挑战。
            'NAS_SCAN_INTERVAL_MINUTES': '60',  # 由场景控制扫描，不依赖周期偶然成功。
            'NAS_MIN_FREE_MB': '0',  # 小型本机夹具无需额外磁盘预留。
            'NAS_COOKIE_SECURE': 'false',  # 仅回环HTTP使用普通Cookie。
            'NAS_DOWNLOAD_ENABLED': 'true',  # 启用实际下载协调器对接可控协议夹具。
            'NAS_DOWNLOAD_ROOT': str(self.root / 'downloads'),  # 当前唯一成品与暂存根。
            'NAS_DOWNLOAD_ENGINE_ROOT': self.engine.engine_root,  # 假qB只映射该虚拟根。
            'NAS_DOWNLOAD_QB_URL': self.engine.base,  # 本机私有WebAPI。
            'NAS_DOWNLOAD_QB_USERNAME': 'verify',  # 公开固定测试用户名。
            'NAS_DOWNLOAD_QB_PASSWORD_FILE': str(self.password_file),  # 只写测试凭据。
            'NAS_DOWNLOAD_MIN_FREE_GB': '0',  # 小型协议样本不要求生产GiB预留。
            'NAS_TORRENT_SEARCH_MODE': 'disabled',  # 不访问任何真实索引站。
        })
        self.starts += 1
        try:
            listener.close()
            self.owned = OwnedProcess([str(self.binary)], environment, self.root / 'logs' / ('application-' + str(self.starts) + '.log'))
            wait_ready(self.owned, self.client.base, self.marker, self.challenge, 20)
        finally:
            listener.close()

    def wait(self, get: Callable[[], Any], predicate: Callable[[Any], bool], label: str, timeout: float = 50) -> Any:
        """有界等待实际持久事实，失败只输出固定业务标签。"""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            value = get()
            if predicate(value):
                return value
            time.sleep(.2)
        raise AssertionError('状态未收敛：' + label)

    def source(self, kind: str, name: str, path: str = '', **values: Any) -> dict[str, Any]:
        """通过正式来源API创建完整配置。"""
        body: dict[str, Any] = {'kind': kind, 'name': name, 'enabled': True, 'rootId': 'media-0', 'path': path, 'allowPrivate': False, 'refreshMinutes': 60, 'outputProfile': 'video', 'externalUrl': ''}  # 所有字段均为本次明确授权。
        body.update(values)
        return self.client.json('/api/collection/sources', 'POST', body)['source']

    def mappings(self) -> list[dict[str, Any]]:
        """读取服务器持久映射快照。"""
        return self.client.json('/api/automation/import-mappings')['mappings']

    def mapping(self, mapping_id: str) -> dict[str, Any]:
        """定位当前修订，后台首次库绑定可能推进版本。"""
        return next(item for item in self.mappings() if item['id'] == mapping_id)

    def tasks(self) -> list[dict[str, Any]]:
        """读取本次不超过100项的实际收集任务。"""
        return self.client.json('/api/collection/tasks?pageSize=100')['tasks']

    def mapping_input(self, mapping: dict[str, Any], **values: Any) -> dict[str, Any]:
        """只保留正式可写字段，禁止把观察结果回写成配置。"""
        body = {key: mapping[key] for key in ('sourceId', 'rootId', 'path', 'contentType', 'createLibrary', 'libraryId', 'enabled', 'stableSeconds', 'includeExisting', 'revision')}
        body.update(values)
        return body

    def add_mapping(self, source: dict[str, Any], path: str, kind: str = 'novel', include: bool = True) -> dict[str, Any]:
        """显式授权完成目录和首次建库，稳定窗口固定为测试最小5秒。"""
        body = {'sourceId': source['id'], 'rootId': 'media-0', 'path': path, 'contentType': kind, 'createLibrary': True, 'libraryId': 0, 'enabled': True, 'stableSeconds': 5, 'includeExisting': include, 'revision': 0}
        return self.client.json('/api/automation/import-mappings', 'POST', body)['mapping']

    def close(self) -> None:
        """回收所有自有进程和回环线程，保留证据。"""
        self.stop()
        self.feed.close()
        self.engine.close()


def create_true_seven(harness: AutomationHarness) -> None:
    """从真实v1–6和冻结family迁移构造schema7，不降低最新库的版本号冒充。"""
    database_path = harness.root / 'data/library.db'
    create_legacy_database(database_path, 6)
    source = (Path(__file__).resolve().parent.parent / 'internal/app/family_schema.go').read_text(encoding='utf-8')
    migration = re.findall(r'^const schemaV7 = `([^`]*)`', source, re.MULTILINE)
    if len(migration) != 1:
        raise AssertionError('真实family迁移常量不唯一')
    with closing(harness.database()) as database:
        database.execute('INSERT INTO users(id,username,password_hash) VALUES(1,?,?)', ('automation-admin', LEGACY_PASSWORDS[0][2]))
        database.commit()
        database.execute('PRAGMA foreign_keys=OFF')
        database.executescript(migration[0])
        database.execute('PRAGMA user_version=7')
        database.commit()
        harness.check(database.execute('PRAGMA user_version').fetchone() == (7,) and database.execute("SELECT count(*) FROM sqlite_schema WHERE name IN (?,?,?,?)", AUTOMATION_TABLES).fetchone() == (0,), '迁移：真实schema7没有混入自动化表')


def verify_targets(harness: AutomationHarness) -> None:
    """验证实际接受偏好、子目录路径、幂等重放及目标失效。"""
    client = harness.client
    media = harness.root / 'media'
    (media / 'manual/child').mkdir(parents=True)
    (media / 'manual/child/手工小说.txt').write_text('第一章\n手工预览与自动建议。\n' * 10, encoding='utf-8')
    source = harness.source('local', '偏好来源', 'manual')
    preview = client.json('/api/collection/previews', 'POST', {'sourceId': source['id'], 'path': 'child', 'mode': 'register'})['preview']
    request = {'requestId': str(uuid.uuid4()), 'previewId': preview['id'], 'contentType': 'novel', 'createLibrary': True, 'libraryId': 0}
    task = client.json('/api/collection/tasks', 'POST', request)['task']
    task = harness.wait(lambda: client.json('/api/collection/tasks/' + task['id'])['task'], lambda value: value['importState'] == 'imported', '手工只读入库')
    query = urlencode({'sourceId': source['id'], 'mode': 'register', 'contentType': 'novel', 'previewId': preview['id']})
    preference = client.json('/api/automation/target-preferences?' + query)['preference']
    harness.check(preference['valid'] and preference['libraryId'] == task['libraryId'] and not preference['createLibrary'], '偏好：新接受任务持久记住实际库，子目录预览不会被根签名误判失效')
    saved = client.json('/api/automation/target-preferences', 'PUT', {**preference_input(preference), 'previewId': preview['id']})['preference']
    replay = client.json('/api/collection/tasks', 'POST', request)['task']
    latest = client.json('/api/automation/target-preferences?' + query)['preference']
    harness.check(replay['id'] == task['id'] and latest['revision'] == saved['revision'], '偏好：原请求重放返回原任务，不覆盖更新后的默认修订')
    harness.check(client.request('/api/automation/target-preferences', 'PUT', {**preference_input(preference), 'previewId': preview['id']})[0] == 409, '偏好：过期修订不能覆盖新选择')
    incompatible = client.json('/api/libraries', 'POST', {'name': '不兼容图片库', 'type': 'image', 'path': str(media / 'manual/child')})['library']
    wrong = {**preference_input(saved), 'libraryId': incompatible['id'], 'previewId': preview['id']}
    harness.check(client.request('/api/automation/target-preferences', 'PUT', wrong)[0] == 409, '偏好：服务端拒绝真实路径相同但类型不符的库')
    (media / 'unrelated').mkdir()
    unrelated = client.json('/api/libraries', 'POST', {'name': '不同目录小说库', 'type': 'novel', 'path': str(media / 'unrelated')})['library']
    harness.check(client.request('/api/automation/target-preferences', 'PUT', {**wrong, 'libraryId': unrelated['id']})[0] == 409, '偏好：同类型但不覆盖实际目录的库也拒绝')
    client.json('/api/libraries/' + str(task['libraryId']), 'DELETE')
    invalid = client.json('/api/automation/target-preferences?' + query)['preference']
    harness.check(not invalid['valid'] and invalid['libraryId'] == task['libraryId'] and bool(invalid['reason']), '偏好：删除目标保留原编号并显示无效原因，不静默建库')
    narrow_request = {**request, 'requestId': str(uuid.uuid4()), 'createLibrary': False, 'libraryId': unrelated['id']}
    # 用新子目录和已有窄库证明实际接受后也能记忆，而非仅显式PUT。
    (media / 'manual/second').mkdir()
    (media / 'manual/second/第二本.txt').write_text('第二章\n新的窄目录。\n' * 10, encoding='utf-8')
    narrow_library = client.json('/api/libraries', 'POST', {'name': '已有窄目录小说库', 'type': 'novel', 'path': str(media / 'manual/second')})['library']
    narrow_preview = client.json('/api/collection/previews', 'POST', {'sourceId': source['id'], 'path': 'second', 'mode': 'register'})['preview']
    narrow_request.update({'previewId': narrow_preview['id'], 'libraryId': narrow_library['id']})
    client.json('/api/collection/tasks', 'POST', narrow_request)
    narrow = client.json('/api/automation/target-preferences?' + urlencode({'sourceId': source['id'], 'mode': 'register', 'contentType': 'novel', 'previewId': narrow_preview['id']}))['preference']
    harness.check(narrow['valid'] and narrow['libraryId'] == narrow_library['id'], '偏好：新接受的已有窄目录库按实际预览路径记住，不用宽来源根误拒绝')


def preference_input(preference: dict[str, Any]) -> dict[str, Any]:
    """提取正式偏好配置字段。"""
    return {key: preference[key] for key in ('sourceId', 'mode', 'contentType', 'createLibrary', 'libraryId', 'revision')}


def verify_imports(harness: AutomationHarness) -> dict[str, Any]:
    """验证稳定观察、基线、变更、漫画聚合、恢复与删除目标。"""
    media = harness.root / 'media'
    complete = media / 'complete'
    complete.mkdir()
    (complete / '历史.txt').write_text('旧历史，不自动补抓。\n' * 20, encoding='utf-8')
    (complete / '未完成.txt.part').write_text('半成品。', encoding='utf-8')
    source = harness.source('external', '外部完成目录', 'complete')
    mapping = harness.add_mapping(source, 'complete', include=False)
    harness.wait(lambda: harness.mapping(mapping['id']), lambda value: bool(value['lastSuccessAt']), '建立外部基线')
    harness.check(not any(task['sourceId'] == source['id'] for task in harness.tasks()), '自动入库：不补抓已有文件的首次基线没有生成任务')
    (complete / '新增.txt').write_text('新增章节\n稳定成品。\n' * 20, encoding='utf-8')
    harness.wait(lambda: harness.mapping(mapping['id']), lambda value: value['pendingCount'] == 1, '首次观察')
    harness.check(not any(task['sourceId'] == source['id'] for task in harness.tasks()), '自动入库：首次成功观察不能提前提交，半成品扩展名不参与')
    imported = harness.wait(lambda: harness.tasks(), lambda values: any(task['sourceId'] == source['id'] and task['importState'] == 'imported' for task in values), '稳定窗口后实际入库')
    task = next(task for task in imported if task['sourceId'] == source['id'])
    current = harness.wait(lambda: harness.mapping(mapping['id']), lambda value: value['libraryId'] == task['libraryId'], '绑定实际媒体库')
    harness.check(current['libraryId'] > 0 and not current['createLibrary'] and current['revision'] > mapping['revision'], '自动入库：首次实际建库与映射目标永久绑定在同一事务')
    code, _, body = harness.client.request('/api/items/' + str(task['itemIds'][0]) + '/file', headers={'Range': 'bytes=0-8'})
    harness.check(code == 206 and body == (complete / '新增.txt').read_bytes()[:9], '自动入库：实际扫描条目可鉴权读取Range字节')
    before = len([task for task in harness.tasks() if task['sourceId'] == source['id']])
    harness.stop()
    harness.start()
    harness.client.json('/api/automation/import-mappings/' + mapping['id'] + '/run', 'POST', {'revision': current['revision']})
    harness.wait(lambda: harness.mapping(mapping['id']), lambda value: value['lastSuccessAt'] > current['lastSuccessAt'], '重启后再次发现')
    harness.check(len([task for task in harness.tasks() if task['sourceId'] == source['id']]) == before, '自动入库：重启和再次发现沿用持久去重，不生成重复任务')
    changing = media / 'changing'
    changing.mkdir()
    (changing / '变化.txt').write_text('第一版\n' * 20, encoding='utf-8')
    changing_source = harness.source('external', '稳定窗口变更', 'changing')
    changing_mapping = harness.add_mapping(changing_source, 'changing')
    harness.wait(lambda: harness.mapping(changing_mapping['id']), lambda value: value['pendingCount'] == 1, '变更文件首次观察')
    (changing / '变化.txt').write_text('第二版增加长度\n' * 30, encoding='utf-8')
    harness.client.json('/api/automation/import-mappings/' + changing_mapping['id'] + '/run', 'POST', {'revision': changing_mapping['revision']})
    harness.wait(lambda: harness.mapping(changing_mapping['id']), lambda value: bool(value['lastSuccessAt']), '文件版本重新观察')
    harness.check(not any(task['sourceId'] == changing_source['id'] for task in harness.tasks()), '自动入库：稳定窗口中文件发生变化后不能接受旧观察')
    harness.wait(lambda: harness.tasks(), lambda values: any(task['sourceId'] == changing_source['id'] and task['importState'] == 'imported' for task in values), '新版本稳定入库')
    comic = media / 'comic-complete'
    comic.mkdir()
    make_png(comic / '01.png', 1, 16, 16)
    make_png(comic / '02.png', 2, 16, 16)
    comic_source = harness.source('external', '目录漫画成品', 'comic-complete')
    comic_mapping = harness.add_mapping(comic_source, 'comic-complete', 'comic')
    comics = harness.wait(lambda: harness.tasks(), lambda values: any(task['sourceId'] == comic_source['id'] and task['importState'] == 'imported' for task in values), '根层图片聚合漫画')
    comic_tasks = [task for task in comics if task['sourceId'] == comic_source['id']]
    harness.check(len(comic_tasks) == 1 and len(comic_tasks[0]['itemIds']) == 1, '自动入库：根层直接图片聚合成一个漫画单元和实际条目')
    offline = complete.with_name('complete-offline')
    complete.rename(offline)
    harness.wait(lambda: harness.mapping(mapping['id']), lambda value: value['state'] == 'blocked' and bool(value['lastError']), '完成目录离线诊断')
    blocked = harness.mapping(mapping['id'])
    harness.client.json('/api/automation/import-mappings/' + mapping['id'], 'PATCH', harness.mapping_input(blocked, enabled=False))
    harness.check(harness.mapping(mapping['id'])['state'] == 'disabled', '自动入库：目录离线时仍可停用原映射')
    offline.rename(complete)
    disabled = harness.mapping(mapping['id'])
    enabled = harness.client.json('/api/automation/import-mappings/' + mapping['id'], 'PATCH', harness.mapping_input(disabled, enabled=True))['mapping']
    harness.wait(lambda: harness.mapping(mapping['id']), lambda value: value['state'] != 'blocked' and bool(value['lastSuccessAt']), '恢复目录后继续发现')
    harness.client.json('/api/libraries/' + str(task['libraryId']), 'DELETE')
    (complete / '删除后新增.txt').write_text('不能用旧建库授权重建。\n' * 20, encoding='utf-8')
    harness.wait(lambda: harness.mapping(mapping['id']), lambda value: value['state'] == 'blocked' and value['libraryId'] == task['libraryId'], '删除目标后映射阻塞')
    harness.check(len([entry for entry in harness.tasks() if entry['sourceId'] == source['id']]) == before, '自动入库：删除已绑定目标后不重新建库或派发新成品')
    deleted_mapping = harness.mapping(mapping['id'])
    harness.client.json('/api/automation/import-mappings/' + mapping['id'], 'PATCH', harness.mapping_input(deleted_mapping, libraryId=0, createLibrary=True, includeExisting=True))
    harness.wait(lambda: harness.mapping(mapping['id']), lambda value: value['pendingCount'] > 0, '显式重新授权首次观察')
    harness.check(harness.mapping(mapping['id'])['libraryId'] == 0, '自动入库：显式新建库授权不被历史已接受任务的旧库编号覆盖')
    renewed = harness.wait(lambda: harness.tasks(), lambda values: any(entry['sourceId'] == source['id'] and entry['libraryId'] > task['libraryId'] and entry['importState'] == 'imported' for entry in values), '显式重新授权后新成品入库')
    harness.check(any(entry['sourceId'] == source['id'] and entry['libraryId'] != task['libraryId'] and entry['importState'] == 'imported' for entry in renewed), '自动入库：明确重新授权可绑定新库，旧任务保留原目标')
    # 漫画映射保持有效，用它验证编号重排，而非借已删除目标解释失败。
    comic_current = harness.mapping(comic_mapping['id'])
    harness.stop()
    harness.roots.reverse()
    harness.start()
    reordered = harness.wait(lambda: harness.mapping(comic_mapping['id']), lambda value: value['state'] == 'blocked', '根编号重排授权校验')
    harness.check('根' in reordered['lastError'] or '目录' in reordered['lastError'], '自动入库：授权根编号重排后拒绝沿用旧路径身份')
    harness.stop()
    harness.roots.reverse()
    harness.start()
    return enabled


def verify_attention_and_roles(harness: AutomationHarness) -> None:
    """验证持久去重、知悉修订、真正解决重开及viewer边界。"""
    client = harness.client
    source = harness.source('rss', '连接异常观察', rootId='', url=harness.feed.base, allowPrivate=True)
    with closing(harness.database()) as database:
        body = json.loads(database.execute('SELECT body FROM collection_sources WHERE id=?', (source['id'],)).fetchone()[0])
        body['lastError'] = '隔离夹具连接错误'
        database.execute('UPDATE collection_sources SET body=? WHERE id=?', (json.dumps(body, ensure_ascii=False), source['id']))
        database.commit()
    first = next(item for item in client.json('/api/automation/attention')['items'] if item['entityId'] == source['id'])
    second = next(item for item in client.json('/api/automation/attention')['items'] if item['id'] == first['id'])
    harness.check(first == second and first['state'] == 'open' and first['actions'][0]['kind'] == 'source', '待处理：权威来源错误投影为稳定身份，重复刷新不增加修订')
    ack = client.json('/api/automation/attention/' + first['id'] + '/acknowledge', 'POST', {'revision': first['revision']})['item']
    harness.check(ack['acknowledged'] and ack['state'] == 'open' and ack['revision'] > first['revision'], '待处理：知悉保留open且不伪造已解决')
    harness.check(client.request('/api/automation/attention/' + first['id'] + '/acknowledge', 'POST', {'revision': first['revision']})[0] == 409, '待处理：过期修订知悉被拒绝')
    harness.stop()
    harness.start()
    reopened = next(item for item in client.json('/api/automation/attention')['items'] if item['id'] == first['id'])
    harness.check(reopened['acknowledged'] and reopened['revision'] == ack['revision'], '待处理：重启保留原事项知悉状态与修订')
    for failure in ('', '隔离夹具连接错误'):
        with closing(harness.database()) as database:
            body['lastError'] = failure
            database.execute('UPDATE collection_sources SET body=? WHERE id=?', (json.dumps(body, ensure_ascii=False), source['id']))
            database.commit()
        item = next(item for item in client.json('/api/automation/attention?state=all')['items'] if item['id'] == first['id'])
        if not failure:
            harness.check(item['state'] == 'resolved' and bool(item['resolvedAt']), '待处理：底层错误事实消失后才解决')
        else:
            harness.check(item['state'] == 'open' and not item['acknowledged'] and item['revision'] > ack['revision'], '待处理：同因复发重开同一身份并清除旧知悉')
    password = generate_password()
    client.json('/api/users', 'POST', {'username': 'automation-viewer', 'password': password, 'role': 'viewer', 'libraryIds': []})
    viewer = Client(client.base)
    viewer.json('/api/login', 'POST', {'username': 'automation-viewer', 'password': password})
    routes = [('/api/automation/attention', 'GET', None), ('/api/automation/import-mappings', 'GET', None), ('/api/automation/target-preferences?sourceId=bt&mode=bt&contentType=video', 'GET', None), ('/api/automation/import-mappings', 'POST', {}), ('/api/automation/attention/' + first['id'] + '/acknowledge', 'POST', {'revision': item['revision']})]
    harness.check(all(viewer.request(path, method, data)[0] == 403 for path, method, data in routes), '权限：viewer无法读取或写入管理员自动化配置与待处理')
    harness.check(Client(client.base).request('/api/automation/attention')[0] == 401 and client.request('/api/automation/import-mappings', 'POST', {}, {'Origin': 'https://foreign.invalid'})[0] == 403, '权限：匿名鉴权和跨站拒绝仍生效')


def verify_subscription(harness: AutomationHarness) -> None:
    """用真实RSS与可控qB验证试运行无副作用及实际文件季集门禁。"""
    client = harness.client
    historical = harness.engine.register(Fixture('模板作品 S01E01', [('模板作品.S01E01.mp4', b'fixture-history')]))
    harness.feed.entries = [historical]
    source = harness.source('rss', '模板RSS', rootId='', url=harness.feed.base, allowPrivate=True)
    client.json('/api/collection/sources/' + source['id'] + '/refresh', 'POST', {'backfill': False})
    body: dict[str, Any] = {'sourceId': source['id'], 'name': '确定单集模板', 'enabled': True, 'contentType': 'video', 'mode': 'automatic', 'rule': {'include': '模板作品', 'exclude': '', 'quality': '', 'minBytes': 0, 'maxBytes': 0, 'episodePattern': EPISODE}, 'createLibrary': True, 'libraryId': 0, 'selectionPattern': SELECTION, 'revision': 0}  # 由产品模板生成的正式高级规则。
    subscription = client.json('/api/collection/subscriptions', 'POST', body)['subscription']
    fixtures = [Fixture('模板作品 S01E02-E03', [('模板作品.S01E02-E03.mp4', b'range')]), Fixture('模板作品 S01E04 A', [('模板作品.S01E04.mp4', b'release-a')]), Fixture('模板作品 S01E04 B', [('模板作品.S01E04.mp4', b'release-b')]), Fixture('模板作品 S01E05', [('模板作品.S01E99.mp4', b'mismatched-episode')]), Fixture('模板作品 S01E06', [('模板作品.S01E06.mp4', b'matching-episode')]), Fixture('模板作品 S01E07', [('模板作品.S01E07.mp4', b'one'), ('模板作品.S01E07.webm', b'two')])]
    multi_episode_fixtures = [Fixture('模板作品 S01E10' + separator + '11', [('模板作品.S01E10' + separator.replace('/', '-') + '11.mp4', b'multiple-episodes-' + str(index).encode())]) for index, separator in enumerate(('&', ',', '/'))]
    fixtures.extend(multi_episode_fixtures)
    for fixture in fixtures:
        harness.feed.entries.append(harness.engine.register(fixture))
    client.json('/api/collection/sources/' + source['id'] + '/refresh', 'POST', {'backfill': False})
    before = [(task['id'], task['revision']) for task in harness.tasks()]
    preview = client.json('/api/collection/subscriptions/' + subscription['id'] + '/preview', 'POST', {})
    reasons = {item['title']: item['reason'] for item in preview['candidates']}
    harness.check(preview['matched'] == 10 and '基线' in reasons[historical.name] and '范围' in reasons[fixtures[0].name] and '多个发行' in reasons[fixtures[1].name] and '仍须' in reasons[fixtures[4].name], '订阅：试运行区分首次基线、范围、多发行及需要后续文件核验的单集')
    harness.check(all('范围' in reasons[fixture.name] for fixture in multi_episode_fixtures), '订阅：省略第二个E的&逗号斜杠多集标记同样拒绝自动获取')
    harness.check(before == [(task['id'], task['revision']) for task in harness.tasks()], '订阅：试运行没有获取或持久任务副作用')
    # 停用模板先于获取并使用独立来源：既不覆盖原偏好，也不受跨来源季集历史抑制。
    review_source = harness.source('rss', '停用模板独立RSS', rootId='', url=harness.feed.base, allowPrivate=True)
    client.json('/api/collection/sources/' + review_source['id'] + '/refresh', 'POST', {'backfill': True})
    review = client.json('/api/collection/subscriptions', 'POST', {**body, 'sourceId': review_source['id'], 'name': '停用人工模板', 'enabled': False, 'mode': 'review'})['subscription']
    review_preview = client.json('/api/collection/subscriptions/' + review['id'] + '/preview', 'POST', {})
    review_reasons = {item['title']: item['reason'] for item in review_preview['candidates']}
    harness.check('范围' in review_reasons[fixtures[0].name] and '唯一' in review_reasons[fixtures[4].name] and '停用' in review_reasons[fixtures[4].name], '订阅：默认停用人工模板仍解释范围歧义和唯一媒体核验要求')
    client.json('/api/collection/subscriptions/' + subscription['id'] + '/run', 'POST', {})
    accepted = harness.wait(lambda: harness.tasks(), lambda values: len([task for task in values if task['sourceId'] == source['id'] and task['downloadId']]) == 3, '自动模板候选绑定下载')
    selected = next(task for task in accepted if task['title'] == fixtures[4].name)
    mismatch = next(task for task in accepted if task['title'] == fixtures[3].name)
    multi = next(task for task in accepted if task['title'] == fixtures[5].name)
    harness.wait(lambda: client.json('/api/downloads/' + selected['downloadId'])['download'], lambda value: value['selectionLocked'], '唯一同季集媒体自动选择')
    for task, label in ((mismatch, '文件季集不符'), (multi, '多媒体文件')):
        download = harness.wait(lambda: client.json('/api/downloads/' + task['downloadId'])['download'], lambda value: value['state'] == 'awaiting_selection', label)
        harness.check(not download['selectionLocked'], '订阅：' + label + '保留人工确认，不会自动启动传输')
    harness.check(not any(task['title'] in {fixtures[0].name, fixtures[1].name, fixtures[2].name} for task in harness.tasks()), '订阅：范围与同季多发行没有派发BT获取')
    harness.engine.complete(fixtures[4].hash)
    imported_download = harness.wait(lambda: client.json('/api/downloads/' + selected['downloadId'])['download'], lambda value: value['importState'] == 'imported', '自动订阅实际库绑定', 75)
    rss_preference = client.json('/api/automation/target-preferences?' + urlencode({'sourceId': source['id'], 'mode': 'bt', 'contentType': 'video'}))['preference']
    harness.check(rss_preference['libraryId'] == imported_download['libraryId'] and not rss_preference['createLibrary'], '偏好：自动订阅经原任务请求和订阅修订绑定实际下载库')
    after = client.json('/api/collection/subscriptions/' + subscription['id'] + '/preview', 'POST', {})
    harness.check(any(item['taskId'] and '已接受' in item['reason'] for item in after['candidates']), '订阅：已接受候选的试运行明确显示原任务')
    # 关闭前一个规则并建立两个相同自动规则，确保只读说明能反映重叠歧义。
    body.update({'enabled': False, 'revision': subscription['revision']})
    client.json('/api/collection/subscriptions/' + subscription['id'], 'PATCH', body)
    for index in range(2):
        overlap = client.json('/api/collection/subscriptions', 'POST', {**body, 'enabled': True, 'revision': 0, 'name': '重叠规则' + str(index)})['subscription']
    overlap_result = client.json('/api/collection/subscriptions/' + overlap['id'] + '/preview', 'POST', {})
    # 已存在的多发行优先解释；额外新单集专门检验多规则原因。
    extra = harness.engine.register(Fixture('模板作品 S01E08', [('模板作品.S01E08.mp4', b'overlap')]))
    harness.feed.entries.append(extra)
    client.json('/api/collection/sources/' + source['id'] + '/refresh', 'POST', {'backfill': False})
    overlap_result = client.json('/api/collection/subscriptions/' + overlap['id'] + '/preview', 'POST', {})
    harness.check('多个自动' in next(item['reason'] for item in overlap_result['candidates'] if item['title'] == extra.name), '订阅：多个自动规则重叠命中提供明确人工确认原因')
    # 另一RSS来源授权首次建库时会命中现有受管下载库，必须同样绑定偏好而非保留创建授权。
    reuse_source = harness.source('rss', '复用下载库RSS', rootId='', url=harness.feed.base, allowPrivate=True)
    client.json('/api/collection/sources/' + reuse_source['id'] + '/refresh', 'POST', {'backfill': False})
    reuse_rule = {**body['rule'], 'include': '复用目标'}
    reuse_subscription = client.json('/api/collection/subscriptions', 'POST', {**body, 'sourceId': reuse_source['id'], 'name': '复用现有下载库', 'enabled': True, 'revision': 0, 'rule': reuse_rule})['subscription']
    reuse_query = '/api/automation/target-preferences?' + urlencode({'sourceId': reuse_source['id'], 'mode': 'bt', 'contentType': 'video'})
    reuse_before = client.json(reuse_query)['preference']
    harness.check(reuse_before['createLibrary'] and reuse_before['libraryId'] == 0, '偏好：新RSS自动订阅保留本次明确首次建库意图')
    reuse_fixture = harness.engine.register(Fixture('复用目标 S01E01', [('复用目标.S01E01.mp4', b'reused-managed-library')]))
    harness.feed.entries.append(reuse_fixture)
    client.json('/api/collection/sources/' + reuse_source['id'] + '/refresh', 'POST', {'backfill': False})
    client.json('/api/collection/subscriptions/' + reuse_subscription['id'] + '/run', 'POST', {})
    reuse_task = harness.wait(lambda: harness.tasks(), lambda values: any(task['sourceId'] == reuse_source['id'] and task['downloadId'] for task in values), 'RSS复用受管库任务')
    reuse_task = next(task for task in reuse_task if task['sourceId'] == reuse_source['id'] and task['downloadId'])
    harness.wait(lambda: client.json('/api/downloads/' + reuse_task['downloadId'])['download'], lambda value: value['selectionLocked'], '复用库唯一单集自动选择')
    harness.engine.complete(reuse_fixture.hash)
    reuse_download = harness.wait(lambda: client.json('/api/downloads/' + reuse_task['downloadId'])['download'], lambda value: value['importState'] == 'imported', 'RSS复用受管库入库', 75)
    reused_preference = client.json(reuse_query)['preference']
    harness.check(reuse_download['libraryId'] == imported_download['libraryId'] and reused_preference['libraryId'] == imported_download['libraryId'] and not reused_preference['createLibrary'], '偏好：RSS首次建库意图复用已有下载库后绑定真实编号')
    client.json('/api/libraries/' + str(imported_download['libraryId']), 'DELETE')
    removed_preference = client.json(reuse_query)['preference']
    harness.check(not removed_preference['valid'] and removed_preference['libraryId'] == imported_download['libraryId'] and not removed_preference['createLibrary'], '偏好：删除RSS复用目标后原建库授权失效且不会恢复')


def verify_direct_bt_target(harness: AutomationHarness) -> None:
    """验证直接BT首次建库偏好与删除失效，不覆盖后续默认选择。"""
    client = harness.client
    fixture = harness.engine.register(Fixture('直接BT小说', [('直接BT小说.txt', ('第一章\nBT目标验证。\n' * 20).encode())]))
    download = client.json('/api/downloads', 'POST', {'requestId': str(uuid.uuid4()), 'magnet': fixture.magnet(), 'contentType': 'novel', 'createLibrary': True})['download']
    current = harness.wait(lambda: client.json('/api/downloads/' + download['id'])['download'], lambda value: value['state'] == 'awaiting_selection', '直接BT元数据')
    client.json('/api/downloads/' + download['id'] + '/selection', 'PUT', {'requestId': str(uuid.uuid4()), 'manifestVersion': current['manifestVersion'], 'indices': [0]}, status=202)
    harness.wait(lambda: client.json('/api/downloads/' + download['id'])['download'], lambda value: value['state'] == 'downloading', '直接BT开始')
    harness.engine.complete(fixture.hash)
    imported = harness.wait(lambda: client.json('/api/downloads/' + download['id'])['download'], lambda value: value['importState'] == 'imported', '直接BT入库', 75)
    query = '/api/automation/target-preferences?sourceId=bt&mode=bt&contentType=novel'
    preference = client.json(query)['preference']
    harness.check(preference['valid'] and preference['libraryId'] == imported['libraryId'] and not preference['createLibrary'], '偏好：直接BT首次实际建库后原偏好同事务绑定真实编号')
    # 后续直接添加仍允许勾选首次创建，但解析到真实库后必须归一化为选择该库。
    reused_fixture = harness.engine.register(Fixture('直接BT复用小说', [('直接BT复用小说.txt', ('第一章\n复用目标验证。\n' * 20).encode())]))
    reused_download = client.json('/api/downloads', 'POST', {'requestId': str(uuid.uuid4()), 'magnet': reused_fixture.magnet(), 'contentType': 'novel', 'createLibrary': True})['download']
    reused_preference = client.json(query)['preference']
    harness.check(reused_download['libraryId'] == imported['libraryId'] and reused_preference['valid'] and reused_preference['libraryId'] == imported['libraryId'] and not reused_preference['createLibrary'], '偏好：直接BT接受时复用已有库立即归一化真实编号与创建授权')
    reused_current = harness.wait(lambda: client.json('/api/downloads/' + reused_download['id'])['download'], lambda value: value['state'] == 'awaiting_selection', '复用直接BT元数据')
    client.json('/api/downloads/' + reused_download['id'] + '/selection', 'PUT', {'requestId': str(uuid.uuid4()), 'manifestVersion': reused_current['manifestVersion'], 'indices': [0]}, status=202)
    harness.wait(lambda: client.json('/api/downloads/' + reused_download['id'])['download'], lambda value: value['state'] == 'downloading', '复用直接BT开始')
    harness.engine.complete(reused_fixture.hash)
    reused_imported = harness.wait(lambda: client.json('/api/downloads/' + reused_download['id'])['download'], lambda value: value['importState'] == 'imported', '复用直接BT实际入库', 75)
    harness.check(reused_imported['libraryId'] == imported['libraryId'], '偏好：直接BT复用原冻结目标完成实际入库')
    client.json('/api/libraries/' + str(imported['libraryId']), 'DELETE')
    invalid = client.json(query)['preference']
    harness.check(not invalid['valid'] and invalid['libraryId'] == imported['libraryId'], '偏好：删除直接BT已绑定库后不再建议首次建库旧授权')


def verify_snapshots_and_offline(harness: AutomationHarness) -> None:
    """验证真实HTTP快照结构门禁及schema12停机维护不改自动化持久域。"""
    client = harness.client
    code, _, body = client.request('/api/backup')
    harness.check(code == 200 and body.startswith(b'SQLite format 3\x00'), '快照：schema12实际HTTP备份返回SQLite文件')
    target = harness.root / 'snapshot.sqlite'
    target.write_bytes(body)
    with closing(sqlite3.connect(target)) as database:
        harness.check(database.execute('PRAGMA user_version').fetchone() == (CURRENT_SCHEMA_VERSION,) and all(database.execute('SELECT count(*) FROM ' + table).fetchone()[0] > 0 for table in AUTOMATION_TABLES), '快照：四个自动化域的真实数据均被覆盖')
    with closing(harness.database()) as database:
        database.execute('ALTER TABLE acquisition_target_preferences RENAME TO saved_preferences')
        database.execute('CREATE VIEW acquisition_target_preferences AS SELECT * FROM saved_preferences')
        database.commit()
    try:
        harness.check(client.request('/api/backup')[0] == 500, '快照：同名视图不能冒充真实自动化表通过结构验证')
    finally:
        with closing(harness.database()) as database:
            database.execute('DROP VIEW acquisition_target_preferences')
            database.execute('ALTER TABLE saved_preferences RENAME TO acquisition_target_preferences')
            database.commit()
    with closing(harness.database()) as database:
        database.execute('ALTER TABLE collection_import_observations RENAME COLUMN stable_since TO invalid_stable_since')
        database.commit()
    try:
        harness.check(client.request('/api/backup')[0] == 500, '快照：自动观察缺少必要列时实际备份拒绝交付')
    finally:
        with closing(harness.database()) as database:
            database.execute('ALTER TABLE collection_import_observations RENAME COLUMN invalid_stable_since TO stable_since')
            database.commit()
    harness.check(client.request('/api/backup')[0] == 200, '快照：恢复真实结构后实际备份再次成功')
    harness.stop()
    database_path = harness.root / 'data/library.db'
    before = snapshot(database_path)
    password = generate_password()
    code, _, _ = run_cli(harness.binary, ['account', 'reset-password', '--data-dir', str(harness.root / 'data'), '--password-stdin'], password.encode(), [password.encode(), LEGACY_PASSWORDS[0][1].encode()], harness.root / 'logs/offline.log')
    after = snapshot(database_path)
    harness.check(code == 0 and before[0] == after[0] == CURRENT_SCHEMA_VERSION and all(before[2][table] == after[2][table] for table in AUTOMATION_TABLES), '离线账号：schema12停机改密成功，四个自动化持久域逐行不变')
    old_viewer = next(row for row in before[2]['users'] if row[0] != 1)
    harness.check(old_viewer in after[2]['users'], '离线账号：只修改受保护管理员，不改viewer凭据或角色')
    harness.start()
    harness.check(harness.client.request('/api/automation/attention')[0] == 401, '离线账号：管理员旧会话被实际撤销')
    client.json('/api/login', 'POST', {'username': 'automation-admin', 'password': password})
    harness.check(client.request('/api/automation/import-mappings')[0] == 200, '离线账号：新密码登录后原自动化状态可继续读取')


def main() -> None:
    """接收已构建产物，创建全新verify目录并保存真实断言及适用边界。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', type=Path, required=True, help='提前构建的主服务可执行文件')  # 本脚本不修改或重新构建产物。
    parser.add_argument('--root', help='全新.runtime/verify后代目录，省略则自动生成')  # 既有证据拒绝覆盖。
    parser.add_argument('--scenario', choices=('full', 'direct-bt'), default='full', help='完整流程或仅直接BT首次与已有库复用回归')  # 受影响分支可独立复跑，结果明确记录范围。
    args = parser.parse_args()
    binary = args.binary.resolve()
    root = new_run_root(args.root, prefix='automation')
    assertions: list[str] = []  # 只记录实际通过的中文断言。
    harness = AutomationHarness(binary, root / 'application', assertions)
    passed = False
    try:
        create_true_seven(harness)
        harness.start()
        harness.client.json('/api/login', 'POST', {'username': 'automation-admin', 'password': LEGACY_PASSWORDS[0][1]})
        with closing(harness.database()) as database:
            harness.check(database.execute('PRAGMA user_version').fetchone() == (CURRENT_SCHEMA_VERSION,) and database.execute('PRAGMA foreign_key_check').fetchone() is None, '迁移：真实schema7升级至12并保留管理员登录及外键完整性')
        if args.scenario == 'full':
            verify_targets(harness)
            verify_imports(harness)
            verify_attention_and_roles(harness)
            verify_subscription(harness)
        verify_direct_bt_target(harness)
        if args.scenario == 'full':
            verify_snapshots_and_offline(harness)
        passed = True
    finally:
        harness.close()
        write_json(root / 'result.json', {'passed': passed, 'scenario': args.scenario, 'assertions': len(assertions), 'checks': assertions, 'artifact': file_identity(binary), 'trueSchema7Migration': True, 'realApplicationHTTP': True, 'controlledRSS': args.scenario == 'full', 'controlledQB': True, 'realExternalInstances': False, 'targetNAS': False, 'limits': ['稳定观察是显式成品目录的启发式校验，不证明任意生产者已关闭文件', '协议视频字节不作为浏览器可解码证据', '使用本机文件系统与可控RSS/qB，未验真实NAS或外部下载服务']})
    print('自动化集成验证通过：' + str(len(assertions)) + '项；结果：' + str(root / 'result.json'), flush=True)


if __name__ == '__main__':
    main()
