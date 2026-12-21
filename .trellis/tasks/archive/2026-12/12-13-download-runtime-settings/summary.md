# 下载限制即时设置交付记录

日期：2026-12-13；工作分支 `auto`，基线 `4e83f59`。本地实现与核验完成，状态为 review；未提交、未归档、未推送、未部署。目标站点与 NAS 验收不由本记录替代。

## 实际交付

- “能力设置 → 下载限制与运行策略”新增独立管理员表单，完整呈现共享 Go 注册表 **66 项** 参数。包括任务/查询/网络并发、记录容量、资源预算、磁盘/目录、超时、漫画章节/图片并发与重试/像素/复用、视频分片/HLS/续传/完整重下、黄果列表/作品/单集/响应/播放/等待预算。
- 应用 GET/PUT `/api/collection/settings` 代理真实 worker GET/PUT `/v1/settings`。完整严格数字映射、关联范围、CAS、原 UUID/完整正文重试、32 条持久回执、原子保存和重启读取。部署默认值只用于首次初始化，已保存设置优先。
- 保存后发布不可变运行快照，旧查询取消、未提交预览失效；运行中 JMComic/UAV 等待自有进程树与监控完全退出后安全恢复原任务。不增加手动 Attempts，不改原 Request、UUID、请求摘要、内容选择及来源授权。有效漫画页和黄果同清单账本可复用；无安全检查点则重下；取消/进程归属不确定不能开启新执行。
- 任务实际 ExecutionBudget 与原请求分离，进度、获取、发布、应用验真及历史阅读一致。降低当前设置不破坏已发布图片/视频读取；原长选章请求也能在降低桥接预算后按原编号对账。来源页数、查询、分页、结果与批次上限联动新值。
- 真实 JMComic 下载器的并行计数/进度/凭据使用 RLock；固定黄果解析器通过进程内固定函数实现数值预算，不修改已安装依赖、不读取网络代码。
- 修正 Windows 固定程序长度：保留 JSON stdin，去除字符串外注释/独立单行文档字符串并保持行号；发现跨行字面量则不精简。超过 22000 使用 RFC1924 base85，最终 24000 guard 保留。真实 Go 压缩输出 JMComic11570/UAV22489 字符；真实 Go 受管进程调用锁定两种 Python 探测通过。

来源：`internal/collectioncontract/download_settings.go`、`internal/collectionworker/download_settings.go`、`service.go`、`proxy.go`、`bridge_program.go`、两份 `*_bridge.py`、`internal/app/collection_settings.go` 及相关 collection 文件、`web/src/components/DownloadSettingsCard.vue`、`web/src/download-limits.ts`。

## 可复用决策与长期规则

1. 将内容意图与可变执行预算分开；不得通过改 Request/hash 使新预算穿过旧门禁，检查点绑定也必须使用原内容摘要。
2. 后端注册表同时提供中文说明/单位/范围/默认值，前端按元数据呈现；Python 仅接收相应可信固定子集，Go/Python 类型与范围保持一致。
3. “正在应用”是旧阶段停止及新快照调度状态，不能等同于下载/入库完成。未知写入保持原草稿基准和 UUID/完整正文，轮询不能偷偷升级 CAS 基准。
4. 活动连接池不原地改写；新策略发布新池，降低并发只限制新准入。代理/每主机/连接/TLS/响应头/隧道时限也要防止成为下载器配置后的隐藏较小上限。
5. 长请求的原 UUID 对账应先于当前预算/预览验证；缩小 `jmInputBytes` 后仍保留操作提交的 1MiB 协议包络，新增操作仍需当前有效预览。

已回写：[下载设置契约](../../../../spec/backend/download-settings-contract.md)，并更新 backend/frontend 索引、collection/JMComic/UAV/capability/frontend 契约及 `docs/{collection,jmcomic,uav,api}.md`。

## 踩坑与修复复盘

- **跨层传播遗漏**：提高目录/分片预算时，Go DTO、私密文件/响应体、独立清单、进度、代理资源、发布/历史读取仍有旧 10000/20000/512KiB 常量。按同一次执行快照贯穿，并用超过旧边界的真实解析函数/清单用例核验。
- **压缩实现假设**：Python zlib 与 Go zlib 结果不同，Python 长度通过并不能证明 Go 的启动程序通过。真实 Go 生成发现 UAV 超限，保持 guard 改固定精简与 base85，补 Go→真实解释器探测；不扩大命令行预算。
- **停止后的持久化失败**：旧进程退出后保存 queued 失败若还保留 running，会永远无法再调度。先保存已确认停止的内存事实，调度器必须成功持久 running 后才启动新进程；故障注入先 RED 后 GREEN。
- **错误优先级**：资源取消原因不得覆盖 `errUAVProcess`；取消也不能把未完整退出伪装成 canceled。使用 errors.Join/%w 保留退出屏障，全局优先 recovery_required。
- **解码合并默认值**：向预填默认 map 解码损坏设置会接受 `{}` 或部分字段。改从零值结构解码并检查完整 values/回执，损坏明确失败；先 RED 后 GREEN。
- 以上属于跨层契约、传播遗漏与隐含假设。防复发要求已经落入下载设置契约和可复用集成脚本；新增临时单元测试按项目规则执行后删除。

