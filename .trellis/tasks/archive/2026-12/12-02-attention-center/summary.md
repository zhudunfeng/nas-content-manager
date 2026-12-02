# 统一需要处理入口归档总结

归档日期：2026-12-02；原状态review，上级为`12-02-usability-automation`。

- 实际交付：管理员统一异常列表、实体/原因去重、持久知悉、原实体跳转、修复恢复和复发重开。来源：[PRD](prd.md)、`internal/app/automation_attention.go`、`web/src/components/AttentionCenter.vue`。
- 可复用决策：需要处理是原权威事实的投影，知悉仅写知悉；完整事实读取成功后才解决缺失项，读取失败保留旧记录并报告stale。长期规则：[自动化契约](../../../../spec/backend/automation-contract.md)。
- 约束与踩坑：关联download/collection/job避免重复报告；前端隐藏管理入口仍需服务端权限，换号取消旧请求。不能把知悉当修复，不能从局部读取推断故障消失。
- 验证证据：[父任务最终验证](../12-02-usability-automation/research/final-validation.md)的专项去重/重启/恢复/权限及真实网页目录离线→知悉→跳转→修复恢复；本次未重跑。
- 未完成与下一步：离站通知、完整备份事件及长期故障策略尚未交付；接续既有事件路线并保留原事实归属，不另造执行状态机。
