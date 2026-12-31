# JMComic 与 UAV Huangguo 下载限制

分析日期：2026-12-13；基线：`auto` / `96fd84d`。这里列的是当前仓库实现的默认值和限制，未读取线上进程环境、执行实际下载或验证远端站点配额。

## 结论

最直接影响下载的是：两个插件共享默认 2 个执行槽；单个 JMComic 的章节/图片与 Huangguo 的 HLS 分片均串行；每次获取固定 45 分钟；普通任务最多执行 3 次（含首次）；UAV 原始视频只能使用任务字节预算的一半。代码没有为这两个适配器配置固定 KB/s 限速。

JMComic 的默认 1500 页是来源级选章总预算，可设置为 1–10000；整本目录本身还有 10000 页硬上限。Huangguo 每个任务固定为一个真实单集，支持的媒体是普通 MPEG-TS 有限 HLS。

## 共享下载与生命周期限制

| 项 | 具体值或条件 | 配置与实际影响 | 源码 |
| --- | --- | --- | --- |
| 执行并发 | 默认 2，允许 1–4 | `NAS_COLLECTION_WORKER_MAX_CONCURRENT`；整个 worker 的获取任务共享，并非每个插件各 2 个；超出后排队 | `internal/collectionworker/config.go:108`；`service.go:452` |
| 搜索/预览并发 | 固定 2 槽 | JMComic 搜索、UAV 搜索、通用预览共用 `webSlots`；满时 429；与下载执行槽分开，不能靠调下载并发扩大 | `internal/collectionworker/service.go:156`；`jmcomic.go:268`；`uav.go:255`；`tools.go:238` |
| 总字节预算 | 主服务、worker 均默认 20 GiB，实际冻结双方最小值 | 主服务 `NAS_COLLECTION_MAX_BYTES` 为 1 B–1 TiB；worker `NAS_COLLECTION_WORKER_MAX_BYTES` 为 1 MiB–1 TiB；只调高一端不能扩大双方最小值 | `internal/app/collection_config.go:31`；`internal/collectionworker/config.go:98`；`internal/app/collection_preview.go:240` |
| 通用文件预算 | 双方默认 1000，允许 1–10000，取双方最小值 | `NAS_COLLECTION_MAX_FILES`、`NAS_COLLECTION_WORKER_MAX_FILES`；JMComic 改走独立页数预算；UAV 最终固定一个 MP4 | `internal/app/collection_config.go:36`；`internal/collectionworker/config.go:108`；`internal/app/collection_preview.go:266` |
| 磁盘保留 | 默认 512 MiB，允许 0–1048576 MiB | `NAS_COLLECTION_WORKER_MIN_FREE_MB`；这两个未知总大小适配器开始只检查保留空间，不要求一次空出 20 GiB；实际写入每 500 ms 检查并有最终检查 | `internal/collectionworker/config.go:98`；`tools.go:450`、`:501`、`:576`；`files.go:479` |
| 暂存上限 | 总实际字节 ≤ 冻结 MaxBytes；遍历条目 ≤ `MaxFiles*4+100` | 临时原文件、分片、封装文件也参与占用；这是周期检查，不能理解为写入瞬间绝无超调 | `internal/collectionworker/tools.go:639` |
| 最终目录遍历 | 最多 20000 条目，含根和目录；媒体文件还受 MaxFiles 限制 | 极端情况下 10000 页各在不同章节目录，会先触发目录条目限制；页数上限不是所有目录形态均可达到的承诺 | `internal/collectionworker/files.go:79`、`:276` |
| 获取总时限 | 固定 45 分钟 | 包含获取阶段的重新解析、下载、恢复回退、UAV 离线封装和完整解码；没有环境参数可调；每次显式重新执行重新建立此上下文 | `internal/collectionworker/tools.go:446`；`uav.go:538`、`:576`、`:584` |
| 预览有效期 | worker 生成后 5 分钟；同时最多 256 个有效预览 | 页面/任务创建沿用 worker 有效期；过期、来源修订或停用需重预览；已接受请求 UUID 先幂等查找，不因过期重复建任务 | `internal/collectionworker/tools.go:264`；`internal/app/collection_preview.go:322`、`:376`、`:404` |
| 请求超时层级 | 主服务到 worker 单次 RPC 25 s；worker 预览 75 s；JMComic 搜索 20 s；UAV 搜索 30 s | 通过主服务访问时，不能将 worker 的 75 s 解释为端到端可等待时间；25 s 会先中止慢 RPC。下载本身是后台操作，不受这一 RPC 时间当作总下载时限 | `internal/app/collection_runtime.go:16`；`internal/app/collection_worker.go:47`；`internal/collectionworker/tools.go:245`；`jmcomic.go:275`；`uav.go:262` |
| 显式执行次数 | 常规最多 3 次，包含首次，即最多常规再试 2 次 | 仅已停止的 failed/canceled 可重试；活动进程、发布目录、不确定结果阻止重试；请求、预算、选择及授权保持原冻结值 | `internal/collectionworker/service.go:368`；`retry.go:23`、`:31`、`:42`、`:46`、`:95` |
| 重启恢复 | running/canceling 转为 recovery_required | 不自动重新下载；必须核对原结果，不能把重启当作通用续传入口 | `internal/collectionworker/service.go:205` |
| 入库 | 下载后独立发布、校验、扫描覆盖 | 获取完成不等于入库；部分产物、文件版本变化或扫描未覆盖不能成功；JMComic 仅漫画库，UAV 仅视频库 | `internal/collectionworker/files.go:329`；`internal/app/collection_preview.go:436`；`internal/app/collection_import.go` |

