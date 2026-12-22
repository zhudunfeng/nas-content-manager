# Research: 服务日志聚合与请求 Trace ID

- Query: 在现有日志输出、服务隔离和权限约束下，聚合真实应用/worker/助手日志，并关联每个 HTTP 请求。
- Scope: internal
- Date: 2026-12-22

## Findings

### 1. 当前真实日志来源

| 来源 | 实现与格式 | 历史与现有查询能力 |
| --- | --- | --- |
| NAS 主应用 | `cmd/nas/main.go:28` 使用 `slog.NewJSONHandler(os.Stdout,nil)`；业务方法共享 `App.logger` | CLI 本身没有日志文件或查询 API；stdout 的保存由启动方负责 |
| 原生桌面/内嵌主应用 | `internal/desktop/log.go:23` 的 `newLogger(profile,mirror)` 输出 JSON；`internal/desktop/launcher.go:520` 向 `app.RunWithOptions` 传入同一 logger | `profile/logs/desktop.log`，当前+`.1/.2/.3`，每份约5MiB；`open:38` 追加不截断，保留跨启动历史；无查询API |
| collection worker | `cmd/nas-collection-worker/main.go:42` 普通模式 JSON 到 stdout，managed/check 模式到 stderr | 普通模式无应用内文件；desktop `internal/desktop/collection_managed.go:220` 将 stderr 写到 `profile/logs/collection-worker.log` 同样轮转，stdout是私有控制协议，不能混入日志 |
| engine helper | `cmd/nas-engine-helper/main.go:18` 使用 TextHandler(stdout) | 仅Docker/启动方保存；持久数据库另有安全业务事件，不等于全部日志 |
| Docker服务 | `compose.yaml:50`、`compose.collection.yaml:61` 配置 `local` 驱动、10MiB×3 | 日志属于daemon，不是NAS容器可直接读取的普通文件。主应用明确不持有Docker socket |
| 外接qB、Jackett、MoviePilot等 | 主应用仅持有固定API适配器；`internal/app/download_qbittorrent.go` 无log API | 当前没有原生日志读取。已有下载连接/对账日志属于NAS协调器，必须标记为应用模块日志，不能伪称qB原生日志 |
| 引擎任务阶段事件 | `internal/enginehelper/store.go:205` 保存受控 `Event`，每任务最多500条；`:228` 分页100条并有`ReloadRequired` | 跨助手启动保留，但仅初始化/启动任务阶段，不是完整容器stdout；已有任务详情API |

CodeGraph `slog/log` 查询成功，用其确认入口与方法后以 `rg` 和源文件读取补足。没有读取私有连接记录或真实日志材料。

### 2. 已有安全与有界模式

- `internal/app/collection_worker.go:20` 的 `collectionWorkerCall` 固定启动配置URL，Bearer令牌仅在后端，外层context可收紧总预算；`:57` 通过endpoint决定响应上限，读取上限+1后拒绝超量。新增日志端点需要为其预算单独核对，避免超出既有默认上限。
- `internal/collectionworker/service.go:259` 的 `Handler` 只让 `/healthz` 匿名，其余 `/v1/*` 统一专用令牌、关闭准入、请求生命周期与正文限额。新增`GET /v1/logs`可直接纳入现有认证，不能另起公开端口/目录读取接口。
- `internal/app/engine_api.go:43` 的 `helperCall` 只发固定Unix socket、有界256KiB、严格DTO；新增helper日志接口可复用，但每页最大消息/条数必须满足256KiB预算，读取任意文件/容器不属于该边界。
- `internal/enginehelper/docker.go:71` 的Docker请求只允许固定调用，原始错误体丢弃；`:307`相邻任务流程说明“不读取或传递容器日志”。`collection-component-contract.md`也禁止从日志提取凭据。因此本次应聚合受控Go服务日志，不增加容器stdout抓取或凭据解析。
- `internal/app/collection_worker.go:115` 的 `collectionWorkerMessageDiagnostic` 限长、拒绝URL/路径/凭据标志、要求中文；`internal/collectionworker/uav_diagnostics.go`用已审核固定诊断白名单约束桥接错误。这类“受控诊断”应继续保留，不能因为管理员日志页面放宽为原始上游响应。
- `internal/app/cache.go:260`、`internal/collectionworker/tools.go:29`、`internal/desktop/docker.go:47` 已有有限工具输出缓冲；工具stdout/stderr通常未经服务日志语义审查，不应直接汇集给网页。
- 现有日志attrs有`error/reason/message/path/candidate`等字符串，可能携带路径或原始错误。JSON格式与管理员权限本身不保证无秘密。查询存储应有自己的安全序列化层，不能简单`json.Marshal(slog.Record)`或tail原日志全文。

