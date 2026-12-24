"""以真实应用、worker和生成的图片验证下载章节自动漫集；不访问真实站点。"""

from __future__ import annotations

import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import sys
import time
import traceback
from typing import Any
from urllib.parse import urlencode
import uuid

import verify_jmcomic
from project_env import ROOT
from verify import Client, generate_password, make_png
from verify_account import AccountHarness, LEGACY_PASSWORDS
from verify_account_offline import run_cli as account_cli, snapshot
from verify_baseline import clean_environment, file_identity, new_run_root, source_identity, write_json
from verify_jmcomic import JMComicHarness
from verify_recycle import request
from verify_schema import CURRENT_SCHEMA_VERSION, create_legacy_database


SERIES_DIRECTORY: str = r'''
    if albumID == "2001" || albumID == "2002" {
        return []chapterInfo{{"11","起始章节",3},{"12","中间章节独特词",3},{"13","结束章节",3}}
    }
    if albumID == "2010" || albumID == "2011" {
        count := 10
        if albumID == "2011" { count = 101 }
        directory := []chapterInfo{}
        for number := 1; number <= count; number++ {
            directory = append(directory,chapterInfo{fmt.Sprintf("%d",1000+number),fmt.Sprintf("长篇第%d章",number),2})
        }
        return directory
    }
'''  # 本轮临时桥接样例追加目录，不修改现有JMComic回归源。


