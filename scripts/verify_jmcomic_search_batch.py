"""用隔离真实应用和worker验证漫画搜索多选；上游为固定协议夹具，不访问真实站点。"""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import shutil
import sys
import time
from typing import Any

from playwright.sync_api import APIResponse, Locator, Page, Route, expect, sync_playwright

from project_env import ROOT, run_cli
from verify_account_browser import frontend_identity
from verify_baseline import clean_environment, file_identity, new_run_root, write_json
from verify_jmcomic import JMComicHarness
from verify_jmcomic_advanced_browser import AdvancedCheck
from verify_jmcomic_browser import BrowserCheck


class SearchBatchCheck(BrowserCheck):
    """复用现有浏览器入口，分别记录真实端点与受控UI场景。"""

    def __init__(self, page: Page, output: Path, harness: JMComicHarness, source_id: str, second_source_id: str) -> None:
        """绑定本次自有服务、页面和两个有效来源。"""
        super().__init__(page, output)
        self.harness: JMComicHarness = harness  # 本次独占服务，禁止连接用户实例。
        self.source_id: str = source_id  # 正式创建的初始漫画来源。
        self.second_source_id: str = second_source_id  # 来源切换清理验证输入。
        self.stage: str = '选择边界'  # 失败只记录固定阶段名。

    def choice(self, album_id: str) -> Locator:
        """定位具有原生值的搜索结果复选框，不依赖标题截断或样式。"""
        return self.page.locator(f'.jmcomic-results input[type="checkbox"][value="{album_id}"]')

    def preview_selected(self, count: int) -> None:
        """把有界选择转到现有批次，预览期间不能提前创建任务。"""
        self.page.get_by_role('button', name=f'预览已选 {count} 本', exact=True).click()
        expect(self.page.locator('.jmcomic-batch-list article')).to_have_count(count)
        expect(self.page.get_by_role('button', name='预览批次', exact=True)).to_be_enabled(timeout=30000)

    def selection_edges(self) -> None:
        """使用真实搜索分页、筛选和来源验证选择生命周期。"""
        self.open_search()
        # 来源列表默认顺序可能优先新来源，先明确选择初始来源再核验后续切换。
        self.page.locator('#jmcomic-source').select_option(self.source_id)
        self.search('fixture')
        expect(self.choice('1001')).not_to_be_checked()
        self.check(self.page.get_by_role('button', name='预览已选 0 本', exact=True).is_disabled(), '空选择禁止转入批量预览')
        self.choice('1001').focus()
        self.page.keyboard.press('Space')
        expect(self.choice('1001')).to_be_checked()
        self.check(True, '真实搜索结果可通过键盘空格勾选')
        self.page.get_by_role('button', name='下一页', exact=True).click()
        expect(self.choice('1003')).to_be_visible()
        self.choice('1003').check()
        expect(self.page.get_by_role('button', name='预览已选 2 本', exact=True)).to_be_enabled()
        self.page.get_by_role('button', name='上一页', exact=True).click()
        expect(self.choice('1001')).to_be_checked()
        self.check(True, '跨页保留已选漫画并按编号去重')
        self.page.get_by_role('button', name='搜索漫画', exact=True).click()
        expect(self.page.get_by_text('正在搜索漫画…', exact=True)).to_be_hidden()
        expect(self.choice('1001')).to_be_checked()
        expect(self.page.get_by_role('button', name='预览已选 2 本', exact=True)).to_be_enabled()
        self.check(True, '同条件手动刷新不丢失选择或重复计数')
        self.page.get_by_text('查看已选漫画（2 本）', exact=True).click()
        self.page.get_by_role('button', name='取消选择漫画 1003', exact=True).click()
        expect(self.page.get_by_role('button', name='预览已选 1 本', exact=True)).to_be_enabled()
        self.check(self.choice('1001').is_checked(), '跨页摘要可取消另页漫画且保留当前页选择')
        self.page.get_by_role('button', name='清空已选', exact=True).click()
        self.check(self.page.locator('.jmcomic-results input:checked').count() == 0, '清空已选同步原生复选框')
        self.page.get_by_role('button', name='全选本页', exact=True).click()
        expect(self.page.get_by_role('button', name='预览已选 2 本', exact=True)).to_be_enabled()
        self.check(self.page.locator('.jmcomic-results input:checked').count() == 2, '全选本页只选择当前页结果')
        self.page.locator('#jmcomic-query').fill('changed')
        expect(self.page.locator('.jmcomic-results article')).to_have_count(0)
        self.check(self.page.get_by_role('button', name='预览已选 2 本', exact=True).count() == 0, '修改关键词立即清空旧结果和旧选择')
        self.search('fixture')
        self.choice('1001').check()
        self.page.get_by_text('高级搜索筛选', exact=True).click()
        self.page.locator('#jmcomic-order').select_option('mv')
        self.check(self.page.get_by_role('button', name='预览已选 1 本', exact=True).count() == 0, '修改排序清空选择')
        self.search('fixture')
        self.choice('1001').check()
        self.page.locator('#jmcomic-time').select_option('w')
        self.check(self.page.get_by_role('button', name='预览已选 1 本', exact=True).count() == 0, '修改时间清空选择')
        self.search('fixture')
        self.choice('1001').check()
        self.page.locator('#jmcomic-source').select_option(self.second_source_id)
        self.check(self.page.get_by_role('button', name='预览已选 1 本', exact=True).count() == 0, '切换来源清空选择')
        self.page.locator('#jmcomic-source').select_option(self.source_id)
        self.search('slow')
        self.search('empty')
        self.page.wait_for_timeout(3200)
        self.check(self.page.locator('.jmcomic-results article').count() == 0, '旧慢搜索不会恢复结果或选择')
        self.page.keyboard.press('Escape')
        self.open_search()
        self.search('fixture')
        self.check(self.page.locator('.jmcomic-results input:checked').count() == 0, '关闭重开不持久化账号选择')
        self.page.keyboard.press('Escape')

    def cap_and_layout(self) -> None:
        """仅搜索响应受控，覆盖真实控件的上限、长标题及布局边界。"""
        self.stage = '受控UI上限与布局'

        def bounded_results(route: Route) -> None:
            """提供12条有界纯文本搜索结果，不将其作为真实上游证据。"""
            body: dict[str, Any] = route.request.post_data_json
            route.fulfill(json={'query': body['query'], 'page': body['page'], 'total': 12, 'hasNext': False,
                                'items': [{'albumId': str(2001 + index), 'title': '多选长标题中文展示' * 9 + str(index), 'tags': ['标签' * 16]} for index in range(12)]})

        self.page.route('**/jmcomic/search', bounded_results)
        try:
            self.open_search()
            self.search('bounded-ui')
            self.check(self.page.get_by_role('button', name='全选本页', exact=True).is_disabled(), '受控UI：12条整页超过10本上限禁止静默截断全选')
            for index in range(10):
                self.choice(str(2001 + index)).check()
            expect(self.page.get_by_role('button', name='预览已选 10 本', exact=True)).to_be_enabled()
            self.check(self.choice('2011').is_disabled() and self.choice('2012').is_disabled(), '受控UI：满10本时禁用其余复选框')
            self.choice('2001').uncheck()
            self.check(self.choice('2011').is_enabled(), '受控UI：取消一个选择释放名额')
            self.choice('2011').check()
            for width in (375, 768, 1024, 1440):
                for theme in ('light', 'dark'):
                    self.page.set_viewport_size({'width': width, 'height': 960})
                    # 原生模态保持打开，通过现有设备主题值验证同一业务布局。
                    self.page.evaluate('(theme) => document.documentElement.dataset.theme = theme', theme)
                    # 视口变化后等待两次实际布局绘制，避免读取上一个尺寸的瞬时几何。
                    self.page.evaluate('() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))')
                    metrics: dict[str, bool] = self.page.evaluate('''() => {
                      const dialog = document.querySelector('dialog[open]');
                      const form = dialog.querySelector('.collection-form');
                      const labels = [...dialog.querySelectorAll('.jmcomic-results label')];
                      return {document: document.documentElement.scrollWidth <= innerWidth,
                        dialog: dialog.scrollWidth <= dialog.clientWidth + 1,
                        form: form.scrollWidth <= form.clientWidth + 1,
                        touch: labels.length === 12 && labels.every(label => label.getBoundingClientRect().height >= 44)};
                    }''')
                    if not all(metrics.values()):
                        write_json(self.output / 'layout-failure.json', {'width': width, 'theme': theme, 'metrics': metrics,
                                   'geometry': self.page.evaluate('''() => ({viewport: innerWidth, document: document.documentElement.scrollWidth,
                                     dialog: [document.querySelector('dialog[open]').scrollWidth, document.querySelector('dialog[open]').clientWidth],
                                     form: [document.querySelector('dialog[open] .collection-form').scrollWidth, document.querySelector('dialog[open] .collection-form').clientWidth],
                                     labels: [...document.querySelectorAll('.jmcomic-results label')].map(node => node.getBoundingClientRect().height)})''')})
                    self.check(all(metrics.values()), f'受控UI：{width}px {theme} 多选长标题无溢出且触控区44px')
                    self.page.screenshot(path=str(self.output / f'search-batch-{width}-{theme}.png'), full_page=True)
            focus: list[bool] = []  # 检查原生模态或浏览器工具栏焦点。
            for _ in range(15):
                self.page.keyboard.press('Tab')
                focus.append(self.page.evaluate('() => !document.hasFocus() || !!document.activeElement.closest("dialog[open]")'))
            self.check(all(focus), '多选弹窗键盘焦点不会进入背景页面')
            self.page.keyboard.press('Escape')
            self.check(self.page.get_by_role('button', name='漫画搜索下载', exact=True).evaluate('(node) => node === document.activeElement'), '多选弹窗Escape恢复入口焦点')
        finally:
            self.page.unroute('**/jmcomic/search', bounded_results)

    def preview_failures(self) -> None:
        """受控搜索指向正式预览的失败与超预算夹具，其他条目仍可确认。"""
        self.stage = '逐本预览失败隔离'

        def failure_results(route: Route) -> None:
            """只构造搜索列表，后续预览和预算判定完全使用真实服务。"""
            route.fulfill(json={'query': 'preview-edges', 'page': 1, 'total': 3, 'hasNext': False,
                                'items': [{'albumId': value, 'title': '隔离预览 ' + value, 'tags': []} for value in ('1020', '1999', '1011')]})

        self.page.route('**/jmcomic/search', failure_results)
        try:
            self.open_search()
            self.search('preview-edges')
            self.page.get_by_role('button', name='全选本页', exact=True).click()
            self.preview_selected(3)
            expect(self.page.locator('[data-album-id="1999"] .error-box')).to_be_visible()
            expect(self.page.get_by_role('button', name='确认下载 1 本', exact=True)).to_be_enabled()
            self.check('超出' in self.page.locator('[data-album-id="1011"]').inner_text() or '超过' in self.page.locator('[data-album-id="1011"]').inner_text(), '真实预览拒绝超预算全本')
            self.check(len(self.harness.client.json('/api/collection/tasks')['tasks']) == 0, '勾选与逐本预览不创建下载任务')
            self.check(True, '真实单本预览失败不阻止有效漫画进入批量确认')
            self.page.keyboard.press('Escape')
        finally:
            self.page.unroute('**/jmcomic/search', failure_results)

    def source_preview_races(self) -> None:
        """正式修订来源并延迟预览响应，覆盖实际父组件刷新时的失效边界。"""
        self.stage = '来源修订与迟到预览'
        for scenario in ('single-success', 'single-error', 'batch-success'):
            self.open_search()
            self.page.locator('#jmcomic-source').select_option(self.source_id)
            self.search('fixture')
            self.choice('1001').check()
            pending: list[tuple[Route, APIResponse]] = []  # 仅暂存本次正式预览响应，不记录正文。
            requested: list[str] = []  # 用于判断旧批次是否继续请求第二本。

            def hold_preview(route: Route) -> None:
                """只延迟第一本正式服务响应；后续请求立即返回以暴露过时循环。"""
                requested.append(route.request.post_data_json['albumId'])
                response: APIResponse = route.fetch()
                if len(requested) == 1:
                    pending.append((route, response))
                else:
                    route.fulfill(response=response)

            self.page.route('**/api/collection/previews', hold_preview)
            try:
                if scenario == 'batch-success':
                    self.choice('1002').check()
                    self.page.get_by_role('button', name='预览已选 2 本', exact=True).click()
                else:
                    self.page.locator('[data-search-album-id="1001"]').get_by_role('button', name='选择并预览', exact=True).click()
                # 等待正式服务实际完成预览，不假设元数据请求能在固定100毫秒内返回。
                deadline: float = time.monotonic() + 30
                while not pending and time.monotonic() < deadline:
                    self.page.wait_for_timeout(100)
                assert len(pending) == 1
                source: dict[str, Any] = next(value for value in self.harness.client.json('/api/collection/sources')['sources'] if value['id'] == self.source_id)
                source['name'] += '修订'
                updated: dict[str, Any] = self.harness.set_source_enabled(source, True)
                assert updated['revision'] > source['revision']
                # 使用页面已有恢复刷新入口，保持同一个真实对话框和来源ID。
                self.page.evaluate('document.dispatchEvent(new Event("visibilitychange"))')
                expect(self.page.locator('#jmcomic-source option').filter(has_text=updated['name'])).to_have_count(1)
                route, response = pending.pop()
                if scenario == 'single-error':
                    route.fulfill(status=503, json={'error': '旧来源受控迟到错误'})
                else:
                    route.fulfill(response=response)
                expect(self.page.get_by_role('button', name='搜索与选章', exact=True)).to_be_enabled()
                expect(self.page.locator('[aria-label="漫画下载预览"]')).to_have_count(0)
                expect(self.page.locator('.jmcomic-batch-list article')).to_have_count(0)
                expect(self.page.locator('dialog .error-box')).to_have_count(0)
                self.check(requested == ['1001'] and self.page.locator('.jmcomic-selection').count() == 0,
                           f'来源正式修订后隔离迟到预览与过时批次：{scenario}')
                self.page.keyboard.press('Escape')
            finally:
                for route, response in pending:
                    route.fulfill(response=response)
                self.page.unroute('**/api/collection/previews', hold_preview)
        self.check(len(self.harness.client.json('/api/collection/tasks')['tasks']) == 0, '来源修订期间预览未创建任何任务')

    def real_import(self) -> None:
        """跨页勾选两本并验证实际下载、响应丢失重试、入库名称和阅读。"""
        self.stage = '真实跨页多选与入库'
        self.page.set_viewport_size({'width': 1440, 'height': 1000})
        self.open_search()
        self.search('fixture')
        self.choice('1001').check()
        self.page.get_by_role('button', name='下一页', exact=True).click()
        expect(self.choice('1003')).to_be_visible()
        self.choice('1003').check()
        self.preview_selected(2)
        self.check(self.page.locator('#jmcomic-batch').input_value().split() == ['1001', '1003'], '跨页所选编号直接转入既有批量面板')
        self.check(len(self.harness.client.json('/api/collection/tasks')['tasks']) == 0, '搜索批次预览后仍需用户确认才下载')
        confirm = self.page.get_by_role('button', name='确认下载 2 本', exact=True)
        expect(confirm).to_be_enabled()
        submitted: list[dict[str, Any]] = []  # 只在内存比较冻结请求，不将正文写证据。
        accepted: list[str] = []  # 正式服务已经受理的任务编号。

        def lose_second_response(route: Route) -> None:
            """服务实际受理两本后仅丢弃第二个浏览器响应，验证未知结果恢复。"""
            submitted.append(route.request.post_data_json)
            response = route.fetch()
            if response.status != 202:
                raise AssertionError('隔离任务未按预期受理')
            accepted.append(response.json()['task']['id'])
            if len(submitted) == 2:
                route.abort('failed')
            else:
                route.fulfill(response=response)

        self.page.route('**/api/collection/tasks', lose_second_response)
        try:
            confirm.click()
            retry = self.page.get_by_role('button', name='重试未受理条目 1 本', exact=True)
            expect(retry).to_be_enabled(timeout=30000)
            self.check(len(submitted) == 2 and len(set(accepted)) == 2 and submitted[0]['requestId'] != submitted[1]['requestId'], '一次确认创建两个独立持久任务且UUID不同')
            self.check(self.page.locator('#jmcomic-source').is_disabled() and self.page.locator('#jmcomic-batch').is_disabled(), '未知提交冻结来源和完整批次')
            self.check(self.page.get_by_role('button', name='搜索与选章', exact=True).is_disabled(), '未知提交不能切回搜索改写意图')
        finally:
            self.page.unroute('**/api/collection/tasks', lose_second_response)

        def retry_original(route: Route) -> None:
            """只记录一次重试的输入，真实服务返回原任务。"""
            submitted.append(route.request.post_data_json)
            route.continue_()

        self.page.route('**/api/collection/tasks', retry_original)
        try:
            self.page.evaluate('Date.now = () => 4102444800000')
            self.page.wait_for_timeout(1200)
            self.page.get_by_role('button', name='重试未受理条目 1 本', exact=True).click()
            expect(self.page.locator('[data-album-id="1003"]').get_by_role('button', name='查看收集任务', exact=True)).to_be_visible(timeout=30000)
            self.check(len(submitted) == 3 and submitted[1] == submitted[2], '受控丢响应后即使预览过期仍重试相同UUID和完整body')
            self.check(len(self.harness.client.json('/api/collection/tasks')['tasks']) == 2, '重试未重复创建已接受的任何漫画任务')
        finally:
            self.page.unroute('**/api/collection/tasks', retry_original)
            self.page.evaluate('Date.now = () => new Date().getTime()')
        for task_id in accepted:
            task = self.harness.wait_collection(task_id, lambda entry: entry['importState'] in ('imported', 'failed'))
            self.check(task['importState'] == 'imported' and bool(task['itemIds']), '所选漫画经过真实下载发布扫描后完成入库')
            total_pages: int = 0  # 全本四页的实际鉴权覆盖。
            for item_id in task['itemIds']:
                item = self.harness.client.json(f'/api/items/{item_id}')['item']
                self.check(item['type'] == 'comic' and item['title'] == task['title'], '入库标题与正式获取预览的漫画主标题一致')
                pages = self.harness.client.json(f'/api/items/{item_id}/comic')['pages']
                total_pages += len(pages)
                status, headers, image = self.harness.client.request(pages[0]['url'])
                self.check(status == 200 and headers['Content-Type'].startswith('image/') and image.startswith(b'\xff\xd8\xff'), '批量入库漫画可通过原鉴权接口读取真实图片')
            self.check(total_pages == 4, '每本四页整本完整入库')
        self.check(self.harness.download_count('1001') == self.harness.download_count('1003') == 1, '丢响应及原UUID重试每本均只下载一次')
        self.page.screenshot(path=str(self.output / 'search-batch-accepted.png'), full_page=True)
        self.page.locator('[data-album-id="1001"]').get_by_role('button', name='查看收集任务', exact=True).click()
        self.page.get_by_role('button', name='打开媒体 1', exact=True).click()
        self.page.get_by_role('button', name='开始阅读', exact=True).click()
        self.page.wait_for_function('() => {const img = document.querySelector(".comic-pages img"); return img && img.complete && img.naturalWidth > 0}')
        self.page.get_by_role('button', name='下一页', exact=True).click()
        self.check('2 /' in self.page.locator('.reader-footer').inner_text(), '搜索多选下载的漫画通过现有阅读页实际翻页')
        self.page.screenshot(path=str(self.output / 'search-batch-reader.png'), full_page=True)
        self.page.keyboard.press('Escape')
        self.page.goto(self.harness.base + '/#collection')
        self.open_search()
        self.search('fixture')
        self.choice('1001').check()
        self.preview_selected(1)
        self.page.get_by_role('button', name='确认下载 1 本', exact=True).click()
        expect(self.page.locator('[data-album-id="1001"]').get_by_role('button', name='查看收集任务', exact=True)).to_be_visible(timeout=30000)
        self.check('已有收集任务' in self.page.locator('[data-album-id="1001"]').inner_text(), '再次选择已存在漫画定位原任务而非重复下载')
        self.check(self.harness.download_count('1001') == 1, '已有资源复选后没有额外下载')
        self.page.keyboard.press('Escape')


