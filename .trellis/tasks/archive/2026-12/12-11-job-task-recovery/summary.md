# 后台任务恢复与 JMComic 详情重试：工作回顾

## 实际交付

- 非 BT 收集任务现在可以从 `canceled` 状态显式恢复；获取类任务先对账原操作，并让执行端用同一操作编号重试。只读登记任务恢复时会重新校验冻结的文件清单，再继续媒体扫描。
- 仅 JMComic 任务详情从隔离的冻结请求中读取并格式校验 `albumId`，任务列表和其他来源不会得到该私密字段。
- JMComic 失败详情可以打开原来源和编号的预览表单。用户需要重新预览并确认；来源停用或删除时显示明确提示，不自动切换来源或创建任务。

## 可复用决策与约束

- 复用原任务和操作编号及其私密计划、来源授权快照；执行端仍拥有下载恢复边界，BT 继续归下载中心管理。依据：[收集契约](../../../../spec/backend/collection-contract.md)、[JMComic 契约](../../../../spec/backend/jmcomic-contract.md)。
- 公开任务详情只投影经格式校验的漫画编号，不返回私密计划内容。用户确认新预览前不提交新任务。依据：[前端应用契约](../../../../spec/frontend/app-contract.md)。
- 浏览器错误提示也可能同时出现在详情摘要和事件列表；验收定位应限定在目标弹窗，避免相同文案造成严格定位歧义。

## 验证证据与限制

- `scripts/verify_jmcomic.py`：最终 Go 主服务/worker 构建后 106 项集成断言通过，真实本地应用与 worker、固定上游协议样例；未访问真实漫画站点。结果：[result.json](../../../../../.runtime/verify/jmcomic-20261211T004918350585Z-adc3ce/result.json)。
- `scripts/verify_jmcomic_browser.py`：同一最终构建的 47 项浏览器断言通过，包含取消恢复入口、详情编号、原操作重试耗尽后的同来源/同编号重新预览；结果：[result.json](../../../../../.runtime/verify/jmcomic-20261211T004657959589Z-4d7b56/browser-084717/result.json)。
- `go vet ./...`、`go test ./...`、Go 应用和 worker 构建、Vue typecheck、Vite build 均通过。针对已取消本地登记任务的“重新校验后继续扫描”由代码状态流复核，未独立端到端执行；目标 NAS、真实站点及 Docker 未验收。

## 未完成事项与下一步

- 变更尚未提交，留待用户审阅。
- 若需要目标环境验收，应在目标 NAS 上使用 `ssh instabox` 按部署和验收流程验证；本地协议样例不代表真实上游或 NAS 行为。

## 来源路径

- PRD：`.trellis/tasks/archive/2026-12/12-11-job-task-recovery/prd.md`
- 实现：`internal/app/collection_runtime.go`、`internal/app/collection_api.go`、`web/src/collection.ts`、`web/src/components/CollectionTaskDialog.vue`、`web/src/components/CollectionJMComicDialog.vue`
- 稳定契约：`.trellis/spec/backend/collection-contract.md`、`.trellis/spec/backend/jmcomic-contract.md`、`.trellis/spec/frontend/app-contract.md`
- 验证记录：`docs/verification.md` 及以上 `.runtime/verify/` 结果文件
