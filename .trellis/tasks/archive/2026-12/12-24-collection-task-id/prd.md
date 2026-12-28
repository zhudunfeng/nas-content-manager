# 采集任务详情显示任务 ID

## Goal

在采集任务详情弹窗中明确显示服务端任务 ID，使用户在报告错误、查询日志和复现问题时可以提供稳定的任务标识。

## Requirements

- 采集任务详情的标题信息区域显示当前任务的任务 ID。
- 任务 ID 使用服务端返回的 `CollectionTask.id`，不生成、截断或改写。
- 任务 ID 在长字符串场景下仍可换行或选择复制，不造成详情弹窗横向溢出。
- 任务刷新、重试、取消和入库操作后，详情中继续显示当前任务的同一 ID。
- 保留现有详情状态、操作和处理记录行为。

## Acceptance Criteria

- [x] 打开任意采集任务详情可看到“任务 ID”及其完整值。
- [x] 任务 ID 来源于详情数据的 `task.id`，刷新后显示值不丢失。
- [x] 375px、768px、1024px 和 1440px 宽度下，任务 ID 不导致横向溢出。
- [x] 前端严格类型检查和生产构建通过。

本地隔离真实任务及浏览器共 24 项检查通过，含四宽度双主题、详情读取失败保留 ID 和恢复读取。证据及边界见 [verification.md](verification.md)。

## Definition of Done

- 按现有 Vue/TypeScript 约定完成实现，方法和字段保留中文注释要求。
- 完成必要的代码审查、类型检查和生产构建。
- 不新增持久化字段、接口字段或临时单元测试文件。

## Technical Approach

在 `web/src/components/CollectionTaskDialog.vue` 的现有任务标题信息区域加入任务 ID 文本，直接绑定 `task.id`，使用可换行的语义文本元素，复用现有 `field-hint` 样式以保持明暗主题和响应式布局一致。

## Decision (ADR-lite)

**Context**: 任务详情已有完整任务 DTO，服务端 ID 是错误调试和复现所需的稳定身份。

**Decision**: 仅在详情弹窗显示服务端任务 ID，不修改 API、列表投影或任务身份生成逻辑。

**Consequences**: 实现范围小、不会影响任务状态流转；用户需要手动选择或复制 ID，后续如有需求可再增加复制按钮。

## Out of Scope

- 修改采集任务 API、数据库 schema、任务 ID 生成逻辑或列表页展示。
- 追加日志查询自动跳转、复制按钮或任务搜索功能。
- 部署、提交或归档。

## Technical Notes

- 前端开发规范：[.trellis/spec/frontend/index.md](../../../../spec/frontend/index.md)
- 应用契约：[.trellis/spec/frontend/app-contract.md](../../../../spec/frontend/app-contract.md)
- 目标组件：[web/src/components/CollectionTaskDialog.vue](../../../web/src/components/CollectionTaskDialog.vue)
- 本地命令统一使用 `python -B scripts/project_env.py -- ...`。

