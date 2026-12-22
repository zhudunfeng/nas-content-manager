"""通过真实浏览器验证剧集表单、下载入库、自然连播、选集和响应式布局。"""

from __future__ import annotations

import argparse
from pathlib import Path
import re
import shutil
import sys
import traceback
from typing import Any

from playwright.sync_api import Browser, Locator, Page, expect, sync_playwright

from verify import generate_password
from verify_account_browser import frontend_identity
from verify_baseline import file_identity, new_run_root, source_identity, write_json
from verify_downloads import Fixture
from verify_recycle import check, request
from verify_video_series import SeriesHarness, cleanup, local_fixture, make_clip, scan


def login(page: Page, harness: SeriesHarness, password: str, username: str = 'series-browser') -> None:
    """通过正式表单建立浏览器管理员会话。"""
    page.goto(harness.base)
    page.get_by_label('用户名', exact=True).fill(username)
    page.get_by_label('密码', exact=True).fill(password)
    page.get_by_role('button', name='进入内容空间', exact=True).click()
    expect(page.locator('.app-shell')).to_be_visible()


def paint(page: Page) -> None:
    """等待新视口两帧渲染，避免把旧布局当成截图证据。"""
    page.evaluate('() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))')


def media_ready(page: Page, item_id: int, advancing: bool = False) -> None:
    """只接受指定新媒体节点的解码与实际时间推进。"""
    page.wait_for_function('''({id, advancing}) => {
      const video = document.querySelector('video');
      return video && video.getAttribute('src') === '/api/items/' + id + '/file'
        && video.readyState >= 2 && video.videoWidth === 160
        && (!advancing || (!video.paused && video.currentTime > .25));
    }''', arg={'id': item_id, 'advancing': advancing}, timeout=20000)


def pause(page: Page) -> None:
    """暂停当前实际节点，为下一步交互保留稳定的播放状态。"""
    page.locator('video').evaluate('(video) => video.pause()')


def close_reader(page: Page) -> None:
    """通过原关闭按钮退出并等待完整媒体生命周期结束。"""
    page.get_by_role('button', name='关闭阅读器', exact=True).click()
    expect(page.locator('.reader-shell')).not_to_be_visible()


def video_series(page: Page) -> None:
    """通过视频页内入口进入剧集视图，保留原导航交互。"""
    page.goto(page.url.split('#')[0] + '#video')
    page.get_by_role('button', name='剧集', exact=True).click()
    expect(page.locator('section[aria-label="视频剧集"]')).to_be_visible()
    back = page.get_by_role('button', name='返回剧集', exact=True)
    if back.is_visible():
        back.click()


def verify_download_form(page: Page, harness: SeriesHarness, root: Path, payload: bytes, evidence: list[str]) -> list[dict[str, Any]]:
    """在实际种子表单填写剧名季号并确认文件选择，推进真实下载发布扫描。"""
    fixture: Fixture = harness.engine.register(Fixture('浏览器下载包', [('原片.S01E01.mp4', payload), ('原片.S01E02.mp4', payload), ('原片.S01E03.mp4', payload)]))
    torrent: Path = root / 'browser.torrent'
    torrent.write_bytes(fixture.torrent)
    page.goto(harness.base + '/#downloads')
    page.get_by_role('button', name='添加下载', exact=True).click()
    dialog = page.get_by_role('dialog')
    dialog.get_by_role('button', name='种子文件', exact=True).click()
    dialog.locator('input[type=file]').set_input_files(str(torrent))
    dialog.get_by_label('剧集名称', exact=True).fill('浏览器下载剧场')
    dialog.get_by_label('默认季号', exact=True).fill('3')
    dialog.get_by_role('button', name='添加并选择文件', exact=True).click()
    expect(dialog.locator('.download-file-row')).to_have_count(3, timeout=20000)
    dialog.get_by_role('button', name='清空', exact=True).click()
    dialog.locator('.download-file-row input').nth(0).check()
    dialog.locator('.download-file-row input').nth(1).check()
    dialog.get_by_role('button', name='确认 2 项并开始下载', exact=True).click()
    rows: list[dict[str, Any]] = request(harness.client, '/api/downloads')['downloads']
    check(evidence, len(rows) == 1 and rows[0]['series'] == {'title': '浏览器下载剧场', 'seasonNumber': 3}, '浏览器种子表单实际提交剧名默认季号，服务端持久回显归组意图')
    task_id: str = rows[0]['id']
    harness.wait_task(task_id, lambda row: row['state'] == 'downloading')
    harness.engine.complete(fixture.hash)
    harness.wait_task(task_id, lambda row: row['importState'] == 'imported', timeout=75)
    items: list[dict[str, Any]] = request(harness.client, '/api/downloads/' + task_id + '/items')['items']
    check(evidence, len(items) == 2 and all(item['episode']['seasonNumber'] == 3 and item['episode']['seriesTitle'] == '浏览器下载剧场' for item in items), '浏览器选择两集经受控qB发布和实际扫描入库，第三集未进入媒体库')
    expect(dialog.get_by_role('button', name='查看入库内容', exact=True)).to_be_enabled(timeout=20000)
    dialog.get_by_role('button', name='查看入库内容', exact=True).click()
    expect(dialog.locator('.download-imported-list button')).to_have_count(2)
    first: dict[str, Any] = min(items, key=lambda item: item['episode']['episodeNumber'])
    dialog.get_by_role('button', name=first['title'], exact=True).click()
    page.get_by_role('button', name='开始播放', exact=True).click()
    media_ready(page, first['id'])
    return sorted(items, key=lambda item: item['episode']['episodeNumber'])