class ComicSeriesHarness(JMComicHarness):
    """使用原下载发布链路准备可继续复用的漫集验收场景。"""

    def __init__(self, args: argparse.Namespace, root: Path) -> None:
        """只在生成样例工具期间注入目录，随后恢复共享模块常量。"""
        original: str = verify_jmcomic.FIXTURE_GO
        verify_jmcomic.FIXTURE_GO = original.replace('func chapters(albumID string) []chapterInfo {', 'func chapters(albumID string) []chapterInfo {' + SERIES_DIRECTORY)
        verify_jmcomic.FIXTURE_GO = verify_jmcomic.FIXTURE_GO.replace('details := chapters(input.AlbumID)', '''details := chapters(input.AlbumID)
        if input.AlbumID == "2024" {
            if _, err := os.Stat(filepath.Join(directory,"new-comic-chapter")); err == nil {
                details = append(details,chapterInfo{"13","后续章节",2})
            }
        }''')
        verify_jmcomic.FIXTURE_GO = verify_jmcomic.FIXTURE_GO.replace('title := "本地样例漫画 " + input.AlbumID', 'title := "本地样例漫画 " + input.AlbumID\n        if input.AlbumID == "2001" || input.AlbumID == "2002" { title = "同名但不同作品" }')
        try:
            super().__init__(args, root)
        finally:
            verify_jmcomic.FIXTURE_GO = original
        self.assertions: list[str] = []  # 只保留本轮已经通过的中文断言。
        self.real_tasks: list[dict[str, Any]] = []  # 经实际worker发布和索引的任务。

    def check(self, condition: bool, label: str) -> None:
        """只有实际条件通过才写入证据，不以日志文字代替断言。"""
        if not condition:
            raise AssertionError(label)
        self.assertions.append(label)
        print('  ✓ ' + label, flush=True)

    def entries(self, client: Client | None = None, **parameters: Any) -> dict[str, Any]:
        """调用原始HTTP接口读取服务端聚合后的有界列表。"""
        return request(client or self.client, '/api/comic-entries?' + urlencode(parameters))

    def detail(self, series_id: int, client: Client | None = None, **parameters: Any) -> dict[str, Any]:
        """读取具体漫集的实际章节页，保留服务端分页信息。"""
        return request(client or self.client, '/api/comic-series/' + str(series_id) + '?' + urlencode(parameters))

    def accept(self, source: dict[str, Any], album_id: str, chapters: list[str] | None = None, library_id: int = 0) -> dict[str, Any]:
        """创建已预览任务并等待真实发布和实际索引覆盖。"""
        preview: dict[str, Any] = self.preview(source, album_id, chapters)
        body: dict[str, Any] = {'requestId': str(uuid.uuid4()), 'previewId': preview['id'], 'contentType': 'comic', 'createLibrary': library_id == 0, 'libraryId': library_id}
        accepted: dict[str, Any] = request(self.client, '/api/collection/tasks', 'POST', body, 202)['task']
        repeated: dict[str, Any] = request(self.client, '/api/collection/tasks', 'POST', body, 202)['task']
        self.check(accepted['id'] == repeated['id'], '实际下载任务同UUID重放保持同一任务')
        task: dict[str, Any] = self.wait_collection(accepted['id'], lambda value: value['importState'] in ('imported', 'failed'))
        self.check(task['importState'] == 'imported' and bool(task['itemIds']), '真实worker图片发布并通过扫描覆盖后才计入漫集')
        self.real_tasks.append(task)
        return task

    def by_task(self, task: dict[str, Any]) -> dict[str, Any]:
        """按真实任务详情的安全漫集编号定位作品。"""
        detail: dict[str, Any] = request(self.client, '/api/collection/tasks/' + task['id'])['task']
        self.check(isinstance(detail.get('comicSeriesId'), int), '多章任务详情提供实际漫集跳转编号')
        return self.detail(int(detail['comicSeriesId']))

    def prepare(self, large: bool = True) -> dict[str, Any]:
        """经正式接口构造单章到漫集、跨任务补章及重复版本样本。"""
        source: dict[str, Any] = self.initialize()
        first: dict[str, Any] = self.accept(source, '2001', ['11'])
        library_id: int = int(first['libraryId'])
        initial: dict[str, Any] = self.entries(libraryId=library_id)
        self.check(initial['total'] == 1 and initial['entries'][0]['kind'] == 'item', '只下载一章的多章作品仍显示单章卡片')
        first_item_id: int = int(first['itemIds'][0])
        request(self.client, f'/api/items/{first_item_id}/favorite', 'POST', {'favorite': True})
        request(self.client, f'/api/items/{first_item_id}/tags', 'PUT', {'tags': ['漫集保留标签']})
        request(self.client, f'/api/items/{first_item_id}/progress', 'PUT', {'position': 1, 'total': 3, 'locator': ''})
        before: dict[str, Any] = request(self.client, f'/api/items/{first_item_id}')['item']
        second: dict[str, Any] = self.accept(source, '2001', ['12'], library_id)
        series: dict[str, Any] = self.by_task(second)
        series_id: int = int(series['series']['id'])
        self.check(series['total'] == 2 and [value['chapterId'] for value in series['chapters']] == ['11', '12'], '第二章跨任务加入后自动生成按原目录排序的漫集')
        page: dict[str, Any] = self.entries(libraryId=library_id)
        self.check(page['total'] == 1 and len(page['entries']) == 1 and page['entries'][0]['kind'] == 'series', '聚合在分页前完成，两个章节只占一张漫集卡片')
        after: dict[str, Any] = request(self.client, f'/api/items/{first_item_id}')['item']
        stable: tuple[str, ...] = ('id', 'relativePath', 'libraryId', 'size', 'favorite', 'tags', 'progress')
        self.check(all(before[key] == after[key] for key in stable), '建立漫集关系保留原Item路径字节元数据、收藏标签和章内进度')
        third: dict[str, Any] = self.accept(source, '2001', ['13'], library_id)
        overlap: dict[str, Any] = self.accept(source, '2001', ['11', '12'], library_id)
        series = self.detail(series_id)
        self.check(series['total'] == 3 and self.entries(libraryId=library_id)['total'] == 1, '后续章节与重叠下载仍归入同一漫集并按章ID去重')
        self.check([row['versionCount'] for row in series['chapters']] == [2, 2, 1], '同章重复副本保持独立Item且章数只计算一次')
        versions: dict[str, Any] = request(self.client, f'/api/comic-series/{series_id}/chapters/11/versions?pageSize=1')
        self.check(versions['total'] == 2 and len(versions['items']) == 1, '同章版本列表有真实总量并支持分页')
        self.check(series['series']['resumeItemId'] == first_item_id and series['chapters'][0]['preferredItemId'] == first_item_id, '当前账号继续阅读与默认副本使用原有进度Item')
        other: dict[str, Any] = self.accept(source, '2002', None, library_id)
        self.check(self.by_task(other)['series']['id'] != series_id and self.entries(libraryId=library_id)['total'] == 2, '同名不同作品编号分别生成漫集')
        non_contiguous: dict[str, Any] = self.accept(source, '2010', ['1010', '1002'], library_id)
        sparse: dict[str, Any] = self.by_task(non_contiguous)
        self.check([row['chapterOrder'] for row in sparse['chapters']] == [2, 10] and [row['chapterId'] for row in sparse['chapters']] == ['1002', '1010'], '非连续选章按全本第2和10章排序，不按Item数组或选择下标猜测')
        long_task: dict[str, Any] | None = self.accept(source, '2011', None, library_id) if large else None
        return {'source': source, 'libraryId': library_id, 'seriesId': series_id, 'firstId': first_item_id, 'secondId': int(second['itemIds'][0]), 'thirdId': int(third['itemIds'][0]), 'firstTask': first, 'secondTask': second, 'thirdTask': third, 'overlapTask': overlap, 'otherTask': other, 'sparseTask': non_contiguous, 'longTask': long_task}

    def verify_queries(self, data: dict[str, Any]) -> None:
        """验证真实读图、搜索排序、章上下文及大目录分页。"""
        series_id: int = int(data['seriesId'])
        first_id: int = int(data['firstId'])
        result: dict[str, Any] = self.entries(q='中间章节独特词')
        self.check(result['total'] == 2 and all(row['kind'] == 'series' and row['series']['chapterCount'] == 3 and row['series']['matchingChapterCount'] == 1 for row in result['entries']), '搜索仅命中一个章名仍返回完整漫集及匹配章数')
        tagged: dict[str, Any] = self.entries(q='漫集保留标签')
        self.check(tagged['total'] == 1 and tagged['entries'][0]['series']['id'] == series_id, '本账号章节标签搜索只返回所属完整漫集')
        progress: dict[str, Any] = self.entries(sort='progress')
        self.check(progress['total'] == 1 and progress['entries'][0]['series']['id'] == series_id, '进度排序只返回当前账号已有阅读记录的作品')
        for order in ('title', 'recent', 'progress'):
            route: str = '/api/comic-entries?' + urlencode({'sort': order, 'libraryId': data['libraryId'], 'pageSize': 1})
            self.check(self.client.request(route)[0] == 200, '漫画聚合列表支持既定排序：' + order)
        self.check(self.entries(libraryId=999999)['total'] == 0, '指定不包含内容的媒体库不会返回其他库漫集')
        for route in ('/api/comic-entries?page=0', '/api/comic-entries?pageSize=1000', '/api/comic-entries?sort=unknown', '/api/comic-series/0', f'/api/comic-series/{series_id}?page=-1'):
            self.check(self.client.request(route)[0] == 400, '漫集读取拒绝非法ID、排序或分页')
        self.check(Client(self.base).request('/api/comic-entries')[0] == 401, '匿名请求无法读取漫集列表')
        context: dict[str, Any] = request(self.client, f'/api/items/{first_id}/chapter')
        self.check(context['chapter']['seriesId'] == series_id and context['previousItemId'] is None and context['nextItemId'] is not None, '首章上下文无上一章且下一章是不同章节')
        last: dict[str, Any] = request(self.client, '/api/items/' + str(data['thirdId']) + '/chapter')
        self.check(last['nextItemId'] is None and last['previousItemId'] is not None, '末章不回环，上一章跨副本选项定位不同章节')
        pages: dict[str, Any] = request(self.client, f'/api/items/{first_id}/comic')
        self.check(len(pages['pages']) == 3, '漫集章节继续使用原始漫画页面清单')
        code, _, payload = self.client.request(pages['pages'][1]['url'])
        self.check(code == 200 and payload.startswith(b'\xff\xd8\xff'), '漫集原阅读端点返回真实生成JPEG字节')
        if data['longTask']:
            long_series: dict[str, Any] = self.by_task(data['longTask'])
            long_id: int = int(long_series['series']['id'])
            first_page: dict[str, Any] = self.detail(long_id, pageSize=96)
            last_page: dict[str, Any] = self.detail(long_id, pageSize=96, page=2)
            all_rows: list[dict[str, Any]] = first_page['chapters'] + last_page['chapters']
            self.check(first_page['total'] == 101 and len(first_page['chapters']) == 96 and len(last_page['chapters']) == 5 and len({row['chapterId'] for row in all_rows}) == 101, '101章分页完整覆盖96+5章，无重复、漏章或截断总量')
            boundary: dict[str, Any] = request(self.client, '/api/items/' + str(first_page['chapters'][-1]['preferredItemId']) + '/chapter')
            self.check(boundary['nextItemId'] == last_page['chapters'][0]['preferredItemId'], '下一章导航跨越96章分页边界')

    def verify_many_cards(self) -> None:
        """扫描真实独立本地漫画，检验聚合后48卡片边界及稳定排序。"""
        directory: Path = self.root / 'media/card-pagination'
        for index in range(51):
            make_png(directory / f'分页单章{index:03d}/1.png', index, 24, 32)
        library: dict[str, Any] = request(self.client, '/api/libraries', 'POST', {'name': '独立单章分页库', 'type': 'comic', 'path': str(directory)}, 201)['library']
        job: dict[str, Any] = request(self.client, '/api/libraries/' + str(library['id']) + '/scan', 'POST', {}, 202)['job']
        deadline: float = time.monotonic() + 30
        while time.monotonic() < deadline:
            jobs: list[dict[str, Any]] = request(self.client, '/api/jobs')['jobs']
            if next(value for value in jobs if value['id'] == job['id'])['status'] == 'completed':
                break
            time.sleep(.1)
        first: dict[str, Any] = self.entries(libraryId=library['id'], sort='title')
        second: dict[str, Any] = self.entries(libraryId=library['id'], sort='title', page=2)
        ids: list[int] = [row['item']['id'] for row in first['entries'] + second['entries']]
        self.check(first['total'] == 51 and len(first['entries']) == 48 and len(second['entries']) == 3 and len(set(ids)) == 51, '51张单章卡片按48+3分页且不重复')

    def verify_source_isolation(self, data: dict[str, Any]) -> None:
        """用尚未下载过的重叠选章创建另一个来源任务，验证保守作品身份。"""
        source: dict[str, Any] = self.source('jmcomic', '第二个隔离漫画来源')
        task: dict[str, Any] = self.accept(source, '2001', ['12', '13'], int(data['libraryId']))
        other: dict[str, Any] = self.by_task(task)
        self.check(other['series']['id'] != data['seriesId'] and other['total'] == 2, '同作品编号来自不同来源配置时实际下载分别归集')
        self.set_source_enabled(source, False)
        self.check(self.detail(int(other['series']['id']))['total'] == 2, '来源停用后已发布且原读取门禁有效的漫集仍可读')

    def prepare_manual_membership(self, task: dict[str, Any]) -> tuple[dict[str, Any], int, int, list[int]]:
        """准备真实扫描的普通漫画与同库有两个初始章的现有漫集。"""
        base_dir: Path = self.root / 'media/manual-series'
        for index in range(1, 4):
            make_png(base_dir / str(index) / '1.png', index, 24, 32)
        separate: dict[str, Any] = request(self.client, '/api/libraries', 'POST', {'name': '手工追加漫画库', 'type': 'comic', 'path': str(base_dir)}, 201)['library']
        deadline: float = time.monotonic() + 20
        ordinary: list[dict[str, Any]] = []
        while time.monotonic() < deadline:
            ordinary = request(self.client, f'/api/items?libraryId={separate["id"]}')['items']
            if len(ordinary) == 3:
                break
            time.sleep(.1)
        self.check(len(ordinary) == 3, '手工追加夹具经真实扫描生成三个普通漫画')
        item_id: int = ordinary[0]['id']
        # 构造一个与已发布源身份独立的现有作品，只注入两个初始册关系。
        with closing(sqlite3.connect(self.root / 'data/library.db')) as db:
            db.execute('PRAGMA foreign_keys=ON')
            local_series: int = db.execute("INSERT INTO comic_series(library_id,provider,source_id,album_id,title,created_at,updated_at) VALUES(?,'jmcomic',?,'2025','手工追加验证','2026-12-19','2026-12-19')", (separate['id'], task['sourceId'])).lastrowid
            for index, item in enumerate(ordinary[1:], 1):
                db.execute('INSERT INTO comic_chapter_items(item_id,series_id,chapter_id,chapter_order,chapter_title,page_count,task_id) VALUES(?,?,?,?,?,1,?)', (item['id'], local_series, str(index), index, item['title'], task['id']))
            db.commit()
        return ordinary[0], local_series, separate['id'], [item['id'] for item in ordinary[1:]]

    def verify_incremental_membership(self, source: dict[str, Any]) -> None:
        """通过真实应用和执行端覆盖人工加入、章节增长和重放。"""
        first: dict[str, Any] = self.accept(source, '2024')
        library_id: int = first['libraryId']
        series_id: int = self.by_task(first)['series']['id']
        with closing(sqlite3.connect(self.root / 'data/library.db')) as db:
            default_path: str = db.execute('SELECT path FROM libraries WHERE id=?', (library_id,)).fetchone()[0]
        self.check(Path(default_path) == self.worker_root / 'complete', '默认入库目标稳定复用同一漫画媒体库')
        first_items: list[int] = first['itemIds']
        item, local_series, manual_library, preceding = self.prepare_manual_membership(first)
        item_id: int = item['id']
        self.check(self.client.request(f'/api/items/{item_id}/comic-series', 'PUT', {'seriesId': series_id})[0] == 404, '手工加入拒绝跨媒体库关系')
        password: str = generate_password()
        request(self.client, '/api/users', 'POST', {'username': 'manual-chapter-viewer', 'password': password, 'role': 'viewer', 'libraryIds': [manual_library]}, 201)
        viewer: Client = Client(self.base)
        request(viewer, '/api/login', 'POST', {'username': 'manual-chapter-viewer', 'password': password})
        self.check(viewer.request(f'/api/items/{item_id}/comic-series', 'PUT', {'seriesId': local_series})[0] == 403, '即使可以阅读原漫画，家庭成员也不能修改公共漫集')
        request(self.client, f'/api/items/{item_id}/favorite', 'POST', {'favorite': True})
        request(self.client, f'/api/items/{item_id}/progress', 'PUT', {'position': 0, 'total': 1, 'locator': ''})
        target: dict[str, Any] = request(self.client, f'/api/items/{item_id}/comic-series-targets?' + urlencode({'q': '手工追加', 'pageSize': 1}))
        self.check(target['total'] == 1 and target['series'][0]['id'] == local_series, '条目详情可搜索并分页读取同库已有漫集')
        for _ in range(2):
            request(self.client, f'/api/items/{item_id}/comic-series', 'PUT', {'seriesId': local_series})
        detail: dict[str, Any] = self.detail(local_series)
        added: dict[str, Any] = detail['chapters'][-1]
        context: dict[str, Any] = request(self.client, f'/api/items/{item_id}/chapter')
        self.check(detail['total'] == 3 and added['item']['id'] == item_id and added['item']['favorite'] and added['item']['progress']['position'] == 0, '普通漫画幂等入集并保留 ID、收藏和原阅读进度')
        self.check(context['chapter']['seriesId'] == local_series and context['previousItemId'] in preceding and context['nextItemId'] is None, '手工追加章节使用统一阅读器上下章导航')
        self.check(len(request(self.client, f'/api/comic-series/{local_series}/chapters/{added["chapterId"]}/versions')['items']) == 1, '手工章节使用原条目的版本接口')

        base: dict[str, Any] = {'sourceId': source['id'], 'albumId': '2024', 'incremental': True, 'libraryId': library_id}
        preview: dict[str, Any] = request(self.client, '/api/collection/previews', 'POST', base)['preview']
        self.check(preview['jmcomicIncremental']['noNewChapters'] and preview['jmcomic']['selectedChapterIds'] == [] and preview['jmcomic']['pageCount'] == 0, '全部章节已入库时不生成任何待下载章节')
        body: dict[str, Any] = {'requestId': str(uuid.uuid4()), 'previewId': preview['id'], 'contentType': 'comic', 'createLibrary': False, 'libraryId': library_id}
        self.check(self.client.request('/api/collection/tasks', 'POST', body)[0] == 409, '空增量预览禁止建任务')
        (self.fixture_dir / 'new-comic-chapter').touch()
        other_source: dict[str, Any] = self.source('jmcomic', '增量来源隔离')
        independent: dict[str, Any] = request(self.client, '/api/collection/previews', 'POST', dict(base, sourceId=other_source['id']))['preview']
        self.check(independent['jmcomic']['selectedChapterIds'] == ['11', '12', '13'], '不同来源中的同编号作品不会误跳现有章节')
        previews: list[dict[str, Any]] = [request(self.client, '/api/collection/previews', 'POST', dict(base, libraryId=target_id))['preview'] for target_id in (library_id, 0)]
        self.check(all(p['jmcomic']['selectedChapterIds'] == ['13'] and p['jmcomicIncremental']['excludedChapterIds'] == ['11', '12'] and p['jmcomic']['pageCount'] == 2 for p in previews), '来源目录从两章增到三章后，显式目标和同路径默认建库均只冻结第三章')
        body['previewId'] = previews[0]['id']
        task: dict[str, Any] = request(self.client, '/api/collection/tasks', 'POST', body, 202)['task']
        duplicate: dict[str, Any] = dict(body, requestId=str(uuid.uuid4()), previewId=previews[1]['id'], createLibrary=True, libraryId=0)
        self.check(self.client.request('/api/collection/tasks', 'POST', duplicate)[0] == 409, '另一份旧预览无法重复提交已受理章节')
        self.check(request(self.client, '/api/collection/tasks', 'POST', body, 202)['task']['id'] == task['id'], '受理后同一 UUID 仍返回原任务')
        finished: dict[str, Any] = self.wait_collection(task['id'], lambda value: value['importState'] in ('imported', 'failed'))
        calls: list[dict[str, Any]] = [json.loads(line) for line in (self.fixture_dir / 'calls.jsonl').read_text(encoding='utf-8').splitlines()]
        downloads: list[Any] = [call['chapterIds'] for call in calls if call['action'] == 'download' and call['albumId'] == '2024']
        self.check(finished['importState'] == 'imported' and len(finished['itemIds']) == 1 and len(downloads) == 2 and downloads[-1] == ['13'], '执行端实际只下载第三章并发布一个新原条目')
        chapters: list[dict[str, Any]] = self.detail(series_id)['chapters']
        self.check([chapter['chapterId'] for chapter in chapters] == ['11', '12', '13'] and {chapter['item']['id'] for chapter in chapters[:2]} == set(first_items), '新增章节归入原漫集，旧章节原条目不变')

    def verify_library_key_fixture(self, data: dict[str, Any]) -> None:
        """为已真实扫描的普通漫画注入明确标注的关系夹具，验证不同库作品键。"""
        directory: Path = self.root / 'media/library-key-fixture'
        for number in (1, 2):
            make_png(directory / str(number) / '1.png', number, 24, 32)
        library: dict[str, Any] = request(self.client, '/api/libraries', 'POST', {'name': '跨库关系隔离夹具', 'type': 'comic', 'path': str(directory)}, 201)['library']
        deadline: float = time.monotonic() + 20
        items: list[dict[str, Any]] = []
        while time.monotonic() < deadline:
            items = request(self.client, '/api/items?libraryId=' + str(library['id']))['items']
            if len(items) == 2:
                break
            time.sleep(.1)
        self.check(len(items) == 2, '跨库关系夹具先由实际扫描生成两个原漫画Item')
        with closing(sqlite3.connect(self.root / 'data/library.db')) as database:
            database.execute('PRAGMA foreign_keys=ON')
            database.execute("INSERT INTO comic_series(library_id,provider,source_id,album_id,title,created_at,updated_at) VALUES(?,'jmcomic',?,'2001','同名但不同作品','2026-12-19T00:00:00Z','2026-12-19T00:00:00Z')", (library['id'], data['source']['id']))
            series_id: int = int(database.execute('SELECT last_insert_rowid()').fetchone()[0])
            for order, item in enumerate(sorted(items, key=lambda entry: entry['relativePath']), 1):
                database.execute('INSERT INTO comic_chapter_items(item_id,series_id,chapter_id,chapter_order,chapter_title,page_count,task_id) VALUES(?,?,?,?,?,1,?)', (item['id'], series_id, str(10 + order), order, '跨库关系章节' + str(order), data['firstTask']['id']))
            database.commit()
        result: dict[str, Any] = self.entries(libraryId=library['id'])
        self.check(result['total'] == 1 and result['entries'][0]['series']['id'] == series_id and series_id != data['seriesId'], 'DB关系夹具：同来源同作品ID在不同媒体库保持独立作品键和聚合投影')

    def verify_access(self, data: dict[str, Any]) -> None:
        """通过真实家庭账号和回收API验证可见投影与个人状态隔离。"""
        library_id: int = int(data['libraryId'])
        password: str = generate_password()
        user: dict[str, Any] = request(self.client, '/api/users', 'POST', {'username': 'comic-viewer', 'password': password, 'role': 'viewer', 'libraryIds': [library_id]}, 201)['user']
        viewer: Client = Client(self.base)
        request(viewer, '/api/login', 'POST', {'username': 'comic-viewer', 'password': password})
        visible: dict[str, Any] = self.detail(int(data['seriesId']), viewer)
        self.check(visible['total'] == 3 and visible['series']['resumeItemId'] is None and all(row['item']['progress'] is None for row in visible['chapters']), 'viewer可读授权漫集且不接收管理员阅读进度')
        request(viewer, '/api/items/' + str(data['secondId']) + '/progress', 'PUT', {'position': 1, 'total': 3, 'locator': ''})
        self.check(self.detail(int(data['seriesId']), viewer)['series']['resumeItemId'] == data['secondId'] and self.detail(int(data['seriesId']))['series']['resumeItemId'] == data['firstId'], '不同账号继续阅读章节独立')
        body: dict[str, Any] = {key: user[key] for key in ('username', 'role', 'disabled', 'libraryIds', 'revision')}
        body['libraryIds'] = []
        user = request(self.client, '/api/users/' + str(user['id']), 'PATCH', body)['user']
        request(viewer, '/api/login', 'POST', {'username': 'comic-viewer', 'password': password})
        self.check(self.entries(viewer)['total'] == 0 and viewer.request('/api/comic-series/' + str(data['seriesId']))[0] == 404, '撤销库授权立即隐藏列表、章数和目录')
        body = {key: user[key] for key in ('username', 'role', 'disabled', 'libraryIds', 'revision')}
        body['libraryIds'] = [library_id]
        request(self.client, '/api/users/' + str(user['id']), 'PATCH', body)
        request(viewer, '/api/login', 'POST', {'username': 'comic-viewer', 'password': password})
        self.check(self.detail(int(data['seriesId']), viewer)['total'] == 3, '恢复授权重新呈现保留的章节关系')
        third_id: int = int(data['thirdId'])
        third_item: dict[str, Any] = request(self.client, '/api/items/' + str(third_id))['item']
        request(self.client, '/api/items/' + str(third_id), 'DELETE')
        self.check(self.detail(int(data['seriesId']))['total'] == 2, '真实章节回收后漫集章数与目录同步收缩')
        recycled: dict[str, Any] = next(row for row in request(self.client, '/api/recycle-bin')['entries'] if row['relativePath'] == third_item['relativePath'])
        request(self.client, '/api/recycle-bin/' + str(recycled['id']) + '/restore', 'POST', {})
        self.check(self.detail(int(data['seriesId']))['total'] == 3, '真实恢复原章节后漫集关系及章数恢复')

    def verify_publication_fixture(self, data: dict[str, Any]) -> None:
        """明确以隔离数据库夹具撤销ready和missing，验证投影不信任关联本身。"""
        database_path: Path = self.root / 'data/library.db'
        task: dict[str, Any] = data['thirdTask']
        with closing(sqlite3.connect(database_path)) as database:
            database.execute('UPDATE collection_tasks SET ready=0 WHERE id=?', (task['id'],))
            database.commit()
        try:
            self.check(self.detail(int(data['seriesId']))['total'] == 2, 'DB夹具：ready撤销后已有关联不能授权章节展示')
        finally:
            with closing(sqlite3.connect(database_path)) as database:
                database.execute('UPDATE collection_tasks SET ready=1 WHERE id=?', (task['id'],))
                database.commit()
        with closing(sqlite3.connect(database_path)) as database:
            affected: list[int] = [int(row[0]) for row in database.execute('SELECT item_id FROM comic_chapter_items WHERE series_id=? AND chapter_id IN (\'11\',\'12\')', (data['seriesId'],))]
            for item_id in affected:
                database.execute('UPDATE items SET missing=1 WHERE id=?', (item_id,))
            database.commit()
        try:
            result: dict[str, Any] = self.entries(libraryId=data['libraryId'])
            fallback: list[dict[str, Any]] = [entry for entry in result['entries'] if entry['kind'] == 'item' and entry['item']['id'] == data['thirdId']]
            self.check(len(fallback) == 1 and not any(entry['kind'] == 'series' and entry['series']['id'] == data['seriesId'] for entry in result['entries']), 'DB夹具：只剩一个不同可读章节时漫集降为原单章卡片')
        finally:
            with closing(sqlite3.connect(database_path)) as database:
                for item_id in affected:
                    database.execute('UPDATE items SET missing=0 WHERE id=?', (item_id,))
                database.commit()

    def verify_history(self, data: dict[str, Any]) -> None:
        """停机删除本轮派生关系，分别验证冻结目录回填与缺目录安全跳过。"""
        self.stop()
        database_path: Path = self.root / 'data/library.db'
        original_ids: set[int] = set(data['otherTask']['itemIds'])
        missing_ids: set[int] = set(data['sparseTask']['itemIds'])
        with closing(sqlite3.connect(database_path)) as database:
            database.execute('PRAGMA foreign_keys=ON')
            for task in (data['otherTask'], data['sparseTask']):
                database.execute('DELETE FROM comic_chapter_items WHERE task_id=?', (task['id'],))
                database.execute('DELETE FROM comic_task_chapters WHERE task_id=?', (task['id'],))
            plan: dict[str, Any] = json.loads(database.execute('SELECT plan FROM collection_tasks WHERE id=?', (data['sparseTask']['id'],)).fetchone()[0])
            previews: list[tuple[str, str]] = database.execute('SELECT id,body FROM collection_previews WHERE private_ref=?', (plan['privateId'],)).fetchall()
            for preview_id, body in previews:
                preview: dict[str, Any] = json.loads(body)
                preview.pop('jmcomic', None)
                database.execute('UPDATE collection_previews SET body=? WHERE id=?', (json.dumps(preview), preview_id))
            database.commit()
        self.start()
        deadline: float = time.monotonic() + 20
        repaired: set[int] = set()
        while time.monotonic() < deadline:
            with closing(sqlite3.connect(database_path)) as database:
                repaired = {int(row[0]) for row in database.execute('SELECT item_id FROM comic_chapter_items WHERE task_id=?', (data['otherTask']['id'],))}
            if repaired == original_ids:
                break
            time.sleep(.1)
        self.check(repaired == original_ids, '历史DB夹具：完整冻结目录经发布复核后回填原章节Item')
        with closing(sqlite3.connect(database_path)) as database:
            skipped: int = int(database.execute('SELECT count(*) FROM comic_chapter_items WHERE task_id=?', (data['sparseTask']['id'],)).fetchone()[0])
        visible: dict[str, Any] = self.entries(libraryId=data['libraryId'])
        ordinary: set[int] = {int(row['item']['id']) for row in visible['entries'] if row['kind'] == 'item'}
        self.check(skipped == 0 and missing_ids.issubset(ordinary), '历史DB夹具：缺冻结目录不猜章ID并保留原可读单章')
        self.check(self.download_count('2002') == 1 and self.download_count('2010') == 1, '历史关系回填不重新下载或访问上游')
        with closing(sqlite3.connect(database_path)) as database:
            database.execute('UPDATE items SET missing=1 WHERE id=?', (data['thirdId'],))
            database.commit()
        try:
            self.check(self.detail(int(data['seriesId']))['total'] == 2, 'DB夹具：missing章节不参与章数、封面或导航')
        finally:
            with closing(sqlite3.connect(database_path)) as database:
                database.execute('UPDATE items SET missing=0 WHERE id=?', (data['thirdId'],))
                database.commit()

    def verify_backup_offline(self) -> None:
        """下载正式备份并停机离线改密，逐表证明新关系和全部业务行保留。"""
        status, _, payload = self.client.request('/api/backup')
        self.check(status == 200 and payload.startswith(b'SQLite format 3\x00'), '当前漫集数据库通过原精确结构检查并可下载备份')
        backup: Path = self.root / 'verified-comic-backup.db'
        backup.write_bytes(payload)
        with closing(sqlite3.connect(backup)) as database:
            self.check(database.execute('PRAGMA user_version').fetchone()[0] == CURRENT_SCHEMA_VERSION and database.execute('PRAGMA integrity_check').fetchone()[0] == 'ok' and database.execute('PRAGMA foreign_key_check').fetchone() is None, '当前快照通过完整性与外键检查')
            for name in ('comic_series', 'comic_chapter_items', 'comic_task_chapters'):
                self.check(database.execute('SELECT count(*) FROM ' + name).fetchone()[0] > 0, '备份保留非空漫集业务表：' + name)
        self.stop()
        database_path: Path = self.root / 'data/library.db'
        before = snapshot(database_path)
        new_password: str = generate_password()
        code, _, _ = account_cli(self.binary, ['account', 'reset-password', '--data-dir', str(database_path.parent), '--password-stdin'], new_password.encode(), [new_password.encode()], self.root / 'offline-reset.log')
        after = snapshot(database_path)
        self.check(code == 0 and before[:2] == after[:2] and all(before[2][name] == after[2][name] for name in before[2] if name not in ('users', 'sessions')), '离线账号维护支持当前结构并保留全部非账号行')
        self.start()
        request(self.client, '/api/login', 'POST', {'username': self.credentials['username'], 'password': new_password})
        self.credentials['password'] = new_password
        self.check(self.entries()['total'] > 0, '离线维护后原漫集可以重新登录读取')


