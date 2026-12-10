# Research: 漫画连续阅读分组与页码锚点

- Query: 默认 300 页一组、前端可设置、每页右下角页码的最小可靠实现及真实浏览器验证复用。
- Scope: internal
- Date: 2026-12-08

## Findings

### Files found / related specs

- `web/src/components/ReaderDialog.vue` — 漫画/TXT/EPUB共用会话，包含分组切片、跳页、观察进度和工具栏。
- `web/src/style.css:416` — 阅读工具栏与图片页、双页和连续模式样式；手机规则在 604 行附近。
- `web/src/types.ts:147` — ComicPage含索引、名称、URL，无图像固有尺寸元数据。
- `.trellis/spec/frontend/app-contract.md` — 同源API、账号代次、零基漫画进度、设备外观偏好、懒加载及主题约束。
- `.trellis/spec/frontend/index.md` — 质量检查要求375/768/1024/1440宽度、明暗主题与真实阅读端点。
- `.trellis/spec/guides/code-reuse-thinking-guide.md` — 改配置先检索所有引用。
- `.trellis/workflow.md` — 研究/实现/检查证据落盘规则。

### CodeGraph evidence

使用项目环境直接执行原生Node入口成功，避免Python包装器拒绝.cmd：

`python -B scripts/project_env.py -- node D:/adunsoftware/nodejs/node_modules/@colbymchenry/codegraph/npm-shim.js query jumpPage`

返回 `web/src/components/ReaderDialog.vue:313` 的 `jumpPage(target: number): Promise<void>`。已核对实际源文件，不能只依据可能陈旧索引判断实现。

### Configuration and grouping

- `ReaderDialog.vue:35-37,405-410` 的字号、行距、纸色沿用设备localStorage；每组页数应使用单独设备偏好key，不含账号业务状态，不需要API改动。
- 硬编码12分散在 `:65` 初始comicStart、`:70` 切片、`:215` 加载恢复、`:314` 跳页对齐、`:354` 翻页步进、`:446` 模式说明、`:459` 下一组禁用条件。应统一由已验证的分组大小驱动。
- 最小配置入口是在连续模式工具栏增加有可见中文label的数字输入，默认300，合法整数1..1000。上限保留DOM有界性。输入草稿与已应用值分离，非法/空/小数/超界仅给明确提示，不能改变已应用分组或持久化损坏值；读取localStorage需验证并兜底300。
- 当前 `turnPage` 用滚动中的pageIndex加12，处于组内中间会跳到下一组中间；当前页接近末页时下一组甚至可能过早禁用。新连续分组导航必须基于comicStart，目标为相邻组起点，按钮边界用comicStart与总页数；普通单双页继续基于pageIndex。
- 修改配置需保留当前全书pageIndex，重新计算包含此页的comicStart，再重绑观察器并滚到当前页；所有页码与保存进度继续零基，页码展示加一。

### Observer and restoration risks

- `observeProgress():297-309` 先disconnect旧观察器，仅取回调中最上方相交项；root为readerBody，观察 `[data-index]`。
- `jumpPage():312-322` 当前先改状态，等nextTick后才重绑观察器。改变组/模式/大小时，旧观察器可能在新DOM完成前异步更新pageIndex；应在重排之前断开旧观察器，并在nextTick后确认阅读器仍有效再滚动/绑定。
- 模式切换原本仅watch(comicMode)。分组大小改变也要走同一保持当前页的入口，避免改一处slice却仍按旧分组恢复。
- 加载漫画只设置comicStart，没有主动连续页滚动；如连续模式不持久化，重开默认为single，可在切到continuous时经jumpPage恢复。不要仅凭当前组被挂载宣称恢复到组内目标视口正确。
- 图片无固有尺寸元数据，连续图当前min-height300px，lazy图加载可能引起视口变化。真实浏览器跳至非组首目标需等待实际图加载后验证当前页与保存进度，不应只断言DOM挂载区间。

