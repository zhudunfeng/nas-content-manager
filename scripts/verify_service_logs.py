"""以隔离真实应用和执行端验证聚合日志、请求trace与页面查询，单列受控展示夹具。"""

from __future__ import annotations

import sys

if __name__ == '__main__':
    sys.dont_write_bytecode = True

import argparse
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import http.client
import json
from pathlib import Path
import re
import secrets
import shutil
import time
import traceback
from typing import Any
import urllib.request
from urllib.parse import urlencode, urlsplit

from playwright.sync_api import Browser, Locator, Page, Request, Route, expect, sync_playwright

from verify import Client, generate_password
from verify_account import AccountHarness
from verify_account_browser import AccountBrowserChecks, frontend_identity
from verify_baseline import Blocked, OwnedProcess, clean_environment, file_identity, new_run_root, reserve_port, wait_ready, write_json

SETTINGS_ROUTE: str = '/api/logs/settings'  # 固定管理员配置接口。
DEFAULT_SETTINGS: dict[str, Any] = {  # 无自定义配置时服务端应提供的默认值。
    'suppressPolling': True, 'includeCollectionWorker': True, 'includeEngineHelper': True, 'excludedRoutes': [], 'includedPollingRoutes': [],
}


class LogHarness(AccountHarness):
    """复用账号基线的进程树所有权，同时管理一个实际采集执行端。"""

    def __init__(self, binary: Path, worker_binary: Path, root: Path) -> None:
        """准备仅本轮使用的日志、令牌和共享目录，不继承真实服务配置。"""
        super().__init__(binary, root, [])
        self.worker_binary: Path = worker_binary  # 本次构建的真实执行端。
        self.worker: OwnedProcess | None = None  # 当前独占执行端进程树。
        self.worker_root: Path = root / 'worker-data'  # 专属执行端持久目录。
        self.token_file: Path = root / 'private' / 'worker-token'  # 仅本轮Bearer文件，不写证据正文。
        self.worker_base: str = ''  # 当前回环执行端地址，仅内存使用。
        self.worker_starts: int = 0  # 保留重启前后的独立脱敏输出。
        self.token_file.parent.mkdir()

    def start_worker(self) -> None:
        """启动实际worker，确认自有进程存活并有界等待健康响应。"""
        if self.worker is not None:
            raise RuntimeError('执行端已启动')
        listener = reserve_port(0)
        port: int = int(listener.getsockname()[1])
        self.worker_base = 'http://127.0.0.1:' + str(port)
        environment: dict[str, str] = clean_environment()
        missing: str = str(self.root / 'missing-tools' / 'unavailable.exe')
        environment.update({
            'NAS_COLLECTION_WORKER_ADDR': '127.0.0.1:' + str(port),  # 仅本轮回环监听。
            'NAS_COLLECTION_WORKER_DATA_DIR': str(self.worker_root),  # 日志和操作只写本轮目录。
            'NAS_COLLECTION_WORKER_TOKEN_FILE': str(self.token_file),  # 执行端首次创建隔离令牌。
            'NAS_COLLECTION_WORKER_MIN_FREE_MB': '0',  # 小夹具无需生产磁盘预留。
            'NAS_COLLECTION_WORKER_YTDLP': missing,  # 不调用任何外部下载程序。
            'NAS_COLLECTION_WORKER_RCLONE': missing,  # 不访问远程来源。
            'NAS_COLLECTION_WORKER_FFMPEG': missing,  # 此专项不处理媒体。
        })
        self.worker_starts += 1
        try:
            listener.close()
            self.worker = OwnedProcess([str(self.worker_binary)], environment, self.root / 'logs' / ('worker-' + str(self.worker_starts) + '.log'))
            deadline: float = time.monotonic() + 25
            while time.monotonic() < deadline:
                if self.worker.process.poll() is not None:
                    raise AssertionError('自有执行端提前退出')
                try:
                    code, _, body = self.worker_client().request('/healthz')
                    if code == 200 and json.loads(body).get('ok') is True and self.token_file.is_file():
                        return
                except OSError:
                    pass
                time.sleep(0.1)
            raise AssertionError('执行端未在预算内就绪')
        finally:
            listener.close()

    def worker_client(self) -> Client:
        """创建无代理的执行端客户端，认证只在请求处显式附加。"""
        client: Client = Client(self.worker_base)
        client.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        return client

    def worker_headers(self) -> dict[str, str]:
        """只在内存读取隔离令牌，禁止输出其原值。"""
        return {'Authorization': 'Bearer ' + self.token_file.read_text(encoding='utf-8').strip()}

    def stop_worker(self) -> None:
        """回收本轮执行端进程树并等待输出排空。"""
        if self.worker is not None:
            owned, self.worker = self.worker, None
            owned.stop()

    def start(self) -> None:
        """启动指向本轮worker的实际NAS，并验证数据库与随机静态探针归属。"""
        if self.owned is not None:
            raise RuntimeError('主应用已启动')
        listener = reserve_port(0)
        port: int = int(listener.getsockname()[1])
        self.client.base = 'http://127.0.0.1:' + str(port)
        environment: dict[str, str] = clean_environment()
        environment.update({
            'NAS_ADDR': '127.0.0.1:' + str(port),  # 仅本轮回环实例。
            'NAS_DATA_DIR': str(self.root / 'data'),  # 独立数据库和安全journal。
            'NAS_MEDIA_ROOTS': str(self.root / 'media'),  # 只授权本轮样例目录。
            'NAS_WEB_DIR': str(self.root / 'web'),  # 实际生产前端副本。
            'NAS_SCAN_INTERVAL_MINUTES': '60',  # 不启动高频扫描。
            'NAS_MIN_FREE_MB': '0',  # 隔离小夹具磁盘预算。
            'NAS_COOKIE_SECURE': 'false',  # 仅回环HTTP使用普通Cookie。
            'NAS_DOWNLOAD_MODE': 'disabled',  # 不连接真实下载器。
            'NAS_TORRENT_SEARCH_MODE': 'disabled',  # 不查询公网索引。
            'NAS_COLLECTION_WORKER_URL': self.worker_base,  # 实际本轮执行端。
            'NAS_COLLECTION_WORKER_TOKEN_FILE': str(self.token_file),  # 仅内存读取认证。
            'NAS_COLLECTION_READ_ROOT': str(self.worker_root),  # 本轮已创建的共享映射。
            'NAS_COLLECTION_WORKER_ALLOW_HTTP': 'true',  # 显式允许回环HTTP。
        })
        self.starts += 1
        try:
            listener.close()
            self.owned = OwnedProcess([str(self.binary)], environment, self.root / 'logs' / ('application-' + str(self.starts) + '.log'))
            wait_ready(self.owned, self.client.base, self.marker, self.challenge, 25)
        finally:
            listener.close()


