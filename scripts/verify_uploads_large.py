"""实际发送超过四 GiB 的全部上传字节，记录摘要、进程内存和上传卷峰值。"""

from __future__ import annotations

import argparse
import hashlib
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import threading
import time
import traceback
from typing import Any
import urllib.request

import psutil

from verify import generate_password
from verify_baseline import file_identity, new_run_root, now, source_identity, write_json
from verify_uploads import UploadHarness, api, cleanup_payload, create, detail, fixtures, freeze, manifest_rows, operation_id, part, target, wait_upload


def monitor(harness: UploadHarness, finished: threading.Event, metrics: dict[str, int]) -> None:
    """只采样本次自有进程树和专属上传卷，不收集其他进程或用户路径。"""
    while not finished.is_set():
        owned = harness.owned
        if owned is not None:
            try:
                process = psutil.Process(owned.process.pid)
                resident: int = sum(value.memory_info().rss for value in [process, *process.children(recursive=True)] if value.is_running())
                metrics['peakProcessTreeRSSBytes'] = max(metrics['peakProcessTreeRSSBytes'], resident)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass
        total: int = 0
        for directory, _, filenames in os.walk(harness.volume, followlinks=False):
            for filename in filenames:
                try:
                    path: Path = Path(directory) / filename
                    if not path.is_symlink():
                        total += path.stat().st_size
                except FileNotFoundError:
                    pass
        metrics['peakUploadLogicalBytes'] = max(metrics['peakUploadLogicalBytes'], total)
        metrics['samples'] += 1
        finished.wait(0.2)


