# Research: 漫画下载、章节产物与漫集身份

- Query: 从既有下载任务中提取作品和章节信息，规划多章节漫画自动聚合为漫集；核实跨任务身份、目录序号、历史回填和重复副本。
- Scope: internal，仅只读调研现有仓库；不访问真实站点、不读取真实连接记录、不修改业务代码。
- Date: 2026-12-19
- Task: `.trellis/tasks/archive/2026-12/12-19-comic-series-plan/`。调研开始时 `.trellis/.current-task` 尚指向其他任务，主会话随后已激活本任务；输出始终按明确委派目录保存。

## Findings

### 1. 文件与规范

| 文件 | 已证实职责 |
| --- | --- |
| `internal/collectioncontract/models.go:51` | Worker 预览请求包含 `albumId`、可选 `chapterIds`；操作请求保留相同选择。 |
| `internal/collectioncontract/models.go:113` | `JMComicChapter` 提供 ID、标题、页数；`JMComicMetadata` 提供全本有序目录及规范化后的实际选章。 |
| `internal/collectionworker/jmcomic.go:328` | 预览通过固定桥接读取元信息，不下载图片；形成内容身份和章节元信息。 |
| `internal/collectionworker/jmcomic_bridge.py:329` | 固定数字章节目录及页文件名，不把上游标题写入路径。 |
| `internal/collectionworker/jmcomic.go:442` | 下载后比较预览章节元信息、页面总数、身份及精确页面路径，完整后才能取得待发布产物。 |
| `internal/app/collection_preview.go:124` | 应用生成预览、冻结私密请求，保存公开预览体。 |
| `internal/app/collection_preview.go:373` | 预览转持久任务；入库类型强制 comic，保存作品标题、来源及目标意图。 |
| `internal/app/collection_import.go:253` | 目录图片按直接父目录聚合为扫描目标，以大小及最新页 mtime 核实入库。 |
| `internal/app/jobs.go:222` | 扫描每个含直接图片的目录，登记为独立漫画 item。 |
| `internal/app/readers.go:246` | 既有阅读器按原 item 打开目录漫画或 CBZ，返回页面清单。 |
| `internal/app/video_series_store.go` | 已有剧集采用关系元数据与稳定原 item 的模式，可供漫集参考。 |

相关规范：`.trellis/spec/backend/jmcomic-contract.md`、`collection-contract.md`、`video-series-contract.md`、`recycle-contract.md`、`family-sharing-contract.md`、`backup-storage-contract.md` 及 `.trellis/spec/frontend/app-contract.md`。

### 2. 任务链路与关键数据

1. 前端单本预览提交 `sourceId,albumId,chapterIds?`。`web/src/components/CollectionJMComicDialog.vue:165` 的 `orderedChapterIds` 沿用上游目录顺序。批量入口 `:270` 对每个 album 独立请求全本预览，`:319` 独立提交；“批量若干本”并不是“同一本的章节”。
2. Worker `previewJMComic`（`internal/collectionworker/jmcomic.go:328`）返回 `JMComicMetadata`：`albumId`、全本 `chapters[{id,title,pageCount}]`、`selectedChapterIds` 和选择总页数。空请求 `chapterIds` 表示全本；显式选择规范为上游顺序。
3. 应用 `collection_preview.go:306-309` 保存完整 `p.JMComic`，并把显式请求章序规范化；`:336` 生成私密 `OperationRequest`，含 `albumId/chapterIds`，不含完整目录数组；`:364` 把完整公开预览写入 `collection_previews.body`。
4. 任务创建 `collection_preview.go:476` 保存 `SourceID`、作品 `Title`、`LibraryID`，并将预览的私密引用写入 `collectionPlan.PrivateID`。路径固定为 `complete/<taskUUID>`（`:480-481`）。
5. Worker 获取全部已选章节，逐页检查。`fetchJMComic:488-495` 比较冻结目录、页数和身份，`:497-533` 核对每个页面。只在所有所选章节完整时进入可发布状态；当前没有“多章任务中已下载好一章就提前发布一章”的行为。
6. 发布后应用重核文件，`collectionImportTargets` 按图片的直接父目录汇总；`collectionCovered:276` 按 `library_id,relative_path,size,mod_time` 核实实际 item，不能用扫描成功状态代替覆盖。
7. `importCollectionTask:338-343` 成功后写 `ItemIDs` 并标记 completed/imported。`ItemIDs` 由 Go map 目标遍历产生，数组顺序不是章节顺序，也不能作为 chapterId 的位置映射。

