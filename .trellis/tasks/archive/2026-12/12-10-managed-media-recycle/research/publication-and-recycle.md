# Research: 已发布媒体回收与发布门禁

- Query: 如何允许下载/采集已发布媒体进入回收站，同时避免回收或永久清理导致同批其他媒体失效？
- Scope: internal
- Date: 2026-12-10

## Findings

### 1. 当前错误与可复用能力

- `internal/app/recycle_paths.go:65` 的 `recycleLocation` 只为已发布上传提供例外；`:107` 直接拒绝目录身份别名，`:110` 拒绝与任何历史下载、采集根重叠的路径。因而普通媒体中已允许读取的采集成品仍无法移动。
- `internal/app/upload_runtime.go:368` 的 `uploadPublished` 用持久化 `ready`、最终目录及精确文件/目录清单判断归属，不要求原路径文件存在，适合推广为下载/采集回收的归属校验。
- `internal/app/download_gate.go` 的 `allow` / `downloadPublication.allow` 仍须保留给初次移动前的实际原文件检查；恢复/清理时原文件已经不存在，不能再次直接调用这个物理存在性门禁。
- `internal/app/recycle.go:106` 已负责身份/size/mtime校验、漫画精确平面清单、持久化 `moving` 意图与同卷移动；`recycle_cleanup.go` 有恢复和清理的现成身份保护。应复用这些过程。

### 2. 仅放开路径会损坏整批发布状态

- 采集：`internal/app/collection_runtime.go:316` 每分钟轮转 `verifyCollectionPublished`，`:347` 对完整 `t.Files` 再次验证；任何文件被回收后原位置缺失，`:348` 将整任务 `Ready=false` 并进入 `reconciliation_required`。
- `internal/app/collection_import.go:266` 的 `importCollectionTask` 在 `:275` 同样验证完整清单；非完成任务每3秒执行。只修改一分钟轮转检查仍不完整。
- 真实文件验证位于 `internal/app/collection_worker.go:169` / `:186`，逐文件Lstat和打开，再比较尺寸与纳秒mtime。它没有回收例外。
- BT：`internal/app/download_import.go:92` 的 `inspectPublication` 核对所有已选文件；`:149` 的 `verifyPublished` 复用它。`internal/app/download_sync.go:796` 任一文件失败就撤销整个任务发布。`collection_bt.go:406` 也复用该验证。
- `collection_import.go:34` 构造的发布门禁以任务级 `ready` 为前提，因此一个漫画章节/视频被回收可以让同批其他章节/视频一起不能读取。
- 入库覆盖也要调整：`collectionImportTargets:226`、`collectionCovered:246`、`download_import.go:254` 的 `syncImport` 及 `:317` 的 `importCovered` 都按完整原清单期待活跃索引，回收条目被 `activeRecycleItem` 排除后会被误认扫描不完整。

### 3. 临时回收凭据不足以支持永久清理

- `internal/app/recycle.go:85` 的 `finishRecycleRemove` 在恢复或永久清理时都会删除 `recycle_entries`（`:99`），永久清理还删除原 `items`。
- 因此只对活跃回收凭据中的文件跳过验证可以解决回收期间，永久清理后仍会因缺失撤销整批发布。需要持久的“管理员已移除”事实。
- 不应直接删除 `download_files` 行或把其 `selected` 改为false：`download_sync.go:887` 的 `sameDownloadManifest` 按长度/引擎ID/路径/尺寸比较，`:905` 的 `sameDownloadSelection` 比较冻结选择；会视为外部篡改，且破坏原始下载所有权依据。

### 4. 无schema升级的最小持久化选择

**采集清单附加标记可行，但要完整接入。**

- `internal/app/collection_models.go:103` 的 `CollectionFile` 是 `collection_tasks.files` 的JSON清单。添加可选 `Removed bool`（omitempty）可以保留原Path/Size/ModTime/SHA256，不改变数据库列。
- Worker请求身份仍来自私有 `private.Request`；`collection_runtime.go` 的 `expectedRequest` 哈希不读取 `t.Files`，所以新增服务端移除事实不会改变worker任务身份。
- 初始发布从 `collectionWorkerFiles` 重建清单，不会从浏览器或worker输入生成移除授权。后续对账/重试不可覆盖已记录的移除事实。
- 回收前持久设置移除标记，恢复成功后清除，永久清理后保留；门禁不得再暴露标记路径，即使外部重新放回同名同尺寸同mtime文件。验证/导入仅核对未移除产物；全批移除必须明确处理成合法空媒体投影，而不是触发 `len(files)==0` 错误。

**BT可使用明确的新操作类型作为独立移除账本。**

- `internal/app/download_models.go:166` 的 `download_operations` 没有kind/status枚举约束，可保存新 `kind='media_remove'`、`status='completed'` 的服务端记录，payload精确绑定 manifestVersion、fileIndex、path、size、modTime以及回收/恢复/永久移除事实。原 `download_files` 保持不变。
- `download_sync.go` 的 `pendingOperations` 仅读取queued/sent/uncertain；completed本地媒体操作不进入引擎网络分发，也不会被pending逻辑误发。必须按新kind及任务/清单/文件版本精确查询，不把其他业务字段当标志。
- 活跃回收阶段可关联recycle_entry ID，但永久移除记录不能依赖该记录继续存在；恢复删除或明确撤销标记，永久清理保留标记。不能按当前task revision过滤历史移除事实，否则普通任务动作会让标记失效。
- 该方案比新schema轻，但属于操作表用途的显式扩展，应写入download/recycle spec和文档。若实现变得复杂，独立schema13媒体移除表更清晰，但会扩展迁移、快照、离线维护和大量当前head验证，超出最小修复成本。

