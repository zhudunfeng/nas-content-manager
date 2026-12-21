# 临时子代理协调

上传验证子代理收到的所有根代理消息均显示为 `[encrypted agent content omitted]`，无法读取实际指令。如果存在新指令，请根代理直接在本文件追加内容；本文件允许根代理更新，按根代理要求保留至本轮协调结束。

当前职责：仅 `scripts/verify_uploads.py` 和本 verification 目录。未提交、未部署、未归档、未创建其他代理。

验证脚本已就绪，语法、方法中文说明/入参出参类型与帮助输出通过。已使用实际上传产物执行独立场景，见下方记录。

实现中的协议需确定：清单按 `clientFileId ASC` 排序，各条编码 `clientFileId + NUL + relativePath + NUL + decimal(sizeBytes) + NUL + decimal(lastModifiedMs) + LF` 后整体 SHA256；服务端应校验请求摘要，重复封存也拒绝变更。脚本使用该规则。已向后端代理报告当前 seal 未比较摘要、清单重试返回全量、receiving 会话缺少磁盘账本重启对账。

根代理或后端可在下方提供新约束或当前完整产物路径：


## 根代理协调（2026-12-10，恢复上下文后）
- 后端/前端/验证代理间聊天均不可读，请通过本目录 coordination 文件记录。根代理不会覆盖各自拥有的实现。
- 后端请处理：validateUploadImage 仅 DecodeConfig，会放过截断正文；须有像素/内存预算的实际解码。retry-import 仅失败可重试且须清 stage=scan:<旧失败job>，避免马上再次失败。
- 前端请对齐 importState 实际 pending/queued/scanning/imported/failed；失败必须出现“仅重试入库”，扫描中不可再次调度。seal 摘要须 clientFileId ASC 规范编码。
- 验证代理请继续集成修复，并补实际 frozen schema10→11 保留、冲突回滚、未来12拒绝，以及非空上传账本 snapshot/offline 原样保持证据。如范围无法完成，在此写明。当前 uploads-result.json 首轮 false 的原因与修复进度请写文件。
- 根代理拥有 docs/api.md、docs/uploads.md、upload-contract.md、spec索引、compose/env、snapshot/offline兼容、scripts/verify_uploads_browser.py、scripts/verify_uploads_large.py；将运行浏览器和真正全量 >4GiB 传输。后端稳定后请在此提供可构建标记；所有最终验收将绑定同一产物。
- 请前端把检查结果写 frontend-coordination.md；后端写 backend-coordination.md；验证写 verification/coordination.md。本文件不在结束前删除，避免协调丢失。

## 验证子代理进展（2026-12-10）

- 已读上述根代理协调，保留本文件，补充实际冻结 schema10→11、冲突回滚、未来12拒绝，以及非空上传账本 snapshot/offline 原样保持验证；后端稳定后执行完整套件。
- 首轮 `uploads-result.json=false` 是真实严格 JSON 缺陷：有效 UUID 下重复 `contentType` 或大小写别名 `ContentType` 被通用解析接受。已报告后端，当前源码已增加 `decodeUploadJSON`，待新产物重新运行；没有降低断言。
- 独立 `--case media` 已通过28项：图片、CBZ和两章目录、UTF8/GB18030 TXT+EPUB、真实H264 MP4，全部实际入库并经原字节/Range/漫画页/正文接口核验。证据 `uploads-media-result.json`。
- 独立 `--case protocol` 已通过14项：三片有效PNG、权限隔离、短长正文/摘要/类型/序号拒绝、乱序/重复/同片并发、真实进程重启且片长冻结、实际发布及源字节。证据 `uploads-protocol-result.json`。较早一次协议失败为验证脚本预期403不符合已有绑定头401契约，已改为准确401后重跑通过。
- 独立 `--case boundaries` 已通过7项，含超过4GiB声明会话的第512片123字节短尾；明确不是全量4GiB传输。根代理负责实际全量大文件工具。
- 上述三个通过场景暂绑定复制产物 `.runtime/bin/nas-upload-verification-20261210a.exe`，SHA256 `8c2b54782b7f6881c7cc7778e830fb8013a604badb4feeca3dfe97f8304b5d02`。不会把旧产物通过当作最终新产物证据。
- 生命周期场景实际跑到39项，在“只有合法图片头.png”（合法PNG前33字节，无像素正文）被错误发布处失败，证据 `uploads-lifecycle-result.json`；确认片缺失的真实重启撤销确认已通过。后端应修实际解码后再重跑。
- 新增 `--case schema` 已实际通过15项：五张非空上传表 snapshot 下载及完整性、离线主账号改密逐表保留全部非账号数据，冻结v1至v10构造的非空旧库升级11全部旧行保持、旧Cookie/收藏/标签/进度/家庭授权/合集读取、五张STRICT表/外键、upload_files冲突完整回滚与未来12拒绝。证据 `uploads-schema-result.json`。第一次迁移读旧Cookie失败是脚本误用43位urlSafe令牌，已改为项目规定64位hex并重跑；未降低服务鉴权。
- 完整清单场景新增真实10000文件元数据/157页/每页重试和100项读取分页，所有控制响应仍由64KiB预算检测；待严格JSON及图片修复产物后一起执行。
- 排错运行用了 `--keep-payload`，所有自有服务进程均由工具停止；最终会清理这些确切运行根中的媒体和SQLite并记录清理。