def parser_arguments(description: str) -> argparse.ArgumentParser:
    """定义新验证入口共用的本地二进制和证据参数。"""
    parser: argparse.ArgumentParser = argparse.ArgumentParser(description=description)
    parser.add_argument('--binary', type=Path, required=True, help='已构建真实主服务文件')
    parser.add_argument('--worker-binary', type=Path, required=True, help='已构建真实worker文件')
    parser.add_argument('--root', type=Path, help='仓库.runtime/verify下不存在的隔离运行目录')
    parser.add_argument('--evidence-dir', type=Path, help='只接收安全结果摘要的任务证据目录')
    parser.set_defaults(rclone=None, ytdlp=None, ffmpeg=None, web_url='')
    return parser


def clean_generated_sources(harness: ComicSeriesHarness) -> None:
    """仅清除本轮生成的临时Go源码，保留可复用验证脚本及执行证据。"""
    (harness.fixture_dir / 'main.go').unlink(missing_ok=True)


def frozen_schema12(harness: AccountHarness) -> None:
    """只用冻结DDL构造真实非空schema12，不降低新库版本号伪造迁移。"""
    target: Path = harness.root / 'data/library.db'
    create_legacy_database(target, 6)
    media: Path = harness.root / 'media/old-comic/1.png'
    make_png(media, 5, 24, 32)
    migrations: tuple[tuple[int, str], ...] = ((7, 'family_schema.go'), (8, 'automation_schema.go'), (9, 'recycle_schema.go'), (10, 'media_album_schema.go'), (11, 'upload_models.go'), (12, 'video_series_schema.go'))
    with closing(sqlite3.connect(target)) as database:
        database.execute('PRAGMA foreign_keys=ON')
        for version, name in migrations:
            source: str = (ROOT / 'internal/app' / name).read_text(encoding='utf-8')
            matches: list[str] = re.findall(r'^const schemaV' + str(version) + r' = `([^`]*)`', source, re.MULTILINE)
            if len(matches) != 1:
                raise AssertionError('冻结历史迁移必须唯一')
            database.executescript(matches[0])
        database.execute("INSERT INTO users(id,username,password_hash,role) VALUES(1,'comic-migration',?,'admin')", (LEGACY_PASSWORDS[0][2],))
        database.execute("INSERT INTO libraries(id,name,type,path) VALUES(1,'历史漫画库','comic',?)", (str(media.parent.parent),))
        database.execute("INSERT INTO items(id,library_id,title,type,relative_path,size,mime,added_at,updated_at,mod_time,is_dir,enrich_state) VALUES(1,1,'历史漫画','comic','old-comic',?,'application/x-directory','2026-12-01T00:00:00Z','2026-12-01T00:00:00Z',?,1,'done')", (media.stat().st_size, media.stat().st_mtime_ns))
        database.execute("INSERT INTO user_items(user_id,item_id,favorite,tags) VALUES(1,1,1,'[\"旧漫画标签\"]')")
        database.execute("INSERT INTO progress(user_id,item_id,position,total,locator,updated_at) VALUES(1,1,0,1,'','2026-12-01T00:00:00Z')")
        database.execute('PRAGMA user_version=12')
        database.commit()


