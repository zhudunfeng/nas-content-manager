# 本地媒体上传技术设计草案

状态：规划，未实现。需求以 [prd.md](prd.md) 为准，外部协议和浏览器事实见 research。本文 API、表名和配置名是建议契约，不能当作当前已存在接口。

## 1. 数据流与边界

```mermaid
flowchart LR
  A[选择本地文件] --> B[创建会话与分页文件清单]
  B --> C[封存清单与容量预约]
  C --> D[分片校验及持久确认]
  D --> E[后台验证与流式合并]
  E --> F[同卷发布与持久门禁]
  F --> G[现有扫描队列]
  G --> H[核对实际条目及版本]
  H --> I[原播放器和阅读器]
```

- 前端负责选择、组织预览、分片、校验和可中止调度；服务端是权限、清单、容量、确认字节和发布事实的唯一依据。
- 上传领域不依赖 qB、收集 worker 或资源源站。接收在 Go 服务执行，CPU/磁盘后台任务使用独立有界队列，复用现有 jobs 只承担扫描/衍生处理。
- SQLite 单连接：接收、哈希、磁盘探测、合并、rename 期间不持有事务或 App.mu。控制转换采用短事务 CAS，磁盘阶段用会话锁/文件锁及独立并发许可。

## 2. 可写根、库绑定与目录

上传默认关闭。管理员明确配置专属上传根并开启后，服务启动/能力预检验证：规范绝对路径、目录身份、可写、staging/complete 同卷、文件同步与禁止覆盖发布能力。拒绝与 DataDir、备份、回收站、BT/收集管理根重叠；拒绝普通媒体根或其他挂载别名提前暴露暂存内容。根缺失或身份变化只禁用写入，不能悄悄创建替代卷或撤销历史成品的读取。

建议布局（所有占位值由服务端生成或验证，不是客户端绝对路径）：

```text
<upload-root>/
  staging/<uploadId>/
    files/<fileId>/parts/<partIndex>
    receiving/<random-receipt>
    assembling/<safe-relative-path>.partial
    prepared/<safe-relative-path>
  complete/<type>/<uploadId>/<safe-relative-path>
```

- 同一会话全部文件在 prepared 下验证完成后，把整个 prepared 目录发布至独占 final 目录；staging 与 complete 在同一卷。不能用跨卷复制冒充原子发布。
- 每种内容类型的受管库路径是 `<upload-root>/complete/<type>`；只在显式准备上传目标时创建，或复用完全匹配且受管身份一致的库，不接管同路径/同名的未知库。
- 现有 allowedPath/readableDirectory 增加上传历史成品的受限读授权，仅认可持久化受管 complete 子树；不会把整个上传根加入普通浏览授权。上传根同时加入备份/回收/其他获取模块的保护路径，避免互相清理或接管。
- 确认界面使用服务器下发的目标 ID；初建会话冻结库 ID、类型、根身份、库路径和版本。目标删除后标记 blocked/入库失败，保留已有数据且不自动建库；管理员可通过正常恢复配置和新操作处理。
- final 目录 UUID 隔离跨批次同名；文件名和漫画章节名用于展示与扫描标题。漫画散图明确映射到 `<漫画名>/001.jpg`，已有“作品/章节/图片”保留目录组织。确认页标记根目录散图会形成的漫画条目。
- 路径统一斜线并校验 UTF-8，拒绝绝对/驱动器/UNC、空段、点段、控制符、冒号、符号链接/重解析点、设备名、尾点尾空格；深度建议 ≤16，完整路径 ≤512 UTF-8 字节，单段 ≤200 字节。按 NFC 与保守大小写折叠检测跨平台碰撞；超限明确拒绝，不截断后覆盖。
- 写入使用根句柄和逐段身份约束，不能只靠一次字符串前缀/启动时检查防止后续目录替换。
- 默认 Docker 需要新增专属可写媒体卷映射；不自动改普通 MEDIA_ACCESS_MODE。外部反代、SMB/NFS 等目标文件系统必须单独验收，不承诺所有卷具备相同持久性。

