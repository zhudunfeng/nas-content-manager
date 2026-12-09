"""用真实隔离应用验证UAV进度；慢速下载器为协议样例，另测固定官方yt-dlp模板。"""

from __future__ import annotations

import argparse
import http.server
import json
import os
from pathlib import Path
import shutil
import subprocess
import threading
import time
import traceback
from typing import Any

from playwright.sync_api import Page, expect, sync_playwright

from project_env import ROOT, run_cli
from verify_account_browser import frontend_identity
from verify_baseline import clean_environment, file_identity, new_run_root, write_json
import verify_uav
from verify_uav import UAVHarness
from verify_uav_browser import BrowserCheck
from ytdlp_runtime import EXE_SHA256


PROGRESS_TEMPLATE: str = 'download:UAV_PROGRESS\t%(progress.status)s\t%(progress.downloaded_bytes|0)s\t%(progress.total_bytes|0)s\t%(progress.fragment_index|0)s\t%(progress.fragment_count|0)s'  # 固定模板不含标题、网址、文件名或请求头。
SLOW_COPY: str = r'''
        body, err := io.ReadAll(source)
        if err != nil { os.Exit(5) }
        // 分块写入真实视频，门闩由验证器控制，只影响本次隔离工具。
        for step := 1; step <= 8; step++ {
            begin, end := len(body)*(step-1)/8, len(body)*step/8
            if _, err := target.Write(body[begin:end]); err != nil { os.Exit(5) }
            if target.Sync() != nil { os.Exit(5) }
            total, fragments, completed := len(body), 0, 0
            if id == "1003" || input.Protocol == "m3u8_native" { total = 0 }
            if input.Protocol == "m3u8_native" { fragments, completed = 8, step }
            line := fmt.Sprintf("UAV_PROGRESS\tdownloading\t%d\t%d\t%d\t%d\n",end,total,completed,fragments)
            _, _ = os.Stdout.WriteString(line)
            if step == 2 {
                // 合法进度累计超过64KiB，不能被当作普通工具响应挤满缓冲。
                for repeat := 0; repeat < 2500; repeat++ { _, _ = os.Stdout.WriteString(line) }
                deadline := time.Now().Add(150*time.Second)
                for {
                    if _, err := os.Stat(filepath.Join(directory,"progress-release-"+id)); err == nil { break }
                    if time.Now().After(deadline) { os.Exit(6) }
                    time.Sleep(50*time.Millisecond)
                }
            }
            time.Sleep(120*time.Millisecond)
        }
        total := len(body)
        if id == "1003" || input.Protocol == "m3u8_native" { total = 0 }
        fragments := 0
        if input.Protocol == "m3u8_native" { fragments = 8 }
        _, _ = fmt.Fprintf(os.Stdout,"UAV_PROGRESS\tfinished\t%d\t%d\t%d\t%d\n",len(body),total,fragments,fragments)
'''  # 样例实际字节与固定协议共同变化，不产生虚假业务产物。


class ProgressHarness(UAVHarness):
    """复用既有真实服务，只替换隔离下载工具的分块行为。"""

    def __init__(self, args: argparse.Namespace, root: Path) -> None:
        """在父类编译前注入固定进度样例，之后立即恢复原脚本常量。"""
        original: str = verify_uav.FIXTURE_GO  # 原验收工具不受本次替换影响。
        fixture: str = original.replace('"encoding/json"', '"encoding/json"\n    "fmt"')
        fixture = fixture.replace('if id == "1009" { time.Sleep(45*time.Second) }', 'if id == "1009" { /* 由进度门闩等待取消。 */ }')
        fixture = fixture.replace('if _, err := io.Copy(target,source); err != nil { os.Exit(5) }', SLOW_COPY)
        fixture = fixture.replace('if os.WriteFile(flag,[]byte("controlled failure"),0600) != nil { os.Exit(5) }', 'if os.WriteFile(flag,[]byte("controlled failure"),0600) != nil { os.Exit(5) }; _, _ = os.Stdout.WriteString("UAV_PROGRESS\\tdownloading\\t4096\\t8192\\t1\\t2\\n"); time.Sleep(250*time.Millisecond)')
        verify_uav.FIXTURE_GO = fixture
        try:
            super().__init__(args, root)
        finally:
            verify_uav.FIXTURE_GO = original

    def release(self, video_id: str) -> None:
        """只释放本次自有样例编号，不操作用户任务或来源。"""
        (self.fixture_dir / ('progress-release-' + video_id)).write_text('release', encoding='utf-8')

    def progress(self, task_id: str, attempt: int = 1) -> dict[str, Any]:
        """等待真实详情返回部分传输计数，拒绝用受理状态代替进度。"""
        return self.wait_collection(task_id, lambda task: task.get('uavProgress', {}).get('stage') == 'downloading' and task['uavProgress']['downloadedBytes'] > 0 and task['uavProgress']['attempt'] == attempt)


