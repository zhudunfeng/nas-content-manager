# Research: 浏览器大文件分片上传模式与本项目适配

- Query: 比较自有固定分片 API、tus、S3 multipart 直传，确定适合现有 NAS 本地文件、Go HTTP 和 SQLite 架构的可恢复上传边界。
- Scope: mixed（本地代码与官方在线文档）。
- Date: 2026-12-10。
- Delivery: 研究与方案建议；未实现、未运行上传基准或生产验收。

## Findings

### 1. 本地代码证据与可复用模式

| 文件位置 | 已确认事实与对上传的影响 |
| --- | --- |
| `go.mod:3`、`go.mod:11` | 模块声明 Go 1.26.0，使用 `NET_HOST_0033/sqlite v1.62.0`；当前依赖没有 tus 或 S3 SDK。声明版本不等于本机实际编译器版本。 |
| `web/package.json:14`、`web/package.json:16` | Vue 3、TypeScript、epubjs；没有 tus-js-client 或专用上传组件依赖。 |
| `internal/app/server.go:138` | 主服务 `ReadTimeout=30s`，未设置全局 `WriteTimeout`。新的上传分片若在慢速网络超过 30 秒会受到读取截止时间影响，必须针对上传路由设计受限读取预算；不能靠前端无限重试解决。 |
| `internal/app/server.go:280`、`internal/app/server.go:304`、`internal/app/server.go:315` | 所有写请求经过安全中间件；普通正文上限 64 KiB，仅种子 multipart 和下载选集有精确例外。媒体上传新增精确匹配路由及对应上限，禁止扩大所有 JSON 请求额度。 |
| `internal/app/server.go:355` | admin/viewer 默认拒绝式路由准入，viewer 只能访问显式成员路由。上传属于写入源媒体，首期建议仅 admin，新增权限需要单独产品决策。 |
| `internal/app/config.go:18`、`internal/app/config.go:20`、`internal/app/config.go:27` | 存在 DataDir、MediaRoots、MinFreeBytes；当前 MinFreeBytes 是衍生物余量，不能直接充当上传全局容量预约机制。 |
| `internal/app/store.go:32`、`internal/app/store.go:37` | SQLite 本地文件，单连接。上传会话与分片账本可使用短事务；网络接收、哈希、合并期间禁止占用事务。 |
| `internal/app/libraries.go:27`、`internal/app/libraries.go:33` | 已有规范化根路径边界与链接解析；可读路径授权不意味着允许任意写入。上传必须绑定显式可写根及固定生成目录。 |
| `internal/app/download_import.go:15`、`internal/app/download_import.go:93` | 下载先登记意图、核验逐文件尺寸和路径，才允许发布；`os.OpenRoot` 和逐段链接校验是已有安全模式。 |
| `internal/collectionworker/files.go:328`、`internal/collectionworker/files.go:380` | worker 发布先持久化 publishing、同卷移动、再保存结果，重启按 staging/complete 和清单对账。不确定结果进入 recovery_required。复用状态思想，不能直接把网络上传假装成 worker 已完成操作。 |
| `internal/app/collection_import.go:34` | 已有 staging/complete 发布门禁与清单覆盖；上传应接入等价门禁，不能让普通扫描提前发现未完成文件。 |
| `internal/app/jobs.go:476`、`internal/app/jobs.go:497` | 媒体类型与 MIME 有集中识别函数，上传白名单应以现有扫描器/阅读器能力为准。 |

已通过 CodeGraph 的 `query publish`、`query resolve` 检索符号，再读取源码确认。CodeGraph 现有索引用于定位，当前行号以实际文件为准；没有重建索引或修改业务代码。

### 2. 三种方案对比