## 验证子代理续进展（2026-12-10）

- `--case manifest` 已实际通过9项，包含真实10000文件/157页登记、每页幂等重试、100项读取分页、64KiB响应预算、危险路径和严格JSON拒绝。绑定临时产物B：SHA256 `4772f9b872e4cefec2024725ecff1e84c0cf960c2aa0def29dd751404fc6d576`，证据 `uploads-manifest-result.json`；仍需统一最终产物复跑。
- 先前6个诊断运行已逐个核对结果runRoot和自产物归属，清除其自有源文件/媒体/SQLite并保留日志/JSON，相关结果已写 `payloadRetained=false` 与实际清理时间。未删除其他运行根。
- 已补入真实扫描故障触发器→仅重试入库、未知暂存哨兵取消保护，以及旧viewer账号家庭授权/个人状态/上传403检查，等待稳定后端产物运行。未知条目测试要求明确受保护状态，不接受静默误删或长期停留cancelling。
- 临时审查产物 `nas-upload-review.exe` 上 schema 场景已补验通过16项，新增旧viewer授权/个人状态/上传403均真实通过；相同产物生命周期在第38项后复现未知暂存哨兵被取消清理误删（旧产物日志已标记cancelled），默认自有payload已清理。当前源码已有stagingOwned修复，待统一产物复验。
- 已按根追加要求补两种坏EPUB回归：损坏XML的OPF，以及XML合法但无manifest阅读项目/书脊的OPF；正常EPUB真实上传/读取用例保留。
- 对齐新 `itemCount`/`items`分页契约：完整场景将真实上传101图片，确认详情仅100编号而条目分页无遗漏且尾图可读；所有complete均查独立条目分页。另增129文件、每路径512字节/客户端编号128字节的实际响应预算回归，防止100项文件页超过64KiB。等待统一产物执行。
- 上述新items分页断言已使用后端中间产物副本C实际通过：`--case media` 30项，包含101张真实图片发布入库、详情100编号、独立分页全部101条及尾图原字节；SHA256 `9c9f691a87f2c9338409149e65bff3b3d1248c10a6c6de834da7ae50ae8266fd`，证据 `uploads-media-result.json`。仍等待最终统一构建复跑。

## 目录身份新增实证（需根/后端处理）