def main() -> int:
    """启动独占真实服务并保存证据，无论成功失败都关闭自有进程。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', type=Path, required=True, help='已构建的真实主服务路径')
    parser.add_argument('--worker-binary', type=Path, required=True, help='已构建的真实获取执行端路径')
    parser.add_argument('--web-dir', type=Path, default=ROOT / 'web/dist', help='本次前端生产构建目录')
    parser.add_argument('--root', help='仓库.runtime/verify中尚不存在的隔离证据根')
    parser.add_argument('--browser', type=Path, default=Path('C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'), help='本机受信Edge路径，不自动下载')
    parser.set_defaults(rclone=None, ytdlp=None, ffmpeg=None, web_url='')
    args = parser.parse_args()
    args.binary = args.binary.resolve()
    args.worker_binary = args.worker_binary.resolve()
    root: Path = new_run_root(args.root, 'jmcomic-search-batch')
    environment = clean_environment()
    os.environ.clear()
    os.environ.update(environment)
    service: Path = root / 'service'
    service.mkdir()
    artifacts = {'application': file_identity(args.binary), 'worker': file_identity(args.worker_binary),
                 'frontend': frontend_identity(args.web_dir.resolve()), 'script': file_identity(Path(__file__).resolve())}
    shutil.copytree(args.web_dir.resolve(), root / 'web')
    shutil.copyfile(__file__, root / 'verify_jmcomic_search_batch.py')
    harness: JMComicHarness = JMComicHarness(args, service)
    harness.env['NAS_WEB_DIR'] = str(root / 'web')
    passed: bool = False
    cleanup_failed: bool = False
    errors: list[str] = []  # 页面异常仅计数，不写可能包含私密上下文的原文。
    check: SearchBatchCheck | None = None
    legacy_checks: list[str] = []  # 单本选章、进度与编号批次回归的实际断言。
    failure: str | None = None  # 仅发布异常类别与固定阶段。
    try:
        source = harness.initialize()
        second_source = harness.source('jmcomic', '第二个隔离漫画来源')
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(executable_path=str(args.browser), headless=True)
            try:
                context = browser.new_context(viewport={'width': 1440, 'height': 1000}, reduced_motion='reduce')
                context.add_cookies([{'name': cookie.name, 'value': cookie.value, 'url': harness.base} for cookie in harness.client.cookies])
                page: Page = context.new_page()
                page.on('pageerror', lambda error: errors.append(type(error).__name__))
                page.goto(harness.base + '/#collection')
                expect(page.get_by_role('button', name='漫画搜索下载', exact=True)).to_be_enabled(timeout=30000)
                check = SearchBatchCheck(page, root, harness, source['id'], second_source['id'])
                check.check(frontend_identity(root / 'web') == artifacts['frontend'], '隔离服务使用本次前端构建的逐字节副本')
                check.selection_edges()
                check.cap_and_layout()
                check.preview_failures()
                check.source_preview_races()
                check.real_import()
                check.stage = '既有流程回归'
                legacy = AdvancedCheck(page, root)
                try:
                    legacy.selected_flow()
                    legacy.page_progress()
                    legacy.batch_edges()
                finally:
                    legacy_checks = legacy.assertions
                check.check(not errors, '全部浏览器场景没有未处理页面异常')
                passed = True
            finally:
                if check is not None and not passed:
                    page.screenshot(path=str(root / 'failure.png'), full_page=True)
                browser.close()
    except Exception as error:
        failure = type(error).__name__
        print('验证未通过：' + (check.stage if check else '初始化') + ' / ' + failure, flush=True)
    finally:
        try:
            harness.close()
        except BaseException:
            cleanup_failed = True
            passed = False
        checks: list[str] = (check.assertions if check else []) + legacy_checks
        result: dict[str, Any] = {'passed': passed, 'assertions': len(checks), 'checks': checks,
                                  'stage': check.stage if check else '初始化', 'failure': failure,
                                  'cleanupFailed': cleanup_failed, 'unhandledErrors': len(errors),
                                  'artifacts': artifacts, 'realApplication': True, 'realWorker': True,
                                  'upstreamProtocolFixture': True, 'controlledUIResponses': True,
                                  'pythonBridgeExecuted': False, 'realSiteSearch': False,
                                  'realSiteDownload': False, 'targetNAS': False}
        write_json(root / 'result.json', result)
        print(f'漫画搜索多选验收：passed={passed}，断言={len(checks)}，证据={root.relative_to(ROOT)}', flush=True)
    return 0 if passed and not cleanup_failed else 1


if __name__ == '__main__':
    raise SystemExit(run_cli(main))
