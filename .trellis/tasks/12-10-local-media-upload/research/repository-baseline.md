# 本地上传现状与代码依据

- Query：四类媒体的上传、存储、扫描、阅读与账号边界。
- Scope：仓库代码与现有 spec；只读检查，未运行行为验收。
- Date：2026-12-10。

## Findings

| 领域 | 已核实现状 | 来源 |
| --- | --- | --- |
| 技术栈 | Go 标准库 HTTP、SQLite、Vue 3 / strict TypeScript；未引入通用媒体上传服务 | `go.mod`、`web/package.json` |
| 上传入口 | 本地文件表单只用于最大 8 MiB 的 torrent；不上传媒体正文；新增媒体上传应使用独立领域 | `internal/app/downloads.go:262`、`web/src/components/AddDownloadDialog.vue:137`、`docs/api.md` |
| 请求限额 | 普通写请求限 64 KiB，只有精确 torrent / selection 路由放宽；分片路由须独立预算 | `internal/app/server.go:304` |
| 请求超时 | HTTP 服务默认 ReadTimeout 30 秒；8 MiB 分片在慢上行可能超过该值，必须单独设计受限读取时限 | `internal/app/server.go:138` |
| 写盘权限 | Compose 普通媒体默认 `MEDIA_ACCESS_MODE=ro`；上传前必须授权可写媒体目标，不可由应用擅自变更挂载 | `compose.yaml:14` |
| 可索引格式 | 视频 MP4/M4V/MKV/WebM/MOV/AVI/FLV/TS/M2TS/MPG/MPEG；图片 JPG/JPEG/PNG/GIF/WebP；漫画 CBZ 与图片目录；小说 TXT/EPUB | `internal/app/jobs.go:467`、`internal/app/jobs.go:476` |
| 漫画组织 | 每个有直接图片的目录成为一条漫画，递归中各章节目录独立；同目录页按自然序排列 | `internal/app/jobs.go:222`、`internal/app/readers.go:201` |
| 阅读限额 | CBZ 归档 2 GiB、解压总量 2 GiB、最多 10000 页、每页 32 MiB；TXT 最大 16 MiB；上传不可只校验总上传额度 | `internal/app/readers.go:23`、`internal/app/readers.go:93`、`internal/app/readers.go:159`、`internal/app/readers.go:369` |
| EPUB 安全 | 前端限制条目数 5000、单项解压 32 MiB、总解压 256 MiB，并验证 ZIP 结构与主动内容 | `web/src/epub-safety.ts:5`、`web/src/components/ReaderDialog.vue` |
| 成品发布 | 下载/收集已有持久化发布门禁，覆盖扫描、原文件、封面和漫画页；上传必须接入同一读取边界 | `internal/app/download_gate.go`、`internal/app/collection_import.go:34` |
| 入库事实 | 扫描完成不等于目标条目覆盖；已有按目标路径、大小、修改时间核对 itemIds 的模式 | `internal/app/collection_import.go:226`、`internal/app/collection_import.go:246` |
| 幂等扫描 | `UNIQUE(library_id,relative_path)` 保持条目与个人状态；不应直接复制一套 items 写入流程 | `internal/app/jobs.go:421`、`internal/app/libraries.go:341` |
| 家庭权限 | admin/viewer；viewer 无管理写入权；新路由默认管理员；真实 Cookie 与页账号绑定共同校验 | `.trellis/spec/backend/family-sharing-contract.md`、`web/src/api.ts:19`、`web/src/session.ts` |
| 合集语义 | 我的合集只组织个人已有 video/comic/image 条目；不等同上传批次，也不支持 novel 合集 | `.trellis/spec/backend/media-album-contract.md` |
| 数据库迁移 | 当前 head=10；新增持久化表须同时更新快照结构、完整性检查与离线账号维护的显式版本支持 | `internal/app/store.go:17`、`internal/app/backup_verify.go:149`、`internal/app/account_offline_store.go:51` |

## 查询方式与限制

- 优先使用现有 CodeGraph CLI 查询 `matchesType`、`comic`、`scanLibrary`，再定点读取源文件；索引中的行号部分过期，以上行号以当前源文件文本检索为准。
- 当前任务为规划，不修改代码、依赖或部署；没有实际上传性能、浏览器上传或目标 NAS 验收证据。
- CBZ 不应靠改扩展名支持任意 ZIP；PDF/CBR/RAR/7z、HEIC/SVG 不在现有可读范围。
- 文件上传的真实性校验是正文结构与内容预算，不应把扩展名、浏览器 MIME 或抽样指纹当完整性证据。
- 文件上传成功与浏览器具备对应视频编码解码能力是两个事实。

## Related specs

- `.trellis/spec/backend/runtime-contract.md`
- `.trellis/spec/backend/download-contract.md`
- `.trellis/spec/backend/collection-contract.md`
- `.trellis/spec/backend/family-sharing-contract.md`
- `.trellis/spec/backend/media-album-contract.md`
- `.trellis/spec/backend/recycle-contract.md`
- `.trellis/spec/frontend/app-contract.md`
- `.trellis/spec/guides/cross-layer-thinking-guide.md`
- `.trellis/spec/guides/code-reuse-thinking-guide.md`

## Caveats / Not Found

- 未发现可直接复用的浏览器大文件媒体上传会话、分片存储或断点恢复 API。
- 现有分片下载实现可复用账号隔离与有界传输理念；不能反向复用为服务端上传协议。
- 外部协议比较由 `research/chunk-upload-patterns.md` 记录，本文件不作外部协议事实断言。
