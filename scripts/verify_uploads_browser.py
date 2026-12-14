"""用真实隔离服务和 Chromium 验证本地上传界面、原阅读器及恢复行为。"""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import platform
import re
import shutil
import struct
import sys
import time
import traceback
from typing import Any
import zlib

from playwright.sync_api import Browser, Page, Route, TimeoutError as BrowserTimeoutError, expect, sync_playwright

from verify import generate_password
from verify_account_browser import frontend_identity
from verify_baseline import file_identity, new_run_root, now, source_identity, write_json
from verify_uploads import UploadHarness, api, cleanup_payload, fixtures


def check(evidence: list[str], condition: bool, label: str) -> None:
    """仅记录实际通过的固定说明，异常不包含凭据和响应正文。"""
    if not condition:
        raise AssertionError(label)
    evidence.append(label)
    print('  ✓ ' + label, flush=True)


def login(page: Page, harness: UploadHarness, username: str, password: str) -> None:
    """通过实际登录表单建立当前账号的浏览器会话。"""
    page.goto(harness.client.base)
    page.get_by_label('用户名', exact=True).fill(username)
    page.get_by_label('密码', exact=True).fill(password)
    page.get_by_role('button', name='进入内容空间', exact=True).click()
    expect(page.locator('.app-shell')).to_be_visible()


def paint(page: Page) -> None:
    """等待两次绘制后读取布局，避免旧视口结果混入证据。"""
    page.evaluate('() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))')


def uploads(harness: UploadHarness) -> list[dict[str, Any]]:
    """读取当前管理员实际上传会话，不用前端进度推断入库结果。"""
    return api(harness.client, '/api/uploads?pageSize=100')['uploads']


def wait_import(page: Page, harness: UploadHarness, previous: set[str]) -> dict[str, Any]:
    """同时推动真实页面事件循环，并等待新会话全部实际索引覆盖。"""
    deadline: float = time.monotonic() + 60
    while time.monotonic() < deadline:
        rows: list[dict[str, Any]] = [row for row in uploads(harness) if row['id'] not in previous]
        if len(rows) == 1:
            row: dict[str, Any] = rows[0]
            if row['state'] == 'published' and row['importState'] == 'imported' and row['itemIds']:
                return row
            if row['state'] in ('failed', 'blocked', 'recovery_required'):
                raise AssertionError('浏览器上传的新会话未能发布入库')
        page.wait_for_timeout(100)
    raise AssertionError('浏览器上传实际入库超时')


