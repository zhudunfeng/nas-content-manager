# 本地媒体上传实现记录

用户于2026-12-10确认“按计划实现”。本任务已完成视频、漫画、小说、图片的本地上传及本地最终验收，状态为review，待审阅提交。远程部署不在本轮范围，目标NAS验收仍未执行。

## 实际交付

- 后端：schema11五张STRICT上传表；专属可写根预检与容量预约；清单分页封存；独立分片、SHA256与持久确认；暂停后恢复、重启对账、取消/过期；有界合并、整批禁止覆盖发布及实际扫描入库。主要来源：`internal/app/upload_*.go`。
- 前端：四类内容及媒体库页入口；漫画CBZ/目录/散图组织预览；两片全局队列、Worker哈希、有限重试、进度与错误；重选后复验全部已确认片；关闭面板继续、账号切换中止；原播放器/阅读器入口。来源：`web/src/components/LocalUploadCenter.vue`、`web/src/upload-queue.ts`、`web/src/upload-hash*.ts`、`web/src/upload-sha256.ts`、`web/src/uploads.ts`、`web/src/App.vue`。
- 兼容：历史上传发布门禁、原回收流程、快照30张核心表、离线维护显式5–11版本范围；历史schema1–10保持冻结。来源：`internal/app/download_gate.go`、`libraries.go`、`recycle_paths.go`、`backup_verify.go`、`account_offline_store.go`。
- 部署/规范：默认关闭的可选上传卷叠加配置及12项有中文解释的参数；使用和接口说明；后端上传可执行契约与前后端索引。来源：`compose.uploads.yaml`、`.env.uploads.example`、`docs/uploads.md`、`docs/api.md`、`.trellis/spec/backend/upload-contract.md`。
- 可复用验收：`scripts/verify_uploads.py`、`verify_uploads_browser.py`、`verify_uploads_large.py`。临时单元检查经stdin执行；保留集成工具与精简证据。

## 可复用决策

1. 四类共用一个分片协议，小文件也只需一片；浏览器全队列2并发，服务端独立限额。先采用独立片与约2S磁盘峰值，保持恢复和整批发布可验证。
2. 只允许显式开启的专属上传根与受管库，不把普通媒体挂载自动改写。数据库账本和上传卷分开备份；备份恢复、离线改密不会隐式运行上传工作。
3. 分片持久确认、发布成品、实际入库是独立事实。入库失败保留成品，只重试扫描；不以传输100%或published代替已入库。
4. 刷新重选必须复核全部已确认片，名称/大小/mtime只是匹配候选。控制响应不明先GET对账，旧revision冲突保留，禁止盲目换键重发。
5. 统一发布门禁复用原扫描、原文件、封面和阅读链路；关闭上传仍保留历史门禁和合法读取。取消/到期仅清确切归属的未发布数据。

## 踩坑与约束

- Go默认JSON解析会接受重复键和大小写字段别名。上传控制接口使用严格解码器，普通64KiB限制保留；只有精确二进制片路由放宽正文和读取期限。
- 只读图片头不能证明正文可解码；ZIP/EPUB入口存在也不能证明书籍结构完整。实际正文与有界OPF/书脊验证必须和正常阅读回归同时保留。
- 入库状态必须对齐`pending/queued/scanning/imported/failed`；失败重试需清旧scan引用，扫描中不能任意重排。
- 大批清单、条目结果和长路径需要独立分页及响应字节预算，不能把10000个结果塞入会话详情。
- JSON默认HTML转义会让合法含`&`路径的响应膨胀；专用响应编码后检查64KiB，清单接受前核对完整映射，分页不能截掉已接受的fileId。
- 撤销确认必须推进revision，让同页队列接受进度下降，同时保留同revision抵抗迟到响应的单调合并。
- UUID、合法片名及可复制marker均不能单独证明目录归属；持久标记需绑定真实目录身份。目录或卷复制恢复会触发身份变化并阻塞，不能宣称通用跨卷恢复已支持。
- 代理聊天内容在本轮出现不可读占位，因此通过任务内coordination文件协调；不能把未读消息当已落实。

## 验证证据

统一主服务 `.runtime/bin/nas.exe` SHA256：`1518327149cf02c2c685e639c68a70cec6f1ee2ece0c76a361653a4835c4d442`；来源提交`c64d0489838e87bcac1506c4da38122feb66210c`加当前未提交改动。Windows10/AMD64、回环HTTP、独立SQLite和媒体目录；2026-12-10执行。前端资源逐文件摘要见浏览器结果，最后注释修改后重新构建与全部浏览器资源摘要一致。

| 检查 | 实际结果 | 来源 |
| --- | --- | --- |
| 上传完整集成 | 72项通过：四类、清单/片协议、恢复、归属、入库和schema兼容 | `verification/uploads-result.json`、`uploads-assertions.json` |
| 当前前端真实Edge | 27项通过：四类及原入口、暂停/刷新重选、四宽度双主题 | `verification/browser-result.json`、`browser-assertions.json` |
| 独立缺陷复核 | 9项通过：坏EPUB、缺片revision、完整映射响应预算；R1/R2/R3已关闭 | `verification/frontend-final-review.json`、`review-findings.md` |
| 全量大文件 | 6项通过：5,386,535,035字节全部发送、实际发布入库、完整读回SHA256一致 | `verification/large-result.json`、`large-assertions.json` |
| 已有模块回归 | 8组626项通过：核心64、下载42、备份38、备份存储18、离线账号86、家庭329、回收15、合集34 | `verification/regression-result.json`及对应断言 |
| 构建与静态检查 | Go vet/test/build、前端typecheck/Vite、56个verify脚本AST、Compose解析及Trellis上下文检查通过；Go无保留测试源码，test仅证明编译 | `backend-coordination.md`、`verification/checks-result.json` |

大文件为真实短H264加合法ISO BMFF free填充，源夹具使用稀疏存储，所有字节真实经HTTP发送和读回；不是长电影或NAS性能基准。独立摘要`402477a40efdb948dc82ceb84fc01b2878ae6ddcffb4ed2597f327f0e9ca7767`。200ms采样：自有服务进程树RSS峰值64,516,096字节（约61.53MiB），上传卷逻辑大小峰值10,773,070,358字节（约10.03GiB）；传输93.470秒、整理发布入库39.771秒。本地数据不能推出生产吞吐。

所有命令均由`python -B scripts/project_env.py --`包装；实际重跑入口为`scripts/verify_uploads.py --binary .runtime/bin/nas.exe`、`verify_uploads_browser.py`、`verify_uploads_large.py`，三者均支持`--evidence-dir`。回归使用`verify_baseline.py --cases core,downloads --large-file`及六个独立领域脚本，原始运行根见各结果。自有服务和浏览器已停止，媒体/SQLite/上传卷清理记录见`verification/regression-cleanup.json`及各上传结果；保留精简JSON、日志、集成工具，无新增临时单测源码。

## 未完成事项与下一步

- 本轮实现及本地验收已完成，等待用户审阅与提交；没有待修复的已知审查项。
- 目标NAS/Linux文件系统、真实反向代理、HTTPS、Firefox、实际移动设备、机器掉电、真实磁盘写满和生产吞吐未在本地Windows回环验收中证明；未来分别执行，不用本地结果代替。
- 未自动提交、归档或远程部署；启用前按`docs/uploads.md`配置预先创建的独占可写上传卷。

规划来源：`prd.md`、`info.md`、`research/`；详细场景与实际覆盖边界：`acceptance.md`；独立审查：`review-findings.md`；实际运行证据：`verification/`。
