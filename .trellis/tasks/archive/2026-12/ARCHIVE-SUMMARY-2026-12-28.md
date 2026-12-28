# 2026 年 12 月 Trellis 任务总览

更新：2026-12-28（Asia/Shanghai）。按任务目录日期统计，12 月共有 **125 项**：此前已归档 83 项，本批归档 42 项。本批归档前状态为 `completed` 21 项、`review` 17 项、`planning` 4 项。归档 CLI 写入的 `completed` 只表示任务记录关闭，不代表交付或验收通过。

全项目索引由 139 项更新为 181 项。12 月 2 日归档批次中另有 4 个以 `11-` 开头的 11 月任务；它们仍保留在全项目索引及历史批次材料中，但不纳入上述 125 项。原始 42 项状态、关系和逐文件 SHA-256 见[预归档快照](ARCHIVE-AUDIT-2026-12-28/pre-archive-inventory.json)，归档后的数量、父子关系、链接和隐私核查见[批次核验](ARCHIVE-AUDIT-2026-12-28/archive-verification.json)。

既有 83 项的分批证据继续保留：[12 月 2 日批次](ARCHIVE-SUMMARY.md)、[12 月 10 日批次](ARCHIVE-SUMMARY-2026-12-10.md)、[12 月 21 日批次](ARCHIVE-SUMMARY-2026-12-21.md)，以及后来单独归档的 12 月 24、25、27、28 日任务。各任务原 PRD、研究、检查材料和独立总结均留在任务目录；本页汇总本批实际结果并修正已过时的当前待办。

## 全月覆盖与工作主线

本页详述 12 月 19–28 日的 42 项批次；此前 83 项的交付证据由上述历史批次总结和各任务目录中的独立总结承接。全月 125 项均在[全项目任务索引](../TASK-INDEX.md)中逐项列出原状态、结果摘要和任务总结入口，归档核验确认 125 项均有索引记录和任务总结。12 月 2 日批次中 4 项目录日期为 11 月，已排除在全月数量之外。

从全月任务看，主要工作线是媒体获取、下载、上传和导入流程，以及漫画/视频列表、预览和阅读体验；NAS 与 OCI 的发布、HTTPS、数据盘迁移和回退；任务恢复、回收站、服务日志、监控和定时清理；还有设置、导航与首次使用体验规划。每项的具体交付和未验收边界以任务总结及其原始验证记录为准。

## 12 月 19–28 日归档批次（42 项）

