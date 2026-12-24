# 本地上传图片封面修复交付

- 实际交付：列表和详情继续使用原 `coverUrl`。无缓存的独立图片按真实栅格格式显示，HEIF 使用与大图相同的受限解码器返回小尺寸 JPEG。已有条目无需重传或重建索引；原件字节、名称、访问权限和上传策略不变。浏览器无法解码时详情显示占位提示，切换条目后不继承错误。实现见 `internal/app/cache.go`、`internal/app/image_preview.go`、`web/src/App.vue`。
- 可复用决策：优先读取现有衍生 JPEG，缓存遗漏不应误判为原件无法显示。共享后缀无关的格式识别，但保留大图、封面、附件三种独立输出。缓存与原件的大小和纳秒 mtime 匹配才发布；封面流量不耗用视频及下载连接额度。变更规则见 `.trellis/spec/backend/runtime-contract.md`、`.trellis/spec/frontend/app-contract.md`。
- 验证：`oci-baseline.json` 用生产同镜像的独立容器复现；`oci-candidate.json` 的 83 项断言来自 OCI ARM64 候选后端，实际验证了双 HEIF、冷缓存并发、Range/HEAD、JPEG 尺寸、回收及原件。`browser.json` 是 Windows 的真实隔离浏览器记录，四档宽度、两种主题实际解码同一原件并验证损坏图切换；`upload-regression.json` 是原有四类媒体脚本的 30 项结果。项目的 Go build/vet/test 及 npm build 已通过；Go 测试命令主要做编译，行为由上述隔离验收证实。
- 验收边界：开发阶段后端候选经 Docker 实际验收，前端经本地真实浏览器验收。后续完整镜像已单独构建、验收并部署，见 [ADUN003 发布记录](../12-23-nas-image-cover-rollout/summary.md)。未提交、未归档。
