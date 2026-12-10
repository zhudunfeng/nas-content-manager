# Research: UAV 搜索结果多选批量下载入库

- Query: 在不改变 UAV 单视频身份、访问选项、预览和任务协议的前提下，为前端搜索结果增加多选批量下载入库。
- Scope: internal，仅研究当前源码和项目已有批量模式；不需要外部库或上游改造。
- Date: 2026-12-09

## Findings

### 现状与数据流

- `web/src/components/CollectionUAVDialog.vue:14`：来源、库与能力由收集中心传入；当前仅有单条 `selected`、`preview`、`TaskInput`，没有批次行。
- `web/src/components/CollectionUAVDialog.vue:72`：`options()` 只包含公开的 `accessMode/mirror/route/resolution`，默认字段省略。SupJav route 仅适用该站；镜像必须来自当前站目录。
- `web/src/components/CollectionUAVDialog.vue:99`：`search(page)` 请求固定 UAV 搜索接口，旧请求通过 AbortController 与当前请求引用隔离。它每次都 `clearSelection()`，新增跨页选择需另设集合，不能复用单条 `selected`。
- `web/src/components/CollectionUAVDialog.vue:120`、`:138`：单条“选择并预览”发送 `{sourceId,uavSite,videoId,uavOptions}`；URL 模式改用 `uavUrl`。预览读取元数据，不下载媒体。
- `web/src/components/CollectionUAVDialog.vue:160`：确认时冻结 `{requestId,previewId,contentType:'video',createLibrary,libraryId}`，结果不明复用原请求；成功目前立即发 `open-task`。
- `web/src/components/CollectionUAVDialog.vue:176`：未发请求的站点、模式、关键词、URL、选项或来源修订变化取消旧搜索/预览。现有 `input` 非空后直接跳过失效，扩展批次时需细化为“已冻结行保留，未冻结行失效”。
- `web/src/components/CollectionCenter.vue:283`：`taskCreated()` 会卸载所有获取弹窗后打开任务；`:356` UAV 目前只绑定 `open-task`。批量受理一条便发这个事件将提前卸载其余批次，必须增加 `created` 事件供 `restart(true)` 仅刷新事实，用户点击“查看收集任务”才导航。
- `web/src/api.ts:20`：所有请求已经绑定账号 session generation 与 `X-Qiku-User-ID`，每个异步边界检查旧账号；组件仍必须在卸载时 abort、取消定时器，避免旧循环继续。

### 后端可直接复用，无新增批量接口

- `internal/app/collection_preview.go:208`、`:303`、`:329`：预览持久化来源版本、时效、受控标题和私有快照；联网后复核当前来源启用状态及修订。
- `internal/app/collection_preview.go:349`、`:378`：正式 task body 已具有每条稳定 UUID；已接受 UUID 在检查预览失效/来源变化前查回原任务，保留过期或重启后的未知结果恢复。
- `internal/app/collection_store.go:288`、`:299`：request_id 重试核对同一内容及目标，fingerprint 阻止同资源换 UUID 重下。`internal/app/collection_api.go:54` 将明确重复资源投影为 `existingTaskId`。
- `web/src/api.ts:40`：ApiError 只接受409中规范 UUID 的 existingTaskId。批次行可采用 JMComic 已有只读查回原任务的处理，禁止将新请求标作受理、别名到原任务或继续重发。
- 搜索结果规范身份必须按当前 `source + site + videoId` 理解。黄果 `huangguo-<series>-ep-<episode>` 是单集，不能压缩到整剧；不同站可能有相同 videoId。选项与线路不构成新的内容身份。
- 最终标题以服务端预览/持久任务为准，已选摘要中的搜索文本只用于显示。现有入库标题修复继续生效，固定 `media.mp4` 不改名。

### 已有批量模式及可复用边界

1. `web/src/components/CollectionJMComicDialog.vue:25` 的 SearchSelection、`:31` 的 BatchRow 及 `:72` 的 locked，已经实现有界选择、逐行预览、冻结完整请求、受理/已有/失败状态。
2. `web/src/components/CollectionJMComicDialog.vue:98`–`:145` 将清理当前页与搜索意图失效分离，分页/同条件刷新保留选择；按规范编号去重，超过整页容量时禁止“全选本页”，不静默截断。
3. `web/src/components/CollectionJMComicDialog.vue:256`–`:346` 顺序读取预览及提交，失败隔离；未知提交保留原 input，已受理不再发；重复资源只读定位原任务。`:351` 用 previewGeneration 丢弃来源变更后的迟到成功/错误并停止旧预览循环，只使未冻结行失效。
4. `web/src/collection.ts:8` 统一 `collectionBatchLimit=10`；`CollectionTargetFields.vue:43` 读取来源/模式/媒体类型的记忆目标，previewId 可进行精确目标复核。复用同一个视频目标区，不给每行嵌套弹窗或独立表单。

推荐复用这套状态语义和统一10项上限，在 UAV 原对话框增加独立跨页集合与批次预览区。UAV 只有搜索多选，不需要照搬漫画手写编号/章节/全本预算，也不需要改 worker 队列。可保留单条预览与 URL 模式，展示批次时明确返回/退出批次入口；已冻结任意 input 后锁定站点、来源、目标、访问选项及会改变意图的控件。

### 推荐交互及失效矩阵

