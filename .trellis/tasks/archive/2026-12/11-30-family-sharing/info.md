# 家庭共享技术边界

## 已冻结决策

- 角色为 `admin` / `viewer`。管理员可管理全部库和家庭账号；只读成员可消费授权内容，并维护自己的收藏、标签与进度。
- `User` 输出 `{id,username,role}`。管理员用户列表每项另含 `disabled:boolean,libraryIds:number[],revision:number`；空库数组明确表示成员无权限。
- `GET /api/users` → `{users:ManagedUser[]}`。
- `POST /api/users` 接收 `{username,password,role,libraryIds}` → 201 `{user:ManagedUser}`。
- `PATCH /api/users/{id}` 接收完整 `{username,role,disabled,libraryIds,revision}` → 200 `{user:ManagedUser}`。
- `POST /api/users/{id}/password` 接收 `{newPassword,revision}` → 200 `{user:ManagedUser}`。
- 所有管理写操作在短事务内重新核对真实会话和管理员角色；bcrypt 不占事务。目标账号资料、权限、角色、启停或密码变更递增 `auth_revision` 并撤销目标全部会话；冲突返回 409，前端不得自动重放。
- 原管理员 ID1 保持可用管理员，不能降级或停用，保留离线找回命令的确定目标；其他管理员同样受最后可用管理员保护。
- schema7 保留 users ID、原密码/修订、sessions、user_items、progress；移除历史 users CHECK(id=1)，新增 `role,disabled` 和 `library_grants(user_id,library_id)`。重建必须在专用连接先关闭 FK，事务内复制/替换并 FK 检查，结束后恢复验证 FK。
- 后端 auth 对 viewer 按已匹配的精确路由模板允许消费/个人状态，其余管理路由默认 403；自身账号安全接口仍复用原实际 Cookie 认证。
- SQL 在列表/计数/详情/统计及个人状态原子写入中同时检查库授权与账号启用状态。所有原始/衍生媒体请求继续经过 requestItem。后台衍生处理读取公共索引，不依赖 ID1 的会话或库授权。
- 成员库 DTO 清空宿主 `path`；全局任务/采集/下载器/备份/系统设置接口不可访问。
- 前端切换/退出立即废弃旧请求代次、清空所有账号数据及弹窗，并终止旧阅读器进度队列；正常关闭仍保留最终进度保存。

## 文件责任

- 身份实现：`family*.go`、`store.go`、`models.go`、`auth.go`、`account_store.go`、离线账号及备份结构探测相关 Go 文件。
- 主代理：`sharing_access.go`、`server.go`、`items.go`、`libraries.go`、`cache.go`，集成回归、文档/spec。
- 前端实现：`web/src/**`（可新增 `FamilySharing.vue` 和必要的会话辅助模块），不编辑后端文件。
- 各代理共享工作区，不得覆盖他人改动，不执行自动提交。

## 研究

- [前端研究](research/frontend.md)
- [账号与迁移研究](research/identity.md)