### 3. 三类方案比较

| 方案 | 优点 | 本仓库问题与边界 |
| --- | --- | --- |
| 进程内有界环形日志+slog tee | 查询快、容易保留原输出、可统一脱敏与明确上限；不引入DB迁移 | 只有本进程、本次启动后的窗口；必须接worker/API才是真实跨服务聚合。按消息关键词把一个进程分组不能冒充多个服务；重启全部消失，需要UI说明 |
| 固定文件tail | 有现成桌面轮转文件，可保留跨启动；新固定安全journal可覆盖CLI/Docker/desktop | 原desktop文件位于profile，不是普通NAS配置DataDir，worker文件也不是容器通用路径；不能猜路径或开放路径输入。原始文件可能含敏感值。轮转、半行、截断、symlink、文件替换、分页稳定性都要处理，不能仅`ReadFile`全量读 |
| 受控worker日志API | 真正跨进程，普通Docker/native/desktop均可接入；复用固定URL、令牌与生命周期 | worker必须升级；旧版404标“未支持”，离线标来源失败并保留本地结果。API自身不决定历史，仍需worker环形或固定journal。不能把新版worker字段塞进旧Capabilities严格DTO导致旧主应用失败 |

**推荐最小完整方案：共享安全日志层 + 固定有界journal + 服务内查询API。**

1. 新建`internal/servicelog`共享`Entry/Query/Page/Store`与slog tee handler。每个Go服务维护自己的固定DataDir日志目录；只记录审核后DTO，stdout/desktop原handler继续收到原记录。collector不能重新调用自己logger，避免递归。
2. 主应用、worker、helper各自在已有数据根/租约核验后打开安全journal（例如固定`logs/service.jsonl`与固定轮转名），关闭顺序在请求与后台线程退出后。部署无需新挂载，现有DataDir是本地持久卷。
3. `GET /api/logs`管理员接口聚合本地+已配置worker+已启用helper；worker`GET /v1/logs`由Bearer保护，helper固定私有socket`GET /api/logs`只读。为每个来源返回`available/disabled/unsupported/error`、保留起点、截断/丢失计数、当前实例身份。若helper实现成本需缩范围，至少app+worker已构成真实多服务聚合，未接入helper/qB如实列出。
4. 本地持久journal保留上线后的安全窗口，重启继续追加；不自动读取旧stdout、desktop原始文件或Docker旧日志。界面说明“仅上线后开始采集，按容量轮转”，避免“全部历史日志”承诺。日志初始化之前的配置/数据租约失败仍仅在原输出存在；若需要覆盖这些应在启动入口建立collector再延迟绑定持久目录，不能为日志提前破坏数据锁边界。
5. 更轻的环形实现可作为首期明确范围，但应在PRD和UI说明本次启动内保留，不宣称重启历史。鉴于用户目标为服务查询，固定journal更实用，已有desktop轮转可借鉴，避免无必要DB迁移。

### 4. slog tee 的正确边界

