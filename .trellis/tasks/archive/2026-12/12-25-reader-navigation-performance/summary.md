# 漫画阅读与分集导航性能总结

## 实际交付

- 章节版本只校验所选章节，在同一只读快照中计算版本总数、顺序和分页，并批量读取原 Item。上下章每轮按现有索引取两侧有界候选，共用发布投影和请求门禁，关闭查询后再打开原件。来源为 [漫画导航](../../../../../internal/app/comic_series_navigation.go) 和 [漫集规范](../../../../spec/backend/comic-series-contract.md)。
- 分集导航合并两侧的首轮查询，按季、集、原条目编号继续读取缺少可用版本的方向。候选须通过当前请求的发布校验及授权根内的普通文件检查。尚未重扫的缺失视频也会被跳过。清单读取错误仍向上返回。来源为 [视频导航](../../../../../internal/app/video_series_navigation.go) 和 [剧集规范](../../../../spec/backend/video-series-contract.md)。
- 漫画图页复用至多四份最近打开的索引元数据。目录列表发出的 `entry` 地址保留原页名，旧数字地址按实时可见页序解析。CBZ 按真实文件身份、尺寸、修改时间和索引版本失效，每次读取使用重新授权的文件句柄。实际读页仍核对当前身份、大小、发布状态和路径。来源为 [阅读器](../../../../../internal/app/readers.go)、[页索引](../../../../../internal/app/comic_page_index.go) 和 [运行规范](../../../../spec/backend/runtime-contract.md)。
- 原文件、封面、漫画与导航使用请求级发布门禁。按实际命中的任务读取采集清单，保留历史受管根、目录身份和挂载别名校验。后台扫描及维护继续用完整快照。来源为 [门禁](../../../../../internal/app/download_gate.go)、[采集清单](../../../../../internal/app/collection_import.go) 和 [下载规范](../../../../spec/backend/download-contract.md)。

## 本地性能与行为证据

使用同一 Windows 回环环境、SQLite 夹具和真实本地文件。夹具含 320 章、目标章节 41 个版本、800 张目录页、3,000 张 CBZ 页及 80 个无关任务的 52,000 条清单记录。视频每个方向需跳过 13 个不可用版本。每条路径测量五次。目录先请求目录页再读取其生成的页图地址。

| HTTP 路径 | 修改前中位数 | 修改后中位数 |
| --- | ---: | ---: |
| 章节版本首屏 | 260.21 ms | 13.04 ms |
| 漫画上下章 | 270.92 ms | 28.71 ms |
| 视频上下集 | 82.03 ms | 34.05 ms |
| 目录漫画页图 | 234.99 ms | 30.38 ms |
| CBZ 页图 | 107.76 ms | 8.09 ms |
| 图片封面读取 | 156.04 ms | 24.41 ms |

- [对照脚本](../../../.runtime/reader-performance/bench.py) 与 [性能及构建摘要](../../../.runtime/reader-performance/1a416140/result.json) 记录七条路径业务 JSON 或真实字节一致。另验证前页和当前页删除、CBZ 替换、清单冻结及恢复、文件版本变更、未重扫的普通视频缺失。
- 最终服务构建通过 [漫集 API 99 项](../../../.runtime/verify/reader-perf-final-comic-api/comic-series-result.json)、[剧集 API 42 项](../../../.runtime/verify/reader-perf-final-video-api/result.json) 和 [五媒体核心及稀疏 Range 64 项](../../../.runtime/verify/reader-perf-final-core/run-manifest.json)。通过 [漫集浏览器 67 项](../../../.runtime/verify/reader-perf-final-comic-ui/)、[剧集浏览器 45 项](../../../.runtime/verify/reader-perf-final-video-ui/) 及 [605 页漫画阅读器浏览器 83 项](../../../.runtime/verify/reader-perf-final-reader-ui/result.json)。
- 专项探针通过 [发布门禁](../../../.runtime/reader-performance/publication-gate-probe.txt) 和 [页索引](../../../.runtime/reader-performance/comic-page-index-probe.log) 验证。候选构建通过 [规范化可选 HTTP 跟踪字段后的回收 77 项](../../../.runtime/verify/reader-gate-recycle-trace-20261225/result.json) 和 [受控 BT 原件读取 6 项](../../../.runtime/verify/reader-gate-bt-targeted-20261225/result.json)。Go vet、编译检查、主服务和 worker 构建、格式及差异检查通过。已移除新增临时 Go 单元测试源码。

## 约束与待办

- 目录首次枚举、索引失效和旧数字页地址仍需读取现场目录。页图缓存不持有已授权门禁或源文件句柄。Windows 回环样本只反映该夹具的读取开销，NAS 性能和 Linux 挂载实测待部署验收。
- 完整下载脚本在 [旧版](../../../.runtime/verify/reader-gate-downloads-before-20261225/) 和 [候选版](../../../.runtime/verify/reader-gate-downloads-20261225/) 均遇到 70,000 字节超限 POST 的 Windows 连接重置，服务日志记录了 413。此脚本的完整验收仍待解决，已通过上述受控 BT 和核心 Range 专项。
