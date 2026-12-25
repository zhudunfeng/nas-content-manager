# 采集任务详情显示任务 ID

## 实际交付

详情标题区域新增“任务 ID”，直接展示完整 `task.id`，可选中复制，沿用明暗主题与窄屏换行样式。读取详情失败时原快照中的 ID 继续可见。来源：`web/src/components/CollectionTaskDialog.vue:221`、[PRD](prd.md)。

## 可复用决策

使用服务端已有稳定 ID，不引入展示 ID 或修改任务生命周期。展示依赖现有 `field-hint` 与 `collection-callout` 的 `overflow-wrap:anywhere`。长期约定已回写 `.trellis/spec/frontend/app-contract.md`。

## 踩坑与约束

此处的任务 ID 与漫画编号、关联下载编号、请求追踪 ID 语义不同，绑定字段固定为 `CollectionTask.id`。没有新增方法、实体字段或配置。选择复制为原生文本操作，未增加复制按钮。

## 验证证据

前端类型检查与生产构建通过；隔离真实 Go 应用、SQLite、本地 TXT 登记及 Edge 共 24 项检查通过，覆盖四宽度双主题、读取失败/恢复、选择文本、Escape 焦点及无未处理异常。详情 503 为受控展示场景。来源：[验证记录](verification.md)、[独立审查](research/check-report.md)、`.runtime/verify/collection-task-id-20261224T224459/result.json`。

## 未完成与下一步

本地实现完成，任务保持 review，未提交、部署或归档。后续如需上线，可按项目既有部署流程交付；目标 NAS 与实体移动设备未验收。