class LogChecks(AccountBrowserChecks):
    """对真实日志链路和界面夹具分别记账，只输出固定安全断言。"""

    def __init__(self, harness: LogHarness, root: Path, password: str) -> None:
        """绑定运行根与内存凭据，准备结果及失败定位。"""
        super().__init__(harness, root, password)
        self.harness: LogHarness = harness  # 当前独占应用及执行端。
        self.username: str = 'logs-admin'  # 本轮公开管理员名称。
        self.viewer_password: str = generate_password()  # 隔离成员密码只留内存。
        self.secrets.append(self.viewer_password)
        self.failure_assertion: str | None = None  # 只记录固定失败断言，不保存原始异常。
        self.target_trace: str = secrets.token_hex(16)  # 实际应用到执行端链路关联标识。
        self.snapshot: dict[str, Any] = {}  # 用于后续展示边界夹具的真实结果基线。
        self.log_requests: list[str] = []  # 只记录监控查询请求方法，不保存查询正文。

    def check(self, condition: bool, label: str, kind: str = 'real-api') -> None:
        """记录已完成断言，失败时保留固定标签帮助定位。"""
        if not condition:
            self.failure_assertion = label
        super().check(condition, label, kind)

    def trace_response(self, response: tuple[int, Any, bytes], expected: int, label: str, trace: str = '') -> dict[str, Any]:
        """验证JSON对象响应状态与头/正文trace一致，不输出正文。"""
        code, headers, body = response
        data: dict[str, Any] = json.loads(body)
        identity: str = headers.get('X-Trace-ID', '')
        self.check(code == expected and bool(re.fullmatch(r'[0-9a-f]{32}', identity)) and identity != '0' * 32 and data.get('traceId') == identity and (not trace or identity == trace), label)
        return data

    def query(self, **parameters: str) -> dict[str, Any]:
        """从真实聚合接口有界读取结果，不持久化原始日志内容。"""
        code, headers, body = self.harness.client.request('/api/logs?' + urlencode(parameters))
        if code != 200 or len(body) > 1024 * 1024:
            raise AssertionError('实际日志查询未返回有界成功结果')
        result: dict[str, Any] = json.loads(body)
        if result.get('traceId') != headers.get('X-Trace-ID'):
            raise AssertionError('日志查询响应trace不一致')
        return result

    def settings(self, update: dict[str, Any] | None = None) -> dict[str, Any]:
        """返回可编辑的配置，保留服务端发布的路由清单作为单独只读协议。"""
        method: str = 'GET' if update is None else 'PUT'
        result: dict[str, Any] = self.harness.client.json(SETTINGS_ROUTE, method, update)
        result.pop('pollingRoutes')
        return result

    def default_polling_checks(self, anonymous: Client) -> None:
        """核对默认写入规则和可诊断的拒绝，再打开轮询日志用于原追踪回归。"""
        client: Client = self.harness.client
        self.trace_response(anonymous.request(SETTINGS_ROUTE), 401, '匿名用户无法读取日志配置')
        config: dict[str, Any] = self.settings()
        self.check(config == {**DEFAULT_SETTINGS, 'revision': 'initial'}, '无配置文件时启用默认轮询降噪与两个固定远端来源')
        catalogue: set[tuple[str, str]] = {(route['source'], route['path']) for route in client.json(SETTINGS_ROUTE)['pollingRoutes']}
        self.check({('nas', '/api/jobs'), ('nas', '/api/content-tasks'), ('collection-worker', '/v1/capabilities'), ('engine-helper', '/v1/logs')}.issubset(catalogue), '配置发布三个固定服务的内置轮询路由清单')
        for route in ('/api/jobs', '/api/downloads/status', '/api/collection/tasks', '/api/capabilities', '/api/content-tasks', '/api/logs'):
            code, headers, _ = client.request(route, headers={'X-Qiku-Log-Polling': 'include'})
            self.check(code == 200 and not any(row['message'] == 'HTTP请求已完成' for row in self.query(traceId=headers['X-Trace-ID'])['entries']), '默认不写入成功轮询完成日志：' + route)
        code, headers, body = client.request('/healthz', 'HEAD')
        self.check(code == 200 and body == b'' and not self.query(traceId=headers['X-Trace-ID'])['entries'], '默认屏蔽健康探测 HEAD 完成日志并保留追踪响应头')
        failed: dict[str, Any] = self.trace_response(anonymous.request('/api/jobs'), 401, '轮询鉴权失败仍返回同一追踪标识')
        self.check(any(row['fields'].get('status') == '401' for row in self.query(traceId=failed['traceId'])['entries']), '轮询鉴权失败仍记录普通查询可见的完成日志')
        worker: Client = self.harness.worker_client()
        _, headers, _ = worker.request('/healthz', headers={'X-Qiku-Log-Polling': 'include'})
        self.check(not self.query(source='collection-worker', traceId=headers['X-Trace-ID'])['entries'], '匿名健康探测不能请求执行端恢复轮询日志')
        saved: dict[str, Any] = self.settings({**config, 'suppressPolling': False})
        self.check(not saved['suppressPolling'] and saved['revision'] != config['revision'], '运行期关闭内置屏蔽即保存新版本')

    def settings_checks(self) -> None:
        """验证设置变更、旧轮询记录、自定义路由、版本比较及写入失败回退。"""
        self.stage = '日志动态配置'
        client: Client = self.harness.client
        config: dict[str, Any] = self.settings()
        for bad in (['/api/stats?limit=1'], ['/api/*'], ['/api/stats', '/api/stats'], ['https://invalid.example/api/stats'], ['/api/test/' + 'x' * 120], ['/api/item' + str(index) for index in range(33)], None):
            self.trace_response(client.request(SETTINGS_ROUTE, 'PUT', {**config, 'excludedRoutes': bad}), 400, '额外过滤规则严格限制路径模板、唯一性与大小')
        self.trace_response(client.request(SETTINGS_ROUTE, 'PUT', {key: value for key, value in config.items() if key != 'suppressPolling'}), 400, '不完整设置不能隐式改变默认开关')
        self.trace_response(client.request(SETTINGS_ROUTE, 'PUT', {**config, 'includedPollingRoutes': ['nas:/api/unknown']}), 400, '逐项恢复记录仅接受服务端发布的内置路由')
        previous: dict[str, Any] = self.settings({**config, 'suppressPolling': True, 'excludedRoutes': ['/api/stats', '/api/items/{id}']})
        self.trace_response(client.request(SETTINGS_ROUTE, 'PUT', config), 409, '先读取的设置版本无法覆盖已保存的新版本')
        for source, path in (('nas', 'GET /api/monitor'), ('collection-worker', 'GET /v1/capabilities')):
            hidden: dict[str, Any] = self.query(source=source, level='info', q=path, limit='1')
            self.check(not hidden['entries'] and not hidden['truncated'], '内置历史过滤在来源限额前执行：' + source)
        self.check({'nas', 'collection-worker'}.issubset({row['source'] for row in self.query(traceId=self.target_trace)['entries']}), '精确Trace查询仍可读取此前实际留存的成功轮询日志')
        _, headers, _ = client.request('/api/stats?keep=yes')
        self.check(not self.query(traceId=headers['X-Trace-ID'])['entries'], '自定义成功查询模板按匹配路由执行且不受查询参数干扰')
        _, headers, _ = client.request('/api/items/987654321')
        self.check(any(row['fields'].get('status') == '404' for row in self.query(traceId=headers['X-Trace-ID'])['entries']), '自定义参数路由仍保留失败请求完成日志')
        selected: dict[str, Any] = self.settings({**previous, 'includedPollingRoutes': ['nas:/api/jobs', 'collection-worker:/v1/capabilities']})
        _, headers, _ = client.request('/api/jobs')
        self.check(any(row['fields'].get('route') == 'GET /api/jobs' for row in self.query(traceId=headers['X-Trace-ID'])['entries']), '仅恢复配置中单独选中的主服务轮询接口')
        _, headers, _ = client.request('/api/collection/capabilities')
        routes: set[str] = {row['fields'].get('route', '') for row in self.query(traceId=headers['X-Trace-ID'])['entries']}
        self.check('GET /v1/capabilities' in routes and 'GET /api/collection/capabilities' not in routes and 'GET /v1/probe' not in routes, '执行端与主服务可独立恢复单条轮询路由')
        self.check(bool(self.query(source='collection-worker', level='info', q='GET /v1/capabilities', limit='1')['entries']), '单条执行端规则在聚合查询中也即时生效')
        hidden_worker: dict[str, Any] = self.settings({**selected, 'includeCollectionWorker': False})
        source_result: dict[str, Any] = self.query(source='collection-worker', traceId=self.target_trace)
        self.check(not source_result['entries'] and any(row['id'] == 'collection-worker' and row['state'] == 'disabled' for row in source_result['sources']), '关闭执行端聚合后显式标记停用且不返回其记录')
        settings_file: Path = self.harness.root / 'data/service-log-settings.json'
        prior_file: Path = settings_file.with_suffix('.fixture-old')
        settings_file.rename(prior_file)
        try:
            settings_file.mkdir()
            self.trace_response(client.request(SETTINGS_ROUTE, 'PUT', {**hidden_worker, 'suppressPolling': False}), 503, '持久化受阻时明确拒绝保存')
            self.check(self.settings() == hidden_worker, '持久化失败保留原运行配置与版本')
        finally:
            if settings_file.is_dir():
                settings_file.rmdir()
            prior_file.rename(settings_file)

    def api_checks(self) -> None:
        """验证实际HTTP权限、trace传播、筛选、未知路径及安全日志范围。"""
        self.stage = '真实日志与trace接口'
        anonymous: Client = Client(self.harness.client.base)
        anonymous.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        self.trace_response(anonymous.request('/api/logs'), 401, '匿名日志查询401且错误头与正文具有同一traceId')
        self.trace_response(self.harness.client.request('/healthz'), 200, '健康请求自动生成trace并出现在头与对象返回值')
        self.default_polling_checks(anonymous)
        self.trace_response(self.harness.client.request('/api/monitor', headers={'X-Trace-ID': self.target_trace}), 200, '管理员监控接受规范请求头并返回同一traceId', self.target_trace)
        self.snapshot = self.query(traceId=self.target_trace, limit='200')
        entries: list[dict[str, Any]] = self.snapshot['entries']
        self.check({'nas', 'collection-worker'}.issubset({row['source'] for row in entries}) and all(row['traceId'] == self.target_trace for row in entries), '同一trace查询串联真实NAS与执行端两类服务日志')
        self.check(any(row['source'] == 'nas' and row['fields'].get('status') == '200' for row in entries), '请求完成日志携带实际HTTP状态码')
        self.check(any(row['source'] == 'nas' and row['fields'].get('route') == 'GET /api/monitor' for row in entries) and any(row['source'] == 'collection-worker' and row['fields'].get('route') == 'GET /v1/capabilities' for row in entries), '跨服务完成记录保留匹配路由模板')
        all_logs: dict[str, Any] = self.query(limit='200')
        self.check(set(row['id'] for row in all_logs['sources']) == {'nas', 'collection-worker', 'engine-helper'}, '聚合返回三个固定来源的范围与可用性')
        self.check(all_logs['entries'] == sorted(all_logs['entries'], key=lambda row: row['time'], reverse=True) or all(datetime.fromisoformat(a['time'].replace('Z', '+00:00')) >= datetime.fromisoformat(b['time'].replace('Z', '+00:00')) for a, b in zip(all_logs['entries'], all_logs['entries'][1:])), '多服务结果按真实时间最新优先排列')
        self.check(all(row['source'] == 'nas' for row in self.query(source='nas')['entries']), '指定来源只返回该服务日志')
        self.check(all(row['level'] == 'info' for row in self.query(level='info')['entries']), '日志级别按精确值筛选')
        self.check(not self.query(q='不存在的日志关键词-' + secrets.token_hex(8))['entries'], '无匹配关键词返回真实空数组')
        self.check(bool(self.query(q='HTTP请求已完成')['entries']) and not self.query(q='.*HTTP请求.*')['entries'], '中文关键词可匹配且正则字符仅按字面查询')
        self.check(len(self.query(limit='1')['entries']) == 1 and self.query(limit='1')['truncated'], '结果条数上限与截断说明有效')
        future: str = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
        self.check(not self.query(since=future)['entries'], '时间范围筛选不包含范围外的记录')
        for query in ('source=foreign', 'level=fatal', 'limit=0', 'limit=201', 'limit=1&limit=2', 'unexpected=1', 'traceId=invalid', 'traceId=' + '0' * 32, 'since=invalid', 'since=2026-12-23T00%3A00%3A00Z&until=2026-12-22T00%3A00%3A00Z', 'q=' + 'x' * 201):
            self.trace_response(self.harness.client.request('/api/logs?' + query), 400, '非法日志查询参数被拒绝并仍返回有效traceId')
        invalid: dict[str, Any] = self.trace_response(self.harness.client.request('/healthz', headers={'X-Trace-ID': 'not-a-trace'}), 200, '无效trace请求头被规范化为新标识')
        self.check(invalid['traceId'] != self.target_trace, '独立请求使用独立关联标识')
        parsed = urlsplit(self.harness.client.base)
        connection = http.client.HTTPConnection(parsed.hostname, parsed.port, timeout=5)
        try:
            connection.putrequest('GET', '/healthz')
            connection.putheader('X-Trace-ID', self.target_trace)
            connection.putheader('X-Trace-ID', '1' * 32)
            connection.endheaders()
            response = connection.getresponse()
            body: bytes = response.read(65536)
            self.check(response.status == 200 and response.getheader('X-Trace-ID') not in (self.target_trace, '1' * 32) and json.loads(body)['traceId'] == response.getheader('X-Trace-ID'), '重复trace头不被信任且头正文重新一致')
        finally:
            connection.close()
        worker: Client = self.harness.worker_client()
        self.trace_response(worker.request('/v1/logs'), 401, '执行端日志继续要求专用令牌且错误具有traceId')
        auth: dict[str, str] = self.harness.worker_headers()
        self.secrets.append(auth['Authorization'].removeprefix('Bearer '))
        self.trace_response(worker.request('/v1/capabilities', headers=auth), 200, '执行端能力对象包含traceId且协议仍可读取')
        code, headers, body = worker.request('/v1/operations', headers=auth)
        self.check(code == 200 and isinstance(json.loads(body), list) and bool(re.fullmatch(r'[0-9a-f]{32}', headers.get('X-Trace-ID', ''))), '遗留执行端顶层数组保持原形状并用响应头携带trace')
        created: dict[str, Any] = self.harness.client.json('/api/users', 'POST', {'username': 'logs-viewer', 'password': self.viewer_password, 'role': 'viewer', 'libraryIds': []})
        self.check(created['user']['role'] == 'viewer', '真实创建只读成员用于权限验收')
        viewer: Client = Client(self.harness.client.base)
        viewer.json('/api/login', 'POST', {'username': 'logs-viewer', 'password': self.viewer_password})
        self.trace_response(viewer.request('/api/logs'), 403, '成员日志查询403且错误响应有traceId')
        self.trace_response(viewer.request(SETTINGS_ROUTE), 403, '只读成员不能读取日志配置')
        self.trace_response(viewer.request(SETTINGS_ROUTE, 'PUT', DEFAULT_SETTINGS), 403, '只读成员不能修改日志配置')
        self.trace_response(self.harness.client.request('/api/logs', headers={'X-Qiku-User-ID': '999999'}), 401, '日志查询保留账号绑定拒绝')
        self.trace_response(self.harness.client.request('/api/logout', 'POST', {}, headers={'Origin': 'https://invalid.example'}), 403, '跨站写请求在业务前拒绝且头正文具有trace')
        marker: str = 'PrivateCanary-' + secrets.token_hex(16)
        self.secrets.append(marker)
        self.trace_response(self.harness.client.request('/api/not-found-' + marker + '?password=' + marker, headers={'Authorization': 'Bearer ' + marker, 'User-Agent': marker}), 404, '未知路径安全拒绝且依然提供trace')
        safe: str = json.dumps(self.query(limit='200'), ensure_ascii=False)
        self.no_secrets(safe, '聚合日志不包含凭据、原始查询参数或未知路径中的秘密', 'real-api')
        for path in (self.harness.root / 'data/service-logs').glob('*'):
            if path.is_file():
                self.no_secrets(path.read_text(encoding='utf-8'), '真实持久journal只保存安全日志', 'real-api')
        self.check(self.harness.client.request('/' + self.harness.marker)[2] == self.harness.challenge, '静态二进制探针字节未受trace返回值修改影响')
        code, headers, body = self.harness.client.request('/' + self.harness.marker, headers={'Range': 'bytes=2-9'})
        self.check(code == 206 and body == self.harness.challenge[2:10] and bool(re.fullmatch(r'[0-9a-f]{32}', headers.get('X-Trace-ID', ''))), '真实Range保留206与原始字节并返回trace头')
        code, headers, body = self.harness.client.request('/healthz', 'HEAD')
        self.check(code == 200 and body == b'' and bool(re.fullmatch(r'[0-9a-f]{32}', headers.get('X-Trace-ID', ''))), '真实HEAD保留空正文并返回trace头')

    def persistence_checks(self) -> None:
        """真实重启确认有限journal恢复，并验证执行端离线的局部失败。"""
        self.stage = '日志持久化与局部故障'
        prior: dict[str, Any] = self.settings()
        self.harness.stop()
        self.harness.start()
        self.check(self.settings() == prior, '实际主服务重启后恢复自定义过滤与来源设置')
        self.settings({**DEFAULT_SETTINGS, 'revision': prior['revision']})
        self.check(any(row['traceId'] == self.target_trace and row['source'] == 'nas' for row in self.query(source='nas', traceId=self.target_trace)['entries']), '实际主服务重启后仍可查询此前有限日志')
        self.harness.stop_worker()
        partial: dict[str, Any] = self.query(limit='200')
        self.check(any(row['id'] == 'collection-worker' and row['state'] == 'unavailable' for row in partial['sources']) and any(row['source'] == 'nas' for row in partial['entries']), '真实执行端离线保留主服务日志并标明部分来源不可用')
        self.harness.start_worker()
        self.check(any(row['traceId'] == self.target_trace for row in json.loads(self.harness.worker_client().request('/v1/logs?' + urlencode({'traceId': self.target_trace}), headers=self.harness.worker_headers())[2])['entries']), '执行端实际重启后恢复其有限日志历史')
        # worker重启使用新回环端口，主服务按新的固定配置重启而非修改真实环境。
        self.harness.stop()
        self.harness.start()

    def observe_request(self, request: Request) -> None:
        """只记录日志接口请求方法，不保存可能含筛选秘密的地址。"""
        if urlsplit(request.url).path == '/api/logs':
            self.log_requests.append(request.method)

    def logs(self, page: Page) -> Locator:
        """通过实际导航哈希进入管理员日志区域。"""
        page.evaluate("location.hash = '#logs'")
        section: Locator = page.locator('section[aria-labelledby="service-logs-title"]')
        expect(section).to_be_visible()
        return section

    def browser_checks(self, browser: Browser) -> None:
        """验证实际登录、查询交互、布局与取消边界，明确区分注入响应。"""
        self.stage = '真实日志浏览器'
        context = browser.new_context(viewport={'width': 1440, 'height': 960})
        try:
            page: Page = context.new_page()
            self.observe(page)
            page.on('request', self.observe_request)
            self.login(page, self.password)
            section: Locator = self.logs(page)
            expect(section.get_by_role('button', name='查询日志', exact=True)).to_be_enabled()
            expect(section.locator('[data-log-id]').first).to_be_visible()
            self.check(section.is_visible(), '真实管理员可进入有实际日志的查询页', 'real-browser')
            system_nav: Locator = page.get_by_role('navigation', name='系统管理', exact=True)
            system_nav.get_by_role('button', name='服务日志', exact=True).click()
            self.check(section.is_visible(), '桌面导航提供管理员服务日志入口', 'real-browser')
            for theme in ('light', 'dark'):
                if page.locator('html').get_attribute('data-theme') != theme:
                    page.get_by_role('button', name='切换到' + ('浅色' if theme == 'light' else '深色') + '主题', exact=True).click()
                for width in (375, 768, 1024, 1440):
                    page.set_viewport_size({'width': width, 'height': 960})
                    page.evaluate('() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))')
                    geometry: dict[str, Any] = page.evaluate('''() => ({width:innerWidth,scroll:document.documentElement.scrollWidth,small:[...document.querySelectorAll('section[aria-labelledby="service-logs-title"] button')].filter(node=>{const r=node.getBoundingClientRect();return r.width>0&&(r.width<43.5||r.height<43.5)}).length})''')
                    self.check(geometry['scroll'] <= geometry['width'] + 1 and geometry['small'] == 0, str(width) + 'px ' + theme + '日志页无横向溢出且按钮至少44px', 'real-browser')
                    screenshot: str = 'logs-' + theme + '-' + str(width) + '.png'
                    page.screenshot(path=str(self.root / screenshot), full_page=True)
                    self.screenshots.append(screenshot)
            page.set_viewport_size({'width': 375, 'height': 960})
            page.get_by_role('button', name='更多内容与管理', exact=True).click()
            page.get_by_role('dialog').get_by_role('button', name='服务日志', exact=True).click()
            self.check(page.get_by_role('dialog').count() == 0 and section.is_visible(), '手机更多菜单可进入日志查询', 'real-browser')
            self.browser_settings_checks(page, section)
            page.set_viewport_size({'width': 1440, 'height': 960})
            trace_input: Locator = section.get_by_label('Trace ID', exact=True)
            trace_input.fill(self.target_trace)
            with page.expect_response(lambda response: urlsplit(response.url).path == '/api/logs') as pending:
                section.get_by_role('button', name='查询日志', exact=True).click()
            response_trace: str = pending.value.headers.get('x-trace-id', '')
            request_trace: str = pending.value.request.headers.get('x-trace-id', '')
            self.check(bool(re.fullmatch(r'[0-9a-f]{32}', request_trace)) and response_trace == request_trace and pending.value.json()['traceId'] == response_trace, '浏览器真实请求头、响应头和JSON返回值的trace一致', 'real-browser')
            expect(section.locator('[data-log-id]').first).to_be_visible()
            self.check(all(node.get_by_role('button', name='查询 Trace ID ' + self.target_trace, exact=True).count() == 1 for node in section.locator('[data-log-id]').all()), '页面trace筛选只展示实际关联请求日志', 'real-browser')
            section.get_by_role('button', name='重置筛选', exact=True).click()
            expect(trace_input).to_have_value('')
            expect(section.get_by_role('button', name='刷新日志', exact=True)).to_be_enabled()
            self.refresh_checks(page, section)
            self.fixture_checks(page, section)
            self.member_checks(browser)
            self.remember_database_secrets()
            self.check(self.page_error_count == 0 and not self.console_overflow, '真实日志页面与受控夹具无未处理脚本异常', 'real-browser')
            self.no_secrets('\n'.join(self.console), '日志页面控制台不包含已知凭据', 'real-browser')
            self.no_secrets(page.evaluate('JSON.stringify({local:{...localStorage},session:{...sessionStorage}})'), '浏览器存储不保存日志凭据', 'real-browser')
            self.stage = '已完成'
        finally:
            context.close()

    def browser_settings_checks(self, page: Page, section: Locator) -> None:
        """在手机宽度使用真实配置表单，覆盖版本冲突、读回与保存后重新查询。"""
        self.stage = '真实日志配置浏览器'
        panel: Locator = section.locator('details.logs-settings')
        summary: Locator = panel.locator(':scope > summary')
        rules: Locator = panel.get_by_label('额外屏蔽的主服务查询', exact=True)
        worker: Locator = panel.get_by_role('checkbox', name='资源采集执行端', exact=True)
        save: Locator = panel.get_by_role('button', name='保存日志配置', exact=True)
        expect(rules).not_to_be_visible()
        summary.focus()
        summary.press('Enter')
        expect(rules).to_be_visible()
        expect(worker).to_be_checked()
        self.check(page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1'), '375px 下展开日志配置无横向溢出且键盘可打开', 'real-browser')
        current: dict[str, Any] = self.settings()
        self.settings({**current, 'excludedRoutes': ['/api/stats']})
        worker.uncheck()
        save.click()
        expect(panel.get_by_role('alert')).to_contain_text('请重新读取')
        expect(save).to_be_disabled()
        panel.get_by_role('button', name='重新读取配置', exact=True).click()
        expect(rules).to_have_value('/api/stats')
        expect(worker).to_be_checked()
        self.check(True, '配置冲突后锁定旧版本并通过真实接口读回当前值', 'real-browser')
        panel.get_by_text('逐条配置轮询接口', exact=True).click()
        jobs: Locator = panel.get_by_role('checkbox', name='/api/jobs', exact=True)
        expect(jobs).to_be_checked()
        jobs.uncheck()
        rules.fill('/api/items/{id}')
        worker.uncheck()
        save.click()
        expect(panel.get_by_role('status')).to_have_text('日志配置已保存并生效。')
        expect(section.locator('[data-log-source="collection-worker"] .logs-source-state')).to_have_text('未启用')
        current = self.settings()
        self.check(current['excludedRoutes'] == ['/api/items/{id}'] and current['includedPollingRoutes'] == ['nas:/api/jobs'], '移动表单逐项保存内置及自定义规则并刷新来源状态', 'real-browser')
        jobs.check()
        rules.fill('')
        worker.check()
        save.click()
        expect(panel.get_by_role('status')).to_have_text('日志配置已保存并生效。')
        expect(section.locator('[data-log-source="collection-worker"] .logs-source-state')).not_to_have_text('未启用')
        summary.click()

    def refresh_checks(self, page: Page, section: Locator) -> None:
        """以浏览器时钟和受控可见事件核对默认关闭、启用、暂停及恢复。"""
        self.stage = '日志刷新与隐藏夹具'
        page.clock.install()
        automatic: Locator = section.get_by_role('checkbox', name='自动刷新日志', exact=True)
        self.check(not automatic.is_checked(), '日志自动刷新默认关闭', 'real-browser')
        before: int = len(self.log_requests)
        page.clock.fast_forward(16000)
        page.wait_for_timeout(100)
        self.check(len(self.log_requests) == before, '默认关闭时不发出定时日志查询', 'presentation-fixture')
        with page.expect_response(lambda response: urlsplit(response.url).path == '/api/logs'):
            automatic.check()
        expect(section.get_by_role('button', name='刷新日志', exact=True)).to_be_enabled()
        before = len(self.log_requests)
        with page.expect_response(lambda response: urlsplit(response.url).path == '/api/logs'):
            page.clock.fast_forward(16000)
        expect(section.get_by_role('button', name='刷新日志', exact=True)).to_be_enabled()
        self.check(len(self.log_requests) == before + 1, '主动开启后15秒发出一轮日志刷新', 'presentation-fixture')
        try:
            page.evaluate("Object.defineProperty(document, 'hidden', {configurable:true, value:true}); document.dispatchEvent(new Event('visibilitychange'))")
            before = len(self.log_requests)
            page.clock.fast_forward(32000)
            page.wait_for_timeout(100)
            self.check(len(self.log_requests) == before, '受控隐藏事件暂停日志自动刷新', 'presentation-fixture')
        finally:
            with page.expect_response(lambda response: urlsplit(response.url).path == '/api/logs'):
                page.evaluate("delete document.hidden; document.dispatchEvent(new Event('visibilitychange'))")
        expect(section.get_by_role('button', name='刷新日志', exact=True)).to_be_enabled()
        self.check(len(self.log_requests) == before + 1, '受控重新可见事件立即刷新当前日志条件', 'presentation-fixture')
        automatic.uncheck()

    def member_checks(self, browser: Browser) -> None:
        """使用实际只读成员会话确认导航和手工哈希均不能挂载管理员日志页。"""
        self.stage = '真实成员日志权限'
        context = browser.new_context(viewport={'width': 1440, 'height': 960})
        try:
            page: Page = context.new_page()
            self.observe(page)
            page.goto(self.harness.client.base)
            page.get_by_label('用户名', exact=True).fill('logs-viewer')
            page.get_by_label('密码', exact=True).fill(self.viewer_password)
            page.get_by_role('button', name='进入内容空间', exact=True).click()
            expect(page.locator('.app-shell')).to_be_visible()
            self.remember_cookies(context)
            self.check(page.get_by_role('button', name='服务日志', exact=True).count() == 0, '真实成员没有管理员服务日志导航', 'real-browser')
            page.evaluate("location.hash = '#logs'")
            page.wait_for_timeout(150)
            self.check(page.locator('section[aria-labelledby="service-logs-title"]').count() == 0, '成员手工输入日志哈希仍不能挂载查询页', 'real-browser')
        finally:
            context.close()

    def fixture_checks(self, page: Page, section: Locator) -> None:
        """以受控响应独立检查失败保留、长消息、单请求与卸载迟到隔离。"""
        self.stage = '日志展示夹具'
        snapshot: dict[str, Any] = deepcopy(self.query(limit='200'))
        snapshot['entries'][0]['message'] = '展示夹具长消息' * 120
        snapshot['entries'][0]['fields'] = {'state': '<script>展示夹具</script>'}

        def values(route: Route) -> None:
            """只替换当前隔离日志页面的成功响应，检查安全呈现。"""
            route.fulfill(status=200, content_type='application/json', body=json.dumps(snapshot, ensure_ascii=False))

        page.route('**/api/logs?*', values)
        section.get_by_role('button', name='刷新日志', exact=True).click()
        expect(section.get_by_text(snapshot['entries'][0]['message'], exact=True)).to_be_visible()
        page.set_viewport_size({'width': 375, 'height': 960})
        page.evaluate('() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))')
        self.check(page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1'), '长日志在375px安全换行且不被当作HTML执行', 'presentation-fixture')
        page.unroute('**/api/logs?*', values)

        def failure(route: Route) -> None:
            """返回固定503而不伪造真实来源宕机。"""
            route.fulfill(status=503, content_type='application/json', body=json.dumps({'error': '日志验证：暂不可用', 'traceId': '2' * 32}, ensure_ascii=False), headers={'X-Trace-ID': '2' * 32})

        page.route('**/api/logs?*', failure)
        section.get_by_role('button', name='刷新日志', exact=True).click()
        expect(section.get_by_text('日志验证：暂不可用', exact=False)).to_be_visible()
        self.check(section.locator('[data-log-id]').count() > 0 and any(word in section.inner_text() for word in ('上次', '旧数据', '过期')), '查询失败保留快照并明确标记旧数据', 'presentation-fixture')
        page.unroute('**/api/logs?*', failure)
        page.evaluate("location.hash = '#home'")
        expect(section).to_have_count(0)
        held: list[Route] = []

        def delay(route: Route) -> None:
            """保留一个在途请求，供真实卸载顺序验证使用。"""
            held.append(route)

        page.route('**/api/logs?*', delay)
        self.logs(page)
        page.wait_for_timeout(150)
        self.check(len(held) == 1, '慢日志读取同一时间只有一个在途请求', 'presentation-fixture')
        page.evaluate("location.hash = '#home'")
        expect(section).to_have_count(0)
        for route in held:
            route.fulfill(status=200, content_type='application/json', body=json.dumps(snapshot, ensure_ascii=False))
        page.unroute('**/api/logs?*', delay)
        page.wait_for_timeout(100)
        self.check(section.count() == 0 and page.locator('[data-log-id]').count() == 0, '日志页面卸载后迟到响应不回写内容', 'presentation-fixture')
        held.clear()
        page.route('**/api/logs?*', delay)
        self.logs(page)
        page.wait_for_timeout(150)
        self.check(len(held) == 1, '超时验证确有一个日志请求仍在途', 'presentation-fixture')
        page.clock.fast_forward(12001)
        expect(section.get_by_text('日志查询超时，请缩小时间或来源范围后重试。', exact=True)).to_be_visible()
        self.check(section.get_by_role('button', name='刷新日志', exact=True).is_enabled(), '12秒超时取消读取并恢复重试入口', 'presentation-fixture')
        for route in held:
            route.fulfill(status=200, content_type='application/json', body=json.dumps(snapshot, ensure_ascii=False))
        page.unroute('**/api/logs?*', delay)
        page.evaluate("location.hash = '#home'")
        expect(section).to_have_count(0)
        self.logs(page)
        expect(section.locator('[data-log-id]').first).to_be_visible()
        held.clear()
        page.route('**/api/logs?*', delay)
        section.get_by_role('button', name='刷新日志', exact=True).click()
        page.wait_for_timeout(150)
        self.check(len(held) == 1, '会话变更验证确有一个日志刷新请求仍在途', 'presentation-fixture')
        page.evaluate("window.dispatchEvent(new Event('session-changing'))")
        expect(section.locator('[data-log-id]')).to_have_count(0)
        before: int = len(self.log_requests)
        for route in held:
            route.fulfill(status=200, content_type='application/json', body=json.dumps(snapshot, ensure_ascii=False))
        page.unroute('**/api/logs?*', delay)
        page.clock.fast_forward(32000)
        page.wait_for_timeout(100)
        self.check(section.locator('[data-log-id]').count() == 0 and len(self.log_requests) == before and section.get_by_label('Trace ID', exact=True).input_value() == '', '会话变更立即清空日志筛选并隔离迟到响应及后续刷新', 'presentation-fixture')


def main() -> int:
    """验证输入产物并运行真实应用/worker，所有退出路径都回收自有进程树。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', required=True, help='本轮构建的真实NAS主服务')
    parser.add_argument('--worker-binary', required=True, help='本轮构建的真实执行端')
    parser.add_argument('--web-dir', default='web/dist', help='本轮前端生产构建目录')
    parser.add_argument('--browser', default='C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe', help='已安装的Chromium兼容浏览器')
    parser.add_argument('--api-only', action='store_true', help='只验证真实HTTP和持久化，不启动浏览器')
    parser.add_argument('--root', help='必须尚不存在的.runtime/verify证据根')
    args = parser.parse_args()
    binary: Path = Path(args.binary).resolve()
    worker_binary: Path = Path(args.worker_binary).resolve()
    web: Path = Path(args.web_dir).resolve()
    browser_path: Path = Path(args.browser).resolve()
    if not binary.is_file() or not worker_binary.is_file() or not (web / 'index.html').is_file() or (not args.api_only and not browser_path.is_file()):
        parser.error('主程序、执行端、前端或浏览器缺失')
    try:
        root: Path = new_run_root(args.root, 'service-logs')
    except Blocked as error:
        parser.error(str(error))
    password: str = generate_password()
    harness: LogHarness = LogHarness(binary, worker_binary, root / 'application')
    checks: LogChecks = LogChecks(harness, root, password)
    passed: bool = False
    failure_kind: str | None = None
    failure_location: str | None = None  # 仅保存本脚本行号，避免原始异常带出凭据或响应正文。
    cleanup_failed: bool = False
    frontend: dict[str, Any] = frontend_identity(web)
    try:
        shutil.copytree(web, harness.root / 'web', dirs_exist_ok=True)
        checks.check(frontend_identity(harness.root / 'web') == frontend, '实际前端副本与本轮构建身份一致', 'artifact-identity')
        harness.start_worker()
        harness.start()
        checks.trace_response(harness.client.request('/api/setup', 'POST', {'username': checks.username, 'password': password}), 201, '实际初始化账号的JSON成功响应携带traceId')
        for cookie in harness.client.cookies:
            checks.remember_session_token(cookie.value)
        checks.api_checks()
        checks.settings_checks()
        checks.persistence_checks()
        if not args.api_only:
            with sync_playwright() as playwright:
                browser: Browser = playwright.chromium.launch(executable_path=str(browser_path), headless=True)
                try:
                    checks.browser_checks(browser)
                finally:
                    browser.close()
        checks.check(frontend_identity(harness.root / 'web') == frontend, '验证前后前端构建资产保持一致', 'artifact-identity')
        passed = True
    except BaseException as error:
        failure_kind = type(error).__name__
        frames = [frame for frame in traceback.extract_tb(error.__traceback__) if Path(frame.filename).resolve() == Path(__file__).resolve()]
        if frames:
            failure_location = Path(__file__).name + ':' + str(frames[-1].lineno)
    finally:
        for stop in (harness.stop, harness.stop_worker):
            try:
                stop()
            except BaseException:
                cleanup_failed = True
                passed = False
        write_json(root / 'assertions.json', checks.assertions)
        write_json(root / 'result.json', {'passed': passed, 'assertions': len(checks.assertions), 'counts': {kind: sum(row['kind'] == kind for row in checks.assertions) for kind in ('real-api', 'real-browser', 'presentation-fixture', 'artifact-identity')}, 'stage': checks.stage, 'failureKind': failure_kind, 'failureLocation': failure_location, 'failureAssertion': checks.failure_assertion, 'cleanupFailed': cleanup_failed, 'artifact': file_identity(binary), 'workerArtifact': file_identity(worker_binary), 'frontend': frontend, 'screenshots': checks.screenshots, 'targetNAS': False, 'limits': ['Windows回环真实NAS与worker；helper仅由另行定向验证和交叉构建覆盖', '注入失败、长消息和迟到响应只证明展示逻辑', '无真实NAS/Linux运行或外部下载器原生日志验收']})
    print(('服务日志验证通过' if passed else '服务日志验证未完成') + '：' + str(len(checks.assertions)) + ' 项；阶段：' + checks.stage, flush=True)
    print('证据：' + str(root.relative_to(Path(__file__).resolve().parents[1]) / 'result.json'), flush=True)
    return 0 if passed else 1


if __name__ == '__main__':
    from project_env import run_cli

    raise SystemExit(run_cli(main))
