# Research: 持久目标、需要处理与外部成品自动入库实现设计

- Query: 为已授权五项中的目标偏好、持久需要处理和外部成品自动入库确定最小可用 API/DTO、共享服务、schema8 与恢复边界。
- Scope: internal
- Date: 2026-12-02

## Findings

### 结论与最小边界

建议新增 schema8 四张表：`acquisition_target_preferences`、`attention_items`、`collection_import_mappings`、`collection_import_observations`。后台自动导入复用 `register` collection task、原文件版本校验、入库扫描与实际条目覆盖；异常中心仅投影既有权威事实，不新增第二套任务执行状态机。

父代理已决定采用 schema8 统一增量。前端由 ux_patterns 实现；本研究会话受 trellis-research 只读范围限制，不写生产代码或验证脚本；应由 implement 代理承接。

首版采用明确有界的完整目录扫描，超过现有条目上限就显示阻塞原因。稳定窗口默认60秒，需至少两次成功观察，间隔建议30秒。持久化每个发现单元的版本/首次观察/稳定起点/请求UUID/已接受任务；不宣称支持任意规模目录或仅凭文件不变就证明外部生产者已完成。仅支持已授权完成根内的普通受支持媒体，不接管外部下载器的暂停、重试或删除。

### 1. 固定 API 与 DTO（交给前端和 implement 的约定建议）

所有新接口放 `/api/automation`，均复用 `a.auth` 的管理员权限、同源与账号绑定；不要加入 viewer 允许列表。正常错误仍用现有 `{error: ...}`，业务版本冲突409、输入错误400、事实离线503；列表返回真实空数组。

| 接口 | 请求与响应 |
| --- | --- |
| `GET /api/automation/target-preferences?sourceId=...&mode=...&contentType=...` | `{preference: TargetPreference|null}`；可追加 `previewId` 为具体当前路径复核。不读取私密来源配置。 |
| `PUT /api/automation/target-preferences` | 完整 key、`createLibrary`、`libraryId`、`revision`（首次0）、可选 `previewId`；返回 `{preference}`。公共显式保存入口与业务提交共享同一校验/存储服务。 |
| `GET /api/automation/attention?state=open&page=1&pageSize=50` | `{items: AttentionItem[],total,lastRefreshedAt,stale}`；state 可为 open/resolved/all；有界分页。 |
| `POST /api/automation/attention/{id}/acknowledge` | `{revision}`，返回 `{item}`；只是已知悉，不能替代修复或resolve。 |
| `GET /api/automation/import-mappings` | `{mappings: ImportMapping[]}`。 |
| `POST /api/automation/import-mappings` | `ImportMappingInput`；返回201 `{mapping}`。 |
| `PATCH /api/automation/import-mappings/{id}` | 同上且必须含 revision；返回 `{mapping}`。 |
| `POST /api/automation/import-mappings/{id}/run` | `{revision}`；唤醒一次有界发现，返回202 `{mapping}`；不绕过稳定窗口。 |

建议 TypeScript 结构（Go 字段逐一添加中文注释）：

```ts
type TargetMode = 'register' | 'copy' | 'acquire' | 'bt'
type TargetPreference = {
  sourceId: string; mode: TargetMode; contentType: ContentType;
  createLibrary: boolean; libraryId: number; revision: number;
  valid: boolean; reason: string; updatedAt: string;
}
type AttentionAction = {
  kind: 'download' | 'collection' | 'job' | 'source' | 'mapping' | 'capabilities';
  label: string; entityId: string; revision: number;
}
type AttentionItem = {
  id: string; entityKind: string; entityId: string; causeCode: string;
  state: 'open' | 'resolved'; acknowledged: boolean; revision: number;
  message: string; firstSeenAt: string; lastSeenAt: string;
  resolvedAt: string; actions: AttentionAction[];
}
type ImportMappingInput = {
  sourceId: string; rootId: string; path: string; contentType: ContentType;
  createLibrary: boolean; libraryId: number; enabled: boolean;
  stableSeconds: number; includeExisting: boolean; revision: number;
}
type ImportMapping = ImportMappingInput & {
  id: string; sourceRevision: number;
  state: 'disabled' | 'watching' | 'stabilizing' | 'blocked';
  lastSuccessAt: string; lastError: string; nextRunAt: string;
  pendingCount: number; acceptedCount: number; updatedAt: string;
}
```

