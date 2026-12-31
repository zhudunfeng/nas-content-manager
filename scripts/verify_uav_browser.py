"""对隔离真实应用核验UAV视频入口、布局和播放器；不访问真实视频站点。"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import time
from typing import Any
from urllib.parse import urlsplit

from playwright.sync_api import Browser, Page, Route, expect, sync_playwright

from project_env import ROOT, run_cli


class BrowserCheck:
    """保存独立断言和截图，明确区分真实链路与可控响应专项。"""

    def __init__(self, page: Page, output: Path) -> None:
        """绑定本次自有页面和仓库证据目录。"""
        self.page: Page = page  # 只操作本次新建浏览器页面。
        self.output: Path = output  # 所有结果与截图限定在.runtime。
        self.assertions: list[str] = []  # 实际成功的中文断言。
        self.secrets: list[str] = []  # 仅内存中保存虚构会话标识，用于泄漏断言。

    def check(self, value: bool, description: str) -> None:
        """仅记录实际通过的断言，失败立即中止。"""
        if not value:
            raise AssertionError(description)
        self.assertions.append(description)

    def open_search(self) -> None:
        """经真实工具栏进入固定视频弹窗。"""
        self.page.get_by_role('button', name='视频搜索下载', exact=True).click()
        expect(self.page.get_by_role('dialog', name='UAV 视频搜索与下载')).to_be_visible()
        expect(self.page.locator('dialog[open]')).to_have_count(1)

    def search(self, query: str) -> None:
        """提交真实搜索请求并等待明确完成状态。"""
        self.page.locator('#uav-query').fill(query)
        self.page.get_by_role('button', name='搜索视频', exact=True).click()
        expect(self.page.get_by_text('正在搜索视频…', exact=True)).to_be_hidden(timeout=30000)

    def source_switch(self) -> None:
        """核验来源类型切换清理已隐藏的网址、目录和私网授权。"""
        self.page.get_by_role('navigation', name='收集分区').get_by_role('button', name='来源', exact=True).click()
        self.page.get_by_role('button', name='添加来源', exact=True).click()
        kind = self.page.get_by_label('来源类型', exact=False)
        kind.select_option('rss')
        self.page.get_by_label('RSS 地址', exact=False).fill('https://example.invalid/feed')
        self.page.get_by_role('checkbox', name='允许此来源访问私网', exact=False).check()
        kind.select_option('external')
        self.page.get_by_text('高级设置：完成目录与外部入口（可稍后）', exact=True).click()
        self.page.get_by_label('浏览器中的外部应用入口', exact=False).fill('https://example.invalid/')
        kind.select_option('uav')
        private = self.page.get_by_role('checkbox', name='允许此插件访问 NAS 私网', exact=False)
        expect(private).not_to_be_checked()
        private.check()
        self.page.get_by_label('来源名称', exact=False).fill('界面切换验证视频来源' + time.strftime('%H%M%S'))
        with self.page.expect_request('**/api/collection/sources') as submitted:
            self.page.get_by_role('button', name='保存来源', exact=True).click()
        body: dict[str, Any] = submitted.value.post_data_json
        self.check(body['kind'] == 'uav' and body.get('allowPrivate') and not body.get('externalUrl') and not body.get('url') and not body.get('path') and not body.get('rootId'), '来源切换清理旧授权后可显式保存UAV私网权限')
        expect(self.page.get_by_role('dialog', name='UAV 视频搜索与下载')).to_be_visible()
        self.check(self.page.locator('dialog[open]').count() == 1, '保存UAV来源后单弹窗进入视频搜索')
        self.page.keyboard.press('Escape')
        self.page.get_by_role('navigation', name='收集分区').get_by_role('button', name='概览', exact=True).click()

    def layout(self, width: int, theme: str) -> None:
        """检查页面与视频弹窗的换行、内边距和焦点恢复。"""
        self.page.set_viewport_size({'width': width, 'height': 960})
        if self.page.locator('html').get_attribute('data-theme') != theme:
            self.page.get_by_role('button', name='切换到浅色主题' if theme == 'light' else '切换到深色主题').click()
        self.open_search()
        self.page.get_by_label('视频站点', exact=False).select_option('supjav')
        self.page.get_by_text('访问方式、镜像、线路与画质', exact=True).click()
        self.search('fixture')
        self.page.evaluate('() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))')
        metrics: dict[str, Any] = self.page.evaluate('''() => {
          const dialog = document.querySelector('dialog[open]');
          const form = dialog.querySelector('.collection-form');
          return {document: document.documentElement.scrollWidth <= innerWidth,
            dialog: dialog.scrollWidth <= dialog.clientWidth + 1,
            form: form.scrollWidth <= form.clientWidth + 1,
            padding: parseFloat(getComputedStyle(form).paddingLeft)};
        }''')
        self.check(all(metrics[key] for key in ('document', 'dialog', 'form')), f'{width}px {theme} 页面与视频弹窗无横向溢出')
        self.check(metrics['padding'] == (18 if width <= 600 else 26), f'{width}px {theme} 沿用原表单内边距')
        self.page.screenshot(path=str(self.output / f'uav-{width}-{theme}.png'), full_page=True)
        self.page.keyboard.press('Escape')
        expect(self.page.locator('dialog[open]')).to_have_count(0)
        self.check(self.page.get_by_role('button', name='视频搜索下载', exact=True).evaluate('(node) => node === document.activeElement'), 'Escape关闭后焦点恢复到视频入口')

    def edit_session_source(self, name: str) -> None:
        """通过真实来源列表重新编辑，仅取得公开的配置域名。"""
        self.page.get_by_role('navigation', name='收集分区').get_by_role('button', name='来源', exact=True).click()
        self.page.locator('.collection-source-grid article').filter(has=self.page.get_by_role('heading', name=name, exact=True)).get_by_role('button', name='编辑', exact=True).click()
        self.page.get_by_text('可选：浏览器会话认证', exact=True).click()

    def source_sessions(self) -> None:
        """经真实API验证会话添加、保留、替换、清空和输入掩码，不输出秘密。"""
        name: str = '界面会话验证' + time.strftime('%H%M%S')
        cookie: str = 'cf_clearance=UavBrowserFixture' + time.strftime('%H%M%S')
        agent: str = 'UavBrowserFixture/1.0'
        self.secrets.extend((cookie, agent))
        self.page.get_by_role('navigation', name='收集分区').get_by_role('button', name='来源', exact=True).click()
        self.page.get_by_role('button', name='添加来源', exact=True).click()
        self.page.get_by_label('来源类型', exact=False).select_option('uav')
        self.page.get_by_label('来源名称', exact=False).fill(name)
        self.page.get_by_text('可选：浏览器会话认证', exact=True).click()
        self.page.get_by_label('会话配置', exact=False).select_option('replace')
        self.page.locator('#uav-auth-cookie-0').fill(cookie)
        self.page.locator('#uav-auth-agent-0').fill(agent)
        self.check(self.page.locator('#uav-auth-cookie-0').get_attribute('type') == 'password', '新建会话Cookie默认掩码')
        self.page.get_by_role('button', name='显示会话 Cookie', exact=True).click()
        self.page.locator('#uav-auth-host-0').select_option('fs1.app')
        self.check(self.page.locator('#uav-auth-cookie-0').input_value() == '' and self.page.locator('#uav-auth-agent-0').input_value() == '' and self.page.locator('#uav-auth-cookie-0').get_attribute('type') == 'password', '切换域名清空Cookie和UA并恢复掩码')
        self.page.get_by_role('button', name='显示会话 Cookie', exact=True).click()
        self.page.locator('#uav-auth-host-0').select_option('jable.tv')
        self.check(self.page.locator('#uav-auth-cookie-0').get_attribute('type') == 'password', '空值Cookie揭示后切换域名仍恢复掩码')
        self.page.locator('#uav-auth-cookie-0').fill(cookie)
        self.page.locator('#uav-auth-agent-0').fill(agent)
        self.page.get_by_role('button', name='添加域名会话', exact=True).click()
        self.page.locator('#uav-auth-host-1').select_option('fs1.app')
        self.page.locator('#uav-auth-cookie-1').fill(cookie)
        self.page.locator('#uav-auth-agent-1').fill(agent)
        with self.page.expect_request('**/api/collection/sources') as request, self.page.expect_response('**/api/collection/sources') as response:
            self.page.get_by_role('button', name='保存来源', exact=True).click()
        body: dict[str, Any] = request.value.post_data_json
        public: dict[str, Any] = response.value.json()
        self.check(len(body['uavAuth']) == 2 and body['uavAuth'][0]['cookie'] == cookie and body['uavAuth'][0]['userAgent'] == agent, '真实新增来源仅写提交两组域名会话')
        self.check(set(public['source']['uavAuthHosts']) == {'jable.tv', 'fs1.app'} and all(secret not in json.dumps(public) for secret in self.secrets), '真实来源响应仅返回已配置域名且不含会话秘密')
        expect(self.page.get_by_role('dialog', name='UAV 视频搜索与下载')).to_be_visible()
        self.page.get_by_text('访问方式、镜像、线路与画质', exact=True).click()
        self.check(self.page.get_by_label('访问方式', exact=False).input_value() == 'auto', 'Jable 默认按当前来源选择已保存会话')
        with self.page.expect_request('**/uav/search') as automatic:
            self.search('fixture')
        self.check(automatic.value.post_data_json.get('uavOptions') == {'accessMode': 'auto'}, '默认搜索提交自动选择，浏览器请求不携带会话秘密')
        self.page.get_by_label('视频站点', exact=False).select_option('huangguo')
        self.check(self.page.get_by_label('访问方式', exact=False).input_value() == 'anonymous', '切换至黄果时默认匿名')
        with self.page.expect_request('**/uav/search') as huangguo_search:
            self.search('fixture')
        self.check('uavOptions' not in huangguo_search.value.post_data_json, '黄果搜索保持既有公开请求')
        self.page.get_by_label('视频站点', exact=False).select_option('jable')
        self.page.get_by_label('访问方式', exact=False).select_option('authenticated')
        self.page.get_by_label('站点镜像', exact=False).select_option('fs1.app')
        self.page.get_by_label('视频画质', exact=False).select_option('720')
        choices: dict[str, str] = {'accessMode': 'authenticated', 'mirror': 'fs1.app', 'resolution': '720'}
        with self.page.expect_request('**/uav/search') as searched:
            self.search('fixture')
        self.check(searched.value.post_data_json.get('uavOptions') == choices, '认证搜索只提交访问方式镜像画质等公开选择')
        with self.page.expect_request('**/api/collection/previews') as previewed:
            self.page.get_by_role('button', name='选择并预览').first.click()
        expect(self.page.get_by_label('视频下载预览')).to_be_visible()
        self.check(previewed.value.post_data_json.get('uavOptions') == choices and 'uavUrl' not in previewed.value.post_data_json, '认证预览保留搜索公开选择并使用规范编号')
        self.page.get_by_label('视频站点', exact=False).select_option('supjav')
        expect(self.page.get_by_text('当前站点或镜像没有已保存会话', exact=False)).to_be_visible()
        self.check(self.page.get_by_role('button', name='搜索视频', exact=True).is_disabled(), '显式认证缺少匹配域名时禁用搜索并解释原因')
        self.page.get_by_label('访问方式', exact=False).select_option('auto')
        self.search('fixture')
        self.check(self.page.locator('.uav-results article').count() == 2, '自动会话在无匹配配置时允许真实匿名搜索')
        self.page.keyboard.press('Escape')
        self.edit_session_source(name)
        self.check(self.page.locator('#uav-auth-cookie-0').count() == 0 and 'jable.tv' in self.page.get_by_role('dialog').inner_text(), '重新编辑不挂载已保存秘密只显示域名')
        with self.page.expect_request('**/api/collection/sources/*') as kept:
            self.page.get_by_role('button', name='保存来源', exact=True).click()
        self.check('uavAuth' not in kept.value.post_data_json and 'clearUAVAuth' not in kept.value.post_data_json, '保留会话不提交替换或清空字段')
        expect(self.page.get_by_role('dialog', name='UAV 视频搜索与下载')).to_be_visible()
        self.page.keyboard.press('Escape')
        self.edit_session_source(name)
        self.page.get_by_label('会话配置', exact=False).select_option('replace')
        self.check(self.page.locator('#uav-auth-cookie-0').input_value() == '' and self.page.locator('#uav-auth-agent-0').input_value() == '', '替换已保存会话仍从空输入开始')
        self.page.locator('#uav-auth-host-0').select_option('jable.tv')
        self.page.locator('#uav-auth-cookie-0').fill(cookie)
        self.page.locator('#uav-auth-agent-0').fill(agent)
        with self.page.expect_request('**/api/collection/sources/*') as replaced, self.page.expect_response('**/api/collection/sources/*') as replaced_response:
            self.page.get_by_role('button', name='保存来源', exact=True).click()
        self.check(len(replaced.value.post_data_json['uavAuth']) == 1 and replaced_response.value.json()['source']['uavAuthHosts'] == ['jable.tv'], '真实替换会话采用完整新列表')
        expect(self.page.get_by_role('dialog', name='UAV 视频搜索与下载')).to_be_visible()
        self.page.keyboard.press('Escape')
        self.edit_session_source(name)
        self.page.get_by_label('会话配置', exact=False).select_option('clear')
        with self.page.expect_request('**/api/collection/sources/*') as cleared, self.page.expect_response('**/api/collection/sources/*') as cleared_response:
            self.page.get_by_role('button', name='保存来源', exact=True).click()
        self.check(cleared.value.post_data_json.get('clearUAVAuth') is True and not cleared_response.value.json()['source'].get('uavAuthHosts'), '真实清空会话显式提交并清除公开域名状态')
        expect(self.page.get_by_role('dialog', name='UAV 视频搜索与下载')).to_be_visible()
        self.page.keyboard.press('Escape')
        self.edit_session_source(name)
        self.page.get_by_label('会话配置', exact=False).select_option('replace')
        previous_theme: str = self.page.locator('html').get_attribute('data-theme') or 'light'
        for width in (375, 768, 1024, 1440):
            for theme in ('light', 'dark'):
                self.page.set_viewport_size({'width': width, 'height': 960})
                self.page.evaluate('(theme) => document.documentElement.dataset.theme = theme', theme)
                self.page.evaluate('() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))')
                self.check(self.page.get_by_role('dialog').evaluate('(node) => node.scrollWidth <= node.clientWidth + 1') and self.page.evaluate('document.documentElement.scrollWidth <= innerWidth'), f'{width}px {theme} 会话编辑表单无溢出')
                self.page.screenshot(path=str(self.output / f'uav-session-{width}-{theme}.png'), full_page=True)
        self.page.evaluate('(theme) => document.documentElement.dataset.theme = theme', previous_theme)
        self.page.locator('#uav-auth-cookie-0').fill(cookie)
        self.page.keyboard.press('Escape')
        self.edit_session_source(name)
        self.page.get_by_label('会话配置', exact=False).select_option('replace')
        self.check(self.page.locator('#uav-auth-cookie-0').input_value() == '' and self.page.locator('#uav-auth-cookie-0').get_attribute('type') == 'password', '关闭来源编辑后重新打开已清空临时秘密并恢复掩码')
        self.page.keyboard.press('Escape')
        self.page.get_by_role('navigation', name='收集分区').get_by_role('button', name='概览', exact=True).click()

    def options_and_urls(self) -> None:
        """核验25站目录、线路画质失效和兼容链接的真实预览及入库。"""
        self.open_search()
        self.check(self.page.get_by_label('视频站点', exact=False).locator('option').count() == 25, '站点选择包含五个搜索站和二十个仅链接兼容站')
        self.page.get_by_label('视频站点', exact=False).select_option('supjav')
        self.page.get_by_text('访问方式、镜像、线路与画质', exact=True).click()
        self.page.get_by_label('站点镜像', exact=False).select_option('supjav.com')
        self.page.get_by_label('播放线路', exact=False).select_option('FST')
        self.page.get_by_label('视频画质', exact=False).select_option('480')
        with self.page.expect_request('**/uav/search') as searched:
            self.search('fixture')
        self.check(searched.value.post_data_json.get('uavOptions') == {'accessMode': 'auto', 'mirror': 'supjav.com', 'route': 'FST', 'resolution': '480'}, '指定SupJav镜像线路与画质随真实搜索提交')
        with self.page.expect_request('**/api/collection/previews') as previewed:
            self.page.get_by_role('button', name='选择并预览').first.click()
        expect(self.page.get_by_label('视频下载预览')).to_be_visible()
        self.check(previewed.value.post_data_json.get('uavOptions') == {'accessMode': 'auto', 'mirror': 'supjav.com', 'route': 'FST', 'resolution': '480'}, '指定线路预览冻结相同公开选择')
        self.page.get_by_label('视频画质', exact=False).select_option('720')
        self.check(self.page.get_by_label('视频下载预览').count() == 0 and self.page.locator('.uav-results article').count() == 0, '更换画质同步清空预览与旧搜索')
        self.search('fixture')
        self.page.get_by_role('button', name='选择并预览').first.click()
        expect(self.page.get_by_label('视频下载预览')).to_be_visible()
        self.page.get_by_label('播放线路', exact=False).select_option('ST')
        self.check(self.page.get_by_label('视频下载预览').count() == 0 and self.page.locator('.uav-results article').count() == 0, '更换播放线路同步清空预览与旧搜索')
        self.page.get_by_label('视频站点', exact=False).select_option('jable')
        self.check(self.page.get_by_label('站点镜像', exact=False).input_value() == '' and self.page.get_by_label('播放线路', exact=False).count() == 0, '切换站点清空固定镜像并隐藏旧站点线路')
        self.page.get_by_label('视频画质', exact=False).select_option('highest')
        with self.page.expect_request('**/uav/search') as default_search:
            self.search('fixture')
        self.check(default_search.value.post_data_json.get('uavOptions') == {'accessMode': 'auto'}, '兼容匿名站点的默认自动选择只提交公开模式')
        self.page.get_by_role('button', name='单视频链接', exact=True).click()
        self.page.locator('#uav-video-url').fill('https://jable.tv/videos/1002/')
        with self.page.expect_request('**/api/collection/previews') as featured_url:
            self.page.get_by_role('button', name='预览链接', exact=True).click()
        expect(self.page.get_by_label('视频下载预览')).to_be_visible()
        self.check(featured_url.value.post_data_json.get('uavUrl') == 'https://jable.tv/videos/1002/' and 'videoId' not in featured_url.value.post_data_json, '五站支持单链接预览且不混用视频编号')
        self.page.get_by_label('视频站点', exact=False).select_option('jableorg')
        self.check(self.page.locator('#uav-query').count() == 0 and self.page.get_by_text('此站点仅提供上游兼容链接解析', exact=False).count() == 1, '兼容站点仅提供链接并如实提示兼容状态')
        self.page.locator('#uav-video-url').fill('https://example.invalid/123.html')
        self.page.get_by_role('button', name='预览链接', exact=True).click()
        expect(self.page.get_by_text('请输入所选站点的 HTTPS 单视频链接', exact=False)).to_be_visible()
        self.page.locator('#uav-video-url').fill('https://www.jable.org/123.html')
        with self.page.expect_request('**/api/collection/previews') as legacy_url:
            self.page.get_by_role('button', name='预览链接', exact=True).click()
        expect(self.page.get_by_label('视频下载预览')).to_be_visible()
        self.check(legacy_url.value.post_data_json.get('uavSite') == 'jableorg' and legacy_url.value.post_data_json.get('uavUrl') == 'https://www.jable.org/123.html', '兼容单视频链接经真实后端预览')
        self.import_and_play('兼容链接', 'uav-legacy-player.png', from_results=False)

    def flow(self) -> None:
        """经真实端点搜索、预览、入库并加载可解码视频。"""
        self.page.set_viewport_size({'width': 1440, 'height': 1000})
        self.open_search()
        unicode_query: str = '😀' * 120  # 与后端Unicode字符预算一致，不被HTML的UTF-16上限减半。
        self.search(unicode_query)
        self.check(self.page.locator('#uav-query').input_value() == unicode_query and self.page.locator('.uav-results article').count() == 2, '120个双码元Unicode字符可完整搜索')
        self.search('fixture')
        expect(self.page.locator('.uav-results article')).to_have_count(2)
        self.page.get_by_role('button', name='下一页', exact=True).click()
        expect(self.page.get_by_text('后续页样例视频', exact=True)).to_be_visible()
        self.check(self.page.get_by_role('button', name='下一页', exact=True).is_disabled(), '实际第二页结果禁用下一页')
        self.search('empty')
        expect(self.page.get_by_text('没有找到匹配的视频，请更换关键词或站点。')).to_be_visible()
        self.search('error')
        expect(self.page.locator('dialog .error-box')).to_be_visible()
        self.check(self.page.get_by_text('没有找到匹配的视频，请更换关键词或站点。').count() == 0, '搜索错误不显示为空结果')
        self.search('fixture')
        self.page.get_by_role('button', name='选择并预览').first.click()
        expect(self.page.get_by_label('视频下载预览')).to_be_visible()
        self.page.get_by_label('视频站点', exact=False).select_option('hanime1')
        expect(self.page.get_by_label('视频下载预览')).to_have_count(0)
        self.check(self.page.get_by_role('button', name='确认下载并入库').count() == 0, '切换站点清除原视频预览和确认入口')
        for site in ('missav', 'hanime1', 'supjav'):
            self.page.get_by_label('视频站点', exact=False).select_option(site)
            self.search('fixture')
            self.check(self.page.locator('.uav-results article').count() == 2, site + '通过实际界面选择与后端搜索展示结果')
        self.page.get_by_label('视频站点', exact=False).select_option('huangguo')
        self.search('fixture')
        self.check(self.page.locator('.uav-results article').count() == 2 and self.page.get_by_text('huangguo-42-ep-1', exact=False).count() > 0, '黄果选项返回规范单集结果')
        self.page.screenshot(path=str(self.output / 'uav-huangguo.png'), full_page=True)
        self.import_and_play('黄果', 'uav-player.png')
        self.open_search()
        self.page.get_by_label('视频站点', exact=False).select_option('supjav')
        self.search('fixture')
        self.check(self.page.get_by_text('编号 1101', exact=False).count() > 0, 'SupJav真实界面使用规范视频编号')
        self.page.get_by_role('button', name='下一页', exact=True).click()
        expect(self.page.get_by_text('后续页样例视频', exact=True)).to_be_visible()
        self.check(self.page.get_by_role('button', name='下一页', exact=True).is_disabled(), 'SupJav后续页按服务端结果禁用下一页')
        self.search('fixture')
        self.page.screenshot(path=str(self.output / 'uav-supjav.png'), full_page=True)
        self.import_and_play('SupJav', 'uav-supjav-player.png')

    def import_and_play(self, label: str, screenshot: str, from_results: bool = True) -> None:
        """将当前结果经真实任务导入并验证原播放器，适用于各视频站点。"""
        if from_results:
            self.page.get_by_role('button', name='选择并预览').first.click()
        expect(self.page.get_by_text('视频插件固定导入视频库，入库后使用现有播放器。')).to_be_visible()
        self.page.get_by_role('button', name='确认下载并入库', exact=True).click()
        expect(self.page.get_by_role('button', name='打开媒体 1', exact=True)).to_be_visible(timeout=60000)
        self.check(self.page.locator('dialog[open]').count() == 1, '确认后先卸载UAV弹窗再打开任务详情')
        self.page.get_by_role('button', name='打开媒体 1', exact=True).click()
        self.page.get_by_role('button', name='开始播放', exact=True).click()
        # 沿用当前播放器根节点，继续验证实际解码事实而非已移除的旧布局类名。
        expect(self.page.locator('.video-player video')).to_be_visible()
        self.page.wait_for_function('''() => { const media = document.querySelector('.video-player video'); return media && media.readyState >= 2 && Number.isFinite(media.duration) && media.duration > 0 && media.videoWidth > 0 }''')
        self.check(self.page.locator('.video-player video').evaluate('(media) => media.duration >= 1.9 && media.videoWidth === 160'), label + '样例通过真实任务入库后在原播放器加载时长和视频画面')
        self.page.screenshot(path=str(self.output / screenshot), full_page=True)
        self.page.keyboard.press('Escape')
        self.page.wait_for_timeout(1200)
        self.page.goto(self.page.url.split('#', 1)[0] + '#collection')
        expect(self.page.get_by_role('button', name='视频搜索下载', exact=True)).to_be_enabled()

    def controlled_edges(self) -> None:
        """仅本方法拦截响应，UI专项不计作真实后端或站点证据。"""
        self.open_search()
        self.search('fixture')
        diagnostic: str = '视频站点拒绝了当前视频编号'

        def rejected_preview(route: Route) -> None:
            """只模拟预览API的已验证错误响应，检查界面是否保留诊断。"""
            route.fulfill(status=422, json={'error': diagnostic})

        self.page.route('**/api/collection/previews', rejected_preview)
        try:
            self.page.get_by_role('button', name='选择并预览').first.click()
            diagnostic_box = self.page.locator('dialog .error-box').filter(has_text=diagnostic)
            expect(diagnostic_box).to_be_visible()
            self.check(diagnostic_box.inner_text().strip() == diagnostic, '可控422响应专项：预览错误框显示执行端的具体诊断文本')
        finally:
            self.page.unroute('**/api/collection/previews', rejected_preview)

        # 延迟已经收到的旧预览，即使取消发生在网络响应之后也不得写入当前界面。
        self.page.evaluate('''() => {
          const original = window.fetch;
          let first = true;
          window.__uavOriginalFetch = original;
          window.fetch = async (...args) => {
            const response = await original(...args);
            if (first && String(args[0]).endsWith('/collection/previews')) {
              first = false;
              const body = await response.json();
              body.preview.title = '迟到的旧视频预览';
              await new Promise(resolve => setTimeout(resolve, 1500));
              return new Response(JSON.stringify(body), {status: 200, headers: {'Content-Type': 'application/json'}});
            }
            return response;
          };
        }''')
        try:
            with self.page.expect_response('**/api/collection/previews'):
                self.page.get_by_role('button', name='选择并预览').first.click()
            self.page.get_by_label('视频站点', exact=False).select_option('hanime1')
            self.search('fixture')
            self.page.get_by_role('button', name='选择并预览').last.click()
            expect(self.page.get_by_label('视频下载预览')).to_be_visible()
            self.page.wait_for_timeout(1800)
            self.check(self.page.get_by_text('迟到的旧视频预览', exact=True).count() == 0 and self.page.get_by_label('视频下载预览').get_by_text('视频编号 1002', exact=False).count() == 1, '可控延迟响应专项：旧预览不覆盖切站后新视频')
        finally:
            self.page.evaluate('() => { window.fetch = window.__uavOriginalFetch; delete window.__uavOriginalFetch }')
        self.page.get_by_label('视频站点', exact=False).select_option('jable')

        self.page.locator('#uav-query').fill('slow')
        self.page.get_by_role('button', name='搜索视频', exact=True).click()
        expect(self.page.get_by_text('正在搜索视频…', exact=True)).to_be_visible()
        self.search('empty')
        self.page.wait_for_timeout(3500)
        expect(self.page.get_by_text('没有找到匹配的视频，请更换关键词或站点。')).to_be_visible()
        self.check(self.page.locator('.uav-results article').count() == 0, '实际迟到搜索不覆盖后续空结果')

        def last_page(route: Route) -> None:
            """单独模拟第1000页和长文本，验证分页边界与换行。"""
            route.fulfill(json={'site': 'jable', 'query': 'long', 'page': 1000, 'hasNext': True, 'items': [{'videoId': '1002', 'title': '超长中文视频标题' * 25, 'duration': '未知' * 12}]})

        self.page.route('**/uav/search', last_page)
        try:
            self.search('long')
            self.check(self.page.get_by_role('button', name='下一页', exact=True).is_disabled(), '可控响应专项：第1000页不能再请求越界页码')
            self.page.set_viewport_size({'width': 375, 'height': 960})
            self.check(self.page.locator('.uav-results').evaluate('(node) => node.scrollWidth <= node.clientWidth + 1'), '可控响应专项：长标题在手机结果区无横向溢出')
        finally:
            self.page.unroute('**/uav/search', last_page)

        def expired_preview(route: Route) -> None:
            """仅将真实预览改为过期，验证客户端阻止旧确认。"""
            response = route.fetch()
            body: dict[str, Any] = response.json()
            body['preview']['expiresAt'] = '2000-01-01T00:00:00Z'
            route.fulfill(response=response, json=body)

        self.page.route('**/api/collection/previews', expired_preview)
        try:
            self.page.get_by_role('button', name='选择并预览').first.click()
            expect(self.page.get_by_text('预览已过期，请重新预览', exact=False)).to_be_visible()
            self.check(self.page.get_by_role('button', name='确认下载并入库', exact=True).is_disabled(), '可控响应专项：过期预览禁止新提交')
        finally:
            self.page.unroute('**/api/collection/previews', expired_preview)
        self.page.get_by_role('button', name='重新预览视频', exact=True).click()
        expect(self.page.get_by_role('button', name='重新预览视频', exact=True)).to_have_count(0)
        bodies: list[dict[str, Any]] = []

        def interrupt_submission(route: Route) -> None:
            """中断提交并保留完整请求体，检验相同UUID重试。"""
            bodies.append(route.request.post_data_json)
            route.abort('failed')

        self.page.route('**/api/collection/tasks', interrupt_submission)
        try:
            self.page.get_by_role('button', name='确认下载并入库', exact=True).click()
            retry = self.page.get_by_role('button', name='重试原请求', exact=True)
            expect(retry).to_be_enabled()
            self.check(self.page.locator('#uav-query').is_disabled() and self.page.get_by_label('视频站点', exact=False).is_disabled() and self.page.get_by_label('访问方式', exact=False).is_disabled() and self.page.get_by_label('站点镜像', exact=False).is_disabled() and self.page.get_by_label('视频画质', exact=False).is_disabled(), '提交结果不确定时锁定搜索站点与全部公开选择')
            retry.click()
            expect(retry).to_be_enabled()
            self.check(len(bodies) == 2 and bodies[0] == bodies[1] and bool(bodies[0]['requestId']) and bodies[0]['contentType'] == 'video', '可控响应专项：未知提交重试保持相同UUID和完整视频请求')
        finally:
            self.page.unroute('**/api/collection/tasks', interrupt_submission)
        self.page.keyboard.press('Escape')


def main() -> None:
    """只连接明确提供的自有回环实例，启动前继承项目环境并关闭自有浏览器。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--info', type=Path, required=True, help='verify_uav.py --serve生成的隔离browser.json')
    parser.add_argument('--browser', type=Path, default=Path('C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'), help='本机受信浏览器可执行路径')
    args = parser.parse_args()
    info_file: Path = args.info.resolve()
    if not info_file.is_relative_to((ROOT / '.runtime/verify').resolve()):
        parser.error('只允许仓库.runtime/verify内的隔离服务')
    info: dict[str, str] = json.loads(info_file.read_text(encoding='utf-8'))
    base = urlsplit(info['base'])
    credential_file: Path = Path(info['credentialFile']).resolve()
    if base.scheme != 'http' or base.hostname != '127.0.0.1' or not base.port or base.username or base.password or base.path or base.query or base.fragment or credential_file.parent != info_file.parent:
        parser.error('只允许本次隔离回环服务')
    credentials: dict[str, str] = json.loads(credential_file.read_text(encoding='utf-8'))
    output: Path = info_file.parent / ('browser-' + time.strftime('%H%M%S'))
    output.mkdir()
    passed: bool = False
    errors: list[str] = []
    console_messages: list[str] = []  # 仅内存内核对日志没有虚构会话值。
    check: BrowserCheck | None = None
    try:
        with sync_playwright() as playwright:
            browser: Browser = playwright.chromium.launch(executable_path=str(args.browser), headless=True)
            try:
                page: Page = browser.new_page(viewport={'width': 1440, 'height': 1000})
                page.on('pageerror', lambda error: errors.append(str(error)))
                page.on('console', lambda message: console_messages.append(message.text))
                page.goto(info['base'] + '/#collection')
                page.get_by_placeholder('输入你的用户名').fill(credentials['username'])
                page.locator('#auth-password').fill(credentials['password'])
                page.get_by_role('button', name='进入内容空间').click()
                expect(page.get_by_role('button', name='视频搜索下载', exact=True)).to_be_enabled(timeout=30000)
                check = BrowserCheck(page, output)
                check.source_switch()
                check.source_sessions()
                for width in (375, 768, 1024, 1440):
                    for theme in ('light', 'dark'):
                        check.layout(width, theme)
                check.flow()
                check.options_and_urls()
                check.controlled_edges()
                storage: str = page.evaluate('() => JSON.stringify({local: {...localStorage}, session: {...sessionStorage}})')
                check.check(all(secret not in storage and all(secret not in message for message in console_messages) and all(secret not in error for error in errors) for secret in check.secrets), '会话秘密未进入浏览器存储控制台或页面异常')
                check.check(not errors, '浏览器无未处理页面异常')
                passed = True
            finally:
                browser.close()
    finally:
        # 页面异常只保存数量，避免失败诊断意外持久化任何输入值。
        report: dict[str, Any] = {'passed': passed, 'checks': check.assertions if check else [], 'pageErrorCount': len(errors), 'searchSites': ['jable', 'missav', 'hanime1', 'huangguo', 'supjav'], 'adapterCount': 25, 'realApplication': True, 'realWorker': True, 'realFFmpeg': True, 'upstreamProtocolFixture': True, 'controlledUIResponses': True, 'pythonBridgeExecuted': False, 'realYtdlpExecuted': False, 'realSiteSearch': False, 'realSiteDownload': False, 'realSiteAuthentication': False}
        (output / 'result.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
        print(json.dumps({'passed': passed, 'assertions': len(report['checks']), 'evidence': str(output)}, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    raise SystemExit(run_cli(main))