| 任务与原状态 | 实际交付、复用决策或剩余工作 |
| --- | --- |
| [12-19-adun003-docker-image-cleanup](12-19-adun003-docker-image-cleanup/summary.md) · completed | 按“只保留当前部署镜像”授权精确删除 17 个未引用镜像，原 15 个容器与有效 Compose 引用保持；正常服务活动期间根盘可用空间反而略降，未证明实际回收空间。 |
| [12-21-adun003-nas-latest-deploy](12-21-adun003-nas-latest-deploy/summary.md) · completed | 原机构建并发布上传策略变更，只重建 NAS；公网、静态资源、数据盘和所选业务事实保持。4 条已有外键异常被完整保留，不声称外键为零。 |
| [12-21-deploy-jenkins-instabox](12-21-deploy-jenkins-instabox/summary.md) · planning | 远端预检与独立 Compose 准备完成，未拉镜像或启动 Jenkins；Docker 镜像层位于只剩约 476 MiB 的系统盘，专用 Agent 身份和流水线均未验收。 |
| [12-21-oci-upload-extension-deploy](12-21-oci-upload-extension-deploy/summary.md) · completed | 上传格式策略已原机构建发布；隔离候选 151 项通过，保留大小、读取、分片和 CBZ 完整性门禁。真实附件传输、HEIC 转码及生产历史任务重试不在范围内。 |
| [12-21-upload-image-extension-relax](12-21-upload-image-extension-relax/summary.md) · completed | 本机移除受支持图片后缀与正文格式的一致性校验，保留有界读尽、32 MiB、CBZ CRC/长度及原字节；目标发布在独立任务记录。 |
| [12-21-upload-stale-pixel-error](12-21-upload-stale-pixel-error/summary.md) · completed | 确认历史像素提示来自旧失败记录；实际提供的 PNG 已在既有生产上传中入库显示。两个旧 `.jpg` 文件实际为 HEIC，重试揭示格式错误；未重传文件或新增 HEIC 支持。 |
| [12-22-improve-episode-search-mobile-reader-toolbar](12-22-improve-episode-search-mobile-reader-toolbar/summary.md) · review | 本机完成跨季分集搜索和手机漫画工具栏折叠，保持权限/进度语义；实体手机与目标 NAS 尚未验收。 |
| [12-22-jmcomic-preview-cover-page-jump](12-22-jmcomic-preview-cover-page-jump/summary.md) · review | JMComic 单本/批量预览加入按需封面，搜索支持页码直达；真实图床、目标 NAS 和实体手机待验。 |
| [12-22-nas-service-monitor](12-22-nas-service-monitor/summary.md) · review | 本机完成管理员只读服务、容量与资源监控；真实 Linux/NAS 挂载、服务状态和长期并发待验。 |
| [12-22-prod-local-image-read](12-22-prod-local-image-read/summary.md) · completed | 实际上线独立图片预览修复并核对真实运行进程、静态资源及访问边界；未重传已移除的原件，也未修复已有外键异常。 |
| [12-22-service-log-query](12-22-service-log-query/summary.md) · review | 本机完成固定来源日志查询及 request trace 贯通；目标 NAS、Linux 私有 socket 和生产跨服务联查待验。 |
| [12-23-local-image-cover](12-23-local-image-cover/summary.md) · completed | 本机/OCI ARM64 隔离候选验证无缓存图片封面与 HEIF 预览；生产上线由独立后续任务完成。 |
| [12-23-nas-auto-full-release](12-23-nas-auto-full-release/summary.md) · completed | 原机发布三个自有服务并清理未引用镜像；首轮切换回退后独立重试通过。它是历史版本记录，不证明当前在线版本。 |
| [12-23-nas-image-cover-rollout](12-23-nas-image-cover-rollout/summary.md) · completed | 生产上线图片封面修复，核对 SQLite、挂载、匿名鉴权与静态资源；镜像清理前保存了受控回退材料。 |
| [12-23-upload-button-feedback](12-23-upload-button-feedback/summary.md) · review | 本机修复上传面板即时反馈、超时和重试；生产发布证据另见下一任务。 |
| [12-23-upload-button-prod-rollout](12-23-upload-button-prod-rollout/summary.md) · completed | 只叠加上传入口修复并发布，核对三域与匿名边界后清理未引用镜像；没有创建生产测试媒体。 |
| [12-24-collection-task-id](12-24-collection-task-id/summary.md) · review | 详情展示服务端完整任务 ID，本机 24 项 API/浏览器检查通过；目标 NAS 和实体移动设备未验。 |
| [12-24-comic-list-performance](12-24-comic-list-performance/summary.md) · review | 漫集列表同库响应一致，401 章大清单夹具首屏约由 109–112 秒降至 0.23–0.45 秒；该数字是本机 SQLite/Handler 对比，不是 NAS 实测。 |
| [12-24-nas-auto-204261f-release](12-24-nas-auto-204261f-release/summary.md) · completed | schema 13→14 发布及隔离迁移/回退演练通过；两条章节和两条任务孤立引用保留，新写入不能用历史数据库覆盖。 |
| [12-25-comic-series-first-chapter-cover](12-25-comic-series-first-chapter-cover/summary.md) · review | 漫集详情首章封面本机 72 项检查通过；真实 NAS 发布与移动设备仍待验。 |
| [12-25-huangguo-aac-recovery](12-25-huangguo-aac-recovery/summary.md) · completed | 黄果限定 AAC 恢复策略部署到 worker；生产旧任务仍为失败状态，需要用户从原任务明确重试。 |
| [12-25-jmcomic-search-cover](12-25-jmcomic-search-cover/summary.md) · review | 搜索结果封面按点击读取，本机验证来源/修订隔离；真实 JMComic 图床和目标部署待验。 |
| [12-25-media-detail-performance](12-25-media-detail-performance/summary.md) · review | 漫集、剧集和合集详情在同一 SQLite 夹具上改善首屏读取，业务响应一致；实际 NAS 延迟待测。 |
| [12-25-media-workflow-list-performance](12-25-media-workflow-list-performance/summary.md) · review | 优化剧集/合集、下载清单、下载/采集任务及待处理列表；本机多项响应与性能证据保留，真实 BT/NAS 吞吐待验。 |
| [12-25-nas-auto-e5ef5db-release](12-25-nas-auto-e5ef5db-release/summary.md) · completed | 原机构建发布 e5ef5db，候选、数据库、三域资源和未引用镜像核对通过；属于当时发布记录，不能推断当前在线状态。 |
| [12-25-nas-auto-fe5018e-release](12-25-nas-auto-fe5018e-release/summary.md) · completed | 发布 AAC worker 修复及资产权限修复，保持生产库事实；没有发起真实采集任务。 |
| [12-25-oci-comic-download-trace](12-25-oci-comic-download-trace/summary.md) · completed | 修复上游总页数为 0 时误拒有效目录，生产预览返回 2,000 页；未提交真实下载或入库任务。 |
| [12-25-oci-free-usage-audit](12-25-oci-free-usage-audit/summary.md) · completed | 只读核算 OCI 免费资源、当期计量和历史费用；报表存在覆盖延迟，未改云资源或配额。 |
| [12-25-oci-nas-downloads-storage](12-25-oci-nas-downloads-storage/summary.md) · completed | NAS 下载目录改为数据盘直接绑定并核验消费者、inode/权限；未在本任务重新验证实例重启恢复。 |
| [12-25-oci-remove-historical-volumes](12-25-oci-remove-historical-volumes/summary.md) · completed | 只读核对历史卷删除审计、当前资源和费用；本次没有再次删除云资源，已入账历史费用保留。 |
| [12-25-oci-uav-e24ad4e6-aac-diagnosis](12-25-oci-uav-e24ad4e6-aac-diagnosis/summary.md) · completed | 只读定位黄果 AAC 错误；恢复由另一任务实现，诊断本身未触发重试或导出媒体。 |
| [12-25-reader-navigation-performance](12-25-reader-navigation-performance/summary.md) · review | 优化阅读/导航/页图读取并留下同夹具性能和回归证据；下载大请求脚本在 Windows 的连接重置限制仍需处理。 |
| [12-25-service-log-settings](12-25-service-log-settings/summary.md) · review | 本机完成日志来源配置与轮询降噪；目标 NAS、Linux helper socket 和旧版本远端矩阵待验。 |
| [12-26-comic-reader-chapter-navigation](12-26-comic-reader-chapter-navigation/summary.md) · review | 阅读器跨章和进度交接本机验收通过；目标 NAS、真实来源和实体手机未验。 |
| [12-26-nas-production-trace-6c2a](12-26-nas-production-trace-6c2a/summary.md) · planning | 实际记录了异步漫画预览和 40,000 页预算发布及生产预览；保留归档前 planning 状态，部分原始证据仅在受限主机目录。 |
| [12-26-oci-nas-media-storage](12-26-oci-nas-media-storage/summary.md) · completed | `/media` 与托管资源目录迁至数据盘直绑，按目标挂载/共享 inode/权限核验；保留旧路径回退材料。 |
| [12-26-oci-nas-runtime-storage](12-26-oci-nas-runtime-storage/summary.md) · completed | OCI `.runtime` 迁到数据盘并验证校验/写入；系统盘旧副本仍保留，尚未释放空间。 |
| [12-27-fnos-product-ui-gap](12-27-fnos-product-ui-gap/summary.md) · planning | 交付产品差距评估与首次导入方向，未实现向导或测量新手指标。 |
| [12-27-nas-auto-0b3ef69-release](12-27-nas-auto-0b3ef69-release/summary.md) · review | 记录 0b3ef69 的实际生产发布、回退重试及镜像清理；原状态仍为 review，当前在线版本没有重新查询。 |
| [12-27-navigation-task-experience](12-27-navigation-task-experience/summary.md) · review | 本机交付内容任务聚合入口并按要求恢复原首页/导航；真实 qBittorrent 流程和目标 NAS 待验。 |
| [12-27-scheduled-record-cleanup](12-27-scheduled-record-cleanup/summary.md) · review | 本机实现三类历史记录定时清理、配置冲突与恢复验证；生产时区和目标 NAS 运行待验。 |
| [12-28-archive-december-2026](12-28-archive-december-2026/summary.md) · planning | 本批归档与总结/索引维护；没有运行产品测试、生产部署或 Git 提交。 |

