# Research: 视频剧集后端全流程

- Query: 现有下载、扫描入库、播放、ACL、schema、快照与离线维护应如何扩展为剧集全流程。
- Scope: internal; supplementary official naming-document lookup was attempted but returned no readable result.
- Date: 2026-12-10

## Findings

> 实现契约已由主代理在 `../prd.md` 冻结，PRD优先于下述研究过程中的备选建议。最终使用有界分页扁平 `items` 加 `seasons` 数量，`DELETE /api/items/{id}/episode` 保存人工排除，下载元数据仅 `series:{title,seasonNumber}`，不增加collection创建元数据或批量抓全剧。

### 推荐最小完整方案

在既有 `video` 类型之上增加公共剧集元数据，不新增媒体类型，不复用个人合集 `media_albums`，不替换文件身份、门禁、播放或个人进度。剧集按媒体库隔离，季是剧集下的数字分组，集仍由唯一 `items.id` 提供原文件与用户状态。

建议 schema12 三张 STRICT 表：

1. `video_series`: `id,library_id,title,revision,created_at,updated_at`；`library_id` 级联关联库，同库规范名称唯一。首版不需要第三方 ID、海报服务、单独季表。
2. `video_episodes`: `item_id PRIMARY KEY,series_id,season_number,episode_number,episode_title,metadata_source`；`item_id` 级联关联 items，`metadata_source=auto|manual`。保留手工纠错，普通重扫不能覆盖 manual。季允许0表示特别篇；集正整数。相同季/集允许多个文件版本时必须明确显示版本并以 item_id 打破排序；若采用唯一季集则冲突不得整库扫描失败，保留普通视频并提示手工纠错。
3. `video_acquisition_bindings`: `kind,task_id,series_title,season_number,episode_number`；`kind=download|collection`，复合主键。用于冻结下载时人工选择的剧名/季，单文件 collection 可指定集号。跨两类 task 的多态引用不伪造外键，插入必须与对应任务创建在同一事务内。也可将 collection 信息置于已有 plan JSON，仅 BT 使用独立表，但应保持统一读取契约。

共同自动关联入口是 `internal/app/jobs.go:421 indexItem`，不是单独的 `scan.go` 或 `upsertItem`。在现有 items upsert 之后、衍生处理之前调用剧集识别/关联：先取得稳定 item ID → 查询冻结获取意图 → 解析原始相对文件名和目录、必要时已验证的来源标题 → 短事务写 series/episode。扫描、BT、collection、本地上传都共用该入口。所有关联只处理 video。

### 建议 API 契约（供前后端尽早冻结）

| API | 建议契约 |
| --- | --- |
| `GET /api/video-series?libraryId=&q=&page=&pageSize=` | `{series: VideoSeries[],total,page,pageSize}`；分页、搜索、授权库统计和封面都只聚合当前可见且未回收/未缺失的视频 |
| `GET /api/video-series/{id}?seasonNumber=&page=&pageSize=` | `{series: VideoSeries,seasons: [{seasonNumber,episodeCount}],items: Item[],total,page,pageSize}`；Item.episode 为元数据或null，平铺分页，季筛选独立统计 |
| `GET /api/items/{id}/episode` | `{episode: VideoEpisode|null,previousItemId:number|null,nextItemId:number|null}`；顺序为季、集、item ID，邻接只含当前可见可播放条目 |
| `PUT /api/items/{id}/episode` | admin；`{seriesTitle,seasonNumber,episodeNumber,episodeTitle}`；返回 `{item}` |
| `DELETE /api/items/{id}/episode` | admin；返回 `{item}` 并持久保存人工排除事实，重扫不加回 |
| `PATCH /api/video-series/{id}` | admin；`{title,revision}`，乐观并发；同库重名冲突409；如不提供该API，逐条纠错可以实现归组但无法完整满足“剧集管理” |
| 添加BT任务 | 可选 `series:{title,seasonNumber}`；仅 video 接受，multipart同名字段JSON；Download DTO回显结构或null，整季任务不能按文件索引猜集号 |

建议 `VideoSeries={id,libraryId,title,revision,seasonCount,episodeCount,coverUrl,updatedAt}`，`VideoEpisode={seriesId,seriesTitle,seasonNumber,episodeNumber,episodeTitle,metadataSource}`。若需支持多个版本，应增加稳定可见的版本提示，不把同号集伪装成下一集。

API 全部继续 camelCase、中文 `{error}`、空数组 `[]`、正整数ID/分页上限、严格64KiB JSON。GET显式加入成员路由白名单，写管理接口默认管理员。

### 命名识别与纠错

