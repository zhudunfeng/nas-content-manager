# Trellis 全任务总结与下一步

截至 **2026-12-28（Asia/Shanghai）**，归档索引列有 **139 项**：12 月 21 日累计 135 项，12 月 24 日、25 日、27 日和 28 日各 1 项；本次同时补录了 12 月 25 日和 27 日既有总结对应的索引行。归档关闭的是任务记录，不等于交付、上线或验收完成。历史产物/目标状态不是今天重新验证的状态。

- [全部 139 项逐项索引](TASK-INDEX.md)
- [12 月 21 日的 42 项回顾](2026-12/ARCHIVE-SUMMARY-2026-12-21.md)：每项原状态、实际交付、验证、约束、待办和来源。
- 既有批次：[12 月 10 日项目快照](PROJECT-SNAPSHOT-2026-12-10.md)、[12 月 10 日逐项总结](2026-12/ARCHIVE-SUMMARY-2026-12-10.md)、[12 月 2 日逐项总结](2026-12/ARCHIVE-SUMMARY.md)、[11 月逐项总结](2026-11/ARCHIVE-SUMMARY.md)。较早任务的独立总结未被本页替代。

## 交付与证据边界

| 方向 | 实际交付及来源 | 验收边界 |
| --- | --- | --- |
| 日常媒体与权限 | 原有多媒体阅读、账号与家庭共享、来源隔离、个人合集；本轮加剧集、漫集、管理媒体回收与分片上传/下载。见[历史快照](PROJECT-SNAPSHOT-2026-12-10.md)、[剧集](2026-12/12-10-video-series/acceptance.md)、[漫集](2026-12/12-19-comic-series-plan/verification-implementation.md)、[回收](2026-12/12-10-managed-media-recycle/acceptance.md)。 | 剧集和漫集保留原媒体及进度；本机多宽度和夹具并非真实站点、物理 NAS 或所有浏览器。 |
| 上传与原文件 | [上传大文件](2026-12/12-10-local-media-upload/acceptance.md)有实际 5+ GB 往返，[原文件分片下载](2026-12/12-10-browser-chunk-download/verification.md)核验有界写盘及原生回退；[12 月 21 日改动](2026-12/12-14-upload-image-pixel-limit/summary.md)移除图片解码/像素准入，保留签名及字节/CBZ 边界。 | 去像素限制是本地实现验收，未见此版目标发布；此前 OCI 验收过旧规则，不能代替新版。损坏图片可通过上传但不保证可读。 |
| 资源收集与下载 | [原任务恢复](2026-12/12-11-job-task-recovery/summary.md)、[运行参数](2026-12/12-13-download-runtime-settings/summary.md)、[JMComic 地址](2026-12/12-13-jmcomic-address-settings/verification.md)、[黄果分片](2026-12/12-13-huangguo-segment-stall/verification.json)、[FFmpeg 启动](2026-12/12-19-prod-uav-ffmpeg/verification.json)、[漫画预览页数差异](2026-12/12-19-comic-preview-1498282/verification.json)、[下载增量扫描](2026-12/12-28-download-incremental-scan/summary.md)。 | 下载扫描本机 fake qB 回归 51 项断言通过，50,000 个范围外文件未被增量目录遍历；真实 BT、Docker 与目标 NAS 吞吐仍未验收。能力/元数据可用不等于真实载荷入库；不自动重试线上原任务。MoviePilot HTTPS 已配置，但[站点与下载器](2026-12/12-14-moviepilot-complete-flow/prd.md)没有配置完成证据。 |
| 目标发布与运行 | [Instabox 三服务](2026-12/12-11-huangguo-download-retry/summary.md)、[OCI Compose](2026-12/12-12-oracle-auto-compose/verification.json)、[OCI 漫集 schema 13](2026-12/12-19-oci-latest-comic-series/verification.json)及[取消、慢查询修复](2026-12/12-19-comic-series-cancel/verification.json)；[NAS 多入口](2026-12/12-14-nas-alias-https/verification.json)、[n8n](2026-12/12-12-oci-n8n-https/verification.json)、[code-server 工具链](2026-12/12-19-adun003-vscode-toolchains/verification.json)。 | 分开检查真实镜像、身份、挂载、HTTPS/Origin、应用认证及业务写入；特定镜像或日期的上线报告不代表所有本地提交已上线。 |
| 存储与备份 | [OCI 数据卷](2026-12/12-19-adun003-data-volume/summary.md)、[数据盘迁移及授权重启](2026-12/12-19-adun003-nas-data-migration/reboot-acceptance.json)、[完成区写权限](2026-12/12-19-oci-recycle-write/verification.json)已留证；既有数据库一致快照及存储基础见[备份规范](../../spec/backend/backup-contract.md)。 | 真实缺盘、整套故障回退和用户媒体写入未演练；卷、设置与媒体的独立备份、调度/轮转与恢复闭环不能由快照推断。 |

## 以后应沿用的规则

1. 冻结真正接受的请求和产物身份；重试保持原意图、原 revision 语义与权限。不要因进度或服务健康推断发布、入库或实际播放成功。见[采集](../../spec/backend/collection-contract.md)、[验收](../../spec/backend/baseline-contract.md)。
2. 文件变更先写可核对的持久意图；只授权精确发布文件，只放开必要完成区。使用真实 Compose、运行 UID 和独占探针分别证明挂载与权限，不用用户媒体试错。见[回收](../../spec/backend/recycle-contract.md)、[OCI 存储](../../spec/backend/oci-storage-contract.md)。
3. 发布只替换需更新的服务，并比对真实镜像、前端资源、状态和 schema；WAL/数据库回退先保全新写入，不以旧镜像回退自动覆盖现库。见[运行](../../spec/backend/runtime-contract.md)。
4. 验收必须写清日期、目标、输入、产物版本与覆盖上限；保留失败、停止与未知状态。对当前产物缺少证据时重新验，不复制旧断言计数。详见[本批规范归纳](2026-12/ARCHIVE-SUMMARY-2026-12-21.md#复用决策与长期规范)。

## 下一步（须分别授权）

1. **新版上传发布与实际媒体验收**：决定新版是否发布，再验真实写权限、历史回执、大图与反代；补黄果、真实 JMComic/漫集、长片及回收业务闭环。[本批待办](2026-12/ARCHIVE-SUMMARY-2026-12-21.md#优先下一步)
2. **未落地的两项**：[首屏加载](2026-12/12-11-first-screen-loading/prd.md)先采样慢请求；[MoviePilot 配置](2026-12/12-14-moviepilot-complete-flow/prd.md)先站点、下载器与存储授权，真实下载另行批准。
3. **可靠性及长期切片**：数据盘缺盘、灾备回退、入口授权/续期与长运行观测；继续 S03 备份与恢复、S04 离站通知、容量维护、首次向导及媒体元数据剩余切片。见[历史未完成项](PROJECT-SNAPSHOT-2026-12-10.md#未完成事项与建议下一步)。

归档核验见[审计报告](2026-12/ARCHIVE-AUDIT-2026-12-21/archive-verification.json)。真实 Instabox SSH 连接仅保存在忽略的本地记录，相关文档统一使用 `ssh instabox`。本轮未访问目标、重新测产品、自动暂存或提交。
