# Research: 浏览器原文件分片下载

- Query: 现有原文件下载链路、Range 版本一致性、本地流式写盘和兼容降级。
- Scope: mixed（项目源码与 MDN 一手文档）。
- Date: 2026-12-10

## Findings

### 现有文件与调用链

- `web/src/components/ReaderDialog.vue:106` 定义同源 `/api/items/{id}/file` 地址。
- `web/src/components/ReaderDialog.vue:631` 信息栏、`:632` 播放错误栏、`:636` 音乐面板均通过原生 `a[download]` 下载；适合替换为共享下载控件，避免三个入口各自维护状态。
- `web/src/App.vue:702` 内容详情当前没有原文件下载按钮，可按产品范围复用控件，但不是实现分片所必需。
- `internal/app/server.go:258` 将文件路由注册到 `App.file`，GET 模式同时处理 HEAD。`:118` 原文件 `streams` 容量为 16；漫画/TXT 的 `readerSlots=4` 是另一预算。
- `internal/app/media.go:36` 的 `App.file` 依次执行 `requestItem`、普通文件判断、流预算、`openSource`、真实句柄 Stat，然后交给 `http.ServeContent` 提供原生64位 HEAD/Range。
- `internal/app/media.go:13` 的 `openSource` 通过合法媒体根、下载发布门禁、回收站排除和 `os.OpenRoot` 保持文件路径安全。
- `internal/app/media.go:68` 的 ETag 为 `W/"mtimeNano-size"`，是元数据弱验证器，不能作为强字节身份。
- `web/src/session.ts:12`、`:18`、`:21`、`:27` 分别提供会话代次、页面绑定公开账号、切换事件和迟到响应拒绝。
- `web/src/api.ts:21` 的普通 API helper 为同源请求附加 `X-Qiku-User-ID`，每个异步边界检查代次，并在当前会话401时派发 `session-expired`。文件下载必须遵守同样规则。
- `scripts/verify.py:281` 附近已有大于5GiB稀疏文件的 Range、尾部Range、越界和HEAD覆盖，可补充文件版本前置条件验证。

CodeGraph 查询 `download` 已执行；当前索引主要命中 BT/采集功能及旧行号，源码核对使用 `rg` 和直接读取，避免将旧索引当作现状。

### 外部契约（2026-12-10 实际读取）

1. MDN `Window.showSaveFilePicker()`：有限兼容、需要安全上下文与 transient user activation。应在用户点击处理器内、第一次 await 前调用；不能先 HEAD 再打开选择器。HTTP NAS 地址通常不具备能力，本地可信 loopback 的安全上下文例外以 `window.isSecureContext` 实际值为准。
   - https://developer.mozilla.org/en-US/docs/Web/API/Window/showSaveFilePicker
2. MDN `FileSystemFileHandle.createWritable()`：改动在流关闭前不反映到目标文件；通常写入临时文件并在成功 close 时替换原目标。`keepExistingData: false` 避免复制原文件，完整成功后 close，取消或失败时 abort。
   - https://developer.mozilla.org/en-US/docs/Web/API/FileSystemFileHandle/createWritable
3. MDN `FileSystemWritableFileStream.write()`：支持 `{type:'write', position, data}` 随机位置写入，也支持 seek/truncate；无需把所有片合并成 Blob。
   - https://developer.mozilla.org/en-US/docs/Web/API/FileSystemWritableFileStream/write
4. MDN `If-Range`：禁止使用弱 ETag；条件不满足时返回整个资源的200，条件满足才返回206。当前项目弱 ETag 不能直接放入 If-Range。
   - https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/If-Range
5. MDN Range 指南：支持范围请求时返回206和精确 Content-Range；超界416；不支持Range可能忽略请求而返回200。
   - https://developer.mozilla.org/en-US/docs/Web/HTTP/Guides/Range_requests

`web.run` 检索及打开调用没有返回可用正文，随后通过项目环境内 Python urllib 实际读取上述 MDN 页面，确认关键要求；不把空检索结果当作来源证据。没有依赖第三方转载。

### 方案比较与推荐

| 方案 | 收益 | 约束 | 本次选择 |
| --- | --- | --- | --- |
| 原生链接交给浏览器 | 通用、原生落盘、无需应用全量内存 | 应用无法保证分片策略或展示精确进度 | 保留为小文件和缺少能力时降级 |
| Range + File System Access | 每片独立重试、可控内存、直接本机落盘 | 选择器需要安全上下文和真实浏览器能力 | 推荐用于支持能力的大文件 |
| 分片后数组/Blob合并，或 IndexedDB/OPFS中转 | 可覆盖部分缺少选择器的场景 | Blob合并仍有整文件内存风险，中转增加配额和重复磁盘空间 | 不采用 |

