"""用真实隔离服务、可解码媒体及受控qB协议验证剧集下载、入库与观看状态。"""

from __future__ import annotations

import argparse
from contextlib import closing
import json
from pathlib import Path
import secrets
import shutil
import sqlite3
import subprocess
import sys
import time
from typing import Any
from urllib.parse import urlencode
import urllib.error
import urllib.request

from verify import Client, generate_password
from verify_account_offline import run_cli as account_cli, snapshot
from verify_baseline import clean_environment, file_identity, new_run_root, source_identity, write_json
from verify_downloads import Fixture, Harness
from verify_recycle import check, request
from verify_uploads import UploadHarness, frozen_schema10, rejected_start
from verify_torrent_search import FakeTorznab
from verify_schema import CURRENT_SCHEMA_VERSION


class SeriesHarness(Harness):
    """复用真实下载协调器与受控引擎，避免继承用户应用环境。"""

    def __init__(self, binary: Path, root: Path) -> None:
        """绑定本轮独立目录、回环服务与固定的现有前端产物。"""
        super().__init__(binary, root)
        inherited: dict[str, str] = self.env  # 只从父夹具保留明确拥有的配置键。
        keys: tuple[str, ...] = ('NAS_ADDR', 'NAS_DATA_DIR', 'NAS_MEDIA_ROOTS', 'NAS_WEB_DIR', 'NAS_SCAN_INTERVAL_MINUTES', 'NAS_MIN_FREE_MB', 'NAS_DOWNLOAD_ENABLED', 'NAS_DOWNLOAD_ROOT', 'NAS_DOWNLOAD_ENGINE_ROOT', 'NAS_DOWNLOAD_QB_URL', 'NAS_DOWNLOAD_QB_USERNAME', 'NAS_DOWNLOAD_QB_PASSWORD_FILE', 'NAS_DOWNLOAD_MIN_FREE_GB')
        self.env = clean_environment()
        self.env.update({key: inherited[key] for key in keys})
        self.env['NAS_COOKIE_SECURE'] = 'false'  # 仅本轮回环HTTP允许普通Cookie。