def verify_continuation(page: Page, harness: SeriesHarness, items: list[dict[str, Any]], root: Path, evidence: list[str]) -> None:
    """让真实媒体自然结束，检查下一集播放、旧节点释放、上下集和关闭连播。"""
    first_id: int = items[0]['id']
    second_id: int = items[1]['id']
    expect(page.get_by_label('自动下一集', exact=True)).to_be_checked()
    page.evaluate('() => { window.seriesOldVideo = document.querySelector("video"); window.seriesOldVideo.muted = true; return window.seriesOldVideo.play() }')
    media_ready(page, second_id, True)
    pause(page)
    check(evidence, page.evaluate('() => window.seriesOldVideo.paused && !window.seriesOldVideo.getAttribute("src")'), '自然ended触发下一集且新节点真实解码推进，旧媒体源已释放')
    for width in (375, 768, 1024, 1440):
        for theme in ('light', 'dark'):
            page.set_viewport_size({'width': width, 'height': 1000})
            page.evaluate('(theme) => { document.documentElement.dataset.theme = theme }', theme)
            paint(page)
            check(evidence, page.evaluate('() => document.documentElement.scrollWidth <= innerWidth + 1 && [...document.querySelectorAll(".video-episode-controls button")].every(node => node.getBoundingClientRect().height >= 44)'), str(width) + 'px ' + theme + '：剧集播放器和导航无横向溢出，切集按钮至少44px')
            page.screenshot(path=str(root / ('series-player-' + str(width) + '-' + theme + '.png')), animations='disabled')
    page.set_viewport_size({'width': 1440, 'height': 1000})
    first: dict[str, Any] = request(harness.client, '/api/items/' + str(first_id))['item']
    check(evidence, first['progress']['position'] >= 3.7, '自然切集前完成保存旧集的实际秒数进度')
    expect(page.get_by_role('button', name='下一集', exact=True)).to_be_disabled()
    page.get_by_role('button', name='上一集', exact=True).click()
    media_ready(page, first_id, True)
    pause(page)
    check(evidence, True, '上一集切换到原始item并实际开始播放')
    page.get_by_role('button', name='选集', exact=True).click()
    panel = page.locator('[aria-label="播放器选集"]')
    panel.get_by_role('searchbox', name='搜索分集').fill('S03')
    options = panel.get_by_role('region', name='跨季分集搜索结果')
    expect(options.get_by_role('button', name='播放分集：第 3 季 · 第 1 集', exact=True)).to_be_disabled()
    options.get_by_role('button', name='播放分集：第 3 季 · 第 2 集', exact=True).click()
    media_ready(page, second_id, True)
    pause(page)
    check(evidence, True, '播放器选集下拉禁用当前分集，选择另一集实际开始播放')
    page.get_by_label('自动下一集', exact=True).uncheck()
    page.get_by_role('button', name='上一集', exact=True).click()
    media_ready(page, first_id, True)
    expect(page.get_by_label('自动下一集', exact=True)).not_to_be_checked()
    page.wait_for_function('() => document.querySelector("video")?.ended', timeout=15000)
    check(evidence, page.locator('video').get_attribute('src') == '/api/items/' + str(first_id) + '/file', '关闭自动下一集后自然结束停留原集，偏好跨切集保留')
    page.get_by_label('自动下一集', exact=True).check()
    page.get_by_role('button', name='下一集', exact=True).click()
    media_ready(page, second_id, True)
    page.wait_for_function('() => document.querySelector("video")?.ended', timeout=15000)
    page.wait_for_timeout(350)
    check(evidence, page.locator('video').get_attribute('src') == '/api/items/' + str(second_id) + '/file', '末集自然结束后停留末集，不循环到第一集')
    close_reader(page)