`sourceId='bt'` 为直接添加BT的保留来源键；RSS按真实来源UUID且mode=bt。local/external只读登记用register；本地/远程复制用copy；web/jmcomic/uav工具获取用acquire。需要在预览私有记录持久规范化模式，不能用 `p.Kind` 猜测原始UI模式。`ContentType` 使用现有五类型。`libraryId=0`表示尚未绑定且必须有明确createLibrary授权。UI收到invalid应清空建议并展示原因，不能把删除的库改成自动建库。

以上 DTO 已通过消息同步父代理和 ux_patterns；最终实现如调整必须同步两端。可按现有前端约定包装返回类型，但不要混用单对象和列表契约。

### 2. 目标偏好：共享校验和保存点

建议表主键 `(user_id,source_key,mode,content_type)`，字段为 `library_id`、`create_library`、`root_signature`、`source_revision`、`revision`、`updated_at`，可以额外保留 `last_accepted_request_id` 避免旧重放覆盖新偏好。library_id 不要 `ON DELETE SET NULL` 后当作新的创建授权；可保留删除ID并返回invalid，或另存明确失效状态。账号外键只能依赖users.id以保留离线找回边界。

抽出 `validateAcquisitionTarget(ctx, intent)` 返回规范化目标：

- BT必须调用/复用 `resolveDownloadLibrary`，库的类型相等且路径**恰好**为 `Downloads.Root/complete/<contentType>`。现有解析器位于 `internal/app/downloads.go:409`。
- register必须库类型相等、已授权的canonical目录位于库路径之内，且只读媒体根检查通过；重查目录实际身份，拒绝symlink/越界。具体预览可用previewId复核，不能仅用来源根判断某个子目录的偏好。
- worker/copy/acquire沿用实际 `Collection.ReadRoot/complete` 与任务FinalPath语义，不能让任意同类型库通过。入队前即拒绝不兼容选择，异步入库仍重复校验。
- `createLibrary=true` 只授权当前规范化路径下首次创建；预期根签名改变时偏好失效。已有库被删后，不隐式退回创建。
- `mode`、type、source均按服务端真实意图推导/核验，浏览器传值不能决定实际文件根。

现有 `collectionCreateTask` 在 `internal/app/collection_preview.go:343`；其requestId命中在来源变更和过期检查之前返回旧任务，必须保留。新任务的路径/类型校验放入队前，之后再保存实际被接受的目标。`internal/app/collection_bt.go:18` 的 `queueDownloadSource` 会因相同torrent复用旧任务，不能记住并未采用的新libraryId。

统一自动保存位置：

1. 新collection task成功接受（collectionCreateTask公共服务）。
2. 手动RSS候选获取成功接受（collectionAcquireCandidate）；自动订阅调度不能覆盖操作者偏好。
3. 直接BT添加成功接受（addDownload/queueDownloadSource对外的手动入口）。
4. 用户保存带目标的订阅策略时，成功校验并持久策略后保存目标；自动run不保存。

公共 `rememberAcceptedTarget(ctx,userID,key,acceptedTarget,requestID)` 尽量与接受事务同提交；至少先任务持久成功，再偏好持久成功，失败明确记录中文日志。不要让每个前端二次PUT成为唯一保存路径。重放原UUID不得覆盖之后保存的新偏好；内容去重返回旧任务时只可记住返回任务的实际目标且须防旧重放覆盖。前端读建议必须受账号generation/AbortController控制；用户改过字段或冻结提交UUID后不再自动应用异步建议。

`ensureCollectionLibrary` 位于 `internal/app/collection_import.go:75`，已有“库删除不可静默重建”规则和建库+绑定短事务。异步建库后，只有偏好key/版本/接受请求仍相符才可将create意图绑定实际library ID，不覆盖较新选择。

### 3. 需要处理：持久投影、去重、知悉与恢复

