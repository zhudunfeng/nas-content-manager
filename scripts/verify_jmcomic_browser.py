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
            body['preview']['expiresAt'] = '2000-01-01T00:00:00Z'
            route.fulfill(response=response, json=body)

        self.page.route('**/api/collection/previews', expired_preview)
        try:
            self.page.locator('#jmcomic-album').fill('1002')
            self.page.get_by_role('button', name='预览漫画', exact=True).click()
            expect(self.page.get_by_text('预览已过期，请重新预览', exact=False)).to_be_visible()
            self.check(self.page.get_by_role('button', name='确认下载并入库', exact=True).is_disabled(), '可控响应专项：过期预览禁止新提交')
        finally:
            self.page.unroute('**/api/collection/previews', expired_preview)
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
            body['preview']['title'] = '超长漫画展示标题' * 25
            for chapter in body['preview']['jmcomic']['chapters']:
                chapter['title'] = '超长章节展示名称' * 30
            route.fulfill(response=response, json=body)

        self.page.route('**/api/collection/previews', long_titles)
        try:
            self.open_search()
            self.preview_album('1004')
            self.check(self.page.locator('.jmcomic-chapters').evaluate('(node) => node.scrollWidth <= node.clientWidth + 1'), 'UI可控文本：手机长章节标题换行且无横向溢出')
            self.page.locator('.jmcomic-chapters').screenshot(path=str(self.output / 'advanced-long-chapters.png'))
            self.page.keyboard.press('Escape')
        finally:
            self.page.unroute('**/api/collection/previews', long_titles)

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
    parser.add_argument('--case', choices=('core', 'advanced'), default='core', help='只运行所选场景：core为基础入口与阅读，advanced为筛选、选章、批量和进度')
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
                check = AdvancedCheck(page, output) if args.case == 'advanced' else BrowserCheck(page, output)
                # 每次只运行明确选择的场景，避免基础流程随高级专项重复执行。
                if isinstance(check, AdvancedCheck):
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
        report: dict[str, Any] = {'passed': passed, 'case': args.case, 'assertions': len(check.assertions) if check else 0, 'checks': check.assertions if check else [], 'pageErrors': errors, 'realApplication': True, 'realWorker': True, 'upstreamProtocolFixture': True, 'controlledUIResponses': True, 'pythonBridgeExecuted': False, 'realSiteSearch': False, 'realSiteDownload': False}
        (output / 'result.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
        print(json.dumps({'passed': passed, 'case': args.case, 'assertions': report['assertions'], 'evidence': str(output)}, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    raise SystemExit(run_cli(main))
