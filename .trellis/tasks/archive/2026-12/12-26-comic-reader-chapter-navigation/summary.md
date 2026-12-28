# 漫集阅读自动切换章节验收总结

## 交付

- 底部翻页按钮与左右键在章内优先翻页或翻组，章尾再向前进入下一章首页，章首再向后进入上一章末页。末组、首组在存在相邻章时显示对应切章入口。连续滚动到边界后保持当前章，直到主动翻组或翻页。
- 自动跨章保留单页、双页或连续模式、阅读方向和已应用分组大小。手动上下章和目录选章继续恢复目标的已存进度。
- 相邻章实时查询、原条目读取和旧章进度保存串行执行。旧章进度保存失败时停留于原章原页，原入口可重试。

## 可复用决策与约束

- 展示区间起点独立于真实进度。双页回退显示目标章最后一组，保存位置使用该章实际零基末页。连续滚动依旧按可见图片更新进度，翻组按组起点移动。规则已写入 `.trellis/spec/backend/comic-series-contract.md`。
- 使用原章节上下文、Item 授权、页图与进度接口。启动边界定位从目标章实际图片目录求得，按住方向键产生的重复事件留在章内。

## 验证证据

- Windows 本地构建主服务与 worker，前端严格 Vue 类型检查与 Vite 生产构建通过。前端产物在 `.runtime/verify/comic-chapter-navigation-final-web/`。
- Edge 本地漫集验证 **81 项通过**，实际主服务、worker 和页图解码，使用隔离上游协议夹具。双向跨章、RTL、双页奇偶末组、连续翻组、375px 触控、受控503保存失败及修复后重试均有断言。结果在 `.runtime/verify/comic-chapter-navigation-final-browser/comic-browser-result.json`。
- Edge 普通漫画阅读 **83 项通过**，覆盖605页、分组、页图并发、错误重试、进度和四种宽度双主题。结果在 `.runtime/verify/comic-chapter-navigation-final-reader/result.json`。两组最终运行均无未处理页面异常。
- 初轮验证分别遇到嵌套标签精确匹配和搜索防抖期间命中旧卡片，调整为沿用现有标签选择器和等待目标卡片身份。初轮数据保留在 `.runtime/verify/comic-chapter-navigation-browser/` 和 `.runtime/verify/comic-chapter-navigation-browser-retry/`。临时 Go 夹具源码已由验证脚本清理。

## 状态与来源

- 本地实现与验证完成，任务保持 `review`。本轮没有目标 NAS 部署或验收记录。
- 来源 `web/src/components/ReaderDialog.vue`、`web/src/App.vue`、`web/src/comic-series.ts`、`scripts/verify_comic_series_browser.py`、`scripts/verify_comic_reader.py`。
