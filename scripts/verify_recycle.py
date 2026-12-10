"""通过真实隔离应用验证回收站、前端设置、文件恢复与清理，不连接真实 NAS。"""

from __future__ import annotations

import argparse
from contextlib import closing
from datetime import datetime
import json
from pathlib import Path
import shutil
import sys
import time
import traceback
from typing import Any
from urllib.parse import quote
from uuid import uuid4

from verify import Client, generate_password, make_png
from verify_account import AccountHarness
from verify_baseline import file_identity, new_run_root, write_json


def check(assertions: list[str], condition: bool, label: str) -> None:
    """仅保存已执行成功的固定中文断言，不输出凭据和响应原文。"""
    if not condition:
        raise AssertionError(label)
    assertions.append(label)
    print('  ✓ ' + label, flush=True)


def request(client: Client, route: str, method: str = 'GET', body: dict[str, Any] | None = None, expected: int = 200) -> dict[str, Any]:
    """向自有回环实例发送实际请求，并严格验证HTTP状态。"""
    code, _, raw = client.request(route, method, body)
    if code != expected:
        raise AssertionError(method + ' ' + route.split('?')[0] + ' 状态应为 ' + str(expected) + '，实际为 ' + str(code))
    return json.loads(raw) if raw else {}


def wait_jobs(harness: AccountHarness) -> None:
    """等待真实扫描与元数据作业完成，不把空响应作为扫描完成。"""
    deadline: float = time.monotonic() + 25
    while time.monotonic() < deadline:
        jobs = request(harness.client, '/api/jobs')['jobs']
        if not any(job['status'] in ('queued', 'running') for job in jobs):
            if any(job['status'] == 'failed' for job in jobs):
                raise AssertionError('隔离扫描作业失败')
            return
        time.sleep(0.1)
    raise AssertionError('隔离扫描超出等待预算')


def wait_total(harness: AccountHarness, total: int) -> None:
    """以实际回收站状态等待启动核对及到期清理完成。"""
    deadline: float = time.monotonic() + 15
    while time.monotonic() < deadline:
        if request(harness.client, '/api/recycle-bin')['total'] == total:
            return
        time.sleep(0.1)
    raise AssertionError('回收站后台核对超出等待预算')


def add_library(harness: AccountHarness, name: str, kind: str, directory: Path) -> int:
    """只将本次新建隔离目录注册为媒体库并等待实际扫描。"""
    result = request(harness.client, '/api/libraries', 'POST', {'name': name, 'type': kind, 'path': str(directory)}, 201)
    wait_jobs(harness)
    return int(result['library']['id'])


