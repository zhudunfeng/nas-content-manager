# Reader groups review — 2026-12-08

## Findings (fixed)

- File: `web/src/components/ReaderDialog.vue`
  - Issue: 仅漫画分组偏好捕获 localStorage 读取异常，随后字号、行距和纸色初始化仍直接读取存储；浏览器整体禁用存储时，阅读器初始化会失败。
  - Fix: 共用带异常兜底的 `readReaderPreference`，已有外观偏好的写入也捕获异常；当次阅读与主题继续生效，中文日志说明偏好未保存。
- File: `web/src/components/ReaderDialog.vue`
  - Issue: 真实 605 页漫画在显式跳至零基 299 页后，页脚从预期 `300 / 605 页` 回退为 `298 / 605 页`。旧代次防护无法阻止新观察器将懒加载重排或组尾裁切后的临近页当成显式目标。
  - Fix: 本次漫画导航保留显式目标，图片到达后在 `nextTick` 和单帧合并中重新对齐；真实滚轮、触摸、滚动条及纵向滚动键操作解除目标。程序产生的 scroll 事件不解除定位。可见进度按当前完整 DOM 几何计算，到达组尾时明确记录最后短页。切换模式/分组、重读、关闭和账号切换清理旧帧与导航状态。
- File: `web/src/components/ReaderDialog.vue`
  - Issue: 真实浏览器套件在修改为 250 页处失败，输入已显示 250，生效分组仍是 300。Vue 对原生 `type="number"` 的 `v-model` 自动转换成 number，运行期违反 `ref<string>` 和 `parseComicGroupSize(string | null)` 的契约；调用 `.trim()` 抛异常。此前直接方法校验没有覆盖真实 DOM 输入事件，未发现这个边界。
  - Fix: 数字输入改用 `:value` 与 `@input`，`updateComicGroupSizeDraft(Event)` 明确读取 `HTMLInputElement.value` 字符串，避免隐式转换；补充当前 Vue 模板和方法在真实 Edge 中的原生数字输入检查。
- File: `web/src/style.css`
  - Issue: 真实套件的 844×390 横屏场景中，错误提示加上两行工具栏挤空了阅读区。仅按宽度适配不能覆盖低高度窗口。
  - Fix: 增加仅漫画适用的 `max-height: 500px` 规则，工具栏单行内部横向滚动，保留原生 44px 控件；压缩标题、错误提示和页脚空白，信息区域限制高度。
- Files: `web/src/comic-image-queue.ts`, `web/src/components/ComicPageImage.vue`, `web/src/components/ReaderDialog.vue`
  - Issue: 300 个带 src 的原生 lazy 图片没有业务并发上限，真实 HTTP 诊断记录 2406 次 503（`.runtime/verify/comic-reader-http/result.json`）；服务端 `readerSlots` 为 4，`acquireReader` 满额立即拒绝。
  - Fix: 实现代理新增实际图片组件与共享单活动请求队列。600px 近屏观察器和显式当前页决定入队，当前页优先；获许可后才给原生 DOM img 设置 src 并强制 eager。无 fetch/Blob 或预取副本，无第二次取图。未开始条目在卸载时删除，活跃请求保留节点和原生监听直到真实 load/error，再清理 src；取消后屏蔽业务回调。目录重试替换真实节点，以新代次防止旧请求影响当前页。审查已逐项核对代码路径；服务端四槽预算、鉴权和 no-store 不变。

## Findings (not fixed)

- 无已知阻断功能缺陷。可接受的剩余性能边界：页面第一次进入近屏范围即入队，其后离屏不会移除未开始条目；单组最多 1000 条，显式当前页优先，切组/卸载会移除旧未开始条目。因此快速浏览同组时可能继续读取曾接近视口的少量页，但不会扩大并发。单活动请求选择可靠性优先，较高延迟 NAS 上的吞吐不作为本地夹具结论。
- 全局多用户/多标签页仍可能占用服务端四槽，前端单实例调度不能承诺全局永不 503；保留真实错误及用户显式重试。本次隔离真实服务验收全程 503 为 0；不外推为目标 NAS 高延迟或多用户吞吐结论。

## Verification

- Lint: 项目 `web/package.json` 未定义 lint 脚本；`git diff --check -- web/src/components/ReaderDialog.vue web/src/style.css` 通过。不能将格式检查声称为独立 lint 工具验证。
- TypeCheck: 通过。生产构建先执行 `vue-tsc --noEmit`。
- Build: 通过，有限图片调度整合后严格检查退出码 0，Vite 转换 212 个模块（实现代理报告，根任务完整浏览器使用该副本）。
  - Command: `python -B scripts/project_env.py -- node D:/adunsoftware/nodejs/node_modules/npm/bin/npm-cli.js --prefix web run build`
  - 有限图片调度后 Reader asset: `web/dist/assets/ReaderDialog-D-Yd39ip.js`
  - Entry asset: `web/dist/assets/index-COYzeo3d.js`
  - CSS asset: `web/dist/assets/index-CSQjpXO5.css`
  - 完整资产身份以 `.runtime/verify/comic-reader-retry-final/result.json` 为准，前端集合 SHA256 为 `610c1cb6ca9441751083897d8ddb66386ff14176cb67774ceeab9393dfe5ac20`。
