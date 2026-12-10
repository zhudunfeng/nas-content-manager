# Research: JMComic 搜索结果多选下载入库

- Query: 搜索结果多选如何复用现有全本批量预览、稳定任务提交与真实入库验证？
- Scope: internal；仓库源码、现有契约与集成夹具，不访问公网、真实用户实例或私有连接记录。
- Date: 2026-12-09

## Findings

### 结论与最小方案

当前已经存在完整的“批量编号”下载入库流程，缺少的是搜索结果到该流程的多选入口。建议在现有搜索结果行添加独立 checkbox，提供已选数量、清空和“预览已选漫画”操作，把有界、去重的 albumId 集合交给既有 `BatchRow`、`previewBatch` 和 `submitBatch`。先读取元数据并让用户核对标题与目标，再用原有按钮逐本确认下载。无需新后端批量 API、数据库迁移或插件协议。

当前 `collectionBatchLimit` 为10（`web/src/collection.ts:7`）。这也是现有前端规范、API文档的明确上限，不能只为多选另增一个不一致的限制。

### 文件定位

| 文件 | 作用 |
| --- | --- |
| `web/src/components/CollectionJMComicDialog.vue` | 搜索/单部选章/手工批量编号，已经实现独立预览、冻结提交体、逐项结果和原任务读取。 |
| `web/src/components/CollectionTargetFields.vue` | 统一漫画库选择与持久目标建议；读建议期间通知外层禁止新提交，手选后拒绝迟到建议。 |
| `web/src/components/CollectionCenter.vue` | 单原生弹窗生命周期；created事件仅刷新列表，open-task才关闭搜索并打开详情。 |
| `web/src/collection.ts` | 共享批量上限10和中文任务状态。 |
| `web/src/types.ts` | `CollectionJMComicItem/Page/Preview` 和公共任务DTO。 |
| `web/src/api.ts`、`web/src/session.ts` | 同源鉴权、公开用户绑定、会话代次拒绝旧响应、固定UUID生成。 |
| `internal/app/collection_preview.go` | 预览存储、来源修订/有效期检查和持久任务创建幂等。 |
| `internal/app/collection_store.go` | fingerprint真实冲突与原任务ID返回。 |
| `internal/collectionworker/tools.go` | worker预览5分钟有效期和有限内存缓存。 |
| `scripts/verify_jmcomic.py` | 真实app/worker及确定性Go上游协议替身，支持隔离serve。 |
| `scripts/verify_jmcomic_browser.py` | 原搜索/翻页/预览/实际入库阅读、四宽度双主题及迟到响应检查。 |
| `scripts/verify_jmcomic_advanced.py`、`scripts/verify_jmcomic_advanced_browser.py` | 选章/超预算/部分失败/原UUID重试等现成回归。 |

### 现有前端数据与控制流

- 搜索结果是 `{albumId,title,tags}`，`CollectionJMComicItem`定义于`web/src/types.ts:395`；当前页DTO位于`:426`。结果无可直接下载的任务身份，必须服务端预览。
- `CollectionJMComicDialog.vue:39` 的 `mode` 当前为 `single|batch`；搜索在单部面板，手工编号在批量面板。`:43` 的 `result`只保存当前页，不能借多选无限积累结果。
- `stopSearch():80`中止旧请求；`clearSearch():86`清空结果和错误。`search():112`读取一页，使用专属AbortController及同一请求对象检查，拒绝迟到响应。查询词/排序/时间的watch在`:288`调用clearSearch。
- `selectAlbum():131`把该结果编号写入albumId后读取服务端预览，保持现有“选择并预览”动作可作为单部选章入口。
- `loadPreview():138`按已有章节顺序生成可选chapterIds。章节修改必须重新预览，不能把搜索多选或章节输入直接加入任务创建体。
- `TaskInput`位于`:18`，字段为`requestId/previewId/contentType/createLibrary/libraryId`，每本完整冻结一次。`locked:61`为任一单部或批量条目已生成提交体后即锁定来源/目标/模式。
- `BatchRow:26`独立保存`albumId/preview/state/error/input/task/existingTaskId`，已有waiting/previewing/ready/preview_failed/submitting/submitted/submit_failed/existing状态。
- `parseBatch():188`接受1–10个不同的正整数字符串，不能静默去重手工输入。搜索多选可以用ID集合天然消除重复勾选。
- `readBatchPreview():196`逐本读取完整预览，不传chapterIds；失败仅落本行，不阻断其他行。`previewBatch():208`按编号重用未失效预览并顺序读取缺失、失效或失败条目；`retryBatchPreview():224`仅重读未提交的一本。
- `canSubmitRow():230`仅允许ready/submit_failed；新任务要求预览有效、不超预算、执行能力可用，已有冻结input允许继续核对原请求。
- `submitBatch():249`顺序遍历本批，发送前创建并冻结各行UUID和整个body；成功行state=submitted、保存task并emit created；失败保留原input。服务端明确existingTaskId冲突只读取原任务，不把新请求当已受理。
- `readBatchOriginal():234`与`retryBatchOriginal():243`保留原任务ID；读取失败也不生成新下载。`:282`的batchStateLabel已区分超预算、过期、受理、未确认和已有任务。
- 模板搜索结果`:323–331`当前仅标题/编号/标签和“选择并预览”，无checkbox。批量结果`:358–374`和确认按钮`:382`可复用；适合把选中结果转入相同批次视图。
- `sourceId`同步watch在`:291`清空搜索、单部预览和批次；卸载`:292`中止全部请求和有效期计时器。`mode`切换只停止旧搜索，保留各面板已读结果。
- `CollectionCenter.vue:354`的`@created="restart(true)"`只刷新列表；`@open-task="taskCreated"`才触发`:283`卸载原弹窗、nextTick后打开详情，因此首个成功行不会截断批量提交。必须保留此事件差别。

