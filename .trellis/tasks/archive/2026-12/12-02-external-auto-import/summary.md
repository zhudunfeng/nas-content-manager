# 外部成品自动入库归档总结

归档日期：2026-12-02；原状态review，上级为`12-02-usability-automation`。

- 实际交付：显式完成根映射、稳定发现、只读登记、实际扫描覆盖、持久去重/恢复和目标失效阻塞。来源：[PRD](prd.md)、`internal/app/automation_import.go`、`internal/app/automation_api.go`、`AutoImportCenter.vue`。
- 可复用决策：默认60秒、至少两次成功稳定观察、默认不补历史；冻结原UUID/清单版本和映射授权身份，旧任务不读写新授权目标；接受任务不等于imported。长期规则：[自动化契约](../../../../spec/backend/automation-contract.md)。
- 约束与踩坑：根路径/真实身份、映射修订和授权代际同时校验；失败读取不建基线，未发布暂存仍拒绝。稳定size/mtime是明确完成目录的启发式，不能证明任意生产者已关闭文件，也不扩大独立媒体库扫描范围。
- 验证证据：[父任务最终验证](../12-02-usability-automation/research/final-validation.md)的稳定/变更/历史/漫画聚合/重新授权/重启/越界/目标删除专项和网页实际条目；本次未重跑。
- 未完成与下一步：真实外部生产者完成协议、NAS挂载/权限/磁盘故障和长期负载待验；以实际条目与恢复结果确认，不以外部任务完成或目录扫描结束代替。
