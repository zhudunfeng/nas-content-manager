"""使用真实隔离服务及现有Chromium验证合集界面与读播，不连接用户实例。"""

from __future__ import annotations

import argparse
from pathlib import Path
import shutil
import sys
import traceback
from typing import Any

from playwright.sync_api import Browser, Page, Route, expect, sync_playwright

from verify import generate_password
from verify_account import AccountHarness
from verify_account_browser import frontend_identity
from verify_baseline import file_identity, new_run_root, write_json
from verify_media_albums import fixture
from verify_recycle import check, request


def login(page: Page, harness: AccountHarness, username: str, password: str) -> None:
    """仅在实际登录表单输入本轮内存密码，不记录输入或Cookie。"""
    page.goto(harness.client.base)
    page.get_by_label('用户名', exact=True).fill(username)
    page.get_by_label('密码', exact=True).fill(password)
    page.get_by_role('button', name='进入内容空间', exact=True).click()
    expect(page.locator('.app-shell')).to_be_visible()


def paint(page: Page) -> None:
    """等待两次实际绘制再采样响应式尺寸，避免把旧布局当作新视口。"""
    page.evaluate('() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))')


def verify_recovery(browser: Browser, harness: AccountHarness, root: Path, password: str, evidence: list[str], data: dict[str, Any]) -> None:
    """将真实分页及账号绑定与明确标记的浏览器故障注入分别核对。"""
    album: dict[str, Any] = request(harness.client, '/api/albums', 'POST', {'name': '分页与恢复', 'type': 'image'}, 201)['album']
    for item in data['items']['image'][:26]:
        request(harness.client, '/api/albums/' + str(album['id']) + '/items/' + str(item['id']), 'PUT')
    context = browser.new_context(viewport={'width': 1440, 'height': 1000})
    errors: list[str] = []  # 受控网络失败也不应产生未处理页面异常。
    try:
        page: Page = context.new_page()
        page.on('pageerror', lambda _: errors.append('未处理页面异常'))
        login(page, harness, 'albums-admin', password)
        page.get_by_role('button', name='我的合集', exact=True).first.click()
        page.get_by_role('button', name='图片合集', exact=True).click()
        page.get_by_role('button', name='打开合集：分页与恢复', exact=True).click()
        expect(page.locator('.album-member')).to_have_count(24)
        page.get_by_role('button', name='下一页', exact=True).click()
        expect(page.locator('.album-member')).to_have_count(2)
        expect(page.get_by_role('button', name=data['items']['image'][25]['title'], exact=True)).to_be_visible()
        check(evidence, True, '真实26名成员按24和2分页且末页内容准确')
        page.get_by_role('button', name='添加内容', exact=True).first.click()
        dialog = page.get_by_role('dialog')
        expect(dialog.locator('.album-candidate')).to_have_count(12)
        dialog.get_by_role('button', name='下一页', exact=True).click()
        expect(dialog.locator('.album-candidate h3').first).to_have_text(data['items']['image'][12]['title'])
        dialog.get_by_label('搜索可添加内容', exact=True).fill(data['items']['image'][-1]['title'])
        dialog.get_by_role('button', name='搜索', exact=True).click()
        expect(dialog.locator('.album-candidate')).to_have_count(1)
        expect(dialog.locator('.album-candidate h3')).to_have_text(data['items']['image'][-1]['title'])
        check(evidence, True, '候选内容真实按12项翻页且搜索重置页码')
        dialog.get_by_label('搜索可添加内容', exact=True).fill('不存在的合集候选')
        dialog.get_by_role('button', name='搜索', exact=True).click()
        expect(dialog).to_contain_text('没有匹配的内容')
        check(evidence, True, '真实候选搜索空态保留可编辑搜索入口')

        def unavailable(route: Route) -> None:
            """只注入本页读取故障，不更改服务与媒体。"""
            route.fulfill(status=503, json={'error': '合集读取验证故障'})

        page.route('**/api/items?*', unavailable, times=1)
        dialog.get_by_label('搜索可添加内容', exact=True).fill('照片')
        dialog.get_by_role('button', name='搜索', exact=True).click()
        expect(dialog.get_by_role('alert')).to_contain_text('合集读取验证故障')
        dialog.get_by_role('button', name='重新读取内容', exact=True).click()
        expect(dialog.locator('.album-candidate')).to_have_count(12)
        check(evidence, True, '受控候选读取503后可重新读取真实内容')
        page.keyboard.press('Escape')
        page.get_by_role('button', name='全部合集', exact=True).click()
        page.get_by_role('button', name='重命名合集：分页与恢复', exact=True).click()
        request(harness.client, '/api/albums/' + str(album['id']), 'PATCH', {'name': '其他页面已改名', 'revision': album['revision']})
        dialog = page.get_by_role('dialog')
        dialog.get_by_label('合集名称', exact=True).fill('不应覆盖')
        dialog.get_by_role('button', name='保存名称', exact=True).click()
        expect(dialog.get_by_role('alert')).to_contain_text('已被修改')
        dialog.get_by_role('button', name='读取最新合集', exact=True).click()
        expect(page.get_by_role('button', name='打开合集：其他页面已改名', exact=True)).to_be_visible()
        check(evidence, not any(row['name'] == '不应覆盖' for row in request(harness.client, '/api/albums')['albums']), '真实改名修订冲突先读取最新事实且没有覆盖他处名称')

        accepted: list[int] = []  # 仅记录服务已接受的合集编号，不保存凭据。

        def accepted_without_response(route: Route) -> None:
            """让真实POST提交成功，仅中断给浏览器的响应以模拟未知结果。"""
            response = route.fetch()
            if response.status != 201:
                raise AssertionError('真实创建未被服务接受')
            accepted.append(int(response.json()['album']['id']))
            route.abort('failed')

        page.route('**/api/albums', accepted_without_response, times=1)
        page.get_by_role('button', name='新建合集', exact=True).first.click()
        dialog = page.get_by_role('dialog')
        dialog.get_by_label('合集名称', exact=True).fill('响应中断仍已创建')
        dialog.get_by_role('button', name='创建合集', exact=True).click()
        expect(dialog.get_by_role('alert')).to_contain_text('保存结果尚未确认')
        expect(dialog.get_by_role('button', name='创建合集', exact=True)).not_to_be_visible()
        page.screenshot(path=str(root / 'album-unknown-write.png'), animations='disabled')
        dialog.get_by_role('button', name='读取最新合集', exact=True).click()
        expect(page.get_by_role('button', name='打开合集：响应中断仍已创建', exact=True)).to_be_visible()
        rows: list[dict[str, Any]] = [row for row in request(harness.client, '/api/albums')['albums'] if row['name'] == '响应中断仍已创建']
        check(evidence, len(accepted) == 1 and len(rows) == 1 and rows[0]['id'] == accepted[0], '真实POST已提交但响应受控中断后只读核对，未重复创建')
        page.get_by_role('button', name='新建合集', exact=True).first.click()
        dialog = page.get_by_role('dialog')
        dialog.get_by_label('合集名称', exact=True).fill('含\x7f控制')
        expect(dialog.get_by_role('button', name='创建合集', exact=True)).to_be_disabled()
        dialog.get_by_label('合集名称', exact=True).fill('😀' * 80)
        expect(dialog.get_by_role('button', name='创建合集', exact=True)).to_be_enabled()
        page.keyboard.press('Escape')
        check(evidence, True, '最终前端名称校验拒绝内部控制字符且允许80个表情')
        page.get_by_role('button', name='打开合集：响应中断仍已创建', exact=True).click()
        expect(page.get_by_role('heading', name='合集里还没有可见内容', exact=True)).to_be_visible()
        page.screenshot(path=str(root / 'album-empty-members.png'), animations='disabled')
        page.get_by_role('button', name='全部合集', exact=True).click()
        page.route('**/api/albums?type=comic', unavailable, times=1)
        page.get_by_role('button', name='漫画合集', exact=True).click()
        expect(page.locator('.media-albums').get_by_role('alert')).to_contain_text('合集读取验证故障')
        expect(page.get_by_role('button', name='新建合集', exact=True).first).to_be_disabled()
        page.get_by_role('button', name='重新读取合集', exact=True).click()
        expect(page.get_by_role('button', name='打开合集：浏览器漫画', exact=True)).to_be_visible()
        check(evidence, True, '受控列表读取503显示错误并可重读真实合集')

        held: list[Route] = []  # 保留迟到读取，验证切换类型会取消旧请求。

        def delay_images(route: Route) -> None:
            """持有一次图片合集读取，让后续类型查询先完成。"""
            held.append(route)

        page.route('**/api/albums?type=image', delay_images, times=1)
        page.get_by_role('button', name='图片合集', exact=True).click()
        for _ in range(100):
            if held:
                break
            page.wait_for_timeout(20)
        page.get_by_role('button', name='视频合集', exact=True).click()
        expect(page.get_by_role('button', name='打开合集：浏览器视频', exact=True)).to_be_visible()
        if len(held) != 1:
            raise AssertionError('迟到读取未进入本轮持有点')
        held[0].fulfill(json={'albums': request(harness.client, '/api/albums?type=image')['albums']})
        paint(page)
        expect(page.get_by_role('button', name='打开合集：其他页面已改名', exact=True)).not_to_be_visible()
        check(evidence, True, '受控迟到图片合集响应不能覆盖已切换的视频类型')

        viewer_password: str = generate_password()
        request(harness.client, '/api/users', 'POST', {'username': 'albums-binding-viewer', 'password': viewer_password, 'role': 'viewer', 'libraryIds': []}, 201)
        response = context.request.post(harness.client.base + '/api/login', data={'username': 'albums-binding-viewer', 'password': viewer_password})
        if response.status != 200:
            raise AssertionError('实际Cookie切换登录失败')
        page.get_by_role('button', name='图片合集', exact=True).click()
        expect(page.get_by_role('button', name='进入内容空间', exact=True)).to_be_visible()
        expect(page.get_by_role('button', name='打开合集：其他页面已改名', exact=True)).not_to_be_visible()
        check(evidence, True, '共享Cookie变更后旧账号绑定读取被正式服务拒绝并清空合集页面')
        check(evidence, not errors, '分页及故障恢复全程没有未处理页面异常')
    finally:
        context.close()


