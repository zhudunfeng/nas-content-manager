"""通过真实浏览器验证漫集列表、章节选择、原阅读进度与响应式布局。"""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import re
import shutil
import time
import traceback
from typing import Any

from playwright.sync_api import Browser, Locator, Page, Route, expect, sync_playwright

from verify import generate_password
from verify_account_browser import frontend_identity
from verify_baseline import clean_environment, file_identity, new_run_root, source_identity, write_json
from verify_comic_series import ComicSeriesHarness, clean_generated_sources, parser_arguments
from verify_jmcomic_browser import BrowserCheck
from verify_recycle import request


def login(page: Page, harness: ComicSeriesHarness, username: str | None = None, password: str | None = None) -> None:
    """通过正式登录表单取得当前隔离账号Cookie。"""
    page.goto(harness.base + '/#comic')
    page.get_by_label('用户名', exact=True).fill(username or harness.credentials['username'])
    page.get_by_label('密码', exact=True).fill(password or harness.credentials['password'])
    page.get_by_role('button', name='进入内容空间', exact=True).click()
    expect(page.locator('.app-shell')).to_be_visible()


def ready_image(page: Page) -> None:
    """确认原漫画图片节点实际解码，而不是只等待占位DOM。"""
    page.wait_for_function('''() => [...document.querySelectorAll('.comic-pages img')].some(image => image.complete && image.naturalWidth > 0)''', timeout=15000)


def open_fixture_series(page: Page) -> None:
    """按本账号标签找到唯一作品，避免同名作品选错卡片。"""
    page.goto(page.url.split('#')[0] + '#comic')
    search = page.get_by_label('搜索内容、文件名或标签')
    search.fill('漫集保留标签')
    expect(page.locator('.comic-series-card')).to_have_count(1)
    page.locator('.comic-series-card .cover-button').click()
    expect(page.get_by_role('region', name='漫集章节', exact=True)).to_be_visible()
    expect(page.locator('.comic-chapter-list > li')).to_have_count(3)


def verify_cover(page: Page, harness: ComicSeriesHarness, data: dict[str, Any]) -> None:
    """验证首章封面解码、跨搜索稳定和受控图片失败回退。"""
    panel: Locator = page.get_by_role('region', name='漫集章节', exact=True)
    cover: Locator = panel.locator('.comic-series-detail-cover > img')
    cover_url: str = f'/api/items/{data["firstId"]}/cover'
    expect(cover).to_have_attribute('src', cover_url)
    expect(cover).not_to_have_js_property('naturalWidth', 0)
    status, _, image = harness.client.request(cover_url)
    harness.check(status == 200 and image.startswith(b'\xff\xd8\xff'), '首章原封面接口返回真实JPEG缩略图')
    search: Locator = panel.get_by_label('搜索章节', exact=True)
    search.fill('中间章节独特词')
    panel.get_by_role('button', name='搜索', exact=True).click()
    expect(panel.locator('.comic-chapter-list > li')).to_have_count(1)
    expect(panel.locator('.comic-chapter-list > li')).to_contain_text('中间章节独特词')
    expect(cover).to_have_attribute('src', cover_url)
    harness.check(True, '详情首章封面实际解码，搜索仅匹配第二章时仍保留首章封面')

    panel.get_by_role('button', name='返回漫画列表', exact=True).click()
    card: Locator = page.locator('.comic-series-card .cover-button')
    expect(card.locator('img')).not_to_have_js_property('naturalWidth', 0)

    def fail_cover(route: Route) -> None:
        """仅中止下一次首章封面请求。"""
        route.abort()

    page.route('**' + cover_url, fail_cover, times=1)
    card.click()
    expect(panel.locator('.comic-series-detail-cover-fallback')).to_be_visible()
    expect(panel.get_by_role('button', name='继续阅读', exact=True)).to_be_enabled()
    expect(panel.locator('.comic-chapter-list > li')).to_have_count(3)
    harness.check(True, '受控首章封面请求失败时显示占位图，章节目录和继续阅读仍可用')

    first_chapter: dict[str, Any] = harness.detail(data['seriesId'])['chapters'][0]
    versions: dict[str, Any] = request(harness.client, f'/api/comic-series/{data["seriesId"]}/chapters/{first_chapter["chapterId"]}/versions')
    alternate_id: int = next(item['id'] for item in versions['items'] if item['id'] != data['firstId'])
    progress: dict[str, Any] = {'position': 1, 'total': 3, 'locator': ''}
    request(harness.client, f'/api/items/{alternate_id}/progress', 'PUT', progress)
    panel.get_by_role('button', name='刷新漫画章节', exact=True).click()
    expect(cover).to_have_attribute('src', f'/api/items/{alternate_id}/cover')
    expect(cover).not_to_have_js_property('naturalWidth', 0)
    harness.check(True, '当前账号改读首章另一版本后刷新详情，封面从占位图恢复并切换至最新代表版本')

    request(harness.client, f'/api/items/{data["firstId"]}/progress', 'PUT', progress)
    panel.get_by_role('button', name='刷新漫画章节', exact=True).click()
    expect(cover).to_have_attribute('src', cover_url)
    expect(cover).not_to_have_js_property('naturalWidth', 0)


