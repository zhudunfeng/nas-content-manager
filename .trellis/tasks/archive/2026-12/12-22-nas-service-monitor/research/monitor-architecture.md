# Research: NAS 监控接入与平台边界

- Query: 复用现有 API、后台状态、存储平台调用与导航，增加轻量只读监控。
- Scope: internal
- Date: 2026-12-22

## Findings

### App、路由与身份

- `internal/app/server.go:28` 的 `App` 持有配置、数据库和所有协调器，`RunWithOptions:78` 在 `:119` 构建实例，随后启动协调器。没有现成的启动时间字段；建议在该实例构造时保存 `time.Now()`，避免把第一次打开页面时间当运行时间。
- `internal/app/server.go:250` 的 `routes` 可直接增加 `GET /api/monitor`，用 `a.auth(a.monitor)` 包装；`:359` 的鉴权已检查会话、绑定账号与管理员角色。`internal/app/sharing_access.go:27` 是成员路由白名单，新增监控路由不加入白名单即可默认管理员限定。
- `internal/app/server.go:435` 的 `health` 只做 `db.PingContext` 并返回 `{"status":"ok"}`。监控不需要通过 HTTP 回连自己，可复用同样的数据库实际探测。
- 所有 DTO camelCase、数组初始化为 `[]`，所有方法、字段、配置须中文注释；错误与关键状态变更须输出中文安全日志。不要输出原始上游响应、地址、凭据。

### 存储容量

- `internal/app/disk_unix.go:8` 已使用 `unix.Statfs` 返回 `Bavail * Bsize`，`internal/app/disk_windows.go:8` 已使用 `windows.GetDiskFreeSpaceEx` 返回调用者可用字节。没有总容量/卷标/占用的公共结构，建议新增平台 helper，保留原 `freeDiskBytes` 行为。
- Unix 总字节=`Blocks*Bsize`，空闲=`Bfree*Bsize`，已用=`total-free`，可用=`Bavail*Bsize`。不要把 total-available 直接标为已用，保留块/配额使它与已用不相等。Windows API 同时提供 total/free/available，保持同样语义。
- `internal/app/config.go:58` 的数据目录已规范化；`internal/app/libraries.go:163` 的本地媒体库查询展示 `id/name/type/path/status`。新增监控只需查询库路径，不必复用带内容计数的完整列表 SQL，也不要扫描全部文件统计目录大小。
- `internal/app/libraries.go:80` 的 `readableDirectory`/`:37` 的 canonical path 检查可参考；探测缺失媒体路径时显示未知，不能回退到父目录冒充该媒体挂载。
- Linux `internal/app/backup_storage_linux.go:65` 的 `backupLinuxMountFor` 通过有界读取 `/proc/self/mountinfo`，可参考其 mountpoint 分段最长匹配和转义处理。该 helper 位于 Linux build-tag 文件，其他平台不能直接调用。
- 同一卷去重可用 Unix `stat.Dev`/文件系统身份、Windows `GetVolumePathName`/卷身份；单按目录路径去重会重复统计共享卷。最简单可靠呈现为各路径容量卡并明确不加总；更完整为卷卡+关联目录。如果无法确认物理盘身份，只称“文件系统/存储卷”，不要暗示 RAID 物理硬盘。

### 服务运行事实与只读探测

