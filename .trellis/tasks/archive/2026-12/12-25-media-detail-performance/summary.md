# 漫集、剧集与合集详情加载性能总结

## 实际交付与可复用决策

- 漫集详情按现有章节索引读取目标漫集的候选章节，再批量核对相关任务的发布清单。每次读取复用规范化受管根和已选任务的 JSONB 清单。来源为 [漫集查询](../../../../../internal/app/comic_series_store.go) 和 [漫集规范](../../../../spec/backend/comic-series-contract.md)。
- 剧集详情在单次只读快照中计算可见分集。剧集摘要、季统计、搜索总量和分页复用这个结果，并按顺序补齐当前页的原 Item。受管文件仍按路径、根、原文件尺寸和时间戳匹配发布记录。来源为 [剧集详情查询](../../../../../internal/app/video_series_detail.go)、[发布规则](../../../../../internal/app/video_series_store.go) 和 [剧集规范](../../../../spec/backend/video-series-contract.md)。
- 合集成员计数与分页从目标合集的复合主键范围出发，直接核对归属和类型。两次查询使用同一读快照，并复用原媒体筛选、收藏、标签和进度字段。来源为 [条目查询](../../../../../internal/app/items.go) 和 [合集规范](../../../../spec/backend/media-album-contract.md)。

## 验证证据

同一 Windows 回环环境、同一 SQLite 快照的两个服务构建分别执行五次 24 项首屏请求。夹具含 401 章及 9,202 张清单页、300 集及 2,700 个清单条目、70,000 条无关漫画与 60 项合集成员。17 个验证场景在两版的状态码和业务 JSON 一致，涵盖搜索、季过滤、越界空页、发布文件尺寸或时间戳不符、移除标记、无权合集和个人进度。性能夹具直接写入索引与账本，物理发布由实际集成脚本另外覆盖。

| 首屏接口 | 修改前中位数 | 修改后中位数 |
| --- | ---: | ---: |
| 漫集章节 | 529.61 ms | 396.51 ms |
| 剧集分集 | 2,879.58 ms | 160.08 ms |
| 合集成员 | 222.93 ms | 3.38 ms |

- [HTTP 样本、构建 SHA-256 和对照记录](../../../.runtime/tmp/media-detail-http-25a8d4c0/result.json) 与 [本地对照脚本](../../../.runtime/tmp/media-detail-benchmark.py)。
- 实际接口验收通过 [漫集 99 项](../../../.runtime/verify/comic-series-20261225T031325898023Z-8fa24e/comic-series-result.json)、[剧集 42 项](../../../.runtime/verify/video-series-20261225T031325844905Z-c43cda/result.json)、[合集 34 项](../../../.runtime/verify/media-albums-20261225T031325687805Z-d28bb8/result.json)。
- 实际浏览器验收通过 [漫集 67 项](../../../.runtime/verify/comic-series-browser-20261225T031401798991Z-8a3b3e/)、[剧集 45 项](../../../.runtime/verify/video-series-browser-20261225T031401815808Z-e33647/)、[合集 50 项](../../../.runtime/verify/media-albums-browser-20261225T031401534399Z-1ccac4/)。覆盖点击、分页、空态和重试、原阅读或播放、四种视口宽度与两种主题。
- [核心基线](../../../.runtime/verify/baseline-20261225T031400912663Z-ba97dc/run-manifest.json) 通过 64 项，含 5 GiB 稀疏 Range。Go vet、编译检查、主服务和 worker 构建、Vue 类型检查与生产构建、`git diff --check` 均通过。临时 Go 查询计划探针源码已清除。

## 约束与待办

- 持久发布与权限在每个请求的读取快照中计算。受管根、任务路径、字节数、时间戳以及当前库授权共同决定可见性。性能夹具使用注册任务记录，避免后台文件巡检改写人工扩展的账本。
- 当前任务状态为待审查。本轮已完成本地验收。NAS 部署和实际存储环境中的端到端点击延迟仍待验证。
