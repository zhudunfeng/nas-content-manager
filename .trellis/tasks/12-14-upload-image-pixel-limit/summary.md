# 本地上传图片像素限制动态配置交付记录

## 实际交付

- `/api/uploads/settings` 新增 `maxImagePixels`，默认 80,000,000；允许 1,000,000–400,000,000，按 1,000,000 递增。旧设置文件和旧版省略字段请求会沿用当前/默认 8000 万。
- `uploadManager` 在持久化成功后原子更新图片预算；图片和漫画散图在完整解码前共享实时预算，错误文案带当前万像素限制，并保留正文格式与 32 MiB 限制。
- 前端“能力设置 → 本地上传”可编辑万像素数值，支持默认 8000 万、最高 40000 万、边界提示、重启读取和未知结果原请求重试。
- API 文档、上传用户文档、后端/前端规格和隔离验证脚本已同步更新。

## 可复用决策

- 新字段使用可选指针兼容旧客户端；持久状态缺字段时在严格校验后迁移到默认值，不能把旧设置误判为损坏。
- 图片预算只在持久替换成功后写入并发安全快照，避免保存失败改变正在运行的解码限制。
- 解码前用除法比较宽高，避免恶意超大图片头导致像素乘法溢出。
- 上传设置仍归应用设置 API 所有，不扩展部署环境变量或宿主能力表单。

## 验证证据

- `python -B scripts/project_env.py -- go vet ./...`：通过。
- `python -B scripts/project_env.py -- go test ./...`：通过。
- `python -B scripts/project_env.py -- go build -o .runtime/bin/nas-upload-image-pixel-limit.exe ./cmd/nas`：通过。
- `python -B scripts/project_env.py -- npm --prefix web run build`：通过，包含 `vue-tsc`。
- `python -B scripts/project_env.py -- python -B scripts/verify_upload_settings.py --binary .runtime/bin/nas-upload-image-pixel-limit.exe`：78 项通过；覆盖默认、最高 4 亿、重启、旧格式、严格输入、权限和幂等。证据目录：`.runtime/verify/upload-settings-20261214T044923943990Z-dc9307`。
- `python -B scripts/project_env.py -- python -B scripts/verify_uploads.py --binary .runtime/bin/nas-upload-image-pixel-limit.exe --case media`：30 项通过；四类媒体和原阅读链路正常。证据目录：`.runtime/verify/uploads-20261214T044923947415Z-568312`。
- `python -B scripts/project_env.py -- python -B scripts/verify_uploads.py --binary .runtime/bin/nas-upload-image-pixel-limit.exe --case lifecycle`：56 项通过；动态降低到 100 万后，图片和漫画散图超限拒绝、阈值内 PNG 发布，停用和容量边界保持正确。证据目录：`.runtime/verify/uploads-20261214T045911775915Z-e948fe`。
- `python -B scripts/project_env.py -- python -B scripts/verify_uploads_browser.py --binary .runtime/bin/nas-upload-image-pixel-limit.exe --web-dir web/dist --case settings`：20 项通过；覆盖 375/768/1024/1440 两主题和保存重试。证据目录：`.runtime/verify/uploads-browser-20261214T044924289680Z-d9a111`。

## 边界与未完成事项

- 本轮只完成本地代码、隔离服务和浏览器验收；未部署或在真实 NAS 上执行生产上传、超大真实图片内存压力或断电恢复演练。
- 未执行 Git 提交；用户确认后按项目流程提交，再使用 `task.py archive ... --no-commit` 归档本任务。

## 来源路径

- 实现：`internal/app/upload_config.go`、`internal/app/upload_settings.go`、`internal/app/upload_store.go`、`internal/app/upload_json.go`、`internal/app/upload_validate.go`、`web/src/components/UploadSettingsCard.vue`、`web/src/uploads.ts`。
- 验证：`scripts/verify_upload_settings.py`、`scripts/verify_uploads.py`、`scripts/verify_uploads_browser.py`。
- 规格：`.trellis/spec/backend/upload-contract.md`、`.trellis/spec/backend/capability-settings-contract.md`、`.trellis/spec/frontend/app-contract.md`。
