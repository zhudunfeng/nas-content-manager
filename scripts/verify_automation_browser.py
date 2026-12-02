"""以真实隔离应用和浏览器验证五项自动化入口，不连接用户来源或凭据。"""

from __future__ import annotations

import sys

if __name__ == '__main__':
    sys.dont_write_bytecode = True

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import time
from typing import Any, Callable

from playwright.sync_api import Browser, Page, Route, expect, sync_playwright

from verify import generate_password
from verify_account import AccountHarness
from verify_account_browser import AccountBrowserChecks, frontend_identity
from verify_baseline import Blocked, file_identity, new_run_root, write_json
from verify_collection import Feed
from verify_downloads import Fixture


class AutomationBrowserChecks(AccountBrowserChecks):
    """复用原有进程归属和秘密保护，只操作本次媒体、来源及账号。"""

    def __init__(self, harness: AccountHarness, root: Path, password: str, feed: Feed) -> None:
        """初始化有界场景状态，所有内容均属于本轮隔离目录。"""
        super().__init__(harness, root, password)
        self.feed: Feed = feed  # 本次实际回环RSS服务。
        self.mapping: dict[str, Any] = {}  # 浏览器实际保存的映射。
        self.external: dict[str, Any] = {}  # 仅用于完成目录授权的隔离外部来源。
        self.local: dict[str, Any] = {}  # 用于目标记忆的本地来源。
        self.rss: dict[str, Any] = {}  # 模板试运行的真实来源。
        self.completed: Path = harness.root / 'media' / 'completed'  # 自有成品目录。
        self.root_id: str = ''  # 本实例实际授权根编号。

    def wait_value(self, read: Callable[[], Any], ready: Callable[[Any], bool], label: str, seconds: float = 35) -> Any:
        """在有界期限内等待真实事实，失败只输出固定中文阶段。"""
        deadline: float = time.monotonic() + seconds
        while time.monotonic() < deadline:
            value: Any = read()
            if ready(value):
                self.check(True, label)
                return value
            time.sleep(0.2)
        raise AssertionError(label)

    def fixture(self) -> None:
        """创建真实来源及文本成品，RSS基线和新增候选均实际拉取。"""
        self.stage = '准备真实隔离来源'
        self.completed.mkdir()
        (self.completed / '自动化样本.txt').write_text('第一章\n自动入库浏览器验收。\n' * 80, encoding='utf-8')
        capability: dict[str, Any] = self.harness.client.json('/api/collection/capabilities')
        self.root_id = next(row['id'] for row in capability['roots'] if Path(row['path']).resolve() == (self.harness.root / 'media').resolve())
        common: dict[str, Any] = {'enabled': True, 'rootId': self.root_id, 'path': 'completed', 'allowPrivate': False, 'refreshMinutes': 30, 'outputProfile': 'video', 'externalUrl': ''}
        self.local = self.harness.client.json('/api/collection/sources', 'POST', dict(common, kind='local', name='浏览器本地成品'))['source']
        self.external = self.harness.client.json('/api/collection/sources', 'POST', dict(common, kind='external', name='浏览器外部成品', externalService='sonarr', connection={'baseUrl': 'https://automation.invalid', 'apiKey': 'browser-fixture-key'}))['source']
        self.rss = self.harness.client.json('/api/collection/sources', 'POST', dict(common, kind='rss', name='浏览器模板RSS', url=self.feed.base, allowPrivate=True, rootId='', path=''))['source']
        refresh: str = '/api/collection/sources/' + self.rss['id'] + '/refresh'
        self.harness.client.json(refresh, 'POST', {'backfill': False})
        self.feed.entries.extend([
            Fixture('浏览器作品 S01E02 1080p', [('episode.mkv', b'fixture')]),
            Fixture('浏览器作品 S01 Complete 1080p', [('season.mkv', b'fixture')]),
            Fixture('浏览器作品 S01E03-E04 1080p', [('range.mkv', b'fixture')]),
        ])
        self.harness.client.json(refresh, 'POST', {'backfill': False})

    def capabilities(self, page: Page) -> None:
        """CLI部署页面如实只读，并通过真实检测接口更新能力事实。"""
        self.stage = '统一能力设置网页'
        page.evaluate("location.hash = '#capabilities'")
        section = page.get_by_role('region', name='统一能力设置', exact=True)
        expect(section.get_by_role('heading', name='获取与自动化能力')).to_be_visible()
        expect(section.get_by_role('button', name='检测当前能力')).to_be_enabled()
        with page.expect_response(lambda response: response.url.endswith('/api/capabilities/check')) as pending:
            section.get_by_role('button', name='检测当前能力').click()
        settings: dict[str, Any] = pending.value.json()
        self.check(pending.value.status == 200 and settings['editable'] is False, 'CLI能力网页检测真实配置并保持部署模式只读')
        self.check(section.get_by_role('button', name='仅保存设置').count() == 0, '只读部署不提供可写设置按钮')
        self.no_secrets(json.dumps(settings), '能力公开结果不含账号秘密')

    def template(self, page: Page) -> None:
        """浏览器保存生成规则并针对服务端真实候选试运行。"""
        self.stage = '订阅模板网页保存与试运行'
        page.evaluate("location.hash = '#collection'")
        page.get_by_role('button', name='订阅', exact=True).click()
        page.get_by_role('button', name='添加订阅', exact=True).first.click()
        dialog = page.get_by_role('dialog')
        dialog.get_by_label('规则名称', exact=False).fill('浏览器单集模板')
        dialog.get_by_label('RSS 来源', exact=False).select_option(self.rss['id'])
        expect(dialog.get_by_label('订阅模板', exact=False)).to_have_value('single-episode')
        dialog.get_by_label('包含关键词', exact=False).fill('浏览器作品')
        with page.expect_response(lambda response: '/subscriptions/' in response.url and response.url.endswith('/preview')) as pending:
            dialog.get_by_role('button', name='保存并试运行', exact=True).click()
        result: dict[str, Any] = pending.value.json()
        saved: dict[str, Any] = next(row for row in self.harness.client.json('/api/collection/subscriptions')['subscriptions'] if row['name'] == '浏览器单集模板')
        self.check(saved['mode'] == 'review' and saved['enabled'] is False and '(?P<season>' in saved['rule']['episodePattern'], '普通模板网页生成确定季集规则并保存为停用人工确认')
        self.check(pending.value.status == 200 and result['matched'] == 3, '模板实际试运行返回真实关键词命中候选')
        reasons: dict[str, str] = {row['title']: row['reason'] for row in result['candidates']}
        self.check('范围' in reasons['浏览器作品 S01E03-E04 1080p'] and bool(reasons['浏览器作品 S01 Complete 1080p']) and '唯一' in reasons['浏览器作品 S01E02 1080p'], '试运行分别解释季包、多集范围和单集文件核对门禁')
        page.keyboard.press('Escape')

    def create_mapping(self, page: Page) -> None:
        """网页明确授权完成目录，等待真实稳定观察与实际扫描覆盖。"""
        self.stage = '自动入库网页创建'
        page.evaluate("location.hash = '#auto-import'")
        page.get_by_role('button', name='添加自动入库映射', exact=True).click()
        dialog = page.get_by_role('dialog')
        dialog.get_by_label('外部来源', exact=False).select_option(self.external['id'])
        dialog.get_by_label('完成目录所在的授权根', exact=False).select_option(self.root_id)
        dialog.get_by_label('完成目录相对路径', exact=False).fill('completed')
        dialog.get_by_label('稳定窗口（秒）', exact=False).fill('5')
        dialog.get_by_label('内容类型', exact=False).select_option('novel')
        dialog.get_by_label('将首次发现时已存在的成品也纳入导入', exact=False).check()
        dialog.get_by_label('启用持续自动入库', exact=False).check()
        dialog.get_by_label('我确认这是外部服务的完成目录', exact=False).check()
        with page.expect_response(lambda response: response.url.endswith('/api/automation/import-mappings') and response.request.method == 'POST') as pending:
            dialog.get_by_role('button', name='保存映射', exact=True).click()
        self.mapping = pending.value.json()['mapping']
        self.check(pending.value.status == 201 and self.mapping['enabled'], '网页实际保存授权的完成目录与目标类型')
        self.wait_value(lambda: self.harness.client.json('/api/collection/tasks')['tasks'], lambda rows: any(row['sourceId'] == self.external['id'] and row['importState'] == 'imported' and row['itemIds'] for row in rows), '真实成品满足稳定窗口后经原任务和扫描实际入库')
        self.mapping = self.harness.client.json('/api/automation/import-mappings')['mappings'][0]
        self.check(self.mapping['libraryId'] > 0 and self.mapping['acceptedCount'] == 1, '首次独立库自动绑定实际编号且只受理一次')
        page.get_by_role('button', name='刷新映射', exact=True).click()
        card = page.locator('[data-mapping-id="' + self.mapping['id'] + '"]')
        card.get_by_role('button', name='编辑映射', exact=True).click()
        dialog = page.get_by_role('dialog')
        expect(dialog.get_by_label('完成目录相对路径', exact=False)).to_have_value('completed')
        expect(dialog.get_by_label('创建独立媒体库', exact=False)).not_to_be_checked()
        dialog.get_by_role('button', name='关闭', exact=True).click()
        self.check(True, '网页重开映射保留目录并显示绑定后的实际媒体库')

    def target_preference(self, page: Page) -> None:
        """验证服务端持久建议在真实本地预览中自动带入。"""
        self.stage = '入库目标记忆网页'
        self.harness.client.json('/api/automation/target-preferences', 'PUT', {'sourceId': self.local['id'], 'mode': 'register', 'contentType': 'novel', 'createLibrary': False, 'libraryId': self.mapping['libraryId'], 'revision': 0})
        page.evaluate("location.hash = '#collection'")
        self.stage = '入库目标：打开本地文件预览'
        page.get_by_role('button', name=re.compile('本地文件与自有音乐')).click()
        dialog = page.get_by_role('dialog')
        dialog.get_by_label('收集来源', exact=False).select_option(self.local['id'])
        dialog.get_by_role('button', name='开始预览', exact=True).click()
        self.stage = '入库目标：等待预览目标字段'
        expect(dialog.get_by_label('内容类型', exact=False)).to_be_visible()
        dialog.get_by_label('内容类型', exact=False).select_option('novel')
        self.stage = '入库目标：等待有效目标建议'
        expect(dialog.get_by_text('已带入上次使用且当前仍有效', exact=False)).to_be_visible()
        expect(dialog.get_by_label('已有媒体库', exact=False)).to_have_value(str(self.mapping['libraryId']))
        self.check(True, '真实本地预览自动带入服务端核验的上次小说库')
        page.keyboard.press('Escape')

    def attention(self, page: Page) -> None:
        """移动自有目录制造真实阻塞，验证知悉、跳转和修复恢复。"""
        self.stage = '需要处理网页闭环'
        missing: Path = self.completed.with_name('completed-paused')
        self.completed.rename(missing)
        try:
            self.harness.client.json('/api/automation/import-mappings/' + self.mapping['id'] + '/run', 'POST', {'revision': self.mapping['revision']})
            facts: dict[str, Any] = self.wait_value(lambda: self.harness.client.json('/api/automation/attention'), lambda value: any(row['entityId'] == self.mapping['id'] and row['state'] == 'open' for row in value['items']), '完成目录失联产生真实持久待处理项')
            fact: dict[str, Any] = next(row for row in facts['items'] if row['entityId'] == self.mapping['id'])
            page.evaluate("location.hash = '#attention'")
            card = page.locator('[data-attention-id="' + fact['id'] + '"]')
            card.get_by_role('button', name='标记已知悉', exact=True).click()
            expect(card.get_by_text('已知悉 · 仍需处理', exact=True)).to_be_visible()
            page.reload()
            expect(page.locator('[data-attention-id="' + fact['id'] + '"]').get_by_text('已知悉 · 仍需处理', exact=True)).to_be_visible()
            page.locator('[data-attention-id="' + fact['id'] + '"]').get_by_role('button', name='查看并处理', exact=True).click()
            expect(page.get_by_role('dialog')).to_be_visible()
            expect(page.get_by_role('dialog').get_by_label('完成目录相对路径', exact=False)).to_have_value('completed')
            self.check(True, '知悉刷新后仍需处理且可跳回对应映射编辑')
            page.keyboard.press('Escape')
        finally:
            missing.rename(self.completed)
        self.harness.client.json('/api/automation/import-mappings/' + self.mapping['id'] + '/run', 'POST', {'revision': self.mapping['revision']})
        self.wait_value(lambda: self.harness.client.json('/api/automation/attention?state=all'), lambda value: any(row['entityId'] == self.mapping['id'] and row['state'] == 'resolved' for row in value['items']), '修复真实目录后原待处理项自动恢复')

    def layouts(self, page: Page) -> None:
        """四宽度双主题检查新增页面和表单，保存不含秘密的截图。"""
        self.stage = '自动化响应式与键盘'
        for view, region in (('capabilities', '统一能力设置'), ('attention', '需要处理中心'), ('auto-import', '外部成品自动入库')):
            page.evaluate("location.hash = '#" + view + "'")
            expect(page.get_by_role('region', name=region, exact=True)).to_be_visible()
            for width in (375, 768, 1024, 1440):
                page.set_viewport_size({'width': width, 'height': 960})
                for theme in ('light', 'dark'):
                    page.evaluate('(value) => document.documentElement.dataset.theme = value', theme)
                    page.evaluate('() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))')
                    geometry: dict[str, Any] = page.evaluate('() => ({width:innerWidth,scroll:document.documentElement.scrollWidth})')
                    self.check(geometry['scroll'] <= width + 1, view + ' ' + str(width) + 'px ' + theme + '无横向溢出')
            if view == 'auto-import':
                page.get_by_role('button', name='添加自动入库映射', exact=True).click()
                dialog = page.get_by_role('dialog')
                page.set_viewport_size({'width': 375, 'height': 960})
                page.keyboard.press('Tab')
                self.check(page.evaluate('() => !!document.activeElement?.closest("dialog")'), '自动入库原生模态框键盘焦点保持在对话框')
                self.check(page.evaluate('() => document.documentElement.scrollWidth <= innerWidth + 1'), '375px自动入库表单无横向溢出')
                name: str = 'auto-import-375-dark.png'
                page.screenshot(path=str(self.root / name))
                self.screenshots.append(name)
                page.keyboard.press('Escape')
                expect(dialog).to_have_count(0)
        page.set_viewport_size({'width': 1440, 'height': 960})
        page.evaluate("document.documentElement.dataset.theme = 'light'")
        page.evaluate('() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))')
        desktop_name: str = 'auto-import-1440-light.png'
        page.screenshot(path=str(self.root / desktop_name))
        self.screenshots.append(desktop_name)

    def viewer(self, browser: Browser) -> None:
        """真实只读账号恢复管理哈希时不挂载或请求新管理页面。"""
        self.stage = '只读成员自动化权限'
        password: str = generate_password()
        self.secrets.append(password)
        self.harness.client.json('/api/users', 'POST', {'username': 'automation-viewer', 'password': password, 'role': 'viewer', 'libraryIds': []})
        context = browser.new_context()
        try:
            previous = context.new_page()
            self.observe(previous)
            self.login(previous, self.password)
            previous.evaluate("location.hash = '#auto-import'")
            previous.locator('[data-mapping-id="' + self.mapping['id'] + '"]').get_by_role('button', name='编辑映射', exact=True).click()
            expect(previous.get_by_role('dialog')).to_be_visible()
            page = context.new_page()
            requests: list[str] = []
            page.on('request', lambda request: requests.append(request.url.split('/api/', 1)[1].split('?', 1)[0]) if '/api/' in request.url else None)
            self.stage = '成员权限：共享标签页退出清理'
            page.goto(self.harness.client.base + '/#settings')
            page.get_by_role('button', name='退出账户', exact=True).click()
            expect(previous.get_by_role('button', name='进入内容空间', exact=True)).to_be_visible()
            expect(previous.get_by_role('dialog')).to_have_count(0)
            self.check(previous.locator('[data-mapping-id]').count() == 0, '真实跨标签页退出清除自动入库记录和已打开的管理表单')
            requests.clear()
            page.get_by_label('用户名', exact=True).fill('automation-viewer')
            page.get_by_label('密码', exact=True).fill(password)
            page.get_by_role('button', name='进入内容空间', exact=True).click()
            self.stage = '成员权限：登录后的真实应用'
            expect(page.locator('.app-shell')).to_be_visible()
            for view in ('capabilities', 'attention', 'auto-import'):
                self.stage = '成员权限：拒绝管理哈希' + view
                page.evaluate("location.hash = '#" + view + "'")
                expect(page).to_have_url(re.compile('#home$'))
            self.stage = '成员权限：检查没有管理请求'
            self.check(not any(path.startswith(('capabilities', 'automation/')) for path in requests), '成员恢复管理哈希不挂载且不请求能力或自动化管理API')
            self.check(previous.locator('[data-mapping-id]').count() == 0 and previous.get_by_role('dialog').count() == 0, '同浏览器切换为真实成员后旧管理员页面不恢复自动化私有状态')
            self.stage = '成员权限：直接API拒绝'
            self.check(page.request.get(self.harness.client.base + '/api/automation/attention').status == 403, '真实成员直接调用自动化接口仍由服务端拒绝')
        except BaseException:
            if page.locator('.app-shell').count():
                page.screenshot(path=str(self.root / 'viewer-failure.png'))
                write_json(self.root / 'viewer-failure-ui.json', {'stage': self.stage, 'hash': page.evaluate('location.hash'), 'managementRequests': [path for path in requests if path.startswith(('capabilities', 'automation/'))]})
            raise
        finally:
            context.close()

    def capability_intent(self, browser: Browser) -> None:
        """受控响应仅验证网页补丁和未知结果重试，不冒充真实桌面保存证据。"""
        self.stage = '能力网页补丁与未知结果夹具'
        settings: dict[str, Any] = self.harness.client.json('/api/capabilities')
        settings.update({'editable': True, 'mode': 'native', 'revision': 'presentation-1'})
        baseline: dict[str, str] = {'videoEnabled': 'auto', 'downloadRoot': str(self.harness.root / 'legacy-downloads'), 'searchSourcesFile': str(self.harness.root / 'legacy-sources.json'), 'sourceURL': 'https://old.invalid/api'}
        for field in settings['fields']:
            field['savedValue'] = baseline.get(field['key'], field['savedValue'])
            field['value'] = field['savedValue']
        writes: list[dict[str, Any]] = []
        context = browser.new_context(viewport={'width': 1440, 'height': 960})

        def respond(route: Route) -> None:
            """固定状态下记录请求意图，并只使第二次写入丢失响应。"""
            if route.request.method == 'PUT':
                body: dict[str, Any] = route.request.post_data_json
                writes.append(body)
                if len(writes) == 2:
                    route.abort('failed')
                    return
                settings['revision'] = 'presentation-' + str(len(writes) + 1)
                for field in settings['fields']:
                    if field['key'] in body['values'] and field['type'] != 'secret':
                        field['savedValue'] = body['values'][field['key']]
            route.fulfill(status=200, content_type='application/json', body=json.dumps(settings))

        try:
            page = context.new_page()
            page.route('**/api/capabilities', respond)
            self.login(page, self.password)
            page.evaluate("location.hash = '#capabilities'")
            page.locator('#capability-videoEnabled').select_option('false')
            page.get_by_role('button', name='仅保存设置', exact=True).click()
            expect(page.get_by_text('设置已保存。点击', exact=False)).to_be_visible()
            self.check(len(writes) == 1 and writes[0]['values'] == {'videoEnabled': 'false'}, '能力网页只发送改动字段，不隐式复制旧路径', 'presentation-fixture')
            page.locator('#capability-sourceURL').fill('https://new.invalid/api')
            page.locator('#capability-sourceAPIKey').fill('presentation-only-key')
            page.get_by_role('button', name='仅保存设置', exact=True).click()
            retry = page.get_by_role('button', name='重试原保存请求', exact=True)
            expect(retry).to_be_visible()
            self.check(writes[1]['values'].get('searchSourcesFile') == '' and 'downloadRoot' not in writes[1]['values'], '普通单源改动明确清空高级文件，保留其他未改字段', 'presentation-fixture')
            expect(page.locator('#capability-sourceURL')).to_be_disabled()
            retry.click()
            expect(retry).to_have_count(0)
            self.check(len(writes) == 3 and writes[1] == writes[2] and writes[2]['apply'] is False, '能力响应丢失后锁定并沿用原UUID参数和应用选择重试', 'presentation-fixture')
            expect(page.locator('#capability-sourceAPIKey')).to_have_value('')
        finally:
            context.close()

    def run_automation(self, browser: Browser) -> None:
        """串行完成真实业务和呈现断言，任一失败仍回收自有浏览器上下文。"""
        context = browser.new_context(viewport={'width': 1440, 'height': 960})
        try:
            page = context.new_page()
            self.observe(page)
            self.login(page, self.password)
            self.capabilities(page)
            self.template(page)
            self.create_mapping(page)
            self.target_preference(page)
            self.attention(page)
            self.layouts(page)
            self.capability_intent(browser)
            self.viewer(browser)
            self.check(self.page_error_count == 0, '新增入口操作无浏览器未处理异常')
            self.no_secrets('\n'.join(self.console), '浏览器控制台不含已知账号秘密')
        except BaseException:
            # 仅在登录完成且没有秘密输入的阶段保存自有页面，帮助定位真实UI失败。
            if page.locator('.app-shell').count() and not any(page.locator('input[type="password"]').evaluate_all('(nodes) => nodes.map(node => node.value)')):
                page.screenshot(path=str(self.root / 'failure.png'), full_page=True)
                write_json(self.root / 'failure-ui.json', {'stage': self.stage, 'alerts': page.get_by_role('alert').all_text_contents()})
            raise
        finally:
            context.close()