## JMComic 专属限制

| 项 | 具体限制与影响 | 源码 |
| --- | --- | --- |
| 每本选章总页数 | 来源 `jmcomicMaxPages` 默认 1500，整数 1–10000；当前 worker 广告独立上限 10000，冻结取最小值；不被通用 1000 文件默认值再次压低；批量时每本独立计算 | `internal/collectioncontract/jmcomic.go:11`；`internal/app/collection_jmcomic.go:19`；`internal/app/collection_preview.go:260`；`internal/collectionworker/service.go:312` |
| 整本目录硬上限 | 整本 pageCount、全部章节实际页数之和均 ≤10000，每章非空；读取整个目录后才处理选择。因此整本超过 10000 页时不能仅靠选少量章节绕过 | `internal/collectionworker/jmcomic_bridge.py:50`；`internal/collectionworker/jmcomic.go:358` |
| 选择粒度 | 只支持整章选择，无逐页范围；空选择代表全本；拒绝重复/未知章节，选择按上游顺序规范化；修改选择需新预览 | `internal/collectioncontract/jmcomic.go:56`；`internal/collectionworker/jmcomic_bridge.py:50`；`web/src/components/CollectionJMComicDialog.vue:201` |
| 单任务内部并发 | 固定 `threading.image=1`、`threading.photo=1`；提高 worker 任务并发不会加快同一本内的单页串行下载 | `internal/collectionworker/jmcomic_bridge.py:231` |
| 请求重试/超时 | 固定 API 客户端 `retry_times=1`、请求 timeout=20 s；成功章节响应但 images=[] 时最多调用原客户端 4 次；非空目录计数不符不靠此规则重试 | `internal/collectionworker/jmcomic_bridge.py:25`、`:138`、`:237` |
| 页面格式 | 输出 JPEG/GIF，单张最大 40000000 像素；逐页验证真实图片、固定数字路径及精确数量；少页、额外页、损坏页、章节分布/身份变化都拒绝发布 | `internal/collectionworker/jmcomic_bridge.py:221`、`:406`；`internal/collectionworker/jmcomic.go:455`、`:490`、`:576` |
| 续传粒度 | 只复用同一原任务中完成并有凭据的页面；重验来源语义、元数据、路径、size/SHA256 和栅格，损坏普通页重下；没有单张图片 HTTP 字节断点和跨任务缓存 | `internal/collectionworker/jmcomic_bridge.py:295`、`:362`、`:406`；`internal/collectionworker/retry.go:85` |
| 第 4 次例外 | 仅旧版特定目录错误、已失败且恰好执行 3 次、已有冻结目录、无进度/字节/产物/检查点/暂存内容，允许一次恢复；不能推广成所有 JMComic 都有 4 次 | `internal/collectionworker/retry.go:230` |
| 批量入口 | 前端每批 1–10 本，只做独立全本任务；预览/提交顺序执行；超预算本需切回单本选章；10 是前端批次大小，不是全系统任务总数上限 | `web/src/collection.ts:8`；`web/src/components/CollectionJMComicDialog.vue:249`、`:312`、`:448` |
| 输入/搜索 | 漫画编号为 1–12 位无前导零正整数，不支持任意 URL；关键词 1–120 字符，页码 1–1000，每页最多 100 项，每项最多 20 标签 | `internal/collectioncontract/jmcomic.go:17`；`internal/collectionworker/jmcomic.go:289` |
| 隐含协议预算 | 桥接请求最多 16 KiB、响应最多 256 KiB；章节列表很长时即使未达 10000 章/页也可能先超协议大小；元数据读取会遍历所有章节 | `internal/collectionworker/jmcomic_bridge.py:50`、`:492`、`:503` |
| 认证/依赖 | JMComic 固定 2.7.12；不提供账号/Cookie 配置，固定桥接禁用运行时装依赖；原生默认未启用 | `internal/collectionworker/jmcomic.go:28`；`internal/collectionworker/jmcomic_bridge.py:227`、`:243`；`internal/collectionworker/config.go:177` |

