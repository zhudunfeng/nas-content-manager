# 验收记录：引擎管理媒体回收修复

## 结果与产物

2026-12-10，Windows10/AMD64 本地隔离验收通过。最终主服务为 `.runtime/bin/managed-recycle-final/nas.exe`，SHA256 `bec5cdc8eac292330ffcdf32c56ca25012b1fd6ebbd3100f7e45f396f6e96f1b`。汇总证据见 [verification.json](verification.json)，研究见 [research/publication-and-recycle.md](research/publication-and-recycle.md)。

已发布并通过实际读取门禁的采集/下载媒体可以移入回收站、恢复或永久清理；未发布、非清单和受保护路径继续拒绝。回收事实与回收意图同事务持久化，恢复清除对应事实，清理保留事实，后台复核不会因管理员回收一份文件而撤销同批其他文件的发布。

## 执行证据

| 检查 | 结果 | 证据路径 |
| --- | --- | --- |
| 最终产物回收站接口与真实 Edge 页面 | 106项通过；其中接口77项、浏览器29项 | `.runtime/verify/managed-recycle-final-20261210/result.json`、`assertions.json` |
| 最终产物核心媒体 | 64项通过；真实 FFmpeg、五媒体、快照、5GiB稀疏Range偏移 | `.runtime/verify/managed-recycle-core-20261210/run-manifest.json` |
| 最终产物在线/离线账号 | 169项通过 | 同上，`account/result.json`及`account/offline/result.json` |
| 最终产物家庭共享 | 329项通过 | `.runtime/verify/managed-recycle-family-20261210/result.json` |
| 最终产物备份存储迁移 | 18项通过 | `.runtime/verify/managed-recycle-backup-20261210/result.json` |
| 采集模块（最终审查前产物） | 27项通过；真实worker，受控来源/假BT | `.runtime/verify/managed-recycle-collection-20261210/result.json` |
| 下载模块（最终审查前产物） | 42项通过；真实应用、受控qB协议 | `.runtime/verify/managed-recycle-downloads-20261210/result.json` |
| 独立质量审查 | 2项临时真实SQLite行为测试通过，已删除测试源；修复全回收目录授权和无依据空投影 | `.runtime/verify/managed-recycle-quality-review.json` |
| Go格式、vet/test/build | 通过；清源后的test仅为全包编译证据 | `verification.json`的quality，最终构建命令见下 |
| 前端严格类型及生产构建 | `npm --prefix web run build`通过，250模块 | 本次终端输出，前端源码未修改 |
| Compose配置与卷权限 | 默认ro和显式rw均解析并断言通过 | `verification.json`的compose |
| 脚本与任务检查 | 保留集成脚本AST有效，diff空白检查通过，新增临时Go测试已清除 | `verification.json`及任务上下文检查 |

最终产物覆盖686项集成断言；另外69项采集/下载回归属于最终审查前构建，不混称同一产物结果。此前失败的隔离夹具和中间成功轮次保留，不累计到最终106项。临时下载行为测试另外覆盖精确版本处置、保留兄弟文件验证、全回收空投影与恢复清标记；测试源执行后已删除。

主要命令均经 `python -B scripts/project_env.py --` 运行：

```text
.tools/go/bin/go.exe build -o .runtime/bin/managed-recycle-final/nas.exe ./cmd/nas
python -B scripts/verify_recycle.py --binary .runtime/bin/managed-recycle-final/nas.exe --root .runtime/verify/managed-recycle-final-20261210 --browser <本机Edge程序>
python -B scripts/verify_baseline.py --cases core,account --artifacts .runtime/bin/managed-recycle-final --root .runtime/verify/managed-recycle-core-20261210 --ffmpeg <本机FFmpeg程序> --ffprobe <本机ffprobe程序> --large-file --timeout 240
python -B scripts/verify_family.py --binary .runtime/bin/managed-recycle-final/nas.exe --root .runtime/verify/managed-recycle-family-20261210
python -B scripts/verify_backup_store.py --binary .runtime/bin/managed-recycle-final/nas.exe --root .runtime/verify/managed-recycle-backup-20261210
```

## 范围与限制

- 受管回收使用隔离历史发布账本和实际文件；下载回收夹具为归档BT，不连接真实qB，采集回收夹具不连接远程执行端。普通下载回归使用受控qB。均不代表真实公网BT、NAS/Linux、SMB/NFS或绑定挂载实机验收。
- 真实浏览器覆盖原设置、删除确认、恢复冲突重试、清空和权限，以及375/768/1024/1440两主题。受管回收的精确字节、持久化和重启通过实际HTTP验证。
- 保留活动BT checking/missing等状态的原有冻结保护，不向引擎发送停止或删除命令；需要持续做种的文件仍应先在引擎移除任务并保留文件。
- `COLLECTION_ACCESS_MODE`、`DOWNLOAD_ACCESS_MODE`默认ro；容器使用回收站需对应卷显式rw且宿主有权限。桌面固定模板未调整。没有修改真实环境变量或部署远端。
- 本次不新增schema迁移，不自动提交、归档或部署。已有Instabox部署任务的工作内容保留。

最终Trellis上下文验证与工作树/索引私有连接值审计通过；本地私有记录保持忽略且未跟踪，证据见`private-connection-audit.json`。工作区日志使用`--no-commit`记录，未产生Git提交。
