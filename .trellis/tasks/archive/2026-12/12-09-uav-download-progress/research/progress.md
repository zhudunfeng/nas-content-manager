# Research: UAV 下载任务进度采集与展示

- Query: 定位 UAV 搜索后单条及多选下载的任务进度链路，给出可验证的真实字节/分片进度协议、重试语义和前端展示方式。
- Scope: mixed（当前仓库实现与固定版本 yt-dlp 官方源码）
- Date: 2026-12-09
- Research baseline: 下列仓库行号来自实现前快照；并行实现会使行号移动，按方法名定位。

## Findings

### 文件与既有行为

| 文件 | 说明与定位 |
| --- | --- |
| `internal/collectionworker/uav.go` | `uavYTDLPVersion`（31）固定 `2026.10.26`；`fetchUAV`（399）负责最多 7 次候选线路尝试；`fetchUAVMedia`（437）执行下载、remux 与完整解码校验。 |
| `internal/collectionworker/tools.go` | `limitedOutput`（27）、`runTool`（105）提供输出上限、受管进程与安全错误归类；`webArguments`（294）继承 `--no-progress`。 |
| `internal/collectionworker/service.go` | `operationHTTP`（约369）直接返回内存操作快照；`execute`（476）在最新操作对象写入结果；`saveLocked`（521）在全局互斥锁内更新时间并原子保存 JSON。 |
| `internal/collectionworker/retry.go` | `retryHTTP`（18，重置约64）清除旧结果并重新排队；新增进度必须一并清除。 |
| `internal/collectioncontract/models.go` | `JMComicProgress`（119）与 `Operation`（145）已有可选进度字段示例；`Bytes` 表示最终验证产物大小。 |
| `internal/collectionworker/jmcomic.go` | `fetchJMComic`（416）及 `updateJMComicProgress`（535）展示进度采集、预算校验和快照写入模式。 |
| `internal/app/collection_jmcomic.go` | `collectionAttachJMComicProgress`（122）以 2 秒请求读取 worker，再校验操作 ID、kind、requestHash 和进度预算。 |
| `internal/app/collection_api.go` | 任务列表（650）只读数据库事实；任务详情（684）附加 JMComic 进度，是 UAV 对应入口。 |
| `internal/app/collection_models.go` | `CollectionTask`（约150）已有可选进度 DTO，无需数据库迁移。 |
| `web/src/types.ts` | `CollectionJMComicProgress`（419）和 `CollectionTask`（671）提供兼容字段扩展位置。 |
| `web/src/components/CollectionTaskDialog.vue` | 已有安全整数校验（32）、3 秒活动轮询（40）、请求取消与修订守卫（45）、状态/入库展示及原生 progress（116）。 |
| `web/src/components/CollectionUAVDialog.vue` | 批次结果行（461）有“查看任务”入口（473），可进入统一任务详情。 |
| `web/src/components/CollectionCenter.vue` | 任务行（347）有持久化任务状态、入库状态与详情入口。 |
| `scripts/verify_uav.py` | 隔离 worker/app/SQLite/真实 FFmpeg 验证框架；下载替身（111）可扩展为分块写入并输出固定进度。 |
| `scripts/verify_uav_full.py` | 线路选择、候选失败及回退验证入口。 |
| `scripts/verify_uav_search_batch.py` | 上个任务的多选、部分失败恢复、入库名称及播放器浏览器回归。 |
| `scripts/verify_jmcomic_advanced.py` | 中间进度轮询断言（88）可复用其观察真实任务 API 的方法。 |

检索先使用已有 CodeGraph。索引报告 current、321 files / 7570 nodes，但 `fetchUAVMedia` 返回行号 436，当前源码起始437，说明引用行号仍应以源码复核，不需要为本任务重建索引。Node shim 可由项目环境执行；`.cmd` 不能经环境包装器隐式调用 shell。

### 当前缺失的进度链路

