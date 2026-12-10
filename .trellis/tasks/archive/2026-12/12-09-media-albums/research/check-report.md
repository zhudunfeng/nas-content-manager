# 独立质量审查

审查对象：本任务 PRD、Go 合集/迁移/媒体分页/权限/快照/离线维护，以及 Vue 合集页、详情归属选择和原阅读器接入。审查由独立 `trellis-check` 代理执行，主任务另外执行真实应用和浏览器验收。

## 发现与修复

- `web/src/albums.ts` 初始名称检查接受内部控制字符，后端 `cleanMediaAlbumName` 会拒绝，导致按钮可提交必然失败的输入。已统一拒绝 C0/C1 控制字符，保留 Unicode 码点计数、中文、首尾裁剪和 80 个表情边界。
- 未发现未解决的业务正确性问题。已检查本人所有权（含管理员不能管理他人合集）、事务内实时会话与 ACL、回收隐藏、schema10 原子迁移和精确结构探针、快照与离线支持，以及请求取消、代次隔离、未知结果核对和图片当前页上下文。

## 审查检查

- `go vet ./...`、`go test ./...`、Vue 严格类型检查、Vite 生产构建及 `git diff --check` 通过；清源后的 Go test 只计编译证据。
- 直接执行共享名称校验的 11 项边界断言，覆盖中文、裁剪、空白、80/81 字符、表情、NUL、换行、DEL 和 C1。
- 后端实现代理另执行 4 项临时行为专项：名称矩阵、schema9 迁移对象冲突完整回滚、两张新表各自的普通/隐藏字段反例，以及真实路由并发从 199 到 200 的容量边界。全部通过，临时测试源已清除。
- 真实 HTTP、SQLite、原始媒体、浏览器和回归证据由主任务记录在 [verification.md](../verification.md)，不将临时检查代替应用验收。

来源：[PRD](../prd.md)、[架构研究](architecture.md)、`internal/app/media_album_*.go`、`web/src/albums.ts`、`web/src/components/MediaAlbums.vue`、`web/src/components/ItemAlbumPicker.vue`。本次未验证真实 NAS/Linux 部署。
