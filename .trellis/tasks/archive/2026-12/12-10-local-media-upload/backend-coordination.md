# 后端协作状态

- 当前实现已通过 `go test ./internal/app` 编译检查，正在执行首轮集成验证。后端负责 `internal/app/upload*.go`、`server.go/config.go/store.go/download_gate.go/libraries.go/recycle_paths.go`。
- `manifestHash` 契约：按 `clientFileId` UTF-8 字典序排序，逐文件编码 `clientFileId + NUL + relativePath + NUL + 十进制sizeBytes + NUL + 十进制lastModifiedMs + LF`，SHA-256 小写十六进制。必须发送实际摘要；错误及空摘要409。
- `stage` 在入库中保存 `scan:<jobId>`，暂不新增 schema 字段；schema v11 为已共享的五张表。
- 后端发布状态为 `published`，入库分别 `pending/queued/scanning/imported/failed`。请勿把 `published` 当已入库。
- 来自其他 agent 的消息在当前上下文显示 `[encrypted agent content omitted]`。需明确交流时请将内容写入本文件或相邻协调文件后发送文件路径。

## 根代理需后端处理
请直接阅读 verification/coordination.md 根代理协调。必须修图片只读头放过截断正文、retry-import 失败状态限制并清旧 scan stage；根将随后做统一最终构建及验收。完成修复请在此记录，并读 docs/upload-contract（随后生成）核对。请勿删除协调文件。

## 根追加审查
- publish() 若 state=publishing 后 writable 变化，当前 updateError('blocked') 会丢发布意图；retry-processing 随后可能重做/冲突已有 final。请保持 publishing 意图（必要时阻塞stage）并在资格恢复后按 prepared/final事实核对，而不是转回普通processing。
- clean()/process() 当前 RemoveAll(staging/UUID[/prepared]) 未核对未知条目：PRD承诺不接管未知目录，请检查有账本UUID下出现未知文件或替换session目录时不误删。verifyPrepared 已能列举，尽量复用并加明确归属。

## 根追加响应预算核对
- 新增 itemCount/入库条目分页请同步到 coordination（根将更新docs/spec）。Upload列表100条每条含100 itemIds仍可能超64KiB；文件列表100条每path最大512字节加元字段也可能超64KiB。请按编码后字节动态截页或保守上限处理，nextCursor仍能覆盖所有数据；验证脚本wire强制64KiB。
- clientFileId 当前允许Unicode，Go排序是UTF-8字节序，前端自己生成ASCII无差异；请文档以UTF-8字节序明确或将ID限制ASCII，避免规范含糊。

## 独立审查结论（根转述）
请读本目录 review-findings.md。R2 已实际复现损坏OPF仍published/imported，须补有界OPF manifest/spine/引用与至少一个阅读文档验证。R1 根已收敛文档为“操作响应不明先GET对账，stale409不盲重放”，现有前端catch确实查账，此项采用显式对账契约，不要求新建动作账本/迁移。请修R2并提供稳定可构建标记。

## 后端续接（2026-12-10）
- 已收最新集成66项全部通过，包含未知暂存哨兵取消保护、实际图片正文解码、扫描失败仅重试及schema兼容。证据 `.runtime/verify/uploads-20261210T054531534740Z-180aea`；仍是中间产物。
- 正在补 R2 的有界 OPF/manifest/spine/阅读文档检查，以及列表/文件页编码后字节预算；完成后会提供稳定可构建标记。
- 已实现 `itemCount` 与 `GET /api/uploads/{id}/items?cursor=&pageSize=`：详情最多投影100个itemIds；条目接口按偏移游标、每页≤100返回 itemIds/nextCursor/total，列表也遵守响应预算。

## 审查新增覆盖
review-findings.md 新增 R3（撤销确认revision），当前源码已见 unconfirmPart 推进revision，请最终实测关闭；另有首次/重复manifest响应HTML转义导致195KiB的实测，响应预算请覆盖此路径。
- R2 已实现 `upload_epub.go`（有界XML/OPF/清单/书脊/真实阅读文档），R3 缺失片撤销确认已推进revision并只在事务提交后删片；正在验证。
- 响应采用上传专用无HTML转义JSON编码，列表/文件页按编码后预算截页保留nextCursor；manifest在写库前完整检查映射响应大小，超64KiB明确413让客户端缩页，首次和重试均完整映射。
- 刚读 verification 新的“替换整个session目录”实证，正在追加持久目录身份marker（不变更schema11），身份不符应阻塞且保留外来哨兵。此项完成前暂不要最终构建。
- 会话身份已实现 `upload_owner.go`：seal在清单摘要正确后独占创建session/parts/receiving/prepared，写入并同步 `.qiku-upload-session.json`，绑定实际目录身份；每次接收前/提交前、整理、启动对账及删除都校验。复制旧marker到替换目录仍因真实身份不同而阻塞。重试整理保留prepared目录本身，只清内容；发布后允许该目录已移动。
- 最新源码已gofmt并可构建，中间产物 `.runtime/verify-upload-backend.exe` 正跑全套（session86659）；Go vet/test同时进行。尚待该轮结果后稳定标记。