`fetchUAVMedia` 使用继承的 `--no-progress` 并调用聚合输出的 `runTool`（约470），直到子进程结束才能获得输出，故无法提供下载中的变化。`uav_bridge.py` 只处理搜索、探测和线路解析，不执行下载，不应在 bridge 中添加虚构下载进度。

下载结束后仍有固定 `media.download` 文件校验、SupJav 必要归一化、FFmpeg remux（约501）、完整解码（约506）及最终 `media.mp4` 校验。现有 FFmpeg `-progress pipe:1 -stats_period 86400` 仅用于确认完整解码结束，不代表传输进度。yt-dlp `finished` 只能结束 downloading 阶段，不能直接确认任务 acquired / published / 入库完成。

`Operation.Bytes` 和任务 `bytes` 必须保持验证后产物大小；不能把实时传输字节写进该字段。新增可选 `uavProgress`，适配旧 worker 未携带字段的情况，可避免数据库迁移及请求摘要变更。

### 官方固定版本进度协议与输出通道纠正

对项目固定版本 **yt-dlp 2026.10.26** 的 README 与实现作了源码核对。官方明确不推荐解析普通控制台输出，应使用 `--progress-template` 等受支持输出（README 约2066）。本任务只使用官方进度字段，不解析装饰百分比或错误文本。

推荐参数：

```text
--progress
--newline
--progress-delta 1
--no-colors
--progress-template <下面的固定模板>
```

固定 TSV 模板如下，`\t` 在此仅为文档表示，传入 argv 时应使用真正制表符：

```text
download:UAV_PROGRESS\t%(progress.status)s\t%(progress.downloaded_bytes|0)s\t%(progress.total_bytes|0)s\t%(progress.fragment_index|0)s\t%(progress.fragment_count|0)s
```

按项目约定只对 UAV 下载显式移除或覆盖继承的 `--no-progress`。README 约1301确认 `|0` 是缺失值默认文本，避免出现 `NA`；`s` 保留原数字字符串，由 Go 严格校验整数，避免 `d` 在模板端先截断异常小数。模板不包含 `info`、标题、路径、URL 或请求头。

**纠正早期研究口头结论：本调用的进度在 stdout，而非 stderr。** `YoutubeDL.py` 664–669 将 `_out_files.out` 指向正常 stdout，仅 `logtostderr` 时转 stderr；初始化约864的 `logtostderr` 条件是默认输出模板为 `-`，当前项目固定输出 `media.download` 不满足。`downloader/common.py` 293–302 在 newline 模式用 `BreaklineStatusPrinter(ydl._out_files.out)`。因此必须流式处理 stdout，stderr 仍保留现有有界诊断和存储错误归类。

`YoutubeDL.py` 398–422 对字段的官方定义：

- `downloaded_bytes` 是下载器已落盘字节，不能称为已验证成品字节或精确网络带宽。
- `total_bytes` 是确切总字节，未知可能缺失；`total_bytes_estimate` 仅为估算，不进入百分比协议。
- `fragment_index` 是已完成分片计数；`fragment_count` 为可用时的总分片计数。
- 至少成功结束时会触发一次 `finished`；不能保证开始时已知总量。

`fragment.py` 270–272 仅在一个分片结束时递增 index，275更新磁盘字节，285–310负责结束快照。`common.py` 373–377 的 progress delta 节流只限制 downloading，结束记录仍输出。`common.py` 379–382 的普通百分比可能使用 estimate，故不能采信 `_percent_str`。

### 流式解析与资源约束

单行必须固定 6 列：marker、status、下载字节、确切总字节、完成分片、总分片。只接收 `UAV_PROGRESS`，status 限定 `downloading` / `finished`，数字限定十进制非负整数、拒绝溢出/符号/小数/科学计数。未知数字使用0。单行上限建议512字节，非协议输出仍适用现有聚合有界空间；已消费的有效进度行不能累计进64KiB缓冲，否则长下载会因正常进度记录过多而失败。