### 后端 API、缓存与去重

1. 搜索使用 `POST /api/collection/sources/{id}/jmcomic/search`，仅返回当前页规范ID及纯文本。搜索结果不是可提交的缓存令牌，没有需保存的searchResultId。
2. 每个所选ID使用 `POST /api/collection/previews` body `{sourceId,albumId}`，省略chapterIds表示全本。搜索标题仅用于展示；权威标题来自实际预览，下载入库最终沿用持久任务title。
3. `POST /api/collection/tasks`仍是单本请求。不存在专用 `/batch` 路由，也无须添加。UI“批量”是最多10个独立、顺序、持久任务，而非原子事务。
4. `internal/app/collection_preview.go:208`创建默认15分钟预览；JMComic worker响应覆盖为实际worker到期（`:310`）。`internal/collectionworker/tools.go:240`把worker元数据缓存设为5分钟。因此前端必须使用返回的expiresAt，不能写死15分钟或假设所有预览等时有效。
5. `collectionCreateTask`在`collection_preview.go:377–389`检查原requestId并比较fingerprint、目标库、建库授权，早于`:392`的来源停用/修订/过期校验。已接受同意图UUID可在过期/来源变更后返回原任务。重试必须保留原previewId/body，不能先重取预览并换UUID。
6. 同requestId不同意图409；不同UUID同资源fingerprint由`collection_store.go:299`返回409与existingTaskId。新UUID不是原任务别名。指纹为kind、private identity、profile、contentType；来源ID和目标库不使相同漫画资源变成新的下载授权。
7. 新任务仍会验证来源启用及revision、有效期、漫画类型、页数预算和目标路径。未知HTTP/网络结果不能从“请求失败”推断“服务器未创建”。

### 可复用的三种交互模式

**A. 当前页勾选 → 现有批次预览（最小变更）**

- 每行checkbox独立于“选择并预览”；已选数量、清空、最多10本，点击“预览已选”转成原批量编号并调用现有预览。
- 翻页/重新搜索清空选择并明确说明“仅当前页”，实现边界最少；不足是用户不能跨页选漫画。

**B. 有界跨页选择 → 现有批次预览（可用性更好）**

- 另存最多10条选中ID及展示标题；当前结果仍只保留一页。翻页保持篮子，回到原页正确还原勾选；可见列表之外的已选项必须在摘要中可核对/移除。
- 查询词/筛选/来源变化清空篮子，重复搜索是否清空需明确；不得复用clearSearch同时无条件清掉翻页保留的选择。可把“结果失效”与“选择失效”拆成方法，或明确传参。
- 复用原批次预览及全部提交边界；这是有界购物篮，不是无限积累查询结果。

**C. 搜索面板内共享批次结果（变动较多）**

- 在搜索模式直接展示共用批次状态和确认按钮，无需切换到编号面板。
- 一致性更直接，但需抽出共享结果模板/组件，并明确单部预览与多部批次哪个目标正在确认；避免两套状态和主按钮同时出现。

本任务目标不要求新增服务端批量API或全本选章混合编辑。A/B均可在不改后端的情况下交付；选型在PRD写明分页选择语义即可。

### 最小可靠状态边界