- 保留调用方`*slog.Logger`的原handler，不设置全局`slog.SetDefault`，不把writer替换成只能收集的内存writer。CLI stdout、desktop轮转、worker managed stderr必须全部保留。
- 实现`Enabled/Handle/WithAttrs/WithGroup`；每个派生handler共享同一个有界store但独立持有attrs/group路径。最终记录只采集一次，不能`WithAttrs`时重复插入。
- `Enabled`需考虑base与collector的级别；`Handle`仅在base.Enabled时调用base.Handle，collector自身按自己的门槛记录。不能绕过原级别向原handler强塞DEBUG。
- 在持久化**之前**做脱敏：固定字段/长度/数量白名单，敏感key（password/token/cookie/authorization/API key/session等）直接去掉；unknown/error/map/object不能无条件String()导出。中文固定消息也需清理URL、query、header赋值、控制符、ANSI、超长/非法UTF8；隐藏动作标记`redacted/truncated`。
- 安全attrs可从`traceId/method/route/status/durationMs/taskId/operation/kind/component/state/level`等有限标量开始；`error/reason/message/path/url`不默认放行。只输出需要定位的业务ID、状态与固定诊断，所有原始payload/请求正文均不采集。
- 不把“通用regex能绝对清除任意未知秘密”作为保证。输入必须限定为本项目受控服务日志，未知工具/第三方日志不接入；有高风险内容时整段替换为固定提示。
- 存储轮转失败不能递归写日志；明确source degraded/disabled并继续原输出。若选择启动失败策略，须有可恢复中文错误；常规日志查询能力不应静默拖垮媒体服务。

### 5. 查询、过滤、稳定分页与有界读取

- 建议参数：固定`source`枚举、固定`level`枚举、`from/to` RFC3339Nano、UTF8有界`q`、canonical 32hex `traceId`、`limit`（例如1..100）、不透明`cursor`。拒绝重复/未知参数、无效时间/逆序、超长筛选文本、任意路径/正则/命令。
- 每个Entry有`source/instanceId/sequence/time/level/message/traceId/attrs`。sequence是在服务store内单调递增，不能使用浮点时间当唯一ID；多来源排序为`time DESC, source, instanceId, sequence DESC`，稳定处理同时间记录。
- **不要用offset对实时tail分页。** 第一页固定快照上界，后续页固定同一来源实例与上界；游标应绑定筛选条件与排序。如果做中央短期有界快照缓存，游标用随机snapshot ID+offset，UI提示过期后重新查询，避免伪造复杂游标和跨源漂移。限制快照数量、每份条数、TTL、用户绑定，防止查询本身成为无界内存。
- 可选无快照方式：cursor携带每源epoch/upperSequence和最后排序键，后续始终读取<=首轮上界；轮转缺口/来源重启显式返回`reloadRequired`，不能悄悄换新实例补页。`enginehelper/store.go:228` 的`ReloadRequired`是仓库既有先例。
- 持久文件读取只允许固定日志根和固定轮转名，检查普通文件、拒绝symlink/重解析点，使用`os.OpenRoot`等目录能力；读取末尾有限字节、丢弃起始半行、限制每行、总字节/条数/解析错误计数，保留短读与轮转边界说明。不要因文件伪造length一次分配巨量缓冲。
- 磁盘写入与查询snapshot锁只保护短状态；不持有DB事务/业务mu跨网络。聚合按来源独立短超时与总超时，来源失败仍返回本地结果及明确状态，所有失败或权限错误分开。
- 查询接口的完成日志会在本页响应之后插入，不能期待同次查询包含自己；稳定快照能自然避免翻页追逐自身。页面每次手动/自动刷新要重新开始快照。

### 6. Trace ID 现状

- 未找到`traceId/traceID/X-Trace-ID/traceparent`实现。`internal/app/server.go:430 requestID`只是解析正整数路径标识；业务DTO里的`requestId`是幂等UUID，都不应改成trace语义。
- app入口`internal/app/server.go:135`形成handler后，`:144`由`requestLifecycle.wrap`交给http.Server；`:288` security在route mux外，`:361`auth在各受保护handler外。trace入口必须包到security/auth前，才能记录401/403/404以及health/static/HEAD；已停止准入503也需trace则trace在requestLifecycle外层。
- worker `Handler:259` 包含认证与请求生命周期；trace应包住整个返回handler，不能只包认证成功后的mux。helper `Handler`是固定私有路由，适合统一复用同一trace组件。
- 当前业务绝大多数调用`logger.Info/Warn/Error`，它们不传`r.Context()`；即使新slog handler检查context，也不会自动得到HTTP trace。必须将关键请求方法改用`InfoContext/WarnContext/ErrorContext`或共享`Logger(ctx)`，后台仍能无trace记录并明确是后台事件。
- `internal/app/collection_worker.go:44`、`internal/app/engine_api.go:55`、`internal/app/download_qbittorrent.go:150`都用`http.NewRequestWithContext`，但context值不会自动变成HTTP header。
- worker `internal/collectionworker/service.go:526` 为持久操作从`s.ctx`创建context；这故意让后台操作不随HTTP断开取消，改trace时不能把它替换为会随请求取消的`r.Context()`。