### 3. 章节目录到底按哪一种顺序编号

已证实采用**全本目录的 1 起始序号**，部分选章不重新从 1 编号。

- `jmcomic_bridge.py:439`：`chapter_order = {aid: i + 1 for i, aid in enumerate(self.metadata["chapters"])}`。
- `jmcomic_bridge.py:334-341`：按上述映射生成 `<ordinal:05d>` 子目录。
- `jmcomic_bridge.py:344-346`：图片使用该章真实页序号 `<page:05d>`。
- `fetchJMComic`（`jmcomic.go:509-514`）独立遍历**全本** `metadata.Chapters` 的 `i+1`，只对被选 chapterId 生成预期路径 `00003/00001` 等。

例如全本章序为 A、B、C，本次仅选 B/C，产物是 `00002/*`、`00003/*`。不能将有序所选数组第二项或 `ItemIDs` 第二项简单解释为 `00002`。后续上游插入章节还可能改变另一任务中的目录序号，所以目录 `00003` 不能作为跨任务章节身份。

建议新关系记录显式保存 `taskId,chapterId,ordinal,relativeDirectory,chapterTitle,pageCount,itemId`。跨任务用 chapterId；ordinal/relativeDirectory 只描述该任务快照，不能推导当前上游目录。

### 4. 现有持久数据可以恢复什么

| 位置 | 已有数据 | 局限 |
| --- | --- | --- |
| `collection_tasks` | 来源、标题、目标库、itemIds、发布文件、私密引用。 | 没有独立作品/章节关系；标题不能可靠区分作品。 |
| `collection_previews.body` | 较新 JMComic 预览的完整 `jmcomic.chapters/selectedChapterIds`。 | 很旧预览可能没有扩展元信息；任务没有专用 preview_id 列，需通过私密引用定位并核实来源及内容身份。 |
| `collectionPrivate.Request` | albumId、显式选择的 chapterIds、冻结设置、Worker PreviewID。 | 全本 chapterIds 为空；不保存完整目录和每章标题/页数。Worker PreviewID 也不等于应用本地预览 ID。 |
| Worker `savedOperation.Preview` | 接受操作时的完整冻结预览。 | 仅存在 Worker 私密持久状态；现有公开 GET operation DTO 没有此字段，不应让浏览器读取私密文件。 |
| 文件 manifest | 每张图片的路径、大小、mtime，可选 SHA256。 | 数字父目录只保存全本序号，没有原 chapterId。 |

证据：`collection_store.go:20-35`（私密记录）、`:37-48`（plan）、`collection_preview.go:364,401,476`（预览与引用）、`collectionworker/service.go:28-35`（savedOperation）、`collectioncontract/models.go:168-181`（公开 operation）。

仓库检索未发现 `DELETE FROM collection_previews` 清理路径，所以现存预览体是主要历史回填候选；这仅说明源码没有该清理流程，不证明任一实际部署的历史快照一定完整。回填时必须逐项核实数据存在、冻结 album/selection 与任务一致、章节目录到已发布路径的一一覆盖及现有 item 版本；不能联网刷新后用新目录覆盖旧数字序号。

旧全本任务若没有完整预览、也没有可信冻结目录，只能恢复 albumId，**不能**从不可逆内容 identity 或 `00001` 路径反推出原 chapterId。应保留普通漫画并记录跳过原因，不做猜测式合并。

