"""验证 OCI 数据盘及显式 Compose 绑定；仅读取，不创建目录或修改权限。"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
from typing import Any, Dict, List, Optional, Tuple


DEFAULT_ROOT: str = '/mnt/data/nas_data'  # 数据盘上的真实业务数据根。
DEFAULT_MOUNTPOINT: str = '/mnt/data'  # 必须是实际挂载点，不能只检查目录存在。
DEFAULT_UUID: str = 'd57e6611-b8e4-4ed7-afbf-cdb5e07195c5'  # ADUN003 已验收数据盘文件系统 UUID。
OVERLAY: str = 'deploy/compose.oci-storage.yaml'  # 必须最后生效的显式宿主绑定覆盖。
MANAGED_ENGINE_ROOT: Path = Path('/opt/nas-content-manager/engines')  # 助手与托管组件固定的宿主根。
OPERATOR_UID: int = 1000  # NAS 容器运行账号，权限检查不依赖 SSH 用户名。
OPERATOR_GID: int = 1000  # NAS 容器运行组，不递归改变已有属主。


def require(condition: bool, message: str) -> None:
    """条件不符即停止，避免缺盘或错误配置下启动空业务状态。"""
    if not condition:
        raise RuntimeError(message)


def command(arguments: List[str], cwd: Optional[Path] = None, timeout: int = 30) -> str:
    """有界执行只读命令，错误仅记录命令类别，不回显配置或凭据正文。"""
    require(shutil.which(arguments[0]) is not None, '缺少必要工具：' + arguments[0])
    result: subprocess.CompletedProcess = subprocess.run(arguments, cwd=str(cwd) if cwd else None,
        capture_output=True, text=True, timeout=timeout, check=False)
    require(result.returncode == 0, '检查命令失败：' + arguments[0] + '，退出码 ' + str(result.returncode))
    return result.stdout


def canonical_directory(path: Path) -> Path:
    """要求绝对真实目录及所有路径组件均非软链接，不自动创建路径。"""
    require(path.is_absolute() and '..' not in path.parts, '数据路径必须是无父级跳转的绝对路径')
    for component in [path] + list(path.parents):
        require(not component.is_symlink(), '真实数据路径包含软链接，拒绝作为容器直接绑定源')
    require(path.is_dir() and path.resolve() == path, '真实数据目录缺失或路径不规范')
    return path


def check_operator_access(paths: List[Path], writable: bool) -> None:
    """以容器数字身份只读检查目录可遍历及读写访问权限，不产生探针文件。"""
    check: str = ('import os,sys; mode=os.R_OK|os.X_OK' + ('|os.W_OK' if writable else '')
        + '; sys.exit(0 if all(os.access(p,mode) for p in sys.argv[1:]) else 1)')
    arguments: List[str] = [sys.executable, '-B', '-c', check] + [str(path) for path in paths]
    if os.geteuid() == 0:
        arguments = ['setpriv', '--reuid', str(OPERATOR_UID), '--regid', str(OPERATOR_GID), '--clear-groups', '--'] + arguments
    else:
        require(os.geteuid() == OPERATOR_UID and os.getegid() == OPERATOR_GID,
                '请以 root 或容器数字账号运行权限检查')
    command(arguments)


def verify_mountpoint(mountpoint: Path, expected_uuid: str) -> Dict[str, Any]:
    """核对真实挂载点是否为预期 UUID 的可写 ext4 文件系统。"""
    require(sys.platform.startswith('linux'), 'OCI 存储检查必须在目标 Linux 实例运行')
    require(bool(re.fullmatch(r'[A-Fa-f0-9-]{36}', expected_uuid)), '预期文件系统 UUID 格式不正确')
    canonical_directory(mountpoint)
    result: Dict[str, Any] = json.loads(command(['findmnt', '--json', '--mountpoint', str(mountpoint),
        '--output', 'TARGET,SOURCE,FSTYPE,UUID,OPTIONS']))
    mounts: List[Dict[str, Any]] = result.get('filesystems', [])
    require(len(mounts) == 1, '指定数据挂载点缺失或有歧义，禁止启动服务')
    mounted: Dict[str, Any] = mounts[0]
    require(mounted.get('target') == str(mountpoint) and mounted.get('uuid') == expected_uuid,
            '数据盘挂载 UUID 与预期不符，禁止启动服务')
    require(mounted.get('fstype') == 'ext4' and 'rw' in str(mounted.get('options', '')).split(','),
            '数据盘必须是已验收的可写 ext4 文件系统')
    return mounted


def verify_storage(root: Path, mountpoint: Path, expected_uuid: str, boot: bool = False) -> Dict[str, Any]:
    """核对真实挂载 UUID、读写状态及全部迁移目录，开机模式无需 Docker daemon。"""
    mounted: Dict[str, Any] = verify_mountpoint(mountpoint, expected_uuid)
    canonical_directory(root)
    require(root != mountpoint and mountpoint in root.parents, '数据根必须位于指定数据挂载点内')
    device: int = mountpoint.stat().st_dev
    require(root.stat().st_dev == device, '数据根不在预期文件系统上')
    relative: Tuple[str, ...] = ('data', 'media', 'uploads', 'downloads', 'downloads/staging', 'downloads/complete',
        'collection-media', 'collection-media/library', 'collection', 'collection/data', 'collection/data/complete',
        'collection/secrets')
    for name in relative:
        path: Path = canonical_directory(root / name)
        require(path.stat().st_dev == device, '迁移子目录不在预期数据盘上')
    # 旧位置只作兼容；存在时必须是精确指向新根的软链接。
    legacy_root: Path = Path('/opt/nas-content-manager')
    for name in ('data', 'uploads', 'collection'):
        old: Path = legacy_root / name
        if os.path.lexists(str(old)):
            require(old.is_symlink() and old.resolve(strict=True) == root / name,
                    '原路径存在但不是指向新数据目录的兼容软链接')
    # 托管助手按固定宿主路径识别引擎；固定挂载与 NAS 直绑必须共享同一物理目录。
    for role in ('downloads', 'collection-media'):
        managed: Path = canonical_directory(MANAGED_ENGINE_ROOT / role)
        command(['findmnt', '--noheadings', '--mountpoint', str(managed), '--output', 'TARGET'])
        require(os.path.samestat(managed.stat(), (root / role).stat()),
                '托管目录挂载未指向当前数据盘的对应角色，禁止启动服务：' + role)
    if not boot:
        check_operator_access([root / 'data', root / 'uploads', root / 'downloads',
            root / 'downloads/staging', root / 'downloads/complete', root / 'collection-media',
            root / 'collection-media/library'], writable=True)
        check_operator_access([root / 'media', root / 'collection/data/complete'], writable=False)
    return {'passed': True, 'mountpoint': str(mountpoint), 'root': str(root), 'uuid': expected_uuid,
        'filesystem': mounted['fstype'], 'readWrite': True, 'directoriesVerified': len(relative),
        'managedDownloadsMountVerified': True, 'managedCollectionMediaMountVerified': True,
        'operatorPermissionChecked': not boot, 'bootMode': boot, 'instanceRebootTested': False}


def compose_command(project: Path) -> List[str]:
    """固定项目目录和私有环境文件位置，继承其既有 Compose 服务组合。"""
    return ['docker', 'compose', '--project-directory', str(project), '--env-file', str(project / '.env')]


def verify_compose(project: Path, root: Path) -> Dict[str, Any]:
    """在内存核对最终 OCI 绑定及权限，绝不打印完整 Compose 或环境。"""
    require(project.is_dir() and (project / '.env').is_file(), 'OCI 部署根或现有 .env 缺失')
    prefix: List[str] = compose_command(project)
    environment: Dict[str, str] = dict(line.split('=', 1) for line in command(prefix + ['config', '--environment'], project).splitlines() if '=' in line)
    separator: str = environment.get('COMPOSE_PATH_SEPARATOR', os.pathsep)
    require(len(separator) == 1, 'Compose 路径分隔符必须为单字符')
    files: List[str] = environment.get('COMPOSE_FILE', '').split(separator)
    require(bool(files[-1]), '请在现有 COMPOSE_FILE 最后追加 OCI 存储覆盖')
    final: Path = Path(files[-1])
    final = final if final.is_absolute() else project / final
    require(final.resolve() == (project / OVERLAY).resolve(), 'OCI 存储覆盖必须是最后一份 Compose 文件')
    configured_root: str = environment.get('NAS_STORAGE_ROOT', DEFAULT_ROOT)
    require(configured_root == str(root), '部署环境中的 NAS_STORAGE_ROOT 与已验证数据根不一致')
    original_mode: str = environment.get('COLLECTION_ACCESS_MODE', 'ro')
    readonly_value: str = environment.get('OCI_COLLECTION_COMPLETE_READ_ONLY', 'true').lower()
    require(original_mode in ('ro', 'rw') and readonly_value in ('true', 'false'), '采集完成区权限配置值无效')
    readonly: bool = readonly_value == 'true'
    require(readonly == (original_mode == 'ro'), 'OCI 完成区布尔权限必须与原 COLLECTION_ACCESS_MODE 一致')
    download_mode: str = environment.get('DOWNLOAD_ACCESS_MODE', 'ro')
    download_readonly_value: str = environment.get('OCI_DOWNLOAD_READ_ONLY', 'true').lower()
    require(download_mode in ('ro', 'rw') and download_readonly_value in ('true', 'false'), '下载区权限配置值无效')
    download_readonly: bool = download_readonly_value == 'true'
    require(download_readonly == (download_mode == 'ro'), 'OCI 下载区布尔权限必须与原 DOWNLOAD_ACCESS_MODE 一致')
    media_mode: str = environment.get('MEDIA_ACCESS_MODE', 'ro')
    media_readonly_value: str = environment.get('OCI_MEDIA_READ_ONLY', 'true').lower()
    require(media_mode in ('ro', 'rw') and media_readonly_value in ('true', 'false'), '普通媒体权限配置值无效')
    media_readonly: bool = media_readonly_value == 'true'
    require(media_readonly == (media_mode == 'ro'), 'OCI 普通媒体布尔权限必须与 MEDIA_ACCESS_MODE 一致')
    config: Dict[str, Any] = json.loads(command(prefix + ['config', '--format', 'json'], project))
    services: Dict[str, Any] = config.get('services', {})
    # 确保未来发布不能把助手和动态创建的引擎指回另一个下载目录。
    helper: Dict[str, Any] = services.get('nas-engine-helper', {})
    helper_root: str = str(MANAGED_ENGINE_ROOT)
    helper_mounts: List[Dict[str, Any]] = [v for v in helper.get('volumes', [])
        if v.get('target') == '/managed' or str(v.get('target', '')).startswith('/managed/')]
    require(helper.get('environment', {}).get('ENGINE_HOST_ROOT') == helper_root and len(helper_mounts) == 1
            and helper_mounts[0].get('target') == '/managed' and helper_mounts[0].get('type') == 'bind'
            and helper_mounts[0].get('source') == helper_root and not helper_mounts[0].get('read_only', False),
            '托管助手的固定宿主根或挂载已改变，无法保证引擎与 NAS 共用下载目录')
    required: Dict[str, Dict[str, Tuple[str, bool]]] = {
        'nas': {'/data': ('data', False), '/media': ('media', media_readonly), '/uploads': ('uploads', False),
            '/downloads': ('downloads', download_readonly), '/collection-media': ('collection-media', True),
            '/collection': ('collection/data', True), '/collection/complete': ('collection/data/complete', readonly),
            '/run/nas-collection': ('collection/secrets', True)},
        'nas-collection-worker': {'/collection': ('collection/data', False), '/run/nas-collection': ('collection/secrets', False)}}
    count: int = 0
    for service, targets in required.items():
        require(service in services, '最终 Compose 缺少必要采集或主应用服务')
        volumes: List[Dict[str, Any]] = services[service].get('volumes', [])
        for destination, (relative, read_only) in targets.items():
            selected: List[Dict[str, Any]] = [v for v in volumes if v.get('target') == destination]
            require(len(selected) == 1, '最终 Compose 的持久目录绑定缺失或重复')
            volume: Dict[str, Any] = selected[0]
            require(volume.get('type') == 'bind' and volume.get('source') == str(root / relative),
                    '容器必须直接绑定已验证的新数据目录')
            # Compose 2.35 的规范化 JSON 会省略 false；空 bind 字典仍代表禁止自动建目录。
            binding: Any = volume.get('bind')
            require(bool(volume.get('read_only', False)) == read_only
                    and isinstance(binding, dict) and binding.get('create_host_path', False) is False,
                    '容器目录读写权限或禁止自动创建源目录的配置不符')
            count += 1
    if not readonly:
        check_operator_access([root / 'collection/data/complete'], writable=True)
    if not media_readonly:
        check_operator_access([root / 'media'], writable=True)
    return {'passed': True, 'explicitBindCount': count, 'overlayLast': True,
        'completeReadOnly': readonly, 'downloadsReadOnly': download_readonly, 'mediaReadOnly': media_readonly,
        'privateConfigurationPrinted': False}


def add_storage_arguments(parser: argparse.ArgumentParser) -> None:
    """给检查和部署入口添加相同的中文参数说明。"""
    parser.add_argument('--root', default=DEFAULT_ROOT, help='数据盘上的真实业务根目录')
    parser.add_argument('--mountpoint', default=DEFAULT_MOUNTPOINT, help='必须实际挂载的卷目录')
    parser.add_argument('--expected-uuid', default=DEFAULT_UUID, help='必须匹配的数据盘文件系统 UUID')
    parser.add_argument('--project-dir', default=str(Path(__file__).resolve().parent.parent), help='包含既有 .env 的部署源码根目录')


def main() -> None:
    """执行部署前或开机检查，只输出脱敏验证摘要。"""
    parser: argparse.ArgumentParser = argparse.ArgumentParser(description=__doc__)
    add_storage_arguments(parser)
    parser.add_argument('--boot', action='store_true', help='Docker daemon 启动前检查，不调用 Docker 或账号权限子进程')
    parser.add_argument('--compose', action='store_true', help='同时核对有效 Compose 的显式数据绑定与权限')
    args: argparse.Namespace = parser.parse_args()
    require(not (args.boot and args.compose), '开机检查不能依赖尚未启动的 Docker daemon')
    proof: Dict[str, Any] = verify_storage(Path(args.root), Path(args.mountpoint), args.expected_uuid, args.boot)
    if args.compose:
        proof['compose'] = verify_compose(Path(args.project_dir).resolve(), Path(args.root))
    print(json.dumps(proof, ensure_ascii=False))


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        print('OCI 存储检查未通过：' + str(error), file=sys.stderr)
        raise SystemExit(1)