- Directed checks: 18 项分组整数解析/缺失或损坏偏好/全局存储读取异常检查通过；追加 14 项当前源码方法检查通过，覆盖视口页码、同页不重复提交、显式目标保留、程序 scroll 不解锁、可信真实滚动解锁、横向滚轮/缩放排除、每帧合并、短尾页、加载期保护、过期导航和退出清理。
- 检查直接通过 TypeScript AST 提取当前方法并在 Node VM 执行；未生成临时单元测试类或测试源文件。
- Real number-input checks: 使用本机 Edge、已安装 Vue 生产运行时、当前输入模板及当前解析/草稿/应用方法，共 8 项通过。250/1/1000 正确应用并保留跳页目标，草稿类型始终为 string；空/0/-1/1.5/1001 显示关联错误且保留已应用的 1000；没有 pageerror。该检查是单独 DOM/Vue 夹具，不冒充真实服务集成验收；浏览器已关闭，未生成临时测试源文件。
- Landscape CSS check: 使用当前完整 CSS、原生 dialog 与错误态阅读器结构，在真实 Edge 测得 844×390 阅读区 108px、667×375 为 127px、375×390 为 142px；四个工具栏输入/选择控件均 44px，无 shell 横向溢出。为独立布局夹具，不能代替真实服务复验；未生成测试源文件。
- Queue lifecycle probe: 实现代理的无文件 Node probe 已通过当前页优先、单活动槽、未开始取消、活跃取消必须等真实完成、旧业务回调屏蔽、load/error 只结算一次及 loading 属性恢复；详见 `implementation.md` 的“300页分组真实请求扇出修复”。审查另已核对全部实际路径；未重复运行同一 probe。
- Browser: **通过**。根任务运行的隔离真实服务 + 605 页扫描漫画套件退出 0，`.runtime/verify/comic-reader-retry-final/result.json` 记录 80 项通过、`passed=true`、`cleanupFailed=false`、`unhandledErrors=0`、`realApplication=true`、`networkFixture=false`。涵盖默认完整分组、末组、真实滚动解锁和短尾页、250/非法/1/1000、输入键盘、保存恢复、存储异常、四宽度×双主题×三模式/RTL、图片页码几何和横屏错误态。
  - 正常读取阶段图片 HTTP 无错误，全程 503 为 0。仅主动删除自有 `0605.png` 产生一次预期 422；恢复文件后在实际界面点击重试，图片成功读取且仍保留第 605 页。
  - 保存了八张四宽度/双主题截图及 `reader-landscape-error.png`，路径均位于 `.runtime/verify/comic-reader-retry-final/`。
  - 服务二进制 SHA256 为 `b6cfd45b203dc7adb045c07aad19fa64fc9e2c0bbb5677b81314400d56f0918d`；最终验证脚本 SHA256 为 `0767cfb8f7c3ee0a6aa22ddb36d8d47c81d1ec07d3cfed08fab42f02669bf23d`，同目录保留实际脚本副本。
  - `.runtime/verify/comic-reader-final` 保留了数字输入缺陷修复前的真实失败证据，不能当作当前构建验收通过。
  - `.runtime/verify/comic-reader-final-v2` 实际通过 67 项，包括四宽度×双主题×三模式、250/非法/1/1000、进度保存恢复；止于横屏低高度错误态，尚不是整套通过。
  - `.runtime/verify/comic-reader-bounded-final` 的 79 项通过属于此前运行，不与最终 80 项重复累计；本报告最终浏览器结论仅依据 retry-final。

## Spec sync recommendation

- 在 `frontend/app-contract.md` 保留显式目标优先于懒加载布局和组尾裁切、仅真实滚动意图解除、图片到达后重对齐、组尾短页可记录的契约。根任务负责规范与最终验证文档同步。
- 已有 localStorage 不可用时不能阻断阅读的契约必须覆盖同一阅读器的全部偏好初始化，不能只捕获新配置键。
- 原生 `type="number"` 的 Vue `v-model` 会自动转为数字，字符串草稿应显式读取 input.value；静态 ref 泛型不能证明运行期 DOM 值类型，必须覆盖真实输入事件。
- 分组 DOM 数量与图片请求并发是两个独立预算；原生 loading=lazy 不保证服务端可接受的并发数。低高度布局必须覆盖真实错误提示存在的情况。

## Scope and evidence

- Requirements: `../prd.md`
- Research: `reader-groups.md`
- Integration verifier: `scripts/verify_comic_reader.py`
- 实际服务验证使用项目内隔离实例，未操作用户内容库或外部漫画服务；未提交、归档任务或改变服务端协议。
