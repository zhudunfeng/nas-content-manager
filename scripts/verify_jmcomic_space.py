"""用真实应用和执行端验证漫画空间准入、保留余量与原意图重试，不访问真实站点。"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
import sys
from typing import Any

sys.dont_write_bytecode = True

from verify_baseline import Blocked
from verify_jmcomic import JMComicHarness, main


class JMComicSpaceHarness(JMComicHarness):
    """复用固定图片协议样例，在隔离数据卷上验证真实空间边界。"""

    def __init__(self, args: argparse.Namespace, root: Path) -> None:
        """把漫画硬上限设置为高于卷空闲量，避免创建任何占位大文件。"""
        super().__init__(args, root)
        self.byte_limit: int = shutil.disk_usage(root).free + (1 << 30)  # 大于真实可用量的硬上限。
        if self.byte_limit >= (1 << 40):
            raise Blocked('当前卷余量接近或超过执行端1TiB预算上限，无法构造空间准入回归')
        self.env['NAS_COLLECTION_MAX_BYTES'] = str(self.byte_limit)
        self.worker_env['NAS_COLLECTION_WORKER_MAX_BYTES'] = str(self.byte_limit)
        self.worker_env['NAS_COLLECTION_WORKER_MIN_FREE_MB'] = '512'

    def saved_operation(self, operation_id: str) -> dict[str, Any]:
        """只读取本次隔离执行端的持久请求，用于比较重试前后身份。"""
        return json.loads((self.worker_root / 'private-state' / (operation_id + '.json')).read_text(encoding='utf-8'))

    def run_jmcomic(self) -> None:
        """验证大上限小漫画可入库、真实低余量拒绝及正常API恢复原任务。"""
        source = self.initialize()
        client = self.client
        client.check(self.byte_limit > shutil.disk_usage(self.worker_root).free, '回归预算大于暂存卷可用空间，不依赖稀疏或占位文件')
        task, _ = self.create(source, '1001')
        complete = self.wait_collection(task['id'], lambda item: item['importState'] == 'imported' or item['state'] == 'failed')
        client.check(complete['importState'] == 'imported', '未知总字节的漫画不会因为硬上限大于可用空间而被误拒绝')
        self.verify_reader(complete)
        saved = self.saved_operation(task['id'])
        client.check(saved['request']['maxBytes'] == self.byte_limit, '空间修复保持原硬字节上限，没有扩大或重写请求')

        # 只修改隔离执行端阈值，不填满磁盘，也不降低生产保护。
        self.stop_worker()
        reserve_mb: int = shutil.disk_usage(self.worker_root).free // (1 << 20) + 512  # 必定高于当前可用余量。
        self.worker_env['NAS_COLLECTION_WORKER_MIN_FREE_MB'] = str(reserve_mb)
        self.start_worker()
        failed, _ = self.create(source, '1003')
        failed = self.wait_collection(failed['id'], lambda item: item['state'] == 'failed')
        client.check(failed['message'] == '暂存卷空间不足或低于保留限制' and self.download_count('1003') == 0, '真实低于保留阈值时下载启动前仍明确拒绝')
        client.check(not failed['itemIds'] and not (self.worker_root / 'complete' / failed['id']).exists(), '低余量失败没有发布文件或伪造入库')
        original = self.saved_operation(failed['id'])

        self.stop_worker()
        self.worker_env['NAS_COLLECTION_WORKER_MIN_FREE_MB'] = '512'
        self.start_worker()
        failed = client.json('/api/collection/tasks/' + failed['id'])['task']
        client.json('/api/collection/tasks/' + failed['id'] + '/actions', 'POST', {'action': 'retry', 'revision': failed['revision']})
        retried = self.wait_collection(failed['id'], lambda item: item['importState'] == 'imported' or item['state'] == 'failed')
        current = self.saved_operation(failed['id'])
        client.check(retried['importState'] == 'imported' and self.download_count('1003') == 1, '余量恢复后正常应用API重试原任务并完成真实图片入库')
        client.check(original['request'] == current['request'] and original['operation']['requestHash'] == current['operation']['requestHash'] and current['attempts'] == 2, '重试保留原UUID、冻结请求、请求摘要和明确执行次数')
        self.verify_reader(retried)
        print(f'漫画空间集成验证通过：{client.passed}项；真实应用与worker、固定图片样例，未访问真实站点。', flush=True)


if __name__ == '__main__':
    from project_env import run_cli

    raise SystemExit(run_cli(lambda: main(JMComicSpaceHarness, 'jmcomic-space')))
