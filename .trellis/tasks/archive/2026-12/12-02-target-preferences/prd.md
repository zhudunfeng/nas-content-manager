# 记住入库目标

执行要求、共享设计与验收见父任务 `../12-02-usability-automation/prd.md`、`info.md`。本子任务跟踪该切片；实际交付证据统一记录于父任务验证报告，不能用状态代替验收。

实际交付：按账号/来源/方式/类型保存有效目标，实际路径和类型校验，原请求CAS及已受理计划冻结，首次建库/已有库绑定真实编号，删库失效。来源：`internal/app/automation_targets.go`、`internal/app/download_import.go`、`web/src/components/CollectionTargetFields.vue`、`web/src/components/AddDownloadDialog.vue`。

验收：完整专项的路径/类型/重放/并发/删除、网页真实目标建议通过；最后直接BT已有库归一化与实际入库通过6项定向回归。证据及SHA见[父任务最终验证](../12-02-usability-automation/research/final-validation.md)。状态review，不自动提交或归档。