| 事件 | 行为 |
| --- | --- |
| 勾选/取消、跨页摘要取消 | 维护最多10条规范ID与显示标题；达到上限仍可取消 |
| 全选本页 | 仅追加未选且去重的条目；容量不足整页不变并解释，不能部分静默加入 |
| 翻页、同条件重新搜索 | 清除当前页响应和单条预览，保留跨页集合 |
| 改关键词、站点、来源、模式、访问方式、镜像、线路、画质 | 清除旧搜索/未提交选择/未冻结预览；新预览必须重新绑定所有选项 |
| 预览已选 | 固定规范ID与当前选择快照，最多10次顺序预览，不创建任务；逐行保留中文错误 |
| 确认批次 | 逐条冻结UUID与完整body并顺序提交；个别失败不阻塞其余条，已受理不自动关闭弹窗 |
| 网络/5xx/解码失败 | 行保留原input；允许原预览过期后仍重试同UUID/同body；禁止重新预览替换已发请求 |
| 明确409 existingTaskId | 行状态 existing，只读获取原任务，读取失败提供重读；该新UUID从未被受理，不得重发 |
| 来源轮询修订/停用/移除，批次部分已冻结 | 预览代数递增并停止旧预览循环；未冻结行清空并提示重新预览，已冻结及已接受/已有任务事实保留 |
| 在一条任务 POST 等待期间来源变化 | 不 abort 或重写已经发出的 POST；其结果仍可恢复，但下一条尚未冻结行不可沿用旧预览 |
| 账号变化或弹窗卸载 | api() 账号代数拒绝旧响应；组件 abort 并停止循环，勾选不存localStorage/sessionStorage |
| 预览失效 | 仅未发请求行禁提交，可逐条重新预览；不得自动换UUID恢复未知提交 |

注意同 revision 的不同 sourceId、从启用变停用或来源消失也必须使未冻结行失效，建议监视 `${sourceId}:${source?.revision ?? 'missing'}` 与实际可用来源状态；只监视修订数字不能覆盖所有来源切换。

### 代码与说明建议改动

- 必需：`web/src/components/CollectionUAVDialog.vue`（选择、批次、代数、事件及可访问界面）、`CollectionCenter.vue`（created刷新监听）。
- 复用：`web/src/collection.ts` 的上限、`CollectionTargetFields.vue` 的目标、`api.ts` 的幂等与existingTaskId，不复制网络封装/后端验证。
- 布局借鉴 JMComic 44px 原生 checkbox label、全选/清空按钮、details有界摘要、状态播报及超长标题换行。可将两者真正相同的选择样式放共享collection.css，但不必为两处简单函数引入过度通用的业务框架。
- 文档：`.trellis/spec/frontend/app-contract.md`（UAV批次与状态契约）、`docs/uav.md`、`docs/api.md`、`docs/verification.md` 及本任务验收/回顾。无需修改数据库、worker协议或上游Python。

### 验证复用与实际证据边界

- `scripts/verify_uav.py:213` 的 UAVHarness 已创建独占应用、worker及真实FFmpeg样例，并能统计每videoId下载次数（`:278`）、检查真实入库及媒体Range（`:284`）。固定桥接 `:158`–`:168` 已支持两页1001/1002→1003，黄果映射不同单集、SupJav映射1101/1102/1103，可直接验真实跨页选择。
- `scripts/verify_uav_browser.py:32` 提供真实视频入口、搜索；`:285` 提供单条实际任务→入库→原播放器；`:316` 使用明确受控错误及迟到响应验证UI，`:414` 起可对 verify_uav.py --serve 的隔离 browser.json 运行。保留其会话选项、单条/URL、五站、播放器及未知请求回归。
- 可新增 `scripts/verify_uav_search_batch.py`，参考 `scripts/verify_jmcomic_search_batch.py:330` 自有服务生命周期、前端逐字节副本身份、Cookie上下文、最终清理和失败证据。浏览器需继承project_env启动；不连接现有用户实例。
- 搜索选择、空/10项/整页超额、四宽度双主题、长标题/触控/键盘、部分预览失败、来源修订迟到成功与错误、同UUID未知结果恢复、重复资源只读定位，应分别验收。
- 核心路径至少从两页选择两条，确认前无下载，确认后两个独立任务真实入库，标题等于对应任务/预览，媒体可Range/播放，每ID只下载一次；验证发出POST已被服务接受后丢响应重试不会多下载。
- `.trellis/tasks/archive/2026-12/12-09-jmcomic-batch-download/research/check-report.md:30` 记录真实Vue setup受控传输状态探针，可补充难复现的部分冻结+来源变化状态；此类受控组件/route证据不能充当真实上游或真实下载证据。

## Related Specs

- `.trellis/spec/frontend/app-contract.md`：账号代数、原生单弹窗、稳定UUID、409原任务导航、JMComic批次已有模式与浏览器矩阵。
- `.trellis/spec/backend/uav-contract.md`：五搜索站、单集规范身份、1200字节标题、预览与持久任务、入库标题和实际媒体验证。
- `.trellis/spec/backend/uav-access-contract.md`：镜像/线路/画质、秘密不进入前端、来源修订快照和未知提交原body恢复。
- `.trellis/spec/backend/collection-contract.md`：通用下载、发布与精确入库约束。
- `.trellis/spec/guides/code-reuse-thinking-guide.md`、`cross-layer-thinking-guide.md`：复用既有组件/常量与全链路真实验证。

## External References

- 无外部库选型、上游API变更或外网检索。以上依据当前项目源码与已存在的本地协议验证入口。

## Caveats / Not Found

- CodeGraph CLI 已执行 `status` 与 `query loadPreview --json`。status 声称up to date，但JMComic的loadPreview索引仍指135行，当前源码为195行附近，表明索引未覆盖最新搜索批次改动。本文引用和方案均按当前文件核对，不把索引行号当事实；未重建或写入索引。
- 开始研究时current-task仍指向JMComic旧任务，已通知主代理切换；按本次明确授权仅在新任务research/uav-batch.md写入，未改旧任务或业务代码。
- 本研究未运行构建、浏览器、真实UAV Python/yt-dlp、公开站点或目标NAS；所有验收列表均为建议，不能视为已通过证据。