### 7. Trace ID 实现建议与验收

1. 共享内部包定义私有context key、`TraceID(ctx) string`、注入/校验、`http.RoundTripper`或显式`Inject(request)`、入口中间件。用crypto/rand生成16字节并小写hex=32位，拒绝全零/重复header/控制符/超长。随机生成失败必须处理，不用时间/Math.random退化。
2. 公网NAS入口为每次外部HTTP请求生成trace ID，并在执行任何鉴权前回`X-Trace-ID`。worker/helper接收由固定内部调用传入的有效ID以关联同一链路，无效缺失则重新生成。允许客户端提供trace需明确政策，始终仅作为关联元数据，不能授信/替代会话。
3. 每个入口完成日志包含同一`traceId`、固定服务名、method、最终route模板、status、durationMs，必要时bytes；不记录raw URL/query、请求体、Cookie/Authorization/Referer等。未知route归为固定`unmatched`，避免把用户路径或探针payload直接记入日志。
4. response writer记录首个最终status与字节数，1xx不能误记最终状态；提供`Unwrap()`以保留`http.NewResponseController`的read deadline能力，保持Flush/流式行为。不得将音视频变成buffer，也不能破坏`http.ServeContent`的Range/HEAD。可保留或正确代理`Flusher/Hijacker/io.ReaderFrom`，测试大文件实际Range和小正文cleanup deadline。
5. 入口`defer`记录panic/异常结束状态再re-panic，让Go原恢复行为保留；客户端断开/取消在完成日志中有受控状态，不能提前把尚未完成流写成成功完成。永不记录recover值原文（它可能携带秘密）。
6. 在`collectionWorkerCall`与`helperCall`从context显式添加`X-Trace-ID`，worker/helper完成日志就能被app聚合按trace过滤。外部qB/站点是否接收该header不代表其日志已追踪；首期只向本项目信任边界内服务传播，避免把内网关联值散发至任意站点。
7. 请求内业务日志按上下文保留同trace。对异步持久任务，至少在受理日志同时记`traceId+taskId/operation`，后台按taskId查；若要后台继续同trace，需要在受信内部持久记录保存originTraceId并从服务生命周期ctx派生，仅复制ID，不复制请求取消或身份。不能声称HTTP链路ID自动覆盖重启后的整个下载生命周期。
8. trace过滤必须精确匹配规范值，并和source/时间/level/q共同参与稳定快照绑定。UI展示可复制trace；`web/src/api.ts`可在ApiError中保留合法响应header供用户定位，但不得将原错误body/headers整包入日志。
9. 实际验收：匿名401/成员403/未知404/同源拒绝403/health/static/HEAD均有`X-Trace-ID`与完成记录；两次独立外部请求trace不同；app→worker两条完成日志trace一致；关键业务日志同trace；malformed header不注入字段；查询自己trace的完成记录在下一轮可见；离线worker保留本地查询结果；重启/轮转/游标缺口如实处理；原stdout/desktop文件继续写入；真实Range播放和小正文read deadline不退化。

### 8. 追加要求：请求头、响应头、JSON返回值均有traceId