class MediaHandler(http.server.BaseHTTPRequestHandler):
    """为真实固定下载器提供有限直链和内联HLS片段。"""

    def do_GET(self) -> None:
        """响应仅有三个固定路径的本地媒体，不记录请求原文。"""
        known: bool = self.path != '/unknown.mp4'
        source: Path = self.server.media_root / ('fixture.ts' if self.path == '/segment.ts' else 'fixture.mp4')
        if self.path not in ('/known.mp4', '/unknown.mp4', '/segment.ts'):
            self.send_error(404)
            return
        body: bytes = source.read_bytes()
        self.send_response(200)
        if known:
            self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: Any) -> None:
        """禁用HTTP默认输出，避免持久化临时网址。"""
        return


def official_template(args: argparse.Namespace, root: Path, media_root: Path) -> dict[str, Any]:
    """用固定官方exe实际确认通道、tab、未知总量和HLS分片模板。"""
    assert file_identity(args.ytdlp_official)['sha256'] == EXE_SHA256, '下载器必须匹配项目固定官方材料'
    server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), MediaHandler)
    server.media_root = media_root
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    results: dict[str, Any] = {}
    environment: dict[str, str] = {key: value for key, value in os.environ.items() if 'proxy' not in key.lower()}
    try:
        for mode in ('known', 'unknown', 'hls'):
            directory: Path = root / ('official-' + mode)
            directory.mkdir()
            base: str = f'http://127.0.0.1:{server.server_port}'
            info: dict[str, Any] = {'id': 'fixture', 'title': 'media', 'ext': 'mp4', 'url': base + '/' + mode + '.mp4', 'protocol': 'http', 'extractor_key': 'UAV', 'is_live': False}
            if mode == 'hls':
                info.update({'url': base + '/inline.m3u8', 'protocol': 'm3u8_native', 'hls_media_playlist_data': '#EXTM3U\n#EXT-X-TARGETDURATION:2\n#EXTINF:2,\n' + base + '/segment.ts\n#EXTINF:2,\n' + base + '/segment.ts\n#EXT-X-ENDLIST\n'})
            command: list[str] = [str(args.ytdlp_official), '--ignore-config', '--no-plugin-dirs', '--no-js-runtimes', '--no-remote-components', '--no-cache-dir', '--no-warnings', '--no-progress', '--progress', '--newline', '--no-colors', '--progress-delta', '0', '--progress-template', PROGRESS_TEMPLATE, '--load-info-json', '-', '--output', 'media.download', '--fixup', 'never', '--ffmpeg-location', str(directory / '.no-network-ffmpeg'), '--no-continue', '--no-overwrites', '--downloader', 'native', '--concurrent-fragments', '1']
            completed = subprocess.run(command, input=json.dumps(info).encode(), capture_output=True, cwd=directory, env=environment, timeout=45)
            assert completed.returncode == 0, '固定下载器本地传输失败'
            rows: list[list[str]] = [line.split('\t') for line in completed.stdout.decode('utf-8').splitlines() if line.startswith('UAV_PROGRESS\t')]
            assert len(rows) >= 2 and all(len(row) == 6 and all(value.isdecimal() for value in row[2:]) for row in rows)
            assert rows[-1][1] == 'finished' and not b'UAV_PROGRESS\t' in completed.stderr
            if mode == 'known':
                assert any(int(row[3]) > int(row[2]) > 0 for row in rows)
            if mode == 'unknown':
                assert any(row[1] == 'downloading' and row[3] == '0' and int(row[2]) > 0 for row in rows)
            if mode == 'hls':
                assert any(int(row[5]) == 2 and int(row[4]) > 0 for row in rows)
            results[mode] = {'progressRows': len(rows), 'stdout': True, 'numericColumns': True, 'finished': True}
        return results
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


