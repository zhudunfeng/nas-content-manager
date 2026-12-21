# 独立实现审查

2026-12-10，按 `trellis-check` 审查上传前后端、权限/门禁、发布恢复及文档契约。后端只读，发现由后端负责人处理；前端状态修复已完成。以下行号按审查时源码，后续修改可能移动。

## 新确认问题

### R1 / 已处理：控制响应不明采用显式 GET 对账契约

- 位置：`internal/app/upload_api.go:591`、`:607`、`:658`；对照 `.trellis/spec/backend/upload-contract.md` API 表中“identical operation retry200”。
- `requestId` 仅检查 UUID 格式，没有保存动作类型/请求编号/原修订号。`retry-processing` 第一次成功推进 revision 后，原请求原样重放走旧 revision 拒绝，即使第一次响应只是丢失也返回409。`retry-import` 同样缺少动作幂等账本；`cancel` 在 cancelling 窗口也可能遇到此问题。
- 实测：实际损坏 PNG 经完整片接收后整理失败，对 `retry-processing` 使用同一 `{revision,requestId}` 连发两次，得到202、409（“上传状态已变化，请刷新后重试”），没有变更任何请求字段。
- 影响：控制响应丢失时，约定的安全重放不能确认原操作；前端需额外查账才能区分已接受和失败。建议持久化可比较的操作意图，或明确收敛契约并让客户端按状态对账。不得通过忽略任意 stale revision 放宽成不同动作也成功。
- 处理决议：根代理在本轮审查期间已将实际契约收敛为“控制操作响应不明先 GET 对账，旧 revision 的409保留，不盲目更换请求编号/版本重放”，不新增动作账本或迁移。已核对更新后的 `upload-contract.md` API 表、`web/src/upload-queue.ts:104`–`:115` 与 `:411`–`:414`：有限暂时性重试复用原不可变正文，重试前查询会话，最终失败/冲突也再次查询事实。R1按该明确契约关闭；原202→409实测保留为行为证据，不再列为实现缺陷。

### R2 / 已修复并复测：损坏的 EPUB 包结构仍发布且标记已入库

- 位置：`internal/app/upload_validate.go:177`–`:188`。当前只确认 container 的 `rootfile` 指向现有 `.opf`，未解析 OPF，也不确认可供阅读的 manifest/spine。
- 实测：合法 ZIP，含正确 mimetype、合法 container.xml，但 `OEBPS/content.opf` 正文仅为不闭合的 `<package><metadata>`，且全书无阅读 spine/XHTML。按正常真实上传接口传输、complete，服务端最终返回 `state=published, importState=imported, itemCount=1`。Python XML 解析独立确认该 OPF 不合法。
- 影响：无有效书籍结构的压缩包显示“已入库”，原 EPUB 阅读流程无法打开正文，与正文验证/原阅读器可用目标不符。建议在现有压缩与 XML 预算内验证 package/manifest/spine、引用路径和至少一个有效阅读文档，解析失败保留片并给出整理失败。
- 当前状态：统一最终产物已修复并实测通过，R2关闭。损坏 OPF、缺少 metadata、前置错误 rootfile、前置错误 manifest、损坏书脊 XHTML 五类均进入 failed，确认片保留、没有 final 目录和 itemIds；正常 EPUB 实际 published/imported，原文件接口逐字节一致。
- 修复期间的阅读器对齐复核：现有 `web/node_modules/epubjs/src/packaging.js:35`–`:38` 在缺少 `metadata` 时直接抛出 `No Metadata Found`；新 OPF 校验也应要求该必要节点。另 `container.js:32` 用全文第一个 `rootfile`，`packaging.js` 用全文第一个 `metadata/manifest/spine`，需拒绝位置/命名空间歧义，不能只验证后出现的规范节点而忽略阅读器会先选的节点。这是对进行中修复的静态提示，尚未作为新版本实测结论。
- 后续诊断已实测确认必要 metadata 缺失仍被接受：在后端进行中产物 SHA256 `8aa34934e8186278e38c160182e96ae90571cca86654c8c0dbe92247ab266471` 上，合法 OPF XML、有 manifest/spine/存在且合法的 XHTML，唯一缺少 metadata，最终仍 `published/imported,itemCount=1`。证据 `.runtime/verify/upload-frontend/epub-followup-check.json`。这补充同一个 R2，尚非最终产物；原阅读器按上述真实代码会直接抛出错误。

### R3 / 已修复并复测：撤销缺失片未推进修订号，同页队列保留错误确认进度