`attention_items` 主键使用稳定实体身份+原因（如 `download:<id>:selection`、`collection:<id>:acquire`、`collection:<id>:import`、`external-action:<id>:uncertain`、`job:<id>:failed`、`source:<id>:offline`、`mapping:<id>:blocked`）。建议字段包含 `entity_kind/entity_id/cause_code/fact_hash/state/acknowledged/first_seen_at/last_seen_at/resolved_at/revision/body`。body仅存审查过的中文安全摘要及固定枚举操作描述，不存URL、凭据或任意执行命令。

同一BT关联collection任务时以download实体为主展示；其派生任务/扫描job仅作为关联，避免三条同因告警。独立job失败才单独展示。外部action的uncertain/unconfirmed保留其原接口人工对账入口，不重放外部写入。现有启动恢复在 `internal/app/store.go:185` 将中断dispatching变uncertain，投影应在恢复后运行。

投影从权威状态重建：首次出现insert，事实hash变更才更新revision并清除过时ack；相同事实重复poll不新增、不刷事件。仅成功完成某个实体域的完整枚举后，才resolve该域已不成立的项；DB错误/离线/半次扫描不能大批resolve。恢复后再失败使用相同主键重新open并增revision/occurrence，ack清零。列表显示stale与上次成功投影时间。

ack只代表管理员知悉，open仍显示。首版可采用全管理员共享ack（业务异常是共享操作面）；若需要每账号独立ack则需第五张ack表，不应把userID加入实体去重主键导致同一问题复制多份。

操作使用固定 kind+entityId+revision，UI跳转既有页面/打开原生对话框，实际执行仍调用原任务/下载/对账接口的当前版本检查。不要做通用action代理。修复后下一次投影自动resolve；能否自动重试仍服从原任务规则，失败/uncertain不能因为点击已知悉而重跑。

### 4. 外部成品自动入库：映射、稳定观察、任务复用

映射独立保存 `source_id/source_revision/root_id/path/root_signature/content_type/library_id/create_library/enabled/stable_seconds/include_existing/revision/next_run_at/last_success_at/last_error/baseline_complete`。来源限定external且enabled；完成目录可明确选择独立授权media根+相对路径，服务端将canonical root与canonical完成目录签名固定保存。`media-N` 是config.MediaRoots的**位置编号**（`collectionLocalDirectory`，`internal/app/collection_preview.go:19`），重排根列表后不能按旧ID自动扫新目录。

新增映射必须真实检查目录/目标兼容，UI明确“已存在成品也入库”includeExisting，默认建议false：初次成功完整发现建立基线，旧版本标baseline，之后的新版本才进入稳定观察；true则已有成品同样观察稳定后入库。不完整/失败扫描不建立基线。

观测表主键建议 `(mapping_id,relative_unit_path,manifest_digest)`，字段包括 file_manifest、size/mtime签名、first_seen_at、last_seen_at、stable_since、request_id、task_id、state、last_error、revision。保留旧版本的accepted记录，不能通过更新manifest重写已冻结任务；同一路径新内容生成新版本观察。

发现算法：

1. 在单一生命周期worker中读取到期映射，检查来源/映射版本、canonical根签名、库仍存在且兼容。
2. 使用现有只读root检查、symlink拒绝、staging/未发布门禁、受支持类型过滤、配置大小/文件上限；每次成功完整发现后才更新last_success/baseline。
3. 视频/音乐/小说/普通图片按文件单元；漫画把同一直接含图片目录形成聚合单元，CBZ等按文件。根目录直接存在媒体也要处理，不能只发现子目录。
4. 单元第一次出现持久观察；size/mtime/manifest改变则重置stable_since；至少两次成功观察且窗口满足才可接受。文件消失/不可读只阻塞或撤回未接受观察，不能把库内容批量标missing。
5. 任务接受前持久保留原request UUID。抽出内部register preview/task服务，以canonical目录+冻结选定文件清单提交；不要从后台构造httptest请求调用HTTP handler，不绕过正常目标/版本/门禁校验。
6. `insertCollectionTask` 的request_id和fingerprint均唯一（`internal/app/collection_store.go:281`）。任务插入与观察task_id绑定放同一短事务或以持久request_id保证崩溃后查询重连；重试必须原UUID。已有fingerprint命中手动登记时，核验资源/类型/目标相同后关联原任务；目标冲突转attention，不死循环409。
7. 已接受后沿用register运行时重新核验文件版本，`importCollectionTask`/实际扫描覆盖检查成功才记imported；扫描排队/任务完成假象不能视为入库成功。

