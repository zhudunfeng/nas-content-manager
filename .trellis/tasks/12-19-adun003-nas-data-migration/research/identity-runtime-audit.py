"""只读核对迁移恢复后的上传及回收物理身份，不恢复或删除用户内容。"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import sqlite3
import stat
import subprocess
import sys
from typing import Any, Dict, List, Optional, Tuple


ROOTS: Tuple[Tuple[str, Path], ...] = (('/data', Path('/state')), ('/collection', Path('/collection')), ('/uploads', Path('/uploads')))  # 固定容器内部路径的只读映射。
SESSION_KEYS: Tuple[str, ...] = ('', 'parts', 'receiving', 'prepared')  # 产品冻结的四个暂存目录。


def require(condition: bool, message: str) -> None:
    """任意当前身份不匹配立即失败，不修改持久记录。"""
    if not condition:
        raise RuntimeError(message)


def identity(path: Path, directory: bool) -> str:
    """核对普通对象并生成与 Linux 产品实现相同的 Dev:Ino。"""
    info: os.stat_result = path.lstat()
    require(not stat.S_ISLNK(info.st_mode), '身份对象不可为链接')
    require(stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode) and info.st_nlink == 1, '身份对象类型或硬链接不符合产品门禁')
    return format(info.st_dev, 'x') + ':' + format(info.st_ino, 'x')


def safe(root: Path, relative: str) -> Path:
    """逐级核对固定根内路径，不跟随链接或特殊文件。"""
    value: PurePosixPath = PurePosixPath(relative)
    require(not value.is_absolute() and '..' not in value.parts and str(value) == relative, '持久相对路径不安全')
    require(root.is_dir() and not root.is_symlink(), '只读绑定根缺失或为链接')
    point: Path = root
    for index, part in enumerate(value.parts):
        point = point / part
        info: os.stat_result = point.lstat()
        require(not stat.S_ISLNK(info.st_mode) and (stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode)), '路径包含链接或特殊对象')
        if index < len(value.parts) - 1:
            require(stat.S_ISDIR(info.st_mode), '路径祖先不是目录')
    return point


def mapped(absolute: str) -> Optional[Path]:
    """仅映射本次三个容器根，未迁移媒体根不接管。"""
    require(isinstance(absolute, str) and str(PurePosixPath(absolute)) == absolute and '..' not in PurePosixPath(absolute).parts, '库路径格式不安全')
    for prefix, root in ROOTS:
        if absolute == prefix:
            return root
        if absolute.startswith(prefix + '/'):
            return safe(root, absolute[len(prefix) + 1:])
    return None


def marker(path: Path, maximum: int) -> Dict[str, Any]:
    """只读取有界唯一普通归属标记，不输出原始正文。"""
    info: os.stat_result = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_size <= maximum, '归属标记类型或大小不正确')
    with path.open('rb') as stream:
        content: bytes = stream.read(maximum + 1)
    require(len(content) <= maximum, '归属标记超出预算')
    value: Any = json.loads(content)
    require(isinstance(value, dict), '归属标记不是对象')
    return value


def rows(database: sqlite3.Connection, table: str) -> List[Dict[str, Any]]:
    """读取固定表的事务快照，仅用于内存身份核对。"""
    cursor: sqlite3.Cursor = database.execute('SELECT * FROM ' + table)
    names: List[str] = [field[0] for field in cursor.description]
    return [dict(zip(names, row)) for row in cursor]


def operator_read_access(directories: List[Path], files: List[Path]) -> None:
    """以产品 UID/GID 1000 只读验证遍历和标记读取，不创建任何探针。"""
    program: str = "import json,os,sys; p=json.load(sys.stdin); sys.exit(0 if all(os.access(x,os.R_OK|os.X_OK) for x in p['directories']) and all(os.access(x,os.R_OK) for x in p['files']) else 1)"
    payload: str = json.dumps({'directories': [str(p) for p in directories], 'files': [str(p) for p in files]})
    result: subprocess.CompletedProcess = subprocess.run(['setpriv', '--reuid', '1000', '--regid', '1000', '--clear-groups', '--', sys.executable, '-B', '-c', program], input=payload, capture_output=True, text=True, timeout=20, check=False)
    require(result.returncode == 0 and not result.stderr.strip(), '产品数字账号无法遍历目录或读取归属标记')


def main() -> None:
    """核对当前只读挂载中的持久身份和元数据，只输出摘要与数量。"""
    require(os.geteuid() == 0, '需要受限容器 root 读取元数据并降低权限验证')
    database: sqlite3.Connection = sqlite3.connect('file:/state/library.db?mode=ro', uri=True, timeout=10)
    database.execute('BEGIN')
    counts: Dict[str, int] = {'uploadRoots': 0, 'uploadTargets': 0, 'uploads': 0, 'sessionMarkers': 0, 'recycleRows': 0, 'recyclePages': 0, 'unmappedRecycleRows': 0}
    evidence: List[str] = []
    directories: List[Path] = [Path('/state'), Path('/uploads'), Path('/uploads/staging'), Path('/uploads/complete')]
    files: List[Path] = [Path('/state/library.db'), Path('/uploads/.qiku-upload-root.json')]
    try:
        require(database.execute('PRAGMA user_version').fetchone()[0] == 13, '数据库版本不符')
        require(database.execute('PRAGMA integrity_check').fetchall() == [('ok',)] and not database.execute('PRAGMA foreign_key_check').fetchall(), '数据库完整性或外键检查失败')
        upload_root: str = identity(Path('/uploads'), True)
        owner: Dict[str, Any] = marker(Path('/uploads/.qiku-upload-root.json'), 1024)
        require(set(owner) == {'version', 'identity'} and owner['version'] == 1 and owner['identity'] == upload_root, '上传根归属与当前设备身份不一致')
        counts['uploadRoots'] = 1
        uploads: List[Dict[str, Any]] = rows(database, 'uploads')
        for table, records in (('upload_targets', rows(database, 'upload_targets')), ('uploads', uploads)):
            for row in records:
                if row['root'] == '/uploads':
                    require(row['root_identity'] == upload_root, '上传表记录冻结了不同根身份')
                    counts['uploadTargets' if table == 'upload_targets' else 'uploads'] += 1
        selected: Dict[str, Dict[str, Any]] = {row['id']: row for row in uploads if row['root'] == '/uploads'}
        for member in sorted(Path('/uploads/staging').iterdir(), key=lambda p: p.name):
            require(member.name in selected and member.is_dir() and not member.is_symlink(), '存在未知上传暂存会话')
            row = selected[member.name]
            path: Path = safe(Path('/uploads'), 'staging/' + member.name + '/.qiku-upload-session.json')
            value: Dict[str, Any] = marker(path, 4096)
            require(set(value) == {'version', 'uploadId', 'root', 'directories'} and value['version'] == 1 and value['uploadId'] == row['id'] and value['root'] == upload_root, '上传会话根身份不匹配')
            require(isinstance(value['directories'], dict) and set(value['directories']) == set(SESSION_KEYS), '上传会话目录集合不符')
            directories.append(member)
            files.append(path)
            for key in SESSION_KEYS:
                relative: str = 'staging/' + member.name + ('/' + key if key else '')
                current: Path = Path('/uploads') / relative
                if key == 'prepared' and row['state'] == 'published' and not current.exists():
                    require(not current.is_symlink() and row['content_type'] in ('video', 'image', 'comic', 'novel', 'music'), '已发布 prepared 缺失状态不安全')
                    current = safe(Path('/uploads'), 'complete/' + row['content_type'] + '/' + row['id'])
                else:
                    current = safe(Path('/uploads'), relative)
                require(value['directories'][key] == identity(current, True), '上传工作目录当前身份与归属不一致')
                directories.append(current)
            counts['sessionMarkers'] += 1
        for row in rows(database, 'recycle_entries'):
            library: Optional[Path] = mapped(row['library_path'])
            if library is None:
                counts['unmappedRecycleRows'] += 1
                continue
            require(row['state'] == 'ready' and row['is_dir'] in (0, 1), '存在非终态的迁移范围回收记录')
            relative = row['relative_path']
            value_path: PurePosixPath = PurePosixPath(relative)
            require(relative and not value_path.is_absolute() and '..' not in value_path.parts and str(value_path) == relative, '回收相对路径不安全')
            token: str = row['token']
            require(isinstance(token, str) and len(token) == 32 and all(c in '0123456789abcdefABCDEF' for c in token), '回收 token 不安全')
            parent: Path = safe(library, str(value_path.parent))
            bucket: Path = safe(parent, '.qiku-recycle-bin')
            payload: Path = safe(bucket, token)
            require(identity(parent, True) == row['parent_identity'] and identity(bucket, True) == row['bin_identity'] and identity(payload, bool(row['is_dir'])) == row['payload_identity'], '回收父目录、回收目录或实体身份不一致')
            require(stat.S_IMODE(bucket.stat().st_mode) & 0o077 == 0, '回收目录权限不符合产品保护')
            manifest: Any = json.loads(row['manifest'])
            require(isinstance(manifest, list) and 1 <= len(manifest) <= 10000, '回收清单数量无效')
            if row['is_dir']:
                directories.append(payload)
                names: List[str] = []
                total: int = 0
                for page in manifest:
                    name: str = page['name']
                    require(name and name not in ('.', '..') and PurePosixPath(name).name == name and '/' not in name and '\\' not in name, '回收页名称不安全')
                    current = safe(payload, name)
                    info: os.stat_result = current.lstat()
                    require(identity(current, False) == page['identity'] and info.st_size == page['size'] and info.st_mtime_ns == page['modTime'], '回收页身份、大小或时间不符')
                    names.append(name)
                    total += info.st_size
                    files.append(current)
                require(len(names) == len(set(names)) and set(names) == {p.name for p in payload.iterdir()} and total == row['size'], '回收目录完整清单不匹配')
            else:
                require(len(manifest) == 1 and not manifest[0].get('name'), '单文件回收清单结构不符')
                info = payload.lstat()
                require(manifest[0]['identity'] == row['payload_identity'] and info.st_size == row['size'] == manifest[0]['size'] and info.st_mtime_ns == manifest[0]['modTime'], '单文件回收元数据不符')
                files.append(payload)
            directories.extend([parent, bucket])
            counts['recycleRows'] += 1
            counts['recyclePages'] += len(manifest)
            evidence.append(hashlib.sha256(json.dumps({'id': row['id'], 'manifest': manifest}, sort_keys=True).encode()).hexdigest())
        operator_read_access(directories, files)
        print(json.dumps({'passed': True, 'readOnly': True, 'schema': 13, 'counts': counts, 'operatorUid': 1000, 'operatorReadTraversePassed': True, 'checkedDirectories': len(directories), 'checkedMarkerAndDatabaseFiles': len(files), 'recycleEvidenceSHA256': hashlib.sha256(json.dumps(sorted(evidence)).encode()).hexdigest(), 'mediaRestoredOrDeleted': False, 'uploadCreated': False, 'productChecksWeakened': False}, ensure_ascii=False))
    finally:
        database.close()


if __name__ == '__main__':
    main()
