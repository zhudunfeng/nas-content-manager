# 漫画阅读分组与页码实现记录

## 实际变更

- `web/src/components/ReaderDialog.vue`：默认300页分组；连续模式工具栏增加有中文label、说明、关联错误的“每组页数”数字输入，1..1000整数才可应用，草稿与生效值分离；设备键`reader-comic-group-size`记忆合法值，缺失/损坏或读取异常回退300，写入异常保留本次生效值并记录中文日志。
- 初始化分组、API读取恢复、显示切片、跳页与模式切换统一使用同一配置。上一/下一组基于`comicStart`移动，按钮和键盘采用相同首末边界；单双页仍以当前页码为准。
- 调整分组先断开旧观察器并保留当前全书页码；观察器代次与导航代次拒绝已经排队的旧回调和过时滚动。账号代次及原进度提交协议不变。
- `web/src/style.css`与阅读模板：以实际图片包装定位12px页码，右下角8px（小屏6px）；主题语义背景/前景保证图片上可读，pointer-events:none。双页页槽不作为定位锚点。
- 图片加载后撤销连续模式300px占位高度，横图不会在留白中显示页码；未加载页仍保留占位与浏览器懒加载。

## 已执行验证

- `python -B scripts/project_env.py -- node D:/adunsoftware/nodejs/node_modules/npm/bin/npm-cli.js --prefix web run build`：最终退出0，包含严格`vue-tsc --noEmit`及Vite生产构建，209模块。
- 最终前端主CSS为`index-BcR4HYA9.css`，阅读组件为`ReaderDialog-BiYLP-iT.js`；如独立审查后再次修订，应以根任务最终资产身份为准。
- `git diff --check -- web/src/components/ReaderDialog.vue web/src/style.css`退出0，仅正常LF→CRLF提示。
- 搜索已无漫画12页分组常量、十二页注释或旧caption字号覆盖。
- 本地Edge独立几何probe：400×1200竖图在1440×1000视口双页模式下，wrapper与img均245×735，页码距实际图像右/下8px，未贴50%空槽。证据生成目录`.runtime/verify/comic-reader-layout-probe/`；该probe不替代完整应用验收。
- 未生成单元测试源文件。完整真实服务605页Playwright集成由根任务`scripts/verify_comic_reader.py`负责，本记录不预先声称通过。

## 待确认边界

- 显式跳到组末横图时，图片短于可用视口，`scrollIntoView`受内容末端限制；原观察器顶部窄带可能仍选前页。根任务605页样本的index604为横图，需以真实浏览器验证当前页和保存进度，不能只检查挂载区间。
- 设备偏好保存仅影响当前浏览器设备，不进行跨设备同步。图片无服务端尺寸元数据，长期消除所有懒加载布局漂移仍需后续设计。
- 本实现未部署、提交或操作用户实例。

## 300页分组真实请求扇出修复（2026-12-08）

### 触发证据与范围

- 根任务真实605页浏览器检查发现：仅依赖浏览器`loading=lazy`时，多次跳页/切组/切模式可同时触发大量原生图片读取，超过后端4个阅读槽位并产生503。原生懒加载本身不是应用并发预算。
- 本轮保持后端预算、原同源鉴权URL、账号边界及现有滚动锚点逻辑；不引入fetch/Blob、`new Image`副本或新依赖。CSS由独立审查修复横屏可用高度，本轮未覆盖。

### 实际交付

- 新增`web/src/comic-image-queue.ts`：全模块只允许1张原生图片活跃；微任务合并挂载请求，显式当前页优先于仅接近视口的队列条目。每个当前节点最多排队一次，待处理项受单组最多1000页限制。
- 新增`web/src/components/ComicPageImage.vue`：以`.reader-body`为根、上下600px预读范围进行近屏门控；获得队列许可后才给实际DOM图片赋原地址，并强制`loading=eager`，避免原生lazy占着队列槽却尚未发请求。完成后恢复相应原生loading提示属性。
- 排队节点卸载立即取消；已活跃节点卸载只屏蔽业务回调，保留原生图片引用、src及load/error监听，直到真实完成后再清src和释放槽位。不能因Vue卸载就假定后端已释放资源。
- 占位类由当前DOM节点的真实load状态控制。旧URL曾加载过不能让新节点在尚无图片时高度归零。目录重试返回新`ComicPage`对象时更换原生图片节点，旧活跃请求独立完成，新节点重新近屏排队；错误可通过既有重试入口恢复。
- `ReaderDialog.vue`只整合组件、load/error回调，并移除已不需要的URL已加载Set；页码span/wrapper类与实际图片边界结构保持，父阅读器图片完成后仍调用原视口对齐方法。
- 新增方法/字段/预读参数均有中文注释与明确类型；错误只输出不含漫画标题的中文提示，不逐张记录成功日志。

### 已执行验证

- `python -B scripts/project_env.py -- node D:/adunsoftware/nodejs/node_modules/npm/bin/npm-cli.js --prefix web run build`退出0，严格`vue-tsc --noEmit`及Vite生产构建通过，212模块。
- 本轮构建身份：`ReaderDialog-D-Yd39ip.js`、`index-COYzeo3d.js`、`index-CSQjpXO5.css`（CSS包含独立审查的横屏规则）。根任务已基于此构建开始完整真实605页验收。
- 通过项目环境将一次性Node probe经stdin运行，无测试源文件落盘。probe验证当前页优先、仅1槽、未开始取消、活跃取消后未真实结束前不启动下张、取消节点迟到回调屏蔽、load/error仅结算1次，以及完成后loading属性恢复；退出0。
- `git diff --check -- web/src/components/ReaderDialog.vue web/src/components/ComicPageImage.vue web/src/comic-image-queue.ts`退出0。
- 独立审查首轮未发现阻断生命周期问题。真实HTTP失败计数、页码几何、进度、错误重试与横屏证据由根任务最终验收记录给出，本记录不提前声称通过。

### 明确边界

- 节点第一次接近视口后进入队列；后来离屏但尚未开始的已挂载节点仍可能继续读取，队列总量有界且显式目标始终优先。根任务决定本轮不扩展为离屏排队回收或虚拟滚动。
- 活跃请求必须等原生load/error才能让下一张读取，网络停滞时遵循浏览器自身请求结束时机，不使用可能提前释放后端资源的伪超时。
- 这次无文件probe验证调度生命周期，不能替代真实服务端4槽与浏览器端点验收；最终证据以根任务对应构建身份为准。
