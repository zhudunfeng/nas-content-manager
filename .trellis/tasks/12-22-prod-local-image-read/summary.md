# 生产独立图片读取修复

- OCI 的数据卷 UUID、容器直接绑定和普通图片读取正常。两次相同 JPG 上传曾成功入库，随后在生成缩略图时都报告格式不支持。排查时原件和条目已不在原位，未能直接确认这两个原件的格式。之前的独立样本曾确认 JPG 后缀下存在 HEIC。
- 独立图片查看器现在按正文识别栅格格式。部署的 Docker 运行时可将支持的 HEIF 转为有边界的 JPEG 预览。原文件下载保持原字节、名称、鉴权和 Range；上传准入与漫画不变。
- `production-diagnosis.json` 是挂载和原始日志的只读证据。 `candidate.json` 是 OCI ARM64 隔离实测的 30 项上传和预览断言；使用真实生成的 HEIF、普通 JPEG、错后缀 PNG 和异常样本。 `browser.json` 本地实测错后缀 PNG 显示和重试。 `local-upload-regression/` 保存 30 项媒体流程断言。
- `rollout.json` 记录 SQLite 快照和实际运行程序摘要。ADUN003 通过 Compose 上线 `nas-content-manager:image-preview-7cdc7957d0e0`，其他 14 个容器未重建。 `public-final.json` 核对三个 HTTPS 域名同一版本的健康状态和每个域名的 44 项静态文件。
- 可复用决策：先用入库记录、只读挂载和实际文件证据区分预览与上传失败。预览使用授权文件的已打开句柄，并独立限制解码资源。参见 `internal/app/image_preview.go` 和 `.trellis/spec/backend/runtime-contract.md`。
- 未核对已移除的用户原件。没有复传生产测试媒体，缩略图及额外文件后缀支持不属于这次预览修复。生产切换备份包含 4 条已有外键异常。