## UAV Huangguo 专属限制

| 项 | 具体限制与影响 | 源码 |
| --- | --- | --- |
| 下载单位 | 每个任务一个真实单集，ID 为 `huangguo-<series>-ep-<episode>`；作品 ≤2^63−1，集号 ≤2^31−1，无前导零；不支持整剧递归下载 | `internal/collectioncontract/uav.go:44`、`:56`；`internal/collectionworker/tools.go:323` |
| 原视频大小 | 原始 `media.download` 最大 `MaxBytes/2`，默认 10 GiB，另一半留给离线 MP4 副本；两份同时存在时仍受总暂存预算和磁盘余量限制 | `internal/collectionworker/uav.go:504`、`:528`、`:560`、`:574` |
| 分片并发与自动重试 | 固定 `--concurrent-fragments 1`；socket timeout 20 s；`--retries 1 --fragment-retries 1 --extractor-retries 1`；不可用分片直接失败，禁止悄悄跳过 | `internal/collectionworker/tools.go:323`；`internal/collectionworker/uav.go:528` |
| 支持媒体 | 仅 HTTPS 普通 MPEG-TS 有限 HLS，必须 ENDLIST、非空；不接受直播、LL-HLS、GAP/SKIP、fMP4/init-map、分离音轨；不能回退到联网 FFmpeg | `internal/collectionworker/uav.go:348`、`:354`、`:527`；`internal/collectionworker/uav_bridge.py:613` |
| 清单/资源规模 | 清单下载和规范化后均 ≤512 KiB，最多 20000 片段，嵌套解析最多 4 次；中继最多 20002 个不同资源 URL，密钥等 URI 也计入资源数；更换很多密钥时资源限制可能先到 | `internal/collectionworker/uav_bridge.py:21`、`:617`、`:641`、`:666`；`internal/collectionworker/uav_relay.go:158` |
| 加密/分片要求 | 仅 NONE/AES-128，普通 identity 密钥；AES 密钥必须恰好 16 字节，显式 IV 是 1–32 位十六进制；片段时长有限且正；不支持 DRM/SAMPLE-AES | `internal/collectionworker/uav_bridge.py:644`；`internal/collectionworker/uav_relay.go:298` |
| 源站 Range | 只接受明确单一起止区间；源站必须 206、Content-Range 和实际返回长度都准确；忽略 Range、少发、多发不能视为成功 | `internal/collectionworker/uav_relay.go:35`、`:290`、`:316` |
| 离线处理 | 本地流拷贝封装 MP4，不转码修复兼容性；再全片解码、至少一帧、正常结束；解码时长至少为清单时长减 `max(0.5秒,2%)`；只允许最终一个普通 `media.mp4` | `internal/collectionworker/uav.go:574`、`:591`、`:597`、`:675` |
| CPU/时间影响 | 即使网络已经下载完，也要等待封装和全片解码；此阶段仍占同一任务执行槽和 45 分钟上下文；不应把下载进度 100% 当作入库完成 | `internal/collectionworker/uav.go:566`、`:583`；`internal/collectionworker/tools.go:446` |
| 分片续传条件 | 仅显式重试同一 failed/canceled 操作；新解析清单的文本摘要与原摘要相同；`.ytdl` 账本 1–64 KiB、分片索引 1–20000；非空 `.part`；无已完成原文件/MP4；目录仅有认可普通文件 | `internal/collectionworker/retry.go:60`；`internal/collectionworker/uav.go:423`；`internal/collectionworker/uav_supjav.go:164` |
| 续传失效 | 摘要按原始解析清单文本计算；签名 URL、密钥 URI 或文本变化也可能导致摘要变化，继而清理旧片段重新下载；仅视频 ID 相同不够；不是跨任务通用断点 | `internal/collectionworker/uav.go:425`、`:429`、`:436` |
| 恢复失败回退 | 已经命中续传的那次显式重试，如普通传输/内容/封装/解码失败，最多清理后完整重下一次；取消、预算/空间、进程清理、网络策略或身份变化不可使用该回退；仍受该次 45 分钟窗口 | `internal/collectionworker/uav.go:458` |
| 播放线路/画质 | Huangguo 不支持 SupJav 的 7 线路自动回退或手选；画质只允许 highest/lowest/1080/720/480/360，默认最高；数值表示目标高度上限，不是强制转码 | `internal/collectioncontract/uav_options.go:25`、`:152`、`:158`；`internal/collectionworker/uav.go:475` |
| 搜索展开 | 每逻辑页 100 个真实单集；每请求从上游第一页重建，最多 10 列表、100 作品、5000 已检查集记录；跳过记录也计入；共用 22 s；单作品最多 1000 集 | `internal/collectionworker/uav_bridge.py:22`、`:482`；固定上游快照 `huangguo.py:42`、`:641` |
| 实际搜索深度 | 通用请求页码允许 1–1000，但 `(page−1)*100 >= 5000` 直接拒绝，即第 51 页起必然拒绝；前 50 页仍可能更早耗尽时间/列表/作品/记录预算，并非保证可取得 5000 条 | `internal/collectionworker/uav_bridge.py:488`、`:525` |
| 元数据网络 | 桥接单响应 ≤4 MiB、单请求 timeout 最多 12 s；搜索还服从剩余 22 s；固定上游播放 JSON ≤256 KiB；页面暂时失败至多额外尝试 2 次，过长 Retry-After >10 s 不在本次等待重试 | `internal/collectionworker/uav_bridge.py:20`、`:209`、`:333`；固定上游快照 `huangguo.py:266`、`:395`、`:419` |
| 认证能力 | 仅固定站点/镜像域名、现有浏览器会话选项；会话仅 `cf_clearance` 和匹配 User-Agent，不支持账号密码登录或任意 Cookie/header；站点挑战、会话过期、匿名播放拒绝仍会阻断下载 | `internal/collectioncontract/uav_options.go:144`；`internal/collectionworker/uav_bridge.py:50`；`.trellis/spec/backend/uav-access-contract.md` |
| 固定依赖 | UAV-Downloader 3.8.4，固定提交；Python ≥3.12；yt-dlp 必须 2026.10.26，另需 FFmpeg；原生默认未启用；任意升级 yt-dlp 可能使 UAV 能力不可用 | `internal/collectionworker/uav.go:28`、`:134`；`internal/collectionworker/uav_bridge.py:888`；`internal/collectionworker/config.go:203` |