def verify_api(harness: AccountHarness, assertions: list[str]) -> None:
    """验证管理员配置、真实移动、状态保留、冲突、隔离和启动清理。"""
    admin: Client = harness.client
    settings_route: str = '/api/recycle-bin/settings'
    settings = request(admin, settings_route)
    check(assertions, settings['retentionDays'] == 30, '新库回收站保留期限默认30天')
    for invalid in (0, 3651, -1, 1.5, '30', None, True):
        request(admin, settings_route, 'PUT', {'retentionDays': invalid, 'revision': settings['revision']}, 400)
    check(assertions, request(admin, settings_route) == settings, '非法天数与错误类型均被拒绝且配置不变')
    one = request(admin, settings_route, 'PUT', {'retentionDays': 1, 'revision': settings['revision']})
    request(admin, settings_route, 'PUT', {'retentionDays': 3650, 'revision': settings['revision']}, 409)
    high = request(admin, settings_route, 'PUT', {'retentionDays': 3650, 'revision': one['revision']})
    one = request(admin, settings_route, 'PUT', {'retentionDays': 1, 'revision': high['revision']})
    check(assertions, high['retentionDays'] == 3650 and one['retentionDays'] == 1, '1和3650天边界可保存，旧修订写入返回409')
    code, _, _ = admin.request(settings_route, 'PUT', {'retentionDays': 2, 'revision': one['revision']}, {'Origin': 'https://invalid.example'})
    check(assertions, code == 403, '跨来源保留期修改在写入前被拒绝')
    directory: Path = harness.root / 'media/books'
    directory.mkdir()
    originals: dict[str, bytes] = {name: ('隔离小说' + name + '\n第二段内容。').encode('utf-8') for name in ('restore.txt', 'purge.txt', 'expire.txt')}
    for name, content in originals.items():
        (directory / name).write_bytes(content)
    library_id: int = add_library(harness, '回收验证书库', 'novel', directory)
    items = {item['relativePath']: item for item in request(admin, '/api/items')['items']}
    viewer_password: str = generate_password()
    request(admin, '/api/users', 'POST', {'username': 'recycle-viewer', 'password': viewer_password, 'role': 'viewer', 'libraryIds': [library_id]}, 201)
    viewer: Client = Client(admin.base)
    request(viewer, '/api/login', 'POST', {'username': 'recycle-viewer', 'password': viewer_password})
    item_id: int = items['restore.txt']['id']
    for route, method, body in [('/api/recycle-bin', 'GET', None), (settings_route, 'GET', None), (settings_route, 'PUT', {'retentionDays': 9, 'revision': one['revision']}), ('/api/items/' + str(item_id), 'DELETE', None), ('/api/recycle-bin/1/restore', 'POST', {}), ('/api/recycle-bin/clear', 'POST', {'confirm': True})]:
        request(viewer, route, method, body, 403)
    check(assertions, (directory / 'restore.txt').read_bytes() == originals['restore.txt'], '普通成员对配置及所有回收站操作被拒绝且源文件不变')
    item_route: str = '/api/items/' + str(item_id)
    request(admin, item_route + '/favorite', 'POST', {'favorite': True})
    request(admin, item_route + '/tags', 'PUT', {'tags': ['回收保留']})
    request(admin, item_route + '/progress', 'PUT', {'position': 1, 'total': 2, 'locator': 'p1'})
    request(admin, item_route, 'DELETE')
    entry = request(admin, '/api/recycle-bin')['entries'][0]
    expires: str = entry['expiresAt']
    period: float = (datetime.fromisoformat(expires.replace('Z', '+00:00')) - datetime.fromisoformat(entry['deletedAt'].replace('Z', '+00:00'))).total_seconds()
    check(assertions, not (directory / 'restore.txt').exists() and abs(period - 86400) < 2, '实际文件移入回收目录并使用页面保存的1天期限')
    for suffix in ('', '/file', '/text', '/cover'):
        request(admin, item_route + suffix, expected=404)
    request(admin, '/api/libraries/' + str(library_id) + '/scan', 'POST', {}, 202)
    wait_jobs(harness)
    check(assertions, request(admin, '/api/items')['total'] == 2 and request(admin, '/api/stats')['total'] == 2, '扫描及统计均排除已回收内容')
    request(admin, '/api/browse?path=' + quote(str(directory / '.qiku-recycle-bin')), expected=400)
    request(admin, settings_route, 'PUT', {'retentionDays': 30, 'revision': one['revision']})
    check(assertions, request(admin, '/api/recycle-bin')['entries'][0]['expiresAt'] == expires, '保留期变更不会缩短或重算已有条目的到期时间')
    (directory / 'restore.txt').write_bytes(b'new-conflicting-content')
    request(admin, '/api/recycle-bin/' + str(entry['id']) + '/restore', 'POST', {}, 409)
    check(assertions, (directory / 'restore.txt').read_bytes() == b'new-conflicting-content' and request(admin, '/api/recycle-bin')['total'] == 1, '恢复同名冲突不会覆盖现有文件或丢弃回收记录')
    (directory / 'restore.txt').unlink()
    request(admin, '/api/recycle-bin/' + str(entry['id']) + '/restore', 'POST', {})
    restored = request(admin, item_route)['item']
    check(assertions, (directory / 'restore.txt').read_bytes() == originals['restore.txt'] and restored['favorite'] and restored['tags'] == ['回收保留'] and restored['progress']['position'] == 1, '恢复保留原内容编号、字节、收藏、标签和阅读进度')
    request(admin, '/api/items/' + str(items['purge.txt']['id']), 'DELETE')
    bin_path: Path = directory / '.qiku-recycle-bin'
    lost_path: Path = directory / '.isolated-disconnected-bin'
    bin_path.rename(lost_path)
    request(admin, '/api/recycle-bin/clear', 'POST', {'confirm': False}, 400)
    failure = request(admin, '/api/recycle-bin/clear', 'POST', {'confirm': True})
    check(assertions, failure == {'removed': 0, 'failed': 1} and request(admin, '/api/recycle-bin')['total'] == 1, '挂载路径失联时清空如实报告失败并保留记录')
    lost_path.rename(bin_path)
    cleared = request(admin, '/api/recycle-bin/clear', 'POST', {'confirm': True})
    check(assertions, cleared == {'removed': 1, 'failed': 0} and not (directory / 'purge.txt').exists(), '挂载恢复后清空可重试并实际永久删除')
    comics: Path = harness.root / 'media/comics'
    make_png(comics / '目录漫画/1.png', 1, 20, 20)
    make_png(comics / '目录漫画/2.png', 2, 20, 20)
    comic_library: int = add_library(harness, '回收验证漫画', 'comic', comics)
    comic = request(admin, '/api/items?libraryId=' + str(comic_library))['items'][0]
    request(admin, '/api/items/' + str(comic['id']), 'DELETE')
    comic_entry = request(admin, '/api/recycle-bin')['entries'][0]
    request(admin, '/api/recycle-bin/' + str(comic_entry['id']) + '/restore', 'POST', {})
    check(assertions, (comics / '目录漫画/1.png').is_file() and (comics / '目录漫画/2.png').is_file(), '直属图片漫画目录可实际移入并恢复')
    request(admin, '/api/items/' + str(items['expire.txt']['id']), 'DELETE')
    harness.stop()
    with closing(harness.database()) as database:
        database.execute("UPDATE recycle_entries SET state='moving',expires_ms=1")
        database.commit()
    harness.start()
    wait_total(harness, 0)
    check(assertions, not (directory / 'expire.txt').exists() and request(admin, settings_route)['retentionDays'] == 30, '重启核对中断移动后自动清理到期条目且页面配置仍保留')
    code, _, snapshot = admin.request('/api/backup')
    check(assertions, code == 200 and snapshot.startswith(b'SQLite format 3\x00'), 'schema12数据库可通过实际快照检查并下载')
    (harness.root.parent / 'verified-backup.db').write_bytes(snapshot)


