"""用隔离真实服务、Edge和OPFS写盘验证浏览器分片下载；不访问用户实例。"""

from __future__ import annotations

import sys

if __name__ == '__main__':
    sys.dont_write_bytecode = True

import argparse
from pathlib import Path
import shutil
import time
import traceback
from typing import Any

from playwright.sync_api import Browser, Page, expect, sync_playwright

from verify import generate_password
from verify_account import AccountHarness
from verify_account_browser import frontend_identity
from verify_baseline import file_identity, new_run_root, sanitize, write_json
from verify_recycle import check, request


LARGE_BYTES: int = 65 * 1024 * 1024 + 137  # 大于64MiB且末片不完整的实际字节夹具。
CHUNK_BYTES: int = 8 * 1024 * 1024  # 与产品合同一致的预期分片上界，不改变生产参数。
SENTINEL: list[int] = [83, 65, 70, 69]  # 目标旧文件内容，用于确认失败没有提交部分结果。


def fixture(harness: AccountHarness) -> dict[str, Any]:
    """通过真实扫描注册确定内容的大视频及可原生下载的小小说。"""
    video: Path = harness.root / 'media' / 'video'
    novel: Path = harness.root / 'media' / 'novel'
    video.mkdir()
    novel.mkdir()
    source: Path = video / '分片验证.mp4'
    block: bytes = bytes(range(256)) * 4096
    with source.open('wb') as stream:
        for _ in range(LARGE_BYTES // len(block)):
            stream.write(block)
        stream.write(block[:LARGE_BYTES % len(block)])
    small: bytes = ('浏览器原生下载验证。\n' * 100).encode('utf-8')
    (novel / '原生验证.txt').write_bytes(small)
    for kind, directory in (('video', video), ('novel', novel)):
        request(harness.client, '/api/libraries', 'POST', {'name': kind + '下载验证', 'type': kind, 'path': str(directory)}, 201)
    deadline: float = time.monotonic() + 30
    while time.monotonic() < deadline:
        items: list[dict[str, Any]] = request(harness.client, '/api/items?pageSize=48')['items']
        if len(items) == 2:
            jobs: list[dict[str, Any]] = request(harness.client, '/api/jobs')['jobs']
            if not any(job['kind'] == 'scan' and job['status'] in ('queued', 'running') for job in jobs):
                if any(job['kind'] == 'scan' and job['status'] == 'failed' for job in jobs):
                    raise AssertionError('下载夹具扫描失败')
                return {'large': next(item for item in items if item['type'] == 'video'), 'small': next(item for item in items if item['type'] == 'novel'), 'smallBytes': small}
        time.sleep(0.1)
    raise AssertionError('下载夹具没有在预算内注册')


def login(page: Page, harness: AccountHarness, password: str) -> None:
    """使用当前隔离账号在实际表单登录，密码仅留在内存。"""
    if not page.get_by_label('用户名', exact=True).is_visible():
        page.goto(harness.client.base)
    page.get_by_label('用户名', exact=True).fill('browser-download-admin')
    page.get_by_label('密码', exact=True).fill(password)
    page.get_by_role('button', name='进入内容空间', exact=True).click()
    expect(page.locator('.app-shell')).to_be_visible()


def open_large(page: Page) -> None:
    """从真实媒体卡片进入下载入口，不调用产品内部方法。"""
    if not page.get_by_role('dialog').count():
        page.get_by_role('button', name='打开视频：分片验证', exact=True).first.click()
    expect(page.locator('.original-download-button').first).to_be_visible()


def install_probe(page: Page, item_id: int, fault: str = '') -> None:
    """以真实OPFS文件句柄替代系统选择器，并显式标记受控传输及磁盘故障。"""
    page.evaluate("""async ({itemID, fault, sentinel}) => {
      // 每个场景保留真实FileSystemWritableFileStream，只替代无法自动操作的系统选择器。
      window.__nativeDownloadFetch ||= window.fetch.bind(window);
      const directory = await navigator.storage.getDirectory();
      const file = await directory.getFileHandle('qiku-download-verification.bin', {create: true});
      const seed = await file.createWritable(); await seed.write(new Uint8Array(sentinel)); await seed.close();
      const probe = window.__downloadProbe = {file, fault, picker: 0, activated: false, fetchAtPicker: -1, creates: 0, writes: [], closes: 0, aborts: 0, truncates: [], requests: [], pending: false, release: null};
      window.showSaveFilePicker = function () {
        probe.picker++; probe.activated = navigator.userActivation.isActive; probe.fetchAtPicker = probe.requests.length;
        return Promise.resolve({createWritable: async function (options) {
          probe.creates++; const stream = await file.createWritable(options);
          return {
            write: async function (data) {
              probe.writes.push({position: data.position, bytes: data.data.byteLength});
              if (fault === 'write') throw new DOMException('controlled write rejection', 'NotAllowedError');
              await stream.write(data);
            },
            truncate: async function (size) {probe.truncates.push(size); await stream.truncate(size);},
            close: async function () {probe.closes++; if (fault === 'close') throw new Error('controlled commit rejection'); await stream.close();},
            abort: async function () {probe.aborts++; await stream.abort();},
          };
        }});
      };
      window.fetch = async function (input, init = {}) {
        const path = new URL(typeof input === 'string' ? input : input.url, location.href).pathname;
        if (path !== `/api/items/${itemID}/file`) return window.__nativeDownloadFetch(input, init);
        const headers = new Headers(init.headers); const range = headers.get('Range');
        probe.requests.push({method: init.method || 'GET', range, version: headers.get('X-Qiku-File-Version'), user: headers.get('X-Qiku-User-ID')});
        if (!range) return window.__nativeDownloadFetch(input, init);
        const gets = probe.requests.filter(record => record.range);
        if (fault === 'retry' && gets.length === 2) return new Response('', {status: 503});
        if (fault === 'retry-always') return new Response('', {status: 503});
        if (fault === 'hold') {
          probe.pending = true;
          return new Promise((resolve, reject) => {
            init.signal.addEventListener('abort', () => reject(init.signal.reason), {once: true});
            probe.release = () => {probe.pending = false; resolve(window.__nativeDownloadFetch(input, init));};
          });
        }
        if (fault === 'late401') {
          probe.pending = true;
          return new Promise(resolve => {probe.release = () => {probe.pending = false; resolve(new Response('', {status: 401}));};});
        }
        if (fault === 'version') return new Response('', {status: 409});
        const match = /^bytes=(\\d+)-(\\d+)$/.exec(range);
        const count = Number(match[2]) - Number(match[1]) + 1;
        const responseHeaders = {'Content-Length': String(count), 'Content-Range': `bytes ${match[1]}-${match[2]}/${%d}`, 'X-Qiku-File-Version': headers.get('X-Qiku-File-Version')};
        if (fault === 'range200') return new Response('', {status: 200, headers: responseHeaders});
        if (fault === 'wrong-range') {responseHeaders['Content-Range'] = 'bytes 0-0/1'; return new Response('', {status: 206, headers: responseHeaders});}
        if (fault === 'missing-version') {delete responseHeaders['X-Qiku-File-Version']; return new Response('', {status: 206, headers: responseHeaders});}
        if (fault === 'short') return new Response(new Uint8Array(13), {status: 206, headers: responseHeaders});
        if (fault === 'overflow') {
          let sent = 0; const body = new ReadableStream({pull(controller) {if (sent >= count + 1) {controller.close(); return;} const size = Math.min(65536, count + 1 - sent); sent += size; controller.enqueue(new Uint8Array(size));}});
          return new Response(body, {status: 206, headers: responseHeaders});
        }
        return window.__nativeDownloadFetch(input, init);
      };
    }""".replace('${%d}', str(LARGE_BYTES)), {'itemID': item_id, 'fault': fault, 'sentinel': SENTINEL})


def probe_result(page: Page, verify_bytes: bool = False) -> dict[str, Any]:
    """有界逐MiB读回真实目标，只返回数值和布尔结论。"""
    return page.evaluate("""async ({verifyBytes, size, sentinel}) => {
      const probe = window.__downloadProbe; const file = await probe.file.getFile(); let equal = file.size === size;
      if (verifyBytes && equal) {
        for (let offset = 0; offset < file.size; offset += 1024 * 1024) {
          const bytes = new Uint8Array(await file.slice(offset, offset + 1024 * 1024).arrayBuffer());
          for (let index = 0; index < bytes.length; index++) if (bytes[index] !== (offset + index) % 256) {equal = false; break;}
          if (!equal) break;
        }
      }
      const oldBytes = file.size === sentinel.length ? Array.from(new Uint8Array(await file.arrayBuffer())) : [];
      return {picker: probe.picker, activated: probe.activated, fetchAtPicker: probe.fetchAtPicker, creates: probe.creates, writes: probe.writes, closes: probe.closes, aborts: probe.aborts, truncates: probe.truncates, requests: probe.requests, size: file.size, equal, originalPreserved: oldBytes.join(',') === sentinel.join(',')};
    }""", {'verifyBytes': verify_bytes, 'size': LARGE_BYTES, 'sentinel': SENTINEL})


def download_click(page: Page) -> None:
    """实际点击共享按钮，并由可访问状态等待本轮开始。"""
    page.locator('.original-download-button').first.click()
    expect(page.get_by_role('region', name='本机文件下载')).to_be_visible()


def check_success(page: Page, evidence: list[str], retry: bool) -> None:
    """核对实际多片写盘、片序、身份绑定和重试后的精确字节。"""
    expect(page.get_by_role('region', name='本机文件下载').get_by_role('status')).to_have_text('原文件已保存到本机。', timeout=60000)
    result: dict[str, Any] = probe_result(page, True)
    gets: list[dict[str, Any]] = [record for record in result['requests'] if record['range']]
    expected_ranges: list[str] = [f'bytes={offset}-{min(offset + CHUNK_BYTES, LARGE_BYTES) - 1}' for offset in range(0, LARGE_BYTES, CHUNK_BYTES)]
    if retry:
        expected_ranges.insert(2, expected_ranges[1])
    check(evidence, [record['range'] for record in gets] == expected_ranges, '受控503仅重试当前分片且后续顺序不变' if retry else '真实大文件按8MiB顺序Range读取，末片长度精确')
    check(evidence, result['equal'] and result['size'] == LARGE_BYTES and len(result['writes']) == 9 and result['closes'] == 1 and result['aborts'] == 0 and result['truncates'] == [LARGE_BYTES], '重试后OPFS落盘全部字节一致且仅提交一次' if retry else 'OPFS真实文件逐MiB读回全部字节一致，9片写入并最终提交')
    if not retry:
        check(evidence, result['picker'] == 1 and result['activated'] and result['fetchAtPicker'] == 0, '选择器在真实点击激活内且先于HEAD请求同步调用')
        check(evidence, all(record['user'] == '1' and record['version'] for record in gets) and result['requests'][0]['method'] == 'HEAD', 'HEAD建立基线且每片附加当前账号和文件版本')
        check(evidence, all(record['position'] == index * CHUNK_BYTES and record['bytes'] <= CHUNK_BYTES for index, record in enumerate(result['writes'])), '所有分片写盘位置无重复且单次最多8MiB')


def verify_browser(browser: Browser, harness: AccountHarness, root: Path, password: str, evidence: list[str], data: dict[str, Any]) -> None:
    """将真实网络写盘、原生下载和显式受控失败分别验收。"""
    context = browser.new_context(viewport={'width': 1440, 'height': 1000}, accept_downloads=True)
    page: Page = context.new_page()
    errors: list[str] = []
    page.on('pageerror', lambda _error: errors.append('脚本异常'))
    try:
        page.goto(harness.client.base)
        login(page, harness, password)
        open_large(page)
        install_probe(page, int(data['large']['id']))
        download_click(page)
        check_success(page, evidence, False)
        install_probe(page, int(data['large']['id']), 'retry')
        download_click(page)
        check_success(page, evidence, True)

        for fault in ('range200', 'wrong-range', 'missing-version', 'version', 'overflow', 'short', 'write', 'close'):
            install_probe(page, int(data['large']['id']), fault)
            download_click(page)
            status = page.get_by_role('region', name='本机文件下载')
            expect(status.get_by_role('button', name='浏览器直接下载', exact=True)).to_be_visible(timeout=20000)
            result = probe_result(page)
            gets = [record for record in result['requests'] if record['range']]
            check(evidence, result['originalPreserved'] and result['aborts'] == 1 and result['closes'] == (1 if fault == 'close' else 0), '受控' + fault + '失败放弃临时写入并保留已有目标文件')
            if fault == 'short':
                check(evidence, len(gets) == 3 and len({record['range'] for record in gets}) == 1 and not result['writes'], '受控短片最多3次重试且没有写入不完整分片')
            elif fault == 'write':
                check(evidence, len(gets) == 1 and len(result['writes']) == 1, '受控磁盘失败不重复网络下载或写入')
            elif fault == 'close':
                expect(status.get_by_role('status')).to_contain_text('本机保存结果未确认')
                check(evidence, len(result['writes']) == 9, '受控提交失败不会显示下载完成')
            else:
                check(evidence, len(gets) == 1 and not result['writes'], '受控' + fault + '协议异常立即停止且不重试')

        install_probe(page, int(data['large']['id']), 'retry-always')
        download_click(page)
        expect(page.get_by_role('region', name='本机文件下载').get_by_role('status')).to_contain_text('尝试')
        page.get_by_role('button', name='取消下载', exact=True).click()
        expect(page.get_by_role('region', name='本机文件下载').get_by_role('status')).to_contain_text('下载已取消')
        result = probe_result(page)
        check(evidence, result['aborts'] == 1 and not result['closes'] and result['originalPreserved'] and len(result['requests']) <= 3, '重试退避中的取消及时停止请求并保留原目标')

        install_probe(page, int(data['large']['id']), 'hold')
        download_click(page)
        page.wait_for_function('() => window.__downloadProbe.pending')
        page.get_by_role('button', name='关闭对话框', exact=True).click()
        expect(page.get_by_role('region', name='本机文件下载')).to_be_visible()
        check(evidence, probe_result(page)['aborts'] == 0, '关闭内容详情后全局下载继续且可见进度和取消')
        for width in (375, 768, 1024, 1440):
            page.set_viewport_size({'width': width, 'height': 960})
            for theme in ('dark', 'light'):
                page.evaluate('(theme) => {document.documentElement.dataset.theme = theme}', theme)
                geometry = page.get_by_role('region', name='本机文件下载').evaluate('(node) => {const r = node.getBoundingClientRect(); const button = node.querySelector("button").getBoundingClientRect(); return {left:r.left,right:r.right,width:innerWidth,buttonHeight:button.height,overflow:document.documentElement.scrollWidth > innerWidth}}')
                check(evidence, geometry['left'] >= 0 and geometry['right'] <= width + 1 and geometry['buttonHeight'] >= 44 and not geometry['overflow'], f'{width}px {theme}下载状态无横向溢出且取消目标至少44px')
        page.get_by_role('button', name='取消下载', exact=True).focus()
        check(evidence, page.get_by_role('button', name='取消下载', exact=True).evaluate('(node) => node === document.activeElement'), '全局下载取消按钮可通过键盘聚焦')
        page.keyboard.press('Enter')
        expect(page.get_by_role('region', name='本机文件下载').get_by_role('status')).to_contain_text('下载已取消')

        page.get_by_role('button', name='打开小说：原生验证', exact=True).first.click()
        with page.expect_download() as downloaded:
            page.locator('.original-download-button').first.click()
        native = downloaded.value
        target: Path = root / 'native-small.txt'
        native.save_as(target)
        check(evidence, native.suggested_filename == '原生验证.txt' and target.read_bytes() == data['smallBytes'], '真实浏览器原生小文件下载保留文件名和全部字节')
        page.get_by_role('button', name='关闭对话框', exact=True).click()

        open_large(page)
        install_probe(page, int(data['large']['id']), 'late401')
        download_click(page)
        page.wait_for_function('() => window.__downloadProbe.pending')
        page.evaluate("() => window.dispatchEvent(new StorageEvent('storage', {key:'qiku-session-change',newValue:'controlled-account-event'}))")
        expect(page.get_by_label('用户名', exact=True)).to_be_visible()
        login(page, harness, password)
        page.evaluate('() => window.__downloadProbe.release()')
        page.wait_for_timeout(250)
        result = probe_result(page)
        check(evidence, page.locator('.app-shell').is_visible() and not page.locator('.original-download-status').count() and result['aborts'] == 1 and result['originalPreserved'], '账号代次切换清空下载并放弃目标，旧401不能退出新会话')
        check(evidence, not errors, '真实页面与受控下载故障均未产生未处理脚本异常')
    finally:
        context.close()


def main() -> int:
    """绑定明确构建产物和浏览器，保存实际断言与受控测试范围。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', required=True, type=Path, help='本轮构建的Go服务产物')
    parser.add_argument('--web-dir', type=Path, default=Path('web/dist'), help='本轮前端构建目录')
    parser.add_argument('--browser', type=Path, default=Path('C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'), help='现有Chromium浏览器路径，不下载新浏览器')
    parser.add_argument('--root', help='仓库.runtime/verify内全新证据目录，不覆盖已有证据')
    args = parser.parse_args()
    binary, web, executable = args.binary.resolve(), args.web_dir.resolve(), args.browser.resolve()
    if not binary.is_file() or not executable.is_file() or not (web / 'index.html').is_file():
        parser.error('服务、前端或浏览器产物不存在')
    root: Path = new_run_root(args.root, 'browser-download')
    evidence: list[str] = []
    harness: AccountHarness = AccountHarness(binary, root / 'application', evidence)
    passed: bool = False
    cleanup_failed: bool = False
    failure: str = ''
    password: str = generate_password()
    try:
        shutil.copytree(web, harness.root / 'web', dirs_exist_ok=True)
        check(evidence, frontend_identity(web) == frontend_identity(harness.root / 'web'), '隔离服务提供本轮相同前端构建资源')
        harness.start()
        request(harness.client, '/api/setup', 'POST', {'username': 'browser-download-admin', 'password': password}, 201)
        data: dict[str, Any] = fixture(harness)
        with sync_playwright() as playwright:
            browser: Browser = playwright.chromium.launch(executable_path=str(executable), headless=True)
            try:
                verify_browser(browser, harness, root, password, evidence, data)
                passed = True
            finally:
                browser.close()
    except Exception as error:
        failure = type(error).__name__ + ':' + ','.join(str(frame.lineno) for frame in traceback.extract_tb(error.__traceback__))
        print('浏览器下载验收失败：' + failure, file=sys.stderr, flush=True)
        print(sanitize(str(error))[:1000], file=sys.stderr, flush=True)
    finally:
        try:
            harness.stop()
        except BaseException:
            cleanup_failed = True
        write_json(root / 'assertions.json', evidence)
        write_json(root / 'result.json', {'passed': passed and not cleanup_failed, 'assertions': len(evidence), 'artifact': file_identity(binary), 'frontend': frontend_identity(web), 'cleanupFailed': cleanup_failed, 'failure': failure, 'targetNAS': False, 'limits': ['本机真实Edge、HTTP服务和OPFS写盘；系统保存对话框由OPFS句柄替代，不宣称系统picker交互实测', '明确标记的协议、磁盘和迟到响应故障为受控注入，其余读取走真实后端', '大MP4为确定字节协议夹具，不代表真实视频解码、NAS网络性能或跨浏览器兼容验收']})
    print(('浏览器下载验收通过：' if passed and not cleanup_failed else '浏览器下载验收未完成：') + str(len(evidence)) + '项；证据：' + str(root), flush=True)
    return 0 if passed and not cleanup_failed else 1


if __name__ == '__main__':
    from project_env import run_cli

    raise SystemExit(run_cli(main))