| 模式 | 工作方式 | 本项目适配与代价 | 建议 |
| --- | --- | --- | --- |
| A. 自有固定分片 API | 初始化会话，按序号上传固定大小分片，查询确认清单，最后异步合并、发布和入库。 | 最容易复用现有 Cookie、账号绑定、中文错误、SQLite 任务和本地落盘；需要自行实现并验证幂等、恢复、容量和互斥。分片独立文件便于审计，但通常需要约两份媒体的峰值空间。 | 首期推荐，前提是把下文恢复与验证作为必要交付。 |
| B. tus 1.0.0 + 嵌入 tusd | 核心通过 HEAD 取得服务端偏移，PATCH 顺序续传；可用创建、校验、过期、终止等扩展。 | tusd 可嵌入现有 Go 程序并使用本地 filestore，不必新增独立服务。仍需项目鉴权、写入根、容量限制、发布、扫描与 SQLite 对账；扩展是否实现必须逐项核实。 | 若希望标准客户端互通、减少自有传输协议维护，优先备选。 |
| C. S3 multipart + 预签名直传 | 后端创建 uploadId，浏览器独立上传 part，后端校验 part/ETag 清单并 Complete 或 Abort。 | 适合对象存储；本项目阅读和扫描依赖本地可 seek 文件，当前没有对象存储接口。引入 MinIO/S3 还需凭据、CORS、对象授权和本地读取改造，直传完成不能直接成为现有媒体。 | 后续确实采用对象存储时再评估，首期不引入。 |