def managed_fixture(harness: AccountHarness, label: str, engine: str, kind: str, count: int, ready: bool = True) -> dict[str, Any]:
    """在本次授权隔离根生成真实媒体，先扫描，再保存明确的受管发布夹具。"""
    task_id: str = str(uuid4())
    root: Path = harness.root / 'media' / label
    library_path: Path = root / 'complete' / kind if engine == 'download' else root / 'complete'
    final: Path = library_path / task_id
    paths: list[str] = ['chapter/1.png', 'chapter/2.png', 'other/1.png'] if kind == 'comic' else ['book.txt', 'sibling.txt'][:count]
    flat_comic: bool = label == 'managed-collection-flat-comic'
    if flat_comic:
        paths = ['1.png', '2.png']
    for index, relative in enumerate(paths):
        target: Path = final / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        if kind == 'comic':
            make_png(target, index + 21, 24, 24)
        else:
            target.write_bytes(('隔离受管媒体 ' + label + ' ' + relative + '\n第二段。').encode('utf-8'))
    unknown: Path | None = final / 'unknown.txt' if label == 'managed-collection-multi' else None
    if unknown is not None:
        unknown.write_bytes(b'not-in-publication-manifest')
    library: int = add_library(harness, label, kind, library_path)
    items: dict[str, Any] = {item['relativePath']: item for item in request(harness.client, '/api/items?libraryId=' + str(library))['items']}
    source: Path = final if flat_comic else final / ('chapter' if kind == 'comic' else paths[0])
    item: dict[str, Any] = items[source.relative_to(library_path).as_posix()]
    sibling: Path | None = final / ('other' if kind == 'comic' else paths[1]) if len(paths) > 1 and not flat_comic else None
    sibling_id: int | None = int(items[sibling.relative_to(library_path).as_posix()]['id']) if sibling else None
    manifest: list[dict[str, Any]] = [{'path': relative, 'size': (final / relative).stat().st_size, 'modTime': (final / relative).stat().st_mtime_ns, 'sha256': ''} for relative in paths]
    original: bytes = (source / '1.png').read_bytes() if kind == 'comic' else source.read_bytes()
    return {'id': task_id, 'label': label, 'engine': engine, 'kind': kind, 'root': root, 'final': final, 'library': library, 'libraryPath': library_path, 'source': source, 'itemId': int(item['id']), 'siblingId': sibling_id, 'manifest': manifest, 'original': original, 'ready': ready, 'unknown': unknown, 'unknownId': int(items[unknown.relative_to(library_path).as_posix()]['id']) if unknown else None}


