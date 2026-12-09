# Research: UAV 视频下载入库标题传递

- Query: UAV 插件已经取得视频标题，为何入库名称不一致；如何复用 JMComic 标题机制且保留发布、版本与用户状态边界。
- Scope: internal
- Date: 2026-12-09

## Findings

### 根因与完整数据流

- `internal/collectionworker/uav.go:383` 的身份摘要绑定站点、视频 ID 和 `safeTitle(media.Title)`；`:393` 将同一安全标题写入预览。`:477` 固定生成 `media.mp4`，`:521` 要求只有这一受控 MP4 成品。文件名不是作品名，不能通过改名破坏受控产物约定。
- `internal/app/collection_preview.go:298-307` 已对 UAV 使用 1200 UTF-8 字节预览标题预算，并将执行端标题写入 `p.Title`；`:437` 创建的持久任务 `CollectionTask.Title` 正确保存 `p.Title`。标题未在获取、预览或任务创建时丢失。
- `internal/app/jobs.go:253` 在扫描每条路径前正确通过发布门禁，`:316` 的普通文件分支却总向 `indexItem` 传入空标题。`:417` 以 basename 去扩展名生成名称，因此 `media.mp4` 入库为 `media`。
- `indexItem` 当前仅在 `isDir && library.Type == "comic"` 时接受来源标题（`:421-426`）。即使文件分支传入 UAV 标题，也必须扩展此条件，否则仍会被置空。
- 同一 upsert 的标题更新受非空来源标题控制（`:431-432`），保留 `(library_id,relative_path)` 唯一项、用户独立状态、无文件版本变化时的 enrichment。可以复用此实现，不应删除并重建 items。

### 可复用机制与建议修改点

1. `internal/app/collection_import.go:38-57` 的门禁任务查询已读取 `kind,content_type,title`；`downloadPublication.comicTitle` 当前只携带 JMComic 标题。可扩展为通用受信来源标题，或者添加独立视频标题字段，但不要复制整套门禁。
2. `collectionJMComicTitle`（`:76-87`）只允许 JMComic/comic 且限制 512 字节。扩展时保持原漫画规则，并仅为 UAV/video 使用 1200 字节预算，拒绝空白、非法 UTF-8、控制字符和明显 URL 等异常历史数据，返回原始合法值，不重新截断或拼接。
3. `downloadGate.collectionComicTitle`（`internal/app/download_gate.go:65` 起）在已获准路径后通过发布祖先查标题，并复用目录身份别名。视频应要求精确命中发布清单的普通文件；漫画仍使用已选目录集合。标题存在不能放宽 ready、清单、size/mtime 或路径检查。
4. 文件别名处理应沿用 `gate.allow` 的目录策略：对普通文件解析父目录别名，再拼接 basename。`resolveAlias` 用目录的 `os.SameFile` 身份，不应把普通文件路径直接当作目录解析。若复用 mountinfo 路径映射，仍以已通过门禁的真实同一文件为前提。
5. `jobs.go` 文件分支仅在 `library.Type == "video"`、普通文件且门禁提供 UAV 标题时向 `indexItem` 传递标题；普通视频、BT、web、local 等无来源标题保持现有命名行为。
6. 业务日志只记录同步的任务/库/数量等标识，不记录标题、查询或上游地址（UAV 日志隐私契约）。

### 历史纠正与精确版本绑定

- `syncCollectionJMComicTitles`（`collection_import.go:89-145`）是现成历史修正入口。先校验 kind/type/title、Ready、库绑定及 finalPath，再持有 `recycleMu.RLock`，核对库类型和包含关系。
- `collectionImportTargets`（`:215-232`）已能将视频按每个匹配扩展名文件形成 path→size 清单；漫画仍按图片直接父目录聚合。可复用，不要按文件名 `media` 或全库标题模糊匹配。
- 视频版本必须取精确文件路径对应的 `file.ModTime`；漫画目录仍取直接图片的最大 mtime。`importCollectionTask:275-290` 已有同时支持两类的版本映射模式。
- 同步前 `collectionCovered`（`:235-252`）核对库、路径、missing、activeRecycleItem、size/mtime；同步 UPDATE 再精确约束 `type='video',is_dir=0` 或 `type='comic',is_dir=1`，并保留 `EXISTS(collection_tasks id/revision/ready/library/title)` 的 CAS，避免旧快照覆盖新事实。
- `importCollectionTask:265` 已在文件版本复核成功后继续，`:295-300` 在已覆盖的早返回前执行同步；扩展该调用即可让 retry_import 纠正名称而不重下载。
- `internal/app/collection_runtime.go:316-354` 的 `verifyCollectionPublished` 每轮最多 256 条、按 rowid 游标轮转，先 `collectionValidateFiles`，失败冻结 ready，成功才同步标题。扩展这一现有调用可自动修复 completed UAV 历史条目，不需要全表迁移或新的定时器。
- 用户收藏、标签和播放进度不在 items 标题更新中；只修改 title/updated_at，应保留 ID、路径、size/mtime、媒体属性和所有用户状态。
- 回收、missing、文件变化、库已删除/类型变更、无标题及错误 kind/contentType 均应保守跳过。不要因标题修复恢复访问或重建条目。

