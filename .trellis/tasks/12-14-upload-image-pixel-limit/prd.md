# 本地上传图片像素限制动态配置

## Goal

让管理员能在前端调整本地上传图片的解码像素预算，并由服务端在完整解码前执行；默认保持现有 8000 万像素限制，允许最高 4 亿像素，继续拒绝无效图片正文。

## Requirements

- 在“能力设置 → 本地上传”增加图片像素上限，默认 8000 万像素，可设置为 100–40000 万像素，步进 100 万像素。
- 图片与漫画散图共用当前上传图片正文校验；服务端读取最新已保存上限，并在完整解码前检查实际图像尺寸。
- 无效正文和超限图片仍返回清楚的中文错误，不得因扩展名或伪造图片头绕过完整解码验证。
- 设置与启用开关沿用同一管理员权限、版本比较、持久化、即时生效和未知结果原请求重试语义。
- 旧版设置文件及仍打开的旧前端请求在缺少像素字段时保留原像素上限，不得关闭上传或改变该预算。
- 更新本地上传 API 文档、上传契约、用户文档和可复现验收覆盖。

## Acceptance Criteria

- [x] 设置 GET 返回当前图片像素上限，设置 PUT 持久化并在重启后保留。
- [x] 前端将限制展示为万像素，校验并提示 100–40000 万边界，说明提高上限会增加解码内存占用；保存/冲突/未知结果沿用现有安全交互。
- [x] 把上限调低后，超出预算的有效图片和漫画散图均被拒绝；阈值以内且完整可解码的图片仍正常发布入库。
- [x] 伪造头、无效图片正文、超出配置上限的正文不会发布；失败文案反映实际配置值。
- [x] 越界值返回 400 且设置不变；匿名、普通成员、过期版本和相同请求重试遵循原权限及幂等边界。
- [x] 旧持久设置可读取为默认 8000 万像素；旧版只提交启用开关的请求不更改像素设置。
- [x] Go 测试及上传/设置隔离验证、前端构建通过。

## Definition of Done

- 更新后端设置 API、图片校验、前端设置卡片、类型、文档与相应真实隔离验证。
- 完成 Trellis check 与项目适用的 Go、Python 和前端构建验证；清理由本轮生成的单元测试类。
- 更新相关可执行规格；保留实现与验收证据及未完成边界。

## Technical Approach

- 将 `maxImagePixels` 加入 `/api/uploads/settings` DTO 和设置持久状态，默认 80,000,000，服务端允许范围 1,000,000–400,000,000。
- 对请求及持久状态中的新增字段做向后兼容：旧请求省略字段代表保持当前值；旧持久状态缺字段时迁移为默认值。新前端总是发送完整像素设置。
- 在 `uploadManager` 持有当前像素预算的并发安全快照，设置只有持久化成功后才更新；校验错误按生效上限生成。
- 前端继续使用原设置卡片和同一保存按钮，数值以万像素显示，复用版本、回执及重试冻结机制。

## Out of Scope

- 超出 4 亿像素或新增部署环境变量。
- 改变图片允许格式、32 MiB 正文限制、漫画 ZIP 预算、缩略图预算或其他图片处理模块的限制。
- 修改数据库 schema 或现有上传会话内容。

## Technical Notes

- 约束来源：`.trellis/spec/backend/upload-contract.md`、`.trellis/spec/backend/capability-settings-contract.md`、`.trellis/spec/frontend/app-contract.md`。
- 主要代码：`internal/app/upload_settings.go`、`internal/app/upload_validate.go`、`internal/app/upload_store.go`、`web/src/components/UploadSettingsCard.vue`、`web/src/uploads.ts`。
- 验收入口：`scripts/verify_upload_settings.py`、`scripts/verify_uploads.py`、`scripts/verify_uploads_browser.py`。
