# Research: 管理员后台任务轮询设计

- Query: 将管理员后台任务轮询从固定4秒 `setInterval` 调整为活动10秒、空闲30秒，并在每轮完成后调度，检查请求量、状态同步与生命周期边界。
- Scope: internal
- Date: 2026-12-31

## Findings

### 现有实现

- `web/src/features/library/useLibraryWorkspace.ts:37-38` 保存 interval 句柄和 `activeBefore`，没有轮询单飞标志或轮询代次。
- `web/src/features/library/useLibraryWorkspace.ts:41-51` 的 `refreshMetadata()` 同时读取 `/libraries`、`/stats` 和 `/jobs`。其 `metadataRequest` 只废弃过期的完整 metadata 结果，不取消已经发出的 HTTP 请求。
- `web/src/features/library/useLibraryWorkspace.ts:56-68` 的 `pollJobs()` 先读 `/jobs`，然后只要上一轮或当前轮有活动任务，就再次调用 `refreshMetadata()` 并刷新目录。这使活动期间每4秒至少产生两次 `/jobs` 请求，另有 `/libraries`、`/stats` 和目录读取。慢请求时 `setInterval` 仍会触发新轮，可能重叠。
- `web/src/features/library/useLibraryWorkspace.ts:122-126` 固定每4000毫秒触发轮询。`document.hidden` 检查位于轮询执行入口，隐藏页不会发起新 GET，但 interval 仍按期唤醒。
- `web/src/features/library/useLibraryWorkspace.ts:128-142` 清理函数会清除 interval 和状态，但没有主动取消已发出的 `/jobs` 请求。应用 API 客户端自身仍按 session generation 拒绝跨账号迟到结果。

### 状态来源和刷新边界

- `web/src/features/workspace/useWorkspace.ts:99-108` 登录后先调用 `refreshMetadata()`，再调用 `startJobPolling()`。因此首轮任务状态已经可用，可按已加载状态选择活动或空闲时距。
- `web/src/features/library/useLibraryWorkspace.ts:72-110` 在媒体库创建、扫描、删除以及任务取消/重试操作后调用即时 `refreshMetadata()`。这些显式操作需要保留即时反馈，并使之后的周期间隔跟随新任务状态。
- `web/src/features/workspace/useWorkspace.ts:110-113` 的 `refreshCatalog(true)` 会在阅读器或详情打开时跳过目录刷新。任务结束时复用这一入口可保留当前阅读或编辑状态。
- `web/src/features/workspace/useWorkspace.ts:224-230` 路由变化可能主动刷新 metadata。若轮询与显式 metadata 读取并行，较旧 `/jobs` 响应需要通过共享请求序号或同等代次检查废弃，不能覆盖较新的显式刷新结果。
- `web/src/stores/session.ts:19-26` 的 session generation 与 `web/src/utils/api.ts` 的 `assertCurrentSession` 能拒绝会话切换后的网络响应。轮询自己仍需在 reset/restart 后检查调度代次，避免旧轮继续排程。

### 可行调度和负载估算

- 采用请求完成后再设置一次性 timeout，可以令周期长度成为“上一轮请求与完成刷新时长 + 配置间隔”，从源头避免定时器驱动的并发重叠。
- 只按一次 `/jobs` 对比配置间隔，活动从4秒到10秒约减少60%，空闲从4秒到30秒约减少86.7%。现状的活动周期还会在 `refreshMetadata()` 中第二次读取 `/jobs`，因此按原代码每4秒至少两次 `/jobs` 与新代码每10秒一次估算，活动 `/jobs` 周期请求约减少80%；同时活动轮询不再重复获取 library、statistics 和 catalog。
- 只在 `activeBefore === true && activeNow === false` 的转移刷新 library、statistics 和目录，能保留任务完成后的投影更新，同时避免每个活动周期重复读取这些资源。
- 每轮失败后依照最后已知任务活动状态继续排程，避免失败导致停止轮询。隐藏页在可见性事件发生时清除待执行 timer，可见时排一次即时检查；若已有请求仍在途，应记住立即重查需求并在该请求结束后安排，以避免请求重叠。

### 既有契约与回归材料

- `.trellis/spec/frontend/app-contract.md:78` 对下载管理明确要求单飞请求、完成后排程、清理时取消和丢弃过期响应，可作为实现结构参考。
- `.trellis/spec/frontend/app-contract.md:210-211` 对 UAV 进度轮询记录了活动3秒、终态10秒以及隐藏页暂停和代次保护。该路径独立于本工作区任务列表，不能直接共用其计时器或状态。
- `scripts/verify_desktop.py:185` 只执行一次 `/jobs` 读取，未验证应用层轮询周期或重叠行为。
- `scripts/verify.py:214-218,291` 与其他任务验收脚本通过 HTTP 轮询等待服务任务终态，这些是验证脚本请求，不代表用户浏览器中的 `useLibraryWorkspace` 调度回归。
- `scripts/verify_monitor.py:280-287` 有用 `visibilitychange` 验证隐藏态暂停的浏览器测试手法，但对象是服务监控页面，不是工作区后台任务。

## Files Found

- `web/src/features/library/useLibraryWorkspace.ts` — 当前管理员 metadata、任务轮询和任务操作实现。
- `web/src/features/workspace/useWorkspace.ts` — 登录后的初始化、路由刷新、目录刷新门控和 workspace 重置装配。
- `web/src/stores/session.ts` — 账号代次和会话失效边界。
- `web/src/stores/useAccountSession.ts` — 登录、登出、跨标签页失效和 workspace 重置调用。
- `web/src/utils/api.ts` — HTTP 调用以及 response/error 的会话代次检查。
- `.trellis/spec/frontend/app-contract.md` — 通用单飞轮询约束与其他产品轮询路径的独立约束。
- `.trellis/spec/frontend/directory-structure.md` — 指明工作区业务状态归属 `features/<domain>/`。
- `.trellis/tasks/12-31-performance-review/optimization-plan.md` — 管理员轮询候选的原始验收目标。
- `scripts/verify_desktop.py` — 桌面验证中一次性读取任务 API 的现有材料。
- `scripts/verify_monitor.py` — 其他管理员页面隐藏/可见切换的现有浏览器验证手法。

## Related Specs

- `.trellis/spec/frontend/index.md`
- `.trellis/spec/frontend/app-contract.md`
- `.trellis/spec/frontend/directory-structure.md`

## External References

- None. No new library, protocol, or browser API dependency is needed for this design.

## Caveats / Not Found

- Repository search found no dedicated browser regression for `useLibraryWorkspace` 周期计时、活动任务转终态刷新或慢 `/jobs` 响应重叠。需在本任务中增加可重复的应用层验证证据。
- 请求量估算基于代码路径和配置间隔，不是目标 NAS 的 CPU、SQLite 等待或真实带宽测量。
- 空闲30秒间隔会把由其他标签页或外部主体发起的任务发现延迟至多约30秒。应用内明确发起的扫描、取消和重试会即时刷新任务状态，不受该发现延迟影响。
