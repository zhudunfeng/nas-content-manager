"""OCI 部署入口：默认只检查，显式 --apply 才重建选定服务。"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys
from typing import Any, Dict, List

from verify_oci_storage import add_storage_arguments, compose_command, require, verify_compose, verify_storage


def main() -> None:
    """验证数据盘与有效绑定后发布现有镜像，不构建、不拉取、不影响无关服务。"""
    parser: argparse.ArgumentParser = argparse.ArgumentParser(description=__doc__)
    add_storage_arguments(parser)
    parser.add_argument('--apply', action='store_true', help='明确执行容器更新；默认仅验证存储和有效配置')
    parser.add_argument('--include-worker', action='store_true', help='同时更新采集执行端；默认只更新 NAS 主服务')
    args: argparse.Namespace = parser.parse_args()
    root: Path = Path(args.root)
    mountpoint: Path = Path(args.mountpoint)
    project: Path = Path(args.project_dir).resolve()
    proof: Dict[str, Any] = {'storage': verify_storage(root, mountpoint, args.expected_uuid),
        'compose': verify_compose(project, root), 'applied': False}
    services: List[str] = ['nas-collection-worker', 'nas'] if args.include_worker else ['nas']
    if args.apply:
        # 再核对一次，缩小审阅/构建后到容器更新之间的缺盘竞态窗口。
        verify_storage(root, mountpoint, args.expected_uuid)
        verify_compose(project, root)
        print('数据盘和直接绑定检查通过，更新选定服务：' + '、'.join(services), file=sys.stderr, flush=True)
        result: subprocess.CompletedProcess = subprocess.run(compose_command(project)
            + ['up', '-d', '--no-deps', '--no-build', '--pull', 'never', *services],
            cwd=str(project), capture_output=True, text=True, timeout=180, check=False)
        require(result.returncode == 0, 'Compose 更新失败，请在实例受保护终端检查服务状态，退出码 ' + str(result.returncode))
        proof['applied'] = True
    proof['services'] = services
    proof['builtImages'] = False
    proof['serviceHealthVerified'] = False
    print(json.dumps(proof, ensure_ascii=False))


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        print('OCI 部署已停止：' + str(error), file=sys.stderr)
        raise SystemExit(1)
