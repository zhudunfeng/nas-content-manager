# 统一能力设置

执行要求、共享设计与验收见父任务 `../12-02-usability-automation/prd.md`、`info.md`。本子任务跟踪该切片；实际交付证据统一记录于父任务验证报告，不能用状态代替验收。

实际交付：管理员能力页面、`/api/capabilities` 与类型化桌面配置桥，明确保存/生效/覆盖/就绪，私密修订落盘及响应后应用。来源：`web/src/components/CapabilitySettings.vue`、`internal/app/capability.go`、`internal/desktop/capability_config.go`。

验收：真实Windows桌面19项及网页检测/字段补丁/未知响应场景通过。结果、产物与范围见[父任务最终验证](../12-02-usability-automation/research/final-validation.md)；CLI/Docker配置所有权只读，真实目标环境待验。状态review，不自动提交或归档。
