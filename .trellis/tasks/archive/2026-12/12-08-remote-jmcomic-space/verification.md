# 重复资源原任务导航验证

验证时间：2026-12-08（Asia/Shanghai）

## 实际交付

- 后端重复 fingerprint 冲突返回 `409` 与原任务公开 UUID `existingTaskId`；新请求 UUID 不写入、不建立别名。
- 前端仅接受状态为 `409` 且格式严格为 36 字符小写 UUID 的 `existingTaskId`，读取并打开原任务；读取失败保留编号并只允许重读。批量行标记为已有任务并排除再次提交。
- 主应用和前端资产部署到 `nas-content-manager:instabox-20261208-duplicate-resource`，保留 JMComic worker 及其他组件。

## 验证证据

- `scripts/verify_jmcomic.py` 使用真实 app + worker 和本地固定协议样例通过 75 项：新 UUID 的重复资源返回原任务 ID，按该 ID GET 能读到原任务，原 `requestId` 保持不变；请求 ID 冲突但意图变化时不返回 `existingTaskId`；后续获取只触发一次。
- 结果：`.runtime/verify/jmcomic-20261208T003235282926Z-6d89f3/result.json`。
- `go vet ./...`、`go test ./...`、Vue TypeScript 检查和生产前端构建通过。
- 远端主容器健康，公网 `NET_URL_0454` 返回 `{"status":"ok"}`；远端镜像内应用二进制 SHA256 为 `421fc5c4be8b1468c7c5cdf78be15ff7ce0cd6460a8eb3bc37094f4f0fda36fc`。
- worker、engine-helper、MoviePilot、Jackett、qBittorrent、nginx 容器保持运行；JMComic worker 镜像仍为 `nas-collection-worker:instabox-20261208-jmcomic-space`。

## 边界

- 未使用真实网站下载，也未通过浏览器伪造管理员会话；公网只做健康检查。真实生产重复任务需由用户在已登录页面触发一次以观察 UI 跳转。

> `NET_` 网络端点与来源见[本地记录](../../../../local/markdown-network-endpoints.md)。