## 可复用决策与验证陷阱

- **发布和清理按实际身份验收。** 冻结 Git 源文件、镜像、正在运行的二进制、前端资产、Compose 有效配置与存储 UUID；只替换变化服务。清镜像前重算容器及 Compose 引用，镜像 size 合计不等于实际释放的磁盘空间。部署回退保留上线后数据库写入，不用旧快照覆盖当前库。
- **业务状态按阶段分开。** 上传、获取、封装、发布、扫描、入库和实际打开各有证据；历史任务错误不会被新规则自动清掉。出现旧错误时先查源记录与真实文件，不因健康、进度或归档状态推断交付。
- **媒体性能保持访问语义。** 查询优化沿用实时授权、发布清单、受管根、时间戳和回收/缺失检查；性能对照必须用相同数据和同一业务响应。夹具 HTTP 时间不能泛化为 NAS、慢盘或全库表现。
- **组件网络、日志和错误保持固定边界。** 只查询明确来源，授权和来源修订贯穿到 worker；trace、安全日志与业务任务 ID 分开。日志过滤按确定的方法/路由/状态执行，脱敏需覆盖字段名和值。
- **归档记录保存原状态与证据来源。** planning 和 review 任务可以按用户要求关闭记录，但摘要仍标记未实现或未验收；本机 `.runtime` 证据、目标 NAS 记录和缺失的受限附件不能混成同一类证据。

