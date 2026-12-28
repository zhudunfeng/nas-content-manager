# 服务日志与 trace 独立审查

## 审查范围

依据本任务 `prd.md`、`info.md`、`check.jsonl` 和 `trellis-check`，检查实际调用链：`internal/servicelog` 采集、持久化、远端 DTO 校验、HTTP 中间件与 JSON 兼容；app/worker/helper 路由、鉴权、聚合、调用传播与关闭顺序；`web/src/components/ServiceLogs.vue`、`serviceLogs.ts`、`api.ts`、导航以及下载/阅读器/播放器的请求标识。

同时核对 `.trellis/spec/backend/logging-guidelines.md`、严格 helper/desktop 解码、上传最终编码预算、顶层数组和 int64、Range/HEAD/流式响应，以及既有验证脚本的精确业务 DTO 比较。当前改动延续既有服务监控入口，本报告不替代先前监控任务的交付记录。

## Findings (fixed)

1. **远端日志必填字段缺失被当作零值。** 原先仅依赖 Go 结构体和 `DisallowUnknownFields`，无法区分遗漏/null 的 `truncated`、`retained` 等字段与合法 false/0，可能将错误协议误报为空成功。已协调共享与后端实现者修复：新增 `internal/servicelog/decode.go` 的 `DecodeResultJSON`，先验证完整、精确大小写、无重复/未知/null 的原始嵌套 DTO，再做类型、长度、来源与脱敏校验；app 的 worker/helper `/v1/logs` 调用均使用该入口。已复核最终实现与调用路径。
2. **日志属性键和组名可携带敏感内容。** 原先脱敏值后仍保留任意属性键和组名前缀。已协调共享实现者修复：`safeFieldKey` 仅保留固定诊断字段名，删除未知键与自由组名前缀，原 slog 输出保持原有组/属性语义。字段名、组名及远端同类 canary 均加入回归并通过。已复核本地和远端统一经过该安全边界。

以下由实现者同期修复，独立审查已确认对应路径：worker/helper 保留请求指针以便外层完成日志获取 ServeMux 路由模板；三个查询入口显式拒绝畸形 URL 编码；helper 在首次 volume claim 后创建 journal；服务退出等待完整 HTTP 完成日志后再关闭存储；中间件保留实际可用的可选 writer 接口、1xx、ReaderFrom、ResponseController 和已开始流式响应的异常行为。

长期约束与新解码签名已同步 `info.md` 和 `.trellis/spec/backend/logging-guidelines.md`。

## Findings (not fixed)

未发现尚未修复的确定代码问题。前端请求所有权、筛选草稿/已应用条件/结果条件分离、取消与迟到响应隔离、隐藏暂停/恢复、会话变化和卸载清理均已按实际代码路径复核。

验证边界：原生 Windows 账号缺少创建符号链接权限，shared 符号链接运行子用例跳过；race 检测因项目环境禁用 CGO 且未检测到 gcc 而未执行。对应实现已读审，不将其记作运行通过。未执行目标 NAS/Linux 私有 socket 或容器部署。

## Verification

- **审查者检查：** `git diff --check` 通过；仅有 Git 的 LF→CRLF 提示。本审查不与 parent 并发执行全仓构建。
- **共享实现者专项：** `.runtime/verify/service-logs/shared-checks.json` 记录 `python -B scripts/project_env.py -- .tools/go/bin/go.exe test ./internal/servicelog -count=1 -v`，最终 10 组通过，耗时 5.205 秒；覆盖 trace、JSON 兼容、writer 能力、HTTP 状态/流式、slog/脱敏、查询边界、严格远端 DTO、真实轮转/恢复、journal 边界和并发关闭。`fmt`、scoped `vet` 通过。以上符号链接子用例与 race 限制按记录保留。
- **后端实现者专项：** `.runtime/verify/service-logs/backend-checks.json` 记录 app/worker/helper 的 6 组专项通过，覆盖实际 SQLite 鉴权、局部聚合/2 秒超时、严格兼容/int64、上传 64KiB 最终预算、实际 Range206/HEAD、worker 令牌和 helper 私有处理器。
- **临时测试清理：** 两实现者证据均记录临时 Go 测试源已删除；shared 清理后 scoped `go test` 编译通过。行为通过证据取自删除前执行，不以无测试的编译代替回归。
- **Lint / TypeCheck / 最终集成：** 全仓 Go vet/test、Vue typecheck/production build、跨平台构建、真实接口/浏览器与监控/媒体基线由 parent 统一执行；本报告编写时尚待 parent 的最终结果，不提前声明通过。

## 证据与来源

- 需求与接口：`../prd.md`、`../info.md`、`log-architecture.md`。
- 共享实现：`internal/servicelog/{decode,handler,middleware,models,query,response,sanitize,store,trace}.go`。
- 接入：`internal/app/service_logs.go`、`collection_worker.go`、`engine_api.go`、`server.go`；`internal/collectionworker/service.go`；`internal/enginehelper/service.go`。
- 前端：`web/src/components/ServiceLogs.vue`、`web/src/serviceLogs.ts`、`web/src/api.ts` 及相关导航/媒体请求调用点。
- 本地验证原始记录：`.runtime/verify/service-logs/shared-checks.json`、`.runtime/verify/service-logs/backend-checks.json`；`.runtime` 为本地可重建证据，不作为已提交或目标环境验收证明。

## Parent最终验证补记

独立审查结束后，parent已完成最终质量门与集成：日志78项、监控62项、核心56项、浏览器下载38项、播放器40项、漫画阅读83项通过；Vue严格类型/生产构建、Go vet/test和三服务Windows/Linux amd64/arm64九份构建通过，构建后源码及产物摘要未变化。详细来源、计数分类和限制见`../verification.md`及`../completion-check.json`。这段为parent记录的实际最终结果，不改变上述独立审查执行范围；目标NAS仍待验收。
