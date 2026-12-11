# 精确清理安全审查

- 日期：2026-12-11（Asia/Shanghai）。
- 范围：只读审查 `cleanup.ps1`、`cleanup-plan.json`、PRD、上下文和本轮维护规范；未执行删除、安装或全量构建。

## Findings

未发现阻塞本次精确清理的问题。未修改被审查脚本或计划。

- 清单为 49,617 个不同的相对文件路径，合计 64,897,178,611 字节；11 个大媒体均为生成协议样本的精确名称。
- 清单未包含 `tools/`、`go/pkg/`、`go/bin/`、`python/jmcomic-verify/`、`playwright/`、`releases/`、`verify/s0323-draft-pause/`、最新专项程序目录及保留的四个常规/冻结入口。
- 删除前使用规范化绝对路径和带目录分隔符的根前缀限制在仓库 `.runtime/` 内；从盘符根逐级拒绝重解析点。每个文件核对大小与纳秒修改时间后独立 `Remove-Item -LiteralPath`，没有递归删除；目录仅在枚举为空后删除，因此新增文件可阻止目录移除。
- 活动进程门禁在删除循环之前执行，发现相关进程则整体停止；脚本不终止用户进程。门禁涵盖项目绝对路径及典型编译/媒体进程名称，执行期间仍须避免启动新构建。
- 实测三个二进制的 Python `st_mtime_ns` 与 PowerShell `.Ticks` 到 Unix 纳秒换算及 JSON `Int64` 读回逐一相等，没有发现浮点精度截断。
- 原报告、数据库、实际媒体、唯一草稿和完整运行材料按清单排除；删除生成样本和历史程序后，原报告只证明历史执行，不能当成清理后的产品重测。

## Verification

- PowerShell 7 `Parser.ParseFile`：通过，0 个解析错误。
- Windows PowerShell 5.1 `Parser.ParseFile`：通过。
- 精确清单重复路径、保护目录及常规入口断言：通过。
- 本轮两份文档 `git diff --check`：通过；Git 仅提示既有 CRLF 转换策略。
- 生产 lint/typecheck/业务测试：不适用，本轮没有生产代码修改；未全量重建，避免重新填充缓存。
- 删除后还需主代理验证保留文件摘要、清理失败/跳过清单、目录统计、卷空闲空间和环境初始化；本审查不冒充执行结果。

## Sources

- 一次性 `cleanup.ps1` 已执行并移除；冻结计划保存在 `.runtime/verify/runtime-slim-20261211-manifest.json.gz` 的 `cleanup-plan.json`，归档身份见 `../manifest-archive.json`。
- 执行后的摘要核对、清单缺失核对与工具冒烟记录见 `../retained-verification.json`、`../final-check.json`、`../smoke-checks.json`；这些是主代理实际执行结果，本文件前述审查仍为执行前审查。
- `../prd.md`
- `cleanup-boundaries.md`
- `.trellis/spec/backend/cross-platform-contract.md` 的 Development cache maintenance。
