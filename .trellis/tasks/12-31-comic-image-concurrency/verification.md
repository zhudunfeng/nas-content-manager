# 漫画默认连续阅读与图片并发验收

## 验证范围

- 使用本机 Edge 无头浏览器、隔离真实 Go 服务和生产前端副本。
- 漫画页由隔离媒体库真实扫描提供，图片请求经实际鉴权接口读取。
- 不访问外部漫画站点，不连接用户实例，不代表真实NAS吞吐或多用户容量。

## 结果

- 生产构建命令`python -B scripts/project_env.py -- npm --prefix web run build`通过，包含严格Vue类型检查和Vite构建，转换344个模块。
- `scripts/verify_comic_reader.py`验收93项通过。新开漫画默认连续阅读并展示首组300页，默认图片并发为1；工具栏调到3后队列填满，降到1后等待在途请求自然结束。并发为3时新增显式当前页优先于近屏页的顺序断言及同页节点不重复启动断言，均通过。设备偏好、存储异常、显式单页键盘、组导航、重试、四宽度双主题和实际进度均通过。
- 漫集跨章浏览器验收82项通过。无续读上下文默认连续阅读，显式续读的双页RTL和连续分组模式跨章后保留。未处理浏览器异常为0。
- 阅读器验收唯一页图HTTP 422来自隔离夹具主动删除末页。恢复后实际点击重试成功，正常流程没有页图错误或503。隔离服务和浏览器均由脚本回收。

## 证据

- 阅读器最新结果`.runtime/verify/comic-image-concurrency-review-20261231-r13/result.json`，断言列表`assertions.json`，四宽度双主题截图位于同一目录。新增的优先级断言已在`.runtime/verify/comic-image-concurrency-review-20261231-r12/result.json`的上一轮完整回归中独立通过。
- 漫集结果`.runtime/verify/comic-image-concurrency-series-20261231-r4/comic-browser-result.json`，断言列表`comic-browser-assertions.json`。
- 回归入口为`scripts/verify_comic_reader.py`和`scripts/verify_comic_series_browser.py`。
- 长期行为契约为`.trellis/spec/frontend/app-contract.md`。

## 尚未覆盖

- 未在真实NAS验证图片读取吞吐、慢网络表现或多用户容量。
- 端到端脚本验证并发上限、调节、恢复、重试、显式当前页优先级和同一节点不重复启动。已启动图片在所属组件卸载后的迟到事件没有单独隔离验证。真实NAS吞吐、慢网络和多用户容量也未测试。
