# 漫集详情首章封面总结

## 交付与约束

- 漫集详情标题区域显示完整可读目录中首个章节的封面。复用摘要的 `series.coverUrl` 和账号对应的代表版本。搜索和分页只改变章节列表。阅读器内章节目录随作品标题一起隐藏封面。来源为[详情组件](../../../web/src/components/ComicSeriesPanel.vue)、[摘要查询](../../../../../internal/app/comic_series_store.go)和[前端规范](../../../../spec/frontend/app-contract.md)。
- 封面请求失败时展示漫画占位图。摘要地址变化时，图片节点随地址更换，旧节点错误不影响新图。分页验收使用独立浏览器页面，避免受挂起请求的路由拦截影响。来源为[详情组件](../../../web/src/components/ComicSeriesPanel.vue)和[浏览器验收脚本](../../../../../scripts/verify_comic_series_browser.py)。

## 验证证据

- 2026 年 12 月 25 日在 Windows 本地使用真实主服务、worker、生产前端和 Edge 浏览器通过 72 项验收。覆盖首章 JPEG、搜索与空结果、大漫集翻页、受控封面请求失败、首章代表版本更新、375/768/1024/1440px 和深浅主题。通过前端类型检查与生产构建、Go vet、Go 编译检查、主服务与 worker 构建以及 `git diff --check`。临时夹具 Go 源码已由验收脚本清理。
- [验收结果](../../../.runtime/verify/comic-series-browser-20261225T082555725681Z-ac4731/comic-browser-result.json)和[断言列表](../../../.runtime/verify/comic-series-browser-20261225T082555725681Z-ac4731/comic-browser-assertions.json)保存在本地 `.runtime`。

## 后续

任务处于待审查状态，验证范围为本地受控数据。目标 NAS 上线和验收待后续发布时执行。
