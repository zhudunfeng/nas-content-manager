# 本地验收：JMComic 封面与跳页

## 产物与范围

- Windows 本机回环隔离运行真实主服务与 worker：`.runtime/verify/jmcomic-preview-cover-final/nas.exe`、`nas-collection-worker.exe`。浏览器运行实际 Vite 构建产物（前端集合 SHA-256 `235d8a7018e3dc3410346aecb5a5af4e4d7bcf4a8a815af1680320e589738c8e`，见多选回归产物清单）。
- API／浏览器端到端用本地协议样例；真实锁定的 JMComic 2.7.12、Pillow 与 curl-cffi 独立使用回环样例验证。未访问真实 JMComic 站点或 NAS；未使用实体手机。未发布、提交或归档。

| 检查 | 结果与来源 |
| --- | --- |
| `verify_jmcomic.py` 核心集成 | **124 项通过**。预览零封面读取；管理员、同源和 worker 授权；非漫画/过期/停用和在途修订；拒绝非法图片；原任务提交、发布、扫描入库与阅读。`.runtime/verify/jmcomic-preview-cover-api-final/result.json`。 |
| `verify_jmcomic_browser.py --case cover-jump` | **36 项通过**，375／768／1024／1440px，含深浅主题、键盘 Enter 和按钮；覆盖第 1 页直接到第 3 页、筛选/勾选/焦点保留、无效/失败/旧 worker 空页、按需封面、失败重试、单批只展开一张、更换编号取消、下载未被自动提交。`.runtime/verify/jmcomic-preview-cover-web-final/browser-cover-jump-111838/result.json` 及同目录截图。 |
| 浏览器 core / advanced | **47 / 50 项通过**。实际选章、批量、幂等提交、进度和图片阅读；三个场景均无未处理页面异常。`.runtime/verify/jmcomic-preview-cover-web-final/browser-core-111921/result.json`、`browser-advanced-111959/result.json`。 |
| `verify_jmcomic_search_batch.py` | **58 项通过**。真实跨页勾选、切换来源与旧响应隔离、多本独立提交、路径和漫画阅读。`.runtime/verify/jmcomic-preview-cover-search-batch-final/result.json`。 |
| `verify_jmcomic_bridge.py` | **25 组回归通过**，报告另列 6 项封面断言。真实 curl 建立经认证的 HTTPS CONNECT；在同一不向外转发的回环代理，用 HTTP 样例送图片。回调在 2 MiB 边界阻断分块超限，拒绝重定向和坏图、像素预算生效；生成 640×320 / 3829 字节 JPEG，无 EXIF、无文件写入。Windows 隔离子进程 probe 通过，桥接引导 12798 字符。`.runtime/verify/jmcomic-real-bridge-cb9911209b12472291b6e70b92291be5/report.json`。 |
| 构建与静态检查 | 两个 Go 二进制构建、`go vet ./...`、`go test ./...`（各 Go 包无单元测试文件）、Vue 类型检查及 Vite 生产构建、Trellis 上下文验证、`git diff --check` 通过。未新增持久单测类。 |

## 验收排查

首轮新浏览器场景未展开高级筛选，浏览器正确拒绝操作不可见的下拉框。脚本改为先像真实用户一样打开高级筛选，复跑全部通过；不把首轮记录作为功能证据。未执行真实公网图床或目标网络环境的实体设备验收。