def main() -> int:
    """运行指定构建产物，保留真实断言及平台限制，不记录原始浏览器异常。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', required=True, help='本次构建的主程序，启动专属回环实例')
    parser.add_argument('--web-dir', default='web/dist', help='本次构建的前端静态目录')
    parser.add_argument('--browser', default='C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe', help='已安装浏览器路径，不自动下载')
    parser.add_argument('--root', help='仓库.runtime/verify下尚不存在的证据目录')
    args = parser.parse_args()
    binary, web, executable = Path(args.binary).resolve(), Path(args.web_dir).resolve(), Path(args.browser).resolve()
    if not binary.is_file() or not executable.is_file() or not (web / 'index.html').is_file():
        parser.error('缺少主程序、浏览器或前端构建产物')
    try:
        root: Path = new_run_root(args.root, 'automation-browser')
    except Blocked as error:
        parser.error(str(error))
    os.environ.pop('DEBUG', None)
    os.environ.pop('PWDEBUG', None)
    feed: Feed = Feed()
    harness = AccountHarness(binary, root / 'application', [])
    checks = AutomationBrowserChecks(harness, root, generate_password(), feed)
    passed: bool = False
    failure: str | None = None
    browser_version: str | None = None
    frontend: dict[str, Any] | None = None
    binary_before: dict[str, Any] = file_identity(binary)
    try:
        source = frontend_identity(web)
        shutil.copytree(web, harness.root / 'web', dirs_exist_ok=True)
        frontend = frontend_identity(harness.root / 'web')
        checks.check(source == frontend, '实际前端资产与指定构建摘要一致', 'artifact-identity')
        harness.start()
        harness.client.json('/api/setup', 'POST', {'username': checks.username, 'password': checks.password})
        checks.fixture()
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(executable_path=str(executable), headless=True)
            try:
                browser_version = browser.version
                checks.run_automation(browser)
                checks.check(frontend == frontend_identity(harness.root / 'web') and binary_before == file_identity(binary), '验证前后程序和独立网页资产身份保持一致', 'artifact-identity')
                passed = True
            finally:
                browser.close()
    except BaseException as error:
        failure = type(error).__name__
    finally:
        try:
            harness.stop()
            feed.close()
        except BaseException:
            checks.cleanup_failed = True
        passed = passed and not checks.cleanup_failed
        write_json(root / 'assertions.json', checks.assertions)
        kinds: dict[str, int] = {kind: sum(1 for row in checks.assertions if row['kind'] == kind) for kind in sorted({row['kind'] for row in checks.assertions})}
        write_json(root / 'result.json', {'passed': passed, 'assertions': len(checks.assertions), 'assertionKinds': kinds, 'stage': checks.stage, 'failureKind': failure, 'cleanupFailed': checks.cleanup_failed, 'artifact': file_identity(binary), 'frontend': frontend, 'browserVersion': browser_version, 'screenshots': checks.screenshots, 'realApplication': True, 'targetNAS': False, 'limits': ['实际Windows回环HTTP和Edge，不代表Linux/Docker/ARM/NAS验收', 'RSS来自隔离协议夹具，不代表真实订阅站或BT网络', '原生桌面可写配置另由verify_capabilities.py验收', '能力网页字段补丁和未知结果重试使用受控响应，只证明界面意图', '稳定窗口不能证明任意生产者已关闭成品文件']})
    print(('自动化浏览器验证通过' if passed else '自动化浏览器验证未完成') + '：' + str(len(checks.assertions)) + '项；阶段：' + checks.stage, flush=True)
    return 0 if passed else 1


if __name__ == '__main__':
    from project_env import run_cli

    raise SystemExit(run_cli(main))
