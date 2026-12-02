# 订阅模板归档总结

归档日期：2026-12-02；原状态review，上级为`12-02-usability-automation`。

- 实际交付：SxxExx单集模板、高级规则、真实候选试运行和拒绝原因；明确授权后才自动获取。来源：[PRD](prd.md)、`internal/app/collection_rules.go`、`internal/app/collection_bt.go`、`CollectionSubscriptionDialog.vue`。
- 可复用决策：复用原RSS规则和文件门禁；题名及实际文件都须唯一同季集。首次历史基线、补历史授权、季包/多集简写/多发行/规则重叠分别解释。长期规则：[自动化契约](../../../../spec/backend/automation-contract.md)。
- 约束与踩坑：matched为关键词命中数，不是自动可执行数；验证夹具新增订阅会更新同key偏好，跨来源历史也会去重，不能为测试放宽CAS或去重。
- 验证证据：[父任务最终验证](../12-02-usability-automation/research/final-validation.md)的完整专项、网页真实保存/试运行和实际入库，夹具失败原因保留在实施记录；本次未重跑。
- 未完成与下一步：真实RSS/Peer传输、更多命名与缺集策略待单独验收和设计；保持人工处理歧义，不扩大自动授权。