现有 `collectionLocalPreview`（`internal/app/collection_preview.go:43`）只接受目录，递归全量扫描并受20000访问条目及config文件数/字节数限制。不要直接对整个完成根每次创建新manifest任务，否则不相关下载变化导致重复和整体不稳定。提取服务应支持映射根内**选定单元文件清单**，保持现有手动预览API兼容。短事务前完成文件IO；DB连接数1，不能持有rows/tx再调用走a.db的辅助方法。

根目录重配/映射root或target变化时暂停旧授权并要求显式PATCH确认，重新建立基线；单纯source名称变化可按root签名保持授权，保守按sourceRevision失效也可但UI需解释。目标删除永久blocked并保留原library ID，不自动重建。离线保留last success及已接受身份，恢复后继续原观察/UUID。生产者正在写入但暂时不变依然可能越过稳定启发式；首版应在UI说明完成目录须由外部服务约定成品后移动进入。

稳定窗口仅控制自动化何时提交，不是为独立人工创建的整个library增加新发布屏障；同库其他扫描仍服从现有媒体根与发布门禁。若验收要求任意未稳定文件对全库扫描绝对不可见，需要额外全局扫描准入设计，不能声称当前register复用已经提供。

### 5. server.go 集成与模块分工

建议automation模块暴露 `automationRoutes(mux *http.ServeMux)`、`startAutomation()`，复用 `a.ctx/a.wg`，启动时同步恢复观察与首轮投影，再周期发现/刷新；停止受a.ctx控制。可新增 `automation *automationManager` 字段含tick/wake/互斥/投影刷新时间，或字段更少的无状态worker；不可启动无法等待退出的goroutine。server.go由父代理编辑，只需在数据库恢复完成、collection/download manager初始化后启动，路由注册时调用automationRoutes。

建议生产文件：automation_models.go、automation_schema.go、automation_targets.go、automation_attention.go、automation_import.go、automation_api.go；collection_preview/collection_store抽出校验和接受服务，collection_bt/downloads接入accepted target记录，collection_import成功绑定库后条件更新偏好。具体文件命名按implement判断。

### 6. schema8 牵连与验证清单

- `internal/app/store.go:17` 当前头7；新增schema8事务迁移，保留未来版本拒绝。仅加表与索引，不重建业务表。
- `internal/app/backup_verify.go:149` 要求snapshot等于当前头；:165起LIMIT0固定列探针、:195固定17张core表清单与数量均须加四表并改21。新增表布局也要探测；原五张STRICT备份表严格结构验证不变。不要仅改头常量使新表损坏备份被接受。
- `internal/app/account_offline_store.go:50` 仅允许5/6/7；改为显式5/6/7/8。:140/:221/:251三处version==7对用户role/disabled和主管理员查询分支须包括8，不能扩大到任意未来版本。离线找回仍只改ID1和其会话，不跑正常迁移/恢复worker/创建媒体缓存；验证新增四表逐行不变。
- `scripts/verify_schema.py` 历史冻结fixture只到6；真正v7必须真实family迁移生成，禁止仅把v6的PRAGMA标成7。测试真实7→8、迁移冲突回滚、未来9拒绝、备份head8探针、新表损坏拒绝。
- 多个verify脚本硬编码schema7（verify.py/account/backup/backup_store/collection/engine_bootstrap/external/family/jmcomic/uav/uav_full等），父代理已承接统一协调，implement不要重复批量替换。future8测试必须调整为future9，保留历史schema7兼容测试的原语义。
- 需要新增隔离 `scripts/verify_automation.py`：真实HTTP管理员/viewer边界、偏好跨重启/删除库失效/旧UUID不覆盖、attention去重ack恢复再打开、稳定窗口/根文件/漫画聚合/重启原UUID/重复内容/离线恢复/根重排/目标删除/观察改变/scan实际覆盖、schema/备份/offline兼容。运行命令经 `python -B scripts/project_env.py -- ...`。

