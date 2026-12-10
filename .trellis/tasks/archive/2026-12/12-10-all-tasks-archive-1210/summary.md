# 全部任务归档维护总结

日期：2026-12-10（Asia/Shanghai）。本任务原状态 `planning`，负责归档整理和知识导航，不实施原任务的未完成业务。

## 实际交付

- 为原25项活动任务及维护自身建立完整归档批次，保留既有67项历史归档，已核验总量93项。
- 补齐 Simular Box 和 Huangguo 独立总结；其余任务已有总结继续保留，并汇入[本批26项回顾](../ARCHIVE-SUMMARY-2026-12-10.md)。更新[全项目入口](../../ARCHIVE-SUMMARY.md)、[93项索引](../../TASK-INDEX.md)及spec导航。
- 在首次移动前保存原状态、父子关系、原指针及来源文件SHA-256；批次快照分别保留原25项与包括维护自身的26项，见 `research/`。
- 修复归档导致的相对Markdown和仓库任务引用；冻结部署输入清单/原始快照保留历史路径，文件变更登记摘要。

## 可复用决策与约束

- 原25项为review21、in_progress3、planning1；Huangguo有生产交付但状态滞后，Simular只有计划。保留证据判断，不能把CLI自动写completed当作安装或验收通过。
- JMComic空间父子关系会被CLI改写，必须在第一项归档前整体快照。未闭合的父任务清单和真实任务重试仍留待后续。
- 原当前指针在新维护任务启动前保存；全部归档后无活动任务且当前指针清空。任务移动用Trellis CLI的 `--no-commit`，不改用户提交历史。
- 相对链接按来源/目标双向重算；仓库路径引用按映射替换。先记录已有缺失引用，再区分新断链、上游模板示例、远端/本地临时证据与不可随仓库保留的附件。
- 产品合同已在既有backend/frontend spec覆盖，复核后无新增业务规则需要重复；只补[归档指南](../../../../spec/guides/archive-retrospective-guide.md)的历史引用核验清单与索引导航。私有连接继续遵循[记录指南](../../../../spec/guides/private-connection-records-guide.md)。

## 验证证据

本次仅验证归档材料和文档，没有重跑Go、前端、浏览器、站点或NAS测试，没有新生成单元测试类。原业务通过数均标明历史日期、环境及来源。

- [原25项快照](research/pre-archive-inventory.json)：包括原HEAD `0c10796`、干净工作区、当前任务及原父子关系、文件摘要。
- [26项移动前快照](research/archive-input-inventory.json)：包括本次新增/修订文档后的移动输入；维护自身的审计文件按明示排除处理，避免自引用摘要。
- [最终核验](research/archive-verification.json)：任务数量、当前指针、逐文件保全、引用修复、JSON/JSONL和Git空白及私有记录检查。冻结清单的历史路径另行说明。

## 未完成事项和下一步

原任务的待办详见[本批后续清单](../ARCHIVE-SUMMARY-2026-12-10.md#未完成事项与建议下一步)：私网部署与Docker路由、BT/MoviePilot站点配置、原失败任务明确重试、Simular安装、真实NAS回收/播放器兼容容量，以及历史完整备份/通知等切片。

本轮不补做业务任务、生产下载或部署。用户审阅本次文档与移动后自行提交；没有自动暂存或提交。

## 最终核验结果

- Trellis CLI已顺序归档26项（原活动25项＋维护1项），历史67项保留，总归档93项；活动0项，当前任务指针清空。
- 移动输入246个文件及历史归档574个文件已按摘要核验，无材料丢失或未登记内容变化；43个文件的引用/文档修复有登记，其中修正4条原有项目断链。
- 本批26项Trellis上下文校验通过，全部93项均有PRD与总结导航；新总结关键链接全部可达，没有新增项目断链。
- 既有上游快照缺失附件24条、技能模板示例8条及代码示例误匹配1条分别保留；未修改冻结上游快照。
- Git空白、JSON/JSONL、私有连接工作区/暂存扫描通过；私有记录被忽略且未受跟踪。HEAD保持0c10796，无自动暂存或提交。
- 会话记录已通过Trellis写入 `.trellis/workspace/zdf/journal-1.md` 第23次会话；提交标记为未提交，没有虚构本轮提交。

完整结果以 [archive-verification.json](research/archive-verification.json) 和 [private-connection-audit.json](research/private-connection-audit.json) 为准。
