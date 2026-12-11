# 验证脚本精简独立检查

- 检查日期：2026-12-11。
- 范围：本任务修改的验证入口、有效文档与 spec。既有部署、连接记录、runtime-slim 和 Huangguo 任务修改未改动。

## 已发现并修复

- `scripts/README.md` 的验证矩阵在代码跨度内包含未转义的 `|`，会被 Markdown 表格解释为额外列。已转义三个 `--case` 行中的管道符，并逐行确认表格保持两列。
- `.trellis/spec/backend/baseline-contract.md` 最初将“重复出现 --case”写为拒绝；实际三个入口使用标准 argparse，重复选项取最后一个值，仍只执行一个场景。已向主代理报告，主代理将矩阵改为未知值或逗号组合值拒绝，避免说明超出实现。

## 静态与入口验证

- 对 `scripts/` 全部 Python 文件执行 `ast.parse`：通过，无新增临时单测源码。
- 从 Git HEAD 读取旧脚本，比较五个迁移类的 AST：`AdvancedJMComicHarness`、`JMComicSpaceHarness`、`PageBudgetHarness`、`AdvancedCheck` 完全一致；`FullUAVHarness` 仅允许入口方法 `run_full` 改名为 `run_uav` 后完全一致。兼容 URL 常量矩阵也一致。
- 既有 `UAVHarness`、`BrowserCheck` 与两个 `SearchBatchCheck` 的 AST 均保持一致。`JMComicHarness` 仅一条日志断言中的历史文案从“漫画任务获取失败”更新为实际业务源码的“资源收集任务获取失败”，由实现代理在实跑发现后修正；其余方法逻辑保持一致。
- 受影响模块 `verify_jmcomic`、`verify_uav`、`verify_jmcomic_browser`、两个搜索多选模块导入通过；遍历 AST 未发现导入五个已删除模块的遗留引用。
- 三个合并入口的实际 `--help` 均退出 0 并展示 `--case`；实际 `--case core,advanced` 均退出 2，产生 invalid choice，未进入 Harness。
- 源码核对两个搜索多选入口已删除 `legacy` 对象调用和 `legacy_checks` 聚合，结果只统计本次 `check.assertions`；迁移后基础/高级独立类保留全部原方法。
- 活跃文档、spec、CI、脚本与工具配置中未发现五个删除入口的失效消费者。迁移表和历史验收中的旧名字有意保留，不能视为当前命令。
- `scripts/README.md`、根 README、`docs/baseline.md`、`docs/jmcomic.md` 的 29 处本地 Markdown 链接均存在；新增矩阵均为两列。
- 本任务文件 `git diff --check` 通过。

## 验证边界

主代理已执行本轮前端 `npm run build`（内含严格类型检查）并构建服务/worker；API、浏览器与 Go 检查分别由主代理和实现代理执行。本独立检查不重复这些重型命令，实际断言数、运行根和集成限制以任务总结中的本轮结果为准。

本检查未进行真实站点、Docker 或目标 NAS 验收，也不将离线协议样例与本地浏览器成绩解释为目标环境通过。检查时未发现需要修改业务源码的问题。

## 来源

- `prd.md`、`research/validation-inventory.md`、`research/validation-consumers.md`。
- `.trellis/spec/backend/baseline-contract.md`、`jmcomic-contract.md`、`uav-access-contract.md`。
- `scripts/verify_jmcomic.py`、`verify_jmcomic_browser.py`、`verify_uav.py`、两个搜索多选脚本及 Git HEAD 中对应迁移前脚本。