def paint(page: Page) -> None:
    """等待两帧布局完成再检查新的视口和主题。"""
    page.evaluate('() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))')


def verify_reading(page: Page, harness: ComicSeriesHarness, data: dict[str, Any]) -> None:
    """验证原页码恢复、选章交接、旧章保存、版本列表与全部读完重读。"""
    panel = page.get_by_role('region', name='漫集章节', exact=True)
    panel.get_by_role('button', name='2 个版本', exact=True).first.click()
    expect(panel.locator('.comic-versions li')).to_have_count(2)
    harness.check(True, '浏览器章节面板展示两个真实原Item版本')
    panel.get_by_role('button', name='继续阅读', exact=True).click()
    ready_image(page)
    expect(page.locator('.reader-footer > span')).to_have_text('2 / 3 页')
    controls = page.get_by_label('漫集章节控制', exact=True)
    footer: Locator = page.locator('.reader-footer')
    expect(page.get_by_label('阅读模式')).to_have_value('continuous')
    harness.check(True, '无跨章续读上下文的漫集章节默认连续阅读')
    expect(controls.get_by_role('button', name='上一章', exact=True)).to_be_disabled()
    harness.check(True, '浏览器继续阅读恢复原章节第二页且首章上一章禁用')
    page.get_by_label('阅读模式').select_option('single')
    paint(page)
    with page.expect_response('**/api/items/' + str(data['firstId']) + '/progress'):
        page.locator('.reader-body').focus()
        page.keyboard.down('ArrowRight')
        page.keyboard.down('ArrowRight')
        page.keyboard.up('ArrowRight')
    expect(footer.locator('span')).to_have_text('3 / 3 页')
    expect(controls).to_contain_text('起始章节')
    expect(footer.get_by_role('button', name='下一章', exact=True)).to_be_enabled()
    harness.check(True, '单页到达章尾保留末页，按住方向键重复事件不会跨章')
    progress_pattern: str = '**/api/items/' + str(data['firstId']) + '/progress'
    second_id: int = data['secondId']
    request(harness.client, f'/api/items/{second_id}/progress', 'PUT', {'position': 1, 'total': 3, 'locator': ''})

    def reject_progress(route: Route) -> None:
        """明确注入一次旧章保存失败，验证不丢弃未保存进度。"""
        route.fulfill(status=503, content_type='application/json', body='{"error":"受控进度保存失败"}')

    page.route(progress_pattern, reject_progress, times=1)
    footer.get_by_role('button', name='下一章', exact=True).click()
    expect(page.get_by_text('当前章节进度未保存，请重试切章。', exact=False)).to_be_visible()
    expect(controls).to_contain_text('起始章节')
    expect(footer.locator('span')).to_have_text('3 / 3 页')
    expect(footer.get_by_role('button', name='下一章', exact=True)).to_be_enabled()
    harness.check(True, '受控503进度保存失败保留原章节与页码，可以用底部按钮重试跨章')
    footer.get_by_role('button', name='下一章', exact=True).click()
    expect(controls).to_contain_text('中间章节独特词')
    ready_image(page)
    expect(footer.locator('span')).to_have_text('1 / 3 页')
    harness.check(True, '章尾继续翻页进入下一章首页，即使该章已有第二页阅读进度')
    page.locator('.reader-body').focus()
    page.keyboard.press('ArrowLeft')
    expect(controls).to_contain_text('起始章节')
    ready_image(page)
    expect(footer.locator('span')).to_have_text('3 / 3 页')
    harness.check(True, '章首页继续向后翻页进入上一章末页')
    controls.get_by_role('button', name='下一章', exact=True).click()
    expect(controls).to_contain_text('中间章节独特词')
    saved: dict[str, Any] = request(harness.client, '/api/items/' + str(data['firstId']))['item']
    harness.check(saved['progress']['position'] == 2, '浏览器切章前真实API保存旧章零基末页，不重置成新章页码')
    controls.get_by_role('button', name='上一章', exact=True).click()
    expect(controls).to_contain_text('起始章节')
    expect(page.locator('.reader-footer > span')).to_have_text('3 / 3 页')
    controls.get_by_role('button', name='章节目录', exact=True).click()
    selector = page.get_by_role('region', name='阅读器章节目录', exact=True)
    expect(selector.locator('.comic-series-detail-cover')).to_have_count(0)
    selector.get_by_role('button', name='阅读章节：结束章节', exact=True).click()
    expect(controls).to_contain_text('结束章节')
    expect(controls.get_by_role('button', name='下一章', exact=True)).to_be_disabled()
    harness.check(True, '浏览器上一章恢复原页码，目录选末章后下一章禁用且不自动跳章')
    page.get_by_role('button', name='关闭阅读器', exact=True).click()
    expect(page.locator('.reader-shell')).to_have_count(0)
    expect(panel).to_be_visible()
    harness.check(True, '关闭阅读器回到原漫集章节面板')
    detail: dict[str, Any] = harness.detail(int(data['seriesId']))
    for chapter in detail['chapters']:
        versions: dict[str, Any] = request(harness.client, f'/api/comic-series/{data["seriesId"]}/chapters/{chapter["chapterId"]}/versions')
        for item in versions['items']:
            request(harness.client, '/api/items/' + str(item['id']) + '/progress', 'PUT', {'position': 2, 'total': 3, 'locator': ''})
    panel.get_by_role('button', name='刷新漫画章节', exact=True).click()
    panel.get_by_role('button', name='重新阅读', exact=True).click()
    ready_image(page)
    expect(page.locator('.reader-footer > span')).to_have_text('1 / 3 页')
    harness.check(request(harness.client, '/api/items/' + str(data['thirdId']))['item']['progress']['position'] == 2, '全部已读重新阅读只从第一章零页打开，不清空其他章节进度')
    page.get_by_role('button', name='关闭阅读器', exact=True).click()
    expect(page.locator('.reader-shell')).to_have_count(0)


