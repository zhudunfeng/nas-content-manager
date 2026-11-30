"""通过自有实际应用和浏览器验证家庭共享，区分真实业务与受控迟到响应证据。"""

from __future__ import annotations

import sys

if __name__ == '__main__':
    sys.dont_write_bytecode = True

import argparse
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import time
from typing import Any

from playwright.sync_api import Browser, BrowserContext, Error as PlaywrightError, Page, Request, Route, expect, sync_playwright

from verify import generate_password, make_png
from verify_account import AccountHarness
from verify_account_browser import AccountBrowserChecks, frontend_identity
from verify_baseline import Blocked, file_identity, new_run_root, write_json


class FamilyBrowserChecks(AccountBrowserChecks):
    """复用秘密保护与进程所有权，仅操作本次生成的家庭账号和媒体。"""

    def __init__(self, harness: AccountHarness, root: Path, password: str) -> None:
        """初始化验证身份、固定场景编号和有界请求观察状态。"""
        super().__init__(harness, root, password)
        self.viewer_password: str = generate_password()  # 家庭成员初始密码，只保留内存。
        self.reset_password: str = generate_password()  # 单独重置验证密码，只保留内存。
        self.secrets.extend((self.viewer_password, self.reset_password))
        self.library_ids: dict[str, int] = {}  # 本轮隔离库编号。
        self.item_ids: dict[str, int] = {}  # 本轮实际扫描内容编号。
        self.viewer_id: int = 0  # 网页创建的成员编号。
        self.member_requests: list[str] = []  # 成员页面请求路径，不含查询、正文或凭据。

    def fixture(self) -> None:
        """准备真实小媒体并等待实际索引，不伪造媒体查询响应。"""
        self.stage = '准备共享库'
        for key, kind, name in (('shared', 'novel', '共同阅读库'), ('photos', 'image', '家庭照片库'), ('private', 'novel', '管理员私有库')):
            directory: Path = self.harness.root / 'media' / key
            directory.mkdir()
            if kind == 'novel':
                (directory / (key + '.txt')).write_text('\n'.join('第' + str(index) + '段 家庭共享阅读验证。' for index in range(1, 201)), encoding='utf-8')
            else:
                make_png(directory / '家人.png', 1, 160, 200)
            result: dict[str, Any] = self.harness.client.json('/api/libraries', 'POST', {'name': name, 'type': kind, 'path': str(directory)})
            self.library_ids[key] = int(result['library']['id'])
        deadline: float = time.monotonic() + 25
        while time.monotonic() < deadline:
            rows: list[dict[str, Any]] = self.harness.client.json('/api/items')['items']
            if len(rows) == 3:
                for key, library_id in self.library_ids.items():
                    self.item_ids[key] = next(int(item['id']) for item in rows if item['libraryId'] == library_id)
                self.check(True, '三个真实隔离媒体库扫描完成')
                return
            time.sleep(0.1)
        raise AssertionError('隔离扫描未完成')

    def login_as(self, page: Page, username: str, password: str) -> None:
        """通过真实登录表单登录指定隔离账号。"""
        page.goto(self.harness.client.base)
        page.get_by_label('用户名', exact=True).fill(username)
        page.get_by_label('密码', exact=True).fill(password)
        page.get_by_role('button', name='进入内容空间', exact=True).click()
        expect(page.locator('.app-shell')).to_be_visible()
        self.remember_cookies(page.context)

    def family(self, page: Page) -> Any:
        """通过设置路由打开真实家庭共享管理区。"""
        page.evaluate("location.hash = '#settings'")
        section = page.locator('section[aria-labelledby="family-sharing-title"]')
        expect(section).to_be_visible()
        return section

    def create_member(self, page: Page) -> None:
        """实际网页创建只读成员，确认授权及秘密清空。"""
        self.stage = '网页创建家庭成员'
        section = self.family(page)
        section.get_by_role('button', name='创建家庭账号', exact=True).click()
        page.locator('#family-username').fill('family-viewer-a')
        expect(page.locator('#family-role')).to_have_value('viewer')
        page.locator('#family-password').fill(self.viewer_password)
        page.locator('#family-password-confirm').fill(self.viewer_password)
        page.get_by_label('授权媒体库：共同阅读库', exact=True).check()
        with page.expect_response(lambda response: response.url.endswith('/api/users') and response.request.method == 'POST') as pending:
            page.get_by_role('button', name='创建账号', exact=True).click()
        response = pending.value
        self.check(response.status == 201, '管理员通过网页实际创建家庭成员')
        user: dict[str, Any] = response.json()['user']
        self.viewer_id = int(user['id'])
        self.check(user['role'] == 'viewer' and user['libraryIds'] == [self.library_ids['shared']], '网页创建保留只读角色和显式库授权')
        expect(section.locator('[data-user-id="' + str(self.viewer_id) + '"]')).to_be_visible()
        self.no_secrets(json.dumps(user), '创建账号响应不含已知密码或会话秘密')
        self.check(all(value == '' for value in page.locator('input[type="password"]').evaluate_all('(nodes) => nodes.map(node => node.value)')), '网页创建成功清空敏感输入')

    def edit_member(self, page: Page, photos: bool) -> None:
        """网页修改完整库授权并核对真实服务端结果。"""
        section = self.family(page)
        section.get_by_role('button', name='编辑账号：family-viewer-a', exact=True).click()
        page.get_by_label('授权媒体库：家庭照片库', exact=True).set_checked(photos)
        with page.expect_response(lambda response: response.url.endswith('/api/users/' + str(self.viewer_id)) and response.request.method == 'PATCH') as pending:
            page.get_by_role('button', name='保存账号与授权', exact=True).click()
        response = pending.value
        self.check(response.status == 200, '管理员通过网页实际保存完整库授权')
        user: dict[str, Any] = response.json()['user']
        self.check((self.library_ids['photos'] in user['libraryIds']) == photos, '保存后的库授权与页面选择一致')
        expect(page.get_by_role('button', name='保存账号与授权', exact=True)).to_have_count(0)

    def layout_family(self, page: Page) -> None:
        """检查四宽度双主题表单与列表，截图前不保留密码。"""
        self.stage = '家庭共享响应式与主题'
        section = self.family(page)
        section.get_by_role('button', name='创建家庭账号', exact=True).click()
        for width in (375, 768, 1024, 1440):
            page.set_viewport_size({'width': width, 'height': 960})
            for theme in ('light', 'dark'):
                if page.locator('html').get_attribute('data-theme') != theme:
                    page.get_by_role('button', name=re.compile('切换到.*主题')).first.click()
                section.scroll_into_view_if_needed()
                bounds: dict[str, Any] = section.evaluate('''(node) => ({doc:document.documentElement.scrollWidth,width:innerWidth,fields:[...node.querySelectorAll('input:not([type=checkbox]),button,select')].filter(field=>field.getClientRects().length).map(field=>({tag:field.tagName,id:field.id,left:field.getBoundingClientRect().left,right:field.getBoundingClientRect().right,width:field.getBoundingClientRect().width,height:field.getBoundingClientRect().height}))})''')
                write_json(self.root / ('layout-' + str(width) + '-' + theme + '.json'), bounds)
                self.check(bounds['doc'] <= width + 1 and all(field['left'] >= -1 and field['right'] <= width + 1 for field in bounds['fields']), str(width) + 'px ' + theme + '家庭表单与列表无横向溢出')
                self.check(all(field['width'] >= 44 and field['height'] >= 44 for field in bounds['fields']), str(width) + 'px ' + theme + '家庭表单输入和按钮触控尺寸至少44px')
                self.check(all(value == '' for value in section.locator('input[type="password"]').evaluate_all('(nodes)=>nodes.map(node=>node.value)')), '家庭共享截图前秘密字段为空')
                if (width, theme) in ((375, 'light'), (1440, 'dark')):
                    name: str = 'family-' + str(width) + '-' + theme + '.png'
                    section.screenshot(path=str(self.root / name))
                    self.screenshots.append(name)
        page.get_by_role('button', name='取消', exact=True).click()
        page.set_viewport_size({'width': 1440, 'height': 960})

    def observe_member(self, page: Page) -> None:
        """仅保留成员的API路径，证明界面不发出全局管理读请求。"""
        self.observe(page)

        def requested(request: Request) -> None:
            """记录受控同源API路径，不读取正文或Cookie。"""
            if '/api/' in request.url:
                self.member_requests.append('/api/' + request.url.split('/api/', 1)[1].split('?', 1)[0])

        page.on('request', requested)

    def member_views(self, first: Page, second: Page) -> None:
        """两名真实成员浏览授权库，界面操作收藏并检查个人隔离。"""
        self.stage = '成员界面与个人隔离'
        self.login_as(first, 'family-viewer-a', self.viewer_password)
        self.login_as(second, 'family-viewer-b', self.viewer_password)
        for page in (first, second):
            expect(page.locator('.media-card')).to_have_count(1)
            self.check(page.get_by_role('button', name='添加媒体库', exact=True).count() == 0, '成员首页没有添加媒体库按钮')
            page.evaluate("location.hash = '#settings'")
            expect(page.locator('section[aria-labelledby="account-security-title"]')).to_be_visible()
            self.check(page.locator('section[aria-labelledby="family-sharing-title"]').count() == 0, '成员可见本人安全页且不挂载账号管理')
            self.check(page.get_by_role('link', name='下载数据备份', exact=True).count() == 0, '成员页面不提供全局数据库备份')
            page.evaluate("location.hash = '#collection'")
            expect(page.locator('.media-card')).to_have_count(1)
            self.check('collection' not in page.url.split('#')[-1], '成员直接恢复管理哈希被规范到内容首页')
        first.get_by_role('button', name='收藏：shared', exact=True).click()
        expect(first.get_by_role('button', name='取消收藏：shared', exact=True)).to_have_attribute('aria-pressed', 'true')
        item_url: str = self.harness.client.base + '/api/items/' + str(self.item_ids['shared'])
        own: dict[str, Any] = first.request.get(item_url).json()['item']
        other: dict[str, Any] = second.request.get(item_url).json()['item']
        self.check(own['favorite'] is True and other['favorite'] is False, '成员网页收藏实际持久化且不影响另一成员')
        code: int = first.request.put(item_url + '/tags', data={'tags': ['家庭甲']}, headers={'Origin': self.harness.client.base}).status
        self.check(code == 200 and second.request.get(item_url).json()['item']['tags'] == [], '真实成员标签写入与另一成员隔离')
        first.request.put(item_url + '/progress', data={'position': 30, 'total': 200, 'locator': ''}, headers={'Origin': self.harness.client.base})
        self.check(second.request.get(item_url).json()['item']['progress'] is None, '真实成员阅读进度不复制给另一成员')
        for width in (375, 768, 1024, 1440):
            first.set_viewport_size({'width': width, 'height': 960})
            # 视口更新与媒体查询绘制跨帧发生，等两帧后读取稳定几何，避免把旧布局当成溢出。
            first.evaluate('() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))')
            geometry: dict[str, Any] = first.evaluate('''() => ({width:innerWidth,scrollWidth:document.documentElement.scrollWidth,overflow:[...document.querySelectorAll('body *')].filter(node=>node.getClientRects().length&&node.getBoundingClientRect().right>innerWidth+1).map(node=>({tag:node.tagName,id:node.id,css:typeof node.className==='string'?node.className:'',right:node.getBoundingClientRect().right,left:node.getBoundingClientRect().left})).slice(0,40)})''')
            write_json(self.root / ('member-layout-' + str(width) + '.json'), geometry)
            if geometry['scrollWidth'] > width + 1:
                first.screenshot(path=str(self.root / ('member-overflow-' + str(width) + '.png')), full_page=True)
            self.check(geometry['scrollWidth'] <= width + 1, str(width) + 'px 只读成员内容页无横向溢出')
        forbidden: tuple[str, ...] = ('/api/jobs', '/api/settings', '/api/users', '/api/backup', '/api/browse')
        self.check(not any(path in forbidden or path.startswith(('/api/collection', '/api/downloads', '/api/engines')) for path in self.member_requests), '成员界面不请求系统设置任务采集下载及用户管理API')

    def delayed_switch(self, page: Page) -> None:
        """受控延迟旧账号读取与进度写，证明换号后旧队列不再派发。"""
        self.stage = '同浏览器换号与迟到响应'
        page.get_by_role('button', name='退出登录', exact=True).click()
        expect(page.get_by_role('button', name='进入内容空间', exact=True)).to_be_visible()
        self.login_as(page, 'family-viewer-a', self.viewer_password)
        page.set_viewport_size({'width': 1440, 'height': 960})
        page.evaluate("location.hash = '#home'")
        expect(page.locator('.media-card').last).to_be_visible()
        held: list[Route] = []
        writes: list[str] = []
        item_id: int = self.item_ids['shared']

        def delayed(route: Route) -> None:
            """第一次进度提交留在旧会话内，其余只记录是否迟到派发。"""
            writes.append(route.request.method)
            if len(writes) == 1:
                held.append(route)
            else:
                route.continue_()

        page.route('**/api/items/' + str(item_id) + '/progress', delayed)
        try:
            page.get_by_role('button', name='打开小说：shared', exact=True).last.click()
            page.get_by_role('dialog').get_by_role('button', name=re.compile('^(开始|继续)阅读$')).click()
            dialog = page.locator('.reader-shell')
            # 通过真实阅读器滚动产生进度，不能由测试直接伪造组件状态。
            body = dialog.locator('.reader-body')
            expect(body).to_be_visible()
            body.evaluate('(node)=>{node.scrollTop=node.scrollHeight / 3}')
            page.wait_for_timeout(300)
            if not held:
                # 原生阅读器关闭会强制提交最终位置，覆盖正常滚动尚未触发的情况。
                dialog.get_by_role('button', name='关闭阅读器', exact=True).click()
            page.wait_for_timeout(200)
            self.check(bool(held), '受控UI：旧成员阅读器已有实际进度请求在途', 'presentation-fixture')
            page.evaluate("window.dispatchEvent(new Event('session-expired'))")
            expect(page.get_by_role('button', name='进入内容空间', exact=True)).to_be_visible()
            page.get_by_label('用户名', exact=True).fill('family-viewer-b')
            page.get_by_label('密码', exact=True).fill(self.viewer_password)
            page.get_by_role('button', name='进入内容空间', exact=True).click()
            expect(page.locator('.app-shell')).to_be_visible()
            before: int = len(writes)
            for route in held:
                try:
                    route.fulfill(status=200, json={'ok': True})
                except PlaywrightError:
                    # 正确取消旧请求时，浏览器可能已不再接受迟到响应。
                    pass
            page.wait_for_timeout(250)
            self.check(len(writes) == before, '受控UI：新账号登录后旧阅读器不继续派发进度队列', 'presentation-fixture')
            current: dict[str, Any] = page.request.get(self.harness.client.base + '/api/items/' + str(item_id)).json()['item']
            self.check(current['progress'] is None, '新成员未被旧阅读器迟到请求写入进度')
            self.check(page.locator('dialog[open]').count() == 0 and page.get_by_role('button', name='收藏：shared', exact=True).count() >= 1, '换号后旧弹窗与收藏状态已清空')
        finally:
            page.unroute('**/api/items/' + str(item_id) + '/progress', delayed)

    def reset_and_revoke(self, admin: Page, member: Page) -> None:
        """网页撤销授权与重置密码，证明旧成员会话失效。"""
        self.stage = '网页撤权与重置密码'
        self.edit_member(admin, False)
        protected: str = self.harness.client.base + '/api/items/' + str(self.item_ids['shared'])
        self.check(member.request.get(protected).status == 401, '网页修改授权后成员旧Cookie实际失效')
        member.reload()
        expect(member.get_by_role('button', name='进入内容空间', exact=True)).to_be_visible()
        section = self.family(admin)
        section.get_by_role('button', name='重置密码：family-viewer-a', exact=True).click()
        admin.locator('#family-password').fill(self.reset_password)
        admin.locator('#family-password-confirm').fill(self.reset_password)
        with admin.expect_response(lambda response: response.url.endswith('/api/users/' + str(self.viewer_id) + '/password') and response.request.method == 'POST') as pending:
            admin.get_by_role('button', name='确认重置密码', exact=True).click()
        self.check(pending.value.status == 200, '管理员网页实际重置家庭成员密码')
        self.login_as(member, 'family-viewer-a', self.reset_password)
        expect(member.locator('.media-grid .media-card')).to_have_count(1)
        self.check(True, '成员使用网页重置后的密码重新登录并读取剩余授权库')

    def disable_and_enable(self, admin: Page, member: Page) -> None:
        """通过实际网页停用与恢复成员，核对旧会话和登录结果。"""
        self.stage = '网页停用与恢复成员'
        section = self.family(admin)
        for disabled in (True, False):
            section.get_by_role('button', name='编辑账号：family-viewer-a', exact=True).click()
            admin.locator('#family-disabled').set_checked(disabled)
            with admin.expect_response(lambda response: response.url.endswith('/api/users/' + str(self.viewer_id)) and response.request.method == 'PATCH') as pending:
                admin.get_by_role('button', name='保存账号与授权', exact=True).click()
            self.check(pending.value.status == 200 and pending.value.json()['user']['disabled'] is disabled, '管理员网页实际' + ('停用' if disabled else '恢复') + '家庭成员')
            expect(admin.get_by_role('button', name='保存账号与授权', exact=True)).to_have_count(0)
            if disabled:
                self.check(member.request.get(self.harness.client.base + '/api/items').status == 401, '网页停用立即拒绝成员旧会话')
                member.reload()
                expect(member.get_by_role('button', name='进入内容空间', exact=True)).to_be_visible()
        self.login_as(member, 'family-viewer-a', self.reset_password)
        expect(member.locator('.media-grid .media-card')).to_have_count(1)
        self.check(True, '网页恢复账号后可以重新登录并继续访问原授权')

    def late_metadata(self, page: Page) -> None:
        """受控旧列表401迟到时，新账号会话和内容仍由新请求决定。"""
        self.stage = '旧列表迟到响应'
        page.get_by_role('button', name='退出登录', exact=True).click()
        expect(page.get_by_role('button', name='进入内容空间', exact=True)).to_be_visible()
        self.login_as(page, 'family-viewer-a', self.viewer_password)
        held: list[Route] = []

        def delay_list(route: Route) -> None:
            """仅暂缓旧账号收藏列表，其余查询继续真实后端。"""
            if 'favorite=true' in route.request.url:
                held.append(route)
            else:
                route.continue_()

        page.route('**/api/items?**', delay_list)
        try:
            page.evaluate("location.hash = '#favorites'")
            page.wait_for_timeout(250)
            self.check(bool(held), '受控UI：旧账号收藏列表请求已在途', 'presentation-fixture')
            page.evaluate("window.dispatchEvent(new Event('session-expired'))")
            expect(page.get_by_role('button', name='进入内容空间', exact=True)).to_be_visible()
            page.get_by_label('用户名', exact=True).fill('family-viewer-b')
            page.get_by_label('密码', exact=True).fill(self.viewer_password)
            page.get_by_role('button', name='进入内容空间', exact=True).click()
            expect(page.locator('.app-shell')).to_be_visible()
            for route in held:
                try:
                    route.fulfill(status=401, json={'error': '受控旧会话已失效'})
                except PlaywrightError:
                    # 旧账号请求已被主动取消时，迟到响应无法继续送达。
                    pass
            page.wait_for_timeout(300)
            expect(page.locator('.app-shell')).to_be_visible()
            self.check(page.locator('.profile-row strong').inner_text() == 'family-viewer-b', '受控UI：旧账号迟到401不能退出新登录账号', 'presentation-fixture')
            self.check(page.locator('dialog[open]').count() == 0, '受控UI：旧账号详情与阅读弹窗没有恢复', 'presentation-fixture')
        finally:
            page.unroute('**/api/items?**', delay_list)

    def cross_tab(self, page: Page) -> None:
        """真实同上下文标签页在共享Cookie变更时立即清除旧账号。"""
        self.stage = '真实跨标签页账号切换'
        sibling: Page = page.context.new_page()
        self.observe_member(sibling)
        try:
            sibling.goto(self.harness.client.base)
            expect(sibling.locator('.app-shell')).to_be_visible()
            expect(sibling.locator('.profile-row strong')).to_have_text('family-viewer-b')
            page.get_by_role('button', name='退出登录', exact=True).click()
            expect(page.get_by_role('button', name='进入内容空间', exact=True)).to_be_visible()
            expect(sibling.get_by_role('button', name='进入内容空间', exact=True)).to_be_visible()
            self.check(sibling.locator('.media-card').count() == 0 and sibling.locator('dialog[open]').count() == 0, '真实退出通过storage事件清除另一标签页内容和弹窗')
            self.login_as(page, 'family-viewer-a', self.viewer_password)
            expect(sibling.get_by_role('button', name='进入内容空间', exact=True)).to_be_visible()
            self.check(True, '真实换号不会在旧标签页继续显示前一账号业务状态')
            self.no_secrets(sibling.evaluate('JSON.stringify({local:{...localStorage},session:{...sessionStorage}})'), '真实跨标签页存储只含偏好和随机通知，不含已知密码令牌')
        finally:
            sibling.close()

    def empty_member(self, page: Page) -> None:
        """无授权真实账号呈现明确空状态，不能引导创建公共库。"""
        self.stage = '无授权成员空状态'
        self.harness.client.json('/api/users', 'POST', {'username': 'family-empty', 'password': self.viewer_password, 'role': 'viewer', 'libraryIds': []})
        self.observe_member(page)
        self.login_as(page, 'family-empty', self.viewer_password)
        expect(page.get_by_role('heading', name='尚未分配媒体库', exact=True)).to_be_visible()
        self.check(page.locator('.media-card').count() == 0 and page.get_by_role('button', name='添加第一个媒体库', exact=True).count() == 0, '无授权成员真实空状态不泄露内容且无管理入口')

    def late_logout(self, page: Page) -> None:
        """受控旧退出请求迟到失败时，不得再次清除已经登录的新账号。"""
        self.stage = '旧退出迟到结果'
        held: list[Route] = []

        def delay_logout(route: Route) -> None:
            """保留退出响应，模拟旧账号退出网络结果迟到。"""
            held.append(route)

        page.route('**/api/logout', delay_logout)
        try:
            page.get_by_role('button', name='退出登录', exact=True).click()
            page.wait_for_timeout(200)
            self.check(bool(held), '受控UI：前一账号退出请求尚未完成', 'presentation-fixture')
            page.evaluate("window.dispatchEvent(new Event('session-expired'))")
            expect(page.get_by_role('button', name='进入内容空间', exact=True)).to_be_visible()
            page.get_by_label('用户名', exact=True).fill('family-viewer-b')
            page.get_by_label('密码', exact=True).fill(self.viewer_password)
            page.get_by_role('button', name='进入内容空间', exact=True).click()
            expect(page.locator('.app-shell')).to_be_visible()
            for route in held:
                try:
                    route.fulfill(status=503, json={'error': '受控旧退出结果未知'})
                except PlaywrightError:
                    # 浏览器主动丢弃旧请求时，无需再次制造失败结果。
                    pass
            page.wait_for_timeout(250)
            expect(page.locator('.profile-row strong')).to_have_text('family-viewer-b')
            self.check(True, '受控UI：旧退出迟到失败不会清空新账号会话', 'presentation-fixture')
        finally:
            page.unroute('**/api/logout', delay_logout)

    def run_family(self, browser: Browser) -> None:
        """组合真实多上下文操作与有界界面故障夹具并完整回收上下文。"""
        contexts: list[BrowserContext] = []
        try:
            for _ in range(4):
                contexts.append(browser.new_context(viewport={'width': 1440, 'height': 960}, reduced_motion='reduce'))
            admin, first, second, empty = [context.new_page() for context in contexts]
            self.observe(admin)
            self.observe_member(first)
            self.observe_member(second)
            self.login_as(admin, self.username, self.password)
            self.create_member(admin)
            self.layout_family(admin)
            self.edit_member(admin, True)
            # 成员列表最初只显示共有小说；照片库在真实授权撤销测试前再使用。
            self.edit_member(admin, False)
            self.harness.client.json('/api/users', 'POST', {'username': 'family-viewer-b', 'password': self.viewer_password, 'role': 'viewer', 'libraryIds': [self.library_ids['shared']]})
            self.member_views(first, second)
            self.delayed_switch(second)
            self.late_metadata(second)
            self.cross_tab(second)
            self.late_logout(second)
            self.empty_member(empty)
            self.reset_and_revoke(admin, first)
            self.disable_and_enable(admin, first)
            self.remember_database_secrets()
            self.check(self.page_error_count == 0 and not self.console_overflow, '所有家庭共享页面无未处理脚本异常且控制台采样未溢出')
            self.no_secrets('\n'.join(self.console), '原始内存控制台不含已知家庭密码及会话秘密')
            for context in contexts:
                self.remember_cookies(context)
                for page in context.pages:
                    self.no_secrets(page.evaluate('JSON.stringify({local:{...localStorage},session:{...sessionStorage}})'), '家庭共享浏览器存储不含已知秘密')
            self.stage = '已完成'
        finally:
            for context in reversed(contexts):
                try:
                    context.close()
                except BaseException:
                    self.cleanup_failed = True
            if self.cleanup_failed:
                raise RuntimeError('浏览器上下文清理失败')


