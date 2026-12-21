# Research: 本地图片上传后缀与正文格式验证

- Query: 定位需要移除的一致性校验、共享调用范围、下游索引读取与回归修改点。
- Scope: internal
- Date: 2026-12-14（会话客户端日期；任务目录沿用已创建名称）

## Findings

### 验证位置与调用范围

- `internal/app/upload_validate.go:23`的`validateUploadImage(reader io.Reader, name string) error`读取最多512字节前缀，并于`:31–35`使用后缀到MIME的映射与`http.DetectContentType`严格相等比较；这是“图片扩展名与实际格式不一致”的唯一代码来源。
- 同文件`:199–200`由`validateFile`统一调用，覆盖独立图片和漫画散图；`:88`由`validateUploadCBZ`调用，覆盖CBZ中的图片页。直接修改共享函数会同时影响这三类图片正文的准入。
- 函数目前使用`io.LimitReader(reader, maxPageBytes+1)`与有界缓冲读尽正文；去除嗅探后仍应读尽至上界，以保留不可读与超过32MiB失败。CBZ的CRC错误可能在末尾读出，不能只返回成功或只检查文件头。
- `validateUploadCBZ`的页实际解压长度比较、关闭错误处理与页数/归档预算来自既有逻辑，必须保留。`internal/app/readers.go:159–196`的`archivePages`负责安全路径、允许后缀、压缩比、页数、加密与总量边界。

### 后缀白名单与后续链路

- `internal/app/upload_store.go:125`的`uploadFileLimit`通过`matchesType`/`isImage`在清单阶段保留JPG/JPEG/PNG/GIF/WebP后缀与32MiB预算；`internal/app/jobs.go:473–486`实现该后缀映射。无需增加HEIC后缀来满足“HEIC正文、JPG文件名”的本次需求。
- `internal/app/jobs.go:309–318`扫描按文件后缀登记条目；`indexItem`登记原始文件元数据并安排独立enrich任务，不会再验证正文与后缀一致性。漫画目录按`isImage`聚合为章节。故取消上传嗅探可完成发布与索引，无需修改数据库或扫描器。
- `internal/app/media.go:81–97`的原文件接口发送既有MIME并流式返回原字节；`internal/app/readers.go:319–365`的漫画页面接口按文件名MIME返回有界原字节，均没有相同签名一致性阻断。
- `internal/app/cache.go:170–184`仍独立使用`image.DecodeConfig`/`image.Decode`及缩略图像素预算。去除准入不等于增加HEIC解码或浏览器显示支持，且文件的MIME仍按后缀决定；本轮不应承诺HEIC正常预览。

### 回归及说明调整位置

- `scripts/verify_uploads.py:662–670`的`verify_failure_lifecycle`把伪装PNG和格式不匹配JPG作为必须失败的正文，放宽后须移出失败集，改为真实上传成功并逐字节回读的正向场景。
- `scripts/verify_uploads.py:761`的`verify_unrestricted_image_upload`已覆盖图片、散图、CBZ无尺寸/解码限制，适合增加PNG正文/JPG后缀、HEIC前缀/JPG后缀及无签名正文夹具；CBZ页也应包含不一致正文，并核对页面原字节。
- 同脚本`:683–700`的损坏CBZ CRC失败用例应保留；`:805–811`的清单超过32MiB拒绝应保留。必要时以临时Go测试验证实际读取超限与reader返回错误，并按项目要求执行后清除新单元测试文件。
- 生命周期回归可用`--case lifecycle`，脚本参数位于`:945–952`；当前脚本已引用`verify_schema.CURRENT_SCHEMA_VERSION`，不再沿用历史硬编码schema12的假设。
- `docs/uploads.md:46`、`.trellis/spec/backend/upload-contract.md`中多个位置仍声称文件签名一致性，应一并更新为仅允许后缀与字节/传输/归档边界。说明允许接受不一致正文、原字节不转码、显示能力仍由下游决定；避免声称新增HEIC格式支持。

### 相关规范

- `.trellis/workflow.md`：Trellis任务、独立实现/检查、验证证据与无自动提交。
- `.trellis/spec/backend/upload-contract.md`：上传准入、分片、发布门禁和重试契约。
- `.trellis/tasks/12-21-upload-image-extension-relax/prd.md`：本轮明确范围与验收。

## External References

无需外部依赖或协议选型；本轮仅根据现有Go标准库调用与仓库实现调查，未浏览外部资料。

## Caveats / Not Found

- Codegraph MCP在主会话已返回`Transport closed`，使用`rg`后备。PowerShell对传入`internal/app/upload*`这样的路径不会展开给rg，需使用目录加`-g 'upload*.go'`。
- 本研究未访问生产、未改代码或spec、未执行上传或部署。
- 移除共享函数的嗅探会允许任意正文配受支持的图片后缀；这是本轮移除格式一致性准入的直接结果。原有后缀白名单、响应MIME及读取器行为仍保持，应在实现/验收中明确记录。