def verify_boundary_modes(page: Page, harness: ComicSeriesHarness) -> None:
    """通过原控件验证双页、阅读方向和连续分组在双向跨章时正确交接。"""
    panel: Locator = page.get_by_role('region', name='漫集章节', exact=True)
    panel.get_by_role('button', name='阅读章节：中间章节独特词', exact=True).click()
    controls: Locator = page.get_by_label('漫集章节控制', exact=True)
    footer: Locator = page.locator('.reader-footer')
    body: Locator = page.locator('.reader-body')
    mode: Locator = page.get_by_label('阅读模式')
    direction: Locator = page.get_by_label('方向')
    expect(controls).to_contain_text('中间章节独特词')
    ready_image(page)
    mode.select_option('double')
    direction.select_option('rtl')
    page.get_by_label('页码').select_option('0')
    body.focus()
    page.keyboard.press('ArrowLeft')
    expect(footer.locator('span')).to_have_text('3 / 3 页')
    expect(controls).to_contain_text('中间章节独特词')
    page.keyboard.press('ArrowLeft')
    expect(controls).to_contain_text('结束章节')
    ready_image(page)
    expect(footer.locator('span')).to_have_text('1 / 3 页')
    expect(mode).to_have_value('double')
    expect(direction).to_have_value('rtl')
    expect(body.locator('figure')).to_have_count(2)
    body.focus()
    page.keyboard.press('ArrowRight')
    expect(controls).to_contain_text('中间章节独特词')
    expect(footer.locator('span')).to_have_text('3 / 3 页')
    expect(body.locator('figure')).to_have_count(1)
    harness.check(True, 'RTL双页左右键在边界双向跨章并保持方向，奇数章的最后一页仍可读')

    mode.select_option('continuous')
    paint(page)
    group_size: Locator = page.get_by_label('每组页数', exact=True)
    group_size.fill('2')
    group_size.press('Tab')
    expect(group_size).to_have_value('2')
    footer.get_by_role('button', name='上一组', exact=True).click()
    expect(body.locator('figure')).to_have_count(2)
    footer.get_by_role('button', name='下一组', exact=True).click()
    expect(footer.locator('span')).to_have_text('3 / 3 页')
    expect(controls).to_contain_text('中间章节独特词')
    ready_image(page)
    body.hover()
    page.mouse.wheel(0, 10000)
    paint(page)
    expect(controls).to_contain_text('中间章节独特词')
    footer.get_by_role('button', name='下一章', exact=True).click()
    expect(controls).to_contain_text('结束章节')
    ready_image(page)
    expect(mode).to_have_value('continuous')
    expect(group_size).to_have_value('2')
    expect(body.locator('figure')).to_have_count(2)
    expect(footer.locator('span')).to_have_text('1 / 3 页')
    footer.get_by_role('button', name='下一组', exact=True).click()
    expect(footer.locator('span')).to_have_text('3 / 3 页')
    expect(footer.get_by_role('button', name='下一章', exact=True)).to_have_count(0)
    expect(footer.get_by_role('button', name='下一组', exact=True)).to_be_disabled()
    footer.get_by_role('button', name='上一组', exact=True).click()
    footer.get_by_role('button', name='上一章', exact=True).click()
    expect(controls).to_contain_text('中间章节独特词')
    expect(footer.locator('span')).to_have_text('3 / 3 页')
    expect(body.locator('figure')).to_have_attribute('data-index', '2')
    harness.check(True, '连续模式先在章内翻组，滚动不会跳章，跨章保留分组并正确停在作品首尾边界')
    page.get_by_role('button', name='关闭阅读器', exact=True).click()
    expect(page.locator('.reader-shell')).to_have_count(0)