### 5. 事务、竞态与验证界线

- 回收意图、清单移除事实、任务revision递增须在同一SQLite短事务提交，再执行现有文件移动；恢复时在确认原文件恢复后同事务清除事实及回收记录。移动失败而原文件仍在时，现有reconcile路径也必须回滚移除标记。
- 任务revision递增非常重要：采集/下载验证器可能已拿到旧任务快照，移动后才完成失败判断。CAS使旧快照不能再写 `ready=0` 或覆盖新移除清单。`recycleMu`只能保护参与这个锁的代码，当前发布验证没有统一持有该锁。
- 漫画目录应标记其精确已选直接图片；不得只按字符串目录前缀把未知文件一起授权移除。原回收漫画manifest仍负责实际载荷身份。
- 恢复/清理时可以接受已记录的移除路径归属，但继续检查原父目录/回收目录/载荷身份、保护根、重叠和链接；不要为了缺失原文件放松这些检查。

### 6. BT活跃引擎的额外限制

- 即使应用跳过被授权移除文件，qB重新校验后仍可能返回缺失/未完成状态；`download_sync.go:742` 检查AmountLeft，`:789` 检查完整性与稳定引擎状态，同样会撤销整批ready。这需要明确处理，不能只修改本地文件验证。
- 已归档引擎任务不在 `download_sync.go:177` 的activeTasks查询中，最容易维持同批其余文件可读。正在做种的BT不能假设物理移动对引擎毫无影响；除非引擎生命周期另有设计，建议至少作为实机验收边界并避免虚称已完整支持自动重校验。
- 本次用户要求不能被理解为默认向引擎发送删除/停止请求；用户PRD明确将引擎删除/停止接口排除。保留已有 `deleteFiles=false` 契约。

### 7. 现有验证脚本与建议补充

- `scripts/verify_recycle.py` 现有真实HTTP隔离流程覆盖普通TXT、漫画恢复、隐藏、冲突、重启到期等，没有下载/采集成品回收场景。
- `scripts/verify_downloads.py` 有fake qB、完成/发布/精确扫描/改变选集等集成骨架，可补充同任务两个选中文件，一项回收/恢复/永久清理，另一项持续可读；重启后重复门禁验证。
- `scripts/verify_collection.py` 才是app+worker+成品与BT桥接的发布集成。`scripts/verify_collection_managed.py` 主要覆盖桌面托管worker私有stdio和生命周期，并不是该发布问题的首选回归。
- 采集至少覆盖两个漫画目录或两个同批文件，等待实际verifyCollectionPublished（或临时包内行为测试直接调用）后Ready仍真，永久清理及重启后同批其余内容仍可读，未授权同名文件不会重新入库。
- 临时Go单元测试完成后按AGENTS清理；可复用集成脚本保留。

## Files Found

- `internal/app/recycle_paths.go` — 根和别名的整类拦截。
- `internal/app/recycle.go` / `recycle_cleanup.go` / `recycle_manifest.go` — 回收意图、恢复、清理与实体凭据。
- `internal/app/download_gate.go` — 所有媒体读/扫描的任务发布门禁。
- `internal/app/download_import.go` / `download_sync.go` — 下载发布、逐文件基线与任务完整性对账。
- `internal/app/collection_import.go` / `collection_runtime.go` / `collection_worker.go` — 采集发布、反复核验与入库覆盖。
- `internal/app/upload_runtime.go` — 已发布上传的无原文件归属判断参考。
- `deploy/compose.instabox.yaml:15` — 当前主应用 `/collection` 映射仍只读。
- `docs/recycle-bin.md` — 当前用户说明写明引擎目录不可删除，需要同步范围变化。

## Related Specs

- `.trellis/spec/backend/recycle-contract.md` — 当前明确保护引擎根；应改为保护暂存、未知成品及未授权内容，允许精确已发布条目。
- `.trellis/spec/backend/download-contract.md` — 冻结清单、同批发布、引擎完整性与移除保留文件契约。
- `.trellis/spec/backend/collection-contract.md` — 历史成品版本、rowid轮转与原始媒体入库覆盖。
- `.trellis/spec/backend/upload-contract.md` — 已发布媒体进入原回收流程的已有先例。

## External References

无：本研究依据仓库实际实现，不引入外部库或协议假设。

## Caveats / Not Found

- CodeGraph CLI已通过项目环境调用，query `collectionValidateTaskFiles` 和 `recycleLocation` 无结果；未修改索引，代码定位回退rg。
- 当前Instabox主应用collection映射为只读，修复业务门禁后仍需部署显式可写才可移动。修改部署模板应与父代理的其他未提交部署改动协调；本研究未修改它。
- 没有连接真实NAS、qB或漫画/视频网站，未执行行为回归。上述实现方案需要执行证据，不可把代码阅读当作验收。
