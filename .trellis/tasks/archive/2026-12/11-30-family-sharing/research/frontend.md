# Research: 家庭共享前端与可复用验证设施

- Query: 如何在现有 Vue 界面加入管理员管理家庭账号、只读成员界面和跨账号个人状态隔离，并复用实际 HTTP/浏览器验收设施。
- Scope: internal；不新增依赖、不访问真实账号或业务实例。
- Date: 2026-11-30

## Findings

### 现有文件与契约

- `web/src/App.vue`：顶层登录/导航/媒体库/详情/阅读器协调器，当前默认所有登录者均为管理员。
- `web/src/types.ts:5`：`User` 目前只有 `id/username`；`Library.path` 是绝对挂载路径，成员响应应由后端屏蔽，而非仅前端隐藏。
- `web/src/api.ts:16`：同源 JSON 客户端，401 发布 `session-expired`；403 应保留为权限错误，不能一概退出账号。
- `web/src/components/AccountSecurity.vue`：可直接给每名登录用户使用的本人改密与本人会话管理，不需要复制一套成员安全页。
- `web/src/components/PasswordInput.vue`：复用默认掩码、独立显隐、清空/重新挂载重置；任何新建/重置密码表单必须遵守同一安全契约。
- `web/src/components/DialogShell.vue`：原生 dialog、焦点恢复；新管理表单若使用弹窗应保证同一时间仅一个原生模态，不嵌套。
- `web/src/style.css:303–314`：现有 settings layout/panel；`.settings-panel` 26px 桌面 padding，700px 以下 22px 19px；新账号管理可做一个 settings panel，局部 scoped 样式即可。
- `.trellis/spec/frontend/app-contract.md`：命名函数中文注释、显式参数/返回类型、DTO 字段中文注释、服务器为真源、严格类型、响应式/主题/键盘与异步废弃响应规范。

### 当前需改造的权限入口

1. `App.vue:25–29` 的固定导航含 libraries/collection/downloads/jobs。应保留内容类型/收藏/账号设置给成员，把管理导航过滤为管理员可见；哈希恢复及 `navigate()` 同样验证角色，不能仅藏按钮。
2. `App.vue:129–155`：`initializeLibrary()` 无条件启动 job polling，`refreshMetadata()` 的 `Promise.all` 无条件请求 `/jobs`。成员需要 `/libraries` 与 `/stats`，无需请求 `/jobs`；管理员独立保留原行为。
3. `App.vue:322`：`loadSettings()` 无条件 `/settings`，该响应包含数据目录与媒体根。成员 settings 只挂载 AccountSecurity（及本人的简单角色/权限说明），不加载宿主设置、引擎面板和备份。
4. `App.vue:416–418`：管理员文案、顶栏“添加媒体库”和手机管理切换需要角色分支。
5. `App.vue:427`：空库现在提示添加目录并提供管理按钮；成员无授权时应明确“尚未分配媒体库，请联系管理员”，有授权但库为空则显示等待管理员整理，不提供添加/任务入口。
6. `App.vue:431–438,448,450`：管理组件、LibraryDialog、删除确认要用管理员状态保护挂载；账号安全组件两种角色均保留。手机底栏继续五项，More 根据角色显示可达选项。

### 建议最小界面

- 新建 `FamilySharing.vue`，仅管理员挂载于设置中；复用 settings panel、按钮、错误/状态样式和 PasswordInput。
- 账号列表显示用户名、中文角色、启用状态、授权媒体库数；账号数量应有服务器端界限或分页，不一次无限读取。
- 创建表单：用户名、初始密码/确认、角色（默认只读成员）、媒体库复选框（默认空）、密码规则提示；成功后清空并恢复密码掩码。
- 编辑单个账号：角色、停用开关、明确逐库复选；管理员显示“可访问全部媒体库”，不让当前全库权限被误解释成未选复选框。
- 密码重置独立表单或独立动作：只提交新密码/确认（API 仅接收新密码），提示现有会话全部退出；不把任何密码放入 DTO、localStorage、控制台或截图。
- 沿用服务器对最后管理员的保护；前端可提示，但不能替代服务端事务检查。当前账号被降级/停用的允许策略由后端冻结，并在成功后刷新状态或退出。
- 任何变更后重新读取服务器真源；409 只提示刷新、不自动重放写入，网络结果未知同样保留“先刷新确认”的提示。

### DTO/API 协调（父代理已冻结）

- `User` 增加必须字段 `role: 'admin' | 'viewer'`，不允许前端把字段缺失默认为管理员。
- 单独 `ManagedUser` 包含 `id,username,role,disabled,libraryIds,revision`；不要复用登录 User 读取秘密字段。
- `GET /api/users -> {users: ManagedUser[]}`；`POST /api/users {username,password,role,libraryIds} -> {user: ManagedUser}`。
- `PATCH /api/users/{id} {username,role,disabled,libraryIds,revision} -> {user: ManagedUser}`；`POST /api/users/{id}/password {newPassword,revision} -> {user: ManagedUser}`。
- 编辑显式完整 `libraryIds`，空数组为无授权；角色/授权/停用/重置密码修改令目标现有会话失效，revision 防止陈旧表单覆盖；409 刷新后人工重开，不重放。
- 授权库列表只含当前存在的服务器库；成员不可接收管理用户列表、其他账号的库授权或本地目录设置。
- 成员的 `/account/password`、`/account/sessions` 等本人接口继续沿用现有生命周期协议。