def verify_ended_intent(page: Page, harness: SeriesHarness, items: list[dict[str, Any]], evidence: list[str]) -> None:
    """延迟真实最终进度响应，核对自然结束当时与保存期间的连播开关意图。"""
    first_id: int = items[0]['id']
    second_id: int = items[1]['id']
    page.add_init_script('''(() => {
      window.seriesEndIntent = {armed:false,held:false,released:false,reads:0,finalStarted:0,finalReturned:0,threshold:0,release:null};
      const originalFetch = window.fetch;
      window.fetch = async function(input, options) {
        const state = window.seriesEndIntent;
        const url = String(input);
        if (url.endsWith('/episode')) state.reads++;
        const finalProgress = state.armed && url.endsWith('/progress') && options?.method === 'PUT'
          && JSON.parse(options.body).position >= state.threshold;
        if (finalProgress) state.finalStarted++;
        const response = await originalFetch.call(this, input, options);
        if (finalProgress && !state.held) {
          state.held = true;
          await new Promise(resolve => { state.release = () => { state.released = true; resolve() } });
        }
        if (finalProgress) state.finalReturned++;
        return response;
      };
      const originalPlay = HTMLMediaElement.prototype.play;
      HTMLMediaElement.prototype.play = function() { this.muted = true; return originalPlay.call(this) };
    })();''')
    for enabled_at_end, enabled_after, label in (
        (False, True, '结束时关闭后立即重启'),
        (True, False, '结束时开启但保存期间关闭'),
        (True, True, '结束时开启并保持开启'),
    ):
        page.goto(harness.base + '/#video')
        page.reload()
        page.get_by_role('button', name='剧集', exact=True).click()
        page.get_by_role('button', name='打开剧集：浏览器下载剧场', exact=True).click()
        page.get_by_role('button', name='播放分集：第 3 季 · 第 1 集', exact=True).click()
        media_ready(page, first_id, True)
        page.wait_for_function('() => window.seriesEndIntent.reads >= 1')
        auto = page.get_by_role('checkbox', name='自动下一集', exact=True)
        auto.set_checked(enabled_at_end)
        before_reads: int = page.evaluate('''() => {
          window.seriesEndIntent.threshold = document.querySelector('video').duration - .5;
          window.seriesEndIntent.armed = true;
          return window.seriesEndIntent.reads;
        }''')
        page.wait_for_function('() => window.seriesEndIntent.held && document.querySelector("video")?.ended', timeout=15000)
        check(evidence, page.locator('video').get_attribute('src') == '/api/items/' + str(first_id) + '/file', label + '：真实自然ended且仅延迟已写入服务端的进度响应')
        auto.set_checked(enabled_after)
        page.evaluate('() => window.seriesEndIntent.release()')
        if enabled_at_end and enabled_after:
            media_ready(page, second_id, True)
            check(evidence, True, label + '：保存完成后自动切入下一集并真实解码推进')
        else:
            # 自然结束有pause和ended两次最终保存，全部响应已交付后才判断没有自动导航。
            page.wait_for_function('() => window.seriesEndIntent.finalReturned >= 2 && window.seriesEndIntent.finalReturned === window.seriesEndIntent.finalStarted')
            paint(page)
            check(evidence, page.evaluate('(reads) => window.seriesEndIntent.released && window.seriesEndIntent.reads === reads && document.querySelector("video")?.ended', before_reads), label + '：最终保存完成仍不向旧事件追加自动导航')
            if not enabled_at_end:
                page.get_by_role('button', name='下一集', exact=True).click()
                media_ready(page, second_id, True)
                check(evidence, True, '重新启用连播后手动下一集正常，未与旧ended事件重复切集')
        close_reader(page)


