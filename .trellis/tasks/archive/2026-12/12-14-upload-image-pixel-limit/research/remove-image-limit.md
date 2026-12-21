# Research: 移除本地上传图片正文与像素限制

- Query: 查明“图片正文无效或超过40000万像素限制”的触发路径，评估移除像素动态配置、旧设置兼容、保留边界及验收影响。
- Scope: internal；仅查阅仓库代码和规格，无外部技术选型。
- Date: 2026-12-14（按本次客户端日期上下文）

## Findings

### 触发路径与用户措辞的边界

- `internal/app/upload_validate.go:24` 的 `validateUploadImage(reader, name, maxPixels)` 读取至多 `maxPageBytes+1`，接着调用 `image.DecodeConfig`；头部解析失败或非正尺寸在第32行返回目标合并错误，像素乘积超过预算在第36行返回同一错误。
- 第43–45行另有完整 `image.Decode` 校验，错误文案为“图片正文无法完整解码”。仅删除第34–37行的像素比较，仍保留头部无效与完整解码两类拒绝，不能等同于取消正文校验。
- `internal/app/upload_validate.go:202–214` 的 `validateFile` 将图片和漫画散图都送入上述校验；CBZ 使用同一生效像素预算逐页调用 `validateUploadImage`（第81–105行），但任意页面错误都会包装为“漫画页面正文或校验码无效”。因此必须同时清理图片、漫画散图、CBZ 参数传递，避免隐性残留。
- `internal/app/upload_process.go:205` 在合并正文、分片重哈希、长度检查、同步完成后调用 `validateFile`，校验通过才允许后续发布。这次可以只调整媒体内容校验，不影响传输完整性。
- 推荐按用户明确点名“正文无效或超过…像素限制”移除尺寸解析、像素数量和完整图像解码；如继续要求格式一致，可使用不展开像素数据的轻量签名/实际格式识别，并将其错误独立命名。需在最终PRD明确选择，避免把错误改名当作取消限制。

### 动态配置与历史回执兼容

- `internal/app/upload_config.go:9–15` 只为本功能提供默认值、上下界和步进验证；`internal/app/upload_store.go:43` 存储 `atomic.Int64` 生效快照。
- `internal/app/upload_settings.go:14–44` 的 GET DTO、PUT DTO、持久状态均含 `maxImagePixels`；第49、70–74、93、98、103、111–117、176、222–225、251–265和276行分别涉及默认/迁移、激活、校验、幂等比较、返回、持久化与日志。
- `internal/app/upload_json.go:37–103` 严格递归拒绝未知、重复、null和缺少必填字段。直接从 PUT DTO 与持久状态删除字段，会使已经保存的顶层 `maxImagePixels` 和嵌套 `receipts[].input.maxImagePixels` 成为未知字段，`loadSettings` 将认为文件损坏并停止上传；已打开旧前端提交也会被400拒绝。
- 最近32份持久回执绑定真实管理员与完整原始请求。`sameUploadSettingsInput` 还区分可选像素字段是否存在及其值。同 UUID 改变旧字段值不能被当作同一原意图；不能随意丢掉旧回执字段再继续宣称原请求严格幂等。
- 兼容实现可保留仅用于读历史文件/匹配原请求的可选废弃字段，取消其默认、范围检查、生效快照与 GET 输出；新前端不再发送。新保存可去掉顶层预算字段，但旧回执中的原意图需保留。另一方案是专门的旧格式加载迁移及旧输入DTO；复杂度更高，同样必须保存请求匹配证据。
- 对上传启用开关继续保留管理员权限、原版本CAS、持久化成功后生效、最多32份回执、未知结果冻结原请求重试；不得将取消图像限制扩展为改动这些契约。

### 保留的格式、大小、归档与阅读约束

- `internal/app/upload_store.go:126–147` 的 `uploadFileLimit` 已在清单阶段强制图片/漫画散图32 MiB、CBZ 2 GiB及全局文件预算；`web/src/uploads.ts:106–118` 有同样提前提示。取消像素/正文解析不要求放开字节限制或允许扩展名。
- `internal/app/upload_validate.go:26–29` 目前另有32 MiB实际读取边界。CBZ 页面仍应有界读尽并校验真实解压长度和CRC，避免仅检查图片头后提前关闭而跳过ZIP校验。
- `internal/app/readers.go:159–203` 的 `archivePages` 保留中心目录预检、危险路径、2 GiB归档和解压总量、单页32 MiB、压缩比300、加密拒绝、最多10000页和自然排序。取消图像像素校验不应删除这些归档规则。
- `internal/app/upload_validate.go:108–198` 的 TXT/EPUB结构与编码验证、真实视频流验证与本次目标无关。
- 阅读器及缩略图路径还有自身预算，例如 `internal/app/cache.go:171` 的 `image.DecodeConfig`。不应把本地上传取消像素准入扩大为移除浏览、缩略图等所有图片处理保护。

