"""用隔离真实应用、worker和FFmpeg验证UAV搜索多选；上游为固定离线协议样例。"""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import re
import shutil
import time
import traceback
from typing import Any

from playwright.sync_api import APIResponse, Locator, Page, Route, expect, sync_playwright

from project_env import ROOT, run_cli
from verify_account_browser import frontend_identity
from verify_baseline import clean_environment, file_identity, new_run_root, write_json
from verify_uav import UAVHarness
from verify_uav_browser import BrowserCheck


class SearchBatchCheck(BrowserCheck):
    """复用现有视频入口，区分正式应用链路与受控界面专项。"""

    def __init__(self, page: Page, output: Path, harness: UAVHarness, source_id: str, other_source_id: str) -> None:
        """绑定本次自有服务及实际创建的来源。"""
        super().__init__(page, output)
        self.harness: UAVHarness = harness  # 仅允许操作本次隔离服务。
        self.source_id: str = source_id  # 默认视频来源身份。
        self.other_source_id: str = other_source_id  # 验证不同来源失效。
        self.stage: str = '搜索选择'  # 只保存固定阶段名，避免持久化敏感错误原文。

    def open_search(self) -> None:
        """打开真实弹窗后明确选择夹具来源，不依赖服务端列表排序。"""
        super().open_search()
        self.page.locator('#uav-source').select_option(self.source_id)

    def choice(self, video_id: str) -> Locator:
        """按规范单视频编号定位原生复选框。"""
        return self.page.locator(f'.uav-results input[type="checkbox"][value="{video_id}"]')

    def row(self, video_id: str) -> Locator:
        """定位独立预览和受理事实所在批次行。"""
        return self.page.locator(f'.uav-batch-list article[data-video-id="{video_id}"]')

    def preview_selected(self, count: int) -> None:
        """只发出元数据预览，等待逐项完成后再允许确认下载。"""
        self.page.get_by_role('button', name=f'预览已选 {count} 条', exact=True).click()
        expect(self.page.locator('.uav-batch-list article')).to_have_count(count)
        expect(self.page.locator('.uav-batch-list').get_by_text(re.compile('正在预览…|等待预览'))).to_have_count(0, timeout=30000)

    def selection_edges(self) -> None:
        """真实搜索覆盖键盘、跨页、清空及输入条件失效。"""
        self.open_search()
        self.search('fixture')
        self.check(self.page.get_by_role('button', name='预览已选 0 条', exact=True).is_disabled(), '空选择禁止批量预览')
        self.choice('1001').focus()
        self.page.keyboard.press('Space')
        expect(self.choice('1001')).to_be_checked()
        self.check(True, '搜索结果原生复选框可通过键盘空格勾选')
        self.page.get_by_role('button', name='下一页', exact=True).click()
        expect(self.choice('1003')).to_be_visible()
        self.choice('1003').check()
        self.page.get_by_role('button', name='上一页', exact=True).click()
        expect(self.choice('1001')).to_be_checked()
        expect(self.page.get_by_role('button', name='预览已选 2 条', exact=True)).to_be_enabled()
        self.check(True, '同站点跨页选择按单视频编号去重并保留')
        self.page.get_by_role('button', name='搜索视频', exact=True).click()
        expect(self.page.get_by_text('正在搜索视频…', exact=True)).to_be_hidden(timeout=30000)
        expect(self.choice('1001')).to_be_checked()
        self.check(self.page.get_by_role('button', name='预览已选 2 条', exact=True).is_enabled(), '同条件重新搜索保留跨页选择且不重复计数')
        self.page.locator('.uav-selection summary').click()
        self.page.get_by_role('button', name='取消选择视频 1003', exact=True).click()
        expect(self.page.get_by_role('button', name='预览已选 1 条', exact=True)).to_be_enabled()
        self.check(True, '已选摘要可直接取消另一页条目')
        self.page.get_by_role('button', name='清空已选', exact=True).click()
        self.check(self.page.locator('.uav-results input:checked').count() == 0, '清空选择同步复选框状态')
        self.page.get_by_role('button', name='全选本页', exact=True).click()
        expect(self.page.get_by_role('button', name='预览已选 2 条', exact=True)).to_be_enabled()
        self.check(self.page.locator('.uav-results input:checked').count() == 2, '全选只追加当前页未选视频')
        self.page.locator('#uav-query').fill('changed')
        self.check(self.page.locator('.uav-results article').count() == 0 and self.page.locator('.uav-selection').count() == 0, '修改关键词清理旧搜索与跨页选择')
        self.search('fixture')
        self.choice('1001').check()
        self.page.locator('#uav-source').select_option(self.other_source_id)
        self.check(self.page.locator('.uav-selection').count() == 0, '切换同修订号不同来源清理选择')
        self.page.locator('#uav-source').select_option(self.source_id)
        self.search('fixture')
        self.choice('1001').check()
        self.page.get_by_label('视频站点', exact=False).select_option('huangguo')
        self.check(self.page.locator('.uav-selection').count() == 0, '切换站点清理旧身份选择')
        self.search('fixture')
        self.choice('huangguo-42-ep-1').check()
        self.choice('huangguo-42-ep-2').check()
        self.preview_selected(2)
        self.check(self.row('huangguo-42-ep-1').count() == self.row('huangguo-42-ep-2').count() == 1, '黄果同剧两个单集保持独立批次身份')
        self.page.keyboard.press('Escape')
        self.open_search()
        self.search('fixture')
        self.choice('1001').check()
        self.page.get_by_text('访问方式、镜像、线路与画质', exact=True).click()
        self.page.get_by_label('视频画质', exact=False).select_option('720')
        self.check(self.page.locator('.uav-results article').count() == 0 and self.page.locator('.uav-selection').count() == 0, '更改画质清理未提交选择')
        self.search('slow')
        self.search('empty')
        self.page.wait_for_timeout(3300)
        self.check(self.page.locator('.uav-results article').count() == 0, '迟到搜索不会恢复旧选择')
        self.page.keyboard.press('Escape')
        self.open_search()
        self.search('fixture')
        self.check(self.page.locator('.uav-results input:checked').count() == 0, '关闭重开弹窗不保留账号选择')
        self.page.keyboard.press('Escape')

    def cap_and_layout(self) -> None:
        """用明确受控搜索验证10项上限、长标题、触控和主题布局。"""
        self.stage = '受控上限与布局'

        def bounded_results(route: Route) -> None:
            """只替换搜索文本，不将此列表当作真实上游结果。"""
            body: dict[str, Any] = route.request.post_data_json
            route.fulfill(json={'site': body['site'], 'query': body['query'], 'page': body['page'], 'hasNext': False,
                                'items': [{'videoId': str(2001 + index), 'title': '多选长标题中文 / 标点 ' * 12 + str(index), 'duration': ''} for index in range(12)]})

        self.page.route('**/uav/search', bounded_results)
        try:
            self.open_search()
            self.search('bounded-ui')
            self.check(self.page.get_by_role('button', name='全选本页', exact=True).is_disabled(), '整页12条超过10条预算时禁止静默截断全选')
            for index in range(10):
                self.choice(str(2001 + index)).check()
            expect(self.page.get_by_role('button', name='预览已选 10 条', exact=True)).to_be_enabled()
            self.check(self.choice('2011').is_disabled() and self.choice('2012').is_disabled(), '10条已选后禁用其余勾选')
            self.choice('2001').uncheck()
            self.check(self.choice('2011').is_enabled(), '取消选择即时释放批次数量')
            self.choice('2011').check()
            for width in (375, 768, 1024, 1440):
                for theme in ('light', 'dark'):
                    self.page.set_viewport_size({'width': width, 'height': 960})
                    self.page.evaluate('(theme) => document.documentElement.dataset.theme = theme', theme)
                    self.page.evaluate('() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))')
                    metrics: dict[str, bool] = self.page.evaluate('''() => {
                      const dialog = document.querySelector('dialog[open]');
                      const form = dialog.querySelector('.collection-form');
                      const labels = [...dialog.querySelectorAll('.uav-results label')];
                      return {document: document.documentElement.scrollWidth <= innerWidth,
                        dialog: dialog.scrollWidth <= dialog.clientWidth + 1,
                        form: form.scrollWidth <= form.clientWidth + 1,
                        touch: labels.length === 12 && labels.every(label => label.getBoundingClientRect().height >= 44)};
                    }''')
                    self.check(all(metrics.values()), f'受控UI：{width}px {theme} 长标题无横向溢出且选择区至少44px')
                    self.page.screenshot(path=str(self.output / f'uav-batch-{width}-{theme}.png'), full_page=True)
            focused: list[bool] = []  # 原生对话框允许浏览器工具栏获得焦点，禁止背景控件。
            for _ in range(15):
                self.page.keyboard.press('Tab')
                focused.append(self.page.evaluate('() => !document.hasFocus() || !!document.activeElement.closest("dialog[open]")'))
            self.check(all(focused), '批量弹窗键盘焦点不会落入背景控件')
            self.page.keyboard.press('Escape')
            self.check(self.page.get_by_role('button', name='视频搜索下载', exact=True).evaluate('(node) => node === document.activeElement'), 'Escape关闭批量弹窗恢复入口焦点')
        finally:
            self.page.unroute('**/uav/search', bounded_results)

    def preview_failures(self) -> None:
        """真实预览逐项失败不阻止其他条目，预览本身不创建任务。"""
        self.stage = '逐条预览失败'

        def failure_results(route: Route) -> None:
            """只提供指向真实预览协议样例的选择列表。"""
            route.fulfill(json={'site': 'jable', 'query': 'preview-edges', 'page': 1, 'hasNext': False,
                                'items': [{'videoId': value, 'title': '隔离预览 ' + value, 'duration': ''} for value in ('1004', '1999', '1005')]})

        self.page.route('**/uav/search', failure_results)
        try:
            self.open_search()
            self.search('preview-edges')
            self.page.get_by_role('button', name='全选本页', exact=True).click()
            self.preview_selected(3)
            expect(self.row('1999').locator('.error-box')).to_be_visible()
            expect(self.page.get_by_role('button', name='确认下载 2 条', exact=True)).to_be_enabled()
            self.check(True, '真实单条预览失败后仍继续读取后续视频')
            self.check(len(self.harness.client.json('/api/collection/tasks')['tasks']) == 0, '勾选、黄果批次及逐条预览都不会创建下载任务')
            self.page.keyboard.press('Escape')
        finally:
            self.page.unroute('**/uav/search', failure_results)

    def source_preview_races(self) -> None:
        """延迟正式预览并修改真实来源，验证代数隔离与旧循环停止。"""
        self.stage = '来源修订竞争'
        for scenario in ('single-success', 'single-error', 'batch-success', 'batch-error'):
            self.open_search()
            self.search('fixture')
            pending: list[tuple[Route, APIResponse]] = []  # 暂存本次响应，不写入凭据或正文。
            requested: list[str] = []  # 判断旧批次是否错误继续读取。

            def hold_preview(route: Route) -> None:
                """只延迟第一条，后续正常返回以暴露过期循环。"""
                requested.append(route.request.post_data_json['videoId'])
                response: APIResponse = route.fetch()
                if len(requested) == 1:
                    pending.append((route, response))
                else:
                    route.fulfill(response=response)

            self.page.route('**/api/collection/previews', hold_preview)
            try:
                if scenario.startswith('batch'):
                    self.page.get_by_role('button', name='全选本页', exact=True).click()
                    self.page.get_by_role('button', name='预览已选 2 条', exact=True).click()
                else:
                    self.page.get_by_role('button', name='选择并预览', exact=True).first.click()
                deadline: float = time.monotonic() + 30
                while not pending and time.monotonic() < deadline:
                    self.page.wait_for_timeout(100)
                assert len(pending) == 1
                source: dict[str, Any] = next(value for value in self.harness.client.json('/api/collection/sources')['sources'] if value['id'] == self.source_id)
                source['name'] += '修订'
                updated: dict[str, Any] = self.harness.set_source_enabled(source, True)
                self.page.evaluate('document.dispatchEvent(new Event("visibilitychange"))')
                expect(self.page.locator('#uav-source option').filter(has_text=updated['name'])).to_have_count(1)
                route, response = pending.pop()
                if scenario.endswith('error'):
                    route.fulfill(status=503, json={'error': '旧来源受控迟到错误'})
                else:
                    route.fulfill(response=response)
                expect(self.page.locator('#uav-query')).to_be_enabled(timeout=30000)
                expect(self.page.get_by_label('视频下载预览')).to_have_count(0)
                expect(self.page.locator('.uav-batch-list article')).to_have_count(0)
                expect(self.page.locator('dialog .error-box')).to_have_count(0)
                self.check(requested == ['1001'] and self.page.locator('.uav-selection').count() == 0, f'正式来源修订隔离迟到预览并停止过时批次：{scenario}')
                self.page.keyboard.press('Escape')
            finally:
                for route, response in pending:
                    route.fulfill(response=response)
                self.page.unroute('**/api/collection/previews', hold_preview)

    def batch_options(self) -> None:
        """逐条预览继承同一站点的公开访问、镜像、线路及画质。"""
        self.stage = '批次选项快照'
        self.open_search()
        self.page.get_by_label('视频站点', exact=False).select_option('supjav')
        self.page.get_by_text('访问方式、镜像、线路与画质', exact=True).click()
        self.page.get_by_label('访问方式', exact=False).select_option('auto')
        self.page.get_by_label('站点镜像', exact=False).select_option('supjav.com')
        self.page.get_by_label('播放线路', exact=False).select_option('ST')
        self.page.get_by_label('视频画质', exact=False).select_option('720')
        self.search('fixture')
        self.page.get_by_role('button', name='全选本页', exact=True).click()
        bodies: list[dict[str, Any]] = []  # 仅比较非秘密公开选择，不保存完整响应。

        def record_preview(route: Route) -> None:
            """记录正式预览输入，真实后端照常处理。"""
            bodies.append(route.request.post_data_json)
            route.continue_()

        self.page.route('**/api/collection/previews', record_preview)
        try:
            self.preview_selected(2)
            expect(self.page.get_by_role('button', name='确认下载 2 条', exact=True)).to_be_enabled()
            expected: dict[str, str] = {'accessMode': 'auto', 'mirror': 'supjav.com', 'route': 'ST', 'resolution': '720'}
            self.check(len(bodies) == 2 and {body['videoId'] for body in bodies} == {'1101', '1102'} and all(body.get('uavSite') == 'supjav' and body.get('uavOptions') == expected for body in bodies), '两条独立预览冻结一致的公开访问镜像线路画质选择')
            self.page.get_by_label('播放线路', exact=False).select_option('FST')
            self.check(self.page.locator('.uav-batch-list article').count() == 0 and self.page.locator('.uav-selection').count() == 0, '批次确认前改变线路立即清理旧批次和选择')
            self.check(len(self.harness.client.json('/api/collection/tasks')['tasks']) == 0, '批次选项预览仍未触发下载')
            self.page.keyboard.press('Escape')
        finally:
            self.page.unroute('**/api/collection/previews', record_preview)

    def real_import(self) -> None:
        """跨页选择两条，经真实受理后丢响应重试、入库、播放并定位已有任务。"""
        self.stage = '真实跨页批量入库'
        self.page.set_viewport_size({'width': 1440, 'height': 1000})
        self.open_search()
        self.search('fixture')
        self.choice('1001').check()
        self.page.get_by_role('button', name='下一页', exact=True).click()
        expect(self.choice('1003')).to_be_visible()
        self.choice('1003').check()
        self.preview_selected(2)
        self.check(len(self.harness.client.json('/api/collection/tasks')['tasks']) == 0, '正式跨页批次预览后仍需用户确认下载')
        bodies: list[dict[str, Any]] = []  # 内存比较完整body，不写证据。
        accepted: list[str] = []  # 正式受理的独立任务身份。

        def lose_second(route: Route) -> None:
            """真实后端已受理第二条后丢弃响应，模拟未知结果。"""
            bodies.append(route.request.post_data_json)
            response: APIResponse = route.fetch()
            assert response.status == 202
            accepted.append(response.json()['task']['id'])
            if len(bodies) == 2:
                route.abort('failed')
            else:
                route.fulfill(response=response)

        self.page.route('**/api/collection/tasks', lose_second)
        try:
            self.page.get_by_role('button', name='确认下载 2 条', exact=True).click()
            expect(self.page.get_by_role('button', name=re.compile('重试.*1 条'))).to_be_enabled(timeout=30000)
            self.check(len(bodies) == 2 and len(set(accepted)) == 2 and bodies[0]['requestId'] != bodies[1]['requestId'], '一次确认产生两个不同UUID的独立持久任务')
            self.check(self.page.get_by_role('dialog', name='UAV 视频搜索与下载').count() == 1, '首项受理仍保留整个批次弹窗')
            self.check(self.page.locator('#uav-source').is_disabled() and self.page.locator('#uav-query').is_disabled() and self.page.get_by_label('视频站点', exact=False).is_disabled(), '未知结果锁定批次来源站点和选择')
        finally:
            self.page.unroute('**/api/collection/tasks', lose_second)

        def record_retry(route: Route) -> None:
            """仅记录原请求，正式服务应返回已经受理的同一任务。"""
            bodies.append(route.request.post_data_json)
            route.continue_()

        self.page.route('**/api/collection/tasks', record_retry)
        try:
            self.page.evaluate('Date.now = () => 4102444800000')
            self.page.wait_for_timeout(1200)
            self.page.get_by_role('button', name=re.compile('重试.*1 条')).click()
            expect(self.row('1003').get_by_role('button', name='查看任务', exact=True)).to_be_visible(timeout=30000)
            self.check(len(bodies) == 3 and bodies[1] == bodies[2], '丢失已接受响应后即使预览过期仍复用原UUID和完整body')
            self.check(len(self.harness.client.json('/api/collection/tasks')['tasks']) == 2, '重试只确认未知条目且不重复创建已受理任务')
        finally:
            self.page.unroute('**/api/collection/tasks', record_retry)
            self.page.evaluate('Date.now = () => new Date().getTime()')
        for task_id in accepted:
            task: dict[str, Any] = self.harness.wait_collection(task_id, lambda entry: entry['importState'] in ('imported', 'failed'))
            self.harness.verify_video(task)
            self.check(task['importState'] == 'imported' and len(task['itemIds']) == 1, '批量条目经真实下载校验发布扫描完成入库')
            item: dict[str, Any] = self.harness.client.json(f'/api/items/{task["itemIds"][0]}')['item']
            self.check(item['type'] == 'video' and item['title'] == task['title'], '每条入库名称严格等于服务端获取并持久化的视频标题')
        self.check(self.harness.download_count('1001') == self.harness.download_count('1003') == 1, '同UUID恢复后每条视频仅下载一次')
        self.page.screenshot(path=str(self.output / 'uav-batch-accepted.png'), full_page=True)
        self.row('1001').get_by_role('button', name='查看任务', exact=True).click()
        self.page.get_by_role('button', name='打开媒体 1', exact=True).click(timeout=60000)
        self.page.get_by_role('button', name='开始播放', exact=True).click()
        self.page.wait_for_function('''() => {const media = document.querySelector('.video-stage video'); return media && media.readyState >= 2 && media.videoWidth === 160 && media.duration >= 1.9}''')
        self.check(True, '批量下载视频可以在原播放器读取真实画面和时长')
        self.page.screenshot(path=str(self.output / 'uav-batch-player.png'), full_page=True)
        self.page.keyboard.press('Escape')
        self.page.goto(self.harness.base + '/#collection')
        self.open_search()
        self.search('fixture')
        self.choice('1001').check()
        self.preview_selected(1)
        self.page.get_by_role('button', name='确认下载 1 条', exact=True).click()
        expect(self.row('1001').get_by_role('button', name='查看任务', exact=True)).to_be_visible(timeout=30000)
        self.check('已有收集任务' in self.row('1001').inner_text(), '再次选择同视频只读定位已有任务')
        self.check(len(self.harness.client.json('/api/collection/tasks')['tasks']) == 2 and self.harness.download_count('1001') == 1, '重复视频不新增任务或再次下载')
        self.page.keyboard.press('Escape')


