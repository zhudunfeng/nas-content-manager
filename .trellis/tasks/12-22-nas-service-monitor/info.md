# NAS 监控实现设计

## Scope and approach

沿用当前 Go/Vue 模式，不添加依赖。新增管理员只读 `GET /api/monitor` 与按需加载 `#monitor` 页面。监控的是应用可观测的运行环境、文件系统与固定依赖，不代表所有物理硬件或 Docker 容器。

## Shared API contract

响应直接为 `MonitorSnapshot`，JSON camelCase，数组始终为 `[]`。时间为 UTC RFC3339；没有成功观测时间用空字符串，未知数值用 `null`，真实零值保持 `0`。

```ts
type MonitorState = 'healthy' | 'warning' | 'error' | 'disabled' | 'unknown' | 'configured'
interface MonitorSnapshot {
  collectedAt: string
  startedAt: string
  uptimeSeconds: number
  refreshAfterSeconds: number
  system: {
    os: string
    arch: string
    logicalCpus: number
    cpuPercent: number | null
    memoryTotalBytes: number | null
    memoryUsedBytes: number | null
    memoryAvailableBytes: number | null
    processHeapBytes: number
    goroutines: number
    scope: string
  }
  services: {
    id: string
    name: string
    state: MonitorState
    message: string
    observedAt: string
    lastSuccessAt: string
  }[]
  storage: {
    id: string
    label: string
    path: string
    kind: string
    state: MonitorState
    totalBytes: number | null
    usedBytes: number | null
    availableBytes: number | null
    usedPercent: number | null
    message: string
  }[]
  warnings: string[]
}
```

## Backend decisions

- 在 `RunWithOptions` 构造 App 时记录 `startedAt`，不以首次打开页面时间代替运行起点。
- 固定服务：主服务、SQLite 实际 Ping、qBittorrent 后台连接快照、worker 纯 GET capabilities（外层短 timeout 并校验协议）、搜索配置状态。禁用依赖显示 disabled；仅有配置不能显示 healthy。不调用有副作用的 ready/probe/安装接口。
- qBittorrent 展示最后成功同步时间，超过有界新鲜度阈值降级，不把历史结果说成当前在线。错误信息使用固定中文说明，不透传地址、上游正文或凭据。
- 复用现有 x/sys 平台机制采集文件系统 total/free/available，used=total-free；没有精确卷身份时按目录展示且明确同卷不能相加，页面不汇总路径容量。失效路径不退回父目录。
- 存储包括数据目录、授权媒体根、注册媒体库，及实际启用/绑定的应用侧下载/上传目录；规范化去重路径，设置数量上限并在 warnings 提示省略情况。
- Linux CPU 从 `/proc/stat` 两次差分，内存从 `/proc/meminfo`；Windows 固定系统 API 隔离于平台文件。其他平台不能采集则保留 null。CPU 首次采样 null。进程堆与 goroutine 使用 Go runtime，并明确含义。
- 用短缓存与串行采集避免并发监控引发探测风暴；锁只用于监控自己的快照/采样，不持有数据库事务或应用业务锁跨网络。
- 系统/容量局部采集失败返回可用的其余快照和中文提示；数据库列表查询无法完成时返回安全错误或 warnings。采集无目录扫描、schema 和配置写入。
- 系统调用访问卡死网络挂载不保证能由 context 中断，不通过每请求新 goroutine 实现虚假超时。

## Frontend decisions

- 类型放 `web/src/monitor.ts`，组件 `web/src/components/ServiceMonitor.vue`；`types.ts` 只增加 ViewName，App 增加按需组件、导航、描述和分支。
- 顶部概览显示运行时长/CPU/内存/服务健康情况；服务状态卡与存储容量卡可区分正常、注意、异常、未启用、未知、已配置。状态须含文字，不只依赖颜色。
- 使用语义主题变量、本地图标、原生按钮/checkbox，375px 单列，宽屏自适应，无水平溢出，控件至少44px。
- 默认15秒自动刷新，可暂停；`setTimeout` 在上次结束后调度，一次在途请求。手动刷新禁用重复提交。页面隐藏时暂停，重新可见时刷新。
- 复用 `api<T>` 和会话绑定，组件卸载/`session-changing` 时 abort、清空快照与定时器；每次 await 后验证仍然有效，过期响应不能写回。
- 请求超时清楚显示错误；失败保留原快照但标明旧采样时间与失败状态，初始错误提供重试。区分 null=未知和0=0 B/0%。

## Ownership

- Backend implementer: `internal/app/monitor*.go`、所需平台采集文件、`server.go` 的最小接入，后端临时单测（执行后删除）。
- Frontend implementer: `web/src/monitor.ts`、`ServiceMonitor.vue`、`Icon.vue`、`App.vue`、`types.ts` 的监控接入。
- Root: Trellis、`docs/`、可复用 Python 集成/浏览器验证及最终检查。其他用户改动均须保留。

## Sources

- [Architecture research](research/monitor-architecture.md)
- `.trellis/spec/backend/runtime-contract.md`
- `.trellis/spec/backend/cross-platform-contract.md`
- `.trellis/spec/backend/family-sharing-contract.md`
- `.trellis/spec/frontend/app-contract.md`
