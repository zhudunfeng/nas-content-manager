"""以真实应用和执行端验证漫画来源页数预算；Go图片协议样例不代表真实站点。"""

from __future__ import annotations

import json
from pathlib import Path
import sqlite3
from typing import Any
import uuid

from verify_jmcomic import JMComicHarness, main as run_verifier


class PageBudgetHarness(JMComicHarness):
    """覆盖配置保存、页面边界、冻结重试和1500张真实图片发布入库。"""

    def save_budget(self, source: dict[str, Any], pages: int) -> dict[str, Any]:
        """按正式完整编辑协议更新单一来源，保留其修订归属。"""
        body: dict[str, Any] = {key: source[key] for key in ('kind', 'name', 'enabled', 'rootId', 'path', 'allowPrivate', 'refreshMinutes', 'outputProfile', 'externalUrl', 'revision')}
        body['jmcomicMaxPages'] = pages
        return self.client.json('/api/collection/sources/' + source['id'], 'PATCH', body)['source']

    def task_input(self, preview: dict[str, Any]) -> dict[str, Any]:
        """冻结与页面预算绑定的预览，公开任务请求不重复携带可变预算。"""
        return {'requestId': str(uuid.uuid4()), 'previewId': preview['id'], 'contentType': 'comic', 'createLibrary': True, 'libraryId': 0}

    def run_jmcomic(self) -> None:
        """只记录实际执行的配置和媒体证据，始终由基类清理自有服务。"""
        source: dict[str, Any] = self.initialize()  # 缺省字段创建来源，覆盖旧客户端兼容。
        self.client.check(source['jmcomicMaxPages'] == 1500, '省略页数预算的新来源默认1500页')
        _, caps = self.worker_request('/v1/capabilities')
        self.client.check(caps['jmcomicMaxPages'] == 10000 and caps['maxFiles'] == 100, '执行端漫画页面上限独立于原通用100文件样例预算')
        sources = self.client.json('/api/collection/sources')['sources']
        self.client.check(next(item for item in sources if item['id'] == source['id'])['jmcomicMaxPages'] == 1500, '来源列表返回实际1500页默认配置')
        legacy = self.source('jmcomic', '历史缺省页面预算来源')
        with sqlite3.connect(self.root / 'data/library.db') as database:
            legacy.pop('jmcomicMaxPages')
            database.execute('UPDATE collection_sources SET body=? WHERE id=?', (json.dumps(legacy), legacy['id']))
        restored_legacy = next(item for item in self.client.json('/api/collection/sources')['sources'] if item['id'] == legacy['id'])
        self.client.check(restored_legacy['jmcomicMaxPages'] == 1500 and self.preview(restored_legacy, '1001')['jmcomic']['maxPages'] == 1500, '历史数据库来源缺少字段时读取及预览均默认1500页')
        for extra in ({'maxFiles': 10000}, {'jmcomicMaxPages': 10000}):
            self.client.check(self.client.request('/api/collection/previews', 'POST', dict({'sourceId': source['id'], 'albumId': '1001'}, **extra))[0] == 400, '公开预览不能绕过来源配置直接提升页面预算')
        self.client.check(self.worker_request('/v1/previews', 'POST', {'kind': 'web', 'url': 'https://example.invalid/video', 'maxFiles': 101})[0] == 400, '漫画独立预算不扩大普通网页执行端文件上限')
        exact: dict[str, Any] = self.preview(source, '1020')  # 1500页，仅元数据阶段。
        over: dict[str, Any] = self.preview(source, '1021')  # 1501页，必须拒绝实际任务。
        self.client.check(exact['jmcomic']['maxPages'] == 1500 and exact['jmcomic']['pageCount'] == 1500 and not exact['jmcomic'].get('overBudget', False), '默认预算允许恰好1500页并公开实际预算')
        self.client.check(over['jmcomic']['maxPages'] == 1500 and over['jmcomic']['overBudget'], '默认预算把1501页目录标记为只读超预算')
        self.client.check(self.client.request('/api/collection/tasks', 'POST', self.task_input(over))[0] == 422 and self.download_count('1021') == 0, '超预算不能创建任务且不会启动图片获取')
        original_body: dict[str, Any] = self.task_input(exact)  # 提交后来源编辑也不能改写预算。
        original: dict[str, Any] = self.client.json('/api/collection/tasks', 'POST', original_body)['task']
        source = self.save_budget(source, 1)
        original = self.wait_collection(original['id'], lambda task: task['state'] == 'failed' or task['importState'] == 'imported', timeout=180)
        self.client.check(original['importState'] == 'imported', '来源改为1页后已受理的1500页任务仍按原预算发布入库')
        _, operation = self.worker_request('/v1/operations/' + original['id'])
        self.client.check(operation['state'] == 'published' and len(operation['files']) == 1500, '真实执行端独立校验并发布全部1500张图片')
        media = self.client.json('/api/items/' + str(original['itemIds'][0]) + '/comic')
        self.client.check(len(media['pages']) == 1500, '目录漫画扫描实际聚合1500页而非仅通过协议计数')
        status, _, payload = self.client.request(media['pages'][-1]['url'])
        self.client.check(status == 200 and len(payload) > 0, '1500页漫画最后一页通过原鉴权图片接口可读')
        self.client.check(self.preview(source, '1001')['jmcomic']['overBudget'], '自定义小预算对后续新预览立即生效')
        self.client.check(self.client.request('/api/collection/tasks', 'POST', self.task_input(exact))[0] == 409, '来源编辑后旧未受理预览不能用于新任务')
        source = self.save_budget(source, 1600)
        self.client.check(not self.preview(source, '1022')['jmcomic'].get('overBudget', False), '前端配置可升至1600页而不被通用文件预算拦截')
        source = self.set_source_enabled(source, False)
        self.client.check(source['jmcomicMaxPages'] == 1600, '旧客户端停用来源时省略字段仍保留自定义1600页')
        source = self.set_source_enabled(source, True)
        self.client.check(source['jmcomicMaxPages'] == 1600, '重新启用来源保留原自定义预算')
        for invalid in (0, -1, 10001, 1.5, '1500', None, True):
            body = {key: source[key] for key in ('kind', 'name', 'enabled', 'rootId', 'path', 'allowPrivate', 'refreshMinutes', 'outputProfile', 'externalUrl', 'revision')}
            body['jmcomicMaxPages'] = invalid
            self.client.check(self.client.request('/api/collection/sources/' + source['id'], 'PATCH', body)[0] == 400, '来源拒绝零负数越界小数字符串null和布尔预算')
        bad_kind: dict[str, Any] = {'kind': 'web', 'name': '无效普通来源预算', 'enabled': True, 'rootId': '', 'path': '', 'allowPrivate': False, 'refreshMinutes': 30, 'outputProfile': 'video', 'externalUrl': '', 'jmcomicMaxPages': 1500}
        self.client.check(self.client.request('/api/collection/sources', 'POST', bad_kind)[0] == 400, '普通网页来源不能接收漫画页面配置')
        for maximum in (1, 10000):
            source = self.save_budget(source, maximum)
            self.client.check(source['jmcomicMaxPages'] == maximum and self.preview(source, '1001')['jmcomic']['maxPages'] == maximum, '配置整数边界1和10000能保存并传至执行端')
        # 失败重试复用旧页数预算，不能随来源后来缩小而降为2页。
        source = self.save_budget(source, 500)
        flag: Path = self.fixture_dir / 'fail-download'  # 仅本次受控1008样例故意失败。
        flag.write_text('controlled first-attempt failure', encoding='utf-8')
        failed, frozen = self.create(source, '1008')
        failed = self.wait_collection(failed['id'], lambda task: task['state'] == 'failed')
        _, before = self.worker_request('/v1/operations/' + failed['id'])
        source = self.save_budget(source, 2)
        flag.unlink()
        self.client.json('/api/collection/tasks/' + failed['id'] + '/actions', 'POST', {'action': 'retry', 'revision': failed['revision']})
        retried = self.wait_collection(failed['id'], lambda task: task['importState'] == 'imported')
        _, after = self.worker_request('/v1/operations/' + failed['id'])
        calls = [json.loads(line) for line in (self.fixture_dir / 'calls.jsonl').read_text(encoding='utf-8').splitlines()]
        downloads = [call for call in calls if call['action'] == 'download' and call['albumId'] == '1008']
        self.client.check(retried['importState'] == 'imported' and before['requestHash'] == after['requestHash'] and all(call['maxFiles'] == 500 for call in downloads), '来源变为2页后失败重试仍保留原500页预算和请求摘要')
        self.client.check(self.client.json('/api/collection/tasks', 'POST', frozen)['task']['id'] == failed['id'], '已接受的原任务请求在来源编辑后仍按同一UUID幂等确认')
        self.stop()
        self.stop_worker()
        self.start_worker()
        self.start()
        self.client.json('/api/login', 'POST', self.credentials)
        restored = next(item for item in self.client.json('/api/collection/sources')['sources'] if item['id'] == source['id'])
        self.client.check(restored['jmcomicMaxPages'] == 2, '应用和worker重启后保留来源自定义预算')
        restored_task = self.client.json('/api/collection/tasks/' + original['id'])['task']
        self.client.check(restored_task['importState'] == 'imported' and restored_task['itemIds'] == original['itemIds'], '重启历史产物复核沿用原1500页预算并保留媒体编号')
        status, _, payload = self.client.request(media['pages'][-1]['url'])
        self.client.check(status == 200 and len(payload) > 0, '来源缩小及双服务重启后1500页成品仍可阅读')
        print(f'漫画页面预算验证通过：{self.client.passed}项；1500张真实样例图片完成发布入库与阅读。', flush=True)


def main() -> None:
    """复用项目隔离验证入口，不连接外部漫画站点。"""
    run_verifier(PageBudgetHarness, 'jmcomic-page-budget')


if __name__ == '__main__':
    from project_env import run_cli

    raise SystemExit(run_cli(main))