def verify_browser(browser: Browser, harness: UploadHarness, root: Path, password: str, data: dict[str, dict[str, Path]], evidence: list[str]) -> None:
    """从实际页面上传四类文件，并检查读取、布局、关闭面板和成员权限。"""
    context = browser.new_context(viewport={'width': 1440, 'height': 1000})
    errors: list[str] = []  # 只保存固定异常类别，避免记录不受控正文。
    try:
        page: Page = context.new_page()
        page.on('pageerror', lambda _: errors.append('未处理页面异常'))
        login(page, harness, 'uploads-browser-admin', password)
        for kind, label, name in (('image', '图片', '照片.png'), ('video', '视频', '真实视频.MP4'), ('novel', '小说', '中文故事.txt'), ('comic', '漫画', '自然页序.cbz')):
            page.get_by_role('button', name=label, exact=True).first.click()
            page.get_by_role('button', name='本地上传', exact=True).first.click()
            dialog = page.get_by_role('dialog')
            expect(dialog).to_be_visible()
            previous: set[str] = {row['id'] for row in uploads(harness)}
            dialog.get_by_label('选择本地上传文件', exact=True).set_input_files(str(data[kind][name]))
            dialog.get_by_role('button', name=re.compile(r'^确认上传 \d+ 个文件$')).click()
            result: dict[str, Any] = wait_import(page, harness, previous)
            check(evidence, result['contentType'] == kind and len(result['itemIds']) == 1, label + '：实际页面选择文件、分片发送并得到真实入库条目')
            # 完成后仍需通过正式原文件接口验证字节，不以队列文字替代持久事实。
            code, _, body = harness.client.request('/api/items/' + str(result['itemIds'][0]) + '/file')
            check(evidence, code == 200 and body == data[kind][name].read_bytes(), label + '：原文件字节与浏览器选择的本地文件完全相同')
            card = dialog.locator('.upload-queue-card').filter(has=page.get_by_text(result['title'], exact=True)).first
            expect(card.get_by_role('button', name='查看内容', exact=True)).to_be_visible(timeout=10000)
            card.get_by_role('button', name='查看内容', exact=True).click()
            expect(dialog).not_to_be_visible()
            item: dict[str, Any] = api(harness.client, '/api/items/' + str(result['itemIds'][0]))['item']
            page.get_by_role('button', name=item['title'], exact=True).first.click()
            detail = page.get_by_role('dialog')
            detail.get_by_role('button', name='开始播放' if kind == 'video' else '查看大图' if kind == 'image' else '开始阅读', exact=True).click()
            expect(page.locator('.reader-shell')).to_be_visible()
            if kind == 'video':
                page.wait_for_function('() => { const video=document.querySelector("video"); return video && video.readyState>=2 && video.videoWidth>0 }')
            elif kind == 'novel':
                expect(page.locator('.reader-shell')).to_contain_text('本地上传保留完整中文')
            else:
                page.wait_for_function('() => Array.from(document.querySelectorAll(".reader-shell img")).some(image => image.complete && image.naturalWidth>0)')
            page.get_by_role('button', name='关闭阅读器', exact=True).click()
            expect(page.locator('.reader-shell')).not_to_be_visible()
            check(evidence, True, label + '：上传内容可从原详情入口实际打开并完成解码或正文展示')

        page.get_by_role('button', name='本地上传', exact=True).first.click()
        dialog = page.get_by_role('dialog')
        for width in (375, 768, 1024, 1440):
            for theme in ('light', 'dark'):
                page.set_viewport_size({'width': width, 'height': 1000})
                page.evaluate('(theme) => { document.documentElement.dataset.theme = theme; localStorage.setItem("nas-theme", theme) }', theme)
                paint(page)
                check(evidence, dialog.evaluate('(node) => { const rect=node.getBoundingClientRect(); return rect.left>=-1 && rect.right<=innerWidth+1 && node.scrollWidth<=node.clientWidth+1 }'), str(width) + 'px ' + theme + '：上传面板和队列保持在视口内')
                page.screenshot(path=str(root / ('uploads-' + str(width) + '-' + theme + '.png')), animations='disabled')
        page.keyboard.press('Escape')
        expect(dialog).not_to_be_visible()
        check(evidence, not errors, '真实四类上传与响应式操作没有未处理页面异常')
    finally:
        context.close()