### 5. 作品键、sourceId 和现有去重

已证实内容身份和任务指纹并不以 sourceId 或 libraryId 作为组成部分：

- `jmcomicIdentity`（`internal/collectionworker/jmcomic.go:352-372`）以 albumId、全本页数、有序章 ID 等构成哈希；显式选章另包含去除显示标题后的每章元信息和选择。
- `collectionCreateTask`（`internal/app/collection_preview.go:412`）任务 fingerprint 为 `kind + private.Identity + profile + contentType`；不同目标库或 sourceId 并不自然产生不同 fingerprint。
- `collection_store.go:307` 查已有 fingerprint，数据库该列唯一；新 UUID 的相同指纹可能直接返回已有任务冲突。`request_id` 再试还额外比较目标库及建库意图（`collection_preview.go:413-420`）。

因此，`sourceId+albumId+libraryId` 能用于**保守聚合作品键**，但不等于现有下载去重规则；不能在漫集展示任务里默默扩大下载去重范围。

对 sourceId 的判断：它是应用的来源配置身份，JMComic 上游编号具有固定插件语义，而镜像、网络、预算等配置与内容身份分开。源码没有提供“所有不同来源配置一定属于同一个可信编号命名空间”的显式契约，也没有跨 provider 作品对照表。两种策略均可实施：

1. **建议首版保守采用 `(libraryId,sourceId,albumId)`**：同一来源的分次下载自动归集；不同来源和不同库不自动合并，避免将不相干内容混在一起。来源暂时禁用不应拆散已发布漫集；关系应保留冻结 sourceId，不能依赖在线来源查询。
2. 将来显式建立可信 `providerNamespace`，再采用 `(libraryId,providerNamespace,albumId)`，把来源配置作为出处单独保存。允许同一服务镜像归集，但需要先有清晰 namespace 契约与迁移规则。

作品名只作展示，不作主键。章数按不同 chapterId 计算，不能按 item 个数或同名卡片数计算。

### 6. 同章多副本和历史状态

不同显式选择具有不同 identity，重叠选择如 `{A,B}` 与 `{B,C}` 可产生两个物理 B。上游目录/页数变化也可能产生新的下载身份。应保留全部原 item、路径、进度、收藏，关系允许同一 `(series,chapterId)` 关联多个 item。

- 漫集有效章数：在当前账号、库授权、missing/recycle 和发布版本过滤后，对 chapterId 去重。
- 章节表可展示可用副本数；默认阅读入口优先当前账号已有进度的有效副本，再使用确定性规则选择一项。规则需在产品方案中明确；不自动合并不同副本的阅读进度。
- 同 chapterId 的多个副本不能使 1 章作品满足“2章”阈值，也不能形成上一/下一章循环。
- 回收、文件版本失效或撤销库授权后，列表数量、封面和章节导航应使用相同可见谓词；保留关系以便恢复。
- 下载失败/取消、Worker acquired 未发布、未完成实际扫描覆盖的章节，不作为可阅读章计数。
- 当前多章任务整体完整后发布；一个任务失败不影响已由另一成功任务发布的章节。重试原任务不新增关系或改变原 item 身份。

### 7. CBZ 和目录漫画的扫描单位

- `jobs.go:264-305`：漫画库每个含**直接**图片的目录登记一个 `isDir=true` item，size 为直接图片和、mtime 为最新页；一个作品父目录本身没有直接图时不会被当作漫画。
- `jobs.go:306-325`：普通受支持文件独立登记；CBZ 为独立 item，读取由 `readers.go:158-197` 的 `archivePages` 处理。
- `readers.go:200-243`：目录阅读器只列当前目录直接图，不递归读取子章；`comic:246-285` 在目录和 CBZ 间分派。
- 本次 JMComic 固定产物是图片章节目录，而非 CBZ（`jmcomic.go:517-521` 限制 .jpg/.gif）。BT/上传/本地 CBZ 没有 JMComic album/chapter 事实时，不能照搬此自动归集规则。
- 已有“漫画阅读器分组”是单个 item 的连续图片分页/挂载分组，不是跨 item 的章节或作品关系。参见 `.trellis/tasks/archive/2026-12/12-08-comic-reader-groups/research/reader-groups.md`。