- `internal/app/downloads.go:52` 的 `downloadManager.connectionStatus()` 在短读锁内复制真实后台连接状态，不发新请求。
- `internal/app/download_models.go:23` 的 `DownloadStatus` 不含地址/凭据，有 `Enabled/State/Version/WebAPIVersion/LastSyncedAt/Error`。`internal/app/download_sync.go:56` 在失败时保留旧同步时间并转换 `offline/auth_failed/incompatible`；这份快照适合监控，必须把最后同步时间一起展示，不能把读取时刻当最后成功时间。
- `internal/app/engine_api.go:90` 的 `inspectEngines(ctx,false)` 会在 managed 模式请求助手；该请求预算相对长，不宜直接串行塞进快速轮询。其 Jackett `ready` 可能只代表“已接入选定来源”，不是在线探测成功。`internal/app/capability.go:157` 已用 `configured` 正确标记“配置加载、连接需单独检测”。
- `internal/app/engine_runtime.go:25` 的 `engineRuntime` 中连接文件和诊断均私有；读取需要 `engines.mu`，不要跨网络或文件系统采集持有该锁。
- `internal/app/collection_components.go:30` 请求助手的四类组件状态，`engine_runtime.go:47` 注释说明一次检测可达22秒；不建议首版高频探测所有组件。
- `internal/app/collection_worker.go:20` 的 `collectionWorkerCall` 固定配置 URL、专用令牌、受限响应读取，现成支持外层 `context.WithTimeout`。对 worker 状态可只调用 `GET /v1/capabilities`，保留校验 `Version/InstanceID/字段上限`，不能把简单 HTTP200 当能力兼容。
- **不要直接用 `collectionWorkerReady` 做自动轮询。** `internal/app/collection_worker.go:143` 除 capabilities 外还创建 nonce 探针并删除，有写入副作用、缓存设置变更及额外回合；监控应采用纯 GET capabilities，说明仅验证服务/协议，不保证目录映射/所有上游可用。
- `internal/app/capability.go:180` 的 `capabilitySourceStates` 聚合来源最后诊断，不连接来源；有 `configured` 与失败状态，可参考但不应把历史成功说成实时健康。首版监控核心服务+SQLite+BT后台状态+worker+搜索配置最可靠，其他组件通过既有管理页面查看。

### CPU、内存与范围

- 未找到既有 CPU/主机内存实现。当前 `NET_HOST_0001/x/sys` 依赖已在 `go.mod` 中，不必新加依赖。
- Linux 可有界读取 `/proc/stat` 累计 CPU 时间和 `/proc/meminfo`，CPU 使用率需两次快照差；第一次必须是 `null/采样中`，不能伪造零。使用 total=前8项（避免重复 guest），idle=idle+iowait，并校验计数递增、分母正值。锁只保护上次快照。
- Windows x/sys 已有 `GetDiskFreeSpaceEx/GetVolumePathName`；此版本未发现 `GetSystemTimes/GlobalMemoryStatusEx` 已生成 wrapper。若使用固定 kernel32 API，应隔离 Windows build-tag 文件与结构布局；否则先用 `runtime.ReadMemStats` 明确展示 Go 进程堆/运行时占用，不冒充主机内存。
- Docker 中 `/proc` 往往反映宿主机/命名空间观测值；不要用 `runtime.NumCPU` 等同容器 quota。首版明确“当前运行环境观测，不保证容器配额/物理NAS全貌”。若实现 cgroup 内存须区分 v1/v2、`max` 与缺失，不能无条件把宿主内存当容器额度。
- 不必为 CPU 采样每次 sleep 或为每个请求开后台 goroutine。可统一短缓存、单次刷新，避免并发请求造成近零差值与网络探测风暴。
- `Statfs`/Windows 远程卷查询是同步系统调用，不受 Go request context 强制中断；已挂死网络挂载不能靠 `WithTimeout` 保证退出，勿用每次请求无限创建 goroutine 进行“假超时”。

### Vue 接入与样式