推荐参数作为固定、带中文说明的常量：大文件阈值64MiB、每片8MiB、串行1片、每片最多3次尝试、退避约500ms/1000ms（可按现有项目习惯微调），请求要有有界超时。业务日志只记录受控事件、片号和字节数，不记录账号凭据、来源路径或文件内容。

### 版本一致性和严格接收规则

- 保留弱 ETag，不做全媒体哈希，也不能将元数据摘要改标为强 ETag。
- 推荐新增 `X-Qiku-File-Version` 响应头，来源为当前打开句柄的纳秒mtime和大小；HEAD建立基线，片GET携带同名请求前置条件；不符返回409，拒绝返回全量正文。
- 每个请求仍经过已有会话、账号绑定、媒体ACL、下载发布门禁、回收站和目录句柄检查。
- HEAD取真实 Content-Length、Accept-Ranges和版本；Item.size只用于决定是否展示/调用选择器，不作片边界的权威事实。
- 各片只接收206，精确核对 `Content-Range: bytes start-end/total`、Content-Length、版本和实际读取长度；200、错误范围、变化总长、缺失版本、短片及超长片不得写入目标或被当作成功。
- 建议使用 reader 将响应体有界读取到一个不超过8MiB的数组后再写。`arrayBuffer()` 即使预先检查Content-Length也无法严格限制恶意超长正文的内存；必须边读边计数并在越界时cancel。
- 网络/可恢复503重试当前片；401、403、404、409、416、正文格式错误直接失败。磁盘写入/权限/配额错误不作为网络错误重试。
- 成功片使用明确position写入并推进已确认字节；失败片重试不重复计算进度。只有总长度、片范围和全部写入完成才 close，失败/取消一律 abort。
- 账号切换、组件卸载、用户取消时立即abort网络并清理计时器/监听器；picker返回、HEAD、读流、写流、close等await后都校验会话代次和取消状态。
- 缺能力时保留原生 `<a download>`，不自动转成全文件fetch；能力路径中途失败展示错误和可选原生下载入口，避免用户取消picker后又触发下载。

### 验证建议

1. 小于阈值和能力缺失使用原生下载，无全文件fetch；不支持HTTP/Firefox/Safari通过能力检测降级，避免硬编码浏览器名字。
2. 用有确定内容的三片以上文件验证片序、最后短片、精确offset、最大暂存大小和最终字节完全相等。
3. 注入网络断开、短片、超长片、503、超时，验证仅当前片有界重试、进度不重复和最终写入完整；验证用户取消可中断退避和正在读流。
4. 服务返回200、错Content-Range、错版本、409、416、缺失关键头时立即失败，abort目标而非close；磁盘写入失败不能标记完成。
5. picker进行中、HEAD后、读流中、write后切换账号；旧结果不得显示到新账号，旧401不得派发新会话过期；所有片带页面绑定账号头。
6. 对真实后端验证：HEAD有版本；同版本Range206和精确字节；模拟源mtime/size变化后旧版本409；无新头的播放和原生下载保持原有HEAD/Range行为；未授权和缺会话仍失败。
7. 前端typecheck/build，相关Go vet/test/build，原有`verify.py --large-file`；新生成临时单元测试执行后删除，保留本任务验证记录。
8. 浏览器真实picker/本地写盘人工或自动化环境验收必须与模拟API测试分开记录，不能由mock通过推断跨浏览器真实支持。

## Related specs

- `.trellis/spec/frontend/app-contract.md`：媒体读取有界、中文交互、会话代次与同源账号绑定。
- `.trellis/spec/backend/runtime-contract.md:41`：弱元数据ETag、64位流式读取，不允许全媒体hash和缓冲。
- `.trellis/spec/backend/family-sharing-contract.md`：每次Range都重验Cookie/ACL，私有内容no-store，账号切换隔离。
- `.trellis/spec/backend/download-contract.md`：普通读取必须服从发布门禁；本需求不改BT引擎。

## Caveats / Not Found

- 元数据版本不是密码学内容身份；相同size和相同纳秒mtime的原位内容替换不能被发现。不能宣称强校验、内容hash或不可变快照。
- `createWritable`内部暂存与提交是浏览器实现行为，本功能不支持跨页面重启的持久化断点恢复，也不应承诺关闭页面后继续下载。
- 数据库备份`/api/backup`每次请求生成新快照，不能直接套用此多请求分片协议。
- 图片目录没有可下载单文件，不应为目录渲染原文件下载入口；不在本次增加打包接口。
- 现有会话检查只能防止继续请求或接受旧结果，已被允许且已写入本机的数据不能被账号撤回。
