"""使用隔离真实应用验证管理员监控、存储语义与网页刷新，明确区分展示夹具。"""

from __future__ import annotations

import sys

if __name__ == '__main__':
    sys.dont_write_bytecode = True

import argparse
from copy import deepcopy
import json
import math
import os
from pathlib import Path
import shutil
import time
from typing import Any
import urllib.request

from playwright.sync_api import Browser, Locator, Page, Request, Route, expect, sync_playwright

from verify import Client, generate_password
from verify_account import AccountHarness
from verify_account_browser import AccountBrowserChecks, frontend_identity
from verify_baseline import Blocked, file_identity, new_run_root, write_json


class MonitorChecks(AccountBrowserChecks):
    """复用账号与进程所有权基线，仅操作本轮专属回环应用和目录。"""

    def __init__(self, harness: AccountHarness, root: Path, password: str) -> None:
        """初始化只在内存中保留的账号、快照和请求观察。"""
        super().__init__(harness, root, password)
        self.username: str = 'monitor-admin'  # 本轮隔离管理员名称。
        self.viewer_password: str = generate_password()  # 隔离成员密码，不写入证据。
        self.secrets.append(self.viewer_password)
        self.snapshot: dict[str, Any] = {}  # 真实监控快照，用于校验和展示夹具基线。
        self.monitor_requests: list[str] = []  # 仅记录固定方法，不保存正文或完整地址。
        self.viewer_id: int = 0  # 服务器实际创建的只读成员编号。
        self.failure_assertion: str | None = None  # 失败时只持久化固定中文断言，不输出敏感异常正文。

    def check(self, condition: bool, label: str, kind: str = 'real-browser') -> None:
        """保留可定位的固定失败断言，沿用基线的分类成功计数。"""
        if not condition:
            self.failure_assertion = label
        super().check(condition, label, kind)

    def client(self) -> Client:
        """建立不经代理的独立内存 Cookie 客户端。"""
        client: Client = Client(self.harness.client.base)
        client.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), urllib.request.HTTPCookieProcessor(client.cookies))
        return client

    def read_snapshot(self) -> dict[str, Any]:
        """有界读取实际监控响应，不将可能含私有路径的正文写入日志。"""
        code, headers, body = self.harness.client.request('/api/monitor')
        self.check(code == 200 and len(body) < 256 * 1024, '实际监控接口成功且响应大小有界', 'real-api')
        self.check('no-store' in headers.get('Cache-Control', ''), '监控响应禁止浏览器缓存私有运行信息', 'real-api')
        snapshot: dict[str, Any] = json.loads(body)
        self.no_secrets(body.decode('utf-8'), '原始监控DTO不包含已知密码、会话与摘要', 'real-api')
        return snapshot

    def wait_storage(self, path: Path, failed: bool) -> dict[str, Any]:
        """等待短缓存更新后读取指定隔离目录的真实文件系统状态。"""
        deadline: float = time.monotonic() + 16
        while time.monotonic() < deadline:
            snapshot: dict[str, Any] = self.harness.client.json('/api/monitor')
            row: dict[str, Any] | None = next((entry for entry in snapshot['storage'] if os.path.normcase(entry['path']) == os.path.normcase(str(path))), None)
            if row is not None and ((row['totalBytes'] is None) == failed):
                return snapshot
            time.sleep(0.25)
        raise AssertionError('隔离目录的监控快照未在预算内更新')

    def api_checks(self) -> None:
        """通过实际HTTP验证权限、容量、缓存和缺失媒体目录的局部降级。"""
        self.stage = '监控真实接口'
        anonymous: Client = self.client()
        self.check(anonymous.request('/api/monitor')[0] == 401, '匿名请求监控返回401', 'real-api')
        self.snapshot = self.read_snapshot()
        self.check(all(isinstance(self.snapshot[field], list) for field in ('services', 'storage', 'warnings')), '监控数组始终为数组', 'real-api')
        self.check(self.snapshot['uptimeSeconds'] >= 0 and 15 <= self.snapshot['refreshAfterSeconds'] <= 300, '运行时间和建议刷新间隔有效', 'real-api')
        self.check(bool(self.snapshot['startedAt']) and bool(self.snapshot['collectedAt']), '启动与采集时间来自当前实例', 'real-api')
        services: dict[str, dict[str, Any]] = {row['id']: row for row in self.snapshot['services']}
        self.check(set(services) == {'nas', 'sqlite', 'qbittorrent', 'collection-worker', 'torrent-search'}, '快照包含五个固定服务且不接受任意探测目标', 'real-api')
        self.check(services['nas']['state'] == 'healthy' and services['sqlite']['state'] == 'healthy', '主服务与数据库真实探测正常', 'real-api')
        self.check(all(services[identity]['state'] == 'disabled' for identity in ('qbittorrent', 'collection-worker', 'torrent-search')), '未配置的可选依赖如实显示未启用', 'real-api')
        system: dict[str, Any] = self.snapshot['system']
        self.check(system['logicalCpus'] >= 1 and system['processHeapBytes'] > 0 and system['goroutines'] >= 1 and bool(system['scope']), '运行环境和Go进程指标具有真实值及范围说明', 'real-api')
        self.check(system['cpuPercent'] is None or 0 <= system['cpuPercent'] <= 100, 'CPU未知与有效百分比分开表达', 'real-api')
        if sys.platform in ('win32', 'linux'):
            self.check(system['memoryTotalBytes'] > 0 and 0 <= system['memoryUsedBytes'] <= system['memoryTotalBytes'] and 0 <= system['memoryAvailableBytes'] <= system['memoryTotalBytes'], '受支持平台返回有效真实内存数据', 'real-api')
        self.check(bool(self.snapshot['storage']), '没有媒体库时仍展示应用和授权根的存储容量', 'real-api')
        for row in self.snapshot['storage']:
            if row['totalBytes'] is None:
                continue
            disk: Any = shutil.disk_usage(row['path'])
            self.check(abs(row['totalBytes'] - disk.total) <= 1024 * 1024 and 0 <= row['usedBytes'] <= row['totalBytes'] and 0 <= row['availableBytes'] <= row['totalBytes'] and math.isclose(row['usedPercent'], row['usedBytes'] * 100 / row['totalBytes'], abs_tol=0.1), '容量与操作系统一致且使用率对应真实已用字节', 'real-api')
        cached: dict[str, Any] = self.harness.client.json('/api/monitor')
        self.check(cached['collectedAt'] == self.snapshot['collectedAt'], '连续读取复用短时快照以限制重复探测', 'real-api')
        self.check(self.harness.client.request('/api/monitor', 'POST', {})[0] == 404, '非读取方法被现有API兜底路由拒绝，不执行监控写操作', 'real-api')
        self.check(self.harness.client.request('/api/monitor', headers={'X-Qiku-User-ID': '99999'})[0] == 401, '监控接口保留页面账号绑定校验', 'real-api')
        created: dict[str, Any] = self.harness.client.json('/api/users', 'POST', {'username': 'monitor-viewer', 'password': self.viewer_password, 'role': 'viewer', 'libraryIds': []})
        self.viewer_id = int(created['user']['id'])
        viewer: Client = self.client()
        viewer.json('/api/login', 'POST', {'username': 'monitor-viewer', 'password': self.viewer_password})
        self.check(viewer.request('/api/monitor')[0] == 403, '真实只读成员监控请求返回403', 'real-api')
        directory: Path = self.harness.root / 'media' / '监控隔离目录'
        directory.mkdir()
        self.harness.client.json('/api/libraries', 'POST', {'name': '监控隔离目录', 'type': 'novel', 'path': str(directory)})
        self.snapshot = self.wait_storage(directory, False)
        self.check(any(row['path'] == str(directory) and row['totalBytes'] > 0 for row in self.snapshot['storage']), '新媒体库路径加入真实容量监控', 'real-api')
        moved: Path = directory.with_name('临时离线隔离目录')
        directory.rename(moved)
        try:
            missing: dict[str, Any] = self.wait_storage(directory, True)
            row = next(entry for entry in missing['storage'] if entry['path'] == str(directory))
            self.check(row['state'] in ('unknown', 'error') and all(row[field] is None for field in ('totalBytes', 'usedBytes', 'availableBytes', 'usedPercent')) and bool(row['message']), '失效目录显示未知容量和错误，不回退父目录冒充挂载', 'real-api')
            self.check(any(entry['totalBytes'] is not None for entry in missing['storage']), '单个目录失效仍保留其他真实存储指标', 'real-api')
        finally:
            moved.rename(directory)
        self.snapshot = self.wait_storage(directory, False)
        self.check(0 <= self.snapshot['system']['cpuPercent'] <= 100, '第二次有效采样提供真实CPU差分百分比', 'real-api')

    def monitor(self, page: Page) -> Locator:
        """进入当前管理员的监控页面并返回语义区域。"""
        page.evaluate("location.hash = '#monitor'")
        section: Locator = page.locator('section[aria-labelledby="service-monitor-title"]')
        expect(section).to_be_visible()
        expect(section.locator('[data-service-id="nas"]')).to_be_visible()
        return section

    def request_observer(self, request: Request) -> None:
        """只记录监控请求方法，便于检查重入和路由清理。"""
        if request.url.split('?', 1)[0].endswith('/api/monitor'):
            self.monitor_requests.append(request.method)

    def layout_checks(self, page: Page, section: Locator) -> None:
        """检查真实数据在四种宽度、明暗主题下的布局和操作目标。"""
        self.stage = '监控真实浏览器布局'
        for theme in ('light', 'dark'):
            current: str | None = page.locator('html').get_attribute('data-theme')
            if current != theme:
                page.get_by_role('button', name='切换到' + ('浅色' if theme == 'light' else '深色') + '主题', exact=True).click()
            for width in (375, 768, 1024, 1440):
                page.set_viewport_size({'width': width, 'height': 960})
                page.evaluate('() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))')
                geometry: dict[str, Any] = page.evaluate('''() => ({width: innerWidth, scroll: document.documentElement.scrollWidth,
                  invalid: [...document.querySelectorAll('section[aria-labelledby="service-monitor-title"] button')]
                    .filter(node => {const r=node.getBoundingClientRect();return r.width>0&&(r.height<43.5||r.width<43.5)}).length})''')
                self.check(geometry['scroll'] <= geometry['width'] + 1 and geometry['invalid'] == 0, str(width) + 'px ' + theme + '主题无横向溢出且按钮触摸目标至少44px')
                expect(section.get_by_role('button', name='刷新监控', exact=True)).to_be_visible()
                image: str = 'monitor-' + theme + '-' + str(width) + '.png'
                page.screenshot(path=str(self.root / image), full_page=True)
                self.screenshots.append(image)
        page.set_viewport_size({'width': 375, 'height': 960})
        page.get_by_role('button', name='更多内容与管理', exact=True).click()
        dialog: Locator = page.get_by_role('dialog')
        expect(dialog.get_by_role('button', name='服务监控', exact=True)).to_be_visible()
        dialog.get_by_role('button', name='服务监控', exact=True).click()
        self.check(page.get_by_role('dialog').count() == 0 and section.is_visible(), '手机更多入口可进入服务监控并关闭原生对话框')
        page.set_viewport_size({'width': 1440, 'height': 960})

    def refresh_checks(self, page: Page, section: Locator) -> None:
        """用浏览器虚拟时钟检查真实刷新、暂停和离开后的清理。"""
        self.stage = '监控真实刷新与清理'
        page.clock.install()
        button: Locator = section.get_by_role('button', name='刷新监控', exact=True)
        automatic: Locator = section.get_by_role('checkbox', name='自动刷新', exact=True)
        expect(automatic).to_be_checked()
        with page.expect_response(lambda response: response.url.endswith('/api/monitor')) as pending:
            button.click()
        self.check(pending.value.status == 200, '手动刷新请求真实监控接口并成功')
        expect(button).to_be_enabled()
        before: int = len(self.monitor_requests)
        with page.expect_response(lambda response: response.url.endswith('/api/monitor')):
            page.clock.fast_forward(16000)
        expect(button).to_be_enabled()
        self.check(len(self.monitor_requests) == before + 1, '15秒自动刷新仅发送一个真实监控请求')
        automatic.uncheck()
        before = len(self.monitor_requests)
        page.clock.fast_forward(32000)
        page.wait_for_timeout(100)
        self.check(len(self.monitor_requests) == before, '关闭自动刷新后不再发送定时请求')
        page.evaluate("location.hash = '#home'")
        expect(section).to_have_count(0)
        page.clock.fast_forward(32000)
        page.wait_for_timeout(100)
        self.check(len(self.monitor_requests) == before, '离开监控页面后清理刷新定时器')

    def presentation_checks(self, page: Page) -> None:
        """用明确标记的受控响应检查首屏失败、旧数据、未知零值和慢请求。"""
        self.stage = '监控展示夹具'
        def failure(route: Route) -> None:
            """只对本轮页面注入固定503，不访问任何外部服务。"""
            route.fulfill(status=503, content_type='application/json', body=json.dumps({'error': '监控验证：暂时不可用'}, ensure_ascii=False))

        page.route('**/api/monitor', failure)
        page.evaluate("location.hash = '#monitor'")
        section: Locator = page.locator('section[aria-labelledby="service-monitor-title"]')
        expect(section.get_by_text('监控验证：暂时不可用', exact=False)).to_be_visible()
        self.check(section.locator('[data-service-id]').count() == 0, '首屏失败显示重试错误，不创建伪造健康卡片', 'presentation-fixture')
        page.unroute('**/api/monitor', failure)
        section.get_by_role('button', name='刷新监控', exact=True).click()
        expect(section.locator('[data-service-id="nas"]')).to_be_visible()
        before: int = section.locator('[data-service-id]').count()
        page.route('**/api/monitor', failure)
        section.get_by_role('button', name='刷新监控', exact=True).click()
        expect(section.get_by_text('监控验证：暂时不可用', exact=False)).to_be_visible()
        self.check(section.locator('[data-service-id]').count() == before and any(word in section.inner_text() for word in ('上次', '旧数据', '历史快照')), '刷新失败保留上次快照并标记旧数据', 'presentation-fixture')
        page.unroute('**/api/monitor', failure)
        snapshot: dict[str, Any] = deepcopy(self.snapshot)
        snapshot['system']['cpuPercent'] = None
        snapshot['system']['memoryTotalBytes'] = None
        snapshot['system']['memoryUsedBytes'] = None
        snapshot['system']['memoryAvailableBytes'] = None
        first: dict[str, Any] = snapshot['storage'][0]
        first.update(id='fixture-full', label='展示夹具：满容量', totalBytes=1024 ** 3, usedBytes=1024 ** 3, availableBytes=0, usedPercent=100, state='warning')
        second: dict[str, Any] = deepcopy(first)
        second.update(id='fixture-unknown', label='展示夹具：未知目录', path='/media/' + '很长的目录名称' * 30, totalBytes=None, usedBytes=None, availableBytes=None, usedPercent=None, state='unknown', message='展示夹具：无法读取')
        snapshot['storage'] = [first, second]
        states: tuple[tuple[str, str], ...] = (('healthy', '正常'), ('warning', '需要注意'), ('error', '异常'), ('disabled', '未启用'), ('unknown', '未知'), ('configured', '已配置'))
        original: dict[str, Any] = snapshot['services'][0]
        snapshot['services'] = [dict(original, id='fixture-' + state, name='展示夹具：' + label, state=state) for state, label in states]

        def values(route: Route) -> None:
            """返回内存中的边界快照，只证明界面数值与状态呈现。"""
            route.fulfill(status=200, content_type='application/json', body=json.dumps(snapshot, ensure_ascii=False))

        page.route('**/api/monitor', values)
        section.get_by_role('button', name='刷新监控', exact=True).click()
        expect(section.locator('[data-storage-id="fixture-full"]')).to_be_visible()
        self.check('0 B' in section.locator('[data-storage-id="fixture-full"]').inner_text() and '未知' in section.locator('[data-storage-id="fixture-unknown"]').inner_text(), '真实零可用字节显示0 B，未知容量不显示为零', 'presentation-fixture')
        self.check(all(section.locator('[data-service-id="fixture-' + state + '"] .monitor-state').inner_text().strip() == label for state, label in states), '正常、注意、异常、未启用、未知、已配置具有独立文字状态', 'presentation-fixture')
        self.check('采样中 / 未知' in section.inner_text(), '未知CPU保留采样说明，不显示为0%', 'presentation-fixture')
        page.set_viewport_size({'width': 375, 'height': 960})
        page.evaluate('() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))')
        self.check(page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1'), '未知容量和超长目录在375px仍无水平溢出', 'presentation-fixture')
        page.unroute('**/api/monitor', values)
        page.evaluate("location.hash = '#home'")
        expect(section).to_have_count(0)
        held: list[Route] = []

        def delay(route: Route) -> None:
            """保留单个请求，供重复刷新和离开清理验证使用。"""
            held.append(route)

        page.route('**/api/monitor', delay)
        page.evaluate("location.hash = '#monitor'")
        page.wait_for_timeout(150)
        page.clock.fast_forward(1000)
        self.check(len(held) == 1 and section.get_by_role('button', name='刷新监控', exact=True).is_disabled(), '慢请求期间禁用手动刷新且自动计时不重入', 'presentation-fixture')
        page.clock.fast_forward(12000)
        expect(section.get_by_text('读取监控超时，请检查连接后重试。', exact=True)).to_be_visible()
        self.check(section.get_by_role('button', name='刷新监控', exact=True).is_enabled(), '超过12秒的请求被取消并显示可重试超时', 'presentation-fixture')
        page.evaluate("location.hash = '#home'")
        expect(section).to_have_count(0)
        for route in held:
            route.fulfill(status=200, content_type='application/json', body=json.dumps(snapshot, ensure_ascii=False))
        held.clear()
        page.wait_for_timeout(100)
        self.check(section.count() == 0 and page.locator('[data-storage-id="fixture-full"]').count() == 0, '已超时请求在卸载后返回也不会回写监控内容', 'presentation-fixture')
        page.evaluate("location.hash = '#monitor'")
        page.wait_for_timeout(150)
        self.check(len(held) == 1 and section.get_by_role('button', name='刷新监控', exact=True).is_disabled(), '卸载隔离验证确有仍在途的监控请求', 'presentation-fixture')
        page.evaluate("location.hash = '#home'")
        expect(section).to_have_count(0)
        for route in held:
            route.fulfill(status=200, content_type='application/json', body=json.dumps(snapshot, ensure_ascii=False))
        page.unroute('**/api/monitor', delay)
        page.wait_for_timeout(100)
        self.check(section.count() == 0 and page.locator('[data-storage-id="fixture-full"]').count() == 0, '仍在途请求在页面卸载后被隔离且迟到响应不回写', 'presentation-fixture')

    def visibility_checks(self, page: Page) -> None:
        """以受控visibility事件验证暂停恢复，并检查会话通知同步撤销数据。"""
        self.stage = '监控隐藏与会话展示夹具'
        section: Locator = self.monitor(page)
        expect(section.get_by_role('button', name='刷新监控', exact=True)).to_be_enabled()
        try:
            page.evaluate("Object.defineProperty(document, 'hidden', {configurable:true, value:true}); document.dispatchEvent(new Event('visibilitychange'))")
            before: int = len(self.monitor_requests)
            page.clock.fast_forward(32000)
            page.wait_for_timeout(100)
            self.check(len(self.monitor_requests) == before, '受控隐藏页面事件暂停自动刷新', 'presentation-fixture')
        finally:
            with page.expect_response(lambda response: response.url.endswith('/api/monitor')):
                page.evaluate("delete document.hidden; document.dispatchEvent(new Event('visibilitychange'))")
        expect(section.get_by_role('button', name='刷新监控', exact=True)).to_be_enabled()
        self.check(len(self.monitor_requests) == before + 1, '受控重新可见事件立即读取当前监控', 'presentation-fixture')
        page.evaluate("window.dispatchEvent(new Event('session-changing'))")
        expect(section.locator('[data-service-id]')).to_have_count(0)
        before = len(self.monitor_requests)
        page.clock.fast_forward(32000)
        self.check(len(self.monitor_requests) == before and section.locator('[data-storage-id]').count() == 0, '会话变更通知立即清空管理员快照并停止刷新', 'presentation-fixture')
        page.evaluate("location.hash = '#home'")
        expect(section).to_have_count(0)

    def browser_checks(self, browser: Browser) -> None:
        """使用真实登录和两种身份完成导航、布局及刷新验收。"""
        self.stage = '监控真实浏览器'
        admin = browser.new_context(viewport={'width': 1440, 'height': 960})
        viewer = browser.new_context(viewport={'width': 1440, 'height': 960})
        try:
            page: Page = admin.new_page()
            self.observe(page)
            page.on('request', self.request_observer)
            self.login(page, self.password)
            system_nav: Locator = page.get_by_role('navigation', name='系统管理', exact=True)
            system_nav.get_by_role('button', name='系统管理', exact=True).click()
            system_nav.get_by_role('button', name='服务监控', exact=True).click()
            section: Locator = self.monitor(page)
            self.check(section.locator('[data-service-id]').count() == 5, '管理员导航进入真实服务监控页面')
            self.layout_checks(page, section)
            self.refresh_checks(page, section)
            self.visibility_checks(page)
            self.presentation_checks(page)
            page.set_viewport_size({'width': 1440, 'height': 960})
            self.monitor(page)
            page.get_by_role('button', name='退出登录', exact=True).click()
            expect(page.get_by_label('用户名', exact=True)).to_be_visible()
            before: int = len(self.monitor_requests)
            page.clock.fast_forward(32000)
            self.check(len(self.monitor_requests) == before and page.locator('[data-service-id]').count() == 0, '真实退出登录后监控快照和刷新请求均已清理')
            member: Page = viewer.new_page()
            self.observe(member)
            member.goto(self.harness.client.base)
            member.get_by_label('用户名', exact=True).fill('monitor-viewer')
            member.get_by_label('密码', exact=True).fill(self.viewer_password)
            member.get_by_role('button', name='进入内容空间', exact=True).click()
            expect(member.locator('.app-shell')).to_be_visible()
            self.remember_cookies(viewer)
            self.check(member.get_by_role('button', name='服务监控', exact=True).count() == 0, '只读成员没有服务监控导航')
            member.evaluate("location.hash = '#monitor'")
            member.wait_for_timeout(150)
            self.check(member.locator('section[aria-labelledby="service-monitor-title"]').count() == 0, '手工输入监控哈希也不会挂载成员管理页面')
            self.remember_database_secrets()
            self.check(self.page_error_count == 0 and not self.console_overflow, '真实页面及展示夹具均无未处理脚本异常')
            self.no_secrets('\n'.join(self.console), '浏览器控制台不包含已知凭据')
            for current in (page, member):
                self.no_secrets(current.evaluate('JSON.stringify({local:{...localStorage},session:{...sessionStorage}})'), '浏览器存储不包含已知凭据')
            self.stage = '已完成'
        finally:
            admin.close()
            viewer.close()


def main() -> int:
    """校验构建输入并运行真实接口与可选浏览器，始终停止自有进程。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', required=True, help='本次构建的主服务，仅启动隔离回环实例')
    parser.add_argument('--web-dir', default='web/dist', help='本次构建的静态资源目录')
    parser.add_argument('--browser', default='C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe', help='已安装的Chromium兼容浏览器，不自动安装')
    parser.add_argument('--api-only', action='store_true', help='只执行实际HTTP和文件系统检查，不启动浏览器')
    parser.add_argument('--root', help='仓库.runtime/verify下尚不存在的证据目录')
    args = parser.parse_args()
    binary: Path = Path(args.binary).resolve()
    web: Path = Path(args.web_dir).resolve()
    executable: Path = Path(args.browser).resolve()
    if not binary.is_file() or not (web / 'index.html').is_file() or (not args.api_only and not executable.is_file()):
        parser.error('主程序、前端或浏览器缺失，无法执行验收')
    try:
        root: Path = new_run_root(args.root, 'monitor')
    except Blocked as error:
        parser.error(str(error))
    os.environ.pop('DEBUG', None)
    os.environ.pop('PWDEBUG', None)
    password: str = generate_password()
    harness: AccountHarness = AccountHarness(binary, root / 'application', [])
    checks: MonitorChecks = MonitorChecks(harness, root, password)
    passed: bool = False
    cleanup_failed: bool = False
    failure_kind: str | None = None
    frontend: dict[str, Any] = frontend_identity(web)
    try:
        shutil.copytree(web, harness.root / 'web', dirs_exist_ok=True)
        checks.check(frontend_identity(harness.root / 'web') == frontend, '实际服务前端资产与指定构建输入一致', 'artifact-identity')
        harness.start()
        harness.client.json('/api/setup', 'POST', {'username': checks.username, 'password': password}, status=201)
        for cookie in harness.client.cookies:
            checks.remember_session_token(cookie.value)
        checks.remember_database_secrets()
        checks.api_checks()
        if not args.api_only:
            with sync_playwright() as playwright:
                browser: Browser = playwright.chromium.launch(executable_path=str(executable), headless=True)
                try:
                    checks.browser_checks(browser)
                finally:
                    browser.close()
        checks.check(frontend_identity(harness.root / 'web') == frontend, '验证前后实际服务构建资产保持一致', 'artifact-identity')
        passed = True
    except BaseException as error:
        # 浏览器异常可能含DOM或输入值；只记录类型和固定阶段，保留已有安全断言。
        failure_kind = type(error).__name__
    finally:
        try:
            harness.stop()
        except BaseException:
            cleanup_failed = True
            passed = False
        write_json(root / 'assertions.json', checks.assertions)
        write_json(root / 'result.json', {'passed': passed, 'assertions': len(checks.assertions), 'realAPIAssertions': sum(row['kind'] == 'real-api' for row in checks.assertions), 'realBrowserAssertions': sum(row['kind'] == 'real-browser' for row in checks.assertions), 'presentationAssertions': sum(row['kind'] == 'presentation-fixture' for row in checks.assertions), 'artifactAssertions': sum(row['kind'] == 'artifact-identity' for row in checks.assertions), 'stage': checks.stage, 'failureKind': failure_kind, 'failureAssertion': checks.failure_assertion, 'cleanupFailed': cleanup_failed, 'artifact': file_identity(binary), 'frontend': frontend, 'screenshots': checks.screenshots, 'targetNAS': False, 'limits': ['本机真实Windows运行；Linux交叉构建单独记录', '受控503、零值、未知与迟到响应仅为展示验证', '未测真实NAS物理盘、容器配额、真实外部下载器或公网服务']})
    print(('监控验证通过' if passed else '监控验证未完成') + '：' + str(len(checks.assertions)) + ' 项；阶段：' + checks.stage, flush=True)
    print('证据：' + str(root.relative_to(Path(__file__).resolve().parents[1]) / 'result.json'), flush=True)
    return 0 if passed else 1


if __name__ == '__main__':
    from project_env import run_cli

    raise SystemExit(run_cli(main))