UAV 专用流式 runner 必须保留现有 `runTool` 的所有关键保证：固定可执行文件、无 shell、受控环境、进程树配置、CommandContext 取消、WaitDelay 3秒、受限 stderr/普通 stdout、清理错误以及固定安全错误分类。不得通过放大/取消输出上限来实现实时进度，不公开原始工具输出。

进度回调不改变存储错误归类。未知或错误记录不得转成“100%”；解析失败策略需由实现明确并测试。任一分母为正时须大于等于分子，下载字节/已知总字节须在既有下载预算（最大操作预算一半）以内。同一候选内计数只能单调前进；未知分母可以由0变为确切值，不接受倒退或冲突的已知分母混淆快照。

### 已确认 DTO 与生命周期

父任务决定统一使用 `stage`（不是早期讨论的 `phase`）。建议对操作和任务详情使用同一可选结构：

| 字段 | 类型/约束 | 语义 |
| --- | --- | --- |
| `stage` | resolving / downloading / remuxing / validating / ready | 当前采集阶段，不覆盖任务及入库状态。 |
| `attempt` | 整数1..7 | 本次 acquire 内的候选线路尝试；不是累计 `Operation.Attempts`。 |
| `downloadedBytes` | 非负 int64 | 当前候选实际落盘字节。 |
| `totalBytes` | 非负 int64，未知0 | 仅 exact `total_bytes`。 |
| `completedFragments` | 非负整数 | 当前候选已完成分片。 |
| `totalFragments` | 非负整数，未知0 | 可用时的确切分片总数。 |
| `updatedAt` | 合法时间戳 | 当前进度快照采集/阶段变更时间。 |

`fetchUAV` 已有最多7次候选尝试，自动线路回退会先清理失败候选临时文件并重新预留预算。切换候选必须先增加 attempt、清零字节和分片，再进入 resolving/downloading，避免把不同线路的字节拼接。显式 retry 清除整个 `uavProgress`，重新执行时 attempt 从1开始。

阶段变化立即持久化；下载中快照最多每秒持久化一次，避免每个分片写盘。应按既有 `saveLocked` 顺序保存，完成/失败/取消/恢复时保证最后快照与操作状态一致。`saveLocked` 的当前约束是在全局 mutex 内 JSON 序列化、fsync 与 rename；本次只做有界节流，若改异步写盘必须另行处理同一操作旧快照覆盖新快照的排序与版本问题。

任务 state 始终高于进度 stage：queued 表示排队；running 才展示活动传输阶段；取消、失败、恢复、acquired、published 与 importState 表达真实任务事实。`ready` 只是源产物通过校验的阶段，不能让旧快照覆盖失败、取消或尚未扫描入库的状态。

### API 与前端展示

复用 JMComic 详情附加模式，为 UAV 单独增加短超时（现有模式2秒）worker GET；验证 operation ID、kind、requestHash 与当前私有请求的 canonical digest，并校验预算、字段组合和时间。worker 不可用应保持任务详情本身200，可选进度缺失/标记不可用；不能让基础任务事实消失。

任务列表维持数据库读取，不为每行追加 worker 请求。UAV 批次保留每行“查看任务”进入详情，因此单条、多选使用统一进度源与轮询。可将入口文案明确为查看进度，但不能把“已受理”当作下载已完成。

详情已有活动时3秒、非活动10秒轮询，隐藏页面暂停、销毁 abort/timer 清理、单飞请求和修订守卫，可直接复用。展示顺序：有确切 totalBytes 时按字节展示；否则有确切 totalFragments 时按分片展示；均未知时用不确定 progress 加已下载字节，不计算虚构比例、速度或 ETA。错误/断连时上次快照须标为非最新；重开详情从 API 读取快照；终态和入库状态优先于百分比及旧 stage。

### 可复用验证入口与建议矩阵

`scripts/verify_uav.py` 下载替身已识别私有 info 与固定 `media.download`，可扩展固定样本分块写入、输出上述 TSV 并适当延迟；这样通过真实 worker/app API 观察中间快照、最终文件、发布和入库。它验证的是协议与集成，并不自动证明真实 yt-dlp 模板行为。