## 3. API 草案

所有路由均为当前登录管理员，且只操作本人的会话。JSON camelCase、未知/重复/null/错误类型字段拒绝；错误保留 `{error:string}` 中文结构，可增设固定 errorCode。普通控制请求仍为 64 KiB。

| 操作 | 路由 | 请求及返回要点 |
| --- | --- | --- |
| 能力 | GET /api/uploads/capabilities | 返回 enabled、supportedTypes、typed limits、只含逻辑名称的可用目标和禁用原因；不自动建目录/库 |
| 准备目标 | POST /api/uploads/targets | `{requestId,contentType}`，显式创建或复用该类型受管库；同键同意图幂等；返回 targetId、libraryId、displayName |
| 创建 | POST /api/uploads | `{requestId,targetId,contentType,fileCount,totalBytes,title}` →201 `{upload}`；相同用户同键同意图返回原会话，不同意图409 |
| 登记清单页 | PUT /api/uploads/{id}/manifest/{page} | 页序从0连续，每页 ≤64 文件且正文 ≤64 KiB；每项 `{clientFileId,relativePath,sizeBytes,lastModifiedMs}`；返回稳定 fileId、规范路径与预计片数 |
| 封存清单 | POST /api/uploads/{id}/seal | `{revision,manifestHash}`；核对实际页/文件数/总量/目标/资源预算、容量预约后进入 receiving；重复相同意图返回原结果 |
| 列表 | GET /api/uploads?cursor=&pageSize= | 当前所有者的有界列表，pageSize ≤100；不返回全清单或整片摘要 |
| 详情 | GET /api/uploads/{id} | 轻量状态、计数、状态版本、有效期、明确下一步和确认后的 itemIds 分页入口 |
| 文件分页 | GET /api/uploads/{id}/files?cursor=&pageSize= | 每页 ≤100 文件，提供安全路径、大小、已确认字节、验证状态 |
| 已确认片 | GET /api/uploads/{id}/files/{fileId}/parts?cursor=&pageSize= | 每页 ≤256 项 `{index,sizeBytes,sha256}`，状态/摘要只属于当前所有者 |
| 发片 | PUT /api/uploads/{id}/files/{fileId}/parts/{index} | octet-stream 原始正文；X-Qiku-Part-SHA256 为小写64位十六进制；严格预期片长；201首次、200已存在同内容 |
| 完成 | POST /api/uploads/{id}/complete | `{revision,requestId}` →202 `{upload}`；先验证全部确认与目标，再 CAS 领取后台任务；不等待合并结束 |
| 取消 | POST /api/uploads/{id}/cancel | `{revision,requestId}` →202 `{upload}`；先关闭准入，再终止/等待写入，清理只属于该会话的未发布数据 |
| 重试整理 | POST /api/uploads/{id}/retry-processing | `{revision,requestId}`；可恢复合并/发布错误重新对账和整理；不能直接跳过 recovery_required |
| 仅重试入库 | POST /api/uploads/{id}/retry-import | `{revision,requestId}` →202；仅针对已发布、未成功覆盖的原目标，不重传/重发布 |

- manifest 页按规范字段编码计算摘要；同页同内容幂等、不同内容409；封存后不可改。manifestHash 由协议版本指定规范编码顺序，不对任意 JSON.stringify 结果猜摘要。根目录漫画命名也包含在冻结计划中。
- 页上传前只临时持有有界 metadata；创建后仍限制声明总量、草稿会话数和清单上限，不能无限写草稿表占用 SQLite。
- revision 只保护 seal/完成/取消等控制决策；分片写入按唯一键及接收代际提交，不能每片推进控制 revision 使并发片互相冲突。complete 必须先关接收准入并等待活动 receipt 退出。
- 任何响应不确定时 GET 对账，重试同一 requestId/不可变正文；不得改键重发创建或发布。索引0合法；其他业务 ID 使用随机 UUID 或规范正整数，拒绝数值溢出。