def verify_recovery(browser: Browser, harness: UploadHarness, root: Path, password: str, data: dict[str, dict[str, Path]], evidence: list[str]) -> None:
    """在明确标记的请求持有点暂停，刷新后核对错误文件拒绝和原文件续传。"""
    source: Path = harness.sources / '浏览器分片恢复.png'
    original: bytes = data['image']['照片.png'].read_bytes()
    payload: bytes = b'upload-browser\x00' + b'x' * (16 * 1024 ** 2 + 137)
    ancillary: bytes = struct.pack('>I', len(payload)) + b'tEXt' + payload + struct.pack('>I', zlib.crc32(b'tEXt' + payload))
    source.write_bytes(original[:-12] + ancillary + original[-12:])
    wrong: Path = harness.sources / 'changed' / source.name
    wrong.parent.mkdir()
    changed: bytearray = bytearray(source.read_bytes())
    changed[100] ^= 1
    wrong.write_bytes(changed)
    os.utime(wrong, ns=(source.stat().st_atime_ns, source.stat().st_mtime_ns))
    context = browser.new_context(viewport={'width': 1440, 'height': 1000})
    held: list[Route] = []  # 只持有当前工具自身浏览器的第二片，第一片经过实际服务确认。
    try:
        page: Page = context.new_page()
        login(page, harness, 'uploads-browser-admin', password)
        page.get_by_role('button', name='图片', exact=True).first.click()
        page.get_by_role('button', name='本地上传', exact=True).first.click()
        dialog = page.get_by_role('dialog')
        previous: set[str] = {row['id'] for row in uploads(harness)}
        part_route: str = '**/api/uploads/*/files/*/parts/*'
        page.route(part_route, lambda route: route.continue_() if route.request.url.endswith('/0') else held.append(route))
        dialog.get_by_label('选择本地上传文件', exact=True).set_input_files(str(source))
        dialog.get_by_role('button', name=re.compile(r'^确认上传 \d+ 个文件$')).click()
        deadline: float = time.monotonic() + 30
        while time.monotonic() < deadline:
            current: list[dict[str, Any]] = [row for row in uploads(harness) if row['id'] not in previous]
            if held and len(current) == 1 and current[0]['confirmedBytes'] == 8 * 1024 ** 2:
                break
            page.wait_for_timeout(50)
        check(evidence, bool(held) and len(current) == 1 and current[0]['confirmedBytes'] == 8 * 1024 ** 2, '受控故障注入：真实第一片发送后，其余分片进入浏览器持有点')
        card = dialog.locator('.upload-queue-card').filter(has=page.get_by_text(source.name, exact=True)).first
        card.get_by_role('button', name='暂停', exact=True).click()
        for route in held:
            route.abort('aborted')
        page.unroute(part_route)
        expect(card.get_by_role('button', name='继续上传', exact=True)).to_be_visible()
        current: list[dict[str, Any]] = [row for row in uploads(harness) if row['id'] not in previous]
        check(evidence, len(current) == 1 and current[0]['confirmedBytes'] == 8 * 1024 ** 2 and current[0]['state'] == 'receiving', '暂停仅保留实际第一片确认字节，不触发提前整理')
        page.reload()
        expect(page.locator('.app-shell')).to_be_visible()
        page.get_by_role('button', name='图片', exact=True).first.click()
        page.get_by_role('button', name='本地上传', exact=True).first.click()
        dialog = page.get_by_role('dialog')
        card = dialog.locator('.upload-queue-card').filter(has=page.get_by_text(source.name, exact=True)).first
        expect(card.get_by_role('button', name='重新选择源文件', exact=True)).to_be_visible()
        with page.expect_file_chooser() as chooser:
            card.get_by_role('button', name='重新选择源文件', exact=True).click()
        chooser.value.set_files(str(wrong))
        card.get_by_role('button', name='继续上传', exact=True).click()
        expect(card).to_contain_text('源文件与已上传内容不同', timeout=15000)
        check(evidence, api(harness.client, '/api/uploads/' + current[0]['id'])['upload']['confirmedBytes'] == 8 * 1024 ** 2, '刷新后同名同大小同修改时间的错误文件经完整已确认片摘要复核拒绝')
        with page.expect_file_chooser() as chooser:
            card.get_by_role('button', name='重新选择源文件', exact=True).click()
        chooser.value.set_files(str(source))
        card.get_by_role('button', name='继续上传', exact=True).click()
        dialog.get_by_role('button', name='关闭对话框', exact=True).click()
        expect(dialog).not_to_be_visible()
        result: dict[str, Any] = wait_import(page, harness, previous)
        check(evidence, result['id'] == current[0]['id'] and result['confirmedBytes'] == source.stat().st_size, '重新选择原文件并关闭面板后，本页队列继续发送并完成实际入库')

        viewer_password: str = generate_password()
        api(harness.client, '/api/users', 'POST', {'username': 'uploads-browser-viewer', 'password': viewer_password, 'role': 'viewer', 'libraryIds': [result['libraryId']]}, 201)
        viewer_context = browser.new_context(viewport={'width': 375, 'height': 900})
        try:
            viewer: Page = viewer_context.new_page()
            login(viewer, harness, 'uploads-browser-viewer', viewer_password)
            viewer.get_by_role('button', name='图片', exact=True).first.click()
            expect(viewer.get_by_role('button', name='本地上传', exact=True)).to_have_count(0)
            check(evidence, True, '移动端只读成员可浏览授权内容，页面不提供管理员上传入口')
        finally:
            viewer_context.close()
    finally:
        context.close()


