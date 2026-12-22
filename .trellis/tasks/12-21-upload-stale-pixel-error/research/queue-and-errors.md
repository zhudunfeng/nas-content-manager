# Research: 新建上传与旧错误队列的关系

- Query: 当前前端会否按同名、大小或修改时间将新建图片上传复用为旧失败会话；旧像素错误怎样显示、重试时怎样清理。
- Scope: internal；只读源码与已有规格，不执行生产或远端操作。
- Date: 2026-12-14（采用会话客户端日期；路径中的历史日期不作日期推断）。

## Findings

### 结论与可证伪边界

当前源码没有按文件名、大小、mtime自动复用旧上传任务的路径。真正点击“确认上传”会生成新的随机创建请求编号并新建会话。旧任务的错误仍会随历史队列显示，因此需要以实际 `POST /api/uploads` 的请求编号、响应上传ID、后续该ID的 `createdAt/error` 与生产DB事实判定“新建”；不能只凭面板中出现旧错误认定新版仍执行旧校验。

若一次已证实的新创建会话在当前真实运行二进制上产生旧字符串，队列复用假说被推翻，应继续查实际API上游/运行进程/旧写入者。研究未检查远端，不能归因于用户误读、缓存或DNS。

### Files found

| 文件 | 说明 |
| --- | --- |
| `web/src/components/LocalUploadCenter.vue` | 用户选择、明确确认、新建队列及旧/新任务卡片错误显示。 |
| `web/src/upload-queue.ts` | 当前账号内存队列、随机幂等创建、新会话传输、显式重选和操作、历史恢复及轮询。 |
| `web/src/api.ts` | 始终请求同源 `/api`，错误原文来自服务端响应；无像素限制文案生成。 |
| `internal/app/upload_api.go` | 仅 owner/request_id 幂等创建，历史列表/详情与完成/整理重试状态切换。 |
| `internal/app/upload_store.go` | 数据库 `error` 直接读入 Upload DTO。 |
| `internal/app/upload_runtime.go` | 后台调度不会自动重跑一般 failed/blocked 任务。 |
| `internal/app/upload_process.go` | 合并后校验错误持久化；发布和入库成功清除错误。 |
| `internal/app/upload_validate.go` | 当前图片上传只签名/字节校验，旧像素文案不存在。 |
| `scripts/verify_uploads.py` | 真HTTP/DB的创建、分片、完成、入库与原字节验收助手。 |
| `scripts/verify_uploads_browser.py` | 真实前端新建、查找新增upload ID、等待发布/入库和读取原字节。 |

### 新建不会隐式复用历史任务

- `LocalUploadCenter.vue:151-154`：`confirmUpload()` 每次调用 `enqueueUpload(...)`，然后清空当前选择，不查历史同名项。
- `upload-queue.ts:174-182`：`enqueueUpload` 每次调用 `createRequestId()` 产生 key；`state.createRequestId=key`，为源文件创建独立Map和新条目，`entry.upload=null/error=''`，插入队首并调用 `resumeUpload`。
- `upload-queue.ts:186-195`：只有 entry尚无upload 时才用冻结的新 `createRequestId` POST `/uploads`。控制请求网络重试保留同一个键是本次创建幂等，不是跨次文件去重。
- `upload_api.go:140-212`：服务端只查询 `WHERE owner_id=? AND request_id=?`；相同键不同意图返回409。新键创建新UUID，`state='manifesting'`，没有按名称、size、mtime、内容摘要查旧会话。
- `api.ts:88` 附近：请求编号使用 `crypto.getRandomValues` 构造UUID；同一文件重选不决定其值。
- `upload-queue.ts:350-382` 的名字/大小候选匹配仅发生在用户显式为已有entry“重新选择源文件”时；目标是补充该会话源文件。实际继续上传仍逐片核验SHA。该方法不是新建入口。
- `upload-queue.ts:120-128` 的去重仅依据相同服务端upload ID，且清理的是无源文件、不运行的重复历史展示项；不按文件候选合并。

### 旧error会显示，但不会自动变成新任务错误

- `upload_store.go:150-165`：`error` 是持久 `uploads` 列，经 `scanUpload` 原样解码为 `Upload.Error`。
- `upload_api.go:429-468`：历史列表按当前owner和随机upload ID分页，没有隐藏旧failed记录，也没有升级时重写错误。
- `upload-queue.ts:421-449`：`refreshUploadQueue` 将服务端历史任务按upload ID合并进当前列表。没有同ID时创建单独卡片，初始本地 `entry.error=''`，但服务端 `entry.upload.error` 保留。
- `LocalUploadCenter.vue:251`：每张卡片显示 `entry.error || entry.upload?.error`，所以旧失败原文会继续出现在历史卡片，即使新任务已成功。新建卡片与旧失败卡片可以同时存在。
- `upload-queue.ts:455-461`：周期轮询只处理processing/publishing/cancelling，以及仍等待入库的published；failed不主动刷新或自动重试。后台 `upload_runtime.go:283-315` 也不会自动重跑一般未过期failed/blocked任务。
- `upload-queue.ts` 未使用localStorage/IndexedDB持久化上传队列或错误；刷新后的历史error来自服务端。`web/src`/`web/public` 未找到service worker、CacheStorage或registerSW实现。
- `api.ts:37-53`：控制接口调用同源 `/api`；异常消息直接取响应JSON `error`。`server.go:301-303` 为所有 `/api/` 响应设置 `Cache-Control: no-store`。外部代理是否违背缓存头或分流需要另行在线证据，源码不能证明。

