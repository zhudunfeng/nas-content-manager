# 本地上传图片限制调整交付记录

## 当前实际交付

用户最新要求已替代此前默认 8000 万、最高 4 亿像素的动态配置需求：

- 图片、漫画散图和 CBZ 图片页在上传整理阶段不再调用 DecodeConfig 或 Decode，也不再校验图片宽高、像素数量或正文是否可完整解码。
- 采用前 512 字节签名识别与有界流式读取，保留扩展名匹配和单图 32 MiB 边界；CBZ 仍有解压长度、CRC、路径、页数及总量检查。
- 前端像素输入、默认值、范围提示、提交字段、服务端 GET 字段、像素常量及原子运行态已移除，启用开关继续按原管理员权限即时生效。
- 废弃 maxImagePixels 仅在旧输入和历史持久文件/回执中兼容保留，不检查原范围且不再影响上传。新保存省略顶层旧字段，历史回执保留原字段的存在性和值。
- API 文档、用户文档与后端/前端规格同步到当前契约。

## 当前可复用决策与约束

- 严格 JSON 实体删除字段前必须考虑历史持久文件及嵌套回执，否则升级可能把正常旧设置当作损坏文件而关闭上传。
- 废弃配置不再生效，仍需保留已接受完整请求的精确身份；同一 requestId 改变或省略旧字段继续返回 409，重放旧成功请求只返回当前快照。
- 上传准入与后续阅读、缩略图处理的边界独立。签名匹配但正文损坏的图片可以发布；发布和入库不保证浏览器显示成功。
- 验证漫画散图原字节需使用章节页面接口；散图章节按目录入库，不能将其当作单文件调用原文件接口。

## 当前验证证据

所有命令通过 `python -B scripts/project_env.py -- ...` 执行。证据目录保留验证器生成的原始时间戳。

- Go vet、Go test、Go build 与前端 build（包含 TypeScript 检查）通过；Go 当前包无单元测试文件，实际行为由下述真实集成验收覆盖。
- 服务产物：`.runtime/bin/nas-upload-no-image-limit.exe`；SHA256：`8adc69d7e44d9912009bd617b2a44736095859b81f8a64ef2a4c4912d57acbb5`。
- 设置 **78 项通过**：`.runtime/verify/upload-settings-20261221T041747787529Z-17f254/{result.json,assertions.json}`。覆盖响应字段清理、旧设置/旧回执跨重启、超出原范围旧输入不生效、完整意图冲突，以及权限、开关、持久化和恢复。
- 生命周期 **66 项通过**：`.runtime/verify/uploads-20261221T041916596347Z-e7a0cf/{result.json,assertions.json}`。含视频、漫画、小说、正常图片的原阅读链路；图片/散图/CBZ 允许正常 IHDR 但无像素正文、50 亿像素尺寸头和只有签名的损坏正文；实际发布、入库及原字节读取通过。格式伪装、PNG 改 JPG、CBZ CRC 损坏继续拒绝；图片和散图超过 32 MiB 的声明在传输前拒绝。
- 真实浏览器设置 **20 项通过**：`.runtime/verify/uploads-browser-20261221T041917998240Z-ca3277/{result.json,assertions.json}`。覆盖无像素控件/提交字段、开关保存/刷新、未知响应原请求重试、冲突重读、键盘交互、375/768/1024/1440 四宽度与双主题；人工查看 375 浅色及 1440 深色截图。
- 三份验收脚本的 Python 语法检查与 `git diff --check` 通过，Trellis 上下文文件校验通过；未生成临时单元测试类。
- 独立 Trellis check 已复核实现、规格、完整旧回执兼容和全部最终结果，未发现待修复问题；三个最终结果的服务产物摘要一致且清理成功，无须再次构建。

## 当前踩坑与失败证据

- 首次生命周期运行完成 48 项后，由于新验收把漫画目录条目当作单个图片调用原文件接口，字节核对失败。产品代码无须修改；脚本改为从漫画页面接口核对后，66 项全部通过。
- 失败证据保留在 `.runtime/verify/uploads-20261221T041747787255Z-4dbb3c/{result.json,assertions.json}`；不将此前通过项或失败结果冒充完整验收。

## 当前未完成事项与下一步

- 本地实现与验收已完成；未部署 NAS、执行真实巨型图片内存压力、断电或真实代理验收。50 亿像素夹具仅为小型图片头，不宣称可显示的真实巨型图片。
- 未执行 Git 提交或任务归档。后续如需发布需使用当前产物；归档前保留本记录与对应规格，归档使用 `--no-commit`。

## 当前来源路径

