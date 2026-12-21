# Research: 视频剧集前端体验与契约

- Query: 视频剧集下载、入库、剧集浏览、分集修正与连续播放的前端接入点。
- Scope: internal
- Date: 2026-12-10

## Findings

### 已有能力与接入点

| 路径 | 实际能力与建议 |
| --- | --- |
| `web/src/types.ts:66` | Item 无剧集、季、集字段。剧集仍为 video，不增加 ContentType。 |
| `web/src/types.ts:186` | Download 无剧集元数据；需同步 Go/TS DTO、JSON 与 multipart。 |
| `web/src/App.vue:49` | 已有视频主导航；移动端五项不变，在视频页增加“剧集/全部视频”切换。 |
| `web/src/App.vue:234` | loadItems 已处理库/关键词/分页/个人进度；剧集列表保持独立 loading/error/server state，避免覆盖原 items。 |
| `web/src/App.vue:348` | openDetails 为统一详情入口，剧集信息和管理员分集纠错可嵌入已有详情。 |
| `web/src/App.vue:464` | startReading 重新 GET item，关闭详情后打开阅读器。快速切集应增加请求序号或中止器，避免迟到结果覆盖。 |
| `web/src/App.vue:478` | stopReading 恢复页面滚动并刷新列表；剧集视图也需刷新观看进度。 |
| `web/src/App.vue:734` | 详情 DialogShell 已有标签、合集、回收站入口，可嵌入分集元数据编辑器；viewer 只读。 |
| `web/src/App.vue:769` | 阅读器 key 是 user-id/item-id，适合切集时重建局部状态。必须先保存旧集再换 key。 |
| `web/src/components/MediaCard.vue:13` | 视频副标题当前仅时长，可加入剧名和季集标记，不改个人收藏行为。 |
| `web/src/components/MediaAlbums.vue:58` | 可复用 generation、AbortController、disposed 与请求身份保护及服务器分页模式；私人合集不可代替共享剧集索引。 |
| `web/src/components/AddDownloadDialog.vue:82` | 稳定幂等键、冻结表单与未知结果重试已有。剧名/季号须纳入冻结意图及变更 resetRequest。 |
| `web/src/components/AddDownloadDialog.vue:97` | 搜种 JSON、:107 magnet JSON、:99–105 torrent FormData 三种输入均需剧集参数。 |
| `web/src/components/DownloadDetailDialog.vue:166` | GET downloads/{id}/items 已有分页与 open-item，新增 Item.episode 后可自然进入选集。 |
| `web/src/components/CollectionTaskDialog.vue:131` | collection 已使用真实 GET item 打开详情，不可用任务标题假造可播放对象。 |
| `web/src/components/CollectionUAVDialog.vue:236` | 单视频提交冻结 input，批量提交在 :326。新增剧集字段须两种模式一致冻结，重试不能从变更表单重组。 |
| `web/src/components/LocalUploadCenter.vue:65` | 视频只保留 file.name；仅漫画 folder 保留 webkitRelativePath。文件名 SxxExx 可扫描识别，不能声称现有视频上传保留季目录。 |
| `web/src/components/LocalUploadCenter.vue:153` | enqueueUpload(type,title,sources) 是独立上传队列；最小方案不改上传协议，扫描文件名自动关联，入库后纠错。 |
| `web/src/api.ts:20` | 新业务请求用 api<T>，保持 Cookie、X-Qiku-User-ID 和会话 generation 边界。 |

### 播放生命周期关键点