def verify_even_spread(page: Page, harness: ComicSeriesHarness, data: dict[str, Any]) -> None:
    """验证两页并排已经是章尾时，跨章保存末页，回退时仍呈现完整末组。"""
    sparse: dict[str, Any] = harness.by_task(data['sparseTask'])
    first_id: int = sparse['chapters'][0]['preferredItemId']
    page.goto(harness.base + '/#comic')
    page.get_by_label('搜索内容、文件名或标签').fill('长篇第10章')
    card: Locator = page.get_by_role('button', name=re.compile(r'^打开漫集：.*，共 2 章$'))
    expect(card).to_have_count(1)
    card.click()
    panel: Locator = page.get_by_role('region', name='漫集章节', exact=True)
    panel.get_by_role('button', name='阅读章节：长篇第2章', exact=True).click()
    controls: Locator = page.get_by_label('漫集章节控制', exact=True)
    footer: Locator = page.locator('.reader-footer')
    expect(controls).to_contain_text('长篇第2章')
    ready_image(page)
    page.get_by_label('阅读模式').select_option('double')
    expect(page.locator('.comic-pages figure')).to_have_count(2)
    footer.get_by_role('button', name='下一章', exact=True).click()
    expect(controls).to_contain_text('长篇第10章')
    progress: dict[str, Any] = request(harness.client, f'/api/items/{first_id}')['item']['progress']
    harness.check(progress['position'] == 1 and progress['total'] == 2, '双页末组跨章保存最后一张真实页图的位置，与稀疏目录原序一致')
    footer.get_by_role('button', name='上一章', exact=True).click()
    expect(controls).to_contain_text('长篇第2章')
    expect(page.locator('.comic-pages figure')).to_have_count(2)
    expect(footer.locator('span')).to_have_text('2 / 2 页')
    page.wait_for_function('''() => [...document.querySelectorAll('.comic-pages figure img')].length === 2 && [...document.querySelectorAll('.comic-pages figure img')].every(image => image.complete && image.naturalWidth > 0)''')
    page.get_by_role('button', name='关闭阅读器', exact=True).click()
    expect(page.locator('.reader-shell')).to_have_count(0)
    progress = request(harness.client, f'/api/items/{first_id}')['item']['progress']
    harness.check(progress['position'] == 1, '双页回退呈现末组两张图片，关闭后保留真实末页进度')