## 4. 接收、校验与前端调度

1. 验证真实会话/角色/所有权、冻结计划、库及卷身份、有效期和取消代际，领取独立接收许可。
2. 从片序号推导 offset/expectedLength，按 int64 安全乘加，最大请求正文为该片预期长度（读取额外一字节检测超量）。不信任 Content-Length；截断、尾随字节、非二进制类型均拒绝。
3. 每个请求使用自有随机临时文件，边收边 SHA-256；超时/断开/哈希不符删除该 receipt。只持有固定缓冲，禁止 io.ReadAll 大分片、整文件缓存。
4. receipt 同步、校验后在会话/片级互斥下禁止覆盖地提交片文件，短事务登记摘要/长度/状态；需清晰定义 fsync/目录同步的支持范围，确认响应必须在约定持久化点之后。
5. 重复片必须验证传入正文与声明摘要；不能仅比较请求头就把损坏正文作为成功。并发同片只有一个提交，另一个按现存摘要/长度返回幂等或409，不能先删除赢家。
6. 取消/撤权/过期代际变化后，迟到 receipt 禁止转为已确认。complete/cleanup 关闭新 receipt 准入，等待现有写入落定后再改最终状态。

前端使用 File.slice 与全队列共享的2个传输许可；XHR upload.progress 提供当前片发送量，服务端确认后才累加 durableBytes。哈希在 Web Worker 中处理有界片，采用支持 HTTP 的经审查 JS 增量 SHA-256 实现；HTTPS 可选 WebCrypto 单片加速，输出必须一致。选型在实现时审查许可证/依赖，不能用整文件 digest 或无校验降级替代。

重新选择文件后，按服务端已确认片摘要逐片复验，再继续该文件缺失片。中间任意已确认片不一致必须停止沿用，创建新文件/新会话；不得把两个同名同尺寸文件混合。重新读取成本要在 UI 展示，不能叫“秒传”。缺失源文件只影响对应文件继续上传。

刷新后不保存 FileSystemHandle 或媒体正文；服务端列表恢复任务，IndexedDB 最多保存用户作用域的任务 ID/界面偏好，失败时可完全由服务器恢复。账号切换中止所有 XHR/worker/定时器，清理本地文件引用并废弃旧 generation。多标签同会话可重复发同片但不可绕过服务端全局限制。

## 5. 状态与持久化

传输状态：`manifesting → receiving → processing → publishing → published`。processing 内 stage 为 `verifying/assembling/validating`；异常状态为 `blocked/failed/recovery_required`，终止状态为 `cancelling/cancelled/expired`。

入库状态：`pending → queued → importing → imported/import_failed`。进度、发布和入库分别记录；发布前无可读 itemIds。暂停是浏览器停止发片，不等同取消；服务端 receiving 仍保留已确认数据。

| 建议数据表 | 核心字段及约束 |
| --- | --- |
| upload_targets | 类型、受管库ID、规范根/库身份、显式准备记录、启用状态；不能存任意浏览器路径 |
| uploads | UUID、ownerUserId、requestId/不可变意图摘要、目标/库快照、内容类型、片长、声明及实际计数/字节、状态/stage、importState、revision、接收代际、expiresAt、预留空间、发布清单摘要、scanJobId、中文安全错误、时间 |
| upload_manifest_pages | uploadId/page 唯一、规范页摘要、条目数；只用于登记/封存对账，避免巨大 JSON 单字段反复改写 |
| upload_files | 服务端fileId、uploadId、clientFileId、safeRelativePath、大小/mtime提示、总片数、合并摘要、状态、发布版本；路径及客户端ID在会话内唯一 |
| upload_parts | fileId/index 唯一、期望及实际大小、SHA-256、确认状态、接收代际；正文不进 SQLite |
| upload_items | uploadId/itemId 关系和预期目标映射；只在实际扫描覆盖后登记，按 live ACL/回收状态投影 |