def verify_browse(page: Page, harness: SeriesHarness, data: dict[str, Any], root: Path, evidence: list[str]) -> None:
    """验证季筛选、跨季切换、分页、纠错持久性以及双主题四宽度。"""
    video_series(page)
    page.get_by_role('button', name='打开剧集：本地剧场', exact=True).click()
    episodes = page.locator('section[aria-label="剧集分集列表"]')
    expect(episodes.locator('ol > li')).to_have_count(4)
    episodes.get_by_label('选择剧集季', exact=True).select_option('2')
    expect(episodes.locator('ol > li')).to_have_count(2)
    check(evidence, True, '剧集详情按真实季筛选并保留同集不同文件版本')
    episodes.get_by_label('选择剧集季', exact=True).select_option('1')
    episodes.get_by_role('button', name='播放分集：第 1 季 · 第 2 集', exact=True).click()
    second_id: int = data['items']['本地剧场.S01E02.mp4']['id']
    media_ready(page, second_id)
    pause(page)
    page.locator('video').evaluate('(video) => { video.currentTime = 1.4 }')
    page.wait_for_function('() => !document.querySelector("video")?.seeking && document.querySelector("video")?.currentTime >= 1.35')
    page.get_by_role('button', name='选集', exact=True).click()
    panel = page.locator('[aria-label="播放器选集"]')
    player_search = panel.get_by_role('searchbox', name='搜索分集')
    options = panel.get_by_role('region', name='跨季分集搜索结果')
    player_search.fill('1080p.MP4')
    result = options.get_by_role('button', name='播放分集：第 2 季 · 第 1 集', exact=True)
    expect(result).to_contain_text('本地剧场.S02E01.1080p.mp4')
    page.locator('.video-current-episode strong').click()
    expect(options).not_to_be_visible()
    expect(page.locator('video')).to_have_attribute('src', f'/api/items/{second_id}/file')
    player_search.press('Enter')
    expect(result).to_be_enabled()
    result.click()
    variant_id: int = data['items']['本地剧场.S02E01.1080p.mp4']['id']
    media_ready(page, variant_id, True)
    previous: dict[str, Any] = request(harness.client, f'/api/items/{second_id}')['item']
    check(evidence, previous['progress']['position'] >= 1.35, '播放器跨季下拉按文件名选择指定版本并解码，外部点击只关闭下拉，旧分集进度保存')
    page.get_by_role('button', name='上一集', exact=True).click()
    media_ready(page, second_id, True)
    page.get_by_role('button', name='下一集', exact=True).click()
    last_ids: list[int] = [data['items'][name]['id'] for name in ('本地剧场.S02E01.mp4', '本地剧场.S02E01.1080p.mp4')]
    page.wait_for_function('(ids) => ids.some(id => document.querySelector("video")?.getAttribute("src") === "/api/items/" + id + "/file")', arg=last_ids)
    pause(page)
    expect(page.locator('[aria-label="剧集播放控制"]')).to_contain_text('第 2 季 · 第 1 集')
    expect(page.get_by_role('button', name='下一集', exact=True)).to_be_disabled()
    check(evidence, True, '实际播放器跨季跳到下一坐标，并跳过相同季集的其他版本')
    close_reader(page)
    for width in (375, 768, 1024, 1440):
        for theme in ('light', 'dark'):
            page.set_viewport_size({'width': width, 'height': 1000})
            page.evaluate('(theme) => { document.documentElement.dataset.theme = theme }', theme)
            paint(page)
            check(evidence, page.evaluate('() => document.documentElement.scrollWidth <= innerWidth + 1') and episodes.evaluate('(node) => node.scrollWidth <= node.clientWidth + 1'), str(width) + 'px ' + theme + '：剧集详情与分集操作无横向溢出')
            page.screenshot(path=str(root / ('series-' + str(width) + '-' + theme + '.png')), animations='disabled')
    page.set_viewport_size({'width': 1440, 'height': 1000})
    page.get_by_role('button', name='返回剧集', exact=True).click()
    page.get_by_role('button', name='打开剧集：长篇剧场', exact=True).click()
    expect(episodes.locator('ol > li')).to_have_count(24)
    pagination = page.get_by_role('navigation', name='分集分页', exact=True)
    pagination.get_by_role('button', name='下一页', exact=True).click()
    expect(pagination).to_contain_text('第 2 / 5 页')
    expect(episodes).to_contain_text('第 1 季 · 第 25 集')
    check(evidence, True, '101集在浏览器按24集分页，下一页正确从第25集开始')
    search = episodes.get_by_role('searchbox', name='搜索分集')
    dropdown = episodes.get_by_role('region', name='跨季分集搜索结果')
    search.fill('S01')
    result_pages: Locator = dropdown.get_by_role('navigation', name='分集搜索分页')
    result_pages.get_by_role('button', name='下一页', exact=True).press('Enter')
    expect(dropdown).to_be_focused()
    expect(dropdown.get_by_role('button', name='播放分集：第 1 季 · 第 25 集', exact=True)).to_be_enabled()
    check(evidence, True, '分集搜索独立分页，按键翻页后结果区保持焦点')
    search.fill('不存在的分集')
    expect(dropdown.get_by_role('status')).to_contain_text('未找到')
    # 注入仅针对分集下拉的第一条请求；重试保留关键词与原目录分页。
    page.set_viewport_size({'width': 375, 'height': 844})
    search_route: re.Pattern[str] = re.compile(r'/api/video-series/\d+\?[^#]*[&?]q=E101(?:&|$)')
    page.route(search_route, lambda route: route.fulfill(status=503, json={'error': '受控分集搜索暂不可用'}), times=1)
    search.fill('E101')
    expect(dropdown.get_by_role('alert')).to_contain_text('受控分集搜索暂不可用')
    dropdown.get_by_role('button', name='重试', exact=True).press('Enter')
    expect(dropdown).to_be_focused()
    far_result = dropdown.get_by_role('button', name='播放分集：第 1 季 · 第 101 集', exact=True)
    expect(far_result).to_be_enabled()
    check(evidence, dropdown.evaluate('(node) => node.scrollWidth <= node.clientWidth + 1') and far_result.evaluate('(node) => node.getBoundingClientRect().height >= 44'), '375px分集下拉受控503可重试真实接口，结果无横溢且播放按钮至少44px')
    search.focus()
    search.press('ArrowDown')
    expect(far_result).to_be_focused()
    expect(page.locator('.reader-shell')).not_to_be_visible()
    far_result.press('Escape')
    expect(dropdown).not_to_be_visible()
    expect(search).to_be_focused()
    expect(pagination).to_contain_text('第 2 / 5 页')
    search.press('Enter')
    expect(far_result).to_be_enabled()
    search.press('ArrowDown')
    far_result.press('Enter')
    media_ready(page, data['items']['长篇剧场.S01E101.mp4']['id'])
    close_reader(page)
    page.set_viewport_size({'width': 1440, 'height': 1000})
    check(evidence, True, '剧集详情下拉覆盖第101集及无结果状态，方向键仅聚焦，Escape保留原第2页，回车实际播放目标集')

    page.get_by_role('button', name='返回剧集', exact=True).click()
    page.get_by_role('button', name='打开剧集：本地剧场', exact=True).click()
    episodes.get_by_role('button', name='分集详情：' + data['items']['本地剧场.S01E02.mp4']['title'], exact=True).click()
    dialog = page.get_by_role('dialog')
    dialog.get_by_role('button', name='修改季集', exact=True).click()
    dialog.get_by_label('剧集名称', exact=True).fill('浏览器人工纠错')
    dialog.get_by_label('季号', exact=True).fill('0')
    dialog.get_by_label('集号', exact=True).fill('7')
    dialog.get_by_label('分集标题（可选）', exact=True).fill('特别篇')
    dialog.get_by_role('button', name='保存季集', exact=True).click()
    expect(dialog).to_contain_text('浏览器人工纠错')
    scan(harness, data['libraryId'])
    corrected: dict[str, Any] = request(harness.client, '/api/items/' + str(second_id))['item']
    check(evidence, corrected['episode']['seriesTitle'] == '浏览器人工纠错' and corrected['episode']['seasonNumber'] == 0 and corrected['episode']['episodeNumber'] == 7 and corrected['episode']['metadataSource'] == 'manual', '浏览器人工纠错写入真实数据库，重扫保留特别篇季集')
    dialog.get_by_role('button', name='修改季集', exact=True).click()
    dialog.get_by_role('button', name='设为独立视频', exact=True).click()
    expect(dialog).to_contain_text('已设为独立视频')
    scan(harness, data['libraryId'])
    check(evidence, request(harness.client, '/api/items/' + str(second_id))['item']['episode'] is None, '浏览器取消归属后重扫不再自动加入剧集')
    dialog.get_by_role('button', name='关闭对话框', exact=True).click()
    page.get_by_role('button', name='修改剧名', exact=True).click()
    page.get_by_label('剧集名称', exact=True).fill('浏览器整剧改名')
    page.get_by_role('button', name='保存剧名', exact=True).click()
    expect(page.get_by_role('heading', name='浏览器整剧改名', exact=True)).to_be_visible()
    scan(harness, data['libraryId'])
    first_id: int = data['items']['本地剧场.S01E01.mp4']['id']
    check(evidence, request(harness.client, '/api/items/' + str(first_id))['item']['episode']['seriesTitle'] == '浏览器整剧改名', '浏览器修改共享剧名后真实重扫不会恢复旧名称')
    page.get_by_role('button', name='返回剧集', exact=True).click()
    page.get_by_label('搜索内容、文件名或标签', exact=True).fill('此处没有剧集')
    expect(page.get_by_role('heading', name='没有找到匹配的剧集', exact=True)).to_be_visible()
    check(evidence, True, '剧集搜索无匹配时显示可理解的空状态')
    page.get_by_label('搜索内容、文件名或标签', exact=True).fill('')
    expect(page.get_by_role('button', name='打开剧集：浏览器整剧改名', exact=True)).to_be_visible()
    page.route('**/api/video-series?*', lambda route: route.fulfill(status=503, content_type='application/json', body='{"error":"受控剧集暂不可用"}'))
    page.get_by_role('button', name='刷新剧集', exact=True).click()
    expect(page.locator('section[aria-label="视频剧集"] [role=alert]')).to_contain_text('受控剧集暂不可用')
    page.unroute('**/api/video-series?*')
    page.locator('section[aria-label="视频剧集"]').get_by_role('button', name='重试', exact=True).click()
    expect(page.get_by_role('button', name='打开剧集：浏览器整剧改名', exact=True)).to_be_visible()
    check(evidence, True, '受控503错误显示重试入口，恢复真实接口后剧集重新可读')


