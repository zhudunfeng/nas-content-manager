#!/usr/bin/python3
"""以固定普通用户将镜像工具种子补入持久 HOME，再执行编辑器或验收命令。"""
from __future__ import annotations

import hashlib
import io
import os
import shutil
import sys
import tempfile
from pathlib import Path
from typing import BinaryIO, List, Optional

# 工具版本、环境脚本及只读种子的镜像内固定根目录。
TOOLS_ROOT: Path = Path('/opt/vscode-devtools')
# 用户 shell 文件中用于幂等加载环境的唯一标记。
SHELL_MARKER: str = '# >>> vscode-managed-development-tools >>>'
# 完成标记必须完整匹配，不能把空文件或被截断文件当成成功初始化。
STATE_MARKER_CONTENT: bytes = '工具种子初始化完成。\n'.encode('utf-8')


def publish_missing_file(destination: Path, incoming: BinaryIO,
                         metadata_source: Optional[Path] = None) -> bool:
    """完整复制到同目录临时文件后以硬链接无覆盖发布；返回是否由本次创建。"""
    descriptor: int
    temporary_name: str
    descriptor, temporary_name = tempfile.mkstemp(prefix='.vscode-seed-', dir=str(destination.parent))
    temporary: Path = Path(temporary_name)
    try:
        with os.fdopen(descriptor, 'wb') as outgoing:
            shutil.copyfileobj(incoming, outgoing)
            outgoing.flush()
            if metadata_source is not None:
                shutil.copystat(str(metadata_source), str(temporary), follow_symlinks=False)
            os.fsync(outgoing.fileno())
        try:
            # link在目标已存在时原子失败，保留竞争创建的用户文件或符号链接。
            os.link(str(temporary), str(destination))
        except FileExistsError:
            return False
        if os.name == 'posix':
            directory: int = os.open(str(destination.parent), os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
        return True
    finally:
        # 写入、元数据或发布任一步失败都只清理本次临时文件。
        try:
            temporary.unlink()
        except FileNotFoundError:
            pass


def marker_is_complete(marker: Path) -> bool:
    """只接受本工具完整发布的普通完成标记，拒绝损坏文件或符号链接。"""
    if marker.is_symlink() or (marker.exists() and not marker.is_file()):
        raise RuntimeError('开发工具完成标记必须为普通文件')
    if not marker.exists():
        return False
    if marker.stat().st_size != len(STATE_MARKER_CONTENT) or marker.read_bytes() != STATE_MARKER_CONTENT:
        raise RuntimeError('开发工具完成标记不完整，请先检查初始化状态')
    return True


def merge_missing(source: Path, destination: Path) -> None:
    """补齐缺失种子，拒绝文件目录类型冲突；保留用户符号链接且绝不沿其写入。"""
    if destination.is_symlink():
        return
    if source.is_symlink():
        if not destination.exists():
            destination.symlink_to(os.readlink(str(source)))
        return
    if source.is_dir():
        if destination.exists() and not destination.is_dir():
            raise RuntimeError('开发工具种子目录与已有非目录路径冲突：' + destination.name)
        destination.mkdir(mode=0o755, parents=True, exist_ok=True)
        for child in sorted(source.iterdir()):
            merge_missing(child, destination / child.name)
        return
    if destination.exists() and not destination.is_file():
        raise RuntimeError('开发工具种子文件与已有非文件路径冲突：' + destination.name)
    if not destination.exists():
        # 目标名仅在字节和元数据完整后出现，失败重试不会跳过半份文件。
        with source.open('rb') as incoming:
            publish_missing_file(destination, incoming, source)


def configure_shell(home: Path) -> None:
    """向 Bash 初始化文件追加一次加载块，保留原始字节及用户自有设置。"""
    files: List[Path] = [home / '.bashrc', home / '.profile']
    if (home / '.bash_profile').exists():
        files.append(home / '.bash_profile')
    block: bytes = ('\n' + SHELL_MARKER + '\n'
                    '# 自动加载预装语言管理器；工具版本及用户缓存持久保存在 HOME。\n'
                    'if [ -n "${BASH_VERSION:-}" ] && [ -r /opt/vscode-devtools/environment.sh ]; then\n'
                    '    . /opt/vscode-devtools/environment.sh\n'
                    'fi\n'
                    '# <<< vscode-managed-development-tools <<<\n').encode('utf-8')
    for path in files:
        if path.is_symlink() or (path.exists() and not path.is_file()):
            raise RuntimeError('shell初始化文件必须为普通文件：' + path.name)
        content: bytes = path.read_bytes() if path.exists() else b''
        if SHELL_MARKER.encode('utf-8') in content:
            # 追加过程中断时仅留下起始标记也必须失败，禁止写入完成状态掩盖问题。
            if content.count(SHELL_MARKER.encode('utf-8')) != content.count(block):
                raise RuntimeError('shell开发工具加载块不完整，请先检查原始文件：' + path.name)
        else:
            with path.open('ab') as stream:
                stream.write(block)


def ensure_state_directory(home: Path) -> Path:
    """逐段准备普通状态目录，拒绝通过任何已有符号链接写入其他用户路径。"""
    destination: Path = home
    for component in ('.local', 'state', 'vscode-devtools'):
        destination = destination / component
        if destination.is_symlink() or (destination.exists() and not destination.is_dir()):
            raise RuntimeError('开发工具状态路径必须为实际目录')
        destination.mkdir(mode=0o700, exist_ok=True)
    return destination


def main() -> None:
    """校验普通用户与固定 HOME，幂等初始化后原样替换为请求的进程。"""
    home: Path = Path(os.environ.get('HOME', ''))
    if os.getuid() != 1000 or os.getgid() != 1000 or str(home) != '/home/coder':
        raise RuntimeError('开发环境只允许UID/GID1000及固定持久HOME运行')
    if home.is_symlink() or not home.is_dir() or not os.access(str(home), os.W_OK):
        raise RuntimeError('持久HOME不存在、不可写或不是实际目录')
    digest: str = hashlib.sha256((TOOLS_ROOT / 'toolchains.env').read_bytes()).hexdigest()
    state: Path = ensure_state_directory(home)
    marker: Path = state / (digest + '.complete')
    if not marker_is_complete(marker):
        print('正在将预装开发工具补入持久HOME，保留已有工具及版本选择。', file=sys.stderr, flush=True)
        merge_missing(TOOLS_ROOT / 'seed', home)
        configure_shell(home)
        with io.BytesIO(STATE_MARKER_CONTENT) as incoming:
            publish_missing_file(marker, incoming)
        if not marker_is_complete(marker):
            raise RuntimeError('开发工具完成标记未能发布')
        print('预装开发工具初始化完成。', file=sys.stderr, flush=True)
    else:
        configure_shell(home)
    arguments: List[str] = sys.argv[1:] or ['/usr/bin/code-server', '/workspace']
    # 在独立 Bash 中加载管理器，使编辑器、扩展和验收命令继承同一版本环境。
    os.execv('/bin/bash', ['/bin/bash', '-c',
                         '. /opt/vscode-devtools/environment.sh; exec "$@"',
                         'vscode-development-tools'] + arguments)


if __name__ == '__main__':
    main()
