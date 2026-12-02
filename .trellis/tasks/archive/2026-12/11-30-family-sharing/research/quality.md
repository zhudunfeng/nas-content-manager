# 家庭共享独立后端审阅

审阅日期：2026-11-30。角色：Trellis check 代理。共享工作区中仅新增本报告；未修改业务代码、前端或回归脚本。

## 结论

未发现需要修复的后端实质缺陷。此结论基于当前 Go 代码路径与下述静态检查，不代替浏览器、目标 NAS 或所有并发调度组合的验收。文档的当前 schema、角色和离线维护支持集仍由主代理同步；历史 schema5/6 的事实必须保留。

## 已逐项核对的路径

- **迁移与回滚**：`internal/app/family_schema.go` 在专用连接、事务外关闭外键；创建新表、复制、删除旧表、重命名新表，避免先重命名旧表引起 SQLite 子表外键改指。提交前执行 `foreign_key_check`，设置 schema7，失败路径先回滚，再使用独立清理上下文恢复并核实外键。`store.go` 对迁移失败关闭数据库并拒绝正常启动，不把未恢复外键的连接继续用于业务。
- **历史数据归属**：迁移按原值复制 ID、用户名、密码摘要与凭据修订；sessions、user_items、progress 不重建或复制给新成员。新 users 表去除单账号约束，主管理员 ID1 的启用管理员约束仍由数据库与 API 双重保证。
- **管理事务**：`family.go` 的完整请求拒绝重复/缺失/空/未知键和类型错误；授权正整数去重且有上限。`family_store.go` 在同一短事务重新检查真实 Cookie 的账号快照、会话、启用状态及管理员角色；bcrypt 位于事务外。修订 CAS、重复用户名、未知库、账号上限、主管理员和最后启用管理员保护均在修改之前检查。修改资料/角色/授权/启停或重置密码均原子递增修订并删除目标全部会话。
- **迟到登录**：`saveAccountSession` 的单语句条件同时绑定用户 ID、验证过的摘要、修订及 `disabled=0`，不能通过旧 bcrypt 结果复活停用/撤销后的账号。
- **消费入口与默认拒绝**：`server.go` 的 auth 对成员仅接受 `memberRouteAllowed` 精确匹配的消费路由，新增管理 GET 也默认拒绝。CodeGraph 的 `requestItem` callers 定位到详情、三项个人状态、file/cover/comic/page/text 九个消费入口，已逐一核对当前源码。
- **SQL 授权与个人隔离**：`items.go` 的列表、数量、搜索、收藏和继续阅读筛选、详情及 stats 使用实时库授权谓词；库列表只查询当前账号可见库，成员 path 为空。用户状态 join 与 upsert 均使用认证用户 ID。三种写入采用 `INSERT ... SELECT authorized item ... ON CONFLICT`，授权撤回不能夹在初次查找与无条件写入之间。后台 enrich 独立使用公共索引读取，不依赖 ID1 的会话/角色。
- **共享浏览器边界**：`boundSessionMatches` 只把 `X-Qiku-User-ID` 当公开的旧页账号绑定值；缺省保持兼容，存在时必须单值且与真实 Cookie 用户的规范十进制 ID 完全一致。auth 和绕过 auth 的 `accountActor` 均检查它，绑定头本身不能授予身份。所有原始文件、缓存/占位封面及漫画页均 `private, no-store`；其余 API 继承 `no-store`。
- **本人账号**：保留按实际用户的密码和会话操作；会话查询、撤销及 revoke-others 的 SQL 均限定实际用户。家庭成员不能借公开 session ID 操作其他用户。敏感事务保留原有到期、取消和凭据变化检查。
- **备份与离线**：快照当前 head7 探测新角色字段和 library_grants，共17张核心表；离线维护显式支持5/6/7，不依赖 head 常量自动扩展。历史5/6保留唯一ID1检查；7只选择并验证启用的管理员ID1，CAS删除会话范围仍仅该ID，保留其他用户密码/会话/状态。支持集内版本漂移仍被拒绝。

## 检索和验证证据

- 优先使用 CodeGraph CLI：`query family`、`callers requestItem`、`callers itemByID`、`query queryLibraries`、`query readAccountSession`。索引当时未包含本轮新增源码且部分旧 caller 尚未刷新，因此以实际文件为最终依据，而非将旧图当作当前代码事实。
- 独立执行 `python -B scripts/project_env.py -- go vet ./...`：退出0。
- 独立执行 `python -B scripts/project_env.py -- go test ./...`：退出0；当前各包均 `[no test files]`，仅证明构建/类型检查，不构成业务行为覆盖。
- `git diff --check`：退出0，只有工作区 CRLF 转换提示，无空白错误。
- 已查看身份代理的行为日志 `.runtime/verify/family-identity-unit-20261130.log`：3个临时测试通过；该日志是实现代理执行证据，不冒充本审阅者重新执行。临时源码已由实现代理删除。
- 已查看扩充后的实际 HTTP 家庭回归结果 `.runtime/verify/family-20261130T083517285372Z-214d5a/result.json`：329项、4次自有应用启动、passed=true、cleanupFailures=[]。该轮产物 SHA256 为 `fb9b5bca7eb4fa0f9f830e25dbec3adf0cbbce07e7a5c6b5473c1b2df7a08eb8`；不可将早一轮295项或另一产物摘要混作同轮证据。