def verify_errors(page: Page, harness: ComicSeriesHarness, data: dict[str, Any]) -> None:
    """区分真实空搜索与受控503展示，并确认恢复后仍读取真实章节。"""
    panel = page.get_by_role('region', name='漫集章节', exact=True)
    cover_url: str = harness.detail(data['seriesId'])['series']['coverUrl']
    panel.get_by_label('搜索章节', exact=True).fill('完全不存在的章节词')
    panel.get_by_role('button', name='搜索', exact=True).click()
    expect(panel.get_by_text('没有找到匹配的章节，请调整搜索条件。', exact=True)).to_be_visible()
    expect(panel.locator('.comic-series-detail-cover > img')).to_have_attribute('src', cover_url)
    harness.check(True, '真实章节空搜索保留首章封面和作品面板，并提供调整条件提示')
    panel.get_by_label('搜索章节', exact=True).fill('')
    panel.get_by_role('button', name='搜索', exact=True).click()
    expect(panel.locator('.comic-chapter-list > li')).to_have_count(3)
    pattern: str = '**/api/comic-series/' + str(data['seriesId']) + '?*'

    def fail_once(route: Route) -> None:
        """仅让一次已知漫集读取返回受控503，不伪称真实故障。"""
        route.fulfill(status=503, content_type='application/json', body='{"error":"受控章节读取失败"}')

    page.route(pattern, fail_once, times=1)
    panel.get_by_role('button', name='刷新漫画章节', exact=True).click()
    expect(panel.get_by_role('alert')).to_contain_text('受控章节读取失败')
    panel.get_by_role('button', name='重试', exact=True).click()
    expect(panel.locator('.comic-chapter-list > li')).to_have_count(3)
    harness.check(True, '受控503章节读取错误明确显示且手动重试回到真实接口')


def verify_layout(page: Page, harness: ComicSeriesHarness, root: Path) -> None:
    """检查四种宽度和两种主题的真实目录及阅读器布局。"""
    panel = page.get_by_role('region', name='漫集章节', exact=True)
    for width in (375, 768, 1024, 1440):
        for theme in ('dark', 'light'):
            page.set_viewport_size({'width': width, 'height': 960})
            if page.locator('html').get_attribute('data-theme') != theme:
                page.get_by_role('button', name='切换到浅色主题' if theme == 'light' else '切换到深色主题').click()
            paint(page)
            expect(panel).to_have_attribute('aria-busy', 'false')
            metrics: dict[str, Any] = page.evaluate('''() => ({document: document.documentElement.scrollWidth <= innerWidth,
              panel: [...document.querySelectorAll('.comic-series-panel')].every(element => element.scrollWidth <= element.clientWidth + 1),
              buttons: [...document.querySelectorAll('.comic-chapter-actions button')].every(element => element.getBoundingClientRect().height >= 43)})''')
            harness.check(all(metrics.values()), f'浏览器{width}px {theme}漫集目录无横向溢出并保留44px章操作')
            page.screenshot(path=str(root / f'comic-panel-{width}-{theme}.png'), full_page=True, animations='disabled')
            panel.get_by_role('button', name=re.compile('^(开始阅读|继续阅读|重新阅读)$')).click()
            ready_image(page)
            toggle: Locator = page.get_by_role('button', name=re.compile('^(展开|收起).*工具'))
            controls: Locator = page.get_by_label('漫集章节控制', exact=True)
            if width == 375:
                expect(toggle).to_have_attribute('aria-expanded', 'false')
                expect(controls).to_be_hidden()
                page.screenshot(path=str(root / f'comic-reader-{width}-{theme}-collapsed.png'), animations='disabled')
                toggle.click()
                expect(toggle).to_have_attribute('aria-expanded', 'true')
            else:
                expect(toggle).to_be_hidden()
            expect(controls).to_be_visible()
            paint(page)
            layout: dict[str, Any] = page.evaluate('''() => ({reader: document.querySelector('.reader-shell').scrollWidth <= innerWidth + 1,
              controls: document.querySelector('[aria-label="漫集章节控制"]').scrollWidth <= document.querySelector('[aria-label="漫集章节控制"]').clientWidth + 1,
              image: [...document.querySelectorAll('.comic-pages img')].some(element => element.complete && element.naturalWidth > 0)})''')
            harness.check(all(layout.values()), f'浏览器{width}px {theme}原阅读器真实图片与选章控件可用')
            page.screenshot(path=str(root / f'comic-reader-{width}-{theme}.png'), animations='disabled')
            page.get_by_role('button', name='关闭阅读器', exact=True).click()
            expect(page.locator('.reader-shell')).to_have_count(0)