def main() -> int:
    """启动独占服务与自有浏览器，保存身份、事实与清理结果。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', type=Path, required=True, help='本次真实主服务可执行文件')
    parser.add_argument('--worker-binary', type=Path, required=True, help='本次真实获取执行端')
    parser.add_argument('--ffmpeg', type=Path, required=True, help='用于生成、重封装及解码样例的真实FFmpeg')
    parser.add_argument('--web-dir', type=Path, default=ROOT / 'web/dist', help='本次生产前端构建')
    parser.add_argument('--root', help='仓库.runtime/verify内尚不存在的隔离目录')
    parser.add_argument('--browser', type=Path, default=Path('C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'), help='本机可用Edge路径')
    parser.set_defaults(rclone=None, ytdlp=None, web_url='')
    args = parser.parse_args()
    args.binary = args.binary.resolve()
    args.worker_binary = args.worker_binary.resolve()
    root: Path = new_run_root(args.root, 'uav-search-batch')
    environment = clean_environment()
    os.environ.clear()
    os.environ.update(environment)
    service: Path = root / 'service'
    service.mkdir()
    artifacts: dict[str, Any] = {'application': file_identity(args.binary), 'worker': file_identity(args.worker_binary),
                                 'frontend': frontend_identity(args.web_dir.resolve()), 'script': file_identity(Path(__file__).resolve())}
    shutil.copytree(args.web_dir.resolve(), root / 'web')
    shutil.copyfile(__file__, root / Path(__file__).name)
    harness: UAVHarness = UAVHarness(args, service)
    harness.env['NAS_WEB_DIR'] = str(root / 'web')
    passed: bool = False
    cleanup_failed: bool = False
    errors: list[str] = []  # 页面异常只记录数量及类别。
    check: SearchBatchCheck | None = None
    legacy_checks: list[str] = []  # 现有单条/五站/兼容链接/播放器/错误专项。
    failure: str | None = None  # 失败只保留异常类别和固定阶段。
    failure_location: list[dict[str, Any]] = []  # 仅保存源码文件名及行号，不保存错误正文或局部变量。
    try:
        source: dict[str, Any] = harness.initialize()
        other_source: dict[str, Any] = harness.source('uav', '第二个隔离视频来源')
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(executable_path=str(args.browser), headless=True)
            try:
                context = browser.new_context(viewport={'width': 1440, 'height': 1000}, reduced_motion='reduce')
                context.add_cookies([{'name': cookie.name, 'value': cookie.value, 'url': harness.base} for cookie in harness.client.cookies])
                page: Page = context.new_page()
                page.on('pageerror', lambda error: errors.append(type(error).__name__))
                page.goto(harness.base + '/#collection')
                expect(page.get_by_role('button', name='视频搜索下载', exact=True)).to_be_enabled(timeout=30000)
                check = SearchBatchCheck(page, root, harness, source['id'], other_source['id'])
                check.check(frontend_identity(root / 'web') == artifacts['frontend'], '隔离服务使用本次生产前端的逐字节副本')
                check.selection_edges()
                check.cap_and_layout()
                check.preview_failures()
                check.source_preview_races()
                check.batch_options()
                check.real_import()
                check.stage = '既有UAV流程回归'
                legacy = BrowserCheck(page, root)
                try:
                    legacy.flow()
                    legacy.options_and_urls()
                    legacy.controlled_edges()
                finally:
                    legacy_checks = legacy.assertions
                check.check(not errors, '全部浏览器场景无未处理页面异常')
                passed = True
            finally:
                if check is not None and not passed:
                    page.screenshot(path=str(root / 'failure.png'), full_page=True)
                browser.close()
    except Exception as error:
        failure = type(error).__name__
        failure_location = [{'file': Path(frame.filename).name, 'line': frame.lineno} for frame in traceback.extract_tb(error.__traceback__) if Path(frame.filename).name == Path(__file__).name]
        print('验证未通过：' + (check.stage if check else '初始化') + ' / ' + failure, flush=True)
    finally:
        try:
            harness.close()
        except BaseException:
            cleanup_failed = True
            passed = False
        checks: list[str] = (check.assertions if check else []) + legacy_checks
        result: dict[str, Any] = {'passed': passed, 'assertions': len(checks), 'checks': checks,
                                  'protocolAssertions': harness.client.passed, 'stage': check.stage if check else '初始化',
                                  'failure': failure, 'cleanupFailed': cleanup_failed, 'pageErrorCount': len(errors),
                                  'failureLocation': failure_location,
                                  'artifacts': artifacts, 'realApplication': True, 'realWorker': True, 'realFFmpeg': True,
                                  'upstreamProtocolFixture': True, 'controlledUIResponses': True,
                                  'pythonBridgeExecuted': False, 'realYtdlpExecuted': False, 'realSiteSearch': False,
                                  'realSiteDownload': False, 'targetNAS': False}
        write_json(root / 'result.json', result)
        print(f'UAV搜索多选验收：passed={passed}，浏览器断言={len(checks)}，证据={root.relative_to(ROOT)}', flush=True)
    return 0 if passed and not cleanup_failed else 1


if __name__ == '__main__':
    raise SystemExit(run_cli(main))