表和字段最终设计须使用 STRICT、外键和必要唯一约束；声明和实际累计一致性在 seal/complete 中验证，避免只相信冗余计数。发布根/固定清单属于安全记录，不能因删库/删账号级联丢掉门禁。上传者删除须先停止未发布操作；历史已发布归属保留不可用于登录的墓碑信息或等价安全记录。

目前 head10；建议新增 schema11（实现前重新确认实际 head）。同步迁移序列、快照 required tables/结构探测、离线账号维护显式支持、旧数据库样本、升级回滚说明。不能改冻住的历史 schema。

数据库备份不含媒体/分片。恢复数据库后逐会话重新验证磁盘身份/片与发布清单；数据库显示已确认而正文缺失必须撤销确认或阻塞，不跳过对账。无账本孤儿目录不自动归属新会话。

## 6. 合并、发布与入库

- complete 短事务把 receiving 变 processing，冻结待处理 generation；全局1个整理 worker，按会话公平调度。文件按片序流式写入 assembling，同步计算完整 SHA-256，并核对片摘要与总长。
- 合并后执行类型验证：CBZ/目录页安全预算；TXT 原始/转换后及段落预算；EPUB 归档/实际有界解压/结构约束；栅格图像实际格式与像素预算；视频封装识别及有限 probe，不把可播放编码作为传输成功依据。
- 全部文件通过后形成不可变相对路径/大小/mtime/摘要清单，持久化 publishing 意图。采用有平台支持的禁止覆盖发布或专属根内等价完整协议，不能只“Lstat不存在再Rename”就宣称跨平台安全。
- 发布的线性化点与取消共用会话锁：进入 publishing 后先对账；若 rename 已发生，不允许取消清理成品。先把发布事实写入持久账本，再放开读取门禁和安排扫描。
- addUploadGate 接入现有 loadDownloadGate 等公共链路；根默认拒绝，只有匹配已确认成品清单可读。覆盖手动/定时/重启扫描、目录漫画、页图、缓存封面、原文件及 Linux 挂载别名；停用上传仍加载历史根。
- 扫描完成后逐一核对预期条目、大小及发布版本，目录漫画按直接页面目录聚合尺寸；复用现有 coverage 模式。已有扫描可能已经经过目标目录，需要有界补扫，不能把任意 scan completed 当成功。
- ready 发布后允许正常读取；imported 必须全部预期覆盖。取消不能回滚已发布文件；物理删除交给回收站，后续回收/恢复须保持上传历史与实际可读状态一致。

## 7. 中断恢复矩阵

| 中断窗口 | 重启/重试动作 |
| --- | --- |
| 接收中崩溃 | 未确认 receipt 不计进度，验证归属后删除；其他确认片保留 |
| 片文件已提交、数据库未确认 | 校验冻结索引/长度/摘要后补记，或删片要求重传；不靠文件名猜完成 |
| 账本确认、片缺失/改写 | 标记该片无效要求重传或 recovery_required；状态不冒进 |
| 合并中崩溃 | 只删自有未发布合并临时输出，保留确认片，重新合并；首期不续写半个输出 |
| publishing 意图后崩溃 | 比较固定 staging/final 与清单；唯一一致成品补记 published；双目录/缺失/不符进入 recovery_required |
| published 但分片未清理 | 不回滚成品；核实身份后仅清旧 staging，重启可继续清理 |
| 扫描/入库失败或重启 | 原成品和已入库条目保留，复用/重排扫描，只重试未覆盖目标 |
| 取消与 complete/cleanup 并发 | CAS+同会话锁决定唯一状态；等待旧 executor 退出后才允许新重试，发布后只返回成品事实 |
| 卷只读/卸载/身份改变 | 阻塞操作并报告原因；不换路径、不把空挂载当清空，不误删旧索引 |

## 8. 参数建议与容量

以下均是待实现、待目标基准验证的默认建议，不是现有配置。环境参数都需同步配置结构、加载校验、示例与 Compose 中文解释。