def verify_large(harness: UploadHarness, metrics: dict[str, Any]) -> None:
    """流式上传大容器并独立读回摘要，不能将末片偏移检查冒充完整传输。"""
    small: Path = fixtures(harness)['video']['真实视频.MP4']
    source: Path = harness.sources / '完整传输-5GiB.mp4'
    shutil.copyfile(small, source)
    if os.name == 'nt':
        subprocess.run(['fsutil', 'sparse', 'setflag', str(source)], check=True, capture_output=True)
    size: int = 5 * 1024 ** 3 + 17 * 1024 ** 2 + 123  # 全部字节会实际经 HTTP 发送，源文件只用稀疏存储节省夹具空间。
    with source.open('r+b') as stream:
        stream.seek(0, 2)
        stream.write(b'\x00\x00\x00\x00free')
        stream.seek(size - 1)
        stream.write(b'\x00')
    destination: dict[str, Any] = target(harness, 'video')
    rows: list[dict[str, Any]] = manifest_rows({source.name: source})
    upload: dict[str, Any] = create(harness, destination, rows, '完整五GiB传输')
    frozen, files = freeze(harness, upload, rows)
    expected = hashlib.sha256()
    sent: int = 0
    started: float = time.monotonic()
    with source.open('rb') as stream:
        for index in range(files[0]['partCount']):
            data: bytes = stream.read(frozen['chunkBytes'])
            expected.update(data)
            part(harness.client, upload['id'], files[0]['id'], index, data)
            sent += len(data)
            if index % 64 == 0:
                print('已实际发送 MiB：' + str(sent // 1024 ** 2), flush=True)
    metrics['transferSeconds'] = round(time.monotonic() - started, 3)
    metrics['sentBytes'] = sent
    current: dict[str, Any] = detail(harness, upload['id'])
    harness.check(sent == size == current['confirmedBytes'], '超过四 GiB 的所有分片正文均实际发送并持久确认')
    processing: float = time.monotonic()
    api(harness.client, '/api/uploads/' + upload['id'] + '/complete', 'POST', {'revision': current['revision'], 'requestId': operation_id()}, 202)
    result: dict[str, Any] = wait_upload(harness, upload['id'], {'published'}, imported=True, timeout=240)
    metrics['processingSeconds'] = round(time.monotonic() - processing, 3)
    harness.check(len(result['itemIds']) == 1, '超过四 GiB 的成品经过实际校验发布并完整入库')
    actual = hashlib.sha256()
    read: int = 0
    request: urllib.request.Request = urllib.request.Request(harness.client.base + '/api/items/' + str(result['itemIds'][0]) + '/file')
    with harness.client.opener.open(request, timeout=60) as response:
        if response.code != 200:
            raise AssertionError('大文件原接口未成功返回')
        while data := response.read(1024 ** 2):
            read += len(data)
            actual.update(data)
    metrics['readBackBytes'] = read
    metrics['sha256'] = expected.hexdigest()
    harness.check(read == size and actual.digest() == expected.digest(), '原文件接口完整流式读回超过四 GiB，独立 SHA256 与上传源完全相同')


def main() -> int:
    """仅在独立运行根使用约十 GiB 峰值空间，所有路径都由本工具创建。"""
    parser: argparse.ArgumentParser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', required=True, type=Path, help='明确指定本轮构建产物')
    parser.add_argument('--root', help='仓库 .runtime/verify 下全新证据目录')
    parser.add_argument('--evidence-dir', type=Path, help='可选精简结果和断言目录')
    args: argparse.Namespace = parser.parse_args()
    binary: Path = args.binary.resolve()
    if not binary.is_file():
        parser.error('主服务产物不存在')
    root: Path = new_run_root(args.root, 'uploads-large')
    assertions: list[str] = []  # 只记录本次实际通过的固定检查。
    harness: UploadHarness = UploadHarness(binary, root / 'application', assertions)
    metrics: dict[str, Any] = {'peakProcessTreeRSSBytes': 0, 'peakUploadLogicalBytes': 0, 'samples': 0}
    finished: threading.Event = threading.Event()
    sampling: threading.Thread | None = None
    passed: bool = False
    cleanup_failed: bool = False
    failure: str = ''
    started_at: str = now()
    try:
        if shutil.disk_usage(harness.volume).free < 12 * 1024 ** 3:
            raise RuntimeError('完整大文件验证至少需要十二 GiB 空闲空间')
        harness.start()
        api(harness.client, '/api/setup', 'POST', {'username': 'uploads-large-admin', 'password': generate_password()}, 201, user_id=None)
        sampling = threading.Thread(target=monitor, args=(harness, finished, metrics), daemon=True)
        sampling.start()
        verify_large(harness, metrics)
        harness.check(metrics['samples'] > 0 and metrics['peakProcessTreeRSSBytes'] < 512 * 1024 ** 2, '完整传输与整理期间，自有服务进程树采样峰值内存低于五百一十二 MiB')
        harness.check(metrics['peakUploadLogicalBytes'] <= 2 * metrics['sentBytes'] + 64 * 1024 ** 2, '专属上传卷采样逻辑大小保持在约两份成品加有限临时片范围内')
        passed = True
    except Exception as error:
        failure = type(error).__name__ + ':' + ','.join(str(frame.lineno) for frame in traceback.extract_tb(error.__traceback__))
        print('大文件上传验证失败：' + failure, file=sys.stderr, flush=True)
        if isinstance(error, AssertionError):
            print(str(error), file=sys.stderr, flush=True)
    finally:
        finished.set()
        if sampling is not None:
            sampling.join(timeout=5)
        try:
            harness.stop()
            cleanup_payload(root)
        except BaseException:
            cleanup_failed = True
        result: dict[str, Any] = {'passed': passed and not cleanup_failed, 'assertions': len(assertions), 'startedAt': started_at, 'finishedAt': now(), 'platform': platform.platform(), 'source': source_identity(), 'artifact': file_identity(binary), 'runRoot': str(root.relative_to(Path.cwd())), 'metrics': metrics, 'cleanupFailed': cleanup_failed, 'failure': failure, 'targetNAS': False, 'limits': ['本机回环 HTTP 全量传输，未经过真实 NAS 或反向代理', '样本为真实短 H264 视频加 ISO BMFF free 填充，超过五 GiB 的源夹具使用稀疏存储；服务端实际接收全部字节', '吞吐不代表长影片解码或生产网络性能；峰值内存和卷大小为二百毫秒采样值']}
        write_json(root / 'assertions.json', assertions)
        write_json(root / 'result.json', result)
        if args.evidence_dir:
            destination: Path = args.evidence_dir.resolve()
            destination.mkdir(parents=True, exist_ok=True)
            write_json(destination / 'large-result.json', result)
            write_json(destination / 'large-assertions.json', assertions)
    print(('大文件上传验证通过：' if passed and not cleanup_failed else '大文件上传验证未完成：') + str(len(assertions)) + '项；证据：' + str(root), flush=True)
    return 0 if passed and not cleanup_failed else 1


if __name__ == '__main__':
    from project_env import run_cli

    raise SystemExit(run_cli(main))
