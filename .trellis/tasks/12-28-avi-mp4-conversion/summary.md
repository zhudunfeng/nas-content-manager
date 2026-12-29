# AVI 转 MP4 交付总结

## 实际交付

- 新上传的 AVI 在受管上传整理阶段转为 H.264/AAC MP4，发布目录只保留 MP4。
- 新增管理员接口 `POST /api/items/{id}/convert-mp4`，已有 AVI 在可写普通媒体根或本地上传根内同目录替换为 MP4。
- 转换使用持久任务、输出事实表、隐藏恢复文件和重启对账。成功后保留原 item ID，收藏、标签、合集、分集和进度继续关联。
- 更新上传、任务、媒体详情 UI，补充 API、上传文档和 schema16 结构验证。

## 可复用决策

- 上传分片账本与 MP4 发布事实分表保存，播放门禁只使用最终发布路径、大小和修改时间。
- 既有条目转换先验证输出，再把 AVI 移入隐藏恢复文件，随后移动 MP4、更新索引，最后删除恢复文件。
- 下载或采集任务管理的发布文件保持不可原地替换，普通根和本地上传根需要通过可写性探测。

## 踩坑与约束

- FFmpeg 失败可能留下不完整临时文件，失败路径必须按当前任务身份清理，暂存归属检查也必须识别该文件。
- schema16 的离线账号维护仍按既有安全边界拒绝，不能把当前头自动加入离线支持集合。
- `.codegraph/daemon.pid` 在代码图工具运行期间发生了预存在的 PID 变更，本任务未覆盖该文件。

## 验证证据

- `python -B scripts/project_env.py -- go test ./...` 通过。
- `python -B scripts/project_env.py -- go vet ./...` 通过。
- `python -B scripts/project_env.py -- npm --prefix web run build` 通过，包含 Vue 类型检查与 Vite 构建。
- `scripts/verify_uploads.py --case media` 通过 33 项，包含真实 AVI 自动转换、H.264 输出、仅 MP4 发布、已有 AVI 原地替换、item ID、收藏、标签和进度保留。
- `scripts/verify_uploads.py --case schema` 通过 16 项，包含 schema16 快照、迁移、冲突回滚和离线维护拒绝。

## 未完成事项和下一步

- 完整上传验收的既有大场景在边界 413 后出现 Windows 回环连接重置，专项 media/schema 验收已通过，需后续单独排查该环境级验证器行为。
- 下载编排验收在 qB 假服务阶段出现 `WinError 10054`，未作为 AVI 功能通过证据。
- 尚未执行真实 NAS、只读挂载、掉电窗口和移动浏览器验收。

## 来源路径

- `.trellis/tasks/12-28-avi-mp4-conversion/prd.md`
- `.trellis/tasks/12-28-avi-mp4-conversion/research/conversion-architecture.md`
- `internal/app/video_transcode.go`
- `internal/app/video_transcode_schema.go`
- `internal/app/upload_process.go`
- `internal/app/download_gate.go`
- `scripts/verify_uploads.py`

## 线上播放故障修复

- 原因是旧版手动转码把包含上传批次编号的库内路径写入批次发布账本，读取时再次拼接批次编号，导致成品已存在而原文件接口返回 404。
- 当前修复按批次保存成品路径。启动时核对历史成品的路径、文件版本和 SHA-256，事务修复账本并恢复原条目。原条目 ID 和 MP4 文件保留。
- `go test ./...`、`go vet ./...`、本地 Go 构建通过。隔离媒体验收 39 项和 schema 验收 16 项通过。
- 媒体验收 `.runtime/verify/uploads-20261229T091423116818Z-888a1c/result.json`，schema 验收 `.runtime/verify/uploads-20261229T091423065159Z-8d4fba/result.json`。
- 生产切换及受影响条目的在线验收待完成。生产发布入口见 [OCI NAS 发布手册](../../../docs/oci-nas-release-via-instabox.md)。