def verify_viewer(browser: Browser, harness: SeriesHarness, data: dict[str, Any], evidence: list[str], errors: list[str]) -> None:
    """使用独立真实成员会话核对观看入口与公共资料维护按钮权限。"""
    password: str = generate_password()
    request(harness.client, '/api/users', 'POST', {'username': 'series-browser-viewer', 'password': password, 'role': 'viewer', 'libraryIds': [data['libraryId']]}, 201)
    context = browser.new_context(viewport={'width': 1440, 'height': 1000})
    try:
        page: Page = context.new_page()
        page.on('pageerror', lambda error: errors.append(type(error).__name__))
        login(page, harness, password, 'series-browser-viewer')
        video_series(page)
        page.get_by_role('button', name='打开剧集：浏览器整剧改名', exact=True).click()
        expect(page.get_by_role('button', name='修改剧名', exact=True)).to_have_count(0)
        first: dict[str, Any] = data['items']['本地剧场.S01E01.mp4']
        page.get_by_role('button', name='分集详情：' + first['title'], exact=True).click()
        dialog = page.get_by_role('dialog')
        expect(dialog.get_by_role('button', name='修改季集', exact=True)).to_have_count(0)
        expect(dialog).to_contain_text('浏览器整剧改名')
        dialog.get_by_role('button', name=re.compile(r'^(开始|继续)播放$')).click()
        media_ready(page, first['id'])
        check(evidence, True, '真实只读成员可查看和播放授权剧集，共享剧名与季集维护入口仅向管理员显示')
        close_reader(page)
    finally:
        context.close()


