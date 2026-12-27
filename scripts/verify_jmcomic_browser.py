"""按场景验证隔离真实应用的漫画基础与高级页面，不访问真实漫画站点。"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import time
from typing import Any
from urllib.parse import urlsplit

from playwright.sync_api import Browser, Page, Route, expect, sync_playwright

from project_env import ROOT, run_cli


class BrowserCheck:
    """保留独立断言与截图，区分真实接口链路和可控响应专项。"""

    def __init__(self, page: Page, output: Path) -> None:
        """绑定本次页面及证据目录，不记录登录凭据。"""
        self.page: Page = page  # 本次自有页面。
        self.output: Path = output  # 仓库隔离证据目录。
        self.assertions: list[str] = []  # 实际通过的中文检查点。
        self.source_name: str = ''  # 表单创建并更新预算的来源，用于后续真实预览。

    def check(self, value: bool, description: str) -> None:
        """失败立即中止，避免把未执行项目记录为通过。"""
        if not value:
            raise AssertionError(description)
        self.assertions.append(description)

    def open_search(self) -> None:
        """从真实资源收集工具栏进入漫画弹窗。"""
        self.page.get_by_role('button', name='漫画搜索下载', exact=True).click()
        expect(self.page.get_by_role('dialog', name='JMComic 漫画搜索与下载')).to_be_visible()
        expect(self.page.locator('dialog[open]')).to_have_count(1)

    def source_switch(self) -> None:
        """经正式表单切换来源类型，验证隐藏配置不会泄漏到固定漫画来源。"""
        self.page.get_by_role('navigation', name='收集分区').get_by_role('button', name='来源', exact=True).click()
        self.page.get_by_role('button', name='添加来源', exact=True).click()
        kind = self.page.get_by_label('来源类型', exact=False)
        kind.select_option('rss')
        self.page.get_by_label('RSS 地址', exact=False).fill('https://example.invalid/feed')
        self.page.get_by_role('checkbox', name='允许此来源访问私网', exact=False).check()
        kind.select_option('external')
        self.page.get_by_text('高级设置：完成目录与外部入口（可稍后）', exact=True).click()
        self.page.get_by_label('浏览器中的外部应用入口', exact=False).fill('https://example.invalid/')
        kind.select_option('jmcomic')
        budget = self.page.get_by_label('单次下载最大页数', exact=True)
        expect(budget).to_have_value('1500')
        self.check(budget.get_attribute('min') == '1' and budget.get_attribute('max') == '10000' and budget.get_attribute('step') == '1', '漫画来源表单默认1500页并明确整数边界')
        budget.fill('2000')
        private = self.page.get_by_role('checkbox', name='允许此插件访问 NAS 私网', exact=False)
        expect(private).not_to_be_checked()
        private.check()
        self.source_name = '界面切换验证漫画来源' + time.strftime('%H%M%S')
        self.page.get_by_label('来源名称', exact=False).fill(self.source_name)
        with self.page.expect_request('**/api/collection/sources') as submitted:
            self.page.get_by_role('button', name='保存来源', exact=True).click()
        body: dict[str, Any] = submitted.value.post_data_json
        self.check(body.get('jmcomicMaxPages') == 2000, '实际来源保存请求携带界面自定义2000页预算')
        self.check(body['kind'] == 'jmcomic' and body.get('allowPrivate') and not body.get('externalUrl') and not body.get('url') and not body.get('path'), '来源切换清理旧授权后可显式保存JMComic私网权限')
        expect(self.page.get_by_role('dialog', name='JMComic 漫画搜索与下载')).to_be_visible()
        self.check(self.page.locator('dialog[open]').count() == 1, '保存漫画来源后单弹窗进入搜索')
        self.page.keyboard.press('Escape')
        card = self.page.locator('.collection-card').filter(has=self.page.get_by_role('heading', name=self.source_name, exact=True))
        card.get_by_role('button', name='编辑', exact=True).click()
        expect(budget).to_have_value('2000')
        budget.fill('1750')
        self.page.get_by_role('button', name='保存来源', exact=True).click()
        expect(self.page.get_by_role('dialog', name='JMComic 漫画搜索与下载')).to_be_visible()
        self.page.keyboard.press('Escape')
        # 启停使用完整来源更新，必须携带刚保存的自定义预算。
        for action, state in (('停用', '已停用'), ('启用', '已启用')):
            with self.page.expect_request('**/api/collection/sources/*') as toggled:
                card.get_by_role('button', name=action, exact=True).click()
            self.check(toggled.value.post_data_json.get('jmcomicMaxPages') == 1750, f'{action}来源请求保留1750页预算')
            expect(card.locator('.status-pill')).to_have_text(state)
        card.get_by_role('button', name='编辑', exact=True).click()
        expect(budget).to_have_value('1750')
        self.check(True, '来源编辑保存并启停后重新打开仍为1750页')
        self.page.keyboard.press('Escape')
        self.page.get_by_role('navigation', name='收集分区').get_by_role('button', name='概览', exact=True).click()

    def search(self, query: str) -> None:
        """经真实应用接口提交关键词，等待明确结果或错误。"""
        self.page.locator('#jmcomic-query').fill(query)
        self.page.get_by_role('button', name='搜索漫画', exact=True).click()
        expect(self.page.get_by_text('正在搜索漫画…', exact=True)).to_be_hidden(timeout=30000)

    def layout(self, width: int, theme: str) -> None:
        """断言当前窗口和原生弹窗没有横向溢出且沿用表单内边距。"""
        self.page.set_viewport_size({'width': width, 'height': 960})
        if self.page.locator('html').get_attribute('data-theme') != theme:
            self.page.get_by_role('button', name='切换到浅色主题' if theme == 'light' else '切换到深色主题').click()
        self.open_search()
        self.search('fixture')
        metrics: dict[str, Any] = self.page.evaluate('''() => {
          const dialog = document.querySelector('dialog[open]');
          const form = dialog.querySelector('.collection-form');
          return {document: document.documentElement.scrollWidth <= innerWidth,
            dialog: dialog.scrollWidth <= dialog.clientWidth + 1,
            form: form.scrollWidth <= form.clientWidth + 1,
            padding: parseFloat(getComputedStyle(form).paddingLeft)};
        }''')
        self.check(all(metrics[key] for key in ('document', 'dialog', 'form')), f'{width}px {theme} 页面与漫画弹窗无横向溢出')
        self.check(metrics['padding'] == (18 if width <= 600 else 26), f'{width}px {theme} 沿用现有表单内边距')
        self.page.screenshot(path=str(self.output / f'jmcomic-{width}-{theme}.png'), full_page=True)
        self.page.keyboard.press('Escape')
        expect(self.page.locator('dialog[open]')).to_have_count(0)
        self.check(self.page.get_by_role('button', name='漫画搜索下载', exact=True).evaluate('(node) => node === document.activeElement'), 'Escape关闭后焦点恢复到漫画入口')

    def cover_and_jump(self, width: int, theme: str) -> None:
        """验证结果封面、预览封面与跨页跳转，失败重试使用明确的网络故障注入。"""
        self.page.set_viewport_size({'width': width, 'height': 940})
        if self.page.locator('html').get_attribute('data-theme') != theme:
            self.page.get_by_role('button', name='切换到浅色主题' if theme == 'light' else '切换到深色主题').click()
        covers: list[str] = []
        previews: list[str] = []
        tasks: list[str] = []
        pages: list[int] = []

        def observe(request: Any) -> None:
            """仅记录已知接口路径和页码，验证没有预取或隐式提交。"""
            path: str = urlsplit(request.url).path
            if path.endswith('/jmcomic/cover') or '/jmcomic/covers/' in path:
                covers.append(path)
            elif path == '/api/collection/previews' and request.method == 'POST':
                previews.append(path)
            elif path == '/api/collection/tasks' and request.method == 'POST':
                tasks.append(path)
            elif path.endswith('/jmcomic/search'):
                pages.append(request.post_data_json['page'])

        self.page.on('request', observe)
        try:
            self.open_search()
            self.page.get_by_text('高级搜索筛选', exact=True).click()
            self.page.locator('#jmcomic-order').select_option('mv')
            self.page.locator('#jmcomic-time').select_option('w')
            self.search('jump')
            first = self.page.locator('[data-search-album-id="1001"]')
            second = self.page.locator('[data-search-album-id="1002"]')
            first_cover = first.get_by_role('button', name='查看封面', exact=True)
            expect(first_cover).to_be_enabled()
            self.check(not covers and not previews and not tasks, f'{width}px 搜索只读取结果，不预取封面或创建预览和任务')
            if width == 375:
                self.page.route('**/jmcomic/covers/1001', lambda route: route.abort('failed'), times=1)
                first_cover.click()
                expect(first.get_by_role('alert')).to_contain_text('封面加载失败')
                expect(first.get_by_role('button', name='选择并预览')).to_be_enabled()
                first_cover = first.get_by_role('button', name='重试封面', exact=True)
            cover_count: int = len(covers)
            with self.page.expect_response('**/jmcomic/covers/1001') as direct_cover:
                first_cover.click()
            expect(first.get_by_role('img')).to_be_visible()
            self.check(direct_cover.value.ok and len(covers) == cover_count + 1 and not previews and not tasks, f'{width}px 结果行每次只读选中封面，无需下载预览或任务')
            second.get_by_role('button', name='查看封面', exact=True).click()
            expect(second.get_by_role('img')).to_be_visible()
            expect(first.get_by_role('img')).to_have_count(0)
            first.get_by_role('checkbox').check()
            cover_count = len(covers)
            pager = self.page.get_by_role('navigation', name='漫画搜索分页')
            page_input = pager.get_by_label('跳转页码')
            jump = pager.get_by_role('button', name='跳转', exact=True)
            for invalid in ('', '0', '-1', '1.5', '1e1', '4'):
                page_input.fill(invalid)
                jump.click()
                expect(pager.get_by_role('alert')).to_contain_text('正整数页码')
                expect(first).to_be_visible()
            self.check(pages == [1], f'{width}px 非法页码不会触发请求或清空结果')
            page_input.fill('3')
            with self.page.expect_request('**/jmcomic/search') as request:
                page_input.press('Enter')
            self.check(request.value.post_data_json == {'query': 'jump', 'page': 3, 'orderBy': 'mv', 'time': 'w'}, f'{width}px 回车直达第3页并保留搜索条件')
            third = self.page.locator('[data-search-album-id="1004"]')
            expect(third).to_be_visible()
            expect(page_input).to_be_focused()
            expect(self.page.locator('.jmcomic-results img')).to_have_count(0)
            expect(pager.get_by_text('第 3 页 / 共 3 页', exact=True)).to_be_visible()
            expect(self.page.get_by_role('button', name='预览已选 1 本')).to_be_enabled()
            self.check(pages == [1, 3], f'{width}px 跳转不请求中间页且保留跨页选择与键盘焦点')
            if width == 375:
                self.search('jump-error')
                page_input.fill('3')
                jump.click()
                expect(pager.get_by_role('alert')).to_contain_text('无法读取第 3 页')
                expect(first).to_be_visible()
                self.check(True, '真实分页失败保留原页，可直接修改页码重试')
                self.search('jump-legacy')
                page_input.fill('8')
                jump.click()
                expect(pager.get_by_role('alert')).to_contain_text('第 8 页没有可用结果')
                expect(first).to_be_visible()
                self.check(True, '旧执行端无总页数时，空的越界页不覆盖现有结果')
                page_input.fill('3')
                jump.click()
                expect(third).to_be_visible()
            third.get_by_role('button', name='选择并预览').click()
            single = self.page.get_by_role('article', name='漫画下载预览')
            show = single.get_by_role('button', name='查看封面', exact=True)
            expect(show).to_be_visible()
            expect(single.get_by_role('img')).to_have_count(0)
            self.check(len(covers) == cover_count and not tasks, f'{width}px 翻页与普通预览不预取封面或提交任务')
            if width == 375:
                self.page.route('**/jmcomic/cover', lambda route: route.abort('failed'), times=1)
                show.click()
                expect(single.get_by_role('alert')).to_be_visible()
                expect(self.page.get_by_role('button', name='确认下载并入库', exact=True)).to_be_enabled()
                cover_button = single.get_by_role('button', name='重试封面', exact=True)
            else:
                cover_button = show
            with self.page.expect_response('**/jmcomic/cover') as response:
                cover_button.click()
            image = single.get_by_role('img', name='《本地样例漫画 1004》封面', exact=True)
            expect(image).to_be_visible()
            self.page.wait_for_function("() => document.querySelector('.jmcomic-cover img')?.naturalWidth === 20")
            self.check(response.value.ok and not tasks, f'{width}px 按需封面成功解码，查看失败也不阻止原有确认流程')
            self.check(self.page.locator('dialog[open]').evaluate('(node) => node.scrollWidth <= node.clientWidth + 1'), f'{width}px {theme} 封面与跳页无横向溢出')
            self.page.screenshot(path=str(self.output / f'jmcomic-cover-{width}-{theme}.png'), full_page=True)
            single.get_by_role('button', name='收起封面', exact=True).click()
            expect(image).to_have_count(0)
            self.page.get_by_role('button', name='批量编号', exact=True).click()
            self.page.locator('#jmcomic-batch').fill('1001,1002')
            cover_count = len(covers)
            self.page.get_by_role('button', name='预览批次', exact=True).click()
            first_row = self.page.locator('[data-album-id="1001"]')
            second_row = self.page.locator('[data-album-id="1002"]')
            expect(second_row.get_by_role('button', name='查看封面', exact=True)).to_be_enabled(timeout=20000)
            self.check(len(covers) == cover_count, f'{width}px 批量预览默认不加载任何封面')
            first_row.get_by_role('button', name='查看封面', exact=True).click()
            expect(first_row.get_by_role('img')).to_be_visible()
            second_row.get_by_role('button', name='查看封面', exact=True).click()
            expect(second_row.get_by_role('img')).to_be_visible()
            expect(first_row.get_by_role('img')).to_have_count(0)
            self.check(not tasks, f'{width}px 批量仅展开一本，查看封面不会提交任务')
            self.page.get_by_role('button', name='搜索与选章', exact=True).click()
            expect(single.get_by_role('img')).to_have_count(0)
            if width == 375:
                self.page.locator('#jmcomic-album').fill('1037')
                self.page.get_by_role('button', name='预览漫画', exact=True).click()
                with self.page.expect_request('**/jmcomic/cover'):
                    single.get_by_role('button', name='查看封面', exact=True).click()
                with self.page.expect_event('requestfailed', predicate=lambda request: request.url.endswith('/jmcomic/cover')):
                    self.page.locator('#jmcomic-album').fill('1002')
                expect(single).to_have_count(0)
                self.check(True, '更换编号立即取消在途封面，不会显示上一本的响应')
                self.search('cover-duplicate')
                duplicate = self.page.locator('[data-search-album-id="1001"]')
                expect(duplicate).to_have_count(2)
                duplicate.first.get_by_role('button', name='查看封面', exact=True).click()
                expect(duplicate.first.get_by_role('img')).to_be_visible()
                expect(duplicate.last.get_by_role('img')).to_have_count(0)
                self.check(True, '同页出现相同漫画编号时只展开点击的行')
                self.search('cover-slow')
                with self.page.expect_request('**/jmcomic/covers/1037'):
                    self.page.locator('[data-search-album-id="1037"]').get_by_role('button', name='查看封面', exact=True).click()
                with self.page.expect_event('requestfailed', predicate=lambda request: request.url.endswith('/jmcomic/covers/1037')):
                    self.search('empty')
                expect(self.page.locator('.jmcomic-results img')).to_have_count(0)
                self.check(True, '修改搜索条件会取消在途结果封面，后续查询无需等待封面返回')
            self.page.keyboard.press('Escape')
            expect(self.page.locator('dialog[open]')).to_have_count(0)
        finally:
            self.page.remove_listener('request', observe)

    def catalogue_count_warning(self, width: int, theme: str) -> None:
        """通过真实预览接口核对单本和批量差异警告，明确不执行采集。"""
        self.page.set_viewport_size({'width': width, 'height': 960})
        if self.page.locator('html').get_attribute('data-theme') != theme:
            self.page.get_by_role('button', name='切换到浅色主题' if theme == 'light' else '切换到深色主题').click()
        self.open_search()
        warning: str = '来源标注全本 7 页，当前章节目录共 4 页；本次仅采集冻结目录列出的页面，未列出页面的完整性无法确认'
        self.page.locator('#jmcomic-album').fill('1030')
        with self.page.expect_response(lambda reply: '/api/collection/previews/pending/' in reply.url and reply.status == 200) as response:
            self.page.get_by_role('button', name='预览漫画', exact=True).click()
        payload: dict[str, Any] = response.value.json()['preview']
        self.check(payload['jmcomic']['pageCount'] == 4 and payload['jmcomic']['reportedPageCount'] == 7, f'{width}px {theme} 单本从真实应用取得目录数和来源标注')
        visible = self.page.get_by_label('漫画下载预览').get_by_text(warning, exact=True)
        expect(visible).to_be_visible(timeout=30000)
        visible.scroll_into_view_if_needed()
        expect(visible).to_be_in_viewport()
        self.check(True, f'{width}px {theme} 单本明确展示完整性未知的页数差异')
        self.page.screenshot(path=str(self.output / f'catalogue-single-{width}-{theme}.png'), full_page=True)
        self.page.get_by_role('button', name='批量编号', exact=True).click()
        self.page.locator('#jmcomic-batch').fill('1030')
        self.page.get_by_role('button', name='预览批次', exact=True).click()
        row = self.page.locator('[data-album-id="1030"]')
        expect(row.get_by_text(warning, exact=True)).to_be_visible(timeout=30000)
        row.get_by_text(warning, exact=True).scroll_into_view_if_needed()
        expect(row.get_by_text(warning, exact=True)).to_be_in_viewport()
        metrics: dict[str, bool] = self.page.evaluate('''() => {
          const dialog = document.querySelector('dialog[open]');
          const form = dialog.querySelector('.collection-form');
          return {document: document.documentElement.scrollWidth <= innerWidth,
            dialog: dialog.scrollWidth <= dialog.clientWidth + 1,
            form: form.scrollWidth <= form.clientWidth + 1};
        }''')
        self.check(all(metrics.values()), f'{width}px {theme} 长警告在批量弹窗正常换行无横向溢出')
        self.page.screenshot(path=str(self.output / f'catalogue-batch-{width}-{theme}.png'), full_page=True)
        self.page.keyboard.press('Escape')
        expect(self.page.locator('dialog[open]')).to_have_count(0)

    def flow(self) -> None:
        """覆盖真实搜索分页、失败、预览失效、下载入库与实际图片阅读。"""
        self.page.set_viewport_size({'width': 1440, 'height': 1000})
        self.open_search()
        if self.source_name:
            self.page.locator('#jmcomic-source').select_option(label=self.source_name)
        self.search('fixture')
        expect(self.page.locator('.jmcomic-results article')).to_have_count(2)
        self.page.get_by_role('button', name='下一页', exact=True).click()
        expect(self.page.get_by_text('后续页样例漫画', exact=True)).to_be_visible()
        self.check(self.page.get_by_role('button', name='下一页', exact=True).is_disabled(), '实际第二页结果禁用下一页')
        self.search('empty')
        expect(self.page.get_by_text('没有找到匹配的漫画，请更换关键词。')).to_be_visible()
        self.search('error')
        expect(self.page.locator('dialog .error-box')).to_be_visible()
        self.check(self.page.get_by_text('没有找到匹配的漫画，请更换关键词。').count() == 0, '真实接口错误不显示为空结果')
        self.search('fixture')
        self.page.get_by_role('button', name='选择并预览').first.click()
        expect(self.page.get_by_label('漫画下载预览')).to_be_visible()
        self.page.locator('#jmcomic-album').fill('1002')
        expect(self.page.get_by_label('漫画下载预览')).to_have_count(0)
        self.check(self.page.get_by_role('button', name='确认下载并入库').count() == 0, '编号改变后旧预览不能提交')
        self.page.locator('#jmcomic-album').fill('1001')
        self.page.get_by_role('button', name='预览漫画', exact=True).click()
        expect(self.page.get_by_text('漫画插件固定导入漫画库，可在入库后使用现有漫画阅读器。')).to_be_visible()
        if self.source_name:
            expect(self.page.get_by_label('漫画下载预览').get_by_text('最大 1750 页', exact=False)).to_be_visible()
            self.check(True, '实际漫画预览显示编辑后生效的1750页预算')
        self.page.get_by_role('button', name='确认下载并入库', exact=True).click()
        expect(self.page.get_by_role('button', name='打开媒体 1', exact=True)).to_be_visible(timeout=45000)
        self.check(self.page.locator('dialog[open]').count() == 1, '确认下载后先卸载漫画弹窗再显示任务详情')
        expect(self.page.get_by_text('漫画编号 1001', exact=True)).to_be_visible(timeout=10000)
        self.check(True, 'JMComic任务详情显示冻结请求中的漫画编号')
        self.page.get_by_role('button', name='打开媒体 1', exact=True).click()
        self.page.get_by_role('button', name='开始阅读', exact=True).click()
        picture = self.page.locator('.comic-pages img').first
        expect(picture).to_be_visible()
        self.page.wait_for_function('''() => { const image = document.querySelector('.comic-pages img'); return image && image.complete && image.naturalWidth > 0 }''')
        self.page.get_by_role('button', name='下一页', exact=True).click()
        self.check('2 /' in self.page.locator('.reader-footer').inner_text(), '真实入库漫画图片可加载并翻到第二页')
        self.page.screenshot(path=str(self.output / 'jmcomic-reader.png'), full_page=True)
        self.page.keyboard.press('Escape')
        self.page.wait_for_timeout(1200)
        self.page.goto(self.page.url.split('#', 1)[0] + '#collection')
        expect(self.page.get_by_role('button', name='漫画搜索下载', exact=True)).to_be_enabled()
        self.retry_repreview_flow()

    def retry_repreview_flow(self) -> None:
        """验证重试耗尽后从原任务详情返回相同来源和漫画编号的预览。"""
        self.open_search()
        if self.source_name:
            self.page.locator('#jmcomic-source').select_option(label=self.source_name)
        source_id: str = self.page.locator('#jmcomic-source').input_value()
        self.page.locator('#jmcomic-album').fill('1014')
        self.page.get_by_role('button', name='预览漫画', exact=True).click()
        expect(self.page.get_by_label('漫画下载预览')).to_be_visible()
        with self.page.expect_response(lambda response: response.url.endswith('/api/collection/tasks') and response.request.method == 'POST') as created_response:
            self.page.get_by_role('button', name='确认下载并入库', exact=True).click()
        task_id: str = created_response.value.json()['task']['id']
        expect(self.page.get_by_role('dialog', name='收集任务详情')).to_be_visible()
        expect(self.page.get_by_text('漫画编号 1014', exact=True)).to_be_visible(timeout=10000)
        expect(self.page.get_by_role('button', name='重试获取', exact=True)).to_be_visible(timeout=20000)

        fallback_message: str = '漫画插件未能完成请求，请检查来源、依赖和预算后重试'
        for _ in range(2):
            revision: int = self.page.evaluate("""async (id) => (await (await fetch('/api/collection/tasks/' + encodeURIComponent(id))).json()).task.revision""", task_id)
            self.page.get_by_role('button', name='重试获取', exact=True).click()
            self.page.wait_for_function("""async ({ id, revision, message }) => {
              const response = await fetch('/api/collection/tasks/' + encodeURIComponent(id));
              const body = await response.json();
              return body.task.state === 'failed' && body.task.revision > revision && body.task.message === message;
            }""", arg={'id': task_id, 'revision': revision, 'message': fallback_message}, timeout=30000)

        revision = self.page.evaluate("""async (id) => (await (await fetch('/api/collection/tasks/' + encodeURIComponent(id))).json()).task.revision""", task_id)
        self.page.get_by_role('button', name='重试获取', exact=True).click()
        retry_error: str = '执行端未能重试该操作，请重新预览或检查来源'
        self.page.wait_for_function("""async ({ id, revision, message }) => {
          const response = await fetch('/api/collection/tasks/' + encodeURIComponent(id));
          const body = await response.json();
          return body.task.state === 'failed' && body.task.revision > revision && body.task.message === message;
        }""", arg={'id': task_id, 'revision': revision, 'message': retry_error}, timeout=30000)
        expect(self.page.get_by_role('dialog', name='收集任务详情').get_by_text(retry_error, exact=True).first).to_be_visible()
        self.page.get_by_role('button', name='重新预览漫画', exact=True).click()
        expect(self.page.get_by_role('dialog', name='JMComic 漫画搜索与下载')).to_be_visible()
        expect(self.page.locator('#jmcomic-album')).to_have_value('1014')
        self.check(self.page.locator('#jmcomic-source').input_value() == source_id, '详情重预览保留原漫画来源，不静默切换来源')
        self.page.get_by_role('button', name='预览漫画', exact=True).click()
        expect(self.page.get_by_label('漫画下载预览')).to_be_visible(timeout=15000)
        expect(self.page.get_by_text('漫画编号 1014', exact=False)).to_be_visible()
        self.check(True, '执行端拒绝原操作重试后可在详情中重新预览漫画')
        self.page.keyboard.press('Escape')

    def controlled_edges(self) -> None:
        """仅此方法替换响应以验证UI竞态与不确定提交，不计为后端证据。"""
        self.open_search()
        self.page.locator('#jmcomic-query').fill('slow')
        self.page.get_by_role('button', name='搜索漫画', exact=True).click()
        expect(self.page.get_by_text('正在搜索漫画…', exact=True)).to_be_visible()
        self.search('empty')
        self.page.wait_for_timeout(3500)
        expect(self.page.get_by_text('没有找到匹配的漫画，请更换关键词。')).to_be_visible()
        self.check(self.page.locator('.jmcomic-results article').count() == 0, '慢搜索迟到不能覆盖后续空结果')

        def last_page(route: Route) -> None:
            """单独模拟上游末页和极长纯文本，不把响应替换计作后端验证。"""
            route.fulfill(json={'query': 'long', 'page': 1000, 'total': 100000, 'hasNext': True, 'items': [{'albumId': '1002', 'title': '超长中文标题与标签' * 20, 'tags': ['标签' * 80]}]})

        self.page.route('**/jmcomic/search', last_page)
        try:
            self.search('long')
            self.check(self.page.get_by_role('button', name='下一页', exact=True).is_disabled(), '可控响应专项：第1000页不能再请求越界页码')
            self.page.set_viewport_size({'width': 375, 'height': 960})
            self.check(self.page.locator('.jmcomic-results').evaluate('(node) => node.scrollWidth <= node.clientWidth + 1'), '可控响应专项：长标题标签在手机结果区无横向溢出')
        finally:
            self.page.unroute('**/jmcomic/search', last_page)

        def expired_preview(route: Route) -> None:
            """仅更改真实预览的有效期，验证客户端阻止过期确认。"""
            response = route.fetch()
            body: dict[str, Any] = response.json()
            if response.status == 200:
                body['preview']['expiresAt'] = '2000-01-01T00:00:00Z'
            route.fulfill(response=response, json=body)

        self.page.route('**/api/collection/previews/pending/*', expired_preview)
        try:
            self.page.locator('#jmcomic-album').fill('1002')
            self.page.get_by_role('button', name='预览漫画', exact=True).click()
            expect(self.page.get_by_text('预览已过期，请重新预览', exact=False)).to_be_visible()
            self.check(self.page.get_by_role('button', name='确认下载并入库', exact=True).is_disabled(), '可控响应专项：过期预览禁止新提交')
        finally:
            self.page.unroute('**/api/collection/previews/pending/*', expired_preview)
        self.page.locator('#jmcomic-album').fill('1002')
        self.page.get_by_role('button', name='预览漫画', exact=True).click()
        expect(self.page.get_by_label('漫画下载预览')).to_be_visible()
        bodies: list[dict[str, Any]] = []

        def interrupt_submission(route: Route) -> None:
            """中断两次提交且保留原始请求体用于对比，不实际创建任务。"""
            bodies.append(route.request.post_data_json)
            route.abort('failed')

        self.page.route('**/api/collection/tasks', interrupt_submission)
        try:
            self.page.get_by_role('button', name='确认下载并入库', exact=True).click()
            retry = self.page.get_by_role('button', name='重试原请求', exact=True)
            expect(retry).to_be_enabled()
            self.check(self.page.locator('#jmcomic-album').is_disabled(), '提交结果不确定时锁定编号与原请求')
            retry.click()
            expect(retry).to_be_enabled()
            self.check(len(bodies) == 2 and bodies[0] == bodies[1] and bool(bodies[0]['requestId']), '可控响应专项：未知提交重试保持相同UUID与完整请求体')
        finally:
            self.page.unroute('**/api/collection/tasks', interrupt_submission)
        self.page.keyboard.press('Escape')


class AddressSettingsCheck(BrowserCheck):
    """独立验证来源地址编辑与实际观察回显，不重复下载和阅读回归。"""

    def open_editor(self) -> None:
        """打开本次创建来源的地址编辑器，沿用原生单弹窗生命周期。"""
        card = self.page.locator('.collection-card').filter(has=self.page.get_by_role('heading', name=self.source_name, exact=True))
        card.get_by_role('button', name='编辑', exact=True).click()
        expect(self.page.get_by_role('dialog', name='编辑收集来源')).to_be_visible()
        self.page.get_by_text('站点与图片地址配置', exact=True).click()
        expect(self.page.locator('#jmcomic-address-apiDomains')).to_be_visible()
        expect(self.page.locator('dialog[open]')).to_have_count(1)

    def save_editor(self) -> dict[str, Any]:
        """通过正式来源接口保存，读取响应确认后关闭自动进入的搜索弹窗。"""
        with self.page.expect_response(lambda response: '/api/collection/sources' in response.url and response.request.method in ('POST', 'PATCH')) as accepted:
            self.page.get_by_role('button', name='保存来源', exact=True).click()
        self.check(accepted.value.ok, '真实来源接口接受地址表单保存')
        source: dict[str, Any] = accepted.value.json()['source']
        expect(self.page.get_by_role('dialog', name='JMComic 漫画搜索与下载')).to_be_visible()
        self.page.keyboard.press('Escape')
        expect(self.page.locator('dialog[open]')).to_have_count(0)
        return source

    def refresh_actual(self) -> dict[str, Any]:
        """通过真实应用与执行端刷新已保存来源，不模拟发现成功结果。"""
        button = self.page.get_by_role('button', name='刷新自动更新结果', exact=True)
        expect(button).to_be_enabled()
        with self.page.expect_response('**/jmcomic/addresses/refresh') as observed:
            button.click()
        self.check(observed.value.ok, '真实应用和执行端完成显式地址刷新')
        expect(self.page.get_by_text('已刷新执行端实际地址；填写的配置保持不变。', exact=True)).to_be_visible()
        return observed.value.json()['source']['jmcomicAddressStatus']

    def settings_flow(self) -> None:
        """验证默认开启、六类地址保存回显、恢复默认与独立实际地址观察。"""
        self.page.get_by_role('navigation', name='收集分区').get_by_role('button', name='来源', exact=True).click()
        defaults: dict[str, Any] = self.page.evaluate("""async () => (await (await fetch('/api/collection/capabilities')).json()).jmcomicAddressDefaults""")
        self.check(defaults['autoUpdateApi'] and defaults['autoUpdateImages'], '真实能力接口默认开启API和图床自动更新')
        self.page.get_by_role('button', name='添加来源', exact=True).click()
        self.page.get_by_label('来源类型', exact=False).select_option('jmcomic')
        self.source_name = '地址配置浏览器验证' + time.strftime('%H%M%S')
        self.page.get_by_label('来源名称', exact=False).fill(self.source_name)
        self.page.get_by_text('站点与图片地址配置', exact=True).click()
        api_auto = self.page.get_by_role('checkbox', name='自动发现 API 域名', exact=False)
        image_auto = self.page.get_by_role('checkbox', name='自动更新图床域名', exact=False)
        expect(api_auto).to_be_checked()
        expect(image_auto).to_be_checked()
        expect(self.page.locator('#jmcomic-address-apiDomains')).to_have_value('\n'.join(defaults['apiDomains']))
        self.check(self.page.get_by_role('button', name='刷新自动更新结果', exact=True).count() == 0, '新建未保存来源不提供地址联网刷新')
        created = self.save_editor()
        self.check(created['jmcomicAddresses'] == defaults, '默认开启的完整地址配置经真实来源接口保存')
        self.open_editor()
        custom: dict[str, Any] = {
            'apiDomains': ['manual-api.example.com', 'backup-api.example.com:443'],
            'imageDomains': ['manual-images.example.com'],
            'htmlDomains': ['manual-html.example.com'],
            'domainServerUrls': ['https://manual-discovery.example.com/nodes'],
            'redirectUrl': 'https://manual-entry.example.com/go',
            'publicationUrl': 'https://manual-publication.example.com/',
            'autoUpdateApi': False, 'autoUpdateImages': False,
        }  # 本地协议样例只记录配置，不连接这些示例域名。
        api_auto.uncheck()
        image_auto.uncheck()
        for field in ('apiDomains', 'imageDomains', 'htmlDomains', 'domainServerUrls'):
            self.page.locator('#jmcomic-address-' + field).fill('\n'.join(custom[field]))
        self.page.locator('#jmcomic-address-redirect').fill(custom['redirectUrl'])
        self.page.locator('#jmcomic-address-publication').fill(custom['publicationUrl'])
        expect(self.page.get_by_role('button', name='刷新自动更新结果', exact=True)).to_be_disabled()
        self.check(True, '未保存地址或自动更新策略修改时禁止刷新旧配置')
        saved = self.save_editor()
        self.check(saved['jmcomicAddresses'] == custom, 'API图床网页更新入口跳转及发布页六组配置完整持久化')
        self.open_editor()
        for field in ('apiDomains', 'imageDomains', 'htmlDomains', 'domainServerUrls'):
            expect(self.page.locator('#jmcomic-address-' + field)).to_have_value('\n'.join(custom[field]))
        expect(self.page.locator('#jmcomic-address-redirect')).to_have_value(custom['redirectUrl'])
        expect(self.page.locator('#jmcomic-address-publication')).to_have_value(custom['publicationUrl'])
        expect(api_auto).not_to_be_checked()
        expect(image_auto).not_to_be_checked()
        self.check(True, '重新编辑来源回显全部手动地址及关闭策略')
        manual_status = self.refresh_actual()
        self.check(manual_status['addresses'] == custom, '关闭自动更新时实际地址回显手动配置')
        expect(self.page.locator('.jmcomic-address-table')).to_contain_text('manual-api.example.com')
        original_api: str = self.page.locator('#jmcomic-address-apiDomains').input_value()
        self.page.locator('#jmcomic-address-apiDomains').fill(original_api + '\nunsaved.example.com')
        expect(self.page.get_by_role('button', name='刷新自动更新结果', exact=True)).to_be_disabled()
        self.page.locator('#jmcomic-address-apiDomains').fill(original_api)
        expect(self.page.get_by_role('button', name='刷新自动更新结果', exact=True)).to_be_enabled()
        self.page.get_by_role('button', name='恢复默认地址', exact=True).click()
        expect(api_auto).to_be_checked()
        expect(image_auto).to_be_checked()
        expect(self.page.locator('#jmcomic-address-apiDomains')).to_have_value('\n'.join(defaults['apiDomains']))
        expect(self.page.get_by_role('button', name='刷新自动更新结果', exact=True)).to_be_disabled()
        restored = self.save_editor()
        self.check(restored['jmcomicAddresses'] == defaults, '恢复默认仅改草稿并在保存后持久生效')
        self.open_editor()
        actual = self.refresh_actual()
        self.check(actual['addresses']['apiDomains'] == ['discovered-api.example.com'] and actual['addresses']['imageDomains'] == ['discovered-images.example.com'], '真实执行端协议样例的自动更新结果在前端回显')
        expect(self.page.locator('.jmcomic-address-table')).to_contain_text('discovered-api.example.com')
        expect(self.page.locator('.jmcomic-address-table')).to_contain_text('discovered-images.example.com')
        expect(self.page.locator('.jmcomic-address-observed time')).to_have_attribute('datetime', actual['updatedAt'])
        expect(self.page.locator('#jmcomic-address-apiDomains')).to_have_value('\n'.join(defaults['apiDomains']))
        self.check(True, '实际API图床与更新时间独立展示且不覆盖已保存配置草稿')

        def refresh_failed(route: Route) -> None:
            """仅模拟浏览器收到的502，明确不作为执行端故障验证。"""
            route.fulfill(status=502, json={'error': '地址自动更新暂时失败，请稍后重试'})

        self.page.route('**/jmcomic/addresses/refresh', refresh_failed)
        try:
            self.page.get_by_role('button', name='刷新自动更新结果', exact=True).click()
            expect(self.page.get_by_text('地址自动更新暂时失败，请稍后重试', exact=False)).to_be_visible()
            expect(self.page.locator('.jmcomic-address-table')).to_contain_text('discovered-api.example.com')
            expect(self.page.locator('.jmcomic-address-table')).to_contain_text('discovered-images.example.com')
            expect(self.page.locator('#jmcomic-address-apiDomains')).to_have_value('\n'.join(defaults['apiDomains']))
            self.check(True, 'UI-only502模拟：刷新失败保留上次实际地址和当前草稿并显示新错误')
        finally:
            self.page.unroute('**/jmcomic/addresses/refresh', refresh_failed)
        self.page.keyboard.press('Escape')
        # 重新加载正式来源列表，证明观察状态可从服务端恢复，而非仅留在字段组件内存。
        self.page.reload()
        expect(self.page.get_by_role('button', name='漫画搜索下载', exact=True)).to_be_enabled(timeout=30000)
        self.page.get_by_role('navigation', name='收集分区').get_by_role('button', name='来源', exact=True).click()

    def address_layout(self, width: int, theme: str) -> None:
        """检查地址表单及已观察状态在各尺寸主题下无溢出并保持焦点。"""
        self.page.set_viewport_size({'width': width, 'height': 960})
        if self.page.locator('html').get_attribute('data-theme') != theme:
            self.page.get_by_role('button', name='切换到浅色主题' if theme == 'light' else '切换到深色主题').click()
        self.open_editor()
        expect(self.page.locator('.jmcomic-address-table')).to_contain_text('discovered-api.example.com')
        metrics: dict[str, bool] = self.page.evaluate('''() => {
          const dialog = document.querySelector('dialog[open]');
          const form = dialog.querySelector('.collection-form');
          const fields = dialog.querySelector('.jmcomic-address-fields');
          return {document: document.documentElement.scrollWidth <= innerWidth,
            dialog: dialog.scrollWidth <= dialog.clientWidth + 1,
            form: form.scrollWidth <= form.clientWidth + 1,
            fields: fields.scrollWidth <= fields.clientWidth + 1};
        }''')
        self.check(all(metrics.values()), f'{width}px {theme}地址配置和自动更新结果无横向溢出')
        self.page.locator('.jmcomic-address-fields').screenshot(path=str(self.output / f'addresses-{width}-{theme}.png'))
        for _ in range(8):
            self.page.keyboard.press('Tab')
            self.check(self.page.evaluate("() => !document.hasFocus() || !!document.activeElement.closest('dialog[open]')"), '地址编辑器键盘焦点留在当前弹窗或浏览器工具栏')
        self.page.keyboard.press('Escape')
        expect(self.page.locator('dialog[open]')).to_have_count(0)
        card = self.page.locator('.collection-card').filter(has=self.page.get_by_role('heading', name=self.source_name, exact=True))
        self.check(card.get_by_role('button', name='编辑', exact=True).evaluate('(node) => node === document.activeElement'), f'{width}px {theme}地址编辑Escape关闭后恢复来源编辑按钮焦点')


class AdvancedCheck(BrowserCheck):
    """复用原漫画页面检查并独立标注拦截响应的界面专项。"""

    def preview_album(self, album_id: str) -> None:
        """通过正式预览接口读取目录，等待预览按钮恢复。"""
        self.page.locator('#jmcomic-album').fill(album_id)
        self.page.get_by_role('button', name='预览漫画', exact=True).click()
        expect(self.page.get_by_label('漫画下载预览')).to_be_visible(timeout=30000)
        expect(self.page.get_by_role('group', name='下载章节')).to_be_enabled()

    def filters(self) -> None:
        """验证真实请求传递白名单筛选和修改筛选后的迟到隔离。"""
        self.open_search()
        self.page.get_by_text('高级搜索筛选', exact=True).click()
        self.page.locator('#jmcomic-order').select_option('mv')
        self.page.locator('#jmcomic-time').select_option('w')
        with self.page.expect_request('**/jmcomic/search') as requested:
            self.search('fixture')
        body: dict[str, Any] = requested.value.post_data_json
        self.check(body['orderBy'] == 'mv' and body['time'] == 'w', '真实搜索请求传递浏览量与本周筛选')
        expect(self.page.locator('.jmcomic-results article')).to_have_count(2)
        self.page.locator('#jmcomic-order').select_option('tf')
        self.check(self.page.locator('.jmcomic-results article').count() == 0, '更改排序立即清除旧搜索结果')
        self.page.locator('#jmcomic-query').fill('slow')
        self.page.get_by_role('button', name='搜索漫画', exact=True).click()
        expect(self.page.get_by_text('正在搜索漫画…', exact=True)).to_be_visible()
        self.page.locator('#jmcomic-time').select_option('m')
        self.page.wait_for_timeout(3300)
        self.check(self.page.locator('.jmcomic-results article').count() == 0, '更改时间后旧慢响应不能恢复过期结果')
        self.search('empty')
        expect(self.page.get_by_text('没有找到匹配的漫画，请更换关键词。')).to_be_visible()
        self.page.keyboard.press('Escape')

    def chapter_layout(self, width: int, theme: str) -> None:
        """检查章节和批量两种内容在明暗主题各尺寸下的真实布局。"""
        self.page.set_viewport_size({'width': width, 'height': 960})
        if self.page.locator('html').get_attribute('data-theme') != theme:
            self.page.get_by_role('button', name='切换到浅色主题' if theme == 'light' else '切换到深色主题').click()
        self.open_search()
        self.preview_album('1010')
        self.page.locator('.jmcomic-chapters').screenshot(path=str(self.output / f'advanced-{width}-{theme}-chapter-fields.png'))
        for mode in ('chapters', 'batch'):
            if mode == 'batch':
                self.page.get_by_role('button', name='批量编号', exact=True).click()
                self.page.locator('#jmcomic-batch').fill('1001\n1999\n1011')
                self.page.get_by_role('button', name='预览批次', exact=True).click()
                expect(self.page.locator('[data-album-id="1011"]')).to_be_visible(timeout=30000)
                expect(self.page.get_by_role('button', name='预览批次', exact=True)).to_be_enabled()
            metrics: dict[str, bool] = self.page.evaluate('''() => {
              const dialog = document.querySelector('dialog[open]');
              const form = dialog.querySelector('.collection-form');
              return {document: document.documentElement.scrollWidth <= innerWidth,
                dialog: dialog.scrollWidth <= dialog.clientWidth + 1,
                form: form.scrollWidth <= form.clientWidth + 1};
            }''')
            self.check(all(metrics.values()), f'{width}px {theme} {mode}无横向溢出')
            self.page.screenshot(path=str(self.output / f'advanced-{width}-{theme}-{mode}.png'), full_page=True)
        focus_checks: list[bool] = []  # 连续巡航作为一个可重复的焦点检查点。
        for _ in range(12):
            self.page.keyboard.press('Tab')
            focus_checks.append(self.page.evaluate('''() => !document.hasFocus() ||
              !!document.activeElement.closest('dialog[open]')'''))
        self.check(all(focus_checks), '连续键盘巡航焦点保持在当前原生弹窗或浏览器工具栏')
        self.page.keyboard.press('Escape')
        expect(self.page.locator('dialog[open]')).to_have_count(0)
        self.check(self.page.get_by_role('button', name='漫画搜索下载', exact=True).evaluate('(node) => node === document.activeElement'), '高级页面Escape关闭后恢复入口焦点')

    def selected_flow(self) -> None:
        """真实读取超预算目录、重新绑定小章节并完成入库和图片阅读。"""
        self.page.set_viewport_size({'width': 1440, 'height': 1000})
        self.open_search()
        self.preview_album('1011')
        confirm = self.page.get_by_role('button', name='确认下载并入库', exact=True)
        self.check(confirm.is_disabled(), '超预算全本只展示目录且禁止确认')
        self.page.locator('.jmcomic-chapters input[value="12"]').uncheck()
        self.check(confirm.is_disabled(), '改变章节后旧预览禁止确认')
        with self.page.expect_request('**/api/collection/previews') as requested:
            self.page.get_by_role('button', name='更新章节预览', exact=True).click()
        expect(confirm).to_be_enabled(timeout=30000)
        self.check(requested.value.post_data_json['chapterIds'] == ['11'], '新预览只提交选中的小章节编号')
        expect(self.page.get_by_text('本次绑定 1 个章节 · 2 页', exact=False)).to_be_visible()
        confirm.click()
        expect(self.page.get_by_role('button', name='打开媒体 1', exact=True)).to_be_visible(timeout=45000)
        self.check(self.page.locator('dialog[open]').count() == 1, '选章确认后单弹窗切换到真实任务详情')
        self.page.get_by_role('button', name='打开媒体 1', exact=True).click()
        self.page.get_by_role('button', name='开始阅读', exact=True).click()
        self.page.wait_for_function('''() => { const i = document.querySelector('.comic-pages img');
          return i && i.complete && i.naturalWidth > 0 }''')
        self.page.get_by_role('button', name='下一页', exact=True).click()
        self.check('2 / 2' in self.page.locator('.reader-footer').inner_text(), '选中两页章节实际发布入库并可阅读第二页')
        self.page.screenshot(path=str(self.output / 'advanced-selected-reader.png'), full_page=True)
        self.page.keyboard.press('Escape')
        self.page.wait_for_timeout(1000)
        self.page.goto(self.page.url.split('#', 1)[0] + '#collection')
        expect(self.page.get_by_role('button', name='漫画搜索下载', exact=True)).to_be_enabled()

    def controlled_titles(self) -> None:
        """只替换展示文本，明确标记长标题换行专项而非后端目录证据。"""
        self.page.set_viewport_size({'width': 375, 'height': 960})

        def long_titles(route: Route) -> None:
            """保留真实预览身份与计数，仅模拟有界的长中文标题。"""
            response = route.fetch()
            body: dict[str, Any] = response.json()
            if response.status == 200:
                body['preview']['title'] = '超长漫画展示标题' * 25
                for chapter in body['preview']['jmcomic']['chapters']:
                    chapter['title'] = '超长章节展示名称' * 30
            route.fulfill(response=response, json=body)

        self.page.route('**/api/collection/previews/pending/*', long_titles)
        try:
            self.open_search()
            self.preview_album('1004')
            self.check(self.page.locator('.jmcomic-chapters').evaluate('(node) => node.scrollWidth <= node.clientWidth + 1'), 'UI可控文本：手机长章节标题换行且无横向溢出')
            self.page.locator('.jmcomic-chapters').screenshot(path=str(self.output / 'advanced-long-chapters.png'))
            self.page.keyboard.press('Escape')
        finally:
            self.page.unroute('**/api/collection/previews/pending/*', long_titles)

    def page_progress(self) -> None:
        """观察真实worker进度响应与原生进度条，不以界面模拟充当下载证据。"""
        self.open_search()
        self.preview_album('1010')
        self.page.get_by_role('button', name='确认下载并入库', exact=True).click()
        progress = self.page.locator('dialog progress')
        expect(progress).to_be_visible(timeout=30000)
        self.page.wait_for_function('''() => { const p = document.querySelector('dialog progress');
          return p && p.value > 0 && p.value < p.max && p.max === 8 }''', timeout=30000)
        self.check(True, '真实获取期间原生progress显示非零且未完成的8页进度')
        self.page.screenshot(path=str(self.output / 'advanced-page-progress.png'), full_page=True)
        expect(self.page.get_by_role('button', name='打开媒体 1', exact=True)).to_be_visible(timeout=45000)
        self.check(True, '进度完成后仍经过真实发布和漫画库入库')
        self.page.keyboard.press('Escape')

    def batch_edges(self) -> None:
        """实际预览与部分受理，单独拦截未知提交验证完整原请求重试。"""
        self.open_search()
        self.page.get_by_role('button', name='批量编号', exact=True).click()
        batch = self.page.locator('#jmcomic-batch')
        batch.fill('\n'.join(str(value) for value in range(2001, 2012)))
        self.page.get_by_role('button', name='预览批次', exact=True).click()
        self.check(self.page.locator('[data-album-id]').count() == 0, '超过10本的批次在预览前被拒绝')
        batch.fill('1001,1001')
        self.page.get_by_role('button', name='预览批次', exact=True).click()
        self.check(self.page.locator('[data-album-id]').count() == 0, '重复漫画编号在预览前被拒绝')
        batch.fill('1001\n1999\n1002\n1011')
        self.page.get_by_role('button', name='预览批次', exact=True).click()
        expect(self.page.get_by_role('button', name='确认下载 2 本', exact=True)).to_be_enabled(timeout=30000)
        expect(self.page.locator('[data-album-id="1999"] .error-box')).to_be_visible()
        self.check(True, '单本预览失败和超预算目录不阻止其余两本确认')
        submitted: list[dict[str, Any]] = []

        def partial_submission(route: Route) -> None:
            """仅第二本中断响应，第一本通过真实服务受理并留在批次中。"""
            submitted.append(route.request.post_data_json)
            if len(submitted) == 1:
                route.continue_()
            else:
                route.abort('failed')

        self.page.route('**/api/collection/tasks', partial_submission)
        try:
            self.page.get_by_role('button', name='确认下载 2 本', exact=True).click()
            retry = self.page.get_by_role('button', name='重试未受理条目 1 本', exact=True)
            expect(retry).to_be_enabled(timeout=30000)
            expect(self.page.locator('[data-album-id="1001"]').get_by_role('button', name='查看收集任务', exact=True)).to_be_visible()
            self.check(self.page.locator('#jmcomic-source').is_disabled() and batch.is_disabled(), '部分提交后来源与批次被锁定且已受理任务可查看')
            self.check(self.page.get_by_role('button', name='搜索与选章', exact=True).is_disabled(), '未知结果不能通过切换模式丢弃冻结请求')
            # 仅控制浏览器时间，确认未知原请求不受客户端预览过期门禁阻断。
            self.page.evaluate('Date.now = () => 4102444800000')
            self.page.wait_for_timeout(1200)
            retry.click()
            expect(retry).to_be_enabled()
            self.check(len(submitted) == 3 and submitted[1] == submitted[2] and submitted[0]['requestId'] != submitted[1]['requestId'], 'UI可控异常：过期后未知条目复用完整UUID/body且成功条目不重发')
        finally:
            self.page.unroute('**/api/collection/tasks', partial_submission)
            self.page.evaluate('delete Date.now; Date.now = () => new Date().getTime()')
        self.page.screenshot(path=str(self.output / 'advanced-batch-partial.png'), full_page=True)
        self.page.keyboard.press('Escape')


def main() -> None:
    """只连接本任务明确提供的隔离回环实例，关闭自有浏览器并写结果。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--case', choices=('core', 'advanced', 'address-settings', 'catalogue-count', 'cover-jump'), default='core', help='只运行所选场景：core基础入口与阅读，advanced筛选选章批量进度，address-settings地址编辑，catalogue-count单本与批量页数差异警告')
    parser.add_argument('--info', type=Path, required=True, help='verify_jmcomic.py --serve生成的隔离browser.json')
    parser.add_argument('--browser', type=Path, default=Path('C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'), help='本机受信浏览器可执行文件')
    args = parser.parse_args()
    info_file: Path = args.info.resolve()
    if not info_file.is_relative_to((ROOT / '.runtime/verify').resolve()):
        parser.error('只允许仓库.runtime/verify内的隔离服务')
    info: dict[str, str] = json.loads(info_file.read_text(encoding='utf-8'))
    base = urlsplit(info['base'])
    credential_file: Path = Path(info['credentialFile']).resolve()
    if (base.scheme != 'http' or base.hostname != '127.0.0.1' or not base.port
            or base.username or base.password or base.path or base.query or base.fragment
            or credential_file.parent != info_file.parent):
        parser.error('只允许隔离回环服务')
    credentials: dict[str, str] = json.loads(credential_file.read_text(encoding='utf-8'))
    output: Path = info_file.parent / ('browser-' + args.case + '-' + time.strftime('%H%M%S'))
    output.mkdir()
    print('开始漫画浏览器验证，场景：' + args.case, flush=True)
    passed: bool = False
    errors: list[str] = []
    check: BrowserCheck | None = None
    try:
        with sync_playwright() as playwright:
            browser: Browser = playwright.chromium.launch(executable_path=str(args.browser), headless=True)
            try:
                page: Page = browser.new_page(viewport={'width': 1440, 'height': 1000})
                page.on('pageerror', lambda error: errors.append(str(error)))
                page.goto(info['base'] + '/#collection')
                page.get_by_placeholder('输入你的用户名').fill(credentials['username'])
                page.locator('#auth-password').fill(credentials['password'])
                page.get_by_role('button', name='进入内容空间').click()
                expect(page.get_by_role('button', name='漫画搜索下载', exact=True)).to_be_enabled(timeout=30000)
                check = AdvancedCheck(page, output) if args.case == 'advanced' else AddressSettingsCheck(page, output) if args.case == 'address-settings' else BrowserCheck(page, output)
                # 每次只运行明确选择的场景，避免基础流程随高级专项重复执行。
                if args.case == 'cover-jump':
                    for width, theme in ((375, 'light'), (768, 'dark'), (1024, 'light'), (1440, 'dark')):
                        check.cover_and_jump(width, theme)
                elif args.case == 'catalogue-count':
                    for width in (375, 768, 1024, 1440):
                        for theme in ('light', 'dark'):
                            check.catalogue_count_warning(width, theme)
                elif isinstance(check, AddressSettingsCheck):
                    check.settings_flow()
                    for width in (375, 768, 1024, 1440):
                        for theme in ('light', 'dark'):
                            check.address_layout(width, theme)
                elif isinstance(check, AdvancedCheck):
                    check.filters()
                    for width in (375, 768, 1024, 1440):
                        for theme in ('light', 'dark'):
                            check.chapter_layout(width, theme)
                    check.controlled_titles()
                    check.selected_flow()
                    check.page_progress()
                    check.batch_edges()
                else:
                    check.source_switch()
                    for width in (375, 768, 1024, 1440):
                        for theme in ('light', 'dark'):
                            check.layout(width, theme)
                    check.flow()
                    check.controlled_edges()
                check.check(not errors, '浏览器无未处理页面异常')
                passed = True
            finally:
                if check is not None and not passed:
                    page.screenshot(path=str(output / 'failure.png'), full_page=True)
                browser.close()
    finally:
        report: dict[str, Any] = {'passed': passed, 'case': args.case, 'assertions': len(check.assertions) if check else 0, 'checks': check.assertions if check else [], 'pageErrors': errors, 'realApplication': True, 'realWorker': True, 'upstreamProtocolFixture': True, 'controlledUIResponses': args.case != 'catalogue-count', 'pythonBridgeExecuted': False, 'realSiteSearch': False, 'realSiteDownload': False}
        (output / 'result.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
        print(json.dumps({'passed': passed, 'case': args.case, 'assertions': report['assertions'], 'evidence': str(output)}, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    raise SystemExit(run_cli(main))