def verify_viewer(browser: Browser, harness: ComicSeriesHarness, data: dict[str, Any]) -> None:
    """用独立浏览器上下文验证viewer允许访问漫集且进度独立。"""
    password: str = generate_password()
    request(harness.client, '/api/users', 'POST', {'username': 'comic-browser-viewer', 'password': password, 'role': 'viewer', 'libraryIds': [data['libraryId']]}, 201)
    context = browser.new_context(viewport={'width': 375, 'height': 900}, reduced_motion='reduce', has_touch=True)
    try:
        page: Page = context.new_page()
        login(page, harness, 'comic-browser-viewer', password)
        expect(page.locator('.comic-series-card')).to_have_count(3)
        page.get_by_role('button', name='打开漫集：同名但不同作品，共 3 章', exact=True).first.click()
        panel = page.get_by_role('region', name='漫集章节', exact=True)
        expect(panel.get_by_role('button', name='开始阅读', exact=True)).to_be_visible()
        panel.get_by_role('button', name='开始阅读', exact=True).click()
        ready_image(page)
        expect(page.locator('.reader-footer > span')).to_have_text('1 / 3 页')
        expect(page.get_by_label('阅读模式')).to_have_value('continuous')
        harness.check(True, '独立viewer浏览器可访问授权漫集并从本账号无进度的第一页默认连续阅读')
        toggle: Locator = page.get_by_role('button', name=re.compile('^(展开|收起).*工具'))
        expect(toggle).to_have_attribute('aria-expanded', 'false')
        toggle.tap()
        expect(toggle).to_have_attribute('aria-expanded', 'true')
        page.get_by_label('阅读模式').select_option('single')
        paint(page)
        controls: Locator = page.get_by_label('漫集章节控制', exact=True)
        controls.get_by_role('button', name='章节目录', exact=True).tap()
        directory: Locator = page.get_by_label('漫画选章', exact=True)
        expect(directory.get_by_role('button', name=re.compile('^阅读章节：')).first).to_be_visible()
        toggle.tap()
        expect(controls).to_be_hidden()
        expect(directory).to_be_hidden()
        expect(page.locator('.reader-footer > span')).to_have_text('1 / 3 页')
        harness.check(True, '手机触控可展开漫画工具和章节目录，收起后隐藏章节控件并保留当前页')
        footer: Locator = page.locator('.reader-footer')
        expect(footer.get_by_role('button', name='上一页', exact=True)).to_be_disabled()
        footer.get_by_role('button', name='下一页', exact=True).tap()
        footer.get_by_role('button', name='下一页', exact=True).tap()
        footer.get_by_role('button', name='下一章', exact=True).tap()
        expect(footer.locator('span')).to_have_text('1 / 3 页')
        ready_image(page)
        expect(controls).to_be_hidden()
        footer.get_by_role('button', name='上一章', exact=True).tap()
        expect(footer.locator('span')).to_have_text('3 / 3 页')
        ready_image(page)
        harness.check(True, '375px手机工具栏折叠时仍可触控向前和向后跨章')
        page.keyboard.press('Escape')
        expect(page.locator('.reader-shell')).to_have_count(0)
    finally:
        context.close()


def verify_membership_update(page: Page, harness: ComicSeriesHarness, data: dict[str, Any]) -> None:
    """通过正式详情和下载弹窗验证加入、无更新及新增章预览。"""
    item, series_id, _, _ = harness.prepare_manual_membership(data['firstTask'])
    page.get_by_role('region', name='漫集章节', exact=True).get_by_role('button', name='返回漫画列表').click()
    page.get_by_label('搜索内容、文件名或标签').fill(item['title'])
    page.set_viewport_size({'width': 375, 'height': 900})
    page.get_by_role('button', name=f'打开漫画：{item["title"]}', exact=True).click()
    picker = page.get_by_role('region', name='漫集归属', exact=True)
    picker.get_by_role('button', name='加入已有漫集').click()
    expect(picker.get_by_role('searchbox')).to_be_focused()
    picker.get_by_role('combobox', name='选择同库漫集').select_option(str(series_id))
    with page.expect_response(lambda response: response.url.endswith(f'/api/items/{item["id"]}/comic-series') and response.request.method == 'PUT') as joined:
        picker.get_by_role('button', name='追加为新一章').click()
    expect(picker.get_by_role('status')).to_have_text('已加入漫集。')
    expect(page.locator('dialog[open]')).to_have_count(1)
    harness.check(joined.value.status == 200, '375px原漫画详情在同一弹窗内完成真实漫集写入')
    picker.get_by_role('button', name='手工追加验证').click()
    expect(page.get_by_role('region', name='漫集章节', exact=True).locator('.comic-chapter-list > li')).to_have_count(3)
    harness.check(True, '归属链接打开真实漫集并显示追加的第三章')

    harness.accept(data['source'], '2024')
    page.goto(harness.base + '/#collection')
    BrowserCheck(page, harness.root).open_search()
    dialog = page.get_by_role('dialog', name='JMComic 漫画搜索与下载')
    dialog.locator('#jmcomic-album').fill('2024')
    dialog.get_by_role('button', name='预览漫画', exact=True).click()
    expect(dialog.get_by_text('当前选择没有待下载的章节。')).to_be_visible()
    expect(dialog.get_by_role('button', name='确认下载并入库')).to_have_count(0)
    harness.check(True, '真实无新增章节时浏览器不展示提交按钮')
    (harness.fixture_dir / 'new-comic-chapter').touch()
    dialog.get_by_role('button', name='预览漫画', exact=True).click()
    expect(dialog.get_by_role('checkbox', name=re.compile('后续章节'))).to_be_checked()
    expect(dialog.get_by_role('checkbox', name=re.compile('第一章'))).to_be_disabled()
    expect(dialog.get_by_text('本次绑定 1 个章节', exact=False)).to_be_visible()
    harness.check(True, '真实目录增长后单本预览只勾选新增章节，已入库章禁选')
    dialog.get_by_role('button', name='批量编号', exact=True).click()
    dialog.locator('#jmcomic-batch').fill('2024\n2001')
    dialog.get_by_role('button', name='预览批次', exact=True).click()
    expect(dialog.locator('[data-album-id="2024"]').get_by_text('待下载 1 个章节', exact=False)).to_be_visible()
    expect(dialog.locator('[data-album-id="2001"]').get_by_text('没有待下载的章节', exact=False)).to_be_visible()
    expect(dialog.get_by_role('button', name='确认下载 1 本')).to_be_enabled()
    harness.check(True, '真实批量预览筛掉无更新作品，只保留一个可提交条目')