- PRD 与研究：`prd.md`、`research/remove-image-limit.md`。
- 实现：`internal/app/upload_validate.go`、`internal/app/upload_settings.go`、`internal/app/upload_config.go`、`internal/app/upload_store.go`、`web/src/uploads.ts`、`web/src/components/UploadSettingsCard.vue`。
- 验证：`scripts/verify_upload_settings.py`、`scripts/verify_uploads.py`、`scripts/verify_uploads_browser.py`。
- 文档/规格：`docs/api.md`、`docs/uploads.md`、`.trellis/spec/backend/upload-contract.md`、`.trellis/spec/backend/capability-settings-contract.md`、`.trellis/spec/frontend/app-contract.md`。

## 历史交付：像素动态配置（已被上述新要求替代）

以下记录仅说明上一版本的实际交付与证据，不能用来说明当前上传仍执行像素限制。

### 实际交付

- `/api/uploads/settings` 新增 `maxImagePixels`，默认 80,000,000；允许 1,000,000–400,000,000，按 1,000,000 递增。旧设置文件和旧版省略字段请求会沿用当前/默认 8000 万。
- `uploadManager` 在持久化成功后原子更新图片预算；图片和漫画散图在完整解码前共享实时预算，错误文案带当前万像素限制，并保留正文格式与 32 MiB 限制。
- 前端“能力设置 → 本地上传”可编辑万像素数值，支持默认 8000 万、最高 40000 万、边界提示、重启读取和未知结果原请求重试。
- API 文档、上传用户文档、后端/前端规格和隔离验证脚本已同步更新。

### 可复用决策

- 新字段使用可选指针兼容旧客户端；持久状态缺字段时在严格校验后迁移到默认值，不能把旧设置误判为损坏。
- 图片预算只在持久替换成功后写入并发安全快照，避免保存失败改变正在运行的解码限制。
- 解码前用除法比较宽高，避免恶意超大图片头导致像素乘法溢出。
- 上传设置仍归应用设置 API 所有，不扩展部署环境变量或宿主能力表单。

### 验证证据

- `python -B scripts/project_env.py -- go vet ./...`：通过。
- `python -B scripts/project_env.py -- go test ./...`：通过。
- `python -B scripts/project_env.py -- go build -o .runtime/bin/nas-upload-image-pixel-limit.exe ./cmd/nas`：通过。
- `python -B scripts/project_env.py -- npm --prefix web run build`：通过，包含 `vue-tsc`。
- `python -B scripts/project_env.py -- python -B scripts/verify_upload_settings.py --binary .runtime/bin/nas-upload-image-pixel-limit.exe`：78 项通过；覆盖默认、最高 4 亿、重启、旧格式、严格输入、权限和幂等。证据目录：`.runtime/verify/upload-settings-20261214T044923943990Z-dc9307`。
- `python -B scripts/project_env.py -- python -B scripts/verify_uploads.py --binary .runtime/bin/nas-upload-image-pixel-limit.exe --case media`：30 项通过；四类媒体和原阅读链路正常。证据目录：`.runtime/verify/uploads-20261214T044923947415Z-568312`。
- `python -B scripts/project_env.py -- python -B scripts/verify_uploads.py --binary .runtime/bin/nas-upload-image-pixel-limit.exe --case lifecycle`：56 项通过；动态降低到 100 万后，图片和漫画散图超限拒绝、阈值内 PNG 发布，停用和容量边界保持正确。证据目录：`.runtime/verify/uploads-20261214T045911775915Z-e948fe`。
- `python -B scripts/project_env.py -- python -B scripts/verify_uploads_browser.py --binary .runtime/bin/nas-upload-image-pixel-limit.exe --web-dir web/dist --case settings`：20 项通过；覆盖 375/768/1024/1440 两主题和保存重试。证据目录：`.runtime/verify/uploads-browser-20261214T044924289680Z-d9a111`。

### 边界与未完成事项

- 本轮只完成本地代码、隔离服务和浏览器验收；未部署或在真实 NAS 上执行生产上传、超大真实图片内存压力或断电恢复演练。
- 未执行 Git 提交；用户确认后按项目流程提交，再使用 `task.py archive ... --no-commit` 归档本任务。

### 来源路径

- 实现：`internal/app/upload_config.go`、`internal/app/upload_settings.go`、`internal/app/upload_store.go`、`internal/app/upload_json.go`、`internal/app/upload_validate.go`、`web/src/components/UploadSettingsCard.vue`、`web/src/uploads.ts`。
- 验证：`scripts/verify_upload_settings.py`、`scripts/verify_uploads.py`、`scripts/verify_uploads_browser.py`。
- 规格：`.trellis/spec/backend/upload-contract.md`、`.trellis/spec/backend/capability-settings-contract.md`、`.trellis/spec/frontend/app-contract.md`。