### 8. 可行方案对比

| 方案 | 做法 | 收益 | 代价/边界 |
| --- | --- | --- | --- |
| A. 每次读列表按下载任务临时分组 | 将一个 collection task 的 itemIds 包成一个漫集。 | 可快速做概念验证，少改存储。 | 任务不等于作品；分次下载分裂、map itemIds 无序、标题重复；难做正确分页、搜索、历史及同章去重，不推荐正式首版。 |
| B. 持久作品/章节/副本关系（建议） | 接受任务时冻结安全章节描述；发布入库精确覆盖后绑定原 item；按稳定作品键跨任务聚合。 | 身份、分页、回填、ACL、回收和阅读导航可统一；保留原媒体与进度。 | 需要 schema/DTO/查询/UI 以及备份/离线兼容切片；必须覆盖历史缺信息和重复章。 |
| C. 依靠标题、数字目录或合并物理目录 | 把同名漫画/同目录文件推测为一本或移动为统一物理目录。 | 表面无需上游元信息。 | 会误并作品，破坏 complete UUID、清单和做种/发布边界，不能可靠区分章节，当前不采纳。 |

建议沿用视频剧集的“关系元数据+稳定原 item”方向，但不用视频的标题识别规则：JMComic 已有强作品/章 ID，应直接使用。漫画没有季号，按冻结目录序号和 chapterId 提供顺序；同章副本保留，不设丢弃副本的唯一 item 坐标约束。

### 9. 实施时的最小验证集合

- 单章、多章、非连续部分选章 B/C 的目录映射；分两次任务下载 A 和 B 后自动聚合。
- 重叠选择 A/B 和 B/C 只计 3 章，B 的两个 item 和进度保留。
- 同名不同 album、同 album 不同来源/不同库按既定隔离策略处理。
- 队列、失败、取消、未发布和未扫描覆盖不增加有效章数；原任务重试/应用重启不重复新增。
- 既有预览可回填、没有完整快照的旧全本任务安全跳过、上游目录更新不污染旧序号。
- 回收/恢复、缺失、ready 撤销、页大小/mtime 变化、家庭账号 ACL 对章数/封面/导航一致生效。
- 保持原漫画 item、收藏、标签、阅读进度、原页面端点及阅读器图片分组能力。
- 实施 schema 增量时连同快照精确结构校验、离线维护版本和 future-version 回归一起更新；迁移过程不联网、不读媒体内容、不扫描文件系统。

## External references

无外部资料、无新依赖选型。仓库固定 JMComic 依赖版本为 2.7.12；这里的目录与元信息结论均来自项目的固定桥接与 Go 验证代码，不代表真实站点的当前可用性。

## Caveats / Not Found

- 本文只记录静态源码调研与待实施建议，没有运行真实下载、数据库迁移或浏览器验收，不构成漫集功能已完成的证据。
- “至少两个本地已发布并入库的不同章节才显示漫集”与“目录多章但只下载一章也显示漫集”由主会话向用户确认；本研究不替用户选择。
- 未发现独立漫画作品/章节持久关系，也未发现公开 DTO 已有对应字段；现有个人漫画合集是用户主动组织的另一种功能。
- 实际历史预览是否完整、是否保留 Worker 私密操作文件，要由后续隔离验收和部署数据审计确认；不能仅凭源代码宣称历史全部可修复。
- 不建议为了漫集展示顺带改变 collection fingerprint、任务状态机、目录布局、文件发布门禁或现有全任务完整性要求。