def verify_migrations(binary: Path, root: Path, assertions: list[str]) -> None:
    """验证非空旧库迁移、冲突回滚和未来schema显式拒绝。"""
    harness: AccountHarness = AccountHarness(binary, root / 'migration12', assertions)
    frozen_schema12(harness)
    before = snapshot(harness.root / 'data/library.db')
    try:
        harness.start()
        after = snapshot(harness.root / 'data/library.db')
        harness.check(after[0] == CURRENT_SCHEMA_VERSION and all(after[2][name] == rows for name, rows in before[2].items()), '真实冻结 schema12 升级当前头，保留所有原表行与个人状态')
        request(harness.client, '/api/login', 'POST', {'username': 'comic-migration', 'password': LEGACY_PASSWORDS[0][1]})
        item: dict[str, Any] = request(harness.client, '/api/items/1')['item']
        harness.check(item['favorite'] and item['tags'] == ['旧漫画标签'] and item['progress']['position'] == 0, '迁移后原漫画Item编号和收藏标签进度仍可从原接口读取')
        with closing(harness.database()) as database:
            count: int = int(database.execute("SELECT count(*) FROM pragma_table_list WHERE name IN ('comic_series','comic_chapter_items','comic_task_chapters') AND strict=1").fetchone()[0])
            harness.check(count == 3 and database.execute('PRAGMA foreign_key_check').fetchone() is None, '迁移新增三张STRICT漫集表并保持外键有效')
    finally:
        harness.stop()
    previous: AccountHarness = AccountHarness(binary, root / 'migration13', assertions)
    frozen_schema12(previous)
    with closing(previous.database()) as database:
        database.execute('PRAGMA foreign_keys=ON')
        script: str = (ROOT / 'internal/app/comic_series_schema.go').read_text(encoding='utf-8')
        original_schema: str = re.findall(r'^const schemaV13 = `([^`]*)`', script, re.MULTILINE)[0]
        database.executescript(original_schema)
        database.execute("INSERT INTO collection_tasks(id,request_id,source_id,kind,title,content_type,fingerprint,created_at,updated_at,plan,state) VALUES('old-task','old-intent','old-source','jmcomic','旧漫集','comic','old-fingerprint','2026-12-01','2026-12-01','{}','completed')")
        database.execute("INSERT INTO comic_series(id,library_id,provider,source_id,album_id,title,created_at,updated_at) VALUES(1,1,'jmcomic','old-source','2024','旧漫集','2026-12-01','2026-12-01')")
        database.execute("INSERT INTO comic_task_chapters VALUES('old-task','11','2024',1,'00001','旧章节',1,1)")
        database.execute("INSERT INTO comic_chapter_items VALUES(1,1,'11',1,'旧章节',1,'old-task')")
        database.execute('PRAGMA user_version=13')
        database.commit()
    before = snapshot(previous.root / 'data/library.db')
    try:
        previous.start()
        after = snapshot(previous.root / 'data/library.db')
        with closing(previous.database()) as database:
            nullable: int = database.execute('SELECT "notnull" FROM pragma_table_info(\'comic_chapter_items\') WHERE name=\'task_id\'').fetchone()[0]
            previous.check(after[0] == CURRENT_SCHEMA_VERSION and before[2] == after[2] and nullable == 0 and database.execute('PRAGMA foreign_key_check').fetchone() is None, '真实冻结 schema13 的旧漫集、任务和章节行升级后完整保留，并允许手工归属')
    finally:
        previous.stop()
    for case in ('conflict', 'future'):
        rejected: AccountHarness = AccountHarness(binary, root / ('migration-' + case), assertions)
        frozen_schema12(rejected)
        with closing(rejected.database()) as database:
            if case == 'conflict':
                database.execute('CREATE TABLE comic_series(sentinel TEXT)')
                database.execute("INSERT INTO comic_series VALUES('preserved')")
            else:
                database.execute('PRAGMA user_version=' + str(CURRENT_SCHEMA_VERSION + 1))
            database.commit()
        original = snapshot(rejected.root / 'data/library.db')
        refused: bool = False
        try:
            rejected.start()
        except Exception:
            refused = rejected.owned is not None and rejected.owned.process.poll() is not None and rejected.owned.process.returncode != 0
        finally:
            rejected.stop()
        final = snapshot(rejected.root / 'data/library.db')
        harness.check(refused and original == final, ('冲突对象' if case == 'conflict' else '未来 schema') + '被明确拒绝且数据库原版本原行保持')


