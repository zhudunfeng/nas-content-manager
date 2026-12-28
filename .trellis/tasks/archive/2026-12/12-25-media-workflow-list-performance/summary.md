# 中优先级媒体加载优化交付记录

本地实现和回归完成，Trellis 状态为 `review`。性能使用 Windows 回环 HTTP 和 `23e09e7` 基线，在同一 SQLite 测试数据上对照。耗时为样本中位数，剧集每项仅两次采样。证据保存在本项目忽略的 `.runtime/`。

| 场景 | 实际交付和边界 | 本地结果 |
| --- | --- | --- |
| 剧集列表 | 实时授权、发布可见性、统计、封面和页码使用同一查询。普通库检查首个有效分集，确定页码后再做统计。查询从剧集走分集索引和条目主键，避免按库反复扫条目。 [实现](../../../../../internal/app/video_series_list.go) · [规范](../../../../spec/backend/video-series-contract.md) | 96 部普通剧集、9 部受管剧集、1,512 条分集索引。同库响应对照 11 项通过。普通列表 11,781.29 → 11.95 ms，受管列表 375.49 → 31.32 ms，越界空页 340.28 → 21.31 ms，无权库 5.28 → 8.42 ms。 [对照](../../../.runtime/media-workflow-performance/video-compare-medium/result.json) · [查询计划](../../../.runtime/media-workflow-performance/video-list-explain.txt) |
| 合集列表与刷新 | 先选本人合集，再对每个合集一次扫描可见成员，得出数量、封面和归属。已打开的合集并发读取摘要和成员，删除或会话变化时取消旧请求。 [查询](../../../../../internal/app/media_album_store.go) · [视图](../../../web/src/components/MediaAlbums.vue) · [规范](../../../../spec/backend/media-album-contract.md) | 239,042 条成员关系，管理员图片列表 264.50 → 221.10 ms，成员账号 335.16 → 253.90 ms。延迟摘要仍可先显示真实成员，删除后迟到响应不进入其他合集。 [对照](../../../.runtime/verify/album-list-before-after-20261225T061807589947Z-b19bd3/result.json) · [并发浏览器](../../../.runtime/verify/album-concurrent-refresh-20261225T061924790129Z-df6141/result.json) |
| 下载文件清单 | 同一只读快照读取版本、锁定、总数和当前页，保留内部完整清单读取。 [实现](../../../../../internal/app/downloads.go) · [规范](../../../../spec/backend/download-contract.md) | 20,000 个文件的首页 52.85 → 4.62 ms，末页 51.82 → 7.14 ms，空页 52.16 → 3.09 ms。60 次并发读取覆盖 41 次已提交的清单版本切换。 [对照](../../../.runtime/media-workflow-performance/task-lists/verify/task-pages-20261225-142540/result.json) |
| 下载任务和采集任务列表 | 下载任务保留未筛选页的索引路径，筛选页及采集列表只暂存行号和排序列，仅补齐当前页公开字段。空页保留总数，下载实时指标按修订合并。 [下载](../../../../../internal/app/downloads.go) · [采集](../../../../../internal/app/collection_api.go) · [分页](../../../../../internal/app/task_list_page.go) · [采集规范](../../../../spec/backend/collection-contract.md) | 与文件清单合计 30 组响应一致。4,000 条采集任务首页 34.23 → 8.12 ms，状态页 14.43 → 4.54 ms。下载状态筛选 1.72 → 1.73 ms，未筛选首页 1.73 → 1.92 ms。 [对照](../../../.runtime/media-workflow-performance/task-lists/verify/task-pages-20261225-142540/result.json) |
| 待处理中心 | 单条 SQL 读取各领域的告警字段，保留关联去重。只读取当前打开和本轮重现的历史，保留首次时间、修订、知悉和复发。来源或映射 JSON 无法解码时保留旧事项并标为过期。 [实现](../../../../../internal/app/automation_attention.go) · [规范](../../../../spec/backend/automation-contract.md) | 600 个健康任务各含 1,000 条清单记录，另有 12,000 条已解决事项。首页 454.48 → 46.29 ms，已解决页 457.97 → 49.85 ms，空页 455.93 → 45.53 ms。完整业务响应和异常生命周期一致。 [对照](../../../.runtime/media-workflow-performance/attention-compare-98bd2a16/result.json) |

## 最终构建验收

- Go 主服务与采集 worker 构建、`go vet ./...`、`go test ./...`、Vue 类型检查和生产构建通过。临时 Go 测试源码已清理，HTTP 和浏览器脚本保留在运行证据目录。通过 CodeGraph CLI 核对调用链并完成 Trellis 独立复核。
- 剧集接口 42 项、浏览器 45 项通过。 [接口结果](../../../.runtime/verify/medium-final-video-api/result.json) · [浏览器结果](../../../.runtime/verify/medium-final-video-browser/browser-result.json)
- 合集接口 34 项、浏览器 50 项、异步刷新专项 3 项通过。 [接口结果](../../../.runtime/verify/medium-final-album-api/result.json) · [浏览器结果](../../../.runtime/verify/medium-final-album-browser/result.json)
- 采集接口 38 项通过，使用真实本地 worker 和可控假 BT 引擎。 [采集结果](../../../.runtime/verify/medium-final-collection-api/result.json)
- 自动化接口 55 项、浏览器 51 项通过。 [接口结果](../../../.runtime/verify/medium-final-automation-api/result.json) · [浏览器结果](../../../.runtime/verify/medium-final-automation-browser/result.json)
- 下载原脚本在基线与候选均于 Windows 超限请求收到连接重置。最终构建的生命周期复跑通过 40 项，跳过普通 JSON 与 torrent 的两条超限请求断言。清单并发及实时指标修订另有专项对照。 [生命周期结果](../../../.runtime/verify/medium-final-download-lifecycle/result.json) · [实时指标](../../../.runtime/media-workflow-performance/task-lists/verify/download-metrics-20261225-142430/result.json)

Instabox 的真实库耗时及真实下载引擎运行效果仍待目标环境验证。