- 只自动关联明确单集模式 `S01E02`、`1x02`、`第1季第2集`；目录 `剧名/Season 01/第02集.mp4` 可结合目录识别。只有 `01.mp4` 或 `2026.1080p.mp4` 不能盲猜。
- 解析相对路径可直接覆盖本地普通库、上传 `<UUID>/剧名/...` 和 BT `<UUID>/种子根目录/...`。UUID、Season目录不应成为剧名。
- UAV 固定产物是 `<UUID>/media.mp4`，必须用已确认的任务来源标题或用户提交的 series 信息；仅文件名会丢失身份。
- 显式获取元数据优先于自动命名；手工单项纠错优先于二者且跨重扫保留。
- 已有 `collectionMultiEpisode` 检测范围/多集标记，可复用或与新的解析器共用保守规则；多集文件、整季包名、多个不同季集标记应回退普通视频，不随意分配单集。
- 用户已确认首版包括剧集与季管理、下载后识别、人工纠错、选集与自动下一集，不含自动追更。现有 RSS 自动订阅规则不在本次范围内变更。

## Existing code paths and extension points

| 文件与行 | 实际职责与扩展方式 |
| --- | --- |
| `internal/app/models.go:35 Item` | 现有媒体输出，包含每用户 Progress，新增可选 Episode 不改变现有字段含义 |
| `internal/app/items.go:17 itemSelect`、`:25 scanItem` | 一次关联公共媒体和当前用户状态；追加元数据字段要同步所有使用 itemSelect/scanItem 的结果形状。避免每行再查一次episode造成N+1，也避免rows打开时嵌套查询单连接死锁 |
| `internal/app/items.go:49 itemByID` | 已含 activeRecycleItem 和 libraryAccessCondition。剧集详情查询复用同等SQL条件，不仅前端过滤 |
| `internal/app/items.go:58 listItems` | 参数化搜索、分页48/最大96、库授权、个人合集过滤。可加入 seriesId/season 筛选以复用条目加载 |
| `internal/app/items.go:265 progress` | 已有每用户秒级进度，SQL select授权后upsert；不新增“剧集共享进度” |
| `internal/app/jobs.go:222 runScan` | 先gate.allow，再匹配媒体与索引；重扫发布门禁、来源标题映射都已有 |
| `internal/app/jobs.go:421 indexItem` | `UNIQUE(library_id,relative_path)` upsert，稳定itemID；sourceTitle只影响已确认插件视频/漫画显示名。新识别不能破坏这个来源标题契约 |
| `internal/app/jobs.go:361 markScanMissing` | 被门禁冻结的条目保留索引；普通缺失只设置missing，剧集列表需过滤missing=0 |
| `internal/app/download_gate.go:31 downloadPublication`、`:70 collectionTitle` | 已发布精确manifest、size/mtime与来源标题映射；剧集元数据不是发布授权，不能绕过gate |
| `internal/app/collection_bt.go:18 queueDownloadSource` | 手工BT和收集BT共用添加入口；事务大约从`:106`开始，新binding应在同一事务写入 |
| `internal/app/collection_bt.go:40–65` | requestId和内容算法身份双层去重。新series元数据必须参加同UUID重试一致性检查，不能静默改写已接受意图 |
| `internal/app/downloads.go:22 downloadAddInput`、`:263 readDownloadSource` | JSON和torrent multipart参数；multipart字段白名单必须一起扩展，否则种子入口无法带剧集信息 |
| `internal/app/torrent_search_download.go:21 searchDownloadDuplicate` | 搜索缓存过期前先恢复已接受UUID；新增元数据须一起对账，保留已接受请求跨重启恢复能力 |
| `internal/app/download_import.go:254 syncImport`、`:317 importCovered` | 验证真正的文件覆盖才完成导入。剧集关联应在完成判断前已写入，否则任务会显示imported但还没有剧集 |
| `internal/app/downloads.go:703 downloadItems` | 已导入文件列表直接复用Item，加入Episode DTO后可从下载中心直接跳到剧集 |
| `internal/app/collection_preview.go:359 collectionCreateTask` | 有时效预览转换为持久化不可变意图；新增series必须进入重试比较，同时不能修改worker的无关旧operation digest |
| `internal/app/collection_store.go:37 collectionPlan`、`:293 insertCollectionTask` | plan已有可选episodePattern/episodeKey；新metadata用omitempty可保留旧JSON序列化。insert当前单条Exec，要额外binding时应改短事务，避免单独写binding竞态 |
| `internal/app/collection_import.go:266 importCollectionTask` | 先验证发布文件→确保绑定库→精确覆盖→同步标题→completed，导入失败和重试独立于传输 |
| `internal/app/collection_import.go:78 collectionAcquiredTitle`、`:97 syncCollectionTitles` | UAV标题最多1200字节，漫画512；历史名称修复绑定精确ready/version/active/revision。识别历史UAV集号要利用实际task.title，不改媒体文件名 |
| `internal/app/upload_process.go:417 importUpload` | 上传发布后通过共同扫描与collectionCovered验证；无需改收片/合并/发布协议即可自动识别分集命名 |
| `internal/app/media.go:17 openSource`、`:44 file` | 现有鉴权Range/HEAD、路径和版本门禁；播放剧集仍调用相同item file URL |
| `internal/app/sharing_access.go:29 memberRouteAllowed`、`:46 libraryAccessCondition` | 新增消费路由默认403，必须显式放行；库SQL条件只接受受信固定列名 i.library_id/l.id |
| `internal/app/server.go:router` | 像mediaAlbumRoutes/uploadRoutes一样增加videoSeriesRoutes注册方法即可 |
| `internal/app/collection_rules.go:13 collectionMultiEpisode`、`:40 collectionEpisodeKey` | 已有多集拒绝和显式季集区间：season0–999、episode1–9999；保持一致，不改变现有订阅业务语义 |

