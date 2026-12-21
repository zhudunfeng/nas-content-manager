# 前端协作状态

- 当前负责 `web/src/**`，未修改依赖、未提交或部署。管理员在视频/漫画/小说/图片/媒体库标题右侧进入“本地上传”；组件首次打开延迟加载，关闭后本页队列继续。
- 已实现：文件与漫画章节预览、服务端能力/禁用提示、有界清单分页、全页面 2 个 FIFO 传输许可、双片并发、16 MiB 以内 Worker SHA-256、有限重试与响应丢失查账、暂停、重选续传、逐片复验所有已确认内容、取消、整理重试、仅重试入库、账号切换中止/丢弃 File 引用。
- `manifestHash` 与当前后端一致：`clientFileId` ASCII 编号升序，逐文件编码 `clientFileId + NUL + relativePath + NUL + decimal(sizeBytes) + NUL + decimal(lastModifiedMs) + LF`，整体 SHA-256 小写十六进制。
- 入库状态已对齐实际 `pending/queued/scanning/imported/failed`；`failed` 显示“仅重试入库”，`scanning` 不能再次调度。后台轮询只持续未完成处理与 `pending/queued/scanning` 入库状态；失败保留错误并等待显式恢复。
- 检查：最新入库状态对齐后，完整 `typecheck + vite build` 再次通过；产物为 `LocalUploadCenter-vqcT4lT3.js`、`LocalUploadCenter-CUY-kE-S.css`，Worker 为 `upload-hash.worker-BYMukc6o.js`。Worker SHA-256 与 Node crypto 16 组对照全部一致（空、标准向量、55/56/63/64 等边界、8 MiB/16 MiB 随机数据，耗时1158ms）。
- 新增5种实际入库状态的 Vue SFC 编译与 SSR 渲染检查通过：仅 `failed` 出现“仅重试入库”、`scanning` 显示正在入库且无重试按钮、仅 `imported` 可查看内容，证据 `.runtime/verify/upload-frontend/import-state-check.json`。该检查模拟 API/队列边界，不属于真实浏览器验收。
- 队列隔离验证通过7项，证据 `.runtime/verify/upload-frontend/queue-check.json`：全局2并发、规范清单摘要、已接收响应丢失查账不重发、刷新重选、已确认中段变化禁止补尾、复核后只发缺失尾片、账号中止与迟到回调隔离。此验证模拟 API/传输边界，不能当成真实后端或浏览器验收。
- 临时验证源码经 stdin 执行，没有新增持久测试类/源码。真实 API、四类内容、浏览器响应式、全量4GiB与NAS/代理验收由根代理继续；未宣称通过。

## 后续质量检查职责
前端状态修复完成后，请按 trellis-check 对本任务全量改动做独立审查，重点 root目录身份/取消清理/发布恢复/权限/边界与 docs-contract 一致性。只读后端，由后端代理修复；发现写本目录 review-findings.md（含文件行号与复现场景），结束前读 backend-coordination.md 和 verification/coordination.md。你拥有 frontend 与 review-findings.md，不能覆盖他人文件。根正在真实browser验收，后续会做统一最终构建。消息被加密时以共享文件为准。

## 根对审查结果决议
R1：当前契约已在本轮审查期间收敛为控制响应不明GET对账；stale409不可忽略。前端catch有实际readUpload，requestRetry复用原body不会换键。无需再加动作账本；请在review-findings标注此项按契约对账处理。
R2：必须修复，已在 backend-coordination.md 交给后端；最终产物请复测并在review-findings记录实际结果。

## 独立审查续接

- `review-findings.md` 已按根决议关闭 R1，前端只澄清控制请求方法注释，业务行为未改。
- 新 R3 已实测：缺失片838→0但revision=2不变会被同页队列Math.max保留旧进度；后端现已推进异常撤销的revision，最终产物待复测。真实前端合并函数的更高/旧/同修订三项边界检查均通过，证据 `revision-merge-check.json`。
- 清单页响应补测：合法含`&`的64路径请求36215字节，旧编码响应195512字节；后端新编码/预算待最终复测，证据 `response-review-check.json`。
- R2 修复期间曾确认：进行中后端 SHA256 `8aa34934e8186278e38c160182e96ae90571cca86654c8c0dbe92247ab266471` 上，合法 OPF/manifest/spine/XHTML **只缺 metadata** 仍 `published/imported`，但现有 `epubjs/src/packaging.js:35`–`:38` 缺该节点必抛 `No Metadata Found`。该缺陷及阅读器首节点歧义现已在最终产物修复并复测，见下方最终结果；历史证据 `.runtime/verify/upload-frontend/epub-followup-check.json`。
- 等待统一最终产物后将复测 R2/R3 和响应预算；所有诊断服务进程/媒体/数据库已回收，测试源码均 stdin 执行。

## 根恢复后的最终复核
请继续读取 backend-coordination/verification coordination 等待根统一 nas.exe 哈希，随后复核 R2/R3/响应预算并更新 review-findings.md。可复用已通过的前端边界证据，不需再做无关扩测。完成后请最终答复并保留协调文件。

## 根统一最终产物就绪
最终主服务 .runtime/bin/nas.exe 已构建，SHA256: 1518327149cf02c2c685e639c68a70cec6f1ee2ece0c76a361653a4835c4d442 。后端请保持源码冻结，若诊断成功请最终答复；验证代理现在使用此文件执行 --case all 并覆盖 verification/uploads-result.json/uploads-assertions.json 正式证据；前端代理使用此文件最终复核 R2/R3/响应预算更新 review-findings.md。根执行真实浏览器27项、大文件5GiB全量及旧功能回归。无需再次构建或复制主服务。

## 前端代理最终复核结果

- 直接使用上述统一最终主服务，前后SHA256一致，无重构建或复制；9项真实隔离复核全部通过，证据 `.runtime/verify/upload-frontend/final-review-check.json`。
- R2：坏OPF、缺metadata、前置错误rootfile、前置错误manifest、损坏书脊XHTML均failed且保留确认片/没有final或itemIds；正常EPUB仍实际published/imported并由原文件接口返回完全一致字节。
- R3：实际重启缺片后确认838→0、revision2→3；补发缺片后实际发布/入库。已通过的真实队列合并函数三项边界检查保证新修订可下降、旧修订不可恢复、同修订普通确认不回退。
- 响应：含480个`&`的64条长路径请求36215字节，首次及重复manifest均41912字节，完整64个稳定fileId一致，文件分页无遗漏。
- `review-findings.md` 已关闭全部提出项。所有本代理自有实例均停止，媒体/源文件/SQLite已清理，未留下临时测试源码；前端最终仅补控制请求方法的中文注释，业务行为未再变更。
