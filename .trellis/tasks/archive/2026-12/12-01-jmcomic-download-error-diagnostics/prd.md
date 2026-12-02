# 同步修复 JMComic 下载错误诊断

## 问题

JMComic Python 桥接将下载异常统一转成固定 stderr 与非零退出码，worker 因此只能返回通用错误。worker 已将经过安全化的失败消息保存到操作中，但应用轮询执行端状态时再次覆盖任务消息，导致任务详情、事件和界面无法定位失败原因。

## 范围

- 参考 UAV 桥接错误传递方式，在 JMComic 桥接成功响应之外增加严格、有界的中文错误 JSON 协议。
- 只允许固定诊断类别通过桥接 stdout 返回；不传播异常原文、traceback、Python/文件路径、上游 URL/响应、查询词、代理凭据或其他原始 stderr。
- worker 严格校验失败协议，并将安全原因放入操作消息和中文业务日志；非法、超长或包含危险内容时回退固定提示。
- 应用对 JMComic 失败状态只透传经过应用边界再次校验的 worker 诊断；其他来源、取消及恢复状态保持原行为。
- 复用现有任务消息/事件与前端展示，不改变下载、预算、重试、校验、发布和导入契约。
- 更新 JMComic 后端契约和本任务研究/验证记录。

## 验收标准

1. 桥接错误协议只输出有界严格 JSON，分类为可操作的中文原因；成功响应字段和校验保持不变。
2. worker 可识别并安全化桥接失败，操作 `message` 与中文失败日志保留具体原因；不记录 traceback、原始 stderr、路径、URL、凭据或敏感请求内容。
3. 应用收到 JMComic `failed` 状态后将通过 `collectionWorkerDiagnostic` 校验的原因保存为任务消息和事件；空白、格式错误或不安全内容使用固定通用提示。
4. 任务详情/API/现有对话框显示同一安全诊断；非 JMComic 来源行为、失败隔离与显式重试保持不变。
5. 扩展现有离线桥接和应用/worker 集成验证，覆盖可读错误端到端透传、安全回退与敏感内容不泄漏；相关 Go 检查和项目质量验证通过。

## 已确认的数据流

- `internal/collectionworker/jmcomic_bridge.py` 顶层异常处理吞掉异常细节。
- `internal/collectionworker/tools.go` 的 `runTool` 丢弃原始 stderr，符合不回显原始诊断的安全边界。
- `internal/collectionworker/jmcomic.go` 只接受成功 JSON，目前无桥接错误响应解析。
- `internal/collectionworker/service.go` 已将安全化错误写入 `Operation.Message` 并记录失败状态。
- `internal/app/collection_runtime.go` 将所有失败统一覆盖为通用任务消息。
- `internal/app/collection_worker.go` 已提供 `collectionWorkerDiagnostic` 二次校验；`CollectionTaskDialog.vue` 已显示任务消息与事件。

## 研究记录

- [错误诊断数据流与 UAV 模式对照](research/error-diagnostic-flow.md)

## 验证边界

离线桥接/协议 fixture 用于验证传递与脱敏契约，不证明实时漫画站点、Docker 部署或目标 NAS 可用。验证报告需注明使用的 fixture、固定依赖及未覆盖的线上行为。

## 验收记录（2026-12-01）

- [x] 固定中文分类、唯一错误 JSON、worker 白名单和严格信封校验完成；拒绝未知字段、重复字段、转义重复及大小写别名。
- [x] 下载安全原因在 operation/task/event 及两端中文日志一致；不安全诊断回退，不发布失败产物。
- [x] 应用共用消息校验器完成二次校验；现有任务对话框直接使用持久消息和事件。
- [x] 最终 JMComic 集成 73 项、选章集成 144 项、原收集 27 项、核心基线 44 项、发布边界 131 项和真实依赖离线桥接通过。
- [x] Go/Vue 工程检查、独立审查、临时单元测试清理和长期规范更新完成。

证据与覆盖边界见 [verification.md](verification.md)，交付与可复用决策见 [summary.md](summary.md)。
