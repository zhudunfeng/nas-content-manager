# 浏览器大文件分片下载

## Goal

优化内容从浏览器下载到本机的体验，大文件采用有界分片请求与本地写入，降低内存占用并提高网络异常时的可靠性。

## What I already know

- 用户明确要求大文件使用分片下载。
- 项目使用 Vue 3、严格 TypeScript 和 Go HTTP 服务。
- 已完成下载入口、现有Range、会话保护及浏览器能力调研，沿用同源媒体接口和原生回退。

## Requirements

- 复用现有内容下载入口与权限校验。
- 大文件使用分片策略，避免整文件常驻内存。
- 提供进度反馈、取消与有界重试，妥善清理网络和文件资源。
- 小文件及不支持本地流式写入的浏览器保留可用下载路径。
- 统一详情、阅读器、音乐与视频错误页的原文件下载入口；下载在关闭阅读器后继续，账号切换/退出和离开页面时取消。

## Technical Approach

- 使用现有 `/api/items/{id}/file`；达到 64 MiB 的内容且安全上下文支持 `showSaveFilePicker` 时，点击同步调用文件选择器，使用顺序 8 MiB Range 分片及随机位置写盘；同时最多一个本机下载。
- 每片在 60 秒请求期限内最多尝试 3 次，重试间隔 0.5/1 秒；严格限制读取字节且确认响应结束，成功写入后才推进进度。
- HEAD 获取实际 Content-Length、Accept-Ranges 和 `X-Qiku-File-Version`（mtime 纳秒和 size 的观察标识），每片传入相同版本并检查返回206、范围和长度、版本；异常立即 abort 临时写入。
- 服务端可选版本不匹配返回409，保留原弱 ETag，不将元数据摘要视为强字节哈希；不能检测同大小且刻意保留 mtime 的原地修改。
- 原生回退 `/file?download=1&downloadUserId=<公开账号编号>` 强制附件并检查账号绑定；HTTP/Firefox/Safari 等不支持分片写盘时明确说明由浏览器下载管理。
- 不对每次新建快照的 `/api/backup` 使用跨请求分片。
- 全局任务状态在详情/阅读器和主页面显示，取消不提交部分结果；不把整文件拼接为 Blob。
- 使用现有语义主题、SVG 与按钮，进度有可访问标签和明确取消；应用 `ui-ux-pro-max` 的 Progress Indicators 指引。

## Decision

用户已明确要求实现分片下载，按现有同源 API 与有界流式规则执行。无需引入下载依赖或新增后端下载会话；浏览器能力不足时使用可靠原生下载回退。

## Acceptance Criteria

- [x] 大文件按字节范围发起请求，落盘结果与源文件一致。
- [x] 覆盖失败重试、取消、服务端 Range 异常及文件变化等边界。
- [x] TypeScript 检查、前端构建及相关后端检查通过。
- [x] 所有临时生成的单元测试文件在验证后移除，保留验证记录。

## Out of Scope

- 跨浏览器重启的持久化断点恢复。
- BT/采集任务的远程下载引擎优化。
- 远程部署。

## Technical Notes

- 命令通过 `python -B scripts/project_env.py --` 运行。
- 遵守 `.trellis/spec/frontend/app-contract.md`、后端运行与下载契约。
- 已有工作区含任务归档和文档改动，本次只调整当前需求相关文件。

## Research References

- `research/browser-download.md`：代码与浏览器接口研究。
- `verification.md`：最终验证范围、证据及清理记录。
- `summary.md`：实际交付、可复用决策与后续验收边界。