def main() -> int:
    """在仓库隔离环境运行已构建产物，保存真实证据和清理结果。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', required=True, help='已构建主程序路径，仅启动本轮回环隔离实例')
    parser.add_argument('--web-dir', default='web/dist', help='本次代码构建的前端资源目录')
    parser.add_argument('--browser', default='C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe', help='现有浏览器程序，不自动安装')
    parser.add_argument('--root', help='仓库.runtime/verify下尚不存在的验证目录')
    args = parser.parse_args()
    binary, web, executable = Path(args.binary).resolve(), Path(args.web_dir).resolve(), Path(args.browser).resolve()
    if not binary.is_file() or not executable.is_file() or not (web / 'index.html').is_file():
        parser.error('主程序、前端或浏览器产物缺失')
    try:
        root: Path = new_run_root(args.root, 'family-browser')
    except Blocked as error:
        parser.error(str(error))
    os.environ.pop('DEBUG', None)
    os.environ.pop('PWDEBUG', None)
    harness = AccountHarness(binary, root / 'application', [])
    checks = FamilyBrowserChecks(harness, root, generate_password())
    artifact: dict[str, Any] = file_identity(binary)
    frontend: dict[str, Any] | None = None
    browser_version: str | None = None
    passed: bool = False
    failure: str | None = None
    cleanup_failed: bool = False
    try:
        source: dict[str, Any] = frontend_identity(web)
        shutil.copytree(web, harness.root / 'web', dirs_exist_ok=True)
        frontend = frontend_identity(harness.root / 'web')
        checks.check(source == frontend, '真实服务的前端资产与指定构建摘要一致', 'artifact-identity')
        harness.start()
        code, _, _ = harness.client.request('/api/setup', 'POST', {'username': checks.username, 'password': checks.password})
        checks.check(code == 201, '实际隔离服务创建主管理员')
        checks.fixture()
        with sync_playwright() as playwright:
            browser: Browser | None = None
            try:
                browser = playwright.chromium.launch(executable_path=str(executable), headless=True)
                browser_version = browser.version
                checks.run_family(browser)
                checks.check(frontend_identity(harness.root / 'web') == frontend, '验收前后实际前端资源摘要保持一致', 'artifact-identity')
                passed = True
            finally:
                if browser is not None:
                    try:
                        browser.close()
                    except BaseException:
                        checks.cleanup_failed = True
                        raise
    except BaseException as error:
        # 浏览器异常可能包含DOM或输入值，只保留固定阶段和异常类型。
        passed = False
        failure = type(error).__name__
    finally:
        cleanup_failed = checks.cleanup_failed
        try:
            harness.stop()
        except BaseException:
            cleanup_failed = True
        passed = passed and not cleanup_failed
        write_json(root / 'assertions.json', checks.assertions)
        write_json(root / 'result.json', {'passed': passed, 'assertions': len(checks.assertions), 'realBrowserAssertions': sum(row['kind'] == 'real-browser' for row in checks.assertions), 'presentationAssertions': sum(row['kind'] == 'presentation-fixture' for row in checks.assertions), 'artifactAssertions': sum(row['kind'] == 'artifact-identity' for row in checks.assertions), 'stage': checks.stage, 'failureKind': failure, 'cleanupFailed': cleanup_failed, 'artifact': artifact, 'frontend': frontend, 'browserVersion': browser_version, 'screenshots': checks.screenshots, 'realApplication': True, 'targetNAS': False, 'limits': ['本机真实HTTP/浏览器不代表Linux/Docker/ARM或真实NAS验收', '迟到响应由受控route模拟，仅计作界面边界证据', '截图不含密码，控制台和存储原值仅在内存检查', '应用日志由共享夹具脱敏，不据此宣称原始服务端日志秘密扫描通过']})
    print(('家庭共享浏览器验证通过' if passed else '家庭共享浏览器验证未完成') + '：' + str(len(checks.assertions)) + ' 项；阶段：' + checks.stage, flush=True)
    return 0 if passed else 1


if __name__ == '__main__':
    from project_env import run_cli

    raise SystemExit(run_cli(main))