tus 核心是单一确认偏移，同资源错误偏移返回 409；并行属于 Concatenation 扩展，不能把核心协议称为任意乱序分片。鉴权不由 tus 协议替应用决定。详情见 [tus 1.0.0 官方协议](../../../../../local/markdown-network-endpoints.md#net_url_0465)；实际 Go 嵌入和锁组合见 [tusd Go 嵌入文档](../../../../../local/markdown-network-endpoints.md#net_url_0466)。

S3 的每 part 通常为 5 MiB 至 5 GiB，尾 part 可更小，一次至多 10,000 parts。AWS 与各兼容实现的上限应分别验证。见 [S3 multipart 限制](../../../../../local/markdown-network-endpoints.md#net_url_0467)。已上传 parts 在完成或终止前需显式管理；同 part number 重传会替换旧 part，最终 ETag 不应当作文件 MD5。见 [S3 multipart 官方流程](../../../../../local/markdown-network-endpoints.md#net_url_0468)。

### 3. 推荐自有协议的最小完整边界（设计建议）

以下 API 是规划草案，最终路由由 PRD/技术设计统一收敛：

| 操作 | 草案 | 必要语义 |
| --- | --- | --- |
| 创建 | `POST /api/uploads` | 小 JSON；服务端绑定当前 admin、目标库与内容类型；验证文件数量/总字节/格式/写入根，返回随机会话 ID、固定分片大小、有效期和并发上限。相同用户和请求幂等键、相同输入返回原会话，输入变更为 409。 |
| 状态 | `GET /api/uploads/{id}` | 返回服务端确认的状态和计数，分片范围/摘要列表需要有界分页；仅原所有者或明确的管理员策略可见，不能凭 uploadId 获权。 |
| 分片 | `PUT /api/uploads/{id}/files/{fileId}/parts/{index}` | 原始 octet-stream；序号、预期字节数、SHA-256、固定 chunk 参数均由冻结清单推导。尾片长度可变。实际读取上限为预期长度 + 1，拒绝截短/多字节/越界和校验失败。 |
| 完成 | `POST /api/uploads/{id}/complete` | 检查所有分片已提交、冻结清单一致；CAS 转为 verifying/assembling 并返回 202，后台执行。多次请求返回同一任务，避免反代等待整部影片合并。 |
| 取消 | `DELETE /api/uploads/{id}` | 先持久化取消意图并关闭新请求准入，再中止或等待当前写入、哈希、合并；仅清理该会话确切拥有的暂存文件。已发布媒体不通过此接口删除。 |
| 入库重试 | 独立 import retry 操作 | 已发布但扫描失败只重试导入，保持成品及会话 ID，不重新上传、重新发布或覆盖用户内容。 |

- 同一文件序号的重试：已经确认且长度、摘要一致，返回原确认；摘要或长度不一致返回 409，禁止覆盖。两个并发相同 part 只能一个提交，临时接收文件各自独立，失败者按账本确定结果。
- 每个 part 采用随机临时文件、边接收边哈希、长度确认、文件同步、原子提交、短数据库事务记录；返回成功前必须具备约定的持久化保证。文件系统与数据库不是一个事务，必须定义崩溃对账。不要以网络发送进度作为服务端已确认进度。
- 暂存文件、会话目录与最终成品使用随机服务器 ID，不把客户端文件名当绝对路径。展示名保存在元数据；目录相对路径需要拒绝绝对路径、驱动器/UNC、`..`、NUL、Windows 保留名、尾点尾空格、大小写碰撞及软链接。
- 小文件可走相同会话协议的单 part，减少两套鉴权/入库逻辑；大文件必分片。若额外提供一次性 multipart 快捷接口，仍须落到同一个发布和验收服务。

### 4. 状态、合并互斥与崩溃恢复

建议把传输与入库结果分开表示：

- 传输状态：created → uploading → verifying → assembling → publishing → published；异常为 failed/recovery_required，清理状态为 cancelling/cancelled/expired。
- 入库状态：pending → queued → importing → imported 或 import_failed。只有核对预期文件全部映射到真实 item IDs 后才显示“已入库”。
- 暂停是客户端停止发新分片，保留确认分片；若需持久 UI 暂停标识可另存，但不能把暂停等同取消。
- merge/publish/cleanup 共享单会话互斥和版本 CAS；数据库短事务只领取工作与写结果。一个有界合并 worker 足以作为首期起点。取消与 complete 竞争时，必须有明确的发布提交点；成品发布后取消应返回当前完成事实。

| 中断窗口 | 重启处理建议 |
| --- | --- |
| 接收临时 part 时退出 | 未确认 part 不计入进度，删除或重收确切拥有的临时文件；其他 part 保留。 |
| part 文件已提交，账本未写 | 验证冻结序号、实际长度和预期摘要后补记，或删除为待重传；禁止从文件名猜测成功。 |
| 账本有确认，part 丢失或被改 | 清除此 part 的有效确认并要求重传，或 recovery_required；不能凭计数继续合并。 |
| assembling 中断 | 保留已确认 parts；丢弃确切拥有的未发布合并临时文件，重新流式合并。首期不实现部分合并续写。 |
| publishing 意图已保存，rename 后未记结果 | 按固定 staging/final 位置与不可变 manifest/摘要对账；唯一匹配成品可补记 published，双目录/缺失/不符保留 recovery_required。 |
| published 后 scan 失败或服务退出 | 不删除成品；按原扫描任务/预期清单复用或重试，保持条目身份。 |

发布必须为同卷、禁止覆盖的操作；Go `os.Rename` 本身并不提供所有平台一致的 no-replace 承诺，不能将 worker 当前“先 Lstat 再 Rename”的代码直接当作抗外部并发竞争的完整保证。需要专属受控根，或复用本项目已经有的平台安全发布思想，并针对目标 OS/NAS 验证。

### 5. 浏览器内存、刷新恢复与文件身份

- 浏览器用 `File.slice(start, end)` 发送单片；不对完整大文件调用 `arrayBuffer()`、`blob()` 或将所有片拼成一个内存对象。Blob slice 的 end 是排他边界。见 [MDN Blob.slice](../../../../../local/markdown-network-endpoints.md#net_url_0469)。
- 需要平滑上传字节进度时可使用 XHR `upload.progress`，当前片的 loaded 只是已发送进度；进度条应同时区分“发送中”和“服务端已确认”。XHR 有 abort/error/timeout 等事件，所有结束路径都必须释放监听器和旧会话引用。见 [MDN XMLHttpRequest.upload](../../../../../local/markdown-network-endpoints.md#net_url_0470)。
- 页面刷新/关闭后，首期承诺“服务端保留分片，重新选择同一文件后继续”。不承诺自动重开本地文件、不保存 File/FileSystemHandle、不把多 GiB 复制到 IndexedDB/OPFS。会话列表由当前账号的服务端查询恢复。标准 file input 不能靠脚本重新设置用户文件路径；accept 仅是选择提示。见 [MDN file input](../../../../../local/markdown-network-endpoints.md#net_url_0471)。
- 文件名 + size + lastModified + 首尾采样 hash 只能用于查找候选会话，不能证明整个文件相同。重新选择文件后，需要按已确认 parts 的 SHA-256 重新读取并比对，才能安全复用这些旧片；也可使用先前已知的可信全文件摘要。只比较首尾就继续会把中间已改的两个文件混成成品。
- 每片 SHA-256 可有界计算；整个文件 SHA-256 则由服务端流式合并时计算并保存。若还要求客户端全文件摘要，选用经过审核的增量哈希 worker，不要用整文件 WebCrypto digest。WebCrypto digest 不支持流式输入，且受 secure context 限制；普通局域网 HTTP 需采用有界 JS 哈希实现或明确 HTTPS 条件，不能上传到一半才发现 hash API 不可用。见 [MDN SubtleCrypto.digest](../../../../../local/markdown-network-endpoints.md#net_url_0472)。
- Cookie、会话代际和 `X-Qiku-User-ID` 按现有账号绑定规则处理。退出、切换账号或过期立即停止本地请求和旧回调；服务端保存的上传由原用户拥有，新的 Cookie 不能承接原账号的操作。

### 6. 存储峰值、配额与清理

- 首期最易验证的是“独立 part 文件 + 流式合并 + 同卷发布”。若单文件总大小为 S，合并末期约有 S 的 parts 与 S 的合并输出；峰值准入必须按接近 2S、并发额外 part、元数据和保底空间计算，而不是只检查剩余一个分片空间。
- 一个上传任务含多文件时，容量预约应结合已完成文件占用、待接收文件、同时进行的合并和所有任务的总预约，不能每个任务都读取同一个 free 数值后分别放行。数据库预约不代表文件系统真正预留空间，外部写入仍可能耗尽磁盘；每片和每次合并继续检查并处理 ENOSPC。
- 暂存位于目标受管卷的专属隔离根，不能无条件放 DataDir/容器根文件系统。staging 不可被扫描和媒体读取，final 仍受真实发布门禁；避免跨卷 rename 导致复制、空间翻倍和原子性失效。
- 相同账号活动任务数、全局活动任务数、总文件数/总字节、part 总数、哈希/写入/合并 worker、请求时长与重试次数都要有中文说明和可验证上限。客户端并发限制不能替代服务端准入。
- 过期仅清理未发布、非运行中、路径身份已验证的会话自有数据；清理先领取状态再终止写入。已发布但 import_failed 的成品不能作为过期临时文件删除。无会话归属的未知目录留待诊断，不按 mtime 广泛递归删除。
- 顺序 append 或单 staging 文件定位写可以把峰值降到约 S，但前者牺牲单文件并行，后者需要更复杂的已确认区间、短写、摘要、fsync 与崩溃对账；列为磁盘压力明确后的二期优化。

### 7. 反向代理与超时

Nginx 官方默认 `client_max_body_size` 是 1m，超限返回 413。因此即使前后端支持 8 MiB 分片，真实入口也可能在应用前拒绝；只对精确上传 location 放行单片上限及必要开销，不全站取消限制。见 [Nginx client_max_body_size](../../../../../local/markdown-network-endpoints.md#net_url_0473)。

Nginx 默认开启 request buffering，会先收完整请求再交给上游；关闭后通常可直接流送，但其上游重试语义改变，且特定 HTTP chunked/代理协议组合仍会缓冲。部署需测实际配置、临时盘占用和中断行为。见 [Nginx proxy_request_buffering](../../../../../local/markdown-network-endpoints.md#net_url_0474)。

项目目前有 30 秒全局读取预算，建议精确上传 handler 使用受限可伸展读取 deadline 或明确单片预算，并保留防慢请求和全局并发上限；tusd 文档也说明上传需要动态读取 deadline。不能仅设置前端 60 秒就认为服务端有 60 秒。合并返回 202 后查询进度，避免拉长代理所有请求。

### 8. 建议起点与验收项

数值均为待目标设备和网络基准验证的起点，不是既有配置、最终产品承诺或已通过事实：

| 参数 | 建议起点及中文含义 |
| --- | --- |
| 分片大小 | 8 MiB；每个会话创建时由服务端冻结，尾片例外，便于限制内存及失败重传成本。 |
| 大文件阈值 | 64 MiB；小文件仍可通过单片会话，界面不暴露协议差异。 |
| 浏览器传输并发 | 整个上传队列同时 2 个请求，优先文件级队列；多任务共享上限，避免 2×文件数放大。 |
| 单片重试 | 最多 3 次，指数退避并加入抖动；只重试网络/有限 5xx/429，按 Retry-After；身份、配额、冲突、校验失败单独处理。 |
| 空闲过期 | 24 小时；以服务端确认时间续期，返回确切 expiresAt；总寿命和全局占用另限，防永久占位。 |
| 合并并发 | 全局 1；接收与合并分别有界并公平调度。 |
| 文件与任务最大值 | 不先承诺任意大小；由现有阅读器、磁盘容量、part 数、配置共同限制，64 位算术并校验乘加溢出。 |

关键验收覆盖：大于 4 GiB 的真实或稀疏偏移边界、短尾片、乱序/重复/并发同 part、错误 hash、超额正文/截断、响应丢失重试、暂停/刷新重选、同名同尺寸改动、账号切换/权限撤销、complete/取消/清理竞争、进程在各持久化窗口退出、磁盘不足、只读卷、路径/符号链接/大小写碰撞、入口代理 413/超时、合并峰值空间、服务重启后的确切清单与入库恢复。稀疏文件只证明偏移和协议，不证明真实多 GiB 吞吐、内存和 NAS 持久性。

## Related Specs

- `.trellis/spec/backend/runtime-contract.md`：HTTP 正文、超时、路径、媒体格式、单连接 SQLite、生命周期。
- `.trellis/spec/backend/family-sharing-contract.md`：Cookie、admin/viewer、实时库权限、账号绑定与代际。
- `.trellis/spec/backend/collection-contract.md`：持久意图、发布和入库分离、预期文件清单。
- `.trellis/spec/backend/backup-publish-contract.md`：平台文件身份、禁止覆盖发布与磁盘边界，可借鉴而不直接挪用备份领域对象。
- `.trellis/spec/frontend/browser-download-contract.md`：有界传输、账号绑定、取消与旧异步响应处理；上传是独立协议，不能复用下载的 Range 语义。
- `.trellis/spec/guides/private-connection-records-guide.md`：研究材料不记录实际连接值。

## Caveats / Not Found

- 当前项目未发现可复用的通用浏览器媒体上传服务或 S3 对象存储抽象。现有 multipart 用于种子，不是视频/漫画正文入口；local collection 主要面向服务端可见路径，不能替代浏览器文件上传。
- 现有 TXT 16 MiB、CBZ 2 GiB/10,000 页/32 MiB 每页等阅读器边界仍有效；传输支持大文件不自动扩大内容格式上限，应由主规划统一列出。
- 未检查真实远程代理配置、目标 NAS 卷类型或网络吞吐；没有连接远端，没有使用真实私有连接值。
- `.trellis/.current-task` 在研究开始时仍指向 `12-10-browser-chunk-download`；本研究按父任务明确指定写入 `12-10-local-media-upload/research/`，没有修改旧任务或 current-task。
- 所有设计参数和 API 均为建议，最终以主任务 PRD 决策和实现期验证为准；本文件不能作为上线或验收通过证据。

> `NET_` 网络端点与来源见[本地记录](../../../../../local/markdown-network-endpoints.md)。