def verify_browser(browser: Browser, harness: AccountHarness, root: Path, password: str, evidence: list[str], data: dict[str, Any]) -> None:
    """通过真实页面创建三类合集，并覆盖成员、详情、读取、布局和家庭账号。"""
    context = browser.new_context(viewport={'width': 1440, 'height': 1000})
    errors: list[str] = []  # 只收集脚本异常类型，避免持久化异常正文。
    try:
        page: Page = context.new_page()
        page.on('pageerror', lambda _: errors.append('未处理页面异常'))
        login(page, harness, 'albums-admin', password)
        page.get_by_role('button', name='我的合集', exact=True).first.click()
        expect(page.get_by_role('heading', name='我的合集', exact=True)).to_be_visible()
        for kind, label in (('comic', '漫画'), ('video', '视频'), ('image', '图片')):
            page.get_by_role('button', name=label + '合集', exact=True).click()
            page.get_by_role('button', name='新建合集', exact=True).first.click()
            dialog = page.get_by_role('dialog')
            expect(dialog).to_be_visible()
            dialog.get_by_label('合集名称', exact=True).fill('浏览器' + label)
            dialog.get_by_role('button', name='创建合集', exact=True).click()
            expect(dialog).not_to_be_visible()
            page.get_by_role('button', name='打开合集：浏览器' + label, exact=True).click()
            page.get_by_role('button', name='添加内容', exact=True).first.click()
            dialog = page.get_by_role('dialog')
            title: str = data['items'][kind][0]['title']
            dialog.get_by_role('button', name='加入合集：' + title, exact=True).click()
            expect(dialog.get_by_role('button', name='已加入合集：' + title, exact=True)).to_be_disabled()
            if kind == 'image':
                next_title: str = data['items']['image'][1]['title']
                dialog.get_by_role('button', name='加入合集：' + next_title, exact=True).click()
                expect(dialog.get_by_role('button', name='已加入合集：' + next_title, exact=True)).to_be_disabled()
            expect(dialog.get_by_role('button', name='完成', exact=True)).to_be_enabled()
            page.keyboard.press('Escape')
            expect(dialog).not_to_be_visible()
            album = next(row for row in request(harness.client, '/api/albums?type=' + kind)['albums'] if row['name'] == '浏览器' + label)
            check(evidence, album['itemCount'] == (2 if kind == 'image' else 1), label + '页面真实创建合集并写入成员')
            page.get_by_role('button', name=title, exact=True).click()
            detail = page.get_by_role('dialog')
            picker = detail.get_by_role('region', name='所属合集', exact=True)
            expect(picker).to_be_visible()
            picker.get_by_role('button', name='移出所选合集', exact=True).click()
            expect(picker.get_by_role('button', name='加入所选合集', exact=True)).to_be_enabled()
            picker.get_by_role('button', name='加入所选合集', exact=True).click()
            expect(picker.get_by_role('button', name='移出所选合集', exact=True)).to_be_enabled()
            if kind == 'image':
                picker.get_by_label('新合集名称', exact=True).fill('详情直接创建')
                picker.get_by_role('button', name='新建并加入', exact=True).click()
                expect(picker.get_by_role('status')).to_contain_text('并加入当前内容')
                check(evidence, any(row['name'] == '详情直接创建' and row['containsItem'] for row in request(harness.client, '/api/albums?itemId=' + str(data['items'][kind][0]['id']))['albums']), '内容详情可以直接创建同类型合集并加入')
            detail.get_by_role('button', name='开始播放' if kind == 'video' else '查看大图' if kind == 'image' else '开始阅读', exact=True).click()
            expect(page.locator('.reader-shell')).to_be_visible()
            if kind == 'video':
                expect(page.locator('video')).to_be_visible()
                page.wait_for_function('() => { const video = document.querySelector("video"); return video && video.readyState >= 2 && video.videoWidth > 0 }')
            elif kind == 'comic':
                expect(page.locator('.reader-shell img').first).to_be_visible()
            else:
                expect(page.locator('.reader-shell img').first).to_be_visible()
                page.get_by_role('button', name='下一张', exact=True).click()
                expect(page.locator('.reader-title h2')).to_have_text(data['items']['image'][1]['title'])
                page.get_by_role('button', name='上一张', exact=True).click()
                expect(page.locator('.reader-title h2')).to_have_text(title)
                check(evidence, True, '图片阅读器上一张与下一张严格保留合集成员上下文')
            page.keyboard.press('Escape')
            expect(page.locator('.reader-shell')).not_to_be_visible()
            check(evidence, True, label + '合集成员沿用原阅读或播放入口并正常关闭')
            page.get_by_role('button', name='全部合集', exact=True).click()
        page.get_by_role('button', name='重命名合集：浏览器图片', exact=True).click()
        dialog = page.get_by_role('dialog')
        dialog.get_by_label('合集名称', exact=True).fill('旅行与日常')
        dialog.get_by_role('button', name='保存名称', exact=True).click()
        expect(page.get_by_role('button', name='打开合集：旅行与日常', exact=True)).to_be_visible()
        check(evidence, any(row['name'] == '旅行与日常' for row in request(harness.client, '/api/albums?type=image')['albums']), '页面改名写入服务器并更新合集卡片')
        for width in (375, 768, 1024, 1440):
            for theme in ('light', 'dark'):
                page.set_viewport_size({'width': width, 'height': 1000})
                page.evaluate('(theme) => document.documentElement.dataset.theme = theme', theme)
                paint(page)
                check(evidence, page.evaluate('document.documentElement.scrollWidth <= innerWidth'), str(width) + 'px ' + theme + '合集列表无水平溢出')
                check(evidence, page.locator('.media-albums button').evaluate_all('(nodes) => nodes.filter(node => node.getClientRects().length).every(node => node.getBoundingClientRect().height >= 44 && node.getBoundingClientRect().width >= 44)'), str(width) + 'px ' + theme + '合集按钮触达范围至少44px')
                page.screenshot(path=str(root / ('albums-' + str(width) + '-' + theme + '.png')), full_page=True, animations='disabled')
                page.get_by_role('button', name='打开合集：旅行与日常', exact=True).click()
                page.get_by_role('button', name='添加内容', exact=True).first.click()
                paint(page)
                check(evidence, page.get_by_role('dialog').evaluate('(node) => node.getBoundingClientRect().width <= innerWidth && node.scrollWidth <= node.clientWidth + 1'), str(width) + 'px ' + theme + '添加内容弹窗保持视口内布局')
                page.screenshot(path=str(root / ('album-add-' + str(width) + '-' + theme + '.png')), animations='disabled')
                page.keyboard.press('Escape')
                page.get_by_role('button', name='全部合集', exact=True).click()
        page.set_viewport_size({'width': 1440, 'height': 1000})
        page.get_by_role('button', name='打开合集：旅行与日常', exact=True).click()
        image_title: str = data['items']['image'][0]['title']
        page.get_by_role('button', name='从合集中移除：' + image_title, exact=True).click()
        expect(page.get_by_role('button', name='从合集中移除：' + image_title, exact=True)).not_to_be_visible()
        album = next(row for row in request(harness.client, '/api/albums?type=image')['albums'] if row['name'] == '旅行与日常')
        check(evidence, album['itemCount'] == 1 and request(harness.client, '/api/items/' + str(data['items']['image'][0]['id']))['item']['id'] == data['items']['image'][0]['id'], '页面移除成员后原媒体保持可读')
        page.get_by_role('button', name='全部合集', exact=True).click()
        trigger = page.get_by_role('button', name='删除合集：旅行与日常', exact=True)
        trigger.click()
        page.keyboard.press('Escape')
        expect(trigger).to_be_focused()
        check(evidence, any(row['name'] == '旅行与日常' for row in request(harness.client, '/api/albums')['albums']), '删除确认可由Escape取消并恢复触发按钮焦点')
        trigger.click()
        page.get_by_role('dialog').get_by_role('button', name='确认删除合集', exact=True).click()
        expect(page.get_by_role('button', name='打开合集：旅行与日常', exact=True)).not_to_be_visible()
        check(evidence, not any(row['name'] == '旅行与日常' for row in request(harness.client, '/api/albums')['albums']), '页面确认删除只移除合集元数据')
        viewer_password: str = generate_password()
        request(harness.client, '/api/users', 'POST', {'username': 'albums-browser-viewer', 'password': viewer_password, 'role': 'viewer', 'libraryIds': [data['libraries']['image']]}, 201)
        viewer_context = browser.new_context(viewport={'width': 375, 'height': 900})
        try:
            viewer: Page = viewer_context.new_page()
            login(viewer, harness, 'albums-browser-viewer', viewer_password)
            viewer.get_by_role('button', name='更多内容与管理', exact=True).click()
            viewer.get_by_role('dialog').get_by_role('button', name='我的合集', exact=True).click()
            viewer.get_by_role('button', name='图片合集', exact=True).click()
            expect(viewer.get_by_role('button', name='打开合集：浏览器漫画', exact=True)).not_to_be_visible()
            viewer.get_by_role('button', name='新建合集', exact=True).first.click()
            viewer.get_by_role('dialog').get_by_label('合集名称', exact=True).fill('成员自己的照片')
            viewer.get_by_role('dialog').get_by_role('button', name='创建合集', exact=True).click()
            expect(viewer.get_by_role('button', name='打开合集：成员自己的照片', exact=True)).to_be_visible()
            check(evidence, not any(row['name'] == '成员自己的照片' for row in request(harness.client, '/api/albums')['albums']), '移动端成员能通过更多管理自己的合集且与管理员隔离')
        finally:
            viewer_context.close()
        check(evidence, not errors, '真实合集页面操作没有未处理脚本异常')
    finally:
        context.close()