### 整理重试会清理持久旧错误并重新校验

- `LocalUploadCenter.vue:256` 的“重试整理”只在failed/blocked显示，点击显式 `uploadAction(entry,'retry-processing')`。
- `upload-queue.ts:390-409`：动作开始清本地entry.error，发送当前revision和新动作requestId到原upload ID，应用服务端返回状态；不会创建另一任务或偷偷改成新建。
- `upload_api.go:654-665`：failed/blocked才能retry；完整confirmed bytes使状态变processing，不完整则receiving，发布未确定则publishing。
- `upload_api.go:686-701`：在同会话动作下SQL设置 `stage='', error='', revision=revision+1`，再 `m.notify()`。因此整理重试会真正重新执行后端路径，不只是隐藏旧提示。
- `upload_process.go:127-207`：处理重新合并/核对已确认分片，然后调用当前 `m.validateFile`；`upload_process.go:269-278` 将实际校验错误再次写入持久error。当前 `upload_validate.go:23-50` 没有解码或像素校验，也没有“图片正文无效或超过…”文案。

### 最小诊断与修复建议

1. 记录用户新建时POST create的全新request ID与upload ID，仅在私有诊断内关联原名，公开证据用摘要/计数。查该upload `createdAt/updatedAt/state/error` 与实际上线时刻、实际可执行文件摘要。
2. 用所提供图片在由当前实际部署二进制启动的隔离实例新建上传，确保ID不在初始历史集合中；完整发送、完成、等待published+imported、读取原文件并比SHA。仅签名验证函数或旧fixture通过不足以覆盖用户路径。
3. 在隔离DB设置一个明确的历史failed/旧错误且保留合法完整分片，执行真正 `retry-processing`；验证动作响应清error，当前代码重新处理成功且原字节不变。不直接修改生产error来消除告警。
4. 若新建路径隔离成功而生产记录仍由旧代码生成，应修实际上游/旧进程问题；不改已正确的新建队列，不添加按名称复用。若仅历史卡片误导，可最小增加任务创建时间/历史任务标识，但这是UX改善，不可冒充限制移除修复。

### 可复用验收入口

- `verify_uploads.py:157` `manifest_rows`、`:250` `wait_upload`、`:273` `complete`、`:285` `transfer` 可接入用户提供的受控Path；`UploadHarness`仅用隔离数据/上传目录，`target/create`使用真实API，`/api/items/{id}/file`读取原字节比对。
- `verify_uploads_browser.py:53-65` `wait_import` 接收操作前已有ID集合，仅等唯一新增会话发布入库，能区分旧卡片和真正新建；`:69-105` 已有真实页面文件选择、确认、原文件比对和实际图片显示流程，可用用户夹具替代生成PNG。
- `verify_uploads.py:763-816` 当前 `verify_unrestricted_image_upload` 覆盖只有签名/超大尺寸头图片、漫画散图和CBZ及32MiB保留边界，属于准入测试，不能替代该用户正常图片路径或历史旧错误恢复测试。
- 原生命周期验证在结果limits中明确“不验证浏览器队列”，所以前次144项后端候选验收不能证明不存在历史卡片误读、实际浏览器/API分流或生产新建路径问题。

## Related specs

- `.trellis/spec/backend/upload-contract.md`：新建严格幂等、历史错误/状态权威、显式整理重试、文件名/size/mtime只作源候选而非内容证明，图片上传不解码/不按像素准入。
- `.trellis/spec/frontend/app-contract.md`：服务端状态权威、账号生命周期隔离及上传UI无像素设置。
- `.trellis/spec/backend/runtime-contract.md`：真实运行binary与候选绑定、生产/隔离验收边界、不可用历史结果替代新的在线证据。
- `.trellis/spec/guides/private-connection-records-guide.md`：共享材料使用 `ssh instabox`；本研究未读连接记录。

## External references

无新增外部依赖、版本选择或外部文档查询；全部结论基于当前仓库源码。Codegraph MCP在主会话报告Transport closed，因此按父任务许可使用rg和文件读取。

## Caveats / Not Found

- 未运行本地/远端实际图片上传，未查看生产DB、浏览器或域名路由。不能据此断言故障根因已定位。
- 未发现当前源码仍有旧中文像素报错；历史error能持续显示是已证实的机制，但用户明确表示“新建”，必须继续用实际新ID核实，不能推翻用户观察。
- 研究只写本文件，没有产品修改、生产状态修改、测试产物或Git操作。
