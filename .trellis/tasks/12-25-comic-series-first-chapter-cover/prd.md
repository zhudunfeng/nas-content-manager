# 漫集详情默认显示第一章封面

## 目标

打开漫集详情时，在标题区域显示第一章封面。

## 需求与验收

- [x] 封面使用漫集全量可读章节按目录顺序排在第一的章节，沿用当前账号的代表版本。
- [x] 章节搜索、空搜索结果和翻页都保留同一封面。目录刷新后如第一章代表版本改变，使用最新摘要中的封面。
- [x] 封面加载失败时显示漫画占位图，章节列表和阅读按钮可继续使用。阅读器内的章节目录保持紧凑。
- [x] 使用本地真实服务与浏览器验证封面加载、搜索、翻页、失败回退和窄屏布局。运行生产前端构建。

## 技术方案

- 复用 `/api/comic-series/{id}` 响应的 `series.coverUrl`。`comicSeriesSummaryFields` 从全部可见章节按 `chapter_order,chapter_id,id` 确定 `firstItemId`，`scanComicSeriesSummary` 用它生成鉴权封面地址。
- 在 `ComicSeriesPanel.vue` 的作品标题区域渲染封面和加载失败占位图。沿用现有请求取消、账号隔离和 `showHeading` 行为。
- 在现有 `scripts/verify_comic_series_browser.py` 中补充真实详情封面断言。

本地验收和剩余事项见[任务总结](summary.md)。