def verify_deferred_directory(browser: Browser, harness: ComicSeriesHarness, data: dict[str, Any]) -> None:
    """验证大漫集打开与返回互不阻塞，真实分页保留首章封面。"""
    task: dict[str, Any] = harness.accept(data['source'], '2011', None, data['libraryId'])
    series: dict[str, Any] = harness.by_task(task)['series']
    series_id: int = series['id']
    harness.verify_many_cards()
    page: Page = browser.new_page(viewport={'width': 1440, 'height': 960}, reduced_motion='reduce')
    chapter_route: str = f'**/api/comic-series/{series_id}?*'
    list_route: str = '**/api/comic-entries?*'
    directory_requests: list[Route] = []
    list_requests: list[Route] = []

    def hold_directory(route: Route) -> None:
        """保持章节请求挂起，直到返回列表触发取消。"""
        directory_requests.append(route)

    def hold_refresh(route: Route) -> None:
        """挂起后台刷新以检测当前页是否先恢复。"""
        list_requests.append(route)

    try:
        page.route(re.compile(r'/api/comic-series/\d+\?'), hold_directory)
        login(page, harness)
        standalone: Locator = page.get_by_role('button', name=re.compile('^打开漫画：分页单章')).first
        expect(standalone).to_be_visible()
        harness.check(not directory_requests, '浏览器展示普通漫画卡片时不预读大漫集章节')
        page.get_by_role('button', name='下一页', exact=True).click()
        card: Locator = page.get_by_role('button', name=re.compile(r'^打开漫集：.*，共 101 章$'), exact=False)
        expect(card).to_be_visible()
        card.scroll_into_view_if_needed()
        scroll: int = page.evaluate('() => window.scrollY')
        with page.expect_request(chapter_route):
            card.click()
        panel: Locator = page.get_by_role('region', name='漫集章节', exact=True)
        expect(panel).to_have_attribute('aria-busy', 'true')
        page.route(list_route, hold_refresh)
        with page.expect_request(list_route):
            panel.get_by_role('button', name='返回漫画列表', exact=True).click()
        expect(card).to_be_visible()
        expect(panel).to_have_count(0)
        page.wait_for_function('(top) => Math.abs(window.scrollY - top) <= 1', arg=scroll)
        harness.check(len(directory_requests) == 1 and len(list_requests) == 1, '章节请求和后台列表刷新挂起时仍恢复大漫集卡片、页码及滚动位置')
    finally:
        try:
            for route in directory_requests + list_requests:
                route.abort('aborted')
        finally:
            page.close()

    page = browser.new_page(viewport={'width': 1440, 'height': 960}, reduced_motion='reduce')
    try:
        login(page, harness)
        page.get_by_label('搜索内容、文件名或标签').fill(series['title'])
        page.get_by_role('button', name=f'打开漫集：{series["title"]}，共 101 章', exact=True).click()
        panel = page.get_by_role('region', name='漫集章节', exact=True)
        cover: Locator = panel.locator('.comic-series-detail-cover > img')
        cover_url: str = f'/api/items/{series["firstItemId"]}/cover'
        expect(cover).to_have_attribute('src', cover_url)
        panel.get_by_role('button', name='下一页', exact=True).click()
        expect(panel.locator('.comic-chapter-list > li').first).to_contain_text('长篇第25章')
        expect(cover).to_have_attribute('src', cover_url)
        expect(cover).not_to_have_js_property('naturalWidth', 0)
        harness.check(True, '大漫集翻到第二页后仍显示并解码首章封面')
    finally:
        page.close()