def verify_settings(browser: Browser, harness: UploadHarness, root: Path, password: str, evidence: list[str]) -> None:
    """从实际设置表单验证即时开关、持久读取、未知响应重试和响应式布局。"""
    context = browser.new_context(viewport={'width': 1440, 'height': 1000})
    try:
        page: Page = context.new_page()
        errors: list[str] = []  # 页面异常只记类别，不记录不受控内容。
        page.on('pageerror', lambda _: errors.append('设置页面异常'))
        login(page, harness, 'uploads-browser-admin', password)
        page.evaluate("location.hash = '#capabilities'")
        card = page.get_by_role('region', name=re.compile(r'^本地上传'))
        switch = card.get_by_label('启用本地上传', exact=True)
        pixel_limit = card.get_by_label('图片及漫画散图像素上限', exact=True)
        expect(switch).to_be_checked()
        expect(switch).to_be_enabled()
        expect(pixel_limit).to_have_value('8000')
        pixel_limit.fill('40100')
        expect(card).to_contain_text('请输入 100–40000 万之间且按 100 万递增的像素上限')
        expect(card.get_by_role('button', name='保存上传设置', exact=True)).to_be_disabled()
        pixel_limit.fill('40000')
        card.get_by_role('button', name='保存上传设置', exact=True).click()
        expect(pixel_limit).to_have_value('40000')
        check(evidence, api(harness.client, '/api/uploads/settings')['maxImagePixels'] == 400_000_000, '上传设置：前端可保存最高4亿像素，并拒绝超范围输入')
        page.reload()
        pixel_limit = page.get_by_role('region', name=re.compile(r'^本地上传')).get_by_label('图片及漫画散图像素上限', exact=True)
        expect(pixel_limit).to_have_value('40000')
        check(evidence, api(harness.client, '/api/uploads/settings')['maxImagePixels'] == 400_000_000, '上传设置：刷新后显示服务端持久保存的4亿像素上限')
        check(evidence, api(harness.client, '/api/capabilities')['editable'] is False, '上传设置：普通服务宿主能力表单仍只读，本地上传开关可独立编辑')
        switch.uncheck()
        card.get_by_role('button', name='保存上传设置', exact=True).click()
        expect(card).to_contain_text('本地上传已关闭，设置已保存')
        check(evidence, not api(harness.client, '/api/uploads/capabilities')['enabled'], '上传设置：实际前端关闭并保存，无需重启即停止接收能力')
        page.reload()
        expect(switch).not_to_be_checked()
        check(evidence, not api(harness.client, '/api/uploads/settings')['enabled'], '上传设置：刷新页面仍显示服务端已持久保存的关闭值')
        page.get_by_role('button', name='图片', exact=True).first.click()
        page.get_by_role('button', name='本地上传', exact=True).first.click()
        dialog = page.get_by_role('dialog')
        expect(dialog).to_contain_text('本地上传暂不可用')
        dialog.get_by_role('button', name='打开上传设置', exact=True).click()
        expect(dialog).not_to_be_visible()
        expect(switch).to_be_visible()
        check(evidence, True, '上传设置：关闭状态的上传面板可直接返回能力设置，先关闭原对话框')

        accepted: list[dict[str, Any]] = []  # 冻结正文只含非秘密开关、版本及随机请求号。

        def lose_response(route: Route) -> None:
            """让实际服务接受保存后丢弃响应，验证页面不会生成第二个意图。"""
            if route.request.method != 'PUT':
                route.continue_()
                return
            accepted.append(route.request.post_data_json)
            response = route.fetch()
            if response.status != 200:
                raise AssertionError('丢响应夹具未被真实服务接受')
            route.abort('failed')

        page.route('**/api/uploads/settings', lose_response)
        switch.check()
        card.get_by_role('button', name='保存上传设置', exact=True).click()
        expect(card.get_by_role('button', name='重试原保存请求', exact=True)).to_be_visible()
        expect(switch).to_be_disabled()
        check(evidence, api(harness.client, '/api/uploads/settings')['enabled'], '上传设置：实际保存成功但响应丢失，页面锁定原选择并等待原请求重试')
        card.get_by_role('button', name='重新读取上传设置', exact=True).click()
        expect(switch).to_be_disabled()
        page.unroute('**/api/uploads/settings', lose_response)

        def observe_retry(route: Route) -> None:
            """记录同一次重试正文后交给真实服务处理。"""
            if route.request.method == 'PUT':
                accepted.append(route.request.post_data_json)
            route.continue_()

        page.route('**/api/uploads/settings', observe_retry)
        card.get_by_role('button', name='重试原保存请求', exact=True).click()
        expect(card).to_contain_text('本地上传已启用，设置已保存，无需重启')
        expect(switch).to_be_enabled()
        check(evidence, len(accepted) == 2 and accepted[0] == accepted[1], '上传设置：重新读取不会解除未知意图锁定，重试完整复用原版本、请求号和开关值')
        page.unroute('**/api/uploads/settings', observe_retry)

        def conflict(route: Route) -> None:
            """注入明确的并发冲突，服务端保存事实不发生变化。"""
            if route.request.method == 'PUT':
                route.fulfill(status=409, content_type='application/json', body='{"error":"上传设置已被其他页面修改"}')
            else:
                route.continue_()

        page.route('**/api/uploads/settings', conflict)
        switch.uncheck()
        card.get_by_role('button', name='保存上传设置', exact=True).click()
        expect(card).to_contain_text('请重新读取上传设置，核对后再保存')
        expect(switch).to_be_disabled()
        page.unroute('**/api/uploads/settings', conflict)
        card.get_by_role('button', name='重新读取上传设置', exact=True).click()
        expect(switch).to_be_checked()
        expect(switch).to_be_enabled()
        check(evidence, api(harness.client, '/api/uploads/settings')['enabled'], '上传设置：明确冲突停止旧意图，重新读取后核对当前值，不自动重放')
        switch.focus()
        page.keyboard.press('Space')
        expect(switch).not_to_be_checked()
        card.get_by_role('button', name='重新读取上传设置', exact=True).click()
        expect(switch).to_be_checked()
        check(evidence, True, '上传设置：标签和原生复选框支持键盘操作，重新读取可撤销未保存修改')

        for width in (375, 768, 1024, 1440):
            for theme in ('light', 'dark'):
                page.set_viewport_size({'width': width, 'height': 1000})
                page.evaluate('(theme) => { document.documentElement.dataset.theme = theme }', theme)
                card.scroll_into_view_if_needed()
                paint(page)
                check(evidence, card.evaluate('(node) => { const r=node.getBoundingClientRect(); return r.left>=-1 && r.right<=innerWidth+1 && node.scrollWidth<=node.clientWidth+1 }'), str(width) + 'px ' + theme + '：上传设置卡片、开关和保存操作保持在视口内')
                page.screenshot(path=str(root / ('upload-settings-' + str(width) + '-' + theme + '.png')), animations='disabled')
        check(evidence, not errors, '上传设置：开关、丢响应、冲突和布局检查均无未处理页面异常')
    finally:
        context.close()


