"""以隔离真实服务和本地漫画图片检查阅读分组、页码布局与进度，不访问外部站点。"""

from __future__ import annotations

import sys

if __name__ == '__main__':
    sys.dont_write_bytecode = True

import argparse
from pathlib import Path
import re
import secrets
import shutil
import time
from typing import Any

from playwright.sync_api import Locator, Page, Response, expect, sync_playwright

from project_env import ROOT, run_cli
from verify import make_png
from verify_account import AccountHarness
from verify_account_browser import frontend_identity
from verify_baseline import file_identity, new_run_root, write_json


def main() -> int:
    """启动只读构建副本和自有媒体夹具，记录实际断言后回收全部自有进程。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', required=True, type=Path, help='已构建主服务路径，仅启动独立回环实例')
    parser.add_argument('--web-dir', type=Path, default=ROOT / 'web/dist', help='本次代码的前端生产构建目录')
    parser.add_argument('--browser', type=Path, default=Path('C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'), help='本机已安装 Chromium 兼容浏览器，不自动下载')
    parser.add_argument('--root', help='仓库 .runtime/verify 内尚不存在的证据目录')
    args = parser.parse_args()
    binary: Path = args.binary.resolve()
    web: Path = args.web_dir.resolve()
    root: Path = new_run_root(args.root, 'comic-reader')
    assertions: list[str] = []  # 仅保留实际通过的中文断言。
    screenshots: list[str] = []  # 无登录凭据的阅读页截图。
    errors: list[str] = []  # 浏览器未处理异常，仅用于判定，不持久化原始异常。
    image_http_failures: dict[str, int] = {}  # 仅统计页图失败状态码，不保存 URL 或凭据。
    harness = AccountHarness(binary, root / 'application', assertions)
    artifact: dict[str, Any] = file_identity(binary)
    frontend: dict[str, Any] = frontend_identity(web)
    script: dict[str, Any] = file_identity(Path(__file__).resolve())
    shutil.copyfile(Path(__file__), root / 'verify_comic_reader.py')
    stage: str = 'prepare'  # 失败时记录已到达的固定阶段。
    passed: bool = False
    cleanup_failed: bool = False  # 自有服务回收失败不得被记作验证通过。
    failure: str | None = None

    def check(value: bool, description: str) -> None:
        """遇到失败立即停止，不能把尚未执行的场景标为通过。"""
        if not value:
            raise AssertionError(description)
        assertions.append(description)
        print('  ✓ ' + description, flush=True)

    def paint(page: Page) -> None:
        """等待两帧布局完成，避免截图和几何测量读取旧视口。"""
        page.evaluate('() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))')

    def open_reader(page: Page, navigate: bool = True) -> None:
        """通过真实内容列表和详情进入既有阅读器。"""
        if navigate:
            page.goto(harness.client.base + '/#comic')
        page.get_by_role('button', name='打开漫画：阅读分组验证', exact=True).first.click()
        page.get_by_role('button', name='开始阅读', exact=True).or_(page.get_by_role('button', name='继续阅读', exact=True)).click()
        page.wait_for_function('''() => {
          const progress = document.querySelector('.reader-footer > span')?.textContent?.match(/^\\s*(\\d+)\\s*\\//);
          if (!progress) return false;
          const image = document.querySelector(`.comic-pages figure[data-index="${Number(progress[1]) - 1}"] img`);
          return image && image.complete && image.naturalWidth > 0;
        }''')

    def comic_tools_toggle(page: Page) -> Locator:
        """定位窄屏漫画工具的原生折叠按钮，不依赖图标或CSS选择器。"""
        return page.get_by_role('button', name=re.compile('^(展开|收起).*工具'))

    def open_comic_tools(page: Page) -> None:
        """窄屏时先展开原操作，桌面仍直接使用阅读控件。"""
        toggle: Locator = comic_tools_toggle(page)
        if toggle.is_visible() and toggle.get_attribute('aria-expanded') == 'false':
            toggle.click()
            expect(toggle).to_have_attribute('aria-expanded', 'true')
            paint(page)

    def mode(page: Page, value: str) -> None:
        """从真实工具栏切换阅读模式。"""
        open_comic_tools(page)
        page.get_by_label('阅读模式').select_option(value)
        paint(page)

    def group(page: Page, start: int, count: int, description: str) -> None:
        """断言分组内完整连续页序，页码仍使用全书索引。"""
        expect(page.locator('.comic-pages figure')).to_have_count(count)
        actual: list[int] = page.locator('.comic-pages figure').evaluate_all('(figures) => figures.map(figure => Number(figure.dataset.index))')
        check(actual == list(range(start, start + count)), description)

    def jump(page: Page, index: int) -> None:
        """选择全书页码并等待当前页稳定。"""
        open_comic_tools(page)
        page.get_by_label('页码').select_option(str(index))
        expect(page.locator('.reader-footer > span')).to_have_text(f'{index + 1} / 605 页')
        paint(page)

    def set_size(page: Page, value: str) -> None:
        """通过带标签的数字输入提交分组设置。"""
        field = page.get_by_label('每组页数', exact=True)
        field.fill(value)
        field.press('Tab')
        paint(page)

    def set_concurrency(page: Page, value: int) -> None:
        """通过带标签的阅读器控件即时设置图片并发。"""
        field: Locator = page.get_by_label(re.compile('图片并发'))
        field.select_option(str(value))
        expect(field).to_have_value(str(value))

    def install_image_request_probe(page: Page) -> None:
        """延迟隔离夹具的页图地址赋值，以验证真实队列并发上限。"""
        page.evaluate('''() => {
          const descriptor = Object.getOwnPropertyDescriptor(HTMLImageElement.prototype, 'src');
          if (!descriptor || !descriptor.get || !descriptor.set) throw new Error('missing image src descriptor');
          const stats = {active: 0, peak: 0, started: 0, startedPages: []};
          Object.defineProperty(HTMLImageElement.prototype, 'src', {
            configurable: true,
            enumerable: descriptor.enumerable,
            get() { return descriptor.get.call(this); },
            set(value) {
              if (!String(value).includes('/pages/')) {
                descriptor.set.call(this, value);
                return;
              }
              const image = this;
              stats.active++;
              stats.started++;
              stats.startedPages.push(image.alt);
              stats.peak = Math.max(stats.peak, stats.active);
              let settled = false;
              const finish = () => {
                if (settled) return;
                settled = true;
                stats.active--;
              };
              image.addEventListener('load', finish, {once: true, capture: true});
              image.addEventListener('error', finish, {once: true, capture: true});
              window.setTimeout(() => descriptor.set.call(image, value), 350);
            }
          });
          window.__comicImageRequestProbe = stats;
          window.__restoreComicImageRequestProbe = () => Object.defineProperty(HTMLImageElement.prototype, 'src', descriptor);
        }''')

    def record_image_response(response: Response) -> None:
        """统计真实页图错误状态，避免把未加载图片当作成功阅读证据。"""
        if '/pages/' in response.url and response.status >= 400:
            status: str = str(response.status)
            image_http_failures[status] = image_http_failures.get(status, 0) + 1

    try:
        shutil.copytree(web, harness.root / 'web', dirs_exist_ok=True)
        check(frontend_identity(harness.root / 'web') == frontend, '实际服务前端与输入构建资产摘要一致')
        comic: Path = harness.root / 'media/comic/阅读分组验证'
        comic.mkdir(parents=True)
        samples: list[bytes] = []  # 三种真实图片比例，检查页码不能落到双页槽的空白。
        for number, size in enumerate(((120, 180), (180, 80), (80, 240))):
            sample = root / f'sample-{number}.png'
            make_png(sample, number, *size)
            samples.append(sample.read_bytes())
        for index in range(605):
            (comic / f'{index + 1:04d}.png').write_bytes(samples[index % len(samples)])
        harness.start()
        harness.client.json('/api/setup', 'POST', {'username': 'comic-reader', 'password': 'Aa1!' + secrets.token_hex(18)})
        library = harness.client.json('/api/libraries', 'POST', {'name': '阅读验证漫画库', 'type': 'comic', 'path': str(comic.parent)})['library']
        harness.client.json(f'/api/libraries/{library["id"]}/scan', 'POST', {})
        deadline: float = time.monotonic() + 90
        while any(job['status'] in ('queued', 'running') for job in harness.client.json('/api/jobs')['jobs']):
            if time.monotonic() > deadline:
                raise TimeoutError('隔离漫画扫描超时')
            time.sleep(0.2)
        item = harness.client.json('/api/items?type=comic')['items'][0]
        item_id: int = item['id']
        check(len(harness.client.json(f'/api/items/{item_id}/comic')['pages']) == 605, '真实扫描及鉴权漫画接口提供605页')
        stage = 'browser'
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(executable_path=str(args.browser), headless=True)
            try:
                context = browser.new_context(viewport={'width': 1440, 'height': 1000}, reduced_motion='reduce')
                context.add_cookies([{'name': cookie.name, 'value': cookie.value, 'url': harness.client.base} for cookie in harness.client.cookies])
                page = context.new_page()
                page.on('pageerror', lambda error: errors.append(type(error).__name__))
                page.on('response', record_image_response)
                page.goto(harness.client.base + '/#comic')
                install_image_request_probe(page)
                open_reader(page, False)
                expect(page.get_by_label(re.compile('图片并发'))).to_have_value('1')
                check(True, '漫画图片并发在无设备配置时默认为1张')
                expect(page.get_by_label('阅读模式')).to_have_value('continuous')
                group(page, 0, 300, '没有跨章续读模式时默认连续阅读并展示首组300页')
                page.wait_for_function('() => window.__comicImageRequestProbe.active === 0', timeout=10000)
                page.wait_for_timeout(50)
                default_peak: int = page.evaluate('() => window.__comicImageRequestProbe.peak')
                check(default_peak == 1, f'默认并发为1时连续阅读不会同时启动多张页图，探针峰值为{default_peak}')
                jump(page, 50)
                page.wait_for_function('() => window.__comicImageRequestProbe.active === 1')
                page.wait_for_timeout(100)
                check(page.evaluate('() => window.__comicImageRequestProbe.peak') == 1, '默认单并发跳转未启动多个页图请求')
                set_concurrency(page, 3)
                page.wait_for_function('() => window.__comicImageRequestProbe.active === 3', timeout=3000)
                check(page.evaluate('() => window.__comicImageRequestProbe.peak') == 3, '动态提高并发后队列立即填充到3张')
                priority_start: int = page.evaluate('() => window.__comicImageRequestProbe.startedPages.length')
                jump(page, 100)
                page.wait_for_function('(start) => window.__comicImageRequestProbe.startedPages.length > start', arg=priority_start, timeout=3000)
                next_started_page: str = page.evaluate('(start) => window.__comicImageRequestProbe.startedPages[start]', priority_start)
                check(next_started_page == '第 101 页：0101.png', f'并发槽释放后先启动显式当前页，再读取近屏预读页，实际首项为{next_started_page}')
                started_pages: list[str] = page.evaluate('() => window.__comicImageRequestProbe.startedPages')
                check(len(started_pages) == len(set(started_pages)), '并发变更和连续跳页不会为同一实际页图节点重复排队')
                set_concurrency(page, 1)
                started_at_lowering: int = page.evaluate('() => window.__comicImageRequestProbe.started')
                page.wait_for_timeout(50)
                check(page.evaluate('() => window.__comicImageRequestProbe.started') == started_at_lowering, '并发降到1时等待已开始请求完成且不新增请求')
                page.wait_for_function('() => window.__comicImageRequestProbe.active === 1', timeout=3000)
                check(True, '已开始请求自然完成后队列恢复单并发调度')
                page.wait_for_function('() => window.__comicImageRequestProbe.active === 0', timeout=10000)
                page.evaluate('() => window.__restoreComicImageRequestProbe()')
                mode(page, 'single')
                check(page.locator('.comic-pages figure').count() == 1, '显式选择单页模式后只展示当前页')
                jump(page, 0)
                page.locator('.reader-header h2').click()
                page.keyboard.press('ArrowRight')
                expect(page.locator('.reader-footer > span')).to_have_text('2 / 605 页')
                page.keyboard.press('ArrowLeft')
                expect(page.locator('.reader-footer > span')).to_have_text('1 / 605 页')
                page.keyboard.press('ArrowLeft')
                expect(page.locator('.reader-footer > span')).to_have_text('1 / 605 页')
                check(True, '显式单页模式下键盘前后翻页和首边界保持有效')
                mode(page, 'continuous')
                expect(page.get_by_label('每组页数', exact=True)).to_have_value('300')
                group(page, 0, 300, '连续阅读未配置时默认完整展示第1至300页')
                check(page.get_by_role('button', name='上一组', exact=True).is_disabled(), '首组禁用上一组')
                distant: Locator = page.locator('.comic-pages img').nth(299)
                check(distant.get_attribute('loading') == 'lazy' and distant.get_attribute('src') is None, '远离视口的漫画图片保持懒加载且不提前发起请求')
                jump(page, 50)
                page.locator('.reader-body').hover()
                page.mouse.wheel(0, 4500)
                page.wait_for_function('() => Number(document.querySelector(".reader-footer > span").textContent.split(" / ")[0]) > 51')
                check(True, '显式跳页后真实鼠标滚动仍会更新当前阅读页')
                jump(page, 299)
                page.get_by_role('button', name='下一组', exact=True).click()
                group(page, 300, 300, '从组末点击下一组仍进入第301至600页')
                jump(page, 450)
                page.get_by_role('button', name='上一组', exact=True).click()
                group(page, 0, 300, '在组中间点击上一组仍按组边界回到第1组')
                jump(page, 604)
                group(page, 600, 5, '跨组跳至末页只挂载最后5页且全书页码不变')
                check(page.get_by_role('button', name='下一组', exact=True).is_disabled(), '末组禁用下一组')
                jump(page, 600)
                page.locator('.reader-body').hover()
                tail: Locator = page.locator('.reader-footer > span')
                # 懒加载图片解码后会撑高组尾；等一次滚动落地，按需再次真实滚动到新的组尾。
                for attempt in range(3):
                    page.mouse.wheel(0, 50000)
                    try:
                        expect(tail).to_have_text('605 / 605 页', timeout=1800)
                        break
                    except AssertionError:
                        if attempt == 2:
                            raise
                check(True, '真实滚动到组尾也可记录未进入顶部观察带的横图短页')
                set_size(page, '250')
                set_concurrency(page, 2)
                group(page, 500, 105, '修改每组250页后保留第605页并重算末组')
                expect(page.locator('.reader-footer > span')).to_have_text('605 / 605 页')
                key: str = page.evaluate('() => Object.keys(localStorage).find(key => key.includes("comic") && localStorage.getItem(key) === "250")')
                check(bool(key), '合法分组设置已保存到设备偏好')
                concurrency_key: str = 'reader-comic-image-concurrency'
                check(page.evaluate('(key) => localStorage.getItem(key)', concurrency_key) == '2', '漫画图片并发设置已保存到设备偏好')
                for invalid in ('0', '-1', '1001', '2.5', ''):
                    set_size(page, invalid)
                    check(page.get_by_label('每组页数', exact=True).get_attribute('aria-invalid') == 'true', f'非法分组输入 {invalid or "空值"} 显示字段错误')
                    check(page.evaluate('(key) => localStorage.getItem(key)', key) == '250', '非法输入不会覆盖最后合法配置')
                    group(page, 500, 105, '非法输入不会改变已生效分组')
                set_size(page, '1')
                group(page, 604, 1, '每组1页的下边界生效并保留当前页')
                set_size(page, '1000')
                group(page, 0, 605, '每组1000页的上边界可展示不足一组的全书')
                set_size(page, '250')
                page.get_by_role('button', name='关闭阅读器', exact=True).click()
                expect(page.locator('.reader-shell')).to_have_count(0)
                check(harness.client.json(f'/api/items/{item_id}')['item']['progress']['position'] == 604, '关闭阅读器后真实服务保留零起始604页进度')
                open_reader(page)
                mode(page, 'continuous')
                expect(page.get_by_label('每组页数', exact=True)).to_have_value('250')
                expect(page.get_by_label(re.compile('图片并发'))).to_have_value('2')
                group(page, 500, 105, '重新打开按持久配置恢复第605页所在组')
                expect(page.locator('.reader-footer > span')).to_have_text('605 / 605 页')
                page.reload()
                open_reader(page)
                mode(page, 'continuous')
                expect(page.get_by_label('每组页数', exact=True)).to_have_value('250')
                expect(page.get_by_label(re.compile('图片并发'))).to_have_value('2')
                check(True, '刷新页面后仍恢复设备级漫画页数与图片并发设置')
                set_concurrency(page, 1)
                stage = 'layout'
                page.set_viewport_size({'width': 375, 'height': 812})
                toggle: Locator = comic_tools_toggle(page)
                expect(toggle).to_have_attribute('aria-expanded', 'false')
                expect(page.get_by_label('阅读模式')).to_be_hidden()
                expect(page.get_by_role('button', name='关闭阅读器', exact=True)).to_be_visible()
                footer: Locator = page.locator('.reader-footer')
                expect(footer.get_by_role('button').first).to_be_visible()
                toggle.focus()
                toggle.press('Enter')
                expect(toggle).to_have_attribute('aria-expanded', 'true')
                expect(page.get_by_label('阅读模式')).to_have_value('continuous')
                jump(page, 51)
                expanded_height: int = page.locator('.reader-body').evaluate('(body) => body.clientHeight')
                toggle.press('Space')
                expect(toggle).to_have_attribute('aria-expanded', 'false')
                expect(toggle).to_be_focused()
                expect(page.get_by_label('阅读模式')).to_be_hidden()
                paint(page)
                collapsed_height: int = page.locator('.reader-body').evaluate('(body) => body.clientHeight')
                expect(page.locator('.reader-footer > span')).to_have_text('52 / 605 页')
                check(collapsed_height > expanded_height, f'375px手机宽度可用键盘收起阅读工具，正文净增{collapsed_height - expanded_height}px且保留当前页和翻组入口')
                page.screenshot(path=str(root / 'reader-375-tools-collapsed.png'), animations='disabled')
                screenshots.append('reader-375-tools-collapsed.png')
                info_button: Locator = page.get_by_role('button', name='查看文件信息', exact=True)
                info_button.press('Space')
                expect(info_button).to_have_attribute('aria-pressed', 'true')
                info_button.press('Space')
                expect(info_button).to_have_attribute('aria-pressed', 'false')
                expect(page.locator('.reader-footer > span')).to_have_text('52 / 605 页')
                page.get_by_role('button', name='关闭阅读器', exact=True).click()
                expect(page.locator('.reader-shell')).to_have_count(0)
                check(harness.client.json(f'/api/items/{item_id}')['item']['progress']['position'] == 51, '收起工具栏后使用标题栏键盘操作，仍实际保存原有阅读页')
                open_reader(page)
                page.set_viewport_size({'width': 768, 'height': 1000})
                expect(toggle).to_be_hidden()
                expect(page.get_by_label('阅读模式')).to_be_visible()
                check(True, '768px恢复桌面常显阅读控件，不继承手机折叠状态')
                for width in (375, 768, 1024, 1440):
                    page.set_viewport_size({'width': width, 'height': 1000})
                    for theme in ('light', 'dark'):
                        page.evaluate('(theme) => document.documentElement.dataset.theme = theme', theme)
                        for reading_mode in ('single', 'double', 'continuous'):
                            mode(page, reading_mode)
                            jump(page, 0)
                            if reading_mode == 'continuous':
                                set_size(page, '300')
                            page.wait_for_function('() => [...document.querySelectorAll(".comic-pages img")].slice(0,2).every(image => image.complete && image.naturalWidth > 0)')
                            paint(page)
                            geometry = page.evaluate('''() => {
                              const shell = document.querySelector('.reader-shell');
                              const pages = [...document.querySelectorAll('.comic-pages figure')].slice(0, 2);
                              return {overflow: shell.scrollWidth > innerWidth + 1, badges: pages.map(figure => {
                                const image = figure.querySelector('img').getBoundingClientRect();
                                const badge = figure.querySelector('figcaption, .comic-page-number').getBoundingClientRect();
                                return {inside: badge.right <= image.right + 1 && badge.bottom <= image.bottom + 1 && badge.left >= image.left - 1 && badge.top >= image.top - 1, rightGap: image.right-badge.right, bottomGap: image.bottom-badge.bottom};
                              })};
                            }''')
                            check(not geometry['overflow'] and all(badge['inside'] and 0 <= badge['rightGap'] <= 16 and 0 <= badge['bottomGap'] <= 16 for badge in geometry['badges']), f'{width}px {theme} {reading_mode} 页码位于对应图片右下角且无横向溢出')
                        mode(page, 'double')
                        page.get_by_label('方向').select_option('rtl')
                        paint(page)
                        check(page.locator('.comic-pages img').evaluate_all('(images) => images[0].getBoundingClientRect().left > images[1].getBoundingClientRect().left'), f'{width}px {theme} 双页从右到左保持原页序方向')
                        page.get_by_label('方向').select_option('ltr')
                        mode(page, 'continuous')
                        jump(page, 1)
                        page.wait_for_function('() => {const image = [...document.querySelectorAll(".comic-pages figure")].find(figure => figure.dataset.index === "1")?.querySelector("img"); return image && image.complete && image.naturalWidth > 0}')
                        paint(page)
                        shot: str = f'reader-{width}-{theme}.png'
                        page.screenshot(path=str(root / shot))
                        screenshots.append(shot)
                page.set_viewport_size({'width': 844, 'height': 390})
                expect(comic_tools_toggle(page)).to_be_visible()
                paint(page)
                jump(page, 0)
                check(page.locator('.reader-body').bounding_box()['height'] > 80, '横屏小高度仍保留可阅读内容区域')
                page.get_by_label('每组页数', exact=True).focus()
                page.keyboard.press('ArrowRight')
                expect(page.locator('.reader-footer > span')).to_have_text('1 / 605 页')
                check(True, '编辑数字输入时方向键不会触发漫画翻组')
                page.get_by_role('button', name='关闭阅读器', exact=True).click()
                page.evaluate('(key) => localStorage.setItem(key, "invalid")', key)
                page.evaluate('(key) => localStorage.setItem(key, "99")', concurrency_key)
                open_reader(page)
                mode(page, 'continuous')
                expect(page.get_by_label('每组页数', exact=True)).to_have_value('300')
                expect(page.get_by_label(re.compile('图片并发'))).to_have_value('1')
                group(page, 0, 300, '损坏的阅读配置恢复默认分组与默认单并发')
                page.evaluate('''(key) => {
                  const original = Storage.prototype.setItem;
                  window.restoreComicStorage = () => { Storage.prototype.setItem = original; };
                  Storage.prototype.setItem = function(name, value) { if(name === key) throw new DOMException('fixture', 'QuotaExceededError'); return original.call(this, name, value); };
                }''', key)
                set_size(page, '200')
                group(page, 0, 200, '设备存储写入失败时设置仍可用于当前阅读')
                page.evaluate('() => window.restoreComicStorage()')
                page.keyboard.press('Escape')
                expect(page.locator('.reader-shell')).to_have_count(0)
                check(page.evaluate('() => document.activeElement !== document.body && !document.activeElement.closest(".reader-shell")'), '关闭阅读器后恢复页面焦点')
                page.evaluate('''() => {
                  const original = Storage.prototype.getItem;
                  window.restoreComicStorageRead = () => { Storage.prototype.getItem = original; };
                  Storage.prototype.getItem = function(name) { if(name.startsWith('reader-')) throw new DOMException('fixture', 'SecurityError'); return original.call(this, name); };
                }''')
                open_reader(page, False)
                mode(page, 'continuous')
                expect(page.get_by_label('每组页数', exact=True)).to_have_value('300')
                expect(page.get_by_label(re.compile('图片并发'))).to_have_value('1')
                group(page, 0, 300, '阅读偏好存储读取被拒绝时仍可使用默认分组与默认单并发')
                page.evaluate('() => window.restoreComicStorageRead()')
                check(not image_http_failures, '正常切组跳页全流程无页图HTTP错误或503并发拒绝')
                page.set_viewport_size({'width': 844, 'height': 390})
                unavailable: Path = comic / '0605.png'  # 只让本次隔离夹具的最后一页暂时缺失。
                unavailable.unlink()
                try:
                    jump(page, 604)
                    expect(page.locator('.reader-error')).to_contain_text('部分页面无法读取')
                    check(page.locator('.reader-body').bounding_box()['height'] > 80, '真实末页缺失错误态在横屏小高度仍保留可读区域和重试入口')
                    check(page.get_by_role('button', name='重试', exact=True).is_visible(), '真实页图错误显示中文提示和重试入口')
                    page.screenshot(path=str(root / 'reader-landscape-error.png'))
                    screenshots.append('reader-landscape-error.png')
                finally:
                    unavailable.write_bytes(samples[604 % len(samples)])
                page.get_by_role('button', name='重试', exact=True).click()
                page.wait_for_function('() => {const image = [...document.querySelectorAll(".comic-pages figure")].find(figure => figure.dataset.index === "604")?.querySelector("img"); return image && image.complete && image.naturalWidth > 0}')
                expect(page.locator('.reader-error')).to_have_count(0)
                expect(page.locator('.reader-footer > span')).to_have_text('605 / 605 页')
                check(True, '真实缺页恢复后重试重新读取图片并保留当前全书页码')
                page.keyboard.press('Escape')
                expect(page.locator('.reader-shell')).to_have_count(0)
                check(set(image_http_failures) == {'422'}, '仅隔离夹具主动缺页触发预期422且未发生503')
                check(not errors, '全流程无浏览器未处理异常且Escape可关闭阅读器')
                check(frontend_identity(harness.root / 'web') == frontend, '验证前后隔离前端构建资产摘要一致')
                passed = True
            except BaseException:
                if 'page' in locals() and not page.is_closed():
                    page.screenshot(path=str(root / 'reader-failure.png'))
                    write_json(root / 'reader-failure-state.json', page.evaluate('''() => ({
                      footer: document.querySelector('.reader-footer')?.textContent,
                      groupSize: document.querySelector('#comic-group-size')?.value,
                      groupMode: document.querySelector('.reader-toolbar select')?.selectedOptions[0]?.textContent,
                      scrollTop: document.querySelector('.reader-body')?.scrollTop,
                      bodyHeight: document.querySelector('.reader-body')?.clientHeight,
                      imageFailures: [...document.querySelectorAll('.comic-pages img')].filter(image => image.complete && !image.naturalWidth).length,
                      figures: [...document.querySelectorAll('.comic-pages figure')].slice(0,3).map(figure => ({index: figure.dataset.index, box: figure.getBoundingClientRect().toJSON()}))
                    })'''))
                raise
            finally:
                browser.close()
    except BaseException as error:
        failure = type(error).__name__ + ': ' + str(error)[:800]
        print('阅读器验证失败：' + failure, flush=True)
    finally:
        try:
            harness.stop()
        except BaseException:
            cleanup_failed = True
            passed = False
        write_json(root / 'assertions.json', assertions)
        write_json(root / 'result.json', {'passed': passed, 'assertions': len(assertions), 'stage': stage, 'failure': failure, 'cleanupFailed': cleanup_failed, 'artifact': artifact, 'frontend': frontend, 'script': script, 'screenshots': screenshots, 'imageHttpFailures': image_http_failures, 'unhandledErrors': len(errors), 'realApplication': True, 'pages': 605, 'networkFixture': False, 'targetNAS': False})
    print(f'漫画阅读器验证{"通过" if passed else "失败"}：{len(assertions)}项；证据：{root}', flush=True)
    return 0 if passed else 1


if __name__ == '__main__':
    raise SystemExit(run_cli(main))