## Schema, backup and offline maintenance

当前头是11。新增12必须覆盖以下共同契约，不能只改启动器：

1. `internal/app/store.go:17 currentDatabaseSchemaVersion=11`、`:205`当前最后迁移。新增独立增量迁移，单个事务建表/索引并推进user_version=12；历史schema字符串冻结。结构冲突失败回滚，不能用CREATE IF NOT EXISTS接管未知表。
2. 参考 `internal/app/media_album_schema.go:32 migrateMediaAlbumSchema` 和 `:50 checkMediaAlbumSchemaStructure` 创建新迁移与STRICT/完整字段探针。
3. `internal/app/backup_verify.go:146`要求头等于当前常量，`:165`开始LIMIT0列探针，`:203`列出30张required core表，`:225`附近调用upload结构检查。增加新表数量/字段和新严格结构校验。
4. `internal/app/account_offline_store.go:50 supportsOfflineAccountSchema`当前仅5–11，`:140/:239/:269`家庭schema条件，`:210/:216/:222`回收/合集/上传条件都要包含12。离线维护只检查已有库，不迁移/恢复/扫描。新的12结构须明确检查，凭据修改保留剧集关系与任务绑定。
5. `scripts/verify_family.py:187/:336`、`scripts/verify_backup.py:170/:180`、`scripts/verify_uploads.py:738/:747`等当前头断言硬编码11，需要更新当前运行头证据。`verify_uploads.py:811`是真实冻结10→11旧库迁移用例，应升级期望到12但保留原始历史构造，不把current数据库手工改user_version称旧库。
6. `docs/api.md:97/:145/:389`与runtime/family/upload规格头说明同步。旧验收证据保持原日期/原头，不批量替换历史报告中的11。

## Verification plan

- 临时Go表驱动验证明确命名、Unicode剧名、多集歧义、season0/集边界、UUID目录跳过；执行后删除临时测试源。
- 新可复用Python集成脚本启动真实隔离app与fake qB协议服务，真实可解码MP4样本走下载选集→发布→扫描→剧集查询→item Range→进度→重扫/restart。假引擎标为协议证据，不声称真实BT peers。
- 同库同剧多季、不同库同名、普通电影、手工纠错跨重扫、解除关联跨重扫、同UUID元数据冲突、取消/入库重试、已回收/缺失/冻结文件、成员授权/无权限均需要覆盖。
- 若一次历史回填在启动运行，使用有界分页、先关闭rows再调用关联方法，避免一连接死锁；不在迁移事务里扫描文件。
- 原 `scripts/verify.py`、`scripts/verify_downloads.py`、相关family/backup/offline/upload回归；Go格式/vet/test/build，前端typecheck/build和实际浏览器选集/自然播完下一集。
- `.runtime/`保存临时二进制、媒体、数据库、证据；交付仅记录实际执行的计数和hash，清除生成测试源及临时运行产物。目标NAS/真实站点/真实BT性能另行验收。

## Related specs

- `.trellis/spec/backend/runtime-contract.md`
- `.trellis/spec/backend/download-contract.md`
- `.trellis/spec/backend/collection-contract.md`
- `.trellis/spec/backend/uav-contract.md`
- `.trellis/spec/backend/upload-contract.md`
- `.trellis/spec/backend/family-sharing-contract.md`
- `.trellis/spec/frontend/video-playback-contract.md`
- `.trellis/spec/guides/cross-layer-thinking-guide.md`
- `.trellis/spec/guides/code-reuse-thinking-guide.md`

## Caveats / Not Found

- Codegraph CLI可正常运行：`python -B scripts/project_env.py -- node D:/adunsoftware/nodejs/node_modules/@colbymchenry/codegraph/npm-shim.js query <symbol> --limit N`。现有索引部分行号落后于最新来源标题改动，报告行号以当前源码rg结果为准。
- 仓库没有已有公共series/episode实体，也没有现成季表；个人合集语义不适合直接充当剧集。
- 未发现后端自动转码服务；现有播放器原生Range/MSE传输保持当前兼容性边界，不应承诺所有codec自动可播。
- 官方Jellyfin命名文档检索尝试未返回可读结果，本建议以已有代码约束和保守单集识别为基础，不据此增加外部依赖或声称最新外部格式兼容。
- 所有真实连接记录未读取；报告只涉及本地代码与安全的 `ssh instabox`别名约定。