### 会话切换与异步隔离风险

`App.vue:339–350` 的 `expireSession()` 只清了 items/continuing/libraries/selected/reading 和 metadataError，缺少 jobs/settings/stats、搜索/筛选/页码、管理弹窗、延时搜索与各类在途请求的完整清理。`refreshMetadata/loadSettings/startReading/toggleFavorite/saveTags` 对迟到响应尚没有统一账号代次判断。家庭共享需增加 session generation（或精确当前会话身份）守卫：请求发起时捕获代次，只允许同代次结果改状态；失效时递增代次并取消可取消读取；异步 finally 不能修改新会话 busy 状态。

更隐蔽的写隔离：`ReaderDialog.vue:94–145` 的 `drainProgress()` 逐个异步发送，所有请求使用可变浏览器 Cookie；卸载 `:389` 又调用 `flushProgress()`。若在途旧写阻塞后用户退出并迅速以另一个账号登录，旧队列后续发起的请求可能携带新 Cookie，把旧进度写成新用户状态。需要在账号撤销时禁止旧阅读器继续发出队列/卸载写（正常关阅读器与 pagehide 保留原保存语义）；更稳妥可为个人写请求增加不可变会话身份绑定并由服务器核验。此为静态风险推断，本研究未运行复现。

阅读偏好目前 localStorage 保存 `reader-font-size/reader-line-height/reader-paper`（ReaderDialog:34–36）；主题也全浏览器保存。若个人状态隔离限定收藏、标签、进度，则这些设备偏好可保留，但要在 PRD 明确它们不作为账号私有业务数据；若要隔离阅读偏好，应改成按 user id 命名且不引入秘密值。

### 可复用验证路径

- `scripts/verify_account.py:35` 的 `AccountHarness` 提供随机回环端口、自有进程、隔离 SQLite/媒体/前端/日志、受控环境与真实请求；`verify_baseline.py` 有 `OwnedProcess/clean_environment/new_run_root/file_identity/write_json`。家庭共享回归可在脚本层复用，无需保留临时测试类文件。
- `scripts/verify_account_browser.py:22` 使用 Python 同步 Playwright；默认浏览器 `C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe`，不自动安装。入口 `:512` 参数为 `--binary <已构建程序> --web-dir web/dist --browser <可选路径> --root <.runtime/verify下的新目录>`。
- 浏览器脚本复制且记录前端资产摘要，使用真实本地后端和隔离账号，建立多个 `BrowserContext`，检查 console/storage/DTO 秘密，截图前清除密码；受控 route fixture 与真实业务断言分开记数。可沿该模式新建 `verify_family_browser.py`，不操作用户真实实例。
- `verify_account_browser.py:383` 已有 375/768/1024/1440、dark/light 与模态焦点/截图检查；应该复用方法，并针对成员无权限/授权库/管理员面板/撤销后刷新/错误状态补充。
- `web/package.json` 的现有检查命令为 `npm --prefix web run typecheck` 与 `npm --prefix web run build`；不需新 npm 依赖。
- 所有命令先 `. ./scripts/project-env.ps1` 或使用 `python -B scripts/project_env.py -- ...`，浏览器必须从继承此环境的脚本启动，临时资料保留在仓库 `.runtime/`。

## Suggested Acceptance Flows

1. 管理员网页登录，创建两名只读成员并分别分库；无授权新账号初始页面不出现“添加媒体库”或管理入口。
2. 成员 A/B 各自真实登录，确认只请求允许的元数据接口；导航/哈希不能挂载管理组件；本人改密与会话页仍可用。
3. 对共同授权同一 item，A 收藏/标签/进度后 B 为空；B 修改不影响 A；管理员升级前状态仍在自己名下。
4. 页面留开时管理员撤销库权限，下一次详情/图片/文件请求被服务端拒绝；停用或重置密码后旧 cookie 不可继续访问。
5. 同一浏览器退出 A 后立刻登录 B，延迟旧 metadata/detail/个人写响应，不得恢复旧状态或把旧 reader 队列写入 B。
6. 明暗主题与四宽度检查账号管理表单、长用户名/库名、零授权提示、错误/忙状态、键盘操作、手机五项底栏；截图必须密码已清空。

## Caveats / Not Found

- 本文件仅静态研究；未运行本轮类型检查、构建、浏览器或真实 NAS 验收。
- CodeGraph 能定位 `authenticate/AccountSecurity` 等，但调用与异步边界仍需实际源代码确认。
- 所列 API 已与父代理协调冻结；若后端实现再调整，应先同步共享契约再写前端。
- 不引入云身份服务、邀请邮件、SSO、自行注册或成员采集能力。
