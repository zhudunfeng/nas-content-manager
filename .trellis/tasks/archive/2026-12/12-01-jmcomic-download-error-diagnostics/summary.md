# JMComic 下载错误诊断交付记录

归档补记（2026-12-02）：用户已明确要求全部归档；原状态与父子关系见[本批快照](../12-02-all-tasks-archive/research/pre-archive-inventory.json)，更新后的待办见[全项目总结](../../ARCHIVE-SUMMARY.md)。以下为原实施时点记录，其中“未提交/未归档”不表示本次操作结果；归档不扩大历史验收范围。

## 实际交付

- Python 桥接把预算、目录、依赖、网络、缺失漫画、解析与部分下载异常映射为固定中文原因，通过唯一错误 JSON 返回。
- worker 校验错误信封和文案白名单，保存安全操作消息并输出带 operation ID 的中文日志；应用再次校验后将同一原因写入持久任务与事件。
- 现有任务对话框已经展示任务消息和事件，本次复用该显示链路。下载完整性、预算、发布隔离、扫描、取消与显式重试继续由原流程控制。
- 保留可复用的离线桥接和端到端协议回归断言；临时审查单元测试已精确清除，并通过清理后编译。

实现来源：`internal/collectionworker/jmcomic_bridge.py`、`internal/collectionworker/jmcomic.go`、`internal/collectionworker/service.go`、`internal/app/collection_worker.go`、`internal/app/collection_runtime.go`。UAV 对照与原始问题定位见 [研究记录](research/error-diagnostic-flow.md)。

## 可复用决策

- 原始 stderr、异常文本和上游内容继续隔离；可读原因通过显式固定分类协议传递。
- bridge 分类和 worker 白名单分别构成边界，app 再验证操作消息；不能依赖前一层已校验来省略后续边界。
- 共用 `collectionWorkerMessageDiagnostic` 检查 JSON 错误和操作消息，减少两条应用诊断路径的规则漂移。
- 只在 JMComic 失败状态使用诊断透传，其他来源和已有状态转换继续使用原流程。

长期契约已写回 `.trellis/spec/backend/jmcomic-contract.md`，包括错误响应、失败日志、持久消息/事件、错误矩阵、验证断言和错误/正确示例。

## 踩坑与约束

- Go `encoding/json` 的结构体严格解码仍允许重复键及大小写字段别名；错误唯一信封已改用逐 token 检查，拒绝重复键、转义重复和字段别名。修复前已复现，修复后永久集成回归通过。
- 通用 Python 未安装可选依赖，不能据此认定真实桥接已覆盖；应使用仓库私有环境和固定哈希依赖执行完整离线验证。
- 同进程多次调用桥接 `main` 时需重置 stdin，避免后一次因 EOF 误测。早期失败与修正后的通过证据分别记录。
- 所有本地命令使用 `scripts/project_env.py`；不修改用户级环境。保留验证脚本，清除本次生成的临时单元测试源码。

## 验证证据

详见 [verification.md](verification.md)：真实固定依赖离线桥接、最终 JMComic 集成 73 项、高级集成 144 项、原收集 27 项、核心基线 44 项、发布边界 131 项，以及 Go/Vue 工程检查均已通过。独立审查另覆盖 worker 13 个场景与 app 21 条不安全消息；报告见 [quality-review.md](research/quality-review.md)。

永久回归来源：`scripts/verify_jmcomic_bridge.py`、`scripts/verify_jmcomic.py`。运行证据均在上述验证记录链接的 `.runtime/verify/` 路径；其中私密测试根不应整体上传。

## 未完成事项与下一步

- 实现、独立严格协议审查、受影响回归和临时测试清理均已完成；任务进入 review，代码等待维护者评审。
- 没有实时站点、Docker、Linux 运行、目标 NAS 或本轮浏览器验收证据。需要目标环境验收时再单独执行并记录，不把离线结果代替这些证据。
- 本轮不自动提交、部署或归档；后续归档须保留本记录及对应验证/规范来源。
