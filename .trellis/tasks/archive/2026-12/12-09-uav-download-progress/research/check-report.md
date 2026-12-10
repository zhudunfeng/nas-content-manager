# UAV 下载进度审查报告

## Findings (fixed)

- 未发现需要审查员修改的产品缺陷；本次未修改业务源。
- 复核了实现方针对首个有效传输样本的持久化修正：当首个字节或分片计数从零变为正数时立即保存快照，避免短于一秒的下载阶段在详情读取前仍显示零进度；该修正保持原有操作锁、终态保护和节流规则。
- 已清理审查临时源：`.runtime/uav-progress-review.cjs` 和 `internal/app/collection_uav_progress_review_test.go`。保留脱敏 JSON 证据和可复核的 Vue setup 结果。

## Findings (not fixed)

无。

## Verification

- Lint / whitespace: `git diff --check` 通过；输出仅为 Git 对现有 CRLF/LF 的正常提示。
- TypeCheck: `npm.cmd --prefix web run typecheck` 通过。
- Go 静态检查：`python -B scripts/project_env.py -- go vet ./internal/collectioncontract ./internal/collectionworker ./internal/app` 通过。
- 前端实际 setup 探针：基于真实 `CollectionTaskDialog.vue` 的编译脚本和 Vue `ref`/`computed` 执行 44 条断言，覆盖字节优先、分片比例、未知总量、阶段/终态优先级、失联快照、边界拒绝、修订守卫、JMComic/BT 隔离及 3 秒/10 秒轮询；结果见 [uav-progress-review-state.json](../../../../../../.runtime/uav-progress-review-state.json)，源文件 SHA-256 与当前 `CollectionTaskDialog.vue` 一致。未执行浏览器渲染验收。
- 后端实际绑定探针：使用正式 `collectionAttachUAVProgress` 和 worker 请求构造路径，以受控内存 RoundTripper 执行 9 个场景（合法、ID/种类/摘要不匹配、预算、时间、离线、缺失、畸形），检查认证头、两秒上下文预算、快照隔离以及持久任务事实不变；结果见 [uav-progress-review-api.json](../../../../../../.runtime/uav-progress-review-api.json)。临时 Go 测试源已删除。
- 本审查未声称公开站点、真实 NAS、浏览器渲染、Docker 部署或目标设备性能通过；这些验收由根代理继续完成。

## Source paths

- 需求：[prd.md](../prd.md)
- 后端实现记录：[backend-implementation.md](backend-implementation.md)
- 前端实现记录：[frontend-implementation.md](frontend-implementation.md)
- UAV 协议：[uav-contract.md](../../../../../spec/backend/uav-contract.md)
- 前端契约：[app-contract.md](../../../../../spec/frontend/app-contract.md)