以上产品约束已分别回写相关 backend/frontend spec，本批没有新增需要复制的产品合同。归档导航见 [archive retrospective guide](../../../spec/guides/archive-retrospective-guide.md)；Instabox 连接值继续只在忽略的本地记录中。

## 未完成验收及下一步

1. **部署后目标验收**：服务监控、服务日志/配置、定时记录清理和若干阅读/列表交互目前只有本机证据。发布时分别验证实际挂载、服务状态、helper socket、真实 qB/站点、实体移动设备和长时间负载；不要复用历史本地断言数代替。
2. **Jenkins**：先解决 Docker 镜像存储空间和专用低权限 Agent 的 OCI 身份/可达性，再启动并验证持久目录、受控页面与 Agent 内的只读调用。当前未启动服务。
3. **产品规划**：fnOS 对标父任务仍是规划，首次导入/首页指标没有实现或采样；如继续，先用新任务明确首版路径和实测基线。
4. **历史任务恢复**：黄果旧失败采集需用户明确决定是否从原任务重试。页面/搜索任务应按实际来源、NAS 和设备分开验收，不自动修改生产任务或数据。
5. **较早项目路线**：完整备份/恢复闭环、离站通知、MoviePilot 的站点/下载器配置及若干真实站点/回收故障场景仍按各自任务材料核对。旧总结中的过渡版本、未完成清单和当前线上版本不能当作 12 月 28 日的新观测。

## 文档核验边界

本批只复核已存在任务材料和归档结构，没有重跑产品测试、访问目标 NAS 或改变生产状态。少数早期运行报告仅在忽略的本地 `.runtime` 或远端受限目录中；缺失的本机附件不视为新归档断链，见批次核验中的预存缺失引用清单。最终任务目录数、索引数及连接隐私检查见 `ARCHIVE-AUDIT-2026-12-28/archive-verification.json`。
