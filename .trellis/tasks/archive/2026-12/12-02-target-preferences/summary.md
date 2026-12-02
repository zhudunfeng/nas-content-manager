# 记住入库目标归档总结

归档日期：2026-12-02；原状态review，上级为`12-02-usability-automation`。

- 实际交付：账号/来源/方式/类型偏好持久化，实际路径/类型校验及网页目标建议。来源：[PRD](prd.md)、`internal/app/automation_targets.go`、`internal/app/download_import.go`、`CollectionTargetFields.vue`与`AddDownloadDialog.vue`。
- 可复用决策：新偏好只建议新意图；首次建库和已有库复用均绑定原请求的真实库编号，CAS保护后来选择；`libraryId>0`清除建库授权，删除库不能复活历史授权。长期规则：[自动化契约](../../../../spec/backend/automation-contract.md)。
- 约束与踩坑：register按实际子目录而非宽根校验；迟到建议不得覆盖手选或冻结提交。Vue默认启用的可选Boolean需显式true默认，必须核对真实网页是否发出偏好请求。
- 验证证据：[父任务最终验证](../12-02-usability-automation/research/final-validation.md)的完整53项、网页及最后直接BT6项定向回归；6项与最终主程序同SHA，其他轮次不冒称同产物重跑。本次只归档，没有重跑。
- 未完成与下一步：目标NAS路径、挂载和权限待验；保持目标失效要求新选择，后续重试不改变已受理任务。