class ProgressCheck(BrowserCheck):
    """核验真实进度详情与明确隔离的呈现边界。"""

    def __init__(self, page: Page, output: Path, harness: ProgressHarness) -> None:
        """绑定自有服务与证据目录。"""
        super().__init__(page, output)
        self.harness: ProgressHarness = harness  # 独占本次隔离应用和worker。

    def open_task(self, title: str) -> None:
        """通过正式任务列表进入详情，不注入组件内部状态。"""
        self.page.get_by_role('navigation', name='收集分区').get_by_role('button', name='任务', exact=True).click()
        self.page.locator('.collection-task-row').filter(has_text=title).first.click()
        expect(self.page.get_by_role('dialog', name='收集任务详情')).to_be_visible()
        expect(self.page.get_by_label('视频下载进度', exact=True)).to_be_visible(timeout=15000)

    def layouts(self) -> None:
        """检查四种宽度和两套主题的原生进度与详情边界。"""
        for width in (375, 768, 1024, 1440):
            for theme in ('light', 'dark'):
                self.page.set_viewport_size({'width': width, 'height': 1000})
                self.page.evaluate('(theme) => document.documentElement.setAttribute("data-theme", theme)', theme)
                # 等待字体与两帧响应式布局完成，避免读取缩放前的旧尺寸。
                self.page.evaluate('''async () => { await document.fonts.ready; await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))); }''')
                metrics: dict[str, bool] = self.page.evaluate('''() => { const dialog = document.querySelector('dialog[open]'); return {page:document.documentElement.scrollWidth <= innerWidth,dialog:dialog.scrollWidth <= dialog.clientWidth+1,bar:!!dialog.querySelector('progress[aria-label]')}; }''')
                self.check(all(metrics.values()), f'{width}px {theme} 详情与进度无横向溢出且进度条有名称：{metrics}')
                self.page.screenshot(path=str(self.output / f'progress-{width}-{theme}.png'), full_page=True)