def main() -> int:
    """运行完整隔离验证，所有失败路径均关闭本轮自有服务。"""
    parser: argparse.ArgumentParser = parser_arguments(__doc__ or '')
    args: argparse.Namespace = parser.parse_args()
    root: Path = new_run_root(str(args.root) if args.root else None, 'comic-series')
    environment: dict[str, str] = clean_environment()
    os.environ.clear()
    os.environ.update(environment)
    harness: ComicSeriesHarness = ComicSeriesHarness(args, root)
    passed: bool = False  # 所有实际断言完成后才置为真。
    failure: str = ''  # 固定错误类别及行号，避免保存秘密响应。
    try:
        data: dict[str, Any] = harness.prepare()
        harness.verify_queries(data)
        harness.verify_source_isolation(data)
        harness.verify_library_key_fixture(data)
        harness.verify_many_cards()
        harness.verify_access(data)
        harness.verify_publication_fixture(data)
        harness.verify_history(data)
        harness.verify_incremental_membership(data['source'])
        harness.verify_backup_offline()
        verify_migrations(args.binary.resolve(), root, harness.assertions)
        passed = True
    except Exception as error:
        failure = type(error).__name__ + ':' + ','.join(str(frame.lineno) for frame in traceback.extract_tb(error.__traceback__))
        print('漫集集成验收失败：' + failure + ' ' + str(error), flush=True)
    finally:
        harness.close()
        clean_generated_sources(harness)
        result: dict[str, Any] = {'passed': passed, 'failure': failure, 'assertions': len(harness.assertions), 'artifact': file_identity(args.binary.resolve()), 'worker': file_identity(args.worker_binary.resolve()), 'source': source_identity(), 'realApplication': bool(harness.real_tasks), 'realWorker': bool(harness.real_tasks), 'generatedJPEG': bool(harness.real_tasks), 'upstreamProtocolFixture': True, 'databaseMutationFixtures': ['ready', 'missing', 'historicalMapping', 'libraryKey'], 'realSiteDownload': False, 'targetNAS': False, 'runRoot': str(root)}
        write_json(root / 'comic-series-result.json', result)
        write_json(root / 'comic-series-assertions.json', harness.assertions)
        if args.evidence_dir:
            args.evidence_dir.mkdir(parents=True, exist_ok=True)
            write_json(args.evidence_dir / 'comic-series-result.json', result)
            write_json(args.evidence_dir / 'comic-series-assertions.json', harness.assertions)
    print(('漫集集成验收通过：' if passed else '漫集集成验收未完成：') + str(len(harness.assertions)) + '项，证据：' + str(root), flush=True)
    return 0 if passed else 1


if __name__ == '__main__':
    from project_env import run_cli

    raise SystemExit(run_cli(main))