def make_clip(path: Path, seconds: int = 4) -> bytes:
    """生成含实际H264/AAC数据的短视频，避免用扩展名占位证明可播放。"""
    ffmpeg: str | None = shutil.which('ffmpeg')
    if not ffmpeg:
        raise RuntimeError('剧集验收需要已安装FFmpeg')
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([ffmpeg, '-hide_banner', '-loglevel', 'error', '-f', 'lavfi', '-i', 'testsrc2=size=160x120:rate=12', '-f', 'lavfi', '-i', 'sine=frequency=440:sample_rate=44100', '-t', str(seconds), '-c:v', 'libx264', '-preset', 'ultrafast', '-g', '12', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-movflags', '+faststart', str(path)], capture_output=True, check=True, timeout=30)
    return path.read_bytes()


def scan(harness: SeriesHarness, library_id: int) -> None:
    """等待指定真实扫描完成，不以排队成功代替索引覆盖。"""
    result: dict[str, Any] = request(harness.client, '/api/libraries/' + str(library_id) + '/scan', 'POST', {}, 202)
    job_id: int = int(result['job']['id'])
    deadline: float = time.monotonic() + 60
    while time.monotonic() < deadline:
        jobs: list[dict[str, Any]] = request(harness.client, '/api/jobs')['jobs']
        current: dict[str, Any] | None = next((job for job in jobs if job['id'] == job_id), None)
        if current and current['status'] == 'completed':
            return
        if current and current['status'] in ('failed', 'cancelled'):
            raise AssertionError('剧集夹具真实扫描未完成')
        time.sleep(.1)
    raise AssertionError('剧集夹具真实扫描超时')


def all_items(client: Client, library_id: int) -> list[dict[str, Any]]:
    """按服务端分页读取全部实际视频索引。"""
    rows: list[dict[str, Any]] = []
    page: int = 1
    while page <= 10:
        result: dict[str, Any] = request(client, '/api/items?libraryId=' + str(library_id) + '&pageSize=96&page=' + str(page))
        rows.extend(result['items'])
        if len(rows) >= result['total']:
            return rows
        page += 1
    raise AssertionError('剧集夹具条目超过有界验证预算')


def register_library(harness: SeriesHarness, directory: Path, name: str) -> int:
    """登记本轮普通视频目录并确认扫描事实。"""
    row: dict[str, Any] = request(harness.client, '/api/libraries', 'POST', {'name': name, 'type': 'video', 'path': str(directory)}, 201)
    library_id: int = int(row['library']['id'])
    scan(harness, library_id)
    return library_id


def local_fixture(harness: SeriesHarness, payload: bytes, many: bool = True) -> dict[str, Any]:
    """构造多季、目录、歧义、不同版本和普通电影的真实源文件。"""
    directory: Path = harness.root / 'media' / 'series'
    files: list[str] = ['本地剧场.S01E01.mp4', '本地剧场.S01E02.mp4', '本地剧场.S02E01.mp4', '本地剧场.S02E01.1080p.mp4', '目录剧场/Season 03/第02集.mp4', '普通电影.2026.1080p.mp4', '歧义剧场.S01E01-E02.mp4']
    if many:
        files += ['长篇剧场.S01E' + str(number).zfill(3) + '.mp4' for number in range(1, 102)]
    for name in files:
        target: Path = directory / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(payload)
    library_id: int = register_library(harness, directory, '剧集实际验证库')
    items: list[dict[str, Any]] = all_items(harness.client, library_id)
    return {'libraryId': library_id, 'directory': directory, 'items': {item['relativePath']: item for item in items}}


def search_episodes(client: Client, series_id: int, keyword: str, expected: int = 200, **filters: int) -> dict[str, Any]:
    """走真实剧集详情接口，附带关键字和可选有界分页/季号条件。"""
    return request(client, f'/api/video-series/{series_id}?' + urlencode({'q': keyword, **filters}), expected=expected)


def verify_local(harness: SeriesHarness, data: dict[str, Any], evidence: list[str]) -> None:
    """验证自动归组、分页、人工纠错、相邻集、缺失及重扫持久性。"""
    admin: Client = harness.client
    items: dict[str, dict[str, Any]] = data['items']
    first: dict[str, Any] = items['本地剧场.S01E01.mp4']
    second: dict[str, Any] = items['本地剧场.S01E02.mp4']
    last: dict[str, Any] = items['本地剧场.S02E01.mp4']
    series_id: int = first['episode']['seriesId']
    check(evidence, all(items[name]['episode']['seriesId'] == series_id for name in ('本地剧场.S01E01.mp4', '本地剧场.S01E02.mp4', '本地剧场.S02E01.mp4', '本地剧场.S02E01.1080p.mp4')), '明确SxxExx命名自动归入同一剧集并保留同集多个文件版本')
    check(evidence, items['普通电影.2026.1080p.mp4']['episode'] is None and items['歧义剧场.S01E01-E02.mp4']['episode'] is None, '电影年份画质及多集歧义文件保持普通视频')
    directory_episode: dict[str, Any] | None = items['目录剧场/Season 03/第02集.mp4']['episode']
    check(evidence, bool(directory_episode and directory_episode['seriesTitle'] == '目录剧场' and directory_episode['seasonNumber'] == 3 and directory_episode['episodeNumber'] == 2), '明确季目录与中文集号共同识别剧名季号集号')
    detail: dict[str, Any] = request(admin, '/api/video-series/' + str(series_id))
    check(evidence, detail['total'] == 4 and [(row['seasonNumber'], row['episodeCount']) for row in detail['seasons']] == [(1, 2), (2, 2)], '剧集详情按季集自然排序且季计数来自实际可见视频')
    search_first: dict[str, Any] = search_episodes(admin, series_id, 'E01', pageSize=2)
    search_next: dict[str, Any] = search_episodes(admin, series_id, 'E01', pageSize=2, page=2)
    combined = search_first['items'] + search_next['items']
    check(evidence, search_first['total'] == search_next['total'] == 3 and search_first['seasons'] == detail['seasons'] and [(item['episode']['seasonNumber'], item['id']) for item in combined] == [(1, first['id'])] + sorted((2, items[name]['id']) for name in ('本地剧场.S02E01.mp4', '本地剧场.S02E01.1080p.mp4')), '按集号跨季搜索先过滤再分页，匹配总数一致且同集版本按原顺序保留')
    search_coordinate: dict[str, Any] = search_episodes(admin, series_id, '  第 2 季 · 第 1 集  ')
    check(evidence, search_coordinate['total'] == 2 and search_coordinate['items'] == search_episodes(admin, series_id, 's02e01')['items'] and search_episodes(admin, series_id, 'S02')['items'] == search_coordinate['items'] and search_episodes(admin, series_id, 'E01', seasonNumber=1)['total'] == 1, '支持中英文季集号、单独季号以及显式季过滤的交集')
    search_file: dict[str, Any] = search_episodes(admin, series_id, '1080p.MP4')
    check(evidence, [item['id'] for item in search_file['items']] == [items['本地剧场.S02E01.1080p.mp4']['id']] and search_episodes(admin, series_id, '%')['total'] == 0 and search_episodes(admin, directory_episode['seriesId'], '目录剧场/Season')['total'] == 0, '按不区分ASCII大小写的文件名字面子串检索，不匹配父目录或通配符')
    search_episodes(admin, series_id, '字' * 101, expected=400)
    request(admin, '/api/video-series/' + str(series_id) + '?q=one&q=two', expected=400)
    check(evidence, True, '严格拒绝超出300字节和重复的分集搜索参数')
    next_result: dict[str, Any] = request(admin, '/api/items/' + str(second['id']) + '/episode')
    last_result: dict[str, Any] = request(admin, '/api/items/' + str(last['id']) + '/episode')
    check(evidence, next_result['previousItemId'] == first['id'] and next_result['nextItemId'] in (last['id'], items['本地剧场.S02E01.1080p.mp4']['id']) and last_result['nextItemId'] is None, '相邻集跨季查询且末集不循环到其他版本或第一集')
    long_first: dict[str, Any] = items['长篇剧场.S01E001.mp4']
    long_id: int = long_first['episode']['seriesId']
    page1: dict[str, Any] = request(admin, '/api/video-series/' + str(long_id) + '?pageSize=96')
    page2: dict[str, Any] = request(admin, '/api/video-series/' + str(long_id) + '?pageSize=96&page=2')
    boundary: dict[str, Any] = request(admin, '/api/items/' + str(items['长篇剧场.S01E096.mp4']['id']) + '/episode')
    check(evidence, page1['total'] == page2['total'] == 101 and len(page1['items']) == 96 and len(page2['items']) == 5 and boundary['nextItemId'] == items['长篇剧场.S01E097.mp4']['id'], '101集分页完整无截断且下一集可以跨越当前列表页面')
    request(admin, '/api/items/' + str(first['id']) + '/progress', 'PUT', {'position': 1.25, 'total': 4, 'locator': ''})
    request(admin, '/api/items/' + str(first['id']) + '/favorite', 'POST', {'favorite': True})
    corrected: dict[str, Any] = request(admin, '/api/items/' + str(second['id']) + '/episode', 'PUT', {'seriesTitle': '人工修正剧场', 'seasonNumber': 0, 'episodeNumber': 9, 'episodeTitle': '特别篇'})['item']
    check(evidence, [item['id'] for item in search_episodes(admin, corrected['episode']['seriesId'], '特别篇')['items']] == [second['id']] and [item['id'] for item in search_episodes(admin, corrected['episode']['seriesId'], 'S00E09')['items']] == [second['id']] and [item['id'] for item in search_episodes(admin, corrected['episode']['seriesId'], '特别篇 · 第 9 集')['items']] == [second['id']], '分集补充标题和人工修正的特别篇季集号均可检索，不依赖原文件坐标')
    detached: dict[str, Any] = request(admin, '/api/items/' + str(last['id']) + '/episode', 'DELETE')['item']
    scan(harness, data['libraryId'])
    corrected_now: dict[str, Any] = request(admin, '/api/items/' + str(second['id']))['item']
    detached_now: dict[str, Any] = request(admin, '/api/items/' + str(last['id']))['item']
    original_now: dict[str, Any] = request(admin, '/api/items/' + str(first['id']))['item']
    check(evidence, corrected['episode'] == corrected_now['episode'] and corrected_now['episode']['metadataSource'] == 'manual' and detached['episode'] is None and detached_now['episode'] is None, '人工修正与人工排除跨重扫持久保留')
    check(evidence, original_now['favorite'] and original_now['progress']['position'] == 1.25 and len(all_items(admin, data['libraryId'])) == len(items), '重复扫描不增加视频并保留逐集收藏及独立进度')
    current_series: dict[str, Any] = request(admin, '/api/video-series/' + str(series_id))['series']
    renamed: dict[str, Any] = request(admin, '/api/video-series/' + str(series_id), 'PATCH', {'title': '已改名的本地剧场', 'revision': current_series['revision']})['series']
    request(admin, '/api/video-series/' + str(series_id), 'PATCH', {'title': '迟到改名', 'revision': current_series['revision']}, 409)
    scan(harness, data['libraryId'])
    check(evidence, request(admin, '/api/items/' + str(first['id']))['item']['episode']['seriesTitle'] == renamed['title'], '整剧改名拒绝旧修订且重扫不会改回文件名剧名')
    hidden_id: int = items['本地剧场.S02E01.1080p.mp4']['id']
    request(admin, '/api/items/' + str(hidden_id), 'DELETE')
    check(evidence, request(admin, '/api/items/' + str(first['id']) + '/episode')['nextItemId'] is None and request(admin, '/api/video-series/' + str(series_id))['series']['episodeCount'] == 1, '回收的分集不计入剧集数量和下一集导航')
    check(evidence, search_episodes(admin, series_id, '1080p')['total'] == 0, '回收文件即使名称命中也不会出现在分集搜索结果及总数')
    entry: dict[str, Any] = request(admin, '/api/recycle-bin')['entries'][0]
    request(admin, '/api/recycle-bin/' + str(entry['id']) + '/restore', 'POST', {})
    check(evidence, request(admin, '/api/items/' + str(first['id']) + '/episode')['nextItemId'] == hidden_id, '恢复原文件后原剧集关联重新可见')
    missing_path: Path = data['directory'] / '本地剧场.S02E01.1080p.mp4'
    missing_path.unlink()
    scan(harness, data['libraryId'])
    check(evidence, request(admin, '/api/items/' + str(first['id']) + '/episode')['nextItemId'] is None, '成功扫描确认缺失的视频不再参与自动下一集')
    check(evidence, search_episodes(admin, series_id, '1080p')['total'] == 0, '重新扫描确认缺失后分集搜索不返回该文件')
    data['seriesId'] = series_id
    data['firstId'] = first['id']


def verify_acl(harness: SeriesHarness, data: dict[str, Any], evidence: list[str]) -> None:
    """验证匿名、只读成员、同名跨库隔离和实时撤销授权。"""
    admin: Client = harness.client
    anonymous: Client = Client(admin.base)
    request(anonymous, '/api/video-series', expected=401)
    password: str = generate_password()
    user: dict[str, Any] = request(admin, '/api/users', 'POST', {'username': 'series-viewer', 'password': password, 'role': 'viewer', 'libraryIds': [data['libraryId']]}, 201)['user']
    viewer: Client = Client(admin.base)
    request(viewer, '/api/login', 'POST', {'username': 'series-viewer', 'password': password})
    check(evidence, request(viewer, '/api/video-series')['total'] >= 1 and request(viewer, '/api/video-series/' + str(data['seriesId']))['items'], '授权成员可读取剧集目录和真实分集，匿名请求被拒绝')
    search_episodes(anonymous, data['seriesId'], 'S01E01', expected=401)
    check(evidence, [item['id'] for item in search_episodes(viewer, data['seriesId'], 'S01E01')['items']] == [data['firstId']], '获授权成员可搜索原分集，匿名搜索返回401')
    request(viewer, '/api/items/' + str(data['firstId']) + '/episode', 'DELETE', expected=403)
    request(viewer, '/api/items/' + str(data['firstId']) + '/episode', 'PUT', {'seriesTitle': '越权剧集', 'seasonNumber': 1, 'episodeNumber': 1, 'episodeTitle': ''}, 403)
    revoked: dict[str, Any] = request(admin, '/api/users/' + str(user['id']), 'PATCH', {'username': user['username'], 'role': 'viewer', 'disabled': False, 'libraryIds': [], 'revision': user['revision']})['user']
    request(viewer, '/api/login', 'POST', {'username': 'series-viewer', 'password': password})
    request(viewer, '/api/video-series/' + str(data['seriesId']), expected=404)
    search_episodes(viewer, data['seriesId'], 'S01E01', expected=404)
    request(viewer, '/api/items/' + str(data['firstId']) + '/episode', expected=404)
    check(evidence, request(viewer, '/api/video-series')['total'] == 0, '撤销授权后剧名、封面、计数、分集搜索与相邻集均不泄露，成员不能改公共归属')
    directory: Path = harness.root / 'media' / 'other'
    directory.mkdir()
    source: Path = data['directory'] / '本地剧场.S01E01.mp4'
    shutil.copyfile(source, directory / '本地剧场.S01E01.mp4')
    other_id: int = register_library(harness, directory, '同名跨库验证')
    other: dict[str, Any] = all_items(admin, other_id)[0]
    check(evidence, other['episode']['seriesId'] != data['seriesId'], '不同媒体库中的同名剧集拥有独立编号和成员')
    for route in ('/api/video-series?page=0', '/api/video-series?pageSize=1000', '/api/video-series?libraryId=bad', '/api/video-series/' + str(data['seriesId']) + '?seasonNumber=-1'):
        request(admin, route, expected=400)
    request(admin, '/api/items/' + str(data['firstId']) + '/episode', 'PUT', {'seriesTitle': '错误', 'seasonNumber': 1000, 'episodeNumber': 1, 'episodeTitle': ''}, 400)
    check(evidence, True, '非法分页、库编号、季号及越界分集元数据均明确拒绝')
    request(admin, '/api/users/' + str(user['id']), 'PATCH', {'username': user['username'], 'role': 'viewer', 'disabled': False, 'libraryIds': [data['libraryId']], 'revision': revoked['revision']})


def add_series_download(harness: SeriesHarness, fixture: Fixture, title: str, season: int, request_id: str | None = None) -> tuple[dict[str, Any], dict[str, Any]]:
    """从正式磁力添加入口冻结剧集意图并等待文件选择清单。"""
    body: dict[str, Any] = {'requestId': request_id or secrets.token_hex(16), 'magnet': fixture.magnet(), 'contentType': 'video', 'createLibrary': True, 'series': {'title': title, 'seasonNumber': season}}
    result: dict[str, Any] = request(harness.client, '/api/downloads', 'POST', body, 202)
    task: dict[str, Any] = harness.wait_task(result['download']['id'], lambda row: row['state'] == 'awaiting_selection')
    return task, body


def verify_download(harness: SeriesHarness, payload: bytes, evidence: list[str]) -> dict[str, Any]:
    """通过受控qB协议推进真实发布和扫描，精确核对选集、字节与幂等。"""
    admin: Client = harness.client
    fixture: Fixture = harness.engine.register(Fixture('下载剧集包', [('原名.S01E01.mp4', payload), ('原名.S01E02.mp4', payload), ('原名.S01E03.mp4', payload)]))
    task, body = add_series_download(harness, fixture, '下载剧场', 4)
    repeated: dict[str, Any] = request(admin, '/api/downloads', 'POST', body, 202)['download']
    request(admin, '/api/downloads', 'POST', dict(body, series={'title': '变更剧名', 'seasonNumber': 4}), 409)
    check(evidence, repeated['id'] == task['id'] and task['series'] == {'title': '下载剧场', 'seasonNumber': 4}, '下载归组意图持久回显，原UUID重试幂等且变更元数据拒绝')
    harness.select(task, [0, 1])
    harness.wait_task(task['id'], lambda row: row['state'] == 'downloading')
    check(evidence, request(admin, '/api/downloads/' + task['id'] + '/items')['items'] == [], '完成前尚无可播放分集，不以任务受理冒充已入库')
    harness.engine.complete(fixture.hash)
    imported: dict[str, Any] = harness.wait_task(task['id'], lambda row: row['importState'] == 'imported', timeout=75)
    items: list[dict[str, Any]] = request(admin, '/api/downloads/' + task['id'] + '/items')['items']
    check(evidence, imported['ready'] and len(items) == 2 and all(item['episode']['seriesTitle'] == '下载剧场' and item['episode']['seasonNumber'] == 4 for item in items) and sorted(item['episode']['episodeNumber'] for item in items) == [1, 2], '所选两集完成下载发布和真实扫描，使用冻结剧名季号且不泄露未选第三集')
    first: dict[str, Any] = min(items, key=lambda row: row['episode']['episodeNumber'])
    series_id: int = first['episode']['seriesId']
    check(evidence, search_episodes(admin, series_id, '原名')['total'] == 2 and search_episodes(admin, series_id, 'S04E03')['total'] == 0, '真实受控下载发布后的搜索只返回所选入库分集，不返回未选第三集')
    code, headers, content = admin.request('/api/items/' + str(first['id']) + '/file', headers={'Range': 'bytes=16-143'})
    check(evidence, code == 206 and content == payload[16:144] and headers['Content-Range'].startswith('bytes 16-143/'), '下载入库后的原播放接口支持精确视频Range字节')
    request(admin, '/api/items/' + str(first['id']) + '/progress', 'PUT', {'position': 1.5, 'total': 4, 'locator': ''})
    harness.stop()
    harness.start()
    replay: dict[str, Any] = request(admin, '/api/downloads', 'POST', body, 202)['download']
    check(evidence, replay['id'] == task['id'] and request(admin, '/api/items/' + str(first['id']))['item']['progress']['position'] == 1.5, '实际重启后任务剧集意图、分集关联与独立播放进度保留')
    # 在隔离账本中暂时撤销已索引任务的发布事实，验证不是仅靠扫描最终清理。
    with closing(sqlite3.connect(harness.root / 'data' / 'library.db', timeout=10)) as db:
        with db:
            db.execute('UPDATE downloads SET ready=0 WHERE id=?', (task['id'],))
        try:
            search_episodes(admin, series_id, '原名', expected=404)
        finally:
            with db:
                db.execute('UPDATE downloads SET ready=1 WHERE id=?', (task['id'],))
    check(evidence, search_episodes(admin, series_id, '原名')['total'] == 2, '受控撤销持久发布状态后搜索立即拒绝已索引文件，恢复发布后重新可查')
    return {'task': imported, 'items': items, 'firstId': first['id'], 'seriesId': first['episode']['seriesId']}


def verify_snapshot(harness: SeriesHarness, root: Path, evidence: list[str]) -> None:
    """下载正式快照并执行显式离线改密，逐行比较所有非账号业务域。"""
    code, _, payload = harness.client.request('/api/backup')
    check(evidence, code == 200 and payload.startswith(b'SQLite format 3\x00'), '实际当前头快照通过服务端完整结构检查')
    target: Path = root / 'snapshot.db'
    target.write_bytes(payload)
    with closing(sqlite3.connect(target)) as db:
        check(evidence, db.execute('PRAGMA user_version').fetchone()[0] == CURRENT_SCHEMA_VERSION and db.execute('PRAGMA integrity_check').fetchone()[0] == 'ok' and db.execute('SELECT count(*) FROM video_episodes').fetchone()[0] > 0 and db.execute('SELECT count(*) FROM video_download_series').fetchone()[0] > 0, '快照保留非空剧集分集与下载绑定并通过SQLite完整性检查')
    harness.stop()
    database: Path = harness.root / 'data/library.db'
    before = snapshot(database)
    password: str = generate_password()
    result, _, _ = account_cli(harness.binary, ['account', 'reset-password', '--data-dir', str(database.parent), '--password-stdin'], password.encode(), [password.encode()], root / 'offline.log')
    after = snapshot(database)
    check(evidence, result == 0 and before[:2] == after[:2] and all(before[2][name] == after[2][name] for name in before[2] if name not in ('users', 'sessions')), '当前头离线改密明确支持新结构并逐表保留全部非账号业务数据')
    harness.start()
    request(harness.client, '/api/login', 'POST', {'username': 'series-admin', 'password': password})
    check(evidence, request(harness.client, '/api/video-series')['total'] >= 1, '离线维护后新密码实际登录且剧集目录仍可读取')


def submit_torrent(harness: SeriesHarness, fixture: Fixture, request_id: str, series: dict[str, Any] | None, expected: int = 202) -> dict[str, Any]:
    """使用正式multipart协议核对剧集意图重试，不通过测试专用入口。"""
    boundary: str = 'series-' + secrets.token_hex(12)
    fields: dict[str, str] = {'requestId': request_id, 'contentType': 'video', 'createLibrary': 'true'}
    if series is not None:
        fields['series'] = json.dumps(series, ensure_ascii=False)
    body: bytes = b''.join(f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n'.encode() for key, value in fields.items())
    body += f'--{boundary}\r\nContent-Disposition: form-data; name="torrent"; filename="series.torrent"\r\nContent-Type: application/x-bittorrent\r\n\r\n'.encode() + fixture.torrent + f'\r\n--{boundary}--\r\n'.encode()
    message = urllib.request.Request(harness.base + '/api/downloads', data=body, headers={'Origin': harness.base, 'Content-Type': 'multipart/form-data; boundary=' + boundary}, method='POST')
    try:
        response = harness.client.opener.open(message, timeout=30)
    except urllib.error.HTTPError as error:
        response = error
    with response:
        if response.code != expected:
            raise AssertionError('剧集种子multipart状态错误：' + str(response.code))
        return json.loads(response.read(1024 * 1024))


def verify_acquisition_retries(harness: SeriesHarness, payload: bytes, evidence: list[str]) -> None:
    """验证种子与搜种持久幂等，实际重启清空搜索缓存后仍核对冻结意图。"""
    fixture: Fixture = harness.engine.register(Fixture('种子意图验证', [('源剧.S01E01.mp4', payload)]))
    request_id: str = secrets.token_hex(16)
    series: dict[str, Any] = {'title': '种子冻结剧集', 'seasonNumber': 6}
    first: dict[str, Any] = submit_torrent(harness, fixture, request_id, series)['download']
    repeated: dict[str, Any] = submit_torrent(harness, fixture, request_id, series)['download']
    submit_torrent(harness, fixture, request_id, {'title': '冲突剧集', 'seasonNumber': 6}, 409)
    submit_torrent(harness, fixture, request_id, None, 409)
    submit_torrent(harness, fixture, secrets.token_hex(16), {'title': '同种子冲突', 'seasonNumber': 6}, 409)
    check(evidence, first['id'] == repeated['id'] and repeated['series'] == series, '正式multipart种子相同UUID幂等，变更或删除剧集意图及同种子改归属明确409')
    fixtures: dict[str, Fixture] = {mode: harness.engine.register(Fixture('搜种剧集-' + mode, [('来源.S01E01.mp4', payload)])) for mode in ('magnet', 'torrent', 'redirectmagnet')}
    indexer: FakeTorznab = FakeTorznab(fixtures)
    try:
        source_file: Path = harness.root / 'series-sources.json'
        source_file.write_text(json.dumps({'sources': [{'id': 'main', 'name': '剧集受控索引', 'url': indexer.base + '/api/v2.0/indexers/main/results/torznab/api', 'apiKey': indexer.key}]}), encoding='utf-8')
        harness.stop()
        harness.env['NAS_TORRENT_SEARCH_ENABLED'] = 'true'
        harness.env['NAS_TORRENT_SEARCH_SOURCES_FILE'] = str(source_file)
        harness.start()
        bodies: list[dict[str, Any]] = []
        for mode in ('torrent', 'redirectmagnet'):
            results: list[dict[str, Any]] = request(harness.client, '/api/torrent-search', 'POST', {'query': mode, 'sourceId': 'main', 'category': 'all'})['results']
            body: dict[str, Any] = {'requestId': secrets.token_hex(16), 'searchResultId': results[0]['id'], 'contentType': 'video', 'createLibrary': True, 'series': {'title': '搜种冻结-' + mode, 'seasonNumber': 8}}
            accepted: dict[str, Any] = request(harness.client, '/api/downloads', 'POST', body, 202)['download']
            request(harness.client, '/api/downloads', 'POST', dict(body, series={'title': '冲突搜种', 'seasonNumber': 8}), 409)
            check(evidence, accepted['series'] == body['series'], '搜种' + mode + '受理时冻结剧集意图且拒绝变更后的相同UUID')
            bodies.append(dict(body, acceptedId=accepted['id']))
        downloads_before: int = indexer.downloads
        harness.stop()
        harness.start()
        for saved in bodies:
            body = {key: value for key, value in saved.items() if key != 'acceptedId'}
            replay: dict[str, Any] = request(harness.client, '/api/downloads', 'POST', body, 202)['download']
            request(harness.client, '/api/downloads', 'POST', dict(body, series={'title': '过期后改归属', 'seasonNumber': 8}), 409)
            if replay['id'] != saved['acceptedId']:
                raise AssertionError('重启后搜种幂等身份变化')
        check(evidence, indexer.downloads == downloads_before, '真实重启清空搜种缓存后原请求仍按持久意图幂等，不再取种且改归属拒绝')
    finally:
        harness.stop()
        harness.env.pop('NAS_TORRENT_SEARCH_ENABLED', None)
        harness.env.pop('NAS_TORRENT_SEARCH_SOURCES_FILE', None)
        indexer.close()
        harness.start()


def verify_migration(binary: Path, root: Path, evidence: list[str]) -> None:
    """从冻结历史DDL构造真实11并验证增量迁移、冲突回滚及未来头拒绝。"""
    repository: Path = Path(__file__).resolve().parent.parent
    import re
    for scenario in ('migration', 'conflict', 'future'):
        harness: UploadHarness = UploadHarness(binary, root / scenario, evidence)
        frozen_schema10(harness)
        source: str = (repository / 'internal/app/upload_models.go').read_text(encoding='utf-8')
        match = re.search(r'const schemaV11 = `([^`]*)`', source)
        if match is None:
            raise AssertionError('冻结schema11声明不存在')
        with closing(harness.database()) as db:
            db.executescript(match.group(1))
            db.execute('PRAGMA user_version=11')
            if scenario == 'conflict':
                db.execute('CREATE TABLE video_episodes(sentinel TEXT) STRICT')
                db.execute("INSERT INTO video_episodes VALUES('外来结构不可接管')")
            if scenario == 'future':
                db.execute('PRAGMA user_version=' + str(CURRENT_SCHEMA_VERSION + 1))
            db.commit()
        before = snapshot(harness.root / 'data/library.db')
        try:
            if scenario == 'migration':
                harness.start()
                after = snapshot(harness.root / 'data/library.db')
                check(evidence, after[0] == CURRENT_SCHEMA_VERSION and all(after[2][name] == rows for name, rows in before[2].items()), '真正冻结schema11升级当前头且所有历史业务行完整保留')
            else:
                refused: bool = rejected_start(harness)
                check(evidence, refused and snapshot(harness.root / 'data/library.db') == before, '迁移' + scenario + '：真实启动拒绝且原头结构与所有业务行完全不变')
        finally:
            harness.stop()


def cleanup(root: Path) -> None:
    """只清除本次归属已验证的隔离运行目录中的数据库和媒体。"""
    allowed: Path = (Path(__file__).resolve().parent.parent / '.runtime/verify').resolve()
    if not root.resolve().is_relative_to(allowed):
        raise RuntimeError('清理根不在本项目隔离目录')
    for name in ('application', 'migration', 'conflict', 'future'):
        directory: Path = root / name
        if directory.exists():
            if directory.is_symlink() or getattr(directory.lstat(), 'st_file_attributes', 0) & 1024:
                raise RuntimeError('清理目标不是本轮普通目录')
            for log in directory.rglob('*.log'):
                destination: Path = root / 'logs' / name / log.relative_to(directory)
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(log, destination)
            shutil.rmtree(directory)
    (root / 'snapshot.db').unlink(missing_ok=True)
    (root / 'clip.mp4').unlink(missing_ok=True)


def main() -> int:
    """绑定实际构建产物执行验收，保留精简证据并回收自有引擎和进程。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', required=True, type=Path, help='本轮Go主服务产物')
    parser.add_argument('--root', help='仓库.runtime/verify下尚不存在的隔离目录')
    parser.add_argument('--evidence-dir', type=Path, help='可选的精简验收证据目录')
    args = parser.parse_args()
    binary: Path = args.binary.resolve()
    root: Path = new_run_root(args.root, 'video-series')
    evidence: list[str] = []  # 只保存本轮实际完成的固定中文断言。
    harness: SeriesHarness = SeriesHarness(binary, root / 'application')
    passed: bool = False  # 只有全部实际场景通过才标记成功。
    application_started: bool = False  # 实际就绪后才记录真实服务已启动。
    media_generated: bool = False  # 实际生成成功后才记录真实媒体输入。
    try:
        payload: bytes = make_clip(root / 'clip.mp4')
        media_generated = True
        harness.start()
        application_started = True
        request(harness.client, '/api/setup', 'POST', {'username': 'series-admin', 'password': generate_password()}, 201)
        data: dict[str, Any] = local_fixture(harness, payload)
        verify_local(harness, data, evidence)
        verify_acl(harness, data, evidence)
        verify_download(harness, payload, evidence)
        verify_acquisition_retries(harness, payload, evidence)
        verify_snapshot(harness, root, evidence)
        verify_migration(binary, root, evidence)
        passed = True
    finally:
        harness.stop()
        harness.engine.close()
        result: dict[str, Any] = {'passed': passed, 'assertions': len(evidence), 'artifact': file_identity(binary), 'source': source_identity(), 'schemaVersion': CURRENT_SCHEMA_VERSION, 'realApplication': application_started, 'realMedia': media_generated, 'controlledQBProtocol': any(label.startswith('所选两集完成下载') for label in evidence), 'realBTPeers': False, 'targetNAS': False, 'runRoot': str(root), 'limits': ['qB由受控协议服务推进，不代表真实公网BT传输', '实际短H264/AAC证明解码输入，不代表长电影吞吐', '本地Windows回环验收，不代替NAS或远程部署']}
        write_json(root / 'result.json', result)
        write_json(root / 'assertions.json', evidence)
        if args.evidence_dir:
            args.evidence_dir.mkdir(parents=True, exist_ok=True)
            write_json(args.evidence_dir / 'series-api-result.json', result)
            write_json(args.evidence_dir / 'series-api-assertions.json', evidence)
        cleanup(root)
    print('视频剧集实际接口验收通过：' + str(len(evidence)) + '项', flush=True)
    return 0


if __name__ == '__main__':
    from project_env import run_cli

    raise SystemExit(run_cli(main))