| 场景 | 必须观察 |
| --- | --- |
| 已知字节总量 | 中间字节真实变化、分子不超过分母、最终文件及原 title 入库正确。 |
| 只有分片总量/全未知 | 使用分片比例或不确定展示，不把 estimate 显示为确切百分比。 |
| 下载完成后 remux/validation | 100%下载后仍显示后续阶段，入库状态独立。 |
| 线路回退 | attempt 增加，旧字节/分片清零，不沿用失败线路分母。 |
| 显式重试 | 旧快照清除，重新从 attempt1开始。 |
| 取消/失败/恢复 | 操作状态覆盖最后 downloading/ready；进程正常清理。 |
| 刷新/关闭重开 | 读取持久化快照，不依赖前端局部累计。 |
| worker短暂断连 | 详情事实仍可见，旧快照标记过期或进度不可用。 |
| 过长行/溢出/负数/混入信息 | 资源上限和安全错误仍有效，不泄露原始输出。 |
| 长任务大量合法进度行 | 已消费行不累计至普通64KiB上限。 |
| 多选批次 | 每个UUID可查看独立进度，既有部分失败恢复与标题一致性通过回归。 |

还应在可用时用项目固定真实 yt-dlp 与本地 HTTP 有限媒体做一次模板烟测，确认真正 tab、缺失字段0和 stdout；不依赖第三方站点。现有浏览器完整脚本与 `verify_uav_full.py` 是回归基础；不生成永久单元测试源。

### External references（官方固定版本主源）

所有引用均为项目固定 tag `2026.10.26`，不是浮动 master：

- [README：verbosity/progress options](../../../../../local/markdown-network-endpoints.md#net_url_0456)：804–818 的 newline、progress-template、progress-delta；约2066的结构化输出建议。
- [README：output-template](../../../../../local/markdown-network-endpoints.md#net_url_0457)：约1301–1309的 `|default` 与 s/d/j 转换，约1458缺失字段默认NA。
- [YoutubeDL.py](../../../../../local/markdown-network-endpoints.md#net_url_0458)：398–422字段语义；664–669 stdout选择；1518模板求值。
- [downloader/common.py](../../../../../local/markdown-network-endpoints.md#net_url_0459)：293–302 newline打印器；318–336模板上下文；351–382完成/节流/估算百分比。
- [downloader/fragment.py](../../../../../local/markdown-network-endpoints.md#net_url_0321)：270–310完成分片计数与最终字节快照。

本研究只在内存中读取官方固定源码，没有下载可执行文件或修改运行时依赖。

### Related specs

- `.trellis/workflow.md`：研究持久化、按任务推进及质量门禁。
- `.trellis/spec/backend/uav-contract.md`：UAV identity/预算/产物、工具固定版本、下载安全与标题一致性。
- `.trellis/spec/backend/uav-access-contract.md`：既有来源、身份与网络访问边界。
- `.trellis/spec/frontend/app-contract.md`：JMComic详情轮询/可选进度、UAV多选批次与稳定UUID。
- `.trellis/spec/guides/private-connection-records-guide.md`：不把私有连接记录写入研究和验证产物。

## Caveats / Not Found

- 研究阶段未改业务代码、未运行实现后的构建或集成验收；验证结果须由实现/检查阶段写入对应证据。
- 真实固定版本 yt-dlp 的本地 HTTP 模板烟测尚未执行；官方源码已核对模板默认值、字段和 stdout通道。
- 早期讨论误称进度来自 stderr，已明确纠正为当前 argv 条件下 stdout；若以后改为 stdout媒体输出或启用 logtostderr，必须重新确认通道。
- 快照持久化沿用全局锁内IO是现有架构约束；节流可控制频率，但不能宣称已消除所有并行任务写盘竞争。
- 下载器提供的是已落盘字节与可用确切分母；无法据此精确推算总任务时间、入库百分比或校验阶段百分比。

> `NET_` 网络端点与来源见[本地记录](../../../../../local/markdown-network-endpoints.md)。
