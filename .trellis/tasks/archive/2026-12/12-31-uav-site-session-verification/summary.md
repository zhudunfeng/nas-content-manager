# UAV 站点验证与 Huangguo 分片修复归档回顾

## 实际交付

- 将 UAV 上游固定在 3.8.8，并完成应用、worker、Python bridge、中继和前端访问策略的跨层改造。
- 保持 Huangguo 默认匿名播放语义，补齐站点访问诊断、会话隔离、精确域名会话注入和浏览器验证说明。
- 修复有限 HLS 在 `uavFragmentConcurrent=6` 下于 31/62 分片长期停滞的问题。普通 HLS HTTP 重试上限为 `min(uavRetries, 1)`，每个 HLS 资源继承冻结的 `uavSocketSeconds` 总时限，超时后取消并清理后续分片。
- 通过 `ssh instabox` 在目标 ARM64 实例构建并发布候选 worker 镜像 `nas-collection-worker:uav-fragment-fix-20261231T041741Z`，保留回退标签。发布只切换 worker，NAS 主容器未重启。

## 可复用决策

- HLS 的普通 HTTP 重试和分片级重试必须分层。普通 HTTP 重试最多保留一次续传机会，后续尝试由 `uavFragmentRetries` 统一管理，避免配置值相乘放大卡住分片的等待时间。
- 单纯的 idle socket timeout 无法约束持续滴流响应。资源级 wall-clock deadline 必须和请求上下文绑定，才能释放有序分片队列以及中继注册资源。
- 真实站点验收必须分别记录搜索、预览、媒体解析和下载阶段。受控 fixture 只能证明调用链和边界行为，不能替代目标站点下载证据。
- 生产发布使用候选镜像摘要和回退标签双重记录，检查 worker 挂载一致性和 NAS 主容器健康状态后再结束发布。

## 踩坑与约束

- 本机 Docker 未使用。所有构建、隔离 worker 和生产检查均通过 `ssh instabox` 在远端执行。
- 生产 worker 当前保存的 `uavFragmentConcurrent` 为1。受控回归明确使用并发6验证修复，不能把生产当前配置值误写成已切换到6。
- 真实 Huangguo 下载探测在62片清单、首片写入1 KiB后因 SSH 连接被远端关闭而中断。当前没有完整目标站点下载证据，也没有将此结果归因为应用失败或站点拒绝。
- 远端生产 SQLite 诊断因 SQLite 版本为3.31.1返回 `DatabaseError`，不影响 worker 搜索和预览探测，但来源会话条数没有作为有效证据记录。
- Instabox 真实连接信息只保留在 `.trellis/local/instabox-connection.md`，版本化文档和日志仅使用 `ssh instabox` 别名。

## 验证证据

- 分片完整回归和停滞回归
  `.runtime/verify/uav-fragments-20261231T035952851336Z-4953cc/result.json`
- UAV 核心回归
  `.runtime/verify/uav-20261231T040143943004Z-c7cdb5/result.json`
- UAV 会话与访问回归
  `.runtime/verify/uav-access-20261231T040143946501Z-9de09d/result.json`
- 发布记录、候选源包和回退标签
  `.runtime/deploy/uav-fragment-fix-20261231T041741Z`
- 真实 Huangguo 搜索与预览
  `.runtime/deploy/live-huangguo-search-preview.log`
- 真实 Huangguo 下载中断记录
  `.runtime/deploy/live-huangguo-download.log`
- 最终质量检查
  `python -B scripts/project_env.py -- go vet ./...`
  `python -B scripts/project_env.py -- go test ./...`
  `python -B scripts/project_env.py -- npm --prefix web run build`

## 未完成事项与下一步

- 需要在远端 SSH 稳定后重新执行 Huangguo 隔离下载，至少取得一次完整 MP4 或明确的受控失败分类。重试时继续使用候选镜像的隔离数据根，不写入生产数据库。
- 需要补齐其余可搜索站点的真实搜索、预览和媒体获取分阶段证据。当前仅完成 Huangguo 的真实搜索与预览。
- 真实站点下载证据完成后，再把本任务中 Huangguo 的第一项验收从未完成改为完成。Trellis 的 `completed` 状态不能替代该目标验收证据。

## 来源与规范

- 任务要求和验收状态
  `.trellis/tasks/archive/2026-12/12-31-uav-site-session-verification/prd.md`
- UAV 站点访问契约
  `.trellis/spec/backend/uav-access-contract.md`
- UAV 插件与 HLS 下载契约
  `.trellis/spec/backend/uav-contract.md`
- 归档回顾要求
  `.trellis/spec/guides/archive-retrospective-guide.md`
- 私有连接记录规范
  `.trellis/spec/guides/private-connection-records-guide.md`