def main() -> int:
    """执行隔离浏览器验收并保留精简证据，始终回收进程和自有媒体。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', required=True, type=Path, help='本轮Go服务产物')
    parser.add_argument('--web', type=Path, default=Path('web/dist'), help='本轮生产前端目录')
    parser.add_argument('--browser', type=Path, default=Path('C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'), help='已安装Chromium浏览器路径')
    parser.add_argument('--root', help='尚不存在的隔离验收目录')
    parser.add_argument('--evidence-dir', type=Path, help='可选的任务精简证据目录')
    args = parser.parse_args()
    root: Path = new_run_root(args.root, 'video-series-browser')
    harness: SeriesHarness = SeriesHarness(args.binary.resolve(), root / 'application')
    web: Path = args.web.resolve()
    evidence: list[str] = []  # 仅记录本轮实际完成的断言。
    errors: list[str] = []  # 页面未处理异常只保存类型和数量。
    passed: bool = False  # 全部场景完成后才确认成功。
    application_started: bool = False  # 实际健康检查完成后才记录服务已启动。
    media_generated: bool = False  # FFmpeg实际生成成功后才记录真实输入。
    frontend: dict[str, Any] = {}  # 绑定实际复制到隔离服务的前端集合。
    failure: str = ''  # 失败只记录异常类别与位置，避免凭据进入记录。
    try:
        copied_web: Path = root / 'application/web'
        shutil.copytree(web, copied_web)
        frontend = frontend_identity(copied_web)
        harness.env['NAS_WEB_DIR'] = str(copied_web)
        payload: bytes = make_clip(root / 'clip.mp4')
        media_generated = True
        harness.start()
        application_started = True
        password: str = generate_password()
        request(harness.client, '/api/setup', 'POST', {'username': 'series-browser', 'password': password}, 201)
        data: dict[str, Any] = local_fixture(harness, payload)
        with sync_playwright() as playwright:
            browser: Browser = playwright.chromium.launch(executable_path=str(args.browser), headless=True)
            try:
                page: Page = browser.new_page(viewport={'width': 1440, 'height': 1000})
                page.on('pageerror', lambda error: errors.append(type(error).__name__))
                try:
                    login(page, harness, password)
                    items: list[dict[str, Any]] = verify_download_form(page, harness, root, payload, evidence)
                    verify_continuation(page, harness, items, root, evidence)
                    verify_ended_intent(page, harness, items, evidence)
                    verify_browse(page, harness, data, root, evidence)
                    verify_viewer(browser, harness, data, evidence, errors)
                    check(evidence, not errors, '剧集全流程浏览器没有未处理JavaScript异常')
                    passed = True
                except Exception:
                    page.screenshot(path=str(root / 'failure.png'), animations='disabled')
                    (root / 'page.txt').write_text(page.locator('body').inner_text(), encoding='utf-8')
                    raise
            finally:
                browser.close()
    except Exception as error:
        failure = type(error).__name__ + ':' + ','.join(str(frame.lineno) for frame in traceback.extract_tb(error.__traceback__))
        print('剧集浏览器验收失败：' + failure, flush=True)
        print(str(error), flush=True)
    finally:
        harness.stop()
        harness.engine.close()
        natural_ended: bool = any(label.startswith('自然ended') for label in evidence)
        result: dict[str, Any] = {'passed': passed, 'assertions': len(evidence), 'failure': failure, 'unhandledErrors': len(errors), 'artifact': file_identity(args.binary.resolve()), 'frontend': frontend, 'source': source_identity(), 'realApplication': application_started, 'realFFmpeg': media_generated, 'realDecodedMedia': natural_ended, 'naturalEnded': natural_ended, 'controlledQBProtocol': len(evidence) >= 2, 'controlledProgressResponseDelay': any('仅延迟已写入服务端的进度响应' in label for label in evidence), 'realBTPeers': False, 'targetNAS': False, 'runRoot': str(root)}
        write_json(root / 'browser-result.json', result)
        write_json(root / 'browser-assertions.json', evidence)
        if args.evidence_dir:
            args.evidence_dir.mkdir(parents=True, exist_ok=True)
            write_json(args.evidence_dir / 'series-browser-result.json', result)
            write_json(args.evidence_dir / 'series-browser-assertions.json', evidence)
        cleanup(root)
        (root / 'browser.torrent').unlink(missing_ok=True)
    print(('剧集浏览器验收通过：' if passed else '剧集浏览器验收未完成：') + str(len(evidence)) + '项；证据：' + str(root), flush=True)
    return 0 if passed else 1


if __name__ == '__main__':
    from project_env import run_cli

    raise SystemExit(run_cli(main))