### 前端和脚本影响

- `web/src/components/UploadSettingsCard.vue:6–29,43,53–68,104–108,122–123` 需要清理冻结请求中的预算字段、预算状态/计算、输入/提示/错误、保存启用条件和专用CSS，恢复只管理启用开关的表单；保留原请求重试与冲突重读。
- `web/src/uploads.ts:42–50` 的 `UploadSettings` 去掉像素字段；第106–118行大小校验继续存在。
- `scripts/verify_upload_settings.py:39–58` 严格响应字段集合和保存辅助函数依赖像素字段；第122–126行是像素范围坏输入，第248–268行是旧持久文件/旧请求兼容，第300、336行还有字段依赖。应改成验证响应无像素配置、旧含字段持久文件和嵌套回执可加载、旧原请求重试仍可对账、开关持久化和权限/冲突不退化。
- `scripts/verify_uploads.py:664–685` 目前要求伪装图片与只有合法图片头都不发布，需按最终“正文不校验/仅保留签名”的决策更新；第743–777行动态预算低阈值拒绝测试应替换为不按尺寸/像素拦截的真实传输验收。第715行停用开关也不应再索引 GET 的旧字段。
- `scripts/verify_uploads_browser.py:213–227` 测试预算输入和最高值持久化；应替换为配置项已移除，开关、重读和原请求冻结重试仍可用。既有四宽度/双主题覆盖可以保留。
- 巨型像素验收不宜真的分配数GiB像素；可用只包含合法格式头的超大尺寸小文件，断言上传不进行解码/像素拒绝，并清楚区分“允许发布”与“浏览器可成功显示”。若采用轻量签名校验，纯随机正文仍应拒绝，但只有图片头的正文可以验证不再做完整解码。

## Files Found

- `internal/app/upload_validate.go`：三条本地图片准入路径及TXT/EPUB/视频验证。
- `internal/app/upload_settings.go`：设置API、持久文件、有限幂等回执、加载/生效。
- `internal/app/upload_json.go`：递归严格JSON字段检测及可选字段规则。
- `internal/app/upload_config.go`：像素默认值及取值限制。
- `internal/app/upload_store.go`：原子预算状态和清单文件大小准入。
- `internal/app/upload_process.go`：合并与发布前媒体验证调用。
- `internal/app/readers.go`：CBZ归档和页面预算。
- `web/src/components/UploadSettingsCard.vue`、`web/src/uploads.ts`：前端设置及类型。
- `scripts/verify_upload_settings.py`、`scripts/verify_uploads.py`、`scripts/verify_uploads_browser.py`：真实设置、上传和浏览器验收。
- `docs/api.md:397–398`、`docs/uploads.md:3,44–46`：当前对外像素设置与正文验证说明。

## Related Specs

- `.trellis/spec/backend/upload-contract.md:12–13,44,91–99`：设置API签名、正文/像素准入、默认预算及兼容语义，需要随最终行为修订。
- `.trellis/spec/backend/capability-settings-contract.md:13–14`：应用独立上传开关与像素预算所有权，需要去掉预算描述。
- `.trellis/spec/frontend/app-contract.md:30,298–306`：前端设置、冻结请求及动态预算展示，需要移除预算部分。

## External References

- 无。该调整可由现有仓库契约和标准库既有调用确定，无新依赖及外部选型。

## Caveats / Not Found

- 用户最新措辞同时点名正文无效和像素限制；父代理应在PRD写明取消完整解码还是仅取消像素上限，不能保留同一限制却只改提示。
- 这里只研究，没有执行构建或验收；不能把旧功能已通过的证据当作取消限制后的验证结果。
- 未读取真实Instabox连接信息，未访问NAS或修改生产状态。
- Windows PowerShell不会向rg展开 `internal/app/upload*` 这类路径模式，查询改为目录加 `-g 'upload*.go'`；这不影响代码结论。