def main() -> int:
    """运行隔离应用、浏览器及固定下载器，保存准确验证边界。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', type=Path, required=True, help='本次构建的主服务')
    parser.add_argument('--worker-binary', type=Path, required=True, help='本次构建的获取执行端')
    parser.add_argument('--ffmpeg', type=Path, required=True, help='实际生成封装解码样例的FFmpeg')
    parser.add_argument('--ytdlp-official', type=Path, required=True, help='项目固定官方yt-dlp.exe')
    parser.add_argument('--web-dir', type=Path, default=ROOT / 'web/dist', help='本次生产前端构建')
    parser.add_argument('--browser', type=Path, default=Path('C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'), help='隔离无头浏览器路径')
    parser.add_argument('--root', help='尚不存在的.runtime/verify子目录')
    parser.set_defaults(rclone=None, ytdlp=None, web_url='')
    args = parser.parse_args()
    for name in ('binary', 'worker_binary', 'ffmpeg', 'ytdlp_official', 'web_dir', 'browser'):
        setattr(args, name, getattr(args, name).resolve(strict=True))
    root: Path = new_run_root(args.root, 'uav-progress')
    environment: dict[str, str] = clean_environment()
    os.environ.clear()
    os.environ.update(environment)
    artifacts: dict[str, Any] = {name: file_identity(getattr(args, name)) for name in ('binary', 'worker_binary', 'ytdlp_official')}
    artifacts.update({'frontend': frontend_identity(args.web_dir), 'script': file_identity(Path(__file__))})
    shutil.copytree(args.web_dir, root / 'web')
    service: Path = root / 'service'
    service.mkdir()
    harness: ProgressHarness = ProgressHarness(args, service)
    harness.env['NAS_WEB_DIR'] = str(root / 'web')
    passed: bool = False
    cleanup_failed: bool = False
    stage: str = '初始化'
    failure: str | None = None
    locations: list[dict[str, Any]] = []
    check: ProgressCheck | None = None
    official: dict[str, Any] = {}
    errors: list[str] = []
    try:
        stage = '固定下载器模板'
        official = official_template(args, root, harness.fixture_dir)
        source: dict[str, Any] = harness.initialize()
        stage = '真实中间进度'
        known, _ = harness.create(source, '1001')
        unknown, _ = harness.create(source, '1003')
        first: dict[str, Any] = harness.progress(known['id'])
        second: dict[str, Any] = harness.progress(unknown['id'])
        harness.client.check(0 < first['uavProgress']['downloadedBytes'] < first['uavProgress']['totalBytes'] and first['bytes'] == 0, '详情实时传输字节独立于最终产物大小')
        harness.client.check(second['uavProgress']['downloadedBytes'] > 0 and second['uavProgress']['totalBytes'] == second['uavProgress']['totalFragments'] == 0, '未知总量真实传递已下载量且无虚构分母')
        harness.client.check(first['id'] != second['id'] and first['uavProgress']['totalBytes'] != second['uavProgress']['totalBytes'], '两条并发任务具有独立进度快照')
        saved: Path = harness.worker_root / 'private-state' / (known['id'] + '.json')
        deadline: float = time.monotonic() + 8
        while time.monotonic() < deadline:
            if saved.exists() and json.loads(saved.read_text(encoding='utf-8'))['operation'].get('uavProgress', {}).get('downloadedBytes', 0) > 0:
                break
            time.sleep(.1)
        harness.client.check(json.loads(saved.read_text(encoding='utf-8'))['operation']['uavProgress']['downloadedBytes'] > 0, '下载中的进度按节流写入执行端持久操作')
        stage = '浏览器真实详情'
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(executable_path=str(args.browser), headless=True)
            try:
                context = browser.new_context(viewport={'width': 1440, 'height': 1000}, reduced_motion='reduce')
                context.add_cookies([{'name': cookie.name, 'value': cookie.value, 'url': harness.base} for cookie in harness.client.cookies])
                page: Page = context.new_page()
                page.on('pageerror', lambda error: errors.append(type(error).__name__))
                page.goto(harness.base + '/#collection')
                expect(page.get_by_role('button', name='视频搜索下载', exact=True)).to_be_enabled(timeout=30000)
                check = ProgressCheck(page, root, harness)
                check.open_task(known['title'])
                expect(page.locator('progress[aria-label="视频字节下载进度"]')).to_be_visible(timeout=15000)
                check.check(page.locator('progress[aria-label="视频字节下载进度"]').get_attribute('value') is not None, '已知总量详情显示原生确定进度')
                check.layouts()
                page.get_by_role('button', name='关闭详情', exact=True).click()
                check.open_task(known['title'])
                expect(page.locator('progress[aria-label="视频字节下载进度"]')).to_be_visible(timeout=15000)
                check.check(page.locator('progress[aria-label="视频字节下载进度"]').get_attribute('value') is not None, '关闭重开从正式详情恢复真实进度')
                page.reload()
                expect(page.get_by_role('button', name='视频搜索下载', exact=True)).to_be_enabled(timeout=30000)
                check.open_task(unknown['title'])
                expect(page.locator('progress[aria-label="视频下载进行中，总量未知"]')).to_be_visible(timeout=15000)
                check.check(page.locator('progress[aria-label="视频下载进行中，总量未知"]').get_attribute('value') is None, '未知总量显示不确定进度且没有百分比值')
                page.screenshot(path=str(root / 'progress-unknown.png'), full_page=True)
                harness.release('1003')
                harness.release('1001')
                imported: dict[str, Any] = harness.wait_collection(known['id'], lambda task: task['importState'] in ('imported', 'failed'))
                imported_unknown: dict[str, Any] = harness.wait_collection(unknown['id'], lambda task: task['importState'] in ('imported', 'failed'))
                harness.verify_video(imported)
                harness.verify_video(imported_unknown)
                check.check(imported['uavProgress']['stage'] == 'ready' and imported['importState'] == 'imported', '大量正常进度未挤满输出上限且真实完成封装校验发布入库')
                page.get_by_role('button', name='关闭详情', exact=True).click()
                stage = '真实分片进度'
                hls, _ = harness.create(source, 'huangguo-42-ep-1', 'huangguo')
                observed_hls: dict[str, Any] = harness.progress(hls['id'])
                harness.client.check(observed_hls['uavProgress']['totalBytes'] == 0 and 0 < observed_hls['uavProgress']['completedFragments'] < observed_hls['uavProgress']['totalFragments'], 'HLS中间进度使用确切分片数量')
                page.reload()
                expect(page.get_by_role('button', name='视频搜索下载', exact=True)).to_be_enabled(timeout=30000)
                check.open_task(hls['title'])
                expect(page.locator('progress[aria-label="视频分片下载进度"]')).to_be_visible(timeout=15000)
                check.check('个分片' in page.get_by_label('视频下载进度', exact=True).inner_text() and page.locator('progress[aria-label="视频分片下载进度"]').get_attribute('max') == '100', 'HLS详情按分片总量展示进度')
                page.screenshot(path=str(root / 'progress-hls.png'), full_page=True)
                harness.release('huangguo-42-ep-1')
                harness.verify_video(harness.wait_collection(hls['id'], lambda task: task['importState'] in ('imported', 'failed')))
                page.get_by_role('button', name='关闭详情', exact=True).click()
                stage = '取消与离线'
                canceled, _ = harness.create(source, '1009')
                canceled = harness.progress(canceled['id'])
                page.reload()
                expect(page.get_by_role('button', name='视频搜索下载', exact=True)).to_be_enabled(timeout=30000)
                check.open_task(canceled['title'])
                harness.stop_worker()
                expect(page.locator('progress[aria-label="视频字节下载进度"]')).to_have_count(0, timeout=15000)
                check.check(True, 'worker断连时基础详情保留且不再呈现旧进度为实时')
                harness.start_worker()
                recovered: dict[str, Any] = harness.wait_collection(canceled['id'], lambda task: task['state'] == 'reconciliation_required')
                harness.client.check(recovered['uavProgress']['downloadedBytes'] > 0, '执行端重启保留历史进度并优先要求恢复对账')
                harness.client.check(harness.download_count('1009') == 1, '恢复对账任务不自动重下或放宽原有恢复门禁')
                fresh, _ = harness.create(source, '1011')
                fresh = harness.progress(fresh['id'])
                harness.client.json('/api/collection/tasks/' + fresh['id'] + '/actions', 'POST', {'action': 'cancel', 'revision': fresh['revision']})
                canceled = harness.wait_collection(fresh['id'], lambda task: task['state'] == 'canceled')
                harness.client.check(canceled['importState'] != 'imported' and not canceled['itemIds'], '取消运行中的获取任务不发布或关联半成品')
                check.check(not errors, '浏览器无未处理异常')
                passed = True
            finally:
                if check is not None and not passed:
                    page.screenshot(path=str(root / 'failure.png'), full_page=True)
                browser.close()
        stage = '线路回退与重试'
        fallback, _ = harness.create(source, '1104', 'supjav')
        fallback = harness.progress(fallback['id'], 2)
        harness.client.check(fallback['uavProgress']['attempt'] == 2 and fallback['uavProgress']['totalFragments'] == 0 and fallback['uavProgress']['totalBytes'] != 8192, '候选回退增加尝试并清除旧线路字节分母与分片')
        harness.release('1104')
        harness.verify_video(harness.wait_collection(fallback['id'], lambda task: task['importState'] in ('imported', 'failed')))
        (harness.fixture_dir / 'fail-download').write_text('fail', encoding='utf-8')
        retry, _ = harness.create(source, '1008')
        retry = harness.wait_collection(retry['id'], lambda task: task['state'] == 'failed')
        (harness.fixture_dir / 'fail-download').unlink()
        harness.client.json('/api/collection/tasks/' + retry['id'] + '/actions', 'POST', {'action': 'retry', 'revision': retry['revision']})
        retry = harness.progress(retry['id'])
        harness.client.check(retry['uavProgress']['attempt'] == 1 and retry['bytes'] == 0, '显式重试重建本次进度且保留独立成品字节')
        harness.release('1008')
        harness.verify_video(harness.wait_collection(retry['id'], lambda task: task['importState'] in ('imported', 'failed')))
        passed = True
    except Exception as error:
        passed = False
        failure = type(error).__name__
        locations = [{'file': Path(frame.filename).name, 'line': frame.lineno} for frame in traceback.extract_tb(error.__traceback__) if Path(frame.filename).name == Path(__file__).name]
        print('UAV进度验证失败：' + stage + ' / ' + failure, flush=True)
    finally:
        try:
            harness.close()
        except BaseException:
            cleanup_failed = True
            passed = False
        result: dict[str, Any] = {'passed': passed, 'cleanupFailed': cleanup_failed, 'stage': stage, 'failure': failure, 'failureLocation': locations,
                                  'browserAssertions': len(check.assertions) if check else 0, 'checks': check.assertions if check else [], 'protocolAssertions': harness.client.passed,
                                  'officialYtdlp': official, 'artifacts': artifacts, 'realApplication': True, 'realWorker': True, 'realFFmpeg': True,
                                  'upstreamProtocolFixture': True, 'realSiteSearch': False, 'realSiteDownload': False, 'targetNAS': False}
        write_json(root / 'result.json', result)
        print(f'UAV进度验收：passed={passed}，接口断言={harness.client.passed}，浏览器断言={len(check.assertions) if check else 0}，证据={root.relative_to(ROOT)}', flush=True)
    return 0 if passed and not cleanup_failed else 1


if __name__ == '__main__':
    raise SystemExit(run_cli(main))