- 用户要求traceId同时出现在请求头、响应头与返回值。入口需把生成/确认的`X-Trace-ID`写回`r.Header`，保证下游处理观察的是规范值；出口header与JSON对象顶层`traceId`必须与context一致。内部调用同样显式注入请求头。浏览器`api`可主动生成规范header，但服务器仍须统一确认并覆盖无效值。
- `internal/app/server.go:418 respond`、`internal/collectionworker/service.go:747 writeJSON`、`internal/enginehelper/service.go:607 respond`是三个统一JSON编码点，可调用共享object-enrichment编码器，保持原DTO字段与状态码、不额外套data envelope。
- **确有顶层数组：**`internal/collectionworker/service.go:467 listHTTP`直接`writeJSON(w,200,ops)`，`ops`为`[]contract.Operation`。数组保持原形状，trace只在header；不要改成`{items,traceId}`或给每个元素加本次请求trace（会污染持久实体语义）。app和helper常规响应目前看到的都是object，但共享编码器仍应保持array/scalar/null原样。
- 编码器应先按原语义JSON编码，再仅对顶层object加入trace字段，避免反射重写所有DTO。不能通过`map[string]any`解码再编码整数：大文件int64可能超过JS安全整数，Go经float64会失真；如采用中间map必须`map[string]json.RawMessage`，并防止重复traceId/覆盖旧上游trace。服务原有实体内嵌ID保持原样。
- `internal/app/upload_response.go:14 encodeUploadResponse`使用`SetEscapeHTML(false)`并有64KiB实际编码预算；`respondUpload:26`必须先加trace再验证整体大小，不能header已发后补字段。`uploadResponsePage`的每项估算不应给每条item塞trace；保留1024B外层预留，最终响应仍检查完整字节数。
- **严格上游解码兼容点：**`internal/app/engine_api.go:82 helperCall`用`DisallowUnknownFields`；`internal/desktop/collection_managed.go:315`对worker返回`decodeStrictJSON`。新JSON顶层traceId若不协调，这两处会把新版助手/worker所有对象响应判无效。可在统一响应解码前仅验证并剥离顶层traceId，再对剩余原DTO保留严格未知字段校验；不要为省事全局取消strict。旧服务无trace的兼容策略要明确，不能强制第三方/旧worker具有新字段。
- desktop托管stdin/stdout的`collectioncontrol`是独立严格控制消息协议，不是HTTP响应，**不要**插入traceId或改变其shape。json文件持久化和桥接工具协议也不应被通用HTTP编码器污染。
- 二进制、视频/音乐Range、图片、EPUB、数据库备份与静态JS/HTML不改正文，保留原Content-Length/ETag/Range/HEAD；header仍提供trace。该对象限定是保持既有媒体协议的必要边界。
- 测试重点：普通成功/错误JSON、worker/helper对象、worker顶层数组、超大整数未改变、上传控制响应真实64KiB边界、严格客户端正常、原数据/控制协议不变、媒体正文逐字节相同。

## Related Specs

- `.trellis/spec/backend/runtime-contract.md`：统一会话、JSON、安全、请求生命周期、流式Range。
- `.trellis/spec/backend/collection-contract.md`：固定worker协议与Bearer、获取操作生命周期。
- `.trellis/spec/backend/engine-bootstrap-contract.md`：助手私有socket、凭据边界、禁止原始容器日志。
- `.trellis/spec/backend/collection-component-contract.md`：固定组件归属及读取边界。
- `.trellis/spec/backend/cross-platform-contract.md`：desktop日志与进程所有权。
- `.trellis/spec/backend/logging-guidelines.md`：当前仍是空模板，适合本任务回写实际日志/trace长期契约。

## External References and Versions

- 无需外网或新增依赖；本建议依据仓库Go1.26、标准库`log/slog`、现有固定worker/helper协议。
- 未调用不确定的qB/Docker日志接口；若后续扩展第三方日志，需另行核实官方版本API、内容脱敏与身份边界。

## Caveats / Not Found

- 现有Go入口没有统一请求完成日志；stdout/desktop日志不自动构成网页可读来源。
- 跨启动安全journal只覆盖新功能接入后的采集，不恢复旧daemon/桌面原始日志，必须明确历史范围。
- 工具/第三方日志的秘密无法依靠key regex全面保证，不应将其原文纳入首版。
- 本研究未运行真实服务/修改实现，未宣称通过任何接口/浏览器/目标NAS验收。