- 新勾选/全选/清空/模式转换必须检查busy、locked、searching及来源能力；满10时仅禁用新增，仍允许取消已选。不要静默截断“全选当前页”的超过上限项。
- 异步读取前冻结待预览ID列表。目标或选择变化前废弃未提交旧rows；已有input后禁止改选择或来源，不能通过切换模式、清空查询/选择、watch副作用丢弃未知请求。
- 按服务端预览展示标题和真实全本页数；预览失败和超预算行有自己的恢复入口，其余有效漫画可继续确认。多选不意味着全部提交成功。
- 当前来源watch只观察sourceId；props.sources可能刷新成同ID的停用/删除/新revision。新入口宜检查当前选中来源仍在enabled sources且绑定revision；至少清理未提交选择并禁用新提交。已冻结input应保留，交由原请求核对，不因props更新清空。
- 现有target组件（`CollectionTargetFields.vue:42–74`）负责目标建议代次/取消和loading回传，不另做批量目标偏好。建独立库时每本各建一库；指定已有库时共用一个目标，服务端逐本复核兼容路径。
- 会话边界由`api.ts:20–48`捕获sessionGeneration并在成功、JSON解码及异常路径assert，附带X-Qiku-User-ID；App只给管理员挂载CollectionCenter（`App.vue:644`）。账号切换卸载弹窗，onBeforeUnmount取消批次后续提交。无需localStorage保存选择/UUID或业务内容。
- 保持同一个DialogShell；查看任务沿用现有open-task/nextTick，避免嵌套modal。checkbox用中文关联label、44px可点击区域、可见键盘焦点；状态数量可用role=status，长期保持语义主题和26px桌面/18px手机内边距。

### 验证复用

- `scripts/verify_jmcomic.py:115–136`固定搜索fixture默认第一页1001/1002，第二页1003；advanced为1010/1011；query=empty/error/slow分别空、失败、3秒迟到。可立即用于真实应用多选两个正常结果并实际入库读取。
- 相同fixture的album=1999预览失败，1011全本102页超预算，1010有真实慢速进度，1001多章各2页；这组足够验证独立预览失败、只读超预算和原选章回归。若上限测试需要11个搜索结果，可扩展固定协议fixture的一个专用query，不必路由伪造整个下载链路。
- `JMComicHarness.initialize():228`真实启动worker/app、创建隔离管理员和JMComic来源。`:267`的create生成原body；`:282`的verify_reader核验task importState、itemIds、准确title、连续索引、真实JPEG字节及未认证401。
- `serve_jmcomic():486`写browser.json，`main():496`支持`--binary/--worker-binary/--root/--serve`；创建隔离根stop文件后生命周期自行清理。所有命令必须经项目环境包装，浏览器继承同一环境。
- 原浏览器`BrowserCheck`已有open_search/search/layout/flow/controlled_edges；四宽度375/768/1024/1440与明暗主题、modal padding、Escape焦点恢复均有先例，可复用而非仅做静态DOM截图。
- 高级浏览器`batch_edges():152`已有超过10、重复编号、1001/1999/1002/1011逐项预览、路由中断第二条提交、保留UUID/body及过期后重试的呈现测试。该受控异常不能当真实服务器未知结果证据；下载入库部分需真实app/worker读取。
- 建议新验证：空选禁用、两条checkbox和键盘Space、取消/清空、上限、重复ID、分页/换词/筛选/来源状态按所选方案、选择转批次时身份一致、未预览不能下载、两个任务真实导入后name准确并可读取、已受理不重发、部分失败/未知body稳定、旧搜索响应不可恢复旧选择；四宽度双主题检查实际截图和控制尺寸。
- 本研究没有执行产品测试或构建，不把既有脚本内容当作本任务验收通过。

## External references (docs, versions)

- 无新增第三方库、协议或外部文档需求。采用仓库已固定Vue3/TypeScript及`jmcomic==2.7.12`契约；无需联网研究或实时上游访问。
- Codegraph实际查询使用`python -B scripts/project_env.py -- node D:/adunsoftware/nodejs/node_modules/@colbymchenry/codegraph/npm-shim.js query jmcomic --limit 50`以及createTask符号查询，随后读取定位源码。直接codegraph包装器因Windows.cmd策略被项目环境器拒绝；原生Node入口可用。

## Related specs

- `.trellis/spec/frontend/app-contract.md`：JMComic advanced flow、全局会话、单原生modal、批次冻结和浏览器矩阵。
- `.trellis/spec/backend/jmcomic-contract.md`：规范ID、不可变预览/章节、全本预算、准确漫画标题和真实回归边界。
- `.trellis/spec/backend/collection-contract.md`：稳定UUID、真实指纹冲突、任务/导入阶段分离。
- `docs/api.md:281–293`：搜索/预览/独立任务和最多10本全本批量的公开契约。
- `docs/jmcomic.md:11`：现有批量编号用户说明；新增搜索多选后应同步。

## Caveats / Not Found

- 研究启动时`.trellis/.current-task`仍指向旧review任务`12-09-uav-import-title`；输出目录遵循父代理明确指定的新任务路径，已通知父代理更新指针。
- 不存在搜索结果多选状态或专用batch后端接口；当前“批量”仅手工编号入口，基础引擎已具备。
- 未访问私有连接、真实漫画站点、用户服务或NAS，不提供任何实际下载/部署验收结论。
- Windows PowerShell对作为位置参数的`Collection*`、`verify_jmcomic*.py`不自动展开；检索使用`rg --files`先定位，或`rg -g`与目录，避免把shell通配问题记成源码缺失。