def assert_managed_read(harness: AccountHarness, fixture: dict[str, Any], assertions: list[str], label: str) -> None:
    """通过原媒体读取端点核对精确字节，不以文件存在代替实际读取成功。"""
    suffix: str = '/pages/0' if fixture['kind'] == 'comic' else '/file'
    code, _, body = harness.client.request('/api/items/' + str(fixture['itemId']) + suffix)
    check(assertions, code == 200 and body == fixture['original'], fixture['label'] + '：' + label)


def wait_managed_publication(harness: AccountHarness, fixture: dict[str, Any], assertions: list[str], label: str) -> None:
    """等待实际后台重新核对发布和入库状态，并核对同批未回收内容仍可读取。"""
    deadline: float = time.monotonic() + 12
    actual: tuple[Any, ...] | None = None
    while time.monotonic() < deadline:
        table: str = 'downloads' if fixture['engine'] == 'download' else 'collection_tasks'
        with closing(harness.database()) as database:
            actual = database.execute('SELECT ready,import_state FROM ' + table + ' WHERE id=?', (fixture['id'],)).fetchone()
        if actual == (1, 'imported'):
            if fixture['engine'] == 'download':
                break
            with closing(harness.database()) as database:
                message: tuple[Any, ...] | None = database.execute('SELECT message FROM collection_tasks WHERE id=?', (fixture['id'],)).fetchone()
            if message is not None and message[0] != '等待隔离后台复核':
                break
        time.sleep(0.1)
    check(assertions, actual == (1, 'imported') and (fixture['engine'] == 'download' or message is not None and message[0] != '等待隔离后台复核'), fixture['label'] + '：' + label)
    if fixture['siblingId'] is not None:
        suffix: str = '/pages/0' if fixture['kind'] == 'comic' else '/file'
        code, _, body = harness.client.request('/api/items/' + str(fixture['siblingId']) + suffix)
        check(assertions, code == 200 and len(body) > 0, fixture['label'] + '：同批未回收媒体继续可读')


