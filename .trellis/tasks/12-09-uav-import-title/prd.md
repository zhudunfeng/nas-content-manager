# 修复 UAV 下载入库视频名称一致性

## Goal

UAV 插件下载并入库的视频，展示名称与插件获取并保存在任务中的视频名称保持一致。

## Requirements

- 追踪获取标题、预览、任务、发布和视频扫描的完整传递链路，修复名称丢失或被覆盖的原因。
- 展示标题与受控磁盘路径分离；保留现有下载、发布校验和文件路径。
- 重复扫描、入库重试和历史已发布视频可恢复正确标题，保留条目身份及用户状态。
- 仅修正可精确匹配已发布 UAV 视频的标题，不影响普通视频和其他来源。
- 遵守中文方法/字段/关键行注释、中文业务日志及类型约定。

## Acceptance Criteria

- [x] UAV 视频入库条目的 title 严格等于获取并持久化的合法任务 title。
- [x] 中文、标点与合法长标题完整保留，磁盘仍使用受控路径。
- [x] 重扫、重试与历史标题修正保持条目 ID、路径、收藏、标签、进度稳定。
- [x] 缺失标题、普通视频、未发布/变更版本/回收条目不被误更新。
- [x] 专项回归及相关质量检查通过，新建临时单元测试源执行后清除。

验收基于本机隔离应用、worker 与离线上游协议样例，详细结果见 `verification.md`。独立审查 34 个边界场景通过，报告见 `research/check-report.md`；真实上游站点与目标 NAS 部署尚未验收。

## Technical Approach

- 根因：获取、预览和持久任务的标题正确；worker 固定输出 `media.mp4`，扫描文件分支未传来源标题，最终以文件名 `media` 入库。
- 通用化已有 JMComic 来源标题门禁、索引 upsert 与同步机制，为 UAV/video 精确映射发布清单文件，保持 JMComic/comic 原行为。
- UAV 合法标题按既有 1200 UTF-8 字节预算保留原文，避免误用漫画的 512 字节预算或消息截断逻辑。
- 初次及重复扫描使用持久任务标题，已覆盖的入库重试和每轮最多 256 条的发布复核可原地纠正历史名称。
- 历史更新受库/路径/size/mtime/类型/回收状态和任务 revision/ready 约束，只修改标题及更新时间。

## Research References

- `research/title-flow.md`：CodeGraph 与当前源码定位、发布与版本边界、复用方案和回归建议。

## Out of Scope

- 不调整插件版本、网络策略、数据库结构或公开 API 字段。
- 不自动部署或修改生产实例，不批量重命名磁盘文件。

## Technical Notes

- 用户已明确要求修复名称并与获取名称一致；按该要求直接实施，无阻塞性需求问题。
- 会话原当前任务为 `12-09-trellis-private-connections`（review），本次建立独立修复任务，保留原任务。
- 本地命令继承 `scripts/project_env.py` 或 `scripts/project-env.ps1` 的项目内缓存/临时目录约束。
- 相关规范：backend/runtime-contract.md、collection-contract.md、uav-contract.md、download-contract.md。
