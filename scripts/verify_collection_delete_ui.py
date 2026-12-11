"""用隔离收集实例验证失败任务删除入口的确认、CAS、错误和响应式行为。"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import time
from typing import Any
from urllib.parse import urlsplit

from playwright.sync_api import Browser, Page, Route, expect, sync_playwright

from project_env import ROOT, run_cli


class DeleteUIHarness:
    """驱动隔离页面并只记录不含私密数据的浏览器断言。"""

    def __init__(self, page: Page, info: dict[str, str], credentials: dict[str, str]) -> None:
        """绑定验证页面、隔离实例信息和临时管理员凭据。"""
        self.page: Page = page  # 本次专用的浏览器页面。
        self.info: dict[str, str] = info  # 由隔离服务生成的公开定位信息。
        self.credentials: dict[str, str] = credentials  # 只保留在内存中使用。
        self.scenario: str = 'safe'  # 当前唯一受控任务场景。
        self.deleted: bool = False  # 删除受控响应是否已确认。
        self.delete_mode: str = 'conflict'  # 首次删除返回修订冲突，随后可切换成功。
        self.delete_bodies: list[dict[str, Any]] = []  # 核验提交修订号，不保存凭据。
        self.assertions: list[str] = []  # 仅记录通过的中文断言。
        self.page_errors: list[str] = []  # 记录页面脚本错误。
        page.on('pageerror', lambda error: self.page_errors.append(str(error)))
        page.route('**/api/collection/tasks?*', self.task_list)
        page.route('**/api/collection/tasks/**', self.task_detail)

    def check(self, condition: bool, description: str) -> None:
        """断言当前页面事实并记录可复查的描述。"""
        if not condition:
            raise AssertionError(description)
        self.assertions.append(description)

    def fixture_task(self) -> dict[str, Any]:
        """创建一份不含真实资源或来源数据的公开任务快照。"""
        task: dict[str, Any] = {
            'id': 'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa',
            'requestId': 'bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb',
            'sourceId': 'cccccccc-cccc-4ccc-8ccc-cccccccccccc',
            'candidateId': '',
            'kind': 'uav',
            'uavSite': 'huangguo',
            'title': '受控黄果失败任务',
            'contentType': 'video',
            'state': 'failed',
            'importState': 'failed',
            'message': '受控浏览器状态，不触发视频下载。',
            'revision': 8,
            'downloadId': '',
            'libraryId': 0,
            'jobId': 0,
            'itemIds': [],
            'bytes': 0,
            'createdAt': '2026-12-11T00:00:00Z',
            'updatedAt': '2026-12-11T00:00:00Z',
            'canDelete': True,
        }
        if self.scenario == 'bt':
            task.update({'kind': 'bt', 'downloadId': 'fixture-download'})
        elif self.scenario == 'candidate':
            task['candidateId'] = 'dddddddd-dddd-4ddd-8ddd-dddddddddddd'
        elif self.scenario == 'published':
            task.update({'importState': 'imported', 'itemIds': [123]})
        elif self.scenario == 'server-denied':
            task['canDelete'] = False
        return task

    def task_list(self, route: Route) -> None:
        """提供一个明确标注为受控界面样例的任务列表。"""
        tasks: list[dict[str, Any]] = [] if self.deleted else [self.fixture_task()]
        route.fulfill(json={'tasks': tasks, 'total': len(tasks), 'page': 1, 'pageSize': 20})

    def task_detail(self, route: Route) -> None:
        """回显受控详情、模拟修订冲突删除和隔离详情读取错误场景。"""
        if route.request.method == 'DELETE':
            body: dict[str, Any] = route.request.post_data_json or {}
            self.delete_bodies.append(body)
            if self.delete_mode == 'conflict':
                route.fulfill(status=409, json={'error': '受控任务修订号已变化'})
            else:
                self.deleted = True
                route.fulfill(status=200, json={'ok': True})
            return
        path: str = urlsplit(route.request.url).path
        if path.endswith('/events'):
            route.fulfill(json={'events': []})
        elif self.scenario == 'detail-error':
            route.fulfill(status=503, json={'error': '受控详情读取失败'})
        else:
            route.fulfill(json={'task': self.fixture_task()})

    def login(self) -> None:
        """登录本地隔离实例并进入收集任务页。"""
        self.page.goto(self.info['base'])
        if self.page.get_by_label('用户名', exact=True).count():
            self.page.get_by_label('用户名', exact=True).fill(self.credentials['username'])
            self.page.get_by_label('密码', exact=True).fill(self.credentials['password'])
            self.page.get_by_role('button', name='进入内容空间', exact=True).click()
        expect(self.page.get_by_role('button', name='资源收集', exact=True)).to_be_visible(timeout=20000)
        self.page.get_by_role('button', name='资源收集', exact=True).click()
        self.page.get_by_role('navigation', name='收集分区').get_by_role('button', name='任务', exact=True).click()
        expect(self.page.get_by_role('button', name='受控黄果失败任务')).to_be_visible()

    def open_detail(self) -> None:
        """打开唯一受控任务并等待详情请求完成。"""
        with self.page.expect_response(lambda response: response.url.split('?')[0].endswith('/aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa')):
            self.page.get_by_role('button', name='受控黄果失败任务').click()
        expect(self.page.get_by_role('dialog', name='收集任务详情')).to_be_visible()

    def responsive_confirmation(self) -> None:
        """检查确认区在四种宽度和两种主题下可见且无横向溢出。"""
        for width in (375, 768, 1024, 1440):
            for theme in ('light', 'dark'):
                self.page.set_viewport_size({'width': width, 'height': 960})
                self.page.evaluate('(value) => document.documentElement.setAttribute("data-theme", value)', theme)
                self.page.evaluate('''async () => { await document.fonts.ready; await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))); }''')
                dimensions: dict[str, int] = self.page.evaluate('''() => ({viewport:innerWidth,document:document.documentElement.scrollWidth,dialog:document.querySelector('dialog[open]').scrollWidth,dialogWidth:document.querySelector('dialog[open]').clientWidth})''')
                self.check(dimensions['document'] <= dimensions['viewport'] + 1 and dimensions['dialog'] <= dimensions['dialogWidth'] + 1, f'{width}px {theme} 删除确认区无横向溢出')

    def run(self) -> None:
        """核验安全展示、二次确认、冲突留存、成功刷新和排除条件。"""
        self.login()
        self.open_detail()
        expect(self.page.get_by_role('button', name='删除收集任务', exact=True)).to_be_visible()
        expect(self.page.get_by_text('黄果原任务重试会优先复用已完成的分片', exact=False)).to_be_visible()
        self.check(True, '详情接口确认可删后显示失败任务删除入口及黄果专属续传说明')
        self.page.get_by_role('button', name='删除收集任务', exact=True).click()
        expect(self.page.get_by_role('group', name='删除这个失败任务？')).to_be_visible()
        self.responsive_confirmation()
        self.check(self.page.get_by_role('button', name='保留任务').evaluate('(node) => node === document.activeElement'), '二次确认将键盘焦点放在保留任务操作')
        self.page.get_by_role('button', name='保留任务', exact=True).click()
        expect(self.page.get_by_role('button', name='删除收集任务', exact=True)).to_be_focused()
        self.check(True, '取消二次确认后焦点返回删除入口且任务仍保留')
        self.page.get_by_role('button', name='删除收集任务', exact=True).click()
        with self.page.expect_request('**/api/collection/tasks/*') as delete_request:
            self.page.get_by_role('button', name='确认删除任务', exact=True).click()
        expect(self.page.get_by_role('alert').filter(has_text='受控任务修订号已变化')).to_be_visible()
        expect(self.page.get_by_role('dialog', name='收集任务详情')).to_be_visible()
        expect(self.page.get_by_role('button', name='删除收集任务', exact=True)).to_be_visible()
        self.check(delete_request.value.method == 'DELETE' and self.delete_bodies[-1] == {'revision': 8}, '删除携带当前修订号，409时保留任务详情并显示可读错误')
        self.delete_mode = 'success'
        self.page.get_by_role('button', name='删除收集任务', exact=True).click()
        with self.page.expect_request('**/api/collection/tasks/*') as success_request:
            self.page.get_by_role('button', name='确认删除任务', exact=True).click()
        expect(self.page.get_by_role('dialog', name='收集任务详情')).to_have_count(0)
        expect(self.page.get_by_text('失败收集任务已删除，可重新预览并收集相同资源。', exact=True)).to_be_visible()
        expect(self.page.get_by_role('button', name='受控黄果失败任务')).to_have_count(0)
        active_tab_has_focus: bool = self.page.locator('.collection-tabs button.active').evaluate('(node) => node === document.activeElement')
        self.check(success_request.value.method == 'DELETE' and len(self.delete_bodies) == 2 and active_tab_has_focus, '删除成功后关闭详情、刷新列表并将焦点放回稳定分区')

        # 每种不安全状态仅用受控详情响应验证前端防线，不执行服务端写入。
        for scenario, description in (
            ('bt', 'BT下载任务'),
            ('candidate', '关联RSS候选任务'),
            ('published', '已入库任务'),
            ('server-denied', '服务端判定不可删除的任务'),
        ):
            self.scenario = scenario
            self.deleted = False
            self.page.reload()
            self.page.get_by_role('button', name='资源收集', exact=True).click()
            self.page.get_by_role('navigation', name='收集分区').get_by_role('button', name='任务', exact=True).click()
            expect(self.page.get_by_role('button', name='受控黄果失败任务')).to_be_visible()
            self.open_detail()
            expect(self.page.get_by_role('button', name='删除收集任务', exact=True)).to_have_count(0)
            self.check(True, f'{description}不显示删除入口')
            self.page.keyboard.press('Escape')
            expect(self.page.get_by_role('dialog', name='收集任务详情')).to_have_count(0)

        self.scenario = 'detail-error'
        self.page.reload()
        self.page.get_by_role('button', name='资源收集', exact=True).click()
        self.page.get_by_role('navigation', name='收集分区').get_by_role('button', name='任务', exact=True).click()
        expect(self.page.get_by_role('button', name='受控黄果失败任务')).to_be_visible()
        self.open_detail()
        expect(self.page.get_by_role('button', name='删除收集任务', exact=True)).to_have_count(0)
        expect(self.page.get_by_role('alert').filter(has_text='受控详情读取失败')).to_be_visible()
        self.check(True, '详情请求失败时不依据陈旧列表快照显示删除入口')
        self.page.keyboard.press('Escape')
        self.check(not self.page_errors, '受控删除界面无未处理页面异常')


def main() -> int:
    """只允许连接明确的隔离回环实例并在结束时关闭自有浏览器。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, required=True, help='verify_collection --serve创建的隔离根目录')
    parser.add_argument('--browser', type=Path, required=True, help='本机现有Chromium或Edge可执行文件')
    args = parser.parse_args()
    root: Path = args.root.resolve()
    browser_path: Path = args.browser.resolve()
    if not root.is_relative_to((ROOT / '.runtime/verify').resolve()) or not browser_path.is_file():
        parser.error('只允许.runtime/verify内的隔离实例与现有浏览器')
    info: dict[str, str] = json.loads((root / 'browser.json').read_text(encoding='utf-8'))
    base = urlsplit(info['base'])
    if base.scheme != 'http' or base.hostname != '127.0.0.1' or not base.port:
        parser.error('只允许本机回环浏览器实例')
    credentials: dict[str, str] = json.loads(Path(info['credentialFile']).read_text(encoding='utf-8'))
    evidence: Path = root / ('delete-ui-' + time.strftime('%H%M%S'))
    evidence.mkdir()
    harness: DeleteUIHarness | None = None
    passed: bool = False  # 只有浏览器场景完整运行后才标记通过。
    try:
        with sync_playwright() as playwright:
            browser: Browser = playwright.chromium.launch(executable_path=str(browser_path), headless=True)
            try:
                page: Page = browser.new_page(viewport={'width': 1440, 'height': 960})
                harness = DeleteUIHarness(page, info, credentials)
                harness.run()
                page.screenshot(path=str(evidence / 'collection-delete-ui.png'), full_page=True)
                passed = True
            finally:
                browser.close()
    finally:
        result: dict[str, Any] = {
            'passed': passed and harness is not None and not harness.page_errors,
            'assertions': harness.assertions if harness else [],
            'pageErrorCount': len(harness.page_errors) if harness else 0,
            'realApplication': True,
            'controlledTaskResponses': True,
            'realDeleteMutation': False,
            'realCollectionRetry': False,
        }
        (evidence / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
        print(json.dumps({'passed': result['passed'], 'assertions': len(result['assertions']), 'evidence': str(evidence)}, ensure_ascii=False), flush=True)
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(run_cli(main))