def main() -> int:
    """绑定明确产物并启动自有浏览器和应用，失败也保留精简证据。"""
    parser: argparse.ArgumentParser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', required=True, type=Path, help='本轮实际 Go 服务产物')
    parser.add_argument('--web-dir', type=Path, default=Path('web/dist'), help='本轮前端构建目录')
    parser.add_argument('--browser', type=Path, default=Path('C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'), help='已有 Chromium 浏览器，不自动安装')
    parser.add_argument('--root', help='仓库 .runtime/verify 下全新运行目录')
    parser.add_argument('--evidence-dir', type=Path, help='可选精简结果目录，不复制凭据和媒体正文')
    parser.add_argument('--case', choices=('all', 'settings'), default='all', help='默认运行全部场景，也可单独复核上传设置')
    args: argparse.Namespace = parser.parse_args()
    binary, web, executable = args.binary.resolve(), args.web_dir.resolve(), args.browser.resolve()
    if not binary.is_file() or not executable.is_file() or not (web / 'index.html').is_file():
        parser.error('服务、前端或浏览器产物不存在')
    root: Path = new_run_root(args.root, 'uploads-browser')
    evidence: list[str] = []  # 仅保存实际执行通过的固定断言。
    harness: UploadHarness = UploadHarness(binary, root / 'application', evidence)
    password: str = generate_password()
    passed: bool = False
    cleanup_failed: bool = False
    failure: str = ''
    started_at: str = now()
    try:
        shutil.copytree(web, harness.root / 'web', dirs_exist_ok=True)
        check(evidence, frontend_identity(web) == frontend_identity(harness.root / 'web'), '浏览器实例使用本轮相同前端资源摘要')
        harness.start()
        api(harness.client, '/api/setup', 'POST', {'username': 'uploads-browser-admin', 'password': password}, 201, user_id=None)
        data: dict[str, dict[str, Path]] = fixtures(harness)
        with sync_playwright() as playwright:
            browser: Browser = playwright.chromium.launch(executable_path=str(executable), headless=True)
            try:
                if args.case == 'all':
                    verify_browser(browser, harness, root, password, data, evidence)
                    verify_recovery(browser, harness, root, password, data, evidence)
                verify_settings(browser, harness, root, password, evidence)
                passed = True
            finally:
                browser.close()
    except Exception as error:
        failure = type(error).__name__ + ':' + ','.join(str(frame.lineno) for frame in traceback.extract_tb(error.__traceback__))
        print('上传浏览器验收失败：' + failure, file=sys.stderr, flush=True)
        if isinstance(error, (AssertionError, BrowserTimeoutError)):
            print(str(error), file=sys.stderr, flush=True)
    finally:
        try:
            harness.stop()
            cleanup_payload(root)
        except BaseException:
            cleanup_failed = True
        result: dict[str, Any] = {'passed': passed and not cleanup_failed, 'selectedCase': args.case, 'assertions': len(evidence), 'startedAt': started_at, 'finishedAt': now(), 'platform': platform.platform(), 'source': source_identity(), 'artifact': file_identity(binary), 'frontend': frontend_identity(web), 'runRoot': str(root.relative_to(Path.cwd())), 'cleanupFailed': cleanup_failed, 'failure': failure, 'targetNAS': False, 'limits': ['真实本机 HTTP 与 Chromium，不代表目标 NAS、移动设备或代理性能', '截图和尺寸断言是布局证据，不能替代全部视觉可用性验收']}
        write_json(root / 'assertions.json', evidence)
        write_json(root / 'result.json', result)
        if args.evidence_dir:
            destination: Path = args.evidence_dir.resolve()
            destination.mkdir(parents=True, exist_ok=True)
            prefix: str = 'browser' if args.case == 'all' else 'browser-settings'
            write_json(destination / (prefix + '-result.json'), result)
            write_json(destination / (prefix + '-assertions.json'), evidence)
    print(('上传浏览器验证通过：' if passed and not cleanup_failed else '上传浏览器验证未完成：') + str(len(evidence)) + '项；证据：' + str(root), flush=True)
    return 0 if passed and not cleanup_failed else 1


if __name__ == '__main__':
    from project_env import run_cli

    raise SystemExit(run_cli(main))