def verify_managed_api(harness: AccountHarness, assertions: list[str]) -> None:
    """验证已发布下载、采集、目录漫画的回收恢复及永久清理，不连接任何真实引擎。"""
    fixtures: list[dict[str, Any]] = [
        managed_fixture(harness, 'managed-collection-single', 'collection', 'novel', 1),
        managed_fixture(harness, 'managed-collection-multi', 'collection', 'novel', 2),
        managed_fixture(harness, 'managed-collection-comic', 'collection', 'comic', 3),
        managed_fixture(harness, 'managed-collection-flat-comic', 'collection', 'comic', 2),
        managed_fixture(harness, 'managed-download-single', 'download', 'novel', 1),
        managed_fixture(harness, 'managed-download-multi', 'download', 'novel', 2),
        managed_fixture(harness, 'managed-unpublished', 'collection', 'novel', 1, False),
    ]
    harness.stop()
    with closing(harness.database()) as database:
        for fixture in fixtures:
            if fixture['engine'] == 'collection':
                database.execute("INSERT INTO collection_tasks(id,request_id,source_id,kind,title,content_type,state,import_state,created_at,updated_at,plan,fingerprint,local_root,final_path,ready,library_id,files) VALUES(?,?,?,'local',?,? ,?,'imported','','','{}',?,?,?,?,?,?)", (fixture['id'], str(uuid4()), 'isolated-managed-recycle', fixture['label'], fixture['kind'], 'completed' if fixture['ready'] else 'reconciliation_required', fixture['id'], str(fixture['root']), str(fixture['final']), int(fixture['ready']), fixture['library'], json.dumps(fixture['manifest'])))
            else:
                database.execute("INSERT INTO downloads(id,request_id,name,content_type,target_library_id,state,import_state,manifest_version,selection_locked,ready,archived,created_at,updated_at,local_root,staging_path,final_path) VALUES(?,?,?,'novel',?,'completed','imported',1,1,1,1,'','',?,?,?)", (fixture['id'], str(uuid4()), fixture['label'], fixture['library'], str(fixture['root']), str(fixture['root'] / 'staging' / fixture['id']), str(fixture['final'])))
                for index, file in enumerate(fixture['manifest']):
                    database.execute('INSERT INTO download_files(download_id,version,file_index,relative_path,size_bytes,selected,progress,mod_time) VALUES(?,1,?,?,?,1,1,?)', (fixture['id'], index, file['path'], file['size'], file['modTime']))
        database.commit()
    harness.start()
    unpublished: dict[str, Any] = fixtures[-1]
    request(harness.client, '/api/items/' + str(unpublished['itemId']), 'DELETE', expected=409)
    check(assertions, unpublished['source'].read_bytes() == unpublished['original'], '未完成发布的受管媒体保持409且源字节不变')
    unknown_fixture: dict[str, Any] = fixtures[1]
    request(harness.client, '/api/items/' + str(unknown_fixture['unknownId']), 'DELETE', expected=409)
    check(assertions, unknown_fixture['unknown'].read_bytes() == b'not-in-publication-manifest', '已发布目录中的非清单内容保持409且文件不变')
    for fixture in fixtures[:-1]:
        assert_managed_read(harness, fixture, assertions, '历史发布记录通过原读取门禁')
        item_route: str = '/api/items/' + str(fixture['itemId'])
        request(harness.client, item_route, 'DELETE')
        check(assertions, not fixture['source'].exists(), fixture['label'] + '：实际实体成功移入同卷回收站')
        request(harness.client, item_route, expected=404)
        entry: dict[str, Any] = request(harness.client, '/api/recycle-bin')['entries'][0]
        request(harness.client, '/api/libraries/' + str(fixture['library']) + '/scan', 'POST', {}, 202)
        wait_jobs(harness)
        visible: list[dict[str, Any]] = request(harness.client, '/api/items?libraryId=' + str(fixture['library']))['items']
        check(assertions, all(item['id'] != fixture['itemId'] for item in visible), fixture['label'] + '：重扫不会复活已回收条目')
        harness.stop()
        if fixture['engine'] == 'collection':
            with closing(harness.database()) as database:
                database.execute("UPDATE collection_tasks SET state='importing',import_state='queued',message='等待隔离后台复核' WHERE id=?", (fixture['id'],))
                database.commit()
        harness.start()
        wait_managed_publication(harness, fixture, assertions, '重启后后台保留整批发布和入库状态')
        request(harness.client, '/api/recycle-bin/' + str(entry['id']) + '/restore', 'POST', {})
        restored: dict[str, Any] = request(harness.client, item_route)['item']
        check(assertions, restored['id'] == fixture['itemId'], fixture['label'] + '：恢复保留原内容编号')
        assert_managed_read(harness, fixture, assertions, '恢复后原端点返回原始字节')
        request(harness.client, item_route, 'DELETE')
        cleared: dict[str, Any] = request(harness.client, '/api/recycle-bin/clear', 'POST', {'confirm': True})
        check(assertions, cleared == {'removed': 1, 'failed': 0}, fixture['label'] + '：永久清理成功且保留其他任务媒体')
        # 重建原路径仅模拟外部引擎重建，不应撤销服务器保存的主动删除处置记录。
        replacement: Path = fixture['source'] / '1.png' if fixture['kind'] == 'comic' else fixture['source']
        replacement.parent.mkdir(parents=True, exist_ok=True)
        replacement.write_bytes(fixture['original'])
        request(harness.client, '/api/libraries/' + str(fixture['library']) + '/scan', 'POST', {}, 202)
        wait_jobs(harness)
        visible = request(harness.client, '/api/items?libraryId=' + str(fixture['library']))['items']
        source_relative: str = fixture['source'].relative_to(fixture['libraryPath']).as_posix()
        check(assertions, all(item['relativePath'] != source_relative for item in visible), fixture['label'] + '：同名重建不会重新导入已永久删除的媒体')
        harness.stop()
        if fixture['engine'] == 'collection':
            with closing(harness.database()) as database:
                database.execute("UPDATE collection_tasks SET state='importing',import_state='queued',message='等待隔离后台复核' WHERE id=?", (fixture['id'],))
                database.commit()
        harness.start()
        wait_managed_publication(harness, fixture, assertions, '永久清理和重启后发布处置记录仍有效')