固定上游快照完整路径：`.trellis/tasks/archive/2026-12/12-01-uav-full-integration/research/upstream-source/src/uav_downloader/sites/huangguo.py`。它用于解释仓库锁定的 3.8.4 解析器，不代表远端站点服务当前允许的配额。

## 网络与配置边界

两个插件均经过受控代理。`allowPrivate` 默认 false；已明确授权的单个来源可访问允许的私网/回环与自定义端口，但公网仅 NET_PORT_0006/NET_PORT_0010，保留地址/元数据地址仍拒绝，所有 DNS 答案必须通过检查。Huangguo 清单及媒体资源仍要求 HTTPS。配置继承的 `NO_PROXY` 不能绕过规则。见 `internal/collectionworker/proxy.go` 与 `.trellis/spec/backend/plugin-private-network-contract.md`。

Huangguo CDN 访问头只给原始精确 HTTPS origin 的允许后缀；跨源/子域或不匹配扩展名不携带访问值。因此浏览器能播但跳转目标需要同样私密头时，也可能被本地边界拒绝。见 `internal/collectionworker/uav_relay.go:96`。

当前未见这两个下载链路设置 `--limit-rate` 或固定字节每秒速率限制。下载中心已有的任务限速是另一条受管 BT 流程，不能据此认为插件也受相同设置控制。低速排查优先看串行、网络等待、worker 槽位以及视频解码阶段。

可直接配置：来源 `jmcomicMaxPages`；主服务/worker 的 MAX_BYTES、通用 MAX_FILES；worker 的 MAX_CONCURRENT、MIN_FREE_MB；UAV 当前支持的画质与会话/来源授权。45 分钟总时限、单任务内部并发、3 次执行门槛、HLS/目录/搜索工作量上限在代码中固定，改环境参数不能解除。已接受任务保留原冻结预算，调整来源后应重新预览建立新意图。

## 验证证据与边界

- 通过项目环境执行 `codegraph init`，索引 425 文件、10097 节点、32626 边；`codegraph status` 显示索引最新。
- CLI 查询 `search_huangguo`、`huangguo`、`resume`、`hls`，并用 `codegraph callers search_huangguo`、`codegraph callees resolve_adapter` 确认实际桥接链路；结合 Go/Python/Vue 源码行号核查限制。
- 读取 `.trellis/spec/backend/{collection,jmcomic,uav,uav-access,plugin-private-network}-contract.md`，区分设计契约与当前代码。
- 仅文档分析：未更改业务代码，未生成单元测试，未启动实际下载、浏览器、Docker 或远程会话；不宣称真实站点/目标 NAS 验收通过。
- 未读取线上环境，表格里的默认 2 并发、20 GiB/10 GiB、512 MiB 并不代表特定部署的有效值。若需解释某个失败任务，下一步应核对其冻结请求、worker 配置与安全日志，再判断命中了哪项限制。

> `NET_` 网络端点与来源见[本地记录](../../../../../local/markdown-network-endpoints.md)。
