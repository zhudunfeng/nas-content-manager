"""用真实隔离服务、FFmpeg媒体与已安装浏览器验收流式播放器，不访问用户实例。"""

from __future__ import annotations

import argparse
from pathlib import Path
import re
import shutil
import subprocess
import sys
from typing import Any

from playwright.sync_api import Error as PlaywrightError, Page, Response, Route, expect, sync_playwright

from project_env import ROOT, run_cli
from verify import Client, generate_password
from verify_account import AccountHarness
from verify_account_browser import frontend_identity
from verify_baseline import file_identity, new_run_root, write_json
from verify_recycle import add_library, request


def make_video(directory: Path) -> None:
    """生成有关键帧索引的FLV及同内容MP4、TS，证明真实解码而非界面占位。"""
    ffmpeg: str | None = shutil.which('ffmpeg')
    if not ffmpeg:
        raise RuntimeError('播放器验收需要已安装FFmpeg')
    directory.mkdir(parents=True)
    source: Path = directory / 'Range播放.mp4'
    subprocess.run([ffmpeg, '-hide_banner', '-loglevel', 'error', '-f', 'lavfi', '-i', 'testsrc2=size=320x180:rate=24', '-f', 'lavfi', '-i', 'sine=frequency=220:sample_rate=44100', '-t', '36', '-c:v', 'libx264', '-preset', 'ultrafast', '-g', '24', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-movflags', '+faststart', str(source)], check=True, capture_output=True, timeout=60)
    for name, options in (('关键帧索引.FLV', ['-flvflags', 'add_keyframe_index', '-f', 'flv']), ('无索引.flv', ['-f', 'flv']), ('顺序流.ts', ['-f', 'mpegts'])):
        subprocess.run([ffmpeg, '-hide_banner', '-loglevel', 'error', '-i', str(source), '-c', 'copy', *options, str(directory / name)], check=True, capture_output=True, timeout=25)


def paint(page: Page) -> None:
    """等待实际绘制完成再检测响应式布局。"""
    page.evaluate('() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))')


def open_video(page: Page, base: str, title: str, metadata: bool = True) -> None:
    """通过真实视频列表与详情打开播放器，保留应用原始会话和路由。"""
    page.goto(base + '/#video')
    page.get_by_role('button', name='打开视频：' + title, exact=True).click()
    page.get_by_role('button', name='开始播放', exact=True).or_(page.get_by_role('button', name='继续播放', exact=True)).click()
    expect(page.locator('.video-player video')).to_be_visible()
    if metadata:
        page.wait_for_function('() => document.querySelector("video")?.readyState >= 1')


def close_video(page: Page) -> None:
    """正常关闭时保留旧节点用于断言暂停与连接释放。"""
    page.evaluate('() => { window.releasedVideo = document.querySelector("video") }')
    page.get_by_role('button', name='关闭阅读器', exact=True).click()
    expect(page.locator('.reader-shell')).to_have_count(0)
    if not page.evaluate('() => window.releasedVideo.paused && !window.releasedVideo.getAttribute("src")'):
        raise AssertionError('关闭后媒体源未释放')


def seek_video(page: Page, seconds: float) -> None:
    """等待真实seek完成后再读取当前秒数，避免把设置属性当成跳转完成。"""
    page.locator('video').evaluate('(video, seconds) => { video.currentTime = seconds }', seconds)
    page.wait_for_function('(seconds) => { const video = document.querySelector("video"); return video && !video.seeking && Math.abs(video.currentTime - seconds) < 0.4 }', arg=seconds)


def late_display_request(page: Page, mode: str) -> None:
    """受控延迟展示API仅验证重连清理竞态，不代表真实画中画或全屏平台验收。"""
    page.evaluate('''(mode) => {
      const target = mode === 'pip' ? document.querySelector('video') : document.querySelector('.video-player');
      const property = mode === 'pip' ? 'pictureInPictureElement' : 'fullscreenElement';
      const request = mode === 'pip' ? 'requestPictureInPicture' : 'requestFullscreen';
      const exit = mode === 'pip' ? 'exitPictureInPicture' : 'exitFullscreen';
      const descriptor = Object.getOwnPropertyDescriptor(document, property);
      const originalExit = document[exit];
      const originalRequest = target[request];
      let element = null;
      window.displayExits = 0;
      Object.defineProperty(document, property, { configurable: true, get: () => element });
      target[request] = () => new Promise(resolve => {
        window.finishDisplay = () => { element = target; resolve({}); };
      });
      document[exit] = async () => { element = null; window.displayExits++; };
      window.restoreDisplay = () => {
        if (descriptor) Object.defineProperty(document, property, descriptor);
        else delete document[property];
        document[exit] = originalExit;
        target[request] = originalRequest;
      };
    }''', mode)
    try:
        page.get_by_role('button', name='画中画' if mode == 'pip' else '播放器全屏', exact=True).click()
        page.wait_for_function('() => typeof window.finishDisplay === "function"')
        page.get_by_role('button', name='重新连接视频', exact=True).click()
        page.wait_for_function('() => { const video = document.querySelector("video"); return video && video.readyState >= 1 && Math.abs(video.currentTime - 7) < 0.4 && !video.seeking }')
        page.evaluate('() => window.finishDisplay()')
        page.wait_for_function('() => window.displayExits === 1')
    finally:
        page.evaluate('() => { window.restoreDisplay?.(); delete window.finishDisplay; delete window.restoreDisplay }')


def main() -> int:
    """运行媒体、交互、故障与账号边界场景，完整回收本轮拥有的进程。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', type=Path, required=True, help='本轮已构建主服务，仅启动自有回环实例')
    parser.add_argument('--web-dir', type=Path, default=ROOT / 'web/dist', help='本轮前端生产构建目录')
    parser.add_argument('--browser', type=Path, default=Path('C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'), help='已安装浏览器路径，不下载浏览器')
    parser.add_argument('--root', help='仓库.runtime/verify内尚不存在的证据目录')
    args = parser.parse_args()
    root: Path = new_run_root(args.root, 'video-player')
    assertions: list[str] = []  # 仅记录真正执行通过的断言。
    errors: list[dict[str, str]] = []  # 异常只保存去除地址的有限诊断和固定阶段。
    ranges: list[int] = []  # 仅记录本轮视频响应状态，不记录凭据或私有路径。
    bindings: list[str | None] = []  # 公开账号绑定头不含会话凭据。
    stream_assets: list[int] = []  # 按需库只记录状态，证明普通 MP4 不加载额外解封装代码。
    harness = AccountHarness(args.binary.resolve(), root / 'application', assertions)
    frontend: dict[str, Any] = frontend_identity(args.web_dir.resolve())
    artifact: dict[str, Any] = file_identity(args.binary.resolve())
    passed: bool = False  # 任何失败、异常或清理问题都不能标为通过。
    failure: str | None = None  # 保存固定断言失败及阶段，避免原始网络正文。
    cleanup_failed: bool = False  # 服务回收失败必须反映在结果中。
    stage: str = 'prepare'  # 当前固定验证阶段。
    injections: dict[str, int] = {'media503': 0, 'waiting': 0, 'playing': 0, 'latePip': 0, 'lateFullscreen': 0, 'emptyBufferSeek': 0}  # 故障注入只记录真正执行的次数。
    generated: bool = False  # FFmpeg 样本必须真实生成后才声明证据。
    started: bool = False  # 服务必须实际启动后才声明本地应用证据。

    def check(condition: bool, label: str) -> None:
        """只累计已通过的中文断言。"""
        if not condition:
            raise AssertionError(label)
        assertions.append(label)
        print('  ✓ ' + label, flush=True)

    def observe(response: Response) -> None:
        """仅收集固定媒体接口的状态和公开绑定，不记录请求URL或Cookie。"""
        if '/assets/mpegts-' in response.url and response.url.endswith('.js'):
            stream_assets.append(response.status)
        if response.url.endswith('/file'):
            ranges.append(response.status)
            if response.request.resource_type in ('fetch', 'xhr'):
                bindings.append(response.request.header_value('x-qiku-user-id'))

    def browser_error(error: PlaywrightError) -> None:
        """保存有界且去除网络地址的浏览器异常，失败不可静默忽略。"""
        errors.append({'stage': stage, 'type': type(error).__name__, 'message': re.sub(r'https?://[^\s)]+', '<url>', error.message)[:800], 'stack': re.sub(r'https?://[^\s)]+', '<url>', error.stack or '')[:1500]})

    try:
        shutil.copytree(args.web_dir.resolve(), harness.root / 'web', dirs_exist_ok=True)
        directory: Path = harness.root / 'media/video'
        make_video(directory)
        generated = True
        harness.start()
        started = True
        password: str = generate_password()
        request(harness.client, '/api/setup', 'POST', {'username': 'video-verify', 'password': password}, 201)
        library_id: int = add_library(harness, '流式验证视频库', 'video', directory)
        items: dict[str, dict[str, Any]] = {item['relativePath']: item for item in request(harness.client, '/api/items?type=video')['items']}
        check(len(items) == 4 and items['关键帧索引.FLV']['mime'] == 'video/x-flv', '真实扫描识别大小写FLV并返回稳定MIME，原MP4和TS保留')
        for name, item in items.items():
            route: str = '/api/items/' + str(item['id']) + '/file'
            code, headers, body = harness.client.request(route, headers={'Range': 'bytes=32-95'})
            check(code == 206 and body == (directory / name).read_bytes()[32:96] and headers.get('Cache-Control') == 'private, no-store', name + '通过原鉴权接口返回精确Range字节且不可共享缓存')
        anonymous = Client(harness.client.base)
        check(anonymous.request('/api/items/' + str(items['关键帧索引.FLV']['id']) + '/file')[0] == 401, 'FLV沿用原媒体鉴权，匿名访问被拒绝')
        mp4_id: int = int(items['Range播放.mp4']['id'])
        request(harness.client, '/api/items/' + str(mp4_id) + '/progress', 'PUT', {'position': 3, 'total': 36, 'locator': ''})
        ts_id: int = int(items['顺序流.ts']['id'])
        request(harness.client, '/api/items/' + str(ts_id) + '/progress', 'PUT', {'position': 6, 'total': 36, 'locator': ''})
        unindexed_id: int = int(items['无索引.flv']['id'])
        request(harness.client, '/api/items/' + str(unindexed_id) + '/progress', 'PUT', {'position': 5, 'total': 36, 'locator': ''})
        stage = 'browser'
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(executable_path=str(args.browser), headless=True)
            try:
                context = browser.new_context(viewport={'width': 1440, 'height': 1000}, reduced_motion='reduce')
                context.add_cookies([{'name': cookie.name, 'value': cookie.value, 'url': harness.client.base} for cookie in harness.client.cookies])
                page: Page = context.new_page()
                page.on('pageerror', browser_error)
                page.on('response', observe)
                open_video(page, harness.client.base, 'Range播放')
                page.wait_for_function('() => Math.abs(document.querySelector("video").currentTime - 3) < 0.4 && !document.querySelector("video").seeking')
                check(page.locator('video').get_attribute('src') == '/api/items/' + str(mp4_id) + '/file', 'MP4保持直接媒体地址与metadata预载，已保存3秒真实恢复')
                check(page.locator('video').get_attribute('preload') == 'metadata' and 206 in ranges, '浏览器实际按Range读取，不先整片下载为Blob')
                check(not stream_assets, '普通MP4未请求额外MSE解封装脚本')
                page.locator('video').evaluate('(video) => { video.muted = true; return video.play() }')
                page.wait_for_function('() => document.querySelector("video").currentTime > 3.5')
                page.locator('video').evaluate('(video) => video.pause()')
                check(True, '真实H264/AAC MP4可解码、播放推进并暂停')
                page.get_by_label('播放速度', exact=True).select_option('1.5')
                check(page.locator('video').evaluate('(video) => video.playbackRate') == 1.5, '倍速选择真正应用到媒体元素')
                seek_video(page, 7)
                page.get_by_role('button', name='前进10秒', exact=True).click()
                page.wait_for_function('() => Math.abs(document.querySelector("video").currentTime - 17) < 0.4 && !document.querySelector("video").seeking')
                page.get_by_role('button', name='后退10秒', exact=True).click()
                page.wait_for_function('() => Math.abs(document.querySelector("video").currentTime - 7) < 0.4 && !document.querySelector("video").seeking')
                check(True, '前进和后退10秒执行真实媒体跳转')
                page.get_by_role('button', name='重新连接视频', exact=True).click()
                page.wait_for_function('() => {const video = document.querySelector("video"); return video && video.readyState >= 1 && !video.seeking && Math.abs(video.currentTime - 7) < 0.4 }')
                check(True, '重试恢复最近7秒位置，未回到初次3秒或写入零进度')
                late_display_request(page, 'pip')
                injections['latePip'] += 1
                check(True, '受控画中画请求在重连后才完成时，旧视频自行退出且保留7秒')
                late_display_request(page, 'fullscreen')
                injections['lateFullscreen'] += 1
                check(True, '受控全屏请求在重连后才完成时，旧展示自行退出且保留7秒')
                page.get_by_role('button', name='播放信息', exact=True).click()
                expect(page.locator('.video-player-metrics')).to_be_visible()
                check('NaN' not in page.locator('.video-player-metrics').inner_text() and 'Infinity' not in page.locator('.video-player-metrics').inner_text(), '播放信息展示有界有效指标，不泄漏NaN或Infinity')
                for width in (375, 768, 1024, 1440):
                    for theme in ('dark', 'light'):
                        page.set_viewport_size({'width': width, 'height': 900})
                        page.evaluate('(theme) => { document.documentElement.dataset.theme = theme }', theme)
                        paint(page)
                        check(page.evaluate('() => document.documentElement.scrollWidth <= innerWidth && [...document.querySelectorAll(".video-player button, .video-player select")].every(control => control.getBoundingClientRect().height >= 44)') and page.locator('video').bounding_box()['height'] > 80, f'{width}px {theme}播放器可见、无横向溢出且自定义控件至少44px')
                        if width in (375, 1440):
                            page.screenshot(path=str(root / f'player-{width}-{theme}.png'), animations='disabled')
                page.get_by_label('播放速度', exact=True).focus()
                page.keyboard.press('Tab')
                check(page.evaluate('() => !!document.activeElement.closest(".reader-shell")'), '键盘Tab仍在原生阅读器模态中')
                close_video(page)
                check(abs(request(harness.client, '/api/items/' + str(mp4_id))['item']['progress']['position'] - 7) < 0.4, '正常关闭即时释放src且最后7秒保存到真实后端')

                stage = 'flv'
                open_video(page, harness.client.base, '关键帧索引')
                page.locator('video').evaluate('(video) => { video.muted = true; return video.play() }')
                page.wait_for_function('() => document.querySelector("video").currentTime > 0.6')
                page.locator('video').evaluate('(video) => video.pause()')
                check(page.locator('video').evaluate('(video) => video.videoWidth') == 320, '真实FLV经按需MSE解封装可解码并播放推进')
                check(stream_assets == [200], '首次FLV按需获取解封装脚本，MP4路径保持轻量')
                check(bool(bindings) and all(binding == '1' for binding in bindings), 'MSE请求携带打开时账号绑定，未只依赖共享Cookie')
                seek_video(page, 12)
                close_video(page)
                open_video(page, harness.client.base, '关键帧索引')
                page.wait_for_function('() => Math.abs(document.querySelector("video").currentTime - 12) < 0.4 && !document.querySelector("video").seeking')
                check(True, '有关键帧索引FLV可跳转并通过原有队列保存、重开续播')
                page.locator('video').evaluate('''(video) => {
                  Object.defineProperty(video, 'buffered', { configurable: true, value: { length: 0 } });
                  video.dispatchEvent(new Event('seeking'));
                }''')
                injections['emptyBufferSeek'] += 1
                close_video(page)
                page.evaluate('() => new Promise(resolve => setTimeout(resolve, 200))')
                check(not errors, '受控空缓冲FLV跳转后立即关闭，延迟seek回调不再访问已销毁节点')

                stage = 'unindexed-flv'
                open_video(page, harness.client.base, '无索引')
                expect(page.locator('.video-player')).to_contain_text('关键帧索引')
                expect(page.get_by_role('button', name='前进10秒', exact=True)).to_be_disabled()
                check(not page.locator('video').evaluate('(video) => video.controls'), '无索引FLV隐藏无法承诺的原生拖动入口')
                page.get_by_role('button', name='视频静音', exact=True).click()
                page.get_by_role('button', name='开始播放视频', exact=True).click()
                page.wait_for_function('() => document.querySelector("video").currentTime > 0.6')
                close_video(page)
                check(request(harness.client, '/api/items/' + str(unindexed_id))['item']['progress']['position'] == 5, '无索引FLV真实顺播，独立播放控件可用且保留旧5秒进度')

                stage = 'ts'
                open_video(page, harness.client.base, '顺序流')
                expect(page.locator('.video-player')).to_contain_text('顺播')
                expect(page.get_by_role('button', name='前进10秒', exact=True)).to_be_disabled()
                page.locator('video').evaluate('(video) => { video.muted = true; return video.play() }')
                page.wait_for_function('() => document.querySelector("video").currentTime > 0.6')
                close_video(page)
                check(request(harness.client, '/api/items/' + str(ts_id))['item']['progress']['position'] == 6, 'TS真实顺播且明确禁用跳转，旧6秒进度不被覆盖为可恢复位置')

                stage = 'error'

                def unavailable(route: Route) -> None:
                    """仅给本页媒体读取注入503，真实后端和媒体保持不变。"""
                    injections['media503'] += 1
                    route.fulfill(status=503, body='媒体读取验证故障', content_type='text/plain')

                mp4_route: str = '**/api/items/' + str(mp4_id) + '/file'
                page.route(mp4_route, unavailable)
                open_video(page, harness.client.base, 'Range播放', False)
                expect(page.locator('.video-player-error')).to_be_visible()
                close_video(page)
                check(abs(request(harness.client, '/api/items/' + str(mp4_id))['item']['progress']['position'] - 7) < 0.4, '受控首次媒体503且早关不会把已保存位置覆盖为零')
                open_video(page, harness.client.base, 'Range播放', False)
                expect(page.locator('.video-player-error')).to_be_visible()
                page.unroute(mp4_route, unavailable)
                page.get_by_role('button', name='重新连接视频', exact=True).click()
                page.wait_for_function('() => { const video = document.querySelector("video"); return video && video.readyState >= 1 && Math.abs(video.currentTime - 7) < 0.4 && !video.seeking }')
                expect(page.locator('.video-player-error')).to_have_count(0)
                check(True, '受控503恢复后手动重试重新读取真实源并恢复旧进度')
                page.locator('video').evaluate('(video) => { video.muted = true; return video.play() }')
                page.wait_for_function('() => document.querySelector("video").currentTime > 7.5')
                page.evaluate('() => document.querySelector("video").dispatchEvent(new Event("waiting"))')
                injections['waiting'] += 1
                expect(page.locator('.video-player-status')).to_contain_text('缓冲')
                page.evaluate('() => document.querySelector("video").dispatchEvent(new Event("playing"))')
                injections['playing'] += 1
                expect(page.locator('.video-player-status')).to_contain_text('正在播放')
                page.wait_for_function('() => document.querySelector("video").currentTime > 8')
                check(True, '受控waiting和playing事件切换缓冲状态，真实播放时间继续推进')
                page.evaluate('() => { window.releasedVideo = document.querySelector("video"); window.dispatchEvent(new Event("session-changing")) }')
                check(page.evaluate('() => window.releasedVideo.paused && !window.releasedVideo.getAttribute("src")'), '账号失效通知同步停止视频并释放源')
                check(not errors, '完整浏览器流程没有未处理页面异常')
                check(frontend_identity(harness.root / 'web') == frontend, '验收前后实际前端生产资产摘要一致')
                passed = True
            except BaseException:
                if 'page' in locals() and not page.is_closed():
                    page.screenshot(path=str(root / 'player-failure.png'), animations='disabled')
                    write_json(root / 'player-state.json', page.evaluate('() => ({ status: document.querySelector(".video-player-status")?.textContent, error: document.querySelector(".video-player-error")?.textContent, readyState: document.querySelector("video")?.readyState, currentTime: document.querySelector("video")?.currentTime, duration: document.querySelector("video")?.duration })'))
                raise
            finally:
                browser.close()
    except BaseException as error:
        passed = False
        failure = type(error).__name__ + ': ' + str(error)[:800]
        print('播放器验证失败：' + stage + '，' + failure, flush=True)
    finally:
        try:
            harness.stop()
        except BaseException:
            cleanup_failed = True
            passed = False
        write_json(root / 'assertions.json', assertions)
        write_json(root / 'browser-errors.json', errors)
        write_json(root / 'result.json', {'passed': passed, 'assertions': len(assertions), 'failure': failure, 'stage': stage, 'cleanupFailed': cleanup_failed, 'unhandledErrors': len(errors), 'artifact': artifact, 'frontend': frontend, 'script': file_identity(Path(__file__)), 'realApplication': started, 'realFFmpeg': generated, 'controlledMedia503': injections['media503'] > 0, 'controlledWaitingEvent': injections['waiting'] > 0, 'injections': injections, 'targetNAS': False, 'libraryId': locals().get('library_id')})
    print(f'播放器验证{"通过" if passed else "失败"}：{len(assertions)}项；证据：{root}', flush=True)
    return 0 if passed else 1


if __name__ == '__main__':
    sys.dont_write_bytecode = True
    raise SystemExit(run_cli(main))