def main() -> int:
    """绑定明确前后端产物和浏览器，记录实际通过证据与进程清理结果。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', required=True, type=Path, help='本轮Go服务产物')
    parser.add_argument('--web-dir', type=Path, default=Path('web/dist'), help='本轮前端构建目录')
    parser.add_argument('--browser', type=Path, default=Path('C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'), help='现有Chromium浏览器路径，不自动安装')
    parser.add_argument('--root', help='仓库.runtime/verify下全新证据目录')
    args = parser.parse_args()
    binary, web, executable = args.binary.resolve(), args.web_dir.resolve(), args.browser.resolve()
    if not binary.is_file() or not executable.is_file() or not (web / 'index.html').is_file():
        parser.error('服务、前端或浏览器产物不存在')
    root: Path = new_run_root(args.root, 'media-albums-browser')
    evidence: list[str] = []
    harness: AccountHarness = AccountHarness(binary, root / 'application', evidence)
    passed: bool = False
    cleanup_failed: bool = False
    failure: str = ''
    password: str = generate_password()
    try:
        shutil.copytree(web, harness.root / 'web', dirs_exist_ok=True)
        check(evidence, frontend_identity(web) == frontend_identity(harness.root / 'web'), '浏览器服务使用本轮相同前端资源摘要')
        harness.start()
        request(harness.client, '/api/setup', 'POST', {'username': 'albums-admin', 'password': password}, 201)
        data: dict[str, Any] = fixture(harness)
        with sync_playwright() as playwright:
            browser: Browser = playwright.chromium.launch(executable_path=str(executable), headless=True)
            try:
                verify_browser(browser, harness, root, password, evidence, data)
                verify_recovery(browser, harness, root, password, evidence, data)
                passed = True
            finally:
                browser.close()
    except Exception as error:
        failure = type(error).__name__ + ':' + ','.join(str(frame.lineno) for frame in traceback.extract_tb(error.__traceback__))
        print('合集浏览器验收失败：' + failure, file=sys.stderr, flush=True)
    finally:
        try:
            harness.stop()
        except BaseException:
            cleanup_failed = True
        write_json(root / 'assertions.json', evidence)
        write_json(root / 'result.json', {'passed': passed and not cleanup_failed, 'assertions': len(evidence), 'artifact': file_identity(binary), 'frontend': frontend_identity(web), 'cleanupFailed': cleanup_failed, 'failure': failure, 'targetNAS': False, 'limits': ['真实本机Chromium与HTTP，不代表NAS/Linux实机验证', '同一视口截图在两次实际绘制后取得，图像验收仍需人工或视觉检查']})
    print(('合集浏览器验证通过：' if passed and not cleanup_failed else '合集浏览器验证未完成：') + str(len(evidence)) + '项；证据：' + str(root), flush=True)
    return 0 if passed and not cleanup_failed else 1


if __name__ == '__main__':
    from project_env import run_cli

    raise SystemExit(run_cli(main))