def verify_browser(harness: AccountHarness, assertions: list[str], password: str, executable: Path, root: Path) -> None:
    """用真实页面保存配置并验证多宽度主题、删除确认、恢复与清空。"""
    from playwright.sync_api import expect, sync_playwright

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=str(executable), headless=True)
        try:
            page = browser.new_page(viewport={'width': 1440, 'height': 1000})
            page.goto(harness.client.base)
            page.get_by_label('用户名', exact=True).fill('recycle-admin')
            page.get_by_label('密码', exact=True).fill(password)
            page.get_by_role('button', name='进入内容空间', exact=True).click()
            page.get_by_role('button', name='设置', exact=True).first.click()
            settings = page.get_by_role('region', name='回收站设置', exact=True)
            expect(settings).to_be_visible()
            settings.get_by_label('保留天数', exact=True).fill('14')
            settings.get_by_role('button', name='保存设置', exact=True).click()
            expect(settings.get_by_role('status')).to_be_visible()
            check(assertions, request(harness.client, '/api/recycle-bin/settings')['retentionDays'] == 14, '真实设置页保存14天写入SQLite并显示反馈')
            page.reload()
            expect(page.get_by_label('保留天数', exact=True)).to_have_value('14')
            field = page.get_by_label('保留天数', exact=True)
            for invalid in ('0', '3651', '1.5'):
                field.fill(invalid)
                expect(settings.get_by_role('button', name='保存设置', exact=True)).to_be_disabled()
            check(assertions, request(harness.client, '/api/recycle-bin/settings')['retentionDays'] == 14, '页面非法天数不能提交，已保存值不变')
            current = request(harness.client, '/api/recycle-bin/settings')
            request(harness.client, '/api/recycle-bin/settings', 'PUT', {'retentionDays': 15, 'revision': current['revision']})
            field.fill('16')
            settings.get_by_role('button', name='保存设置', exact=True).click()
            expect(field).to_have_value('15')
            expect(settings.get_by_role('alert')).to_contain_text('已重新读取')
            check(assertions, request(harness.client, '/api/recycle-bin/settings')['retentionDays'] == 15, '真实409冲突先读回服务器配置，不覆盖其他页面保存值')
            field.fill('14')
            settings.get_by_role('button', name='保存设置', exact=True).click()
            expect(settings.get_by_role('status')).to_contain_text('已保存')
            page.route('**/api/recycle-bin/settings', lambda route: route.fulfill(status=500, json={'error': '隔离读取失败'}))
            settings.get_by_role('button', name='读取已保存配置', exact=True).click()
            expect(settings.get_by_role('alert')).to_contain_text('读取配置失败')
            expect(field).to_be_disabled()
            page.unroute('**/api/recycle-bin/settings')
            settings.get_by_role('button', name='读取已保存配置', exact=True).click()
            expect(field).to_be_enabled()
            check(assertions, True, '页面读取失败显示错误并停用编辑，重新读取后恢复')
            for width in (375, 768, 1024, 1440):
                for theme in ('light', 'dark'):
                    page.set_viewport_size({'width': width, 'height': 1000})
                    page.evaluate('(theme) => document.documentElement.dataset.theme = theme', theme)
                    check(assertions, page.evaluate('document.documentElement.scrollWidth <= innerWidth'), str(width) + 'px ' + theme + '设置页无水平溢出')
                    page.screenshot(path=str(root / ('settings-' + str(width) + '-' + theme + '.png')), full_page=True, animations='disabled')
            page.screenshot(path=str(root / 'settings.png'), full_page=True, animations='disabled')
            page.goto(harness.client.base + '/#recycle-bin')
            expect(page.get_by_role('heading', name='已删除的内容')).to_be_visible()
            expect(page.get_by_label('保留天数', exact=True)).to_have_value('14')
            expect(page.get_by_label('保留天数', exact=True)).to_be_enabled()
            page.screenshot(path=str(root / 'recycle-bin.png'), full_page=True, animations='disabled')
            check(assertions, True, '回收站页面读取同一配置并显示真实空状态')
            page.set_viewport_size({'width': 1440, 'height': 1000})
            page.goto(harness.client.base + '/#novel')
            page.get_by_role('button', name='restore', exact=True).click()
            page.get_by_role('button', name='移入回收站', exact=True).click()
            dialog = page.get_by_role('dialog', name='移入回收站', exact=True)
            expect(dialog.get_by_role('button', name='取消', exact=True)).to_be_focused()
            page.keyboard.press('Escape')
            expect(page.get_by_role('button', name='移入回收站', exact=True)).to_be_focused()
            check(assertions, (harness.root / 'media/books/restore.txt').is_file(), '删除确认默认聚焦取消，Escape取消保留源文件并恢复焦点')
            page.get_by_role('button', name='移入回收站', exact=True).click()
            dialog.get_by_role('button', name='确认移入回收站', exact=True).click()
            expect(dialog).not_to_be_visible()
            check(assertions, not (harness.root / 'media/books/restore.txt').exists(), '详情确认通过真实接口将源文件移走')
            page.goto(harness.client.base + '/#recycle-bin')
            restore_button = page.get_by_role('button', name='恢复到原位置：restore', exact=True)
            expect(restore_button).to_be_enabled()
            expect(page.get_by_label('保留天数', exact=True)).to_be_enabled()
            for width in (375, 768, 1024, 1440):
                for theme in ('light', 'dark'):
                    page.set_viewport_size({'width': width, 'height': 1000})
                    page.evaluate('(theme) => document.documentElement.dataset.theme = theme', theme)
                    check(assertions, page.evaluate('document.documentElement.scrollWidth <= innerWidth'), str(width) + 'px ' + theme + '非空回收站无水平溢出')
                    page.screenshot(path=str(root / ('recycle-' + str(width) + '-' + theme + '.png')), full_page=True, animations='disabled')
            source: Path = harness.root / 'media/books/restore.txt'
            source.write_bytes(b'conflict-browser')
            restore_button.click()
            expect(page.get_by_role('alert')).to_contain_text('原位置已被占用')
            check(assertions, source.read_bytes() == b'conflict-browser', '页面恢复冲突展示实际错误且不覆盖同名文件')
            source.unlink()
            restore_button.click()
            expect(page.get_by_role('heading', name='回收站为空', exact=True)).to_be_visible()
            check(assertions, source.is_file(), '页面重试恢复后真实文件回到原位置')
            page.goto(harness.client.base + '/#novel')
            page.get_by_role('button', name='restore', exact=True).click()
            page.get_by_role('button', name='移入回收站', exact=True).click()
            page.get_by_role('button', name='确认移入回收站', exact=True).click()
            expect(page.get_by_role('dialog')).not_to_be_visible()
            page.goto(harness.client.base + '/#recycle-bin')
            clear_button = page.get_by_role('button', name='清空回收站', exact=True)
            expect(clear_button).to_be_enabled()
            clear_button.click()
            page.keyboard.press('Escape')
            check(assertions, request(harness.client, '/api/recycle-bin')['total'] == 1, '清空二次确认可由键盘取消且回收条目不变')
            bin_path: Path = source.parent / '.qiku-recycle-bin'
            disconnected: Path = source.parent / '.browser-disconnected-bin'
            bin_path.rename(disconnected)
            try:
                clear_button.click()
                page.get_by_role('button', name='确认永久删除', exact=True).click()
                expect(page.get_by_role('alert')).to_contain_text('1 项未清除')
            finally:
                disconnected.rename(bin_path)
            check(assertions, request(harness.client, '/api/recycle-bin')['total'] == 1, '页面清空失败如实显示数量并保留可重试记录')
            clear_button.click()
            page.get_by_role('button', name='确认永久删除', exact=True).click()
            expect(page.get_by_role('heading', name='回收站为空', exact=True)).to_be_visible()
            check(assertions, not source.exists() and request(harness.client, '/api/recycle-bin')['total'] == 0, '页面确认清空实际永久删除内容并显示空状态')
            viewer_password: str = generate_password()
            request(harness.client, '/api/users', 'POST', {'username': 'recycle-browser-viewer', 'password': viewer_password, 'role': 'viewer', 'libraryIds': []}, 201)
            viewer_context = browser.new_context()
            try:
                viewer_page = viewer_context.new_page()
                viewer_page.goto(harness.client.base)
                viewer_page.get_by_label('用户名', exact=True).fill('recycle-browser-viewer')
                viewer_page.get_by_label('密码', exact=True).fill(viewer_password)
                viewer_page.get_by_role('button', name='进入内容空间', exact=True).click()
                expect(viewer_page.get_by_role('heading', name='尚未分配媒体库', exact=True)).to_be_visible()
                viewer_page.goto(harness.client.base + '/#settings')
                expect(viewer_page.get_by_role('heading', name='账号安全', exact=True)).to_be_visible()
                expect(viewer_page.get_by_role('region', name='回收站设置', exact=True)).not_to_be_visible()
                expect(viewer_page.get_by_role('button', name='回收站', exact=True)).not_to_be_visible()
                check(assertions, True, '普通成员实际页面不展示回收站管理及保留期限配置')
            finally:
                viewer_context.close()
            page.close()
        finally:
            browser.close()