## 尚需主任务完成的验收

- 主代理确认最终后端产物身份，完成并汇总 affected account/offline、backup、core 回归；变更业务代码后必须重建并对新产物重新执行相关回归。
- 前端代理与主代理完成真实浏览器管理、跨账号/跨标签页、迟到响应、375/768/1024/1440双主题与截图验收。本后端审阅未作这些完成声明。
- 同步 `docs/api.md`、`docs/accounts.md` 与 backend/frontend spec 的 head7 和多用户语义；新 family contract 应补公开账号绑定头的签名/错误契约。
- Linux/Docker/ARM、实际 NAS 挂载/权限、吞吐与正常部署升级仍待目标验收；本机字节Range不代表视频解码或目标性能。

## 前端追加审阅

主代理随后要求追加审阅 `web/src/api.ts`、`session.ts`、`App.vue`、`ReaderDialog.vue`、`epub-safety.ts`、`FamilySharing.vue`、`AccountSecurity.vue` 和 `types.ts`。此时前端实现代理正在修复管理哈希并构建，故本审阅没有并发修改前端文件，也不重复执行其生产构建。以下结论来自当前源码；浏览器由主代理独立运行。

### 已向主代理报告的发现

1. **旧退出请求可清掉新页面身份（已修复并窄范围复查）**：初次审阅时 `App.vue/logout()` 在等待 `/logout` 后的 catch 无条件执行 `expireSession()`。可复现调度为：旧退出请求在途 → 跨标签事件使本页失效 → 本页登录另一个账号 → 旧退出响应被 API 代次检查转为 Abort → 旧 logout catch 再次清空新账号。前端实现代理现已在本次 invalidateSession 后捕获 generation，成功和 catch 分支均在广播/退出/通知之前核对，陈旧结果直接返回。审阅者核对当前源码确认修复；主代理新增 `late_logout` 受控浏览器断言并正在运行，不将其提前计作通过。
2. **新确认密码缺少规则关联（已修复并窄范围复查）**：`FamilySharing.vue` 的确认密码输入现已像初始/新密码字段一样设置 `aria-describedby=family-password-hint`，与实际存在的可见规则提示 ID 一致。
3. **成员管理哈希规范化（已修复并窄范围复查）**：`restoreHash()` 对已认证成员无权访问的管理 candidate 将 view 改为 home 并 `history.replaceState` 到 `#home`；`navigate()` 在目标已为当前 view 但 URL 仍不匹配时也规范化哈希。这样既不挂载管理组件，也不在地址栏保留误导性的管理路由。未登录的启动哈希仍可在身份恢复后由角色检查处理，管理员历史导航不被统一强制清空。

### 已核对正确的边界

- API 和 multipart 捕获发起时会话代次与公开页绑定 ID；响应、错误 JSON 解析、正常 JSON 解析及网络错误均检查代次。陈旧401不会触发新会话退出，非登录写入带 `X-Qiku-User-ID`。
- `session.ts` 只存内存代次和公开 ID；跨标签存储仅随机事件戳。业务收藏/标签/进度、密码与 Cookie 均未写入 local/session storage。主题/字号/行距/纸色仍是设备偏好。
- Reader 打开时固定代次和公开 ID；切换事件同步设置 closed、丢弃 queued snapshot、中断 progressController、释放媒体和读取。正常关闭保留独立进度控制器，先释放媒体、再等最终保存；pagehide 的 keepalive 也绑定原 ID，迟到结果不继承新账号。
- 文本/漫画读取、nextTick 定位和 EPUB 初始化有关闭/取消边界。旧 EPUB 网络/解压工作在组件释放后不能重新排队写入新账号进度；保存前统一代次检查。
- 只读成员不挂载媒体库/任务/收集/下载管理和系统设置/备份，保留本人账号安全；元数据请求对成员不查询 jobs；无授权时显示明确联系管理员的空态，不伪造库或回退全局数据。
- Family 默认 viewer/空授权；编辑保留完整数组和打开时 revision；冲突或不确定结果禁止重放，必须读刷新并重开表单。修改当前管理员自身资料/角色/启停/密码成功后走明确 requireLogin。密码在请求完成、取消及卸载清空并重建隐藏输入。
- AccountSecurity 的真实 Cookie 自身作用域由原后端维持，前端复用受代次保护的 API；离开/卸载取消读写并清秘密；没有为家庭成员添加旧密码复杂度限制。
- 前后端 DTO 的 UserRole、ManagedUser 字段及管理请求一致；权限权威保留后端，没有用界面条件代替鉴权。

### 追加验证限制

主代理正在运行最终 `family-browser-v3` 与原 `account_browser` 验证；本审阅不把之前 `family-browser-v2/result.json` 的部分通过算作整体验收。其 passed=false，38项后停在成员界面阶段。三项修复已在最终前端冻结后窄范围复查；未并发改源码或重复构建。使用同步后的 CodeGraph 成功定位当前 `restoreHash`、`logout` 及 `late_logout` 符号，并直接核对实际文件。最终浏览器结论和前端摘要由主代理落盘，历史失败目录保留。
