# 剧集搜索与手机漫画工具栏：交付复盘

## 实际交付

- 视频剧集详情与播放器“选集”共用一套跨季搜索下拉。输入季集号、分集标题、媒体标题或文件名即可搜索；同集多个版本显示实际路径，显式选择后走原播放或切集流程。
- 手机窄屏和低高度横屏中的漫画阅读设置、漫集章节操作和目录默认折叠，由现有标题行的“工具栏／收起”控制。错误提示、退出、当前页和底部翻页仍可用；桌面继续常显原控件。
- 不新增数据库表、媒体身份或播放路径。独立的 Jenkins 任务不属于本次改动。

## 可复用决策与约束

- 搜索独立于常规分集分页和选季。服务端在分页前按同一授权、缺失、回收和发布条件过滤；使用同一个只读事务读取统计和条目，避免授权或发布状态在同一响应内错配；分页和重试保持键盘焦点，搜索结束后仍可恢复原浏览页。播放器选中条目后沿用当前账号、原文件授权与旧集进度交接。
- 折叠只改变工具组占位，不卸载漫画正文。连续阅读仅因用户真实滚动或显式导航更新位置，不把折叠造成的视口变化当作阅读进度。
- 首轮真实缺页用例在 844×390 暴露了纵向占位回归：独立工具开关行令展开设置时正文只剩 63px。将开关合入原标题行，并继续测试展开状态、缺页提示和恢复，而不是只测默认折叠态。长期规则已更新至前端规范。

## 验证证据

最终同一应用产物通过剧集 API 42 项、剧集浏览器 45 项、原播放器 40 项、漫画阅读 83 项、漫集浏览器 53 项和核心集成 56 项。详见 [验收记录](verification.md)。

## 未完成事项与下一步

- 验收覆盖本机 Windows 隔离应用和 Edge（含触控模拟），不代表实体手机 Safari 或目标 NAS 已验证。
- 未提交、部署或归档。本地验收通过后可按 Trellis 流程归档；正式发布需要同时更新后端和前端资产。

## 来源

- [任务 PRD](prd.md)
- `.trellis/spec/backend/video-series-contract.md`、`.trellis/spec/frontend/app-contract.md`
- `internal/app/video_series_api.go`、`internal/app/video_series_store.go`
- `web/src/components/VideoEpisodeList.vue`、`web/src/components/ReaderDialog.vue`
- `scripts/verify_video_series.py`、`scripts/verify_video_series_browser.py`、`scripts/verify_comic_reader.py`、`scripts/verify_comic_series_browser.py`