- 位置：`internal/app/upload_process.go:102`、`web/src/upload-queue.ts:120`–`:122`。前端在相同控制 revision 下使用 `Math.max` 合并确认字节以抵御迟到的旧响应；后端恢复撤销确认时却只修改字节/预约/updatedAt，没有推进 revision。
- 实测：先确认一个838字节的有效 PNG，再停止自有实例、删除该确切片、重启，GET 从 `confirmedBytes=838,revision=2` 变为 `confirmedBytes=0,revision=2,state=receiving`。现有同页队列按 `Math.max` 仍会显示838字节已确认；完整页面刷新建立新队列才会消除。
- 影响：服务端正确撤销的持久确认事实不能覆盖同页既有进度，违反“确认以服务端持久账本为准”。建议异常撤销确认时推进控制 revision（正常新片确认仍保持原 revision），让前端既能忽略迟到旧事实又能接受进度下降；或者采用有严格新旧顺序的独立账本版本。不要简单去掉 `Math.max` 后引入旧响应回退。
- 补充证据：`.runtime/verify/upload-frontend/progress-review-check.json`，与初次审查同一个独立审查产物；自有进程、媒体和数据库均已清理。
- 前端合并约定已做真实函数边界检查：更高 revision 接受确认进度下降、旧 revision 不能恢复失效字节、同 revision 的普通确认仍抵御迟到响应；三项通过，见 `.runtime/verify/upload-frontend/revision-merge-check.json`。此检查模拟 Vue/API 边界，仍需以最终服务端实际推进修订号为闭环。
- 最终实测：真实进程停止、删除本次确切已确认片、重启后，`confirmedBytes` 从838降为0，`revision` 从2增为3；重新发送缺失片后实际发布/入库成功。结合上述真实前端函数边界检查，R3关闭。

## 对已有响应预算审查的补充

- 除根已指出的列表/文件分页外，清单登记响应也应覆盖编码后的字节预算。实测64个合法相对路径，每段160个`&`、共三段，客户端编号为普通`file-N`；请求仅36215字节（普通64KiB以内），`PUT manifest/0` 返回201、64项、195512字节，主要来自 Go JSON 的 `\\u0026` 转义。证据 `.runtime/verify/upload-frontend/response-review-check.json`。
- 该响应仍由64项及字段长度限制，不是无限响应；但超过当前项目验证工具64KiB控制响应预算。后端正在做编码后预算时需同时处理首次/重复清单页。不能仅削掉本页已接受文件或遗漏稳定fileId；必须维持登记与重试契约。实测进程和生成媒体/数据库已清理。
- 最终实测：同一64项长路径请求36215字节，首次201及重复200响应均为41912字节；完整64个稳定 fileId 一致，文件分页无遗漏。按真实编码预算处理后，本补充项关闭。

## 最终统一产物复核

- 主服务：`.runtime/bin/nas.exe`，SHA256 `1518327149cf02c2c685e639c68a70cec6f1ee2ece0c76a361653a4835c4d442`；复核前后文件哈希一致，未另行构建或复制主服务。
- 真实隔离 HTTP/SQLite/文件系统复核9项全部通过，覆盖 R2 的五个拒绝样本与正常 EPUB、R3 的实际重启和补片后入库、清单首次/重复响应预算及完整映射。
- 完整精简证据：`.runtime/verify/upload-frontend/final-review-check.json`；本次运行根 `.runtime/verify/upload-final-review-bb656209d21646c8914bbb729167c275`。自有服务已停止，媒体、源文件和数据库均已清理；验证代码经 stdin 执行，无新增测试类/源码。
- 本审查提出的 R1/R2/R3 与响应预算补充均已处理。最终全量业务集成、浏览器、大文件、现有功能回归由根代理统一汇总；此处不代替这些证据，也不宣称 NAS/真实代理/断电/真实 ENOSPC 已验收。

## 证据和运行边界

- 补充实测结果：`.runtime/verify/upload-frontend/review-check.json`。
- 实测构建：`.runtime/bin/nas-upload-review.exe`，SHA256 `6ab7668900bb4b1e7ba8c95a501ad90208540278e54b4b1829fb9c1eb7ea152e`。它是审查时源码的独立产物，不能代替根代理最终统一构建的验收证据。
- 使用已有 `UploadHarness`，仅隔离回环 HTTP/SQLite/临时媒体；自有服务进程已停止，生成的媒体和数据库已清理。测试源码通过 stdin 执行，未留下单元测试类或源码。

## 已在根/后端协调中的问题

以下已见 `backend-coordination.md`、`verification/coordination.md`，不重复认领新发现：未知暂存内容清理及目录替换、发布阻塞时保留发布意图、`retry-import` 只允许失败并清旧 scan stage、图片实际正文解码。最终应对修复后产物重新核验。

## 已核对的边界

- `server.go:352` 的鉴权中间件采用成员允许列表，上传路由全部仍需管理员；会话详情、清单、片摘要按真实账号所有权匹配。
- 二进制接收独立限额，精确验证序号、片长、摘要和重放正文，普通 JSON 限额保持64KiB。
- 原始文件、扫描与阅读链路复用持久发布门禁；未发布内容没有 ready 授权。
- 前端已对齐实际 `pending/queued/scanning/imported/failed` 入库状态；扫描中不显示入库重试，只有 imported 提供内容入口。

## 前端交付和检查

前端9个文件及已完成检查详见 `frontend-coordination.md`：完整 typecheck/Vite build、16组 SHA256 标准/随机边界对照、7项队列隔离恢复模拟，以及5种入库状态的实际 Vue SFC 编译/SSR检查均通过。真实浏览器、统一产物集成及全量超过4GiB测试由根代理继续。
