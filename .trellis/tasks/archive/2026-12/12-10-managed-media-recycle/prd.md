# 修复引擎管理媒体无法移入回收站

## Goal

修复媒体库内容点击“移入回收站”时出现“该内容由下载或采集引擎管理，不能从媒体库删除”的问题，使已完成并发布入库的内容能够进入现有回收、恢复及清理流程。

## Requirements

- 追踪该错误的路径校验与下载、采集发布归属，修正对已发布媒体的错误拦截。
- 保留管理员权限、未发布/进行中内容、路径越界、链接、挂载点、重叠索引及受保护目录的校验。
- 验证回收后扫描不会重新显示、原阅读入口不可访问，恢复后重新可见。
- 本地命令通过 `python -B scripts/project_env.py -- ...` 运行；新增临时单元测试完成后清除。

## Acceptance Criteria

- [x] 已发布的下载/采集媒体可以移入回收站并恢复。
- [x] 未发布目录及其他安全边界继续受到保护；活动 BT 引擎重校验维持原有冻结保护。
- [x] 相关回归、Go 静态检查/测试/构建通过，必要的文档及规范更新完成；证据见 `acceptance.md`、`verification.json`。

## Technical Notes

- 错误定义及拦截位于 `internal/app/recycle_paths.go` 的 `recycleLocation`。
- 已有独立部署任务 `.trellis/tasks/archive/2026-12/12-10-instabox-latest-deploy-1210-r2`，本任务不覆盖其工作记录与未提交改动。
- 用户明确要求修复当前错误，按现有回收站行为收敛范围，无需新增产品选项。
- 研究证据：`research/publication-and-recycle.md`。仅放开目录会导致后台撤销整批发布，采用采集文件 `removed` 事实与已完成下载 `media_remove` 操作账本，并与回收意图同事务更新任务修订号；恢复撤销标记、永久清理保留标记。
- Compose 采集/下载卷保持默认只读，分别提供 `COLLECTION_ACCESS_MODE`、`DOWNLOAD_ACCESS_MODE` 显式启用可写挂载；不修改真实部署环境。
- 隔离验证不包含真实 qB 主动重校验、NAS/Linux 挂载或断电场景；不向引擎发送删除/停止命令。

## Out of Scope

- 修改下载或采集引擎本身的删除接口、停止任务或删除种子。
- 自动部署、提交或归档任务。
