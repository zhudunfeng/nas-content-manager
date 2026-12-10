# UAV 视频入库名称修复交付记录

## 实际交付

- 插件获取、预览和任务标题原本正确；修复视频扫描把受控 `media.mp4` 文件名当成展示名的断点，真实入库 `Item.title` 使用获取并持久化的标题。
- 扩展既有漫画标题机制至 UAV/video：首次和重复扫描、已覆盖文件的独立入库重试、历史发布复核都能原地纠正名称。
- 视频合法长中文和标点原文保留，磁盘仍使用固定路径；ID、库绑定、媒体版本、收藏、标签和播放进度不变。
- 来源：`internal/app/collection_import.go`、`download_gate.go`、`jobs.go`、`collection_runtime.go`；回归 `scripts/verify_uav.py`；用户/API 说明 `docs/uav.md`、`docs/api.md`。

## 可复用决策及原因

- 展示标题和磁盘身份分别处理。固定文件名用于受控下载与校验，不能通过重命名媒体掩盖展示元数据丢失。
- 复用已接受任务的标题与现有发布门禁，无需实时站点、短期搜索缓存或有效预览；UAV 1200 字节与漫画 512 字节限制分别保留。
- 统一 `collectionAcquiredTitle` / `downloadGate.collectionTitle` / `syncCollectionTitles`，避免复制漫画逻辑并保留原漫画语义。
- 历史更新复用每轮最多 256 条的发布复核窗口，精确限定库、清单路径、size/mtime、类型、missing/回收状态及任务 revision/ready/绑定，不能按 `media` 全库模糊匹配。
- 来源与具体约束见 `research/title-flow.md`；长期规则已回写 `.trellis/spec/backend/uav-contract.md`。

## 踩坑与验证证据

- UAV 长中文名称不能套用漫画 512 字节上限，600 字节样例已实际下载入库；边界上限另有临时专项。
- 普通文件的别名应解析父目录后拼接 basename，与原发布门禁一致；物理挂载映射也要继承精确文件选择。
- 临时测试 fixture 必须遵守现行 schema7 的管理员角色及 schema9 的回收主键/状态约束；实施初两次 fixture 失败保留说明于 `research/implementation-tests.md`，不冒充产品通过。
- 修复前真实链路在名称断言失败，证据 `.runtime/verify/uav-title-before/result.json`；修复后 UAV132、选项链接101、JMComic97、核心52、原收集27、发布131 项通过。实施临时 Go40 个叶子场景、独立审查34 个叶子场景分别通过并清源，审查未修改业务源码。
- 完整命令、产物身份、独立审查和证据分别见 `verification.md`、`research/implementation-tests.md`、`research/check-report.md`，项目索引 `docs/verification.md`。

## 未完成事项与下一步

- 本机 Windows 隔离协议回归不代表公网站点、真实 UAV Python/yt-dlp、Docker、Linux 实际挂载或目标 NAS 验收；5GiB sparse 只证明 HTTP 偏移。
- 未修改生产实例或部署。发布时更新主应用，历史合法任务的名称在既有发布复核或手动重扫后恢复，原下载不必重做。
- 用户审阅提交后可按 Trellis 归档；本次保留任务供验收，未自动提交或归档。原 `12-09-trellis-private-connections` 及其他任务保持原状。