| 参数草案 | 建议值 | 中文解释 |
| --- | --- | --- |
| NAS_UPLOAD_ENABLED | false | 上传写入总开关；关闭后保留历史成品读取和门禁 |
| NAS_UPLOAD_ROOT | 必填无默认 | 专属上传卷绝对目录，与数据/备份/其他受管根隔离 |
| NAS_UPLOAD_CHUNK_MIB | 8 | 单片大小 MiB；建议允许1–16，新会话冻结，已建会话不随配置改变 |
| NAS_UPLOAD_MAX_FILE_GIB | 100 | 通用单文件上限，阅读器更小上限优先 |
| NAS_UPLOAD_MAX_BATCH_GIB | 200 | 单会话总字节上限，另受磁盘预约限制 |
| NAS_UPLOAD_MAX_FILES | 10000 | 单会话清单文件数，不放大普通 JSON 正文额度 |
| NAS_UPLOAD_MIN_FREE_GIB | 2 | 上传之外必须保留的卷空间，不替代所有活动任务的峰值预约 |
| NAS_UPLOAD_IDLE_HOURS | 24 | 未发布会话无确认进展时的保留时长，不能靠重复空请求无限续期 |
| NAS_UPLOAD_MAX_AGE_DAYS | 7 | 未发布会话最长寿命，防止长期占位；发布成品不受此清理 |
| NAS_UPLOAD_MAX_RECEIVERS | 4 | 服务端全局并发接收数，客户端不能自行扩张 |
| NAS_UPLOAD_MAX_ACTIVE_PER_USER | 3 | 每用户活动/占用会话上限；manifest 草稿也纳入限制 |
| NAS_UPLOAD_MAX_ACTIVE | 12 | 全局活动/占用会话上限，避免多账号同时占用无限预约 |
| 浏览器全队列并发 | 2 | 同时进行的片请求上限，不按每文件叠加 |
| 整理并发 | 1 | 合并、验证和发布 worker 的全局初始上限 |
| 自动重试 | 3次 | 不含首次请求；指数退避并抖动，遵守 Retry-After |
| 分片读取预算 | 最长180秒 | 精确分片 handler 通过 ResponseController 设受限 deadline，退出恢复；实现时验证与原30秒读取限制的协作 |

预约以尚未消耗的额外峰值空间计，不能把已落盘字节与 free 的扣减重复计算：每卷统一调度，free 减去其他会话未来峰值仍覆盖当前需求、写入余量和保底。采用保守2S预算起步，完成片/合并/发布后更新预约，异常清理确认后才释放。外部进程仍可用光空间，接收/合并必须正确处理 ENOSPC。

入口反代只针对精确分片路由允许片长与有限开销；Nginx request buffering 可能消耗代理临时盘，须明确选择并测试。应用已按目标片长限制正文；其他 JSON 不变。完成请求返回202，不能把全站超时拉长等待整片合并。

建议失败分类：400形状/序号；401会话；403角色/同源；404不存在或非本人资源；409状态/清单/片内容冲突；410过期；413类型或片长预算；415不支持格式；422内容结构/摘要；429并发及重试提示；503能力关闭/暂时不可用；507容量不足。所有失败安全中文说明，不暴露服务器绝对路径或栈。

## 9. 影响文件与质量边界

- 后端拟新增 upload_config/models/schema/store/api/receive/process/import/cleanup/path 等领域文件，按职责实际拆分；入口改 config.go、server.go、store.go、libraries.go、download_gate.go 等。
- 兼容：backup_verify.go、account_offline_store.go、回收站路径保护/门禁、关机请求与 worker 生命周期。
- 前端拟新增 uploads.ts、upload-queue.ts、上传对话框/队列面板，按需加载；复用 api/session、App.vue 入口、types、CSS 与现有阅读器。
- 文档：docs/api.md、使用/部署/验证说明、确认并实施后的 backend/frontend spec。
- 本文件记录最初规划；用户确认后已进入实现与本地验证，实际交付见 [summary.md](summary.md)，执行范围及未测场景见 [acceptance.md](acceptance.md)。规划描述不能代替实现或验收证据。
