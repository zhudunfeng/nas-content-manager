"""停机副本的单次物理身份重绑定；默认只读 dry-run，不改变产品校验。"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import sqlite3
import stat
import sys
from typing import Any, Dict, List, Optional, Tuple
import uuid


ROOTS: Tuple[str, ...] = ('data', 'collection', 'uploads')  # 唯一允许读取和比较的三棵迁移树。
MAP: Tuple[Tuple[str, str], ...] = (('/collection', 'collection/data'), ('/uploads', 'uploads'), ('/data', 'data'))  # 原容器路径和挂载子树保持。
SESSION_KEYS: Tuple[str, ...] = ('', 'parts', 'receiving', 'prepared')  # 会话归属 marker 允许的四个工作目录。
TERMINAL: Tuple[str, ...] = ('published', 'cancelled', 'expired', 'failed')  # 本轮仅允许无接收/合并写入的已停止会话。


def require(value: bool, message: str) -> None:
    """事实不满足时停止，绝不推测缺失或未知数据可以接管。"""
    if not value:
        raise RuntimeError(message)


def encoded(value: Any) -> bytes:
    """把数据库值稳定编码为摘要输入，不向报告输出原始行。"""
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), default=lambda v: {'blobHex': v.hex()} if isinstance(v, bytes) else str(v)).encode('utf-8')


def digest(value: bytes) -> str:
    """计算普通数据完整 SHA256，只输出摘要。"""
    return hashlib.sha256(value).hexdigest()


def file_digest(path: Path, allow_multiple_links: bool = False) -> str:
    """通过只读句柄按块校验整个普通文件，拒绝链接和并发替换。"""
    before: os.stat_result = path.lstat()
    require(stat.S_ISREG(before.st_mode) and (allow_multiple_links or before.st_nlink == 1), '待验证文件不是唯一普通文件')
    result: Any = hashlib.sha256()
    descriptor: int = os.open(str(path), os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    with os.fdopen(descriptor, 'rb') as stream:
        opened: os.stat_result = os.fstat(stream.fileno())
        require((before.st_dev, before.st_ino) == (opened.st_dev, opened.st_ino), '散列前文件已替换')
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            result.update(block)
        after: os.stat_result = os.fstat(stream.fileno())
    require((before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns) == (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns), '散列期间文件发生变化')
    return result.hexdigest()


def identity(path: Path) -> str:
    """生成与 Linux recycleIdentity 一致的设备和 inode 十六进制身份。"""
    info: os.stat_result = path.lstat()
    require(not stat.S_ISLNK(info.st_mode), '物理身份对象不可为链接')
    return format(info.st_dev, 'x') + ':' + format(info.st_ino, 'x')


def safe_path(root: Path, relative: str, missing_last: bool = False) -> Path:
    """把规范相对路径限制在固定挂载根，逐级拒绝链接及特殊祖先。"""
    value: PurePosixPath = PurePosixPath(relative)
    require(not value.is_absolute() and '..' not in value.parts and str(value) == relative, '相对路径不是规范安全路径')
    point: Path = root
    require(point.is_dir() and not point.is_symlink() and point.resolve() == point, '绑定根路径不安全')
    for index, part in enumerate(value.parts):
        point = point / part
        if missing_last and index == len(value.parts) - 1 and not point.exists():
            require(not point.is_symlink(), '缺失对象不能是悬挂链接')
            continue
        info: os.stat_result = point.lstat()
        require(not stat.S_ISLNK(info.st_mode) and (stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode)), '对象路径包含链接或特殊文件')
        if index < len(value.parts) - 1:
            require(stat.S_ISDIR(info.st_mode), '对象祖先不是目录')
    return point


def container_relative(path: str) -> Optional[str]:
    """只映射明确的三个容器根，非迁移根返回空且绝不修改。"""
    require(isinstance(path, str) and str(PurePosixPath(path)) == path and '..' not in PurePosixPath(path).parts, '数据库存在非规范路径')
    for prefix, relative in MAP:
        if path == prefix or path.startswith(prefix + '/'):
            return relative + path[len(prefix):]
    return None


def tree_manifest(root: Path) -> Dict[str, Any]:
    """完整比较树结构、权限、属主、时间、扩展属性和每个文件的全部字节。"""
    result: Dict[str, Any] = {}
    hardlinks: Dict[Tuple[int, int], List[str]] = {}
    for name in ROOTS:
        source: Path = safe_path(root, name)
        pending: List[Path] = [source]
        while pending:
            path: Path = pending.pop()
            info: os.stat_result = path.lstat()
            require(not stat.S_ISLNK(info.st_mode) and (stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode)), '迁移树存在链接或特殊文件，需单独审阅')
            relative: str = str(path.relative_to(root))
            xattrs: Dict[str, str] = {key: digest(os.getxattr(str(path), key, follow_symlinks=False)) for key in os.listxattr(str(path), follow_symlinks=False)}
            record: Dict[str, Any] = {'mode': stat.S_IMODE(info.st_mode), 'uid': info.st_uid, 'gid': info.st_gid, 'mtimeNs': info.st_mtime_ns, 'xattrs': xattrs}
            if stat.S_ISDIR(info.st_mode):
                record['kind'] = 'directory'
                pending.extend(sorted(path.iterdir(), key=lambda child: child.name, reverse=True))
            else:
                record.update(kind='file', size=info.st_size, links=info.st_nlink, sha256=file_digest(path, allow_multiple_links=True))
                hardlinks.setdefault((info.st_dev, info.st_ino), []).append(relative)
            result[relative] = record
    for paths in hardlinks.values():
        # 多链接必须全部落在本轮三根之内，且双端相对链接集合完全相同。
        require(all(result[path]['links'] == len(paths) for path in paths), '文件有迁移范围外的硬链接，需单独审阅')
        if len(paths) > 1:
            for path in paths:
                result[path]['hardlinkPaths'] = sorted(paths)
    return result


def read_json(path: Path, limit: int) -> Tuple[Dict[str, Any], bytes]:
    """读取有界唯一普通 JSON marker，保留原始字节供原子恢复。"""
    info: os.stat_result = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_size <= limit, '归属标记不是有界唯一普通文件')
    raw: bytes = path.read_bytes()
    value: Any = json.loads(raw)
    require(isinstance(value, dict), '归属标记不是对象')
    return value, raw


def database_snapshot(database: sqlite3.Connection) -> Dict[str, Any]:
    """读取全部真实表完整行与列定义，包含 SQLite 序列表，不导出行正文。"""
    require(database.execute('PRAGMA integrity_check').fetchall() == [('ok',)], '数据库完整性失败')
    require(not database.execute('PRAGMA foreign_key_check').fetchall(), '数据库外键检查失败')
    names: List[str] = [row[0] for row in database.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
    tables: Dict[str, Any] = {}
    for name in names:
        quoted: str = '"' + name.replace('"', '""') + '"'
        columns: List[str] = [row[1] for row in database.execute('PRAGMA table_info(' + quoted + ')')]
        rows: List[Dict[str, Any]] = [dict(zip(columns, row)) for row in database.execute('SELECT * FROM ' + quoted)]
        tables[name] = {'columns': columns, 'rows': sorted(rows, key=encoded)}
    return {'schema': database.execute('PRAGMA user_version').fetchone()[0],
            'ddl': database.execute('SELECT type,name,tbl_name,sql FROM sqlite_master ORDER BY type,name').fetchall(), 'tables': tables}


def public_facts(snapshot: Dict[str, Any]) -> Dict[str, Any]:
    """只返回完整表和结构摘要、数量，不返回用户或私密业务内容。"""
    return {'schema': snapshot['schema'], 'schemaSHA256': digest(encoded(snapshot['ddl'])),
            'tables': {name: {'count': len(value['rows']), 'sha256': digest(encoded(value['rows']))} for name, value in snapshot['tables'].items()}}


class Planner:
    """在完全相同的静止副本上生成白名单身份变更。"""

    def __init__(self, old: Path, new: Path, snapshot: Dict[str, Any]) -> None:
        """绑定两个只读验证根及全部原始数据库事实。"""
        self.old: Path = old  # 只读旧数据绑定根。
        self.new: Path = new  # 唯一允许写入的新数据绑定根。
        self.snapshot: Dict[str, Any] = snapshot  # 原数据库全部表事实。
        self.updates: List[Dict[str, Any]] = []  # 只包含已验证身份字段的精确行变更。
        self.markers: List[Dict[str, Any]] = []  # 原始 marker 字节和预期新字节，仅在内存保存。
        self.identities: Dict[str, str] = {}  # 避免一个旧身份被映射为多个新身份。
        self.counts: Dict[str, int] = {'uploadRoots': 0, 'uploadTargets': 0, 'uploadRows': 0, 'sessionMarkers': 0, 'recycleRows': 0, 'recyclePages': 0, 'untouchedRecycleRows': 0}

    def mapped(self, relative: str, expected: str, directory: bool) -> str:
        """核对旧对象身份和双端元数据/字节，再返回其唯一新身份。"""
        old: Path = safe_path(self.old, relative)
        new: Path = safe_path(self.new, relative)
        require(old.is_dir() == new.is_dir() == directory, '物理身份对象类型与预期不符')
        before: os.stat_result = old.lstat()
        after: os.stat_result = new.lstat()
        require(identity(old) == expected, '持久物理身份与原静止对象不符')
        require((stat.S_IMODE(before.st_mode), before.st_uid, before.st_gid, before.st_mtime_ns) == (stat.S_IMODE(after.st_mode), after.st_uid, after.st_gid, after.st_mtime_ns), '旧新对象元数据不相同')
        if not directory:
            require(before.st_size == after.st_size and file_digest(old) == file_digest(new), '旧新对象完整字节不一致')
        result: str = identity(new)
        require(expected != result, '目标对象仍指向原文件系统身份')
        require(expected not in self.identities or self.identities[expected] == result, '同一旧物理身份映射存在歧义')
        self.identities[expected] = result
        return result

    def marker(self, relative: str, before: bytes, after: Dict[str, Any]) -> None:
        """只登记源目标原字节相同的已知归属 marker，未知文件不重写。"""
        target: Path = safe_path(self.new, relative)
        require(target.read_bytes() == before, '目标 marker 与原始副本不一致')
        self.markers.append({'relative': relative, 'before': before, 'after': encoded(after), 'stat': target.lstat(),
                             'xattrs': {key: os.getxattr(str(target), key, follow_symlinks=False) for key in os.listxattr(str(target), follow_symlinks=False)},
                             'parentStat': target.parent.stat()})

    def update(self, table: str, row: Dict[str, Any], changed: Dict[str, Any]) -> None:
        """登记按唯一 ID 精确更新的白名单字段。"""
        allowed: Dict[str, set] = {'upload_targets': {'root_identity'}, 'uploads': {'root_identity'}, 'recycle_entries': {'parent_identity', 'bin_identity', 'payload_identity', 'manifest'}}
        require(set(changed).issubset(allowed[table]) and bool(changed), '数据库更新字段不在身份白名单')
        self.updates.append({'table': table, 'id': row['id'], 'before': {key: row[key] for key in changed}, 'after': changed})

    def uploads(self) -> None:
        """对现有上传根、目标、历史会话和仍存在的工作 marker 精确重绑定。"""
        rows: List[Dict[str, Any]] = self.snapshot['tables']['uploads']['rows']
        targets: List[Dict[str, Any]] = self.snapshot['tables']['upload_targets']['rows']
        require(all(row['state'] in TERMINAL and (row['state'] != 'published' or row['import_state'] not in ('pending', 'queued', 'scanning')) for row in rows), '存在活动或待入库上传，禁止重绑定')
        root_marker: str = 'uploads/.qiku-upload-root.json'
        owner, raw = read_json(safe_path(self.old, root_marker), 1024)
        require(set(owner) == {'version', 'identity'} and owner['version'] == 1, '上传根 marker 结构不受支持')
        old_identity: str = owner['identity']
        new_identity: str = self.mapped('uploads', old_identity, True)
        owner['identity'] = new_identity
        self.marker(root_marker, raw, owner)
        self.counts['uploadRoots'] += 1
        for table, collection in (('upload_targets', targets), ('uploads', rows)):
            for row in collection:
                mapped: Optional[str] = container_relative(row['root'])
                if mapped is None:
                    continue
                require(row['root'] == '/uploads' and mapped == 'uploads' and row['root_identity'] == old_identity, '上传记录根或原身份与受管根不一致')
                self.update(table, row, {'root_identity': new_identity})
                self.counts['uploadTargets' if table == 'upload_targets' else 'uploadRows'] += 1
        ids: Dict[str, Dict[str, Any]] = {row['id']: row for row in rows if row['root'] == '/uploads'}
        staging: Path = safe_path(self.old, 'uploads/staging')
        for member in sorted(staging.iterdir(), key=lambda path: path.name):
            require(member.name in ids and member.is_dir() and not member.is_symlink(), '暂存根包含未知会话目录')
            row: Dict[str, Any] = ids[member.name]
            relative: str = 'uploads/staging/' + member.name
            path: str = relative + '/.qiku-upload-session.json'
            value, original = read_json(safe_path(self.old, path), 4096)
            require(set(value) == {'version', 'uploadId', 'root', 'directories'} and value['version'] == 1 and value['uploadId'] == row['id'] and value['root'] == old_identity, '会话归属 marker 不匹配原会话')
            require(isinstance(value['directories'], dict) and set(value['directories']) == set(SESSION_KEYS), '会话工作目录集合不符合固定四目录')
            value['root'] = new_identity
            for key in SESSION_KEYS:
                child: str = relative + ('/' + key if key else '')
                if key == 'prepared' and row['state'] == 'published' and not (self.old / child).exists():
                    require(not (self.new / child).exists() and not (self.old / child).is_symlink() and not (self.new / child).is_symlink(), '已发布 prepared 双端缺失事实不一致')
                    require(row['content_type'] in ('video', 'image', 'comic', 'novel', 'music'), '已发布上传内容类型不受支持')
                    published: str = 'uploads/complete/' + row['content_type'] + '/' + row['id']
                    value['directories'][key] = self.mapped(published, value['directories'][key], True)
                    continue
                value['directories'][key] = self.mapped(child, value['directories'][key], True)
            self.marker(path, original, value)
            self.counts['sessionMarkers'] += 1

    def recycle(self) -> None:
        """仅迁移目标根内 ready 回收的已证 parent/bin/payload/页身份。"""
        for row in self.snapshot['tables']['recycle_entries']['rows']:
            root: Optional[str] = container_relative(row['library_path'])
            if root is None:
                self.counts['untouchedRecycleRows'] += 1
                continue
            require(row['state'] == 'ready' and row['is_dir'] in (0, 1), '目标根包含未完成回收状态，禁止推测恢复')
            relative: str = row['relative_path']
            require(isinstance(relative, str) and relative and str(PurePosixPath(relative)) == relative and not PurePosixPath(relative).is_absolute() and '..' not in PurePosixPath(relative).parts, '回收原路径不安全')
            token: str = row['token']
            require(isinstance(token, str) and len(token) == 32 and all(letter in '0123456789abcdef' for letter in token), '回收 token 不符合服务端固定格式')
            parent: str = str(PurePosixPath(root) / PurePosixPath(relative).parent)
            bucket: str = parent + '/.qiku-recycle-bin'
            payload: str = bucket + '/' + token
            changed: Dict[str, Any] = {'parent_identity': self.mapped(parent, row['parent_identity'], True),
                                       'bin_identity': self.mapped(bucket, row['bin_identity'], True),
                                       'payload_identity': self.mapped(payload, row['payload_identity'], bool(row['is_dir']))}
            manifest: Any = json.loads(row['manifest'])
            require(isinstance(manifest, list) and 1 <= len(manifest) <= 10000, '回收页清单数量无效')
            if row['is_dir']:
                names: List[str] = []
                total: int = 0
                for page in manifest:
                    require(isinstance(page, dict) and set(page).issubset({'name', 'identity', 'size', 'modTime'}) and {'name', 'identity', 'size', 'modTime'}.issubset(page), '回收漫画页清单结构未知')
                    name: str = page['name']
                    require(isinstance(name, str) and name not in ('', '.', '..') and PurePosixPath(name).name == name and '/' not in name and '\\' not in name, '回收页名称不安全')
                    child: str = payload + '/' + name
                    info: os.stat_result = safe_path(self.old, child).lstat()
                    require(info.st_size == page['size'] and info.st_mtime_ns == page['modTime'], '原回收页长度或时间与冻结清单不同')
                    page['identity'] = self.mapped(child, page['identity'], False)
                    names.append(name)
                    total += info.st_size
                require(len(names) == len(set(names)) and set(names) == {path.name for path in safe_path(self.old, payload).iterdir()} == {path.name for path in safe_path(self.new, payload).iterdir()} and total == row['size'], '回收目录与完整页清单不相等')
            else:
                require(len(manifest) == 1 and isinstance(manifest[0], dict) and set(manifest[0]).issubset({'name', 'identity', 'size', 'modTime'}) and not manifest[0].get('name'), '单文件回收清单结构无效')
                page: Dict[str, Any] = manifest[0]
                info = safe_path(self.old, payload).lstat()
                require(info.st_size == row['size'] == page['size'] and info.st_mtime_ns == page['modTime'] and page['identity'] == row['payload_identity'], '单文件回收清单与原对象不一致')
                page['identity'] = changed['payload_identity']
            changed['manifest'] = encoded(manifest).decode('utf-8')
            self.update('recycle_entries', row, changed)
            self.counts['recycleRows'] += 1
            self.counts['recyclePages'] += len(manifest)

    def expected_snapshot(self) -> Dict[str, Any]:
        """只在原始全表事实中替换计划明确允许的身份字段。"""
        expected: Dict[str, Any] = {**self.snapshot, 'tables': {name: {'columns': item['columns'], 'rows': [dict(row) for row in item['rows']]} for name, item in self.snapshot['tables'].items()}}
        for update in self.updates:
            rows: List[Dict[str, Any]] = [row for row in expected['tables'][update['table']]['rows'] if row.get('id') == update['id']]
            require(len(rows) == 1, '身份更新未唯一定位原始数据库行')
            rows[0].update(update['after'])
        for item in expected['tables'].values():
            item['rows'] = sorted(item['rows'], key=encoded)
        return expected


def masked_facts(snapshot: Dict[str, Any]) -> Dict[str, Any]:
    """仅遮蔽合同允许的物理身份后散列全表，供前后独立比较。"""
    normalized: Dict[str, Any] = {**snapshot, 'tables': {name: {'columns': item['columns'], 'rows': [dict(row) for row in item['rows']]} for name, item in snapshot['tables'].items()}}
    for table in ('upload_targets', 'uploads'):
        for row in normalized['tables'][table]['rows']:
            if row['root'] == '/uploads':
                row['root_identity'] = '<physical-identity>'
    for row in normalized['tables']['recycle_entries']['rows']:
        if container_relative(row['library_path']) is not None:
            for field in ('parent_identity', 'bin_identity', 'payload_identity'):
                row[field] = '<physical-identity>'
            manifest: Any = json.loads(row['manifest'])
            for page in manifest:
                page['identity'] = '<physical-identity>'
            row['manifest'] = encoded(manifest).decode('utf-8')
    for table in normalized['tables'].values():
        table['rows'] = sorted(table['rows'], key=encoded)
    return public_facts(normalized)


def replace_marker(path: Path, current: bytes, desired: bytes, metadata: os.stat_result,
                   xattrs: Dict[str, bytes], parent_metadata: os.stat_result) -> None:
    """仅在当前原字节仍匹配时替换已验证 marker，保留权限属主和时间。"""
    require(path.read_bytes() == current and stat.S_ISREG(path.lstat().st_mode) and path.lstat().st_nlink == 1, 'marker 替换前事实发生变化')
    temporary: Path = path.parent / ('.migration-identity-' + uuid.uuid4().hex)
    descriptor: int = os.open(str(temporary), os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    try:
        with os.fdopen(descriptor, 'wb') as stream:
            stream.write(desired)
            stream.flush()
            os.fsync(stream.fileno())
        os.chown(str(temporary), metadata.st_uid, metadata.st_gid)
        os.chmod(str(temporary), stat.S_IMODE(metadata.st_mode))
        for name, value in xattrs.items():
            os.setxattr(str(temporary), name, value, follow_symlinks=False)
        os.utime(str(temporary), ns=(metadata.st_atime_ns, metadata.st_mtime_ns))
        os.replace(str(temporary), str(path))
        os.utime(str(path.parent), ns=(parent_metadata.st_atime_ns, parent_metadata.st_mtime_ns))
        directory: int = os.open(str(path.parent), os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        if temporary.exists():
            temporary.unlink()


def main() -> None:
    """默认完整只读审计；显式 apply 只更新已复制新树的身份字段和 marker。"""
    parser: argparse.ArgumentParser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true', help='明确允许在新副本写入已核验的身份计划；默认只读')
    parser.add_argument('--expected-plan', help='apply 必须提供已审阅 dry-run 的 64 位十六进制计划摘要，写入前严格比较')
    args: argparse.Namespace = parser.parse_args()
    old: Path = Path('/old')  # 原三目录的只读 bind 目标根。
    new: Path = Path('/new')  # 新三目录唯一可写 bind 目标根。
    require(os.geteuid() == 0 and old.is_dir() and new.is_dir(), '必须在受限 root 容器内绑定旧新三目录')
    require(not args.apply or isinstance(args.expected_plan, str) and len(args.expected_plan) == 64 and all(value in '0123456789abcdef' for value in args.expected_plan), 'apply 必须提供已审阅 dry-run 的计划摘要')
    require(all(safe_path(old, name).stat().st_dev != safe_path(new, name).stat().st_dev for name in ROOTS), '旧新目录未位于不同文件系统')
    source_files: Dict[str, str] = {name: file_digest(old / 'data' / name) for name in ('library.db', 'library.db-wal', 'library.db-shm') if (old / 'data' / name).exists()}
    print('开始核对全部静止文件、元数据及数据库完整行', file=sys.stderr, flush=True)
    old_tree: Dict[str, Any] = tree_manifest(old)
    new_tree: Dict[str, Any] = tree_manifest(new)
    require(old_tree == new_tree, '完整旧新树字节、结构或元数据不一致，未执行身份更新')
    # 仅已停止且无 WAL/SHM 的完整主库允许 immutable，禁止借此忽略未合并事务。
    require(all(not (base / 'data' / sidecar).exists() for base in (old, new) for sidecar in ('library.db-wal', 'library.db-shm')), '静止副本存在 WAL/SHM，不能以 immutable 跳过事务')
    source_db: sqlite3.Connection = sqlite3.connect('file:/old/data/library.db?mode=ro&immutable=1', uri=True)
    target_db: sqlite3.Connection = sqlite3.connect('file:/new/data/library.db?mode=ro&immutable=1', uri=True)
    database_metadata: os.stat_result = (new / 'data/library.db').stat()
    database_directory_metadata: os.stat_result = (new / 'data').stat()
    source_db.execute('BEGIN')
    target_db.execute('BEGIN')
    before: Dict[str, Any] = database_snapshot(source_db)
    require(before['schema'] == 13 and before == database_snapshot(target_db), '原新数据库全表事实或 schema 不同')
    planner: Planner = Planner(old, new, before)
    planner.uploads()
    planner.recycle()
    expected: Dict[str, Any] = planner.expected_snapshot()
    require(masked_facts(before) == masked_facts(expected), '遮蔽物理身份后的完整表事实仍发生变化')
    plan_hash: str = digest(encoded({'treeManifestSHA256': digest(encoded(old_tree)), 'databaseFacts': public_facts(before),
                                    'updates': planner.updates, 'markers': [{'relative': item['relative'], 'before': digest(item['before']), 'after': digest(item['after'])} for item in planner.markers]}))
    require(not args.apply or plan_hash == args.expected_plan, '当前计划摘要与已审阅 dry-run 不一致，未执行写入')
    rewritten: List[Dict[str, Any]] = []
    committed: bool = False
    try:
        if args.apply:
            target_db.rollback()
            target_db.close()
            target_db = sqlite3.connect('file:/new/data/library.db?mode=rw', uri=True)
            # 已审阅计划匹配后才切换日志模式，避免 root WAL/SHM 留给业务账号。
            require(target_db.execute('PRAGMA journal_mode=DELETE').fetchone()[0] == 'delete', '目标副本无法切换为无持久 sidecar 的事务日志')
            target_db.execute('BEGIN IMMEDIATE')
            require(database_snapshot(target_db) == before, '取得写锁后完整数据库事实发生变化')
            for update in planner.updates:
                fields: List[str] = list(update['after'])
                sql: str = 'UPDATE "' + update['table'] + '" SET ' + ','.join('"' + field + '"=?' for field in fields) + ' WHERE id=? AND ' + ' AND '.join('"' + field + '"=?' for field in fields)
                cursor: sqlite3.Cursor = target_db.execute(sql, [update['after'][field] for field in fields] + [update['id']] + [update['before'][field] for field in fields])
                require(cursor.rowcount == 1, '身份更新 CAS 未唯一成功')
            require(database_snapshot(target_db) == expected, '事务内完整数据库事实超出身份白名单变化')
            for item in planner.markers:
                rewritten.append(item)
                replace_marker(safe_path(new, item['relative']), item['before'], item['after'], item['stat'], item['xattrs'], item['parentStat'])
            target_db.commit()
            committed = True
            require(database_snapshot(target_db) == expected, '提交后完整数据库事实与身份计划不一致')
        else:
            target_db.rollback()
        require(database_snapshot(source_db) == before, '原只读数据库事务事实变化')
        require(source_files == {name: file_digest(old / 'data' / name) for name in source_files}, '原数据库文件字节变化')
        require(all(safe_path(old, item['relative']).read_bytes() == item['before'] for item in planner.markers), '原 marker 字节变化')
        report: Dict[str, Any] = {'passed': True, 'applied': args.apply, 'fullTreeEquivalentBeforeChanges': True, 'treeObjects': len(old_tree),
                                  'treeManifestSHA256Before': digest(encoded(old_tree)), 'sourceDatabaseBytesUnchanged': True, 'sourceMarkersUnchanged': True,
                                  'planSHA256': plan_hash, 'counts': planner.counts, 'identityMappings': len(planner.identities),
                                  'databaseBefore': public_facts(before), 'databaseExpectedAfter': public_facts(expected),
                                  'databaseActualAfter': public_facts(database_snapshot(target_db)), 'fullTableRowsEqualExceptExactPlannedIdentities': True,
                                  'databaseMaskedBefore': masked_facts(before), 'databaseMaskedAfter': masked_facts(database_snapshot(target_db)),
                                  'markerChanges': len(planner.markers), 'schemaUnchanged': True, 'productIdentityChecksWeakened': False}
        print(json.dumps(report, ensure_ascii=False))
    except BaseException:
        if not committed:
            target_db.rollback()
            for item in reversed(rewritten):
                path: Path = safe_path(new, item['relative'])
                if path.read_bytes() == item['after']:
                    replace_marker(path, item['after'], item['before'], item['stat'], item['xattrs'], item['parentStat'])
                else:
                    require(path.read_bytes() == item['before'], 'marker 失败恢复发现未知正文，保留现场')
        raise
    finally:
        target_db.close()
        source_db.close()
        if args.apply:
            current: os.stat_result = (new / 'data/library.db').stat()
            require((current.st_uid, current.st_gid, stat.S_IMODE(current.st_mode)) == (database_metadata.st_uid, database_metadata.st_gid, stat.S_IMODE(database_metadata.st_mode)), '数据库属主或权限变化')
            os.utime(str(new / 'data'), ns=(database_directory_metadata.st_atime_ns, database_directory_metadata.st_mtime_ns))


if __name__ == '__main__':
    main()