### 文件与现有模式索引

| 路径 | 用途与模式 |
| --- | --- |
| `internal/app/collection_preview.go:19` | media-N→授权根，canonical读取；:43有界媒体预览；:343冻结意图/任务接受。 |
| `internal/app/collection_store.go:20` | 预览私有快照，来源修订；:231有界任务事件；:281任务唯一键与接受。 |
| `internal/app/collection_runtime.go:15` | 生命周期协调器；:247显式retry/retry_import；:316已发布版本复核。 |
| `internal/app/collection_import.go:75` | 目标库不可静默重建；:120开始实际条目覆盖清单与扫描验证。 |
| `internal/app/collection_bt.go:18` | 下载接受、重复torrent、受管库解析；:133手动候选接受；:179候选转换任务。 |
| `internal/app/downloads.go:22` | add DTO；:409精确受管下载根验证。 |
| `internal/app/libraries.go:261` | 删除库使关联任务失效并保留媒体，不隐式重新建库。 |
| `internal/app/store.go:17` | 当前schema头与顺序迁移；启动恢复会改变中断external action状态。 |
| `internal/app/backup_verify.go:149` | 当前头快照校验，固定列探针和表数。 |
| `internal/app/account_offline_store.go:50` | 显式历史头allowlist；:140/:221/:251多用户兼容耦合。 |
| `internal/app/server.go:29` | App共享ctx/wg/manager；:259附近路由注册。 |
| `web/src/components/CollectionTargetFields.vue` | 所有采集目标字段复用，但现有主要按类型过滤，需服务端实际兼容复核。 |
| `web/src/components/AddDownloadDialog.vue` | 受管BT目标授权UI，当前尚无任意库选择。 |
| `web/src/App.vue:68` | transient toast，不能当作持久需要处理。 |

### Related specs

- `.trellis/spec/backend/collection-contract.md`：冻结预览、授权根、来源修订、register与scan实际覆盖。
- `.trellis/spec/backend/download-contract.md`：受管下载根、唯一任务、显式选集与发布门禁。
- `.trellis/spec/backend/external-collection-contract.md`：外部写入不确定态、固定服务连接、完成目录与人工对账。
- `.trellis/spec/backend/family-sharing-contract.md`、`account-contract.md`：管理员/viewer边界、账号切换和离线找回。
- `.trellis/spec/backend/backup-storage-contract.md`、`backup-contract.md`：快照头版本、结构探针和只读校验。
- `.trellis/spec/backend/runtime-contract.md`：后台生命周期、配置与真实运行状态。
- `.trellis/spec/frontend/app-contract.md`：对话框生命周期、账号generation、异步提交意图冻结。
- `.trellis/tasks/archive/2026-12/12-02-usability-automation/prd.md`：本轮五项授权及边界。
- `.trellis/tasks/archive/2026-12/12-01-usability-automation-plan/research/automation-foundations.md`：上轮自动化内核盘点。

### External references / versions

本轮为内部源码研究，无新增外部文档依赖或网络检索；schema7→8指仓库数据库版本，不是SQLite软件版本。CodeGraph已优先用于定位collection preview、insert任务、schema头及目标删除等符号，缺失符号再用rg和源码核验。

## Caveats / Not Found

- 本文件是静态设计建议，不是实现/验收证据；未启动产品、未访问实际凭据、未连接真实NAS或外部服务。
- 所有文件行号为2026-12-02研究时快照，其他代理正在并行修改，最终需按符号定位。
- 目前没有稳定观察表、全局attention表、目标偏好表；须schema8完成后才有跨重启保证。
- 扫描上限、稳定窗口有效范围、是否全管理员共享ack应在API/spec确定，不能仅靠前端默认值。
- 对任意外部写入的完成性无法从size/mtime作绝对证明；映射应面向外部服务明确承诺的完成目录。
- 若任务已入队而偏好保存失败，不能撤销已经冻结的任务；需中文日志并允许公共PUT补存。事务内原子接受是优先实现。
