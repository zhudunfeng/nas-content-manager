# Instabox JMComic 下载目录修复验收

- 交付：`internal/collectionworker/jmcomic_bridge.py` 通过同一个受控代理识别上游章节空数组并有限切换节点；`internal/collectionworker/retry.go` 对确实没有任何结果的三次旧版目录错误开放一次显式恢复，不允许第五次。原任务身份不变，其他错误和获取类型保持原上限。
- 可复用决策：空数组应根据章节接口正文判断，不能根据全本页数猜测可下载页面；归类后仍需按冻结目录核验。旧故障恢复需同时检查操作事实、持久检查点、暂存与已发布目录。长期规则已补充 `.trellis/spec/backend/jmcomic-contract.md`。
- 踩坑与约束：上游成功响应有时返回 `images:[]`，同编号其他请求可返回完整目录。也偶见独立的传输失败；上线验收按编号保留有限的只读校验重试。详见 [live-root-cause.md](research/live-root-cause.md)。
- 回归：真实固定 Python 依赖的 `scripts/verify_jmcomic_bridge.py` 通过；真实 Go 应用与 worker 的 `verify_jmcomic.py`（73 项）、`verify_jmcomic_advanced.py`（144 项）通过；`go test ./...`、`go vet ./...`、构建及临时恢复边界单测通过，临时单测已删除。
- 实际验收：原编号和请求摘要不变的两个隔离副本完成原站下载及完整性验证，`1485865` 为 438/438 页、`1492900` 为 162/162 页。生产 `nas-collection-worker:instabox-20261208-jmcomic-directory` 读回两条原预览身份，公网 `/healthz` 正常，其他服务容器未重建，上一版 Jable 镜像保留。远端验收日志和回退副本在 `/data/home/software/nas/.runtime/deploy/jmcomic-directory/`。
- 后续：隔离下载未发布或导入生产媒体库。生产任务保留原状态与编号，可通过任务详情的“重试”恢复。