### Page-number layout

- `style.css:424-433` 的figure为flex列，caption当前在下方居中；double figure占50%，实际图片可能因max-height约束比槽窄。
- 把caption绝对定位到原figure右下角会在双页贴到50%空白槽边缘，不符合“对应页”。需要以实际图片显示尺寸为锚点的position:relative包装，数字绝对定位right/bottom且pointer-events:none；figure保留外部页槽与data-index进度定位。
- 可采用figure内图片包装+span页码，图片alt已含“第N页”，避免span再用侵入式aria-live。若继续figcaption，应保持其合法直接figure语义，不能为简化样式随意放到div里。
- 连续包装宽度填满现有min(900px,100%)页面；单/双页包装随图片尺寸收缩，不能强制width100%使锚点漂到空白处。验证图片rect与页码rect相对偏移，尤其横图、竖图、rtl双页和375px。
- 页码需可读字号、语义主题token的背景/前景、少量内边距；手机现有9px caption规则需同步调整，避免覆盖新字号。

### Two feasible approaches

1. **推荐：现有组件内增量调整** — 工具栏数字输入/草稿校验，设备localStorage偏好，统一分组计算，图片尺寸包装页码。影响面限ReaderDialog.vue/style.css及规范/证据；无需依赖/API改动。
2. **独立阅读设置组件/虚拟列表** — 可为后续更多漫画偏好与长卷虚拟化扩展，但本次仅两个明确功能，新增跨组件状态与滚动恢复负担，当前不采用。

### Real service / browser verification reuse

- `scripts/verify.py:40` 的 `make_png(path, seed, width=600,height=800)` 生成隔离图片；可少量生成后复制为301/601/605页样本，避免依赖JMComic真实站点。`:227-246` 示范正式setup、创建漫画library、POST scan、等待jobs及items列表读取。ComicPage通过真实`/api/items/{id}/comic`取得。
- `scripts/verify_account.py:38-114` 的 `AccountHarness` 复用OwnedProcess、随机静态探针、干净环境和停止树，可用于独立漫画读取验证。构造root后将web/dist复制进root/web（保留随机探针），media内放漫画，start后用其Client正式setup/library/scan，再启动浏览器登录。不需要下载worker或FakeQB。
- `scripts/verify_account_browser.py:27` 的frontend_identity与`:512+`入口展示前端副本指纹、Edge路径、`new_run_root`、sync_playwright、try/finally与清理证据模式。
- `scripts/verify_jmcomic_browser.py:107-116` 展示正式阅读入口、等待图片naturalWidth、翻页、Escape；其现有流程仅2页漫画，不能覆盖本任务300页边界。
- 已有全JMComic协议`verify_jmcomic.py --serve`可以生成隔离browser.json，但本任务纯阅读UI，运行完整下载链路更慢且不增加分组覆盖，推荐AccountHarness+605页图片目录。
- 浏览器应从已应用配置与figure的data-index检查0..299、300..599、600..604；组内滚动后下一组仍到300/600，前后边界一致；自定义大小、无效输入、损坏存储、关闭/重开/刷新恢复、单双页/rtl、键盘输入不触发翻页、空/错接口、图片错误、四宽度与双主题分别记录。进度应从真实API读回，不能仅把footer文本当保存证据。

## External references

无外部资料或新库；沿用已安装Vue/原生DOM/Playwright现有用法。

## Caveats / Not Found

- 本研究未运行浏览器或修改业务代码；以上是源代码约束与待验证点，不是验收通过记录。
- 1..1000是本任务收敛选择，用于保持挂载数量有界，并非既有服务端参数。
- 图片没有尺寸元数据，长期彻底消除lazy布局漂移需另行设计；本次应至少证明受测跳页/保存与页码几何正确。
- 现有图谱query能定位目标，但不能证明其他已索引文件与当前HEAD完全一致。