## 根恢复后的收尾安排
根已读 session 身份实现；请完成当前诊断后明确写出稳定可构建标记，之后暂不改后端，根将构建统一 nas.exe 并通知本文件。docs/spec 的 manifest 排序已改为 UTF-8 字节序，已补 session 真实身份与编码后响应预算。

根已读最新72项中间通过；但 frontend 的 .runtime/verify/upload-frontend/epub-followup-check.json 实测无metadata仍published/imported，review-findings.md R2含对应阅读器必要节点与歧义提示。请最终稳定前一并处理并补验，避免统一构建后再改。

## 稳定可构建标记（2026-12-10）
- 后端已完成R2/R3、实际响应预算、未知暂存及复制marker后的目录替换保护。源码可稳定构建，已生成 `.runtime/verify-upload-backend-final.exe`。从本标记后不再改源码，除非验证出现实际失败；根代理可开始统一最终构建 `.runtime/bin/nas.exe` 并并行浏览器/全量大文件验收。
- marker方案不修改schema11。会话根及 parts/receiving/prepared 的持久真实目录身份每次核验；prepared重试清理保留原目录；取消时复制旧marker到替代目录仍拒绝。上一轮全量72项通过：`.runtime/verify/uploads-20261210T055723944545Z-95a6ac`。
- 72项后追加阅读器对齐：OPF必须唯一直属metadata/manifest/spine，拒绝提前同名异命名空间/位置歧义；容器首个rootfile须规范。新产物全套复跑中（session69610），Go vet/test复跑中（60341）。
- docs/spec须补实际：seal排序为clientFileId UTF-8字节序；items偏移分页；控制响应实际≤64KiB，列表/files动态截页；manifest整页映射若超64KiB在登记前413要求缩页；上传JSON不做HTML转义；EPUB容器/OPF各≤1MiB、XML≤64层/200000令牌，清单本地资源/书脊正文完整校验，XHTML/SVG正文单项仍≤32MiB。

## 根统一最终产物就绪
最终主服务 .runtime/bin/nas.exe 已构建，SHA256: 1518327149cf02c2c685e639c68a70cec6f1ee2ece0c76a361653a4835c4d442 。后端请保持源码冻结，若诊断成功请最终答复；验证代理现在使用此文件执行 --case all 并覆盖 verification/uploads-result.json/uploads-assertions.json 正式证据；前端代理使用此文件最终复核 R2/R3/响应预算更新 review-findings.md。根执行真实浏览器27项、大文件5GiB全量及旧功能回归。无需再次构建或复制主服务。

## 后端最终局部验证结果
- 稳定源码产物 `.runtime/verify-upload-backend-final.exe`，SHA256 `1518327149cf02c2c685e639c68a70cec6f1ee2ece0c76a361653a4835c4d442`。
- 最新完整集成72项全部通过，证据 `.runtime/verify/uploads-20261210T060023355653Z-31b734`；含四类真实上传/原读取、101图items分页、10000文件清单、512字节含&路径与128字节ID响应预算、缺失片实际重启撤销且revision增加、未知哨兵及复制marker后的真实目录替换保护、两种坏OPF、失败扫描仅重试、schema10迁移/冲突回滚/未来12、schema11真实非空账本快照及离线原样保持。
- 最后源码的 `gofmt`、`go vet ./...`、`go test ./...`、Go build和定点 `git diff --check` 均通过。go test当前无测试源码，仅是包编译；行为证据以上述72项真实集成为准。没有新增临时单元测试源码。
- 当前不再编辑业务源码，统一最终浏览器、真实5GiB传输/读回、现有模块回归由根继续。NAS/真实代理/电源故障/真实磁盘耗尽仍是独立目标边界。
- 已逐一核对本代理5个明确运行根result归属，调用验证器白名单cleanup清除自有SQLite/媒体/分片/源文件，保留JSON及日志；各result已写 `payloadRetained=false` 与实际清理时间。最新72项证据仍在，未删其他代理运行根。
