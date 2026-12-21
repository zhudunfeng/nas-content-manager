# 取消本地上传图片正文解码和像素限制

## Goal

按用户 2026-12-14 的最新调整，取消本地图片上传触发“图片正文无效或超过40000万像素限制”的正文解码及像素数量限制，同时移除此前增加的前端动态配置。此前默认 8000 万、最高 4 亿像素的要求已被本次要求替代，历史交付证据保留在 summary.md。

## Requirements

- 图片、漫画散图和 CBZ 图片页共用的上传校验不再调用图像尺寸探测或完整解码，也不再执行像素数量上限。
- 保留允许扩展名与轻量文件签名的一致性校验、32 MiB 图片正文预算及漫画 ZIP 路径、解压长度、CRC、页数和总量边界。
- 从“能力设置 → 本地上传”、当前响应 DTO 和新前端保存请求中移除 maxImagePixels；上传启用开关继续独立即时保存。
- 已有带 maxImagePixels 的持久文件及历史幂等回执仍能正常加载，旧版页面携带该字段的请求兼容接受且不产生像素限制；同一请求编号的完整意图比较继续有效。
- 保持管理员权限、版本比较、持久化、未知结果原请求重试及上传开关门禁。
- 同步更新 API 文档、用户文档、长期规格和可复现验收。

## Acceptance Criteria

- [x] 实际本地图片、漫画散图和 CBZ 上传不因像素数量或缺少可解码正文被拒绝；覆盖大尺寸图片头与损坏正文的明确夹具。
- [x] 轻量格式不匹配、图片超出 32 MiB 和损坏压缩包仍拒绝；标准图片仍可发布、入库和读取。
- [x] 前端不再显示像素限制控件，设置 GET 不含 maxImagePixels，新前端 PUT 仅发送开关、版本和请求编号。
- [x] 历史带像素字段的设置跨重启正常读取；旧请求可接受并精确重试，改意图仍 409；新版保存后不会恢复任何像素限制。
- [x] 上传设置、生命周期、媒体、真实浏览器验证及 Go 检查、前端构建通过。

## Definition of Done

- 更新代码、验收脚本与文档，通过项目适用检查。
- 更新任务交付记录并区分历史证据和本次实际结果，不自动提交或归档。
- 不新增遗留临时单元测试类，所有构建和验证由 project_env.py 限定到 .runtime。

## Technical Approach

- 用有界文件签名检查替代上传图片 DecodeConfig/Decode 调用，避免上传整理阶段分配解码后的整图内存。
- 移除像素常量、有效性检查及原子运行态；废弃字段仅作为有中文说明的兼容输入和历史文件形状保留。
- 不忽略历史回执中该字段的存在性和值，维持完整原请求幂等语义。
- 原上传设置卡片只保留启用开关与已有保存、冲突和未知结果恢复交互。

## Decision

- 用户本次指令已明确替代此前像素配置需求，直接按其授权实施，无新增产品决策。
- 图片正文可能无法由原阅读器或缩略图处理器识别；上传发布不再替阅读能力作保证，其他模块的资源边界保持原契约。

## Out of Scope

- 放宽图片大小、上传分片、压缩包或路径边界，增加图片格式或变更其他模块的图片处理限制。
- 数据库迁移、部署、Git 提交或任务归档。

## Research References

- [移除上传图片限制研究](research/remove-image-limit.md) — 触发链路、旧设置/回执兼容、保留边界及验收入口。

## Technical Notes

- 规格：`.trellis/spec/backend/upload-contract.md`、`.trellis/spec/backend/capability-settings-contract.md`、`.trellis/spec/frontend/app-contract.md`。
- 代码：`internal/app/upload_validate.go`、`internal/app/upload_settings.go`、`internal/app/upload_config.go`、`internal/app/upload_store.go`、`web/src/uploads.ts`、`web/src/components/UploadSettingsCard.vue`。
- 验收：`scripts/verify_upload_settings.py`、`scripts/verify_uploads.py`、`scripts/verify_uploads_browser.py`。
