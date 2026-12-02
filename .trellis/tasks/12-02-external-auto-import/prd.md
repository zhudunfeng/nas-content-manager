# 外部成品自动入库

执行要求、共享设计与验收见父任务 `../12-02-usability-automation/prd.md`、`info.md`。本子任务跟踪该切片；实际交付证据统一记录于父任务验证报告，不能用状态代替验收。

实际交付：显式完成目录映射、默认60秒/至少两次稳定观察、默认不补抓历史、持久请求及实际扫描覆盖、重启去重、根身份/授权代际隔离和目标删除阻塞。来源：`internal/app/automation_import.go`、`internal/app/automation_api.go`、`web/src/components/AutoImportCenter.vue`。

验收：完整专项覆盖稳定/变更/基线/漫画聚合/重新授权/重启/越界与目标失效；网页明确保存映射后实际入库并能读取条目。证据见[父任务最终验证](../12-02-usability-automation/research/final-validation.md)。稳定观察是完成目录启发式，真实NAS/生产者协议仍待环境验收。状态review，不自动提交或归档。