## 验证证据

| 项目 | 实际结果与证据 |
| --- | --- |
| Go | 最终 `go test ./...`、`go vet ./...`、`go build ./cmd/nas ./cmd/nas-collection-worker ./cmd/nas-desktop` 通过；临时 worker8项与 app5项在删除前通过。worker 实际探测/故障注入/长正文日志 `.runtime/verify/download-settings-final-worker-tests.log` |
| Vue | `npm --prefix web run build`（含 vue-tsc）通过；真实 Vue + 可控 HTTP 面板23项、入口9项，375/768/1024/1440 双主题；`.runtime/frontend-download-settings/{result.json,dialogs-result.json}` 与8张截图 |
| JM 设置闭环 | 真实 app/worker + 图片协议样例，最终106项通过，`.runtime/verify/download-settings-20261213T062736186355Z-a0cc71/result.json`；包含保存/CAS、原任务恢复、不加次数、实际预算、完整8页入库、取消、重启、缩小后阅读 |
| 黄果热更 | 真实 app/worker/FFmpeg + 解析/下载协议样例，56项通过；`.runtime/verify/uav-download-settings-20261213T061734830314Z-fe6195/result.json`。无账本重下/同清单续传/禁用续传/两次完整回退，实际新下载器参数与 Range 入库 |
| UAV 原回归 | 137项通过；`.runtime/verify/uav-20261213T055812617115Z-19c753/result.json` |
| JM 地址兼容 | 72项通过；`.runtime/verify/jmcomic-address-settings-20261213T055751508447Z-8191d0/result.json` |
| JM 真实桥接 | 固定 JMComic2.7.12，4页真实下载、完整性、断点重验/损坏重取；`.runtime/verify/jmcomic-real-bridge-e094a47ff8ae4e67b664a388ac22d0b1/report.json`；并发峰值4、关闭复用重取4页见 `.runtime/verify/download-bridge-limits-fd067cb8051b46a5b6c63b02e429e90b.json` |
| UAV 真实解析 | 固定 UAV3.8.4 完整旧解析回归通过，`.runtime/verify/uav-runtime-policy-full-858d9387de334d7db63b73d604890bb4/report.json`；提高/降低单作品/页面/播放预算、真实请求超时捕获见 `.runtime/verify/download-bridge-limits-59db661a56094f4db1102b990f7cdbed.json`。最终压缩 helper 后旧 bridge_checks 亦通过，bootstrap22236；不含原生 HLS 成功声明 |
| 核心媒体 | `verify_baseline.py --cases core` 56项 passed；`.runtime/verify/baseline-20261213T061217389675Z-ba95d3/run-manifest.json` |
| 过程 | Codegraph CLI用于索引查询；git diff --check通过；本地连接记录仍被忽略且不受跟踪。没有读取或输出真实 SSH 连接值，没有外部消息、提交/推送/部署 |

## 未完成边界与下一步

- 未执行真实站点搜索/下载、真实账号、Docker 镜像运行或目标 NAS 验收；桌面/CLI/Docker共用同一应用/worker运行协议，不等于三种目标部署均已实测。
- 额外尝试真实锁定 yt-dlp 原生 HLS 测试时，本机多种客户端连接新建回环 HTTP 样例返回空 204、样例服务未收到请求，AES读到0字节而失败；固定官方 EXE 下载也遇到 TLS 超时。真实桥接解析和 FFmpeg/协议闭环已通过，但本轮不宣称原生 HLS 下载器专项通过。下一步在网络正常环境执行 `scripts/verify_uav_bridge.py` 的完整 HLS 与 relay/Range专项。
- race检查因当前CGO未启用不可用；没有将编译与普通测试替代为race证据。
- 66项均有有限可调范围；协议最终包络、身份/格式/来源授权和完整性边界保留。HTTP正文、元数据分配不提供无限制模式。
- 供人工审阅提交，提交前按 `.trellis/spec/guides/private-connection-records-guide.md` 检查受跟踪/暂存/未忽略新增内容；本任务未提交、未归档，保留当前任务以便后续目标验收。