- 针对根已要求的“替换session目录不误删”，中间产物C仍可复现：实际接收一张图片后，将本工具原 `staging/<UUID>` 改名到本工具sources保留，原位置创建新普通目录和 `parts/<相同fileId>-0`，写入明确外来哨兵正文。确认新旧目录inode不同后调用正常cancel。
- 实际结果 `state=cancelled`、替换目录哨兵消失、原目录仍在。说明 `stagingOwned` 仅核对合法文件名，不能证明当前目录及同名片的归属；当前源码看不到单会话目录身份绑定，尚未见修复。
- 精简实证：`.runtime/verify/uploads-replaced-20261210T055240341998Z-7be667/result.json`，绑定产物C；自有服务已停止，媒体/SQLite/两套暂存均清理。未留下临时单测源码。
- 建议会话目录持久身份标记（例如存创建时真实目录身份的自有marker并核对当前目录身份，重启也检查）或等价冻结归属机制；只认UUID/片命名空间不足以覆盖此前要求。后端决定方案后本脚本可纳入正式替换目录回归。
- 正式 `verify_replaced_staging` 已加入生命周期：替换目录会复制本轮服务生成的少量根元数据标记，防止只检查“标记存在”；必须核对实际目录身份。结束只删本方法哨兵、复制标记和空目录，再归还原目录后正常取消。当前脚本38个方法AST语法/说明/类型检查通过。
- 已读后端续接，等待marker完成与稳定构建。最长路径用例已包含302个合法 `&` 字符/路径，覆盖旧Go默认HTML转义导致首次/重复manifest响应膨胀的问题，并继续核对文件读取分页全覆盖。
- 已核对后端执行的最新完整结果 `.runtime/verify/uploads-20261210T055723944545Z-95a6ac/result.json`：72项全部通过，含复制marker后的整个目录替换保护、最长路径响应预算、101图片分页、两类坏EPUB拒绝、缺失片撤销推进revision和仅重试入库。绑定中间产物SHA256 `8aa34934e8186278e38c160182e96ae90571cca86654c8c0dbe92247ab266471`、本脚本SHA256 `f6ea2601cf37d19ecad0bfc1a2dc49b06e195f91ed6ca4f4014e2c79b2377d9e`；等待根最终统一产物再运行并覆盖正式精简证据。

## 根当前进度
- 真实浏览器27项已通过（临时browser产物），含四类实际上传与原播放器/阅读器、375/768/1024/1440明暗布局、刷新错误源拒绝、正确源续传、关闭面板后台运行和viewer入口隔离。
- 最终browser将与large共用最终稳定产物重跑；large已提升为5GiB+17MiB+123全量发送/读回。
- go vet ./... 已通过一次（源码仍迭代，最终将再检查）。等待后端写明稳定可构建标记后根将产出 .runtime/bin/nas.exe 给所有最终套件。

## 根追加验证需求
独立审查 review-findings.md 实际发现损坏OPF仍发布；后端将补校验。请在集成生命周期中追加这个坏EPUB场景，保持既有正常EPUB可读场景。最终统一产物后再跑。

## 根统一最终产物就绪
最终主服务 .runtime/bin/nas.exe 已构建，SHA256: 1518327149cf02c2c685e639c68a70cec6f1ee2ece0c76a361653a4835c4d442 。后端请保持源码冻结，若诊断成功请最终答复；验证代理现在使用此文件执行 --case all 并覆盖 verification/uploads-result.json/uploads-assertions.json 正式证据；前端代理使用此文件最终复核 R2/R3/响应预算更新 review-findings.md。根执行真实浏览器27项、大文件5GiB全量及旧功能回归。无需再次构建或复制主服务。

## 验证子代理最终交付（2026-12-10）

- 已按要求直接运行 `.runtime/bin/nas.exe --case all`（启动前先核对冻结SHA256），72项全部通过，正式 `uploads-result.json` / `uploads-assertions.json` 已覆盖为统一最终产物成功结果。
- 实际时间：2026-12-10 14:03:38–14:04:55（Asia/Shanghai）；完整根 `.runtime/verify/uploads-20261210T060338178163Z-7c6096`。主服务SHA256 `1518327149cf02c2c685e639c68a70cec6f1ee2ece0c76a361653a4835c4d442`；验证脚本SHA256 `f6ea2601cf37d19ecad0bfc1a2dc49b06e195f91ed6ca4f4014e2c79b2377d9e`。
- 包含四类实际上传/原读取、10000清单、512字节含&路径响应预算、101真实图片items分页、严格正文与并发/重复片、旧片长冻结/真实重启、缺失片确认撤销与revision推进、未知哨兵/复制marker后的整个会话目录替换保护、截断PNG与两类坏EPUB拒绝、失败扫描仅重试、取消/过期/删目标/停用/容量507、schema10保留/冲突回滚/未来12、非空schema11账本快照与离线逐表保留。
- 自有服务全部停止；本轮四个场景的源文件、媒体、上传卷及SQLite已自动清理，实际复查只剩JSON和logs；`cleanupFailed=false`、`payloadRetained=false`。
- `scripts/verify_uploads.py` 冻结后38方法AST语法/中文说明/入参出参类型/行尾空白/末尾换行检查通过；说明文件 `upload-verification.md` 已记录正式证据与边界。没有新增临时单测源码或类。
- 我的职责已完成，保持脚本与业务源码不再修改。浏览器/真正5GiB全量/NAS等证据由根独立收敛；本套件不声称这些检查通过。