- `web/src/types.ts:18` 的 `ViewName` 需增加 `monitor`；`ContentType` 保持原五种。
- `web/src/App.vue:58` 的 `secondaryNav` 增加管理员“服务监控”；`:149` 的 `Record<ViewName,string>` 增加描述。`canNavigate:159` 已基于 secondaryNav 拦截成员哈希。
- `web/src/App.vue:30` 周边按需组件模式可复用；主模板在 `:838` 附近各管理页分支增加仅会话恢复后挂载的 monitor 组件。桌面 sidebar 与 mobile More 共用 navigation，勿增加第六个底栏项。
- `web/src/api.ts:26` 的 `api<T>` 已统一 `/api` 前缀、身份头、401 和 `sessionGeneration`；组件必须复用，避免原生 fetch 绕过会话机制。
- `web/src/components/EngineStatusCards.vue:16` 的15秒频率/15秒超时、单 in-flight、`setTimeout` 在 finally 调度、`:56` visibility/unmount 清理可直接参考。监控增加 active/session generation 与 timeout 后，不接受已经 abort/disposed 的 success/catch。
- `web/src/session.ts` 的 `session-changing` 在组件卸载前同步发出，建议监听并立即 abort/清空监控快照，保证 logout/账号变化时迟到响应不回写。
- `web/src/format.ts:12` 的 `formatSize(0)` 返回 `—`，**不能**直接用于真实已用0或可用0（容量已满）等情况；监控应明确 zero=>`0 B`、null=>`未知` 后复用格式化。
- `web/src/style.css:1` 定义完整 dark/light semantic tokens、focus、reduced-motion；组件 scoped CSS 使用这些变量。布局推荐顶部运行概览、服务状态网格、卷容量列表，375px单列、宽屏多列；长目录使用 overflow-wrap。

### 可复用验收基线

- `scripts/verify.py:123` `Client` 管理内存Cookie、JSON与固定断言，可做真实 API setup/login/monitor/auth 拒绝。每个场景独立目录，不能连用户现有数据库。
- `scripts/verify_account.py:38` 的 `AccountHarness`/`:64 start` 复用 `OwnedProcess/clean_environment/wait_ready`，固定本轮 data/media/web/logs、回环随机端口和随机静态挑战。可以直接复用并 `shutil.copytree(web_dist, harness.root/'web', dirs_exist_ok=True)`；先停止本轮进程再退出。
- `scripts/verify_account_browser.py:515` 的 CLI 接受 `--binary --web-dir --browser --root`，`:535` 记录二进制/前端摘要并用本机 Edge + Python Playwright，无需 MCP 浏览器。父命令通过 `python -B scripts/project_env.py -- python -B ...`，浏览器自然继承 `.runtime` 环境。
- 浏览器检查375/768/1024/1440×两主题、无横向溢出、管理员入口/成员无入口、手动刷新、离开后停止请求、隐藏页停止、过期请求/失败保留旧快照标记。至少一轮使用真实接口，其余注入错误必须标为展示夹具。
- 临时 Go 单测可覆盖容量计算/CPU采样/状态映射，执行后移除；长期可保留 Python 集成验证器与脱敏 evidence。

## External references and versions

- 无需联网或新增库。依据仓库 Go1.26、x/sys v0.50.0、Vue3.5、TypeScript5.8 及现有实现。
- CodeGraph CLI 查询 `health/componentStatus` 成功；未索引到的磁盘符号已回退 `rg` 验证实际源文件。

## Related specs

- `.trellis/spec/backend/runtime-contract.md`
- `.trellis/spec/backend/cross-platform-contract.md`
- `.trellis/spec/backend/engine-bootstrap-contract.md`
- `.trellis/spec/backend/family-sharing-contract.md`
- `.trellis/spec/frontend/app-contract.md`
- `.trellis/spec/guides/cross-layer-thinking-guide.md`

## Caveats / Not Found

- 无现成监控 API、CPU/主机内存采集、启动时间字段。
- 新 GET 必须避免引擎 probe POST、collectionWorkerReady 的探针写入、服务启动/安装或扫描操作。
- 源码中的 configured、历史成功、组件容器运行、服务 API 连通是不同事实，展示文案必须保留区别。
- 未执行真实 NAS/Linux 运行验收；本地 Windows 运行与 Linux 交叉编译不能宣称真实 NAS/物理盘验收。

> `NET_` 网络端点与来源见[本地记录](../../../../../local/markdown-network-endpoints.md)。