def main() -> None:
    """绑定明确产物和全新隔离根，记录实际通过证据并始终回收自有进程。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', required=True, type=Path, help='本次构建主服务路径，仅启动自有回环实例')
    parser.add_argument('--root', help='仓库.runtime/verify下尚不存在的证据根')
    parser.add_argument('--browser', type=Path, help='可选本机Chromium浏览器路径，指定后额外运行真实页面验收')
    parser.add_argument('--web-dir', type=Path, default=Path('web/dist'), help='与本次服务配套的前端构建目录')
    args = parser.parse_args()
    binary: Path = args.binary.resolve()
    if not binary.is_file():
        parser.error('主程序产物不存在')
    root: Path = new_run_root(args.root, 'recycle')
    assertions: list[str] = []
    harness: AccountHarness = AccountHarness(binary, root / 'application', assertions)
    password: str = generate_password()
    passed: bool = False
    cleanup_failed: bool = False
    try:
        if args.browser:
            shutil.copytree(args.web_dir.resolve(), harness.root / 'web', dirs_exist_ok=True)
        harness.start()
        request(harness.client, '/api/setup', 'POST', {'username': 'recycle-admin', 'password': password}, 201)
        verify_api(harness, assertions)
        verify_managed_api(harness, assertions)
        if args.browser:
            verify_browser(harness, assertions, password, args.browser.resolve(), root)
        passed = True
    finally:
        try:
            harness.stop()
        except BaseException:
            cleanup_failed = True
            raise
        finally:
            write_json(root / 'assertions.json', assertions)
            write_json(root / 'result.json', {'passed': passed and not cleanup_failed, 'assertions': len(assertions), 'artifact': file_identity(binary), 'targetNAS': False, 'browser': bool(args.browser), 'cleanupFailed': cleanup_failed, 'limits': ['真实Windows隔离实例，不代表NAS/Linux实机或跨挂载验收', '进程回收不是优雅停服证据；重启场景由独立夹具状态触发', '受管下载使用归档历史账本，不连接真实qB引擎；采集使用隔离发布产物，不连接远程执行端']})
    print('回收站验证通过：' + str(len(assertions)) + '项，证据：' + str(root), flush=True)


if __name__ == '__main__':
    from project_env import run_cli

    try:
        raise SystemExit(run_cli(main))
    except Exception as error:
        # 浏览器异常可能携带表单值；只输出类型及源码行号，不打印原始调用日志。
        locations: str = ','.join(str(frame.lineno) for frame in traceback.extract_tb(error.__traceback__))
        print('回收站验证失败：' + type(error).__name__ + '；源码行号=' + locations, file=sys.stderr, flush=True)
        raise SystemExit(1)
