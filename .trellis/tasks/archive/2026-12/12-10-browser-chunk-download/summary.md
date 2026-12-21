# 浏览器大文件分片下载交付总结

## 实际交付

详情、阅读器/音乐及视频错误页共用本机原文件下载。达到64MiB且浏览器支持安全上下文保存接口时，按8MiB顺序Range读取并写盘，最多驻留一个片缓冲。提供真实已写字节进度、60秒请求期限、最多3次尝试、取消和全局状态；关闭阅读器后继续，账号切换和离页取消。小文件和能力不足场景使用原生附件下载。后端增加可选文件版本前置条件及原生下载账号绑定，不改变媒体权限或数据库结构。

来源：web/src/browser-download.ts、web/src/original-download.ts、web/src/components/OriginalDownloadButton.vue、web/src/components/OriginalDownloadStatus.vue、internal/app/media.go、docs/api.md。

## 可复用决策

- 保存选择器必须同步处于原始点击事件，HEAD在其后执行，避免浏览器丢失用户手势。
- 每片严格验证206、Content-Range、Content-Length、观察版本及实际有界正文；完成写盘才更新进度。磁盘错误与网络重试分离，防止重复写入。
- 临时可写流仅在所有分片及最终HEAD通过后关闭提交；取消和异常abort。账号代次隔离迟到网络/选择器结果，旧401不能退出新账号。
- 用mtime/size观察标识兼容既有弱ETag，明确同元数据改写限制。每次新快照的/api/backup不跨请求分片。

长期规则已写入[前端分片契约](../../../../spec/frontend/browser-download-contract.md)，并接入frontend/index.md、frontend/app-contract.md及backend/runtime-contract.md。

## 踩坑与约束

独立审查修复负UnixNano版本、紧凑状态实际文件名及最终HEAD后的取消检查。首次浏览器验收的wait表达式有误，修正验证器后完整复验通过；不能将此前25项局部通过当最终结果。系统保存对话框用真实OPFS句柄替代，不能据此声称系统picker验收；原生TXT下载确实经过浏览器下载管理器。

## 验证证据

后端64项、最终Edge38项、受控传输13场景分别通过；Go静态检查/编译、Vue类型/构建及脚本与上下文检查通过。具体命令、产物摘要及局限见[验证记录](verification.md)、[后端报告](research/backend-verification.md)、[浏览器报告](research/browser-verification.md)和[独立审查](research/check-report.md)。本任务临时文件清理记录为verification/cleanup.json；私密连接边界审计为verification/private-connection-audit.json。

## 未完成事项与下一步

授权范围内实现及本机验证完成，保留review供用户审阅提交，未自动部署或归档。真实NAS吞吐/磁盘、操作系统保存选择器及其他浏览器仍属于目标环境验收；HTTP不支持接口时采用原生回退。跨浏览器重启断点恢复不在本需求内。同大小且保留纳秒mtime的原地改写仍不可识别。

本次用户要求清理临时文件，已精确清理隔离验证数据及临时测试，保留复用脚本与精简证据。常规已有构建输出和其他任务更改保留。