def main() -> int:
    """准备隔离真实下载结果并运行浏览器，退出时关闭全部自有服务。"""
    parser: argparse.ArgumentParser = parser_arguments(__doc__ or '')
    parser.add_argument('--web', type=Path, default=Path('web/dist'), help='已构建的真实前端资产')
    parser.add_argument('--browser', type=Path, default=Path('C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'), help='本机已安装Chromium浏览器路径')
    args: argparse.Namespace = parser.parse_args()
    root: Path = new_run_root(str(args.root) if args.root else None, 'comic-series-browser')
    environment: dict[str, str] = clean_environment()
    os.environ.clear()
    os.environ.update(environment)
    harness: ComicSeriesHarness = ComicSeriesHarness(args, root)
    copied_web: Path = root / 'browser-web'
    shutil.copytree(args.web.resolve(), copied_web)
    frontend: dict[str, Any] = frontend_identity(copied_web)
    harness.env['NAS_WEB_DIR'] = str(copied_web)
    passed: bool = False  # 真实UI断言与清理均成功后确认。
    failure: str = ''  # 仅保存错误类型和脚本行号。
    errors: list[str] = []  # 未处理JS异常只保存类型。
    try:
        data: dict[str, Any] = harness.prepare(large=False)
        with sync_playwright() as playwright:
            browser: Browser = playwright.chromium.launch(executable_path=str(args.browser), headless=True)
            try:
                page: Page = browser.new_page(viewport={'width': 1440, 'height': 960}, reduced_motion='reduce')
                page.on('pageerror', lambda error: errors.append(type(error).__name__))
                try:
                    login(page, harness)
                    open_fixture_series(page)
                    verify_cover(page, harness, data)
                    verify_reading(page, harness, data)
                    verify_boundary_modes(page, harness)
                    verify_errors(page, harness, data)
                    verify_layout(page, harness, root)
                    verify_viewer(browser, harness, data)
                    verify_even_spread(page, harness, data)
                    verify_membership_update(page, harness, data)
                    verify_deferred_directory(browser, harness, data)
                    harness.check(not errors, '漫集浏览器全流程没有未处理JavaScript异常')
                    passed = True
                except Exception:
                    page.screenshot(path=str(root / 'comic-browser-failure.png'))
                    (root / 'page.txt').write_text(page.locator('body').inner_text(), encoding='utf-8')
                    raise
            finally:
                browser.close()
    except Exception as error:
        failure = type(error).__name__ + ':' + ','.join(str(frame.lineno) for frame in traceback.extract_tb(error.__traceback__))
        print('漫集浏览器验收失败：' + failure + ' ' + str(error), flush=True)
    finally:
        harness.close()
        clean_generated_sources(harness)
        result: dict[str, Any] = {'passed': passed, 'failure': failure, 'assertions': len(harness.assertions), 'unhandledErrors': len(errors), 'artifact': file_identity(args.binary.resolve()), 'worker': file_identity(args.worker_binary.resolve()), 'frontend': frontend, 'source': source_identity(), 'realApplication': True, 'realWorker': True, 'realImageDecoding': True, 'controlled503Fixture': True, 'upstreamProtocolFixture': True, 'realSiteDownload': False, 'targetNAS': False, 'runRoot': str(root)}
        write_json(root / 'comic-browser-result.json', result)
        write_json(root / 'comic-browser-assertions.json', harness.assertions)
        if args.evidence_dir:
            args.evidence_dir.mkdir(parents=True, exist_ok=True)
            write_json(args.evidence_dir / 'comic-browser-result.json', result)
            write_json(args.evidence_dir / 'comic-browser-assertions.json', harness.assertions)
    print(('漫集浏览器验收通过：' if passed else '漫集浏览器验收未完成：') + str(len(harness.assertions)) + '项，证据：' + str(root), flush=True)
    return 0 if passed else 1


if __name__ == '__main__':
    from project_env import run_cli

    raise SystemExit(run_cli(main))