### 验证建议

- `scripts/verify_uav.py:283-291` 的 `verify_video` 已验证单个真实 MP4 入库和 Range，但没有名称断言。添加 `item.title == task.title` 可以直接捕获当前 bug；该方法也供 `verify_uav_full.py` 使用，可覆盖手动线路和链接适配器。
- 基础 UAV fixture `:161` 搜索标题与 `:177` resolve 标题目前不同。若要验证 search→preview→task→item 一致，应让特定 fixture 的 search/resolve 给出同一作品标题；产品权威值应始终为接受的 preview/task 标题，不依赖短期搜索缓存。
- `:178`、`:361` 已有 200 个中文字符（600 字节）长标题 fixture，但当前只预览。应真正下载入库该 fixture，确认不会误用漫画 512 字节预算；另覆盖中文标点和可展示路径字符，磁盘仍为 `media.mp4`。
- 参考 `scripts/verify_jmcomic.py:298-338`：隔离库写回旧标题，执行重扫和 retry_import，验证条目标题恢复、ID/收藏/标签/进度保持且 downloader 次数不变。
- 参考 `verify_jmcomic.py:446-464`，在 UAV 基础脚本 `:422-430` 的重启前写回旧 `media` 标题，重启后有界等待历史发布复核自动纠正，无需手动扫描。
- 临时 Go 专项测试可覆盖 invalid title、ordinary local/BT/web、unready、file version changed、wrong library、recycled item、stale revision 与门禁别名。执行后删除新增临时 Go 单元测试源，保留可复用 Python 集成脚本。

## Files Found

- `internal/collectionworker/uav.go` — 安全标题、身份及受控 `media.mp4` 输出。
- `internal/collectionworker/tools.go` — 现有 `safeTitle` 归一化，不能被更短消息截断规则替代。
- `internal/app/collection_preview.go` — UAV 1200 字节标题预算和任务持久化。
- `internal/app/download_gate.go` — publication、扫描/读取门禁、目录别名和来源标题查找。
- `internal/app/jobs.go` — 文件名派生标题与索引 upsert 断点。
- `internal/app/collection_import.go` — 标题合法性、精确覆盖、同步及入库重试。
- `internal/app/collection_runtime.go` — 已发布任务的有界历史复核。
- `scripts/verify_uav.py`、`scripts/verify_uav_full.py` — 真实应用/worker/FFmpeg、协议工具 fixture 的回归入口。
- `scripts/verify_jmcomic.py` — 可复用的重扫/重试/历史标题修正验证模式。

## Related Specs

- `.trellis/spec/backend/uav-contract.md` — UAV 标题预算、固定单 MP4、日志隐私及真实工具验证边界。
- `.trellis/spec/backend/collection-contract.md` — 精确发布/覆盖、独立入库状态、幂等和无覆盖发布。
- `.trellis/spec/backend/runtime-contract.md` — 稳定索引身份、独立用户状态、单连接数据库。
- `.trellis/spec/backend/download-contract.md` — 所有扫描/读取复用门禁、版本与别名验证。
- `.trellis/spec/backend/jmcomic-contract.md` — 当前漫画标题与路径分离的参考合同。

## External References / Versions

- 无外部研究需要；未修改依赖或协议。固定 UAV 3.8.4 源码/依赖身份沿用现有规范。

## Caveats / Not Found

- 已使用 `codegraph.cmd query indexItem --limit 3`、`query collectionImportTargets --limit 3`、`callers indexItem --limit 5`；执行前加载 `scripts/project-env.ps1`。索引仍显示旧行号/签名（indexItem 尚无标题参数），因此以上引用以本次当前源码为准，没有刷新索引。
- 研究只证明本地源码链路；尚未执行功能回归，不代表上游站点、Docker 或目标 NAS 验收。
- 未读取真实 SSH 连接记录或操作生产数据。原有其他任务与用户编辑均保留。
