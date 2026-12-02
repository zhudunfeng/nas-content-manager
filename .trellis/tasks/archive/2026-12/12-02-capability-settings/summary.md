# 统一能力设置归档总结

归档日期：2026-12-02；原状态review，上级为`12-02-usability-automation`。

- 实际交付：管理员能力页、类型化API/桌面桥、私密保存、明确应用和真实检测。来源：[PRD](prd.md)、`internal/app/capability.go`、`internal/desktop/capability_config.go`、`web/src/components/CapabilitySettings.vue`。
- 可复用决策：保存、生效、覆盖和就绪分开；不可变私密修订最后原子选择，响应发送后才串行应用；未知响应保留原UUID与完整请求。长期规则：[能力设置契约](../../../../spec/backend/capability-settings-contract.md)，无需新增重复spec。
- 约束与踩坑：CLI/Docker如实显示部署所有权；秘密不回显。浏览器使用独立静态资产，避免并发构建改变受测页面；保存配置不代表真实连接可用。
- 验证证据：[父任务最终验证](../12-02-usability-automation/research/final-validation.md)的原生19项及网页检测/未知响应/权限场景；属于2026-12-02本地历史结果，受控qB/Torznab不证明生产连接。本次未重跑。
- 未完成与下一步：普通用户干净Windows、真实服务、NAS/Linux/Docker运行需目标验收；按现有集成脚本补证据，未扩展系统安装或另一执行器。
