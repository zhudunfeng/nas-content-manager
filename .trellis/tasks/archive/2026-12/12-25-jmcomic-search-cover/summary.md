# JMComic 搜索结果独立查看封面

## 实际交付

- 搜索结果行可直接展开封面，失败时在原行重试。搜索、翻页、跨页选择与下载确认仍由现有流程处理。
- 来源级封面接口按启用来源和漫画编号读取一张 JPEG，复用工作端已有封面、代理与图片校验。返回前复核来源修订。

## 可复用决策与约束

- 搜索响应保留文字和编号。点击时才占用现有执行端查询槽，开始新查询前取消旧的结果封面请求。
- 封面面板身份包含结果行位置，让同页重复编号也只展开用户操作的一行。服务端取图身份仍使用漫画编号。
- 浏览器请求来自同站不同源时可能省略 `Origin`。来源封面入口同时检查 Fetch Metadata，拒绝显式 `same-site`，并维持对省略浏览器元数据的已认证 CLI 兼容。
- 搜索和封面仍受执行端配置的共享并发上限约束。验证覆盖请求隔离与取消，实际站点延迟取决于上游网络。

## 本地验证

| 检查 | 证据 |
| --- | --- |
| `verify_jmcomic_browser.py --case cover-jump` 通过 46 项。覆盖四种视口、深浅主题、零预取、单张直接加载、失败重试、重复编号、取消、翻页及原预览封面。 | `.runtime/verify/jmcomic-search-cover-final-web/browser-cover-jump-161027/result.json` |
| 隔离封面接口通过 27 项。覆盖授权、来源切换、单图、零预览/任务、慢封面期间的搜索、历史预览入口。 | `.runtime/verify/jmcomic-search-cover-api-final/result.json` |
| `verify_baseline.py --cases core` 通过 56 项。覆盖五类媒体、会话、扫描和数据库快照。 | `.runtime/verify/baseline-20261225T080943699697Z-419f19/run-manifest.json` |
| 原 JMComic core 脚本在 Windows 对带正文的未认证执行端请求遇到连接重置。临时包装器将单个探针改为空正文，保留 401 断言，调整后的检查通过 124 项。 | `.runtime/verify/jmcomic-search-cover-core-bodyless/result.json` |
| `npm --prefix web run build`、`go vet ./...`、`go test ./...`、主服务与工作端构建及 Trellis 上下文校验通过。 | 浏览器与基线报告绑定了本地真实应用；专项上游使用固定协议样例。 |

## 状态与来源

本地实现和验证已完成，任务保留在 review。真实 JMComic 站点的图床延迟及目标 NAS 的上线验收待实际发布时验证。

- 实现位于 `web/src/components/CollectionJMComicDialog.vue`、`web/src/components/CollectionJMComicCover.vue`、`internal/app/collection_jmcomic_cover.go`。
- 交互回归位于 `scripts/verify_jmcomic_browser.py`，固定上游样例位于 `scripts/verify_jmcomic.py`。
- 长期契约已写入 `.trellis/spec/backend/jmcomic-contract.md`、`.trellis/spec/frontend/app-contract.md`。使用说明位于 `docs/jmcomic.md`，公开接口位于 `docs/api.md`。
