"""以真实应用和执行端验证下载设置即时保存、同任务恢复及历史阅读；上游使用隔离协议样例。"""

from __future__ import annotations

import json
import sqlite3
import sys
import threading
import time
from typing import Any, Callable
import uuid

sys.dont_write_bytecode = True

from verify import Client
from verify_jmcomic import JMComicHarness, main as jmcomic_main


class DownloadSettingsHarness(JMComicHarness):
    """复用真实进程、媒体和受信样例，验证跨层下载运行设置。"""

    def settings(self) -> dict[str, Any]:
        """读取实际执行端确认的配置及安全切换计数。"""
        return self.client.json('/api/collection/settings')

    def save_settings(self, changes: dict[str, int]) -> tuple[dict[str, Any], dict[str, Any]]:
        """使用完整映射和稳定请求编号保存一组运行策略。"""
        current = self.settings()
        values: dict[str, int] = dict(current['values'])  # 完整编辑快照，禁止修改旧请求正文。
        values.update(changes)
        body: dict[str, Any] = {'revision': current['revision'], 'requestId': str(uuid.uuid4()), 'values': values}  # 重试保持同一对象。
        return self.client.json('/api/collection/settings', 'PUT', body), body

    def worker_state(self, task_id: str) -> dict[str, Any]:
        """只读取本次隔离执行端私密状态，用于比对请求摘要和尝试次数。"""
        path = self.worker_root / 'private-state' / (task_id + '.json')
        return json.loads(path.read_text(encoding='utf-8'))

    def wait_operation(self, task_id: str, predicate: Callable[[dict[str, Any]], bool], timeout: float = 30) -> dict[str, Any]:
        """有界轮询同一个原操作，不在未知结果时生成新任务。"""
        deadline: float = time.monotonic() + timeout  # 本次本地验证最长等待。
        last: dict[str, Any] = {}  # 最后一个安全操作DTO。
        while time.monotonic() < deadline:
            status, last = self.worker_request('/v1/operations/' + task_id)
            if status == 200 and predicate(last):
                return last
            time.sleep(.05)
        raise AssertionError('执行端状态未收敛：' + json.dumps(last, ensure_ascii=False))

    def run_jmcomic(self) -> None:
        """验证认证、CAS、幂等、热恢复、取消优先、重启与降低限制后的读取。"""
        source = self.initialize()
        client = self.client
        client.check(Client(self.base).request('/api/collection/settings')[0] == 401, '下载设置查询继续要求管理员会话')
        client.check(self.worker_request('/v1/settings', authenticated=False)[0] == 401, '执行端设置查询要求专用令牌')
        current = self.settings()
        client.check(current['values']['rpcSeconds'] == 90 and current['values']['maxBytes'] == 20971520 and all(field['description'] for field in current['fields']), '实际部署限额和完整中文参数说明可由前端读取')
        client.check(client.request('/api/collection/settings', 'PUT', {'revision': current['revision'], 'requestId': str(uuid.uuid4()), 'values': current['values']}, {'Origin': 'https://foreign.invalid'})[0] == 403, '下载设置修改继续拒绝跨站请求')

        stale_preview = self.preview(source, '1001')

        saved, body = self.save_settings({'jmDefaultPages': 1600, 'jmCataloguePages': 20000, 'directoryEntries': 30001, 'stagingEntries': 60100, 'jmInputBytes': 262144, 'rpcSeconds': 120, 'maxBytes': 32 << 20})
        replay = client.json('/api/collection/settings', 'PUT', body)
        client.check(replay['revision'] == saved['revision'] and replay['values'] == saved['values'], '相同原请求重试返回同一保存结果')
        altered = dict(body, values=dict(body['values'], monitorMS=600))
        client.check(client.request('/api/collection/settings', 'PUT', altered)[0] == 409, '相同请求编号不能保存不同设置')
        stale = dict(body, requestId=str(uuid.uuid4()))
        client.check(client.request('/api/collection/settings', 'PUT', stale)[0] == 409, '旧修订保存返回明确冲突')
        invalid = dict(body, revision=saved['revision'], requestId=str(uuid.uuid4()), values=dict(saved['values'], rpcSeconds=1))
        client.check(client.request('/api/collection/settings', 'PUT', invalid)[0] == 400 and self.settings()['revision'] == saved['revision'], '关联时限冲突被拒绝且保留原设置')
        fresh = self.source('jmcomic', '运行默认预算来源')
        client.check(fresh['jmcomicMaxPages'] == 1600, '后续新来源立即使用可调默认页数')
        caps = client.json('/api/collection/capabilities')
        client.check(caps['downloadLimits'] == saved['values'] and caps['settingsRevision'] == saved['revision'], '能力接口返回实际当前限制和修订')
        expired_body = {'requestId': str(uuid.uuid4()), 'previewId': stale_preview['id'], 'contentType': 'comic', 'createLibrary': True, 'libraryId': 0}
        client.check(client.request('/api/collection/tasks', 'POST', expired_body)[0] == 409, '设置变化后的未受理旧预览要求重新确认')

        query_result: list[tuple[int, dict[str, Any]]] = []  # 独立旧策略查询的实际HTTP结果。

        def old_query() -> None:
            """启动受控慢查询，验证保存时真正停止旧策略进程。"""
            query_result.append(self.worker_request('/v1/jmcomic/search', 'POST', {'query': 'slow', 'page': 1}))

        thread: threading.Thread = threading.Thread(target=old_query)
        thread.start()
        deadline: float = time.monotonic() + 10
        while time.monotonic() < deadline:
            calls: list[dict[str, Any]] = [json.loads(line) for line in (self.fixture_dir / 'calls.jsonl').read_text(encoding='utf-8').splitlines() if line]
            if any(call['action'] == 'search' for call in calls):
                break
            time.sleep(.02)
        self.save_settings({'monitorMS': 550})
        thread.join(timeout=2)
        client.check(not thread.is_alive() and len(query_result) == 1 and query_result[0][0] == 502, '保存运行设置取消正在执行的旧策略查询，后续请求读取新快照')

        task, accepted = self.create(source, '1010')
        initial = self.wait_operation(task['id'], lambda op: op['state'] == 'running' and op.get('jmcomicProgress', {}).get('completedPages', 0) > 0)
        original = self.worker_state(task['id'])
        switched, _ = self.save_settings({'maxBytes': 40 << 20, 'jmImageConcurrent': 2})
        resumed = self.wait_operation(task['id'], lambda op: op.get('executionBudget', {}).get('revision') == switched['revision'])
        complete = self.wait_collection(task['id'], lambda item: item['importState'] == 'imported' or item['state'] == 'failed')
        client.check(complete['importState'] == 'imported', '运行中修改设置后同一漫画任务安全恢复并完成发布入库')
        final = self.worker_state(task['id'])
        client.check(initial['id'] == resumed['id'] == complete['id'] and initial['requestHash'] == resumed['requestHash'] == final['operation']['requestHash'] and original['request'] == final['request'], '热更新保留同一操作编号、原请求和摘要')
        client.check(final['attempts'] == original['attempts'] and final.get('runtimeResumes', 0) >= 1 and self.download_count('1010') >= 2, '设置切换实际重启自有执行且不消耗用户尝试次数')
        with sqlite3.connect(self.root / 'data/library.db') as database:
            plan = json.loads(database.execute('SELECT plan FROM collection_tasks WHERE id=?', (task['id'],)).fetchone()[0])
        client.check(plan['executionBudget']['revision'] == switched['revision'] and plan['executionBudget']['maxBytes'] == 40 << 20, '应用保存与原请求分离的实际执行预算')
        self.verify_reader(complete, expected_pages=8)
        client.check(client.json('/api/collection/tasks', 'POST', accepted)['task']['id'] == task['id'], '热更新后已受理原请求仍按原UUID幂等确认')

        lowered, _ = self.save_settings({'jmCataloguePages': 1, 'jmDefaultPages': 1, 'maxBytes': 1 << 20, 'maxFiles': 1})
        original_request = dict(original['request'], id=task['id'])
        status, replayed_operation = self.worker_request('/v1/operations', 'POST', original_request)
        client.check(status == 200 and replayed_operation['id'] == task['id'] and replayed_operation['requestHash'] == initial['requestHash'], '降低设置后执行端仍先按原编号确认已受理操作')
        client.check(client.request('/api/collection/previews', 'POST', {'sourceId': source['id'], 'albumId': '1001'})[0] == 422, '降低整本目录限制立即拒绝后续新预览')
        self.verify_reader(complete, expected_pages=8)
        client.check(self.settings()['revision'] == lowered['revision'], '降低设置不回退当前保存修订')
        self.save_settings({'jmCataloguePages': 20000, 'jmDefaultPages': 1600, 'maxBytes': 32 << 20, 'maxFiles': 100})

        canceled, _ = self.create(source, '1009')
        before_cancel = self.wait_operation(canceled['id'], lambda op: op['state'] == 'running')
        cancel_settings, switched_body = self.save_settings({'monitorMS': 600})
        self.wait_operation(canceled['id'], lambda op: op['state'] == 'running' and op.get('executionBudget', {}).get('revision') == cancel_settings['revision'])
        status = 409
        for _ in range(10):
            detail = client.json('/api/collection/tasks/' + canceled['id'])['task']
            status, _, _ = client.request('/api/collection/tasks/' + canceled['id'] + '/actions', 'POST', {'action': 'cancel', 'revision': detail['revision']})
            if status == 202:
                break
            client.check(status == 409, '取消与预算保存的修订竞争只要求读取后重试')
        stopped = self.wait_operation(canceled['id'], lambda op: op['state'] == 'canceled')
        time.sleep(.3)
        after_cancel = self.worker_request('/v1/operations/' + canceled['id'])[1]
        client.check(status == 202 and stopped['state'] == after_cancel['state'] == 'canceled' and stopped['requestHash'] == before_cancel['requestHash'] and not (self.worker_root / 'complete' / canceled['id']).exists(), '设置切换后取消原任务优先且不会自动恢复或发布')
        self.wait_collection(canceled['id'], lambda item: item['state'] == 'canceled')

        self.save_settings({'maxOperations': 1})
        status, replayed_operation = self.worker_request('/v1/operations', 'POST', original_request)
        client.check(status == 200 and replayed_operation['id'] == task['id'], '任务记录超过调低容量后仍可按原编号确认已有结果')
        status, rejected = self.worker_request('/v1/operations', 'POST', dict(original_request, id=str(uuid.uuid4())))
        client.check(status == 409 and '任务记录' in rejected.get('error', ''), '获取任务记录容量可由前端设置并立即阻止新任务准入')

        persisted = self.settings()
        self.stop()
        self.stop_worker()
        self.start_worker()
        self.start()
        client.json('/api/login', 'POST', self.credentials)
        restored = self.settings()
        client.check(restored['revision'] == persisted['revision'] and restored['values'] == persisted['values'] and restored['instanceId'] == persisted['instanceId'], '应用与执行端重启保留真实设置和执行端身份')
        self.verify_reader(client.json('/api/collection/tasks/' + complete['id'])['task'], expected_pages=8)
        client.check(client.json('/api/collection/settings', 'PUT', switched_body)['revision'] == restored['revision'], '重启后原保存请求仍可幂等对账')
        evidence = {'realApplication': True, 'realWorker': True, 'upstreamProtocolFixture': True, 'pythonBridgeExecuted': False, 'realSiteSearch': False, 'realSiteDownload': False, 'hotResumeSameTask': True, 'attemptsPreserved': True, 'cancellationPriority': True, 'publishedBudgetPreserved': True, 'settingsSurviveRestart': True, 'assertions': client.passed}
        (self.root / 'download-settings-evidence.json').write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding='utf-8')

        print(f'下载运行设置隔离验证通过：{client.passed}项；真实应用与worker、固定图片协议样例，未访问真实站点。', flush=True)


def main() -> None:
    """仅创建仓库内全新隔离根，沿用已有真实服务验证入口。"""
    jmcomic_main(DownloadSettingsHarness, 'download-settings')


if __name__ == '__main__':
    from project_env import run_cli

    raise SystemExit(run_cli(main))