- `VideoPlayer.vue:31` 已定义 ended，在 :416–420 从当前节点事件发出；无需新增播放管线。
- `ReaderDialog.vue:27` 当前 Props 只有 item/imageItems，已有 navigate:[item:Item]。
- `ReaderDialog.vue:637` ended 目前只 saveProgress(true)。应改为 onVideoEnded：先完成旧集进度，再导航实际下一集。
- `ReaderDialog.vue:252` 快照要求 metadata restoration 完成且非 seeking；TS 和无索引 FLV 不写进度，剧集功能不能绕开。
- `ReaderDialog.vue:264–314` 是最多一项在途与一项最新待写、四秒超时的原队列；切集复用此队列，不再建队列。
- `ReaderDialog.vue:327` closeReader 已按快照→关闭写入口→立即 release→await 最终保存→校验 generation 处理；切集应遵循同样顺序，最终 emit navigate。
- `ReaderDialog.vue:339` session change 丢弃队列并 abort；:619 卸载会 flush，切集需设置 closed 防重复旧集保存。
- `ReaderDialog.vue:584` 图片相邻导航无进度，不能直接照搬到视频。
- 新 ReaderDialog 初始只 preload metadata；要真正连续播放须传 autoplay intent，在 metadata 恢复后调用当前节点 play()。play Promise 拒绝应显示手动播放提示。仅换 item 不等于连续播放。
- 自动下一集仅响应实际 ended、有下一集、开关允许、会话有效；末集不回第一集，缺失媒体不自动播放。

### 已与主代理收敛的建议 API

1. `Item.episode? = {seriesId,seriesTitle,seasonNumber,episodeNumber,episodeTitle,metadataSource}`。
2. `GET /api/video-series?libraryId&q&page&pageSize` → `{series,total,page,pageSize}`，服务器按当前 ACL/recycle 过滤封面与计数。
3. `GET /api/video-series/{id}` → `{series,seasons:[{seasonNumber,episodes:Item[]}]}`。完整 detail 必须有明确总数/响应预算；大剧集需分页或受限提示，不无界拼接全部分集。
4. `GET /api/items/{id}/episode` → `{episode,previousItemId,nextItemId}`。邻集应服务器跨分页确定并应用 live ACL，前端 GET item 后播放，不信任旧列表快照。
5. `PUT /api/items/{id}/episode`，请求 `{seriesTitle,seasonNumber,episodeNumber,episodeTitle}`，管理员纠错。需明确解绑方式、并发写入处理及手动值不被重扫覆盖；未知结果先 GET 确认。
6. 下载 JSON body 增加 `series:{title,seasonNumber}`，torrent multipart 同名字段为 JSON 字符串；collection 单集可选 episodeNumber。所有参数冻结进幂等意图。

### 推荐前端实现范围

- 视频页内“剧集/全部视频”切换；剧集按库/关键词筛选，进入剧集按季列分集。
- 分集沿现有详情与播放器，详情展示季集信息，管理员可纠错/解除关联。
- BT 视频下载提供可选剧名/默认季号，原文件选集、发布/入库真实状态不变。
- ReaderDialog 显示当前剧名和 SxxExx、选集、上下集、自动下一集开关；服务端邻集支持跨列表边界。
- 继续兼容全部视频、收藏、继续观看、私人合集、回收站及独立视频。

## Related Specs

- `.trellis/spec/frontend/app-contract.md`
- `.trellis/spec/frontend/video-playback-contract.md`
- `.trellis/spec/backend/download-contract.md`
- `.trellis/spec/backend/upload-contract.md`
- `.trellis/spec/backend/media-album-contract.md`
- `.trellis/spec/backend/family-sharing-contract.md`

## External References / Versions

本研究只复用项目 Vue3/TypeScript、原生 video 与 mpegts.js 管线，无新外部依赖或外部 API 决策。

## Caveats / Not Found

- codegraph 已安装，node `D:/adunsoftware/nodejs/node_modules/@colbymchenry/codegraph/npm-shim.js` 可查询；索引旧：startReading 报 :298 实为 :464，saveProgress 报 :146 实为 :308。本稿行号来自实际源码，未改索引。
- 当前无本地剧集 DTO/视图/连续播放；MoviePilot season 仅是外部自动化字段，不是本地剧集交付证据。
- 视频上传丢弃目录，文件名识别可复用；若要求视频 folder 季目录识别则须扩展上传选择入口。
- 不引入元数据付费服务、转码或新站点；只有实际 Item 可播放。
- 自动下一集需真实双集 MP4：旧集 ended→进度保存→新集解码推进。还应测末集、开关关闭、账号切换、缺失下一集、跨页邻集与重试。类型检查不构成此验收。
