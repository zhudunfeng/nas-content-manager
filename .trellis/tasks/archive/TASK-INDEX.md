# 全部 184 项任务逐项导航

更新于 2026-12-31（Asia/Shanghai）。12 月 28 日快照记录 181 项，12 月 29 日新增 1 项，12 月 31 日新增 2 项。状态列记录归档前的状态，实际交付以各项验收证据为准。按任务目录日期，12 月共有 128 项，12 月 2 日批次的 4 个 `11-` 任务计入 11 月。

跨批次交付与待办见[全项目总结](ARCHIVE-SUMMARY.md)。历史资料见 [12 月 28 日归档总结](2026-12/ARCHIVE-SUMMARY-2026-12-28.md)、[12 月 28 日归档前快照与核验](2026-12/ARCHIVE-AUDIT-2026-12-28/archive-verification.json)、[12 月 21 日历史批次](2026-12/ARCHIVE-SUMMARY-2026-12-21.md)、[12 月 10 日历史批次](2026-12/ARCHIVE-SUMMARY-2026-12-10.md)、[12 月 2 日历史批次](2026-12/ARCHIVE-SUMMARY.md)、[11 月总结](2026-11/ARCHIVE-SUMMARY.md)。

## 12 月 31 日新增归档（2 项）

| 任务与 PRD | 原状态 | 实际交付 / 后续要点 | 总结入口 |
| --- | --- | --- | --- |
| [12-30-uav-site-acquisition-repair](2026-12/12-30-uav-site-acquisition-repair/prd.md) | in_progress | UAV 3.8.8 通过受控站点、浏览器、媒体和 Windows 回归，经 Instabox 发布至 OCI ARM64 采集 worker。公网真实站点待浏览器验收。 | [总结](2026-12/12-30-uav-site-acquisition-repair/summary.md)、[验收](2026-12/12-30-uav-site-acquisition-repair/verification-3.8.8.md) |
| [12-31-markdown-network-records](2026-12/12-31-markdown-network-records/prd.md) | review | 将 Markdown 端点迁入忽略目录，经复扫核对本地引用、来源及 Git 边界。AI 按需查阅，普通开发可在缺少本地记录时继续。历史提交仍保留旧内容。 | [总结](2026-12/12-31-markdown-network-records/summary.md) |

## 12 月 29 日新增归档（1 项）

| 任务与 PRD | 原状态 | 实际交付 / 后续要点 | 总结入口 |
| --- | --- | --- | --- |
| [12-29-latest-oci-nas-deploy](2026-12/12-29-latest-oci-nas-deploy/prd.md) | review | 经 Instabox 发布 ADUN003 NAS `ecb9928` 并迁移至 SQLite v16；补回两条缺失媒体索引后外键校验通过，三个 HTTPS 入口和 51 个资产验收通过。 | [总结](2026-12/12-29-latest-oci-nas-deploy/summary.md)、[发布手册](../../../docs/oci-nas-release-via-instabox.md) |

## 12 月 28 日新增归档（42 项）

| 任务与 PRD | 原状态 | 实际交付 / 后续要点 | 总结入口 |
| --- | --- | --- | --- |
| [12-19-adun003-docker-image-cleanup](2026-12/12-19-adun003-docker-image-cleanup/prd.md) | completed | 精确移除 17 个未引用镜像；物理磁盘空间未证明有净回收。 | [总结](2026-12/12-19-adun003-docker-image-cleanup/summary.md) |
| [12-21-adun003-nas-latest-deploy](2026-12/12-21-adun003-nas-latest-deploy/prd.md) | completed | 仅更新 NAS 服务并验证真实候选/公网；既有 4 条外键异常仍保持。 | [总结](2026-12/12-21-adun003-nas-latest-deploy/summary.md) |
| [12-21-deploy-jenkins-instabox](2026-12/12-21-deploy-jenkins-instabox/prd.md) | planning | 仅预检和 Compose 准备；系统盘空间阻塞，Jenkins/Agent 未启动。 | [总结](2026-12/12-21-deploy-jenkins-instabox/summary.md) |
| [12-21-oci-upload-extension-deploy](2026-12/12-21-oci-upload-extension-deploy/prd.md) | completed | 上传格式一致性策略已原机构建并发布；真实附件传输和 HEIC 支持未包含。 | [总结](2026-12/12-21-oci-upload-extension-deploy/summary.md) |
| [12-21-upload-image-extension-relax](2026-12/12-21-upload-image-extension-relax/prd.md) | completed | 本地移除图片正文/后缀比较，保留字节与 CBZ 边界；目标发布由独立任务完成。 | [总结](2026-12/12-21-upload-image-extension-relax/summary.md) |
| [12-21-upload-stale-pixel-error](2026-12/12-21-upload-stale-pixel-error/prd.md) | completed | 核实历史失败和真实已入库图片；误标 HEIC/JPG 仍须正确格式，未重传用户文件。 | [总结](2026-12/12-21-upload-stale-pixel-error/summary.md) |
| [12-22-improve-episode-search-mobile-reader-toolbar](2026-12/12-22-improve-episode-search-mobile-reader-toolbar/prd.md) | review | 加入跨季分集搜索和手机阅读工具栏折叠；实体手机/NAS 尚未验收。 | [总结](2026-12/12-22-improve-episode-search-mobile-reader-toolbar/summary.md) |
| [12-22-jmcomic-preview-cover-page-jump](2026-12/12-22-jmcomic-preview-cover-page-jump/prd.md) | review | JMComic 预览支持按需封面和搜索页跳转；真实站点与目标设备待验。 | [总结](2026-12/12-22-jmcomic-preview-cover-page-jump/summary.md) |
| [12-22-nas-service-monitor](2026-12/12-22-nas-service-monitor/prd.md) | review | 完成本机只读服务/容量监控；未部署目标 NAS。 | [总结](2026-12/12-22-nas-service-monitor/summary.md) |
| [12-22-prod-local-image-read](2026-12/12-22-prod-local-image-read/prd.md) | completed | 生产部署图片实际格式预览修复；没有重传用户原件或修改历史媒体。 | [总结](2026-12/12-22-prod-local-image-read/summary.md) |
| [12-22-service-log-query](2026-12/12-22-service-log-query/prd.md) | review | 本机完成固定来源日志聚合和跨服务 trace；NAS 部署及真实 socket 待验。 | [总结](2026-12/12-22-service-log-query/summary.md) |
| [12-23-local-image-cover](2026-12/12-23-local-image-cover/prd.md) | completed | 图片列表/详情无缓存封面能力通过隔离验收；生产发布见后续任务。 | [总结](2026-12/12-23-local-image-cover/summary.md) |
| [12-23-nas-auto-full-release](2026-12/12-23-nas-auto-full-release/prd.md) | completed | 三个自有服务原机构建发布，恢复一次失败切换后成功；后续版本已覆盖。 | [总结](2026-12/12-23-nas-auto-full-release/summary.md) |
| [12-23-nas-image-cover-rollout](2026-12/12-23-nas-image-cover-rollout/prd.md) | completed | 生产上线图片封面修复并核对资源、存储与访问边界。 | [总结](2026-12/12-23-nas-image-cover-rollout/summary.md) |
| [12-23-upload-button-feedback](2026-12/12-23-upload-button-feedback/prd.md) | review | 本地修复上传面板即时反馈；生产上线由独立发布任务完成。 | [总结](2026-12/12-23-upload-button-feedback/summary.md) |
| [12-23-upload-button-prod-rollout](2026-12/12-23-upload-button-prod-rollout/prd.md) | completed | 生产上线上传入口反馈并清理未引用镜像；不包含其他待发布功能。 | [总结](2026-12/12-23-upload-button-prod-rollout/summary.md) |
| [12-24-collection-task-id](2026-12/12-24-collection-task-id/prd.md) | review | 详情展示完整稳定任务 ID；24 项本机浏览器检查通过，未部署。 | [总结](2026-12/12-24-collection-task-id/summary.md) |
| [12-24-comic-list-performance](2026-12/12-24-comic-list-performance/prd.md) | review | 同库查询性能显著改善且业务响应一致；数据为本机夹具，无 NAS 延迟。 | [总结](2026-12/12-24-comic-list-performance/summary.md) |
| [12-24-nas-auto-204261f-release](2026-12/12-24-nas-auto-204261f-release/prd.md) | completed | schema 14 发布与迁移演练通过；既有孤立外键记录保留，回退不覆盖新写入。 | [总结](2026-12/12-24-nas-auto-204261f-release/summary.md) |
| [12-25-comic-series-first-chapter-cover](2026-12/12-25-comic-series-first-chapter-cover/prd.md) | review | 漫集详情显示首章封面；本地 72 项验证，目标 NAS/手机待验。 | [总结](2026-12/12-25-comic-series-first-chapter-cover/summary.md) |
| [12-25-huangguo-aac-recovery](2026-12/12-25-huangguo-aac-recovery/prd.md) | completed | 限定 AAC 坏帧恢复已部署 worker；原失败任务仍需用户明确重试。 | [总结](2026-12/12-25-huangguo-aac-recovery/summary.md) |
| [12-25-jmcomic-search-cover](2026-12/12-25-jmcomic-search-cover/prd.md) | review | 搜索结果按需查看封面；离线/本机验证不代表真实图床验收。 | [总结](2026-12/12-25-jmcomic-search-cover/summary.md) |
| [12-25-media-detail-performance](2026-12/12-25-media-detail-performance/prd.md) | review | 漫集、剧集、合集详情在同库对比下优化；真实 NAS 延迟待测。 | [总结](2026-12/12-25-media-detail-performance/summary.md) |
| [12-25-media-workflow-list-performance](2026-12/12-25-media-workflow-list-performance/prd.md) | review | 优化媒体/下载/待处理列表；真实 BT 与目标 NAS 吞吐待验。 | [总结](2026-12/12-25-media-workflow-list-performance/summary.md) |
| [12-25-nas-auto-e5ef5db-release](2026-12/12-25-nas-auto-e5ef5db-release/prd.md) | completed | 生产发布 e5ef5db 并仅清理无引用镜像；属于历史时点记录。 | [总结](2026-12/12-25-nas-auto-e5ef5db-release/summary.md) |
| [12-25-nas-auto-fe5018e-release](2026-12/12-25-nas-auto-fe5018e-release/prd.md) | completed | 三个自有服务上线 AAC 修复并处理静态权限问题；真实任务未重试。 | [总结](2026-12/12-25-nas-auto-fe5018e-release/summary.md) |
| [12-25-oci-comic-download-trace](2026-12/12-25-oci-comic-download-trace/prd.md) | completed | 修复 0 页上游统计导致的目录误拒并实测生产预览；未创建下载/入库任务。 | [总结](2026-12/12-25-oci-comic-download-trace/summary.md) |
| [12-25-oci-free-usage-audit](2026-12/12-25-oci-free-usage-audit/prd.md) | completed | 只读核对 OCI 计量、资源与免费额度；未改云资源或配额。 | [总结](2026-12/12-25-oci-free-usage-audit/summary.md) |
| [12-25-oci-nas-downloads-storage](2026-12/12-25-oci-nas-downloads-storage/prd.md) | completed | 下载目录迁至数据盘并核验消费者共享/权限；未做实例重启验收。 | [总结](2026-12/12-25-oci-nas-downloads-storage/summary.md) |
| [12-25-oci-remove-historical-volumes](2026-12/12-25-oci-remove-historical-volumes/prd.md) | completed | 只读确认两个历史收费卷已删除；本任务未再改云资源。 | [总结](2026-12/12-25-oci-remove-historical-volumes/summary.md) |
| [12-25-oci-uav-e24ad4e6-aac-diagnosis](2026-12/12-25-oci-uav-e24ad4e6-aac-diagnosis/prd.md) | completed | 只读定位黄果 AAC 解码故障；恢复由另一个任务完成。 | [总结](2026-12/12-25-oci-uav-e24ad4e6-aac-diagnosis/summary.md) |
| [12-25-reader-navigation-performance](2026-12/12-25-reader-navigation-performance/prd.md) | review | 优化漫画/视频导航与页图读取；下载完整脚本超限请求仍有 Windows 连接重置边界。 | [总结](2026-12/12-25-reader-navigation-performance/summary.md) |
| [12-25-service-log-settings](2026-12/12-25-service-log-settings/prd.md) | review | 本机完成日志聚合配置和轮询降噪；Linux socket/目标部署待验。 | [总结](2026-12/12-25-service-log-settings/summary.md) |
| [12-26-comic-reader-chapter-navigation](2026-12/12-26-comic-reader-chapter-navigation/prd.md) | review | 阅读器支持章内翻页并跨章；Edge 本机验证，目标设备未部署。 | [总结](2026-12/12-26-comic-reader-chapter-navigation/summary.md) |
| [12-26-nas-production-trace-6c2a](2026-12/12-26-nas-production-trace-6c2a/prd.md) | planning | 实际发布异步漫画预览与 40000 页预算；保留原状态并注明私有证据边界。 | [总结](2026-12/12-26-nas-production-trace-6c2a/summary.md) |
| [12-26-oci-nas-media-storage](2026-12/12-26-oci-nas-media-storage/prd.md) | completed | 普通媒体和托管资源目录直接迁移数据盘并核验共享 inode/权限。 | [总结](2026-12/12-26-oci-nas-media-storage/summary.md) |
| [12-26-oci-nas-runtime-storage](2026-12/12-26-oci-nas-runtime-storage/prd.md) | completed | OCI 运行目录迁移到数据盘；系统盘旧副本仍保留，未释放空间。 | [总结](2026-12/12-26-oci-nas-runtime-storage/summary.md) |
| [12-27-fnos-product-ui-gap](2026-12/12-27-fnos-product-ui-gap/prd.md) | planning | 只交付产品差距评估；首次使用向导和用户指标未实现/测量。 | [总结](2026-12/12-27-fnos-product-ui-gap/summary.md) |
| [12-27-nas-auto-0b3ef69-release](2026-12/12-27-nas-auto-0b3ef69-release/prd.md) | review | 实际生产发布与镜像清理完成；状态保留 review，在线版本未重新核查。 | [总结](2026-12/12-27-nas-auto-0b3ef69-release/summary.md) |
| [12-27-navigation-task-experience](2026-12/12-27-navigation-task-experience/prd.md) | review | 内容任务入口本机交付并恢复原首页布局；真实 qB/NAS 走查待做。 | [总结](2026-12/12-27-navigation-task-experience/summary.md) |
| [12-27-scheduled-record-cleanup](2026-12/12-27-scheduled-record-cleanup/prd.md) | review | 三类历史记录可配置定时清理并通过本机验证；生产时区/NAS 待验。 | [总结](2026-12/12-27-scheduled-record-cleanup/summary.md) |
| [12-28-archive-december-2026](2026-12/12-28-archive-december-2026/prd.md) | planning | 批次归档、月度总结与索引维护；本次未运行产品测试。 | [总结](2026-12/12-28-archive-december-2026/summary.md) |

## 此前归档任务

| 任务与PRD | 原状态 | 实际交付/后续要点 | 总结入口 |
| --- | --- | --- | --- |
| [11-27-jmcomic-enable-runtime](2026-12/11-27-jmcomic-enable-runtime/prd.md) | review | 实际交付、复用规则、历史验证与目标环境待办见独立总结；不按状态推断。 | [总结](2026-12/11-27-jmcomic-enable-runtime/summary.md) |
| [11-27-windows-uav-auto-init](2026-12/11-27-windows-uav-auto-init/prd.md) | review | 实际交付、复用规则、历史验证与目标环境待办见独立总结；不按状态推断。 | [总结](2026-12/11-27-windows-uav-auto-init/summary.md) |
| [11-30-family-sharing](2026-12/11-30-family-sharing/prd.md) | review | 实际交付、复用规则、历史验证与目标环境待办见独立总结；不按状态推断。 | [总结](2026-12/11-30-family-sharing/summary.md) |
| [11-30-nas-capability-gap-assessment](2026-12/11-30-nas-capability-gap-assessment/prd.md) | review | 实际交付、复用规则、历史验证与目标环境待办见独立总结；不按状态推断。 | [总结](2026-12/11-30-nas-capability-gap-assessment/summary.md) |
| [12-01-jmcomic-download-error-diagnostics](2026-12/12-01-jmcomic-download-error-diagnostics/prd.md) | review | 实际交付、复用规则、历史验证与目标环境待办见独立总结；不按状态推断。 | [总结](2026-12/12-01-jmcomic-download-error-diagnostics/summary.md) |
| [12-01-uav-full-integration](2026-12/12-01-uav-full-integration/prd.md) | review | 实际交付、复用规则、历史验证与目标环境待办见独立总结；不按状态推断。 | [总结](2026-12/12-01-uav-full-integration/summary.md) |
| [12-01-uav-video-preview-resource-error](2026-12/12-01-uav-video-preview-resource-error/prd.md) | planning | 实际交付、复用规则、历史验证与目标环境待办见独立总结；不按状态推断。 | [总结](2026-12/12-01-uav-video-preview-resource-error/summary.md) |
| [12-01-usability-automation-plan](2026-12/12-01-usability-automation-plan/prd.md) | planning | 实际交付、复用规则、历史验证与目标环境待办见独立总结；不按状态推断。 | [总结](2026-12/12-01-usability-automation-plan/summary.md) |
| [12-02-all-tasks-archive](2026-12/12-02-all-tasks-archive/prd.md) | planning | 本批归档与总结维护；只验文档/引用/材料完整性，不重跑产品或设备测试。 | [总结](2026-12/12-02-all-tasks-archive/summary.md) |
| [12-02-attention-center](2026-12/12-02-attention-center/prd.md) | review | 实际交付、复用规则、历史验证与目标环境待办见独立总结；不按状态推断。 | [总结](2026-12/12-02-attention-center/summary.md) |
| [12-02-capability-settings](2026-12/12-02-capability-settings/prd.md) | review | 实际交付、复用规则、历史验证与目标环境待办见独立总结；不按状态推断。 | [总结](2026-12/12-02-capability-settings/summary.md) |
| [12-02-external-auto-import](2026-12/12-02-external-auto-import/prd.md) | review | 实际交付、复用规则、历史验证与目标环境待办见独立总结；不按状态推断。 | [总结](2026-12/12-02-external-auto-import/summary.md) |
| [12-02-subscription-templates](2026-12/12-02-subscription-templates/prd.md) | review | 实际交付、复用规则、历史验证与目标环境待办见独立总结；不按状态推断。 | [总结](2026-12/12-02-subscription-templates/summary.md) |
| [12-02-target-preferences](2026-12/12-02-target-preferences/prd.md) | review | 实际交付、复用规则、历史验证与目标环境待办见独立总结；不按状态推断。 | [总结](2026-12/12-02-target-preferences/summary.md) |
| [12-02-usability-automation](2026-12/12-02-usability-automation/prd.md) | review | 实际交付、复用规则、历史验证与目标环境待办见独立总结；不按状态推断。 | [总结](2026-12/12-02-usability-automation/summary.md) |
| [00-bootstrap-guidelines](2026-11/00-bootstrap-guidelines/prd.md) | in_progress | 已有可执行契约优先；通用指南模板仍有未填项，后续从真实代码补例，不把 bootstrap 归档当全部规范已完善。 | [总结](2026-11/ARCHIVE-SUMMARY.md) |
| [11-17-bt-download](2026-11/11-17-bt-download/prd.md) | review | qB 传输与应用发布/入库分离；所选清单门禁在下载禁用后仍有效。 | [总结](2026-11/ARCHIVE-SUMMARY.md) |
| [11-17-music-support](2026-11/11-17-music-support/prd.md) | review | 音乐复用既有 Item、duration、个人状态与鉴权 Range；不改写原音频。 | [总结](2026-11/ARCHIVE-SUMMARY.md) |
| [11-17-nas-content-plan](2026-11/11-17-nas-content-plan/prd.md) | review | 复用五类媒体与单一 Go/SQLite 运行时；按真实设备里程碑验收。 | [总结](2026-11/ARCHIVE-SUMMARY.md) |
| [11-18-bt-engine-bootstrap](2026-11/11-18-bt-engine-bootstrap/prd.md) | review | 固定助手与模板、先写意图再部署；识别实际资源归属，容器运行不等于 API 已连接。 | [总结](2026-11/ARCHIVE-SUMMARY.md) |
| [11-18-password-policy](2026-11/11-18-password-policy/prd.md) | review | 新密码严格 ASCII/长度/四类策略；旧密码登录兼容，原字节不 trim。 | [总结](2026-11/ARCHIVE-SUMMARY.md) |
| [11-18-project-local-runtime](2026-11/11-18-project-local-runtime/prd.md) | review | 所有本地工具先继承 project_env，将受控缓存/临时目录限定在 .runtime。 | [总结](2026-11/ARCHIVE-SUMMARY.md) |
| [11-18-session-temp-cleanup](2026-11/11-18-session-temp-cleanup/prd.md) | review | 先精确预览，再校验所有权/活动进程/文件变化；不按目录年龄通删。 | [总结](2026-11/ARCHIVE-SUMMARY.md) |
| [11-18-torrent-search](2026-11/11-18-torrent-search/prd.md) | review | 搜索返回短期私有结果 ID，经原持久下载意图链路提交，不泄露来源秘密。 | [总结](2026-11/ARCHIVE-SUMMARY.md) |
| [11-18-windows-complete-exit](2026-11/11-18-windows-complete-exit/prd.md) | review | 退出以 handler、worker、自有进程树、文件句柄与数据租约真正释放为准。 | [总结](2026-11/ARCHIVE-SUMMARY.md) |
| [11-18-windows-one-click](2026-11/11-18-windows-one-click/prd.md) | review | 共享生命周期和包路径构建；交叉编译、Windows 本机与 NAS 运行分别记证据。 | [总结](2026-11/ARCHIVE-SUMMARY.md) |
| [11-19-collection-core](2026-11/11-19-collection-core/prd.md) | completed | 稳定 UUID/不可变输入/修订对账；acquired、published、imported 独立。 | [总结](2026-11/ARCHIVE-SUMMARY.md) |
| [11-19-collection-file-import](2026-11/11-19-collection-file-import/prd.md) | in_progress | register 与 copy 分离，远程只 copy；真实云盘/NAS卷及故障验收仍待补。 | [总结](2026-11/ARCHIVE-SUMMARY.md) |
| [11-19-collection-release](2026-11/11-19-collection-release/prd.md) | in_progress | 保留 UI/集成成果；真实 Docker、NAS ACL、整条部署链路仍待验收。 | [总结](2026-11/ARCHIVE-SUMMARY.md) |
| [11-19-collection-rss-bt](2026-11/11-19-collection-rss-bt/prd.md) | completed | RSS 初次建立基线、补历史显式执行；无歧义规则与原 BT 所有权并存。 | [总结](2026-11/ARCHIVE-SUMMARY.md) |
| [11-19-collection-web](2026-11/11-19-collection-web/prd.md) | completed | 固定工具、有限条目/预算、公网访问边界；缺能力只禁用对应适配器。 | [总结](2026-11/ARCHIVE-SUMMARY.md) |
| [11-19-plugin-market-fnos-plan](2026-11/11-19-plugin-market-fnos-plan/prd.md) | planning | 仍属规划；固定插件/容器成功不等于通用市场或任意 FPK 兼容。 | [总结](2026-11/ARCHIVE-SUMMARY.md) |
| [11-19-resource-collection-plan](2026-11/11-19-resource-collection-plan/prd.md) | in_progress | 复用统一获取/发布/入库架构；全平台首期验收尚未全部完成。 | [总结](2026-11/ARCHIVE-SUMMARY.md) |
| [11-19-windows-desktop-icon](2026-11/11-19-windows-desktop-icon/prd.md) | review | 图标资源与生成器字节一致；区分 API 验证和物理托盘/Explorer 验收。 | [总结](2026-11/ARCHIVE-SUMMARY.md) |
| [11-20-collection-component-install](2026-11/11-20-collection-component-install/prd.md) | review | 主服务不持 Docker socket；模板/挂载/卷归属受控，部署与鉴权连接独立。 | [总结](2026-11/ARCHIVE-SUMMARY.md) |
| [11-20-collection-external-api](2026-11/11-20-collection-external-api/prd.md) | review | 固定版本/类型 API、外部套件保留编排权；fixture 不代表真实实例验收。 | [总结](2026-11/ARCHIVE-SUMMARY.md) |
| [11-20-cross-platform-manual](2026-11/11-20-cross-platform-manual/prd.md) | completed | 跨平台工作流只手动触发，不能借构建调整恢复自动发布。 | [总结](2026-11/ARCHIVE-SUMMARY.md) |
| [11-20-password-visibility](2026-11/11-20-password-visibility/prd.md) | 原状态未在本批补取 | 共享密码显隐组件与界面验证已有交付；全部API为隔离夹具，未验证物理设备/密码管理器。 | [总结](2026-11/ARCHIVE-SUMMARY.md) |
| [11-20-powershell-dev-encoding](2026-11/11-20-powershell-dev-encoding/prd.md) | completed | 中文脚本 BOM 与 PowerShell 5.1/7 分别验证，不只看一种解析器。 | [总结](2026-11/ARCHIVE-SUMMARY.md) |
| [11-20-powershell-npm-arguments](2026-11/11-20-powershell-npm-arguments/prd.md) | completed | 核对真实 npm.ps1→Node/Vite argv、HTTP 资源与退出码，不只看 ready 日志。 | [总结](2026-11/ARCHIVE-SUMMARY.md) |
| [11-20-vite-proxy-origin](2026-11/11-20-vite-proxy-origin/prd.md) | completed | changeOrigin:false 保留 Host/Origin；不为开发代理放宽后端同源门禁。 | [总结](2026-11/ARCHIVE-SUMMARY.md) |
| [11-23-nas-account-lifecycle](2026-11/11-23-nas-account-lifecycle/prd.md) | completed | 本机改密/会话/离线重置已交付；凭据修订与 CAS 防竞态，Linux/NAS 待验。 | [总结](2026-11/ARCHIVE-SUMMARY.md) |
| [11-23-nas-backup-recovery](2026-11/11-23-nas-backup-recovery/prd.md) | in_progress | 仅三个备份基础切片本机落地；执行器/调度/轮转/恢复闭环尚未完成。 | [总结](2026-11/ARCHIVE-SUMMARY.md) |
| [11-23-nas-component-maintenance](2026-11/11-23-nas-component-maintenance/prd.md) | planning | S12 规划：先状态/单组件停启，再受控升级；维护动作匹配恢复点。 | [总结](2026-11/ARCHIVE-SUMMARY.md) |
| [11-23-nas-events-notifications](2026-11/11-23-nas-events-notifications/prd.md) | planning | S04 规划/只读研究：先事件存储，通知默认关；不反向阻塞备份主体。 | [总结](2026-11/ARCHIVE-SUMMARY.md) |
| [11-23-nas-evolution-plan](2026-11/11-23-nas-evolution-plan/prd.md) | in_progress | 保留 S01→M1/M2/M3 出口和切片依赖；可独立能力不必串行互等。 | [总结](2026-11/ARCHIVE-SUMMARY.md) |
| [11-23-nas-external-auto-import](2026-11/11-23-nas-external-auto-import/prd.md) | planning | S09 规划：可信完成根、试运行、首期只 register，并验证真实 itemIds。 | [总结](2026-11/ARCHIVE-SUMMARY.md) |
| [11-23-nas-feature-gap-assessment](2026-11/11-23-nas-feature-gap-assessment/prd.md) | completed | 历史优先级依据；S02/S03 后续已变化，不能把 11-23 评估当完整现状。 | [总结](2026-11/ARCHIVE-SUMMARY.md) |
| [11-23-nas-library-management](2026-11/11-23-nas-library-management/prd.md) | planning | S08 规划：现有字段筛选可先行；重关联保留身份，批量操作保持原子边界。 | [总结](2026-11/ARCHIVE-SUMMARY.md) |
| [11-23-nas-local-metadata](2026-11/11-23-nas-local-metadata/prd.md) | planning | S06 规划：预览/来源/人工值/锁定；用户上传资产需独立恢复责任。 | [总结](2026-11/ARCHIVE-SUMMARY.md) |
| [11-23-nas-rule-guidance](2026-11/11-23-nas-rule-guidance/prd.md) | planning | S11 规划：解释复用真实 evaluator；未知预期集数不显示假 100%。 | [总结](2026-11/ARCHIVE-SUMMARY.md) |
| [11-23-nas-storage-maintenance](2026-11/11-23-nas-storage-maintenance/prd.md) | planning | S10 规划：先只读容量口径，再精确归档清理；索引减少不等于媒体空间释放。 | [总结](2026-11/ARCHIVE-SUMMARY.md) |
| [11-23-nas-subtitles-diagnostics](2026-11/11-23-nas-subtitles-diagnostics/prd.md) | planning | S07 规划：有界诊断、授权字幕、播放器资源回收；同目录不等于 sidecar 已发布。 | [总结](2026-11/ARCHIVE-SUMMARY.md) |
| [11-23-nas-validation-baseline](2026-11/11-23-nas-validation-baseline/prd.md) | completed | 隔离实例/进程所有权/断言与四态报告已落地；真实 NAS 门禁仍待验。 | [总结](2026-11/ARCHIVE-SUMMARY.md) |
| [11-23-nas-work-catalog](2026-11/11-23-nas-work-catalog/prd.md) | planning | S05 规划：保留 item_id 和文件视图；作品/季集/多版本显式关联，歧义不静默合并。 | [总结](2026-11/ARCHIVE-SUMMARY.md) |
| [11-25-jmcomic-advanced](2026-11/11-25-jmcomic-advanced/prd.md) | review | 冻结选章；可信页恢复和分章分布核对；新增可选字段保持历史意图摘要兼容。 | [总结](2026-11/ARCHIVE-SUMMARY.md) |
| [11-25-jmcomic-plugin](2026-11/11-25-jmcomic-plugin/prd.md) | review | 固定可选适配器复用发布和阅读器；真实依赖 fixture 不等于真实站点/NAS 验收。 | [总结](2026-11/ARCHIVE-SUMMARY.md) |
| [11-25-uav-downloader-plugin](2026-11/11-25-uav-downloader-plugin/prd.md) | review | 规范单集身份、有限 HLS/relay、离线解码后发布；搜索成功不等于下载验收。 | [总结](2026-11/ARCHIVE-SUMMARY.md) |
| [11-26-bt-windows-native](2026-11/11-26-bt-windows-native/prd.md) | review | 只连接外部引擎；按引擎路径格式比较，不按宿主 OS 推断；真实 peers 待验。 | [总结](2026-11/ARCHIVE-SUMMARY.md) |
| [11-26-jmcomic-windows-native](2026-11/11-26-jmcomic-windows-native/prd.md) | review | 私有 Python 材料闭包、真实探测和自有 worker；原 disabled/external 不自动启用。 | [总结](2026-11/ARCHIVE-SUMMARY.md) |
| [11-26-runtime-slim](2026-11/11-26-runtime-slim/prd.md) | completed | 保留运行材料/许可证/验证产物和 S03 唯一暂停草稿；摘要保留不等于重新回归。 | [总结](2026-11/ARCHIVE-SUMMARY.md) |
| [11-26-uav-windows-native](2026-11/11-26-uav-windows-native/prd.md) | review | 多插件独立降级、UAV 材料来源身份及 release schema 3；完整发行/干净机另验。 | [总结](2026-11/ARCHIVE-SUMMARY.md) |
| [11-26-windows-dotenv](2026-11/11-26-windows-dotenv/prd.md) | review | 真实 EXE 同级只读启动快照；CLI > 进程变量存在性 > .env > 保存值 > 默认。 | [总结](2026-11/ARCHIVE-SUMMARY.md) |
| [11-26-windows-portable-profile](2026-11/11-26-windows-portable-profile/prd.md) | review | 默认 EXE 同级 qiku-data；保留 profile/instanceId，不静默回退或改写已有绝对路径。 | [总结](2026-11/ARCHIVE-SUMMARY.md) |
| [11-27-trellis-archive-lessons](2026-11/11-27-trellis-archive-lessons/prd.md) | 原状态见历史总结 | 50项复盘、原状态/关系快照和归档前总结规则已沉淀；历史52项以原材料为准。 | [总结](2026-11/11-27-trellis-archive-lessons/summary.md) |
| [11-27-windows-uav-fake-ip-repair](2026-11/11-27-windows-uav-fake-ip-repair/prd.md) | review | 修复限本机 DNS 定向配置；公网校验仍拒绝 Fake-IP，搜索/下载分别验收。 | [总结](2026-11/ARCHIVE-SUMMARY.md) |
| [11-27-windows-uav-local-repair](2026-11/11-27-windows-uav-local-repair/prd.md) | review | 先核对运行材料再分层排查；本机补齐不等于正式离线发行或真实下载成功。 | [总结](2026-11/ARCHIVE-SUMMARY.md) |
| [12-07-codex-instabox-ssh](2026-12/12-07-codex-instabox-ssh/prd.md) | review | 系统SSH及客户端持久配置；当时应用内加载与远程运行时待验。 | [总结](2026-12/12-07-codex-instabox-ssh/summary.md) |
| [12-07-remote-bt-initialize](2026-12/12-07-remote-bt-initialize/prd.md) | review | 目标两引擎初始化及Key兼容修复；Jackett站点/真实载荷仍需配置验收。 | [总结](2026-12/12-07-remote-bt-initialize/summary.md) |
| [12-07-remote-docker-deploy](2026-12/12-07-remote-docker-deploy/prd.md) | review | 三服务真实部署及显式公网来源；保留初次schema8/users0历史事实。 | [总结](2026-12/12-07-remote-docker-deploy/summary.md) |
| [12-07-remote-moviepilot](2026-12/12-07-remote-moviepilot/prd.md) | in_progress | 固定MoviePilot和API慢搜索修复已上线；站点认证/下载入库未完成。 | [总结](2026-12/12-07-remote-moviepilot/summary.md) |
| [12-08-comic-reader-groups](2026-12/12-08-comic-reader-groups/prd.md) | review | 300页默认分组、有界图片加载和准确位置；真实605页80项验收。 | [总结](2026-12/12-08-comic-reader-groups/summary.md) |
| [12-08-instabox-image-retention](2026-12/12-08-instabox-image-retention/prd.md) | review | 默认预览保留镜像脚本及18替身场景；未执行真实删除。 | [总结](2026-12/12-08-instabox-image-retention/summary.md) |
| [12-08-instabox-jable-preview](2026-12/12-08-instabox-jable-preview/prd.md) | review | 固定媒体传输修复生产预览；未创建生产下载。 | [总结](2026-12/12-08-instabox-jable-preview/summary.md) |
| [12-08-instabox-jmcomic-directory](2026-12/12-08-instabox-jmcomic-directory/prd.md) | review | 空目录有界换节点与显式恢复；真实隔离438/162页下载，生产未发布。 | [总结](2026-12/12-08-instabox-jmcomic-directory/summary.md) |
| [12-08-instabox-latest-deploy](2026-12/12-08-instabox-latest-deploy/prd.md) | review | 91681dc上线、真实schema8到9；系统层复用和回退材料如实保留。 | [总结](2026-12/12-08-instabox-latest-deploy/summary.md) |
| [12-08-jmcomic-import-title](2026-12/12-08-jmcomic-import-title/prd.md) | review | 持久主标题精确入库，保留数字路径、条目身份及用户状态。 | [总结](2026-12/12-08-jmcomic-import-title/summary.md) |
| [12-08-nas-content-recycle-bin](2026-12/12-08-nas-content-recycle-bin/prd.md) | review | 同卷回收及保留期/schema9；完整manifest保护，真实rw/故障仍待验。 | [总结](2026-12/12-08-nas-content-recycle-bin/summary.md) |
| [12-08-remote-jmcomic-space](2026-12/12-08-remote-jmcomic-space/prd.md) | in_progress | 空间任务原清单未闭合；重复409只读导航原任务已实现部署。 | [总结](2026-12/12-08-remote-jmcomic-space/summary.md) |
| [12-08-remote-uav-download-space](2026-12/12-08-remote-uav-download-space/prd.md) | review | 未知大小零预留、实时和最终门禁；已部署，原生产失败未重试。 | [总结](2026-12/12-08-remote-uav-download-space/summary.md) |
| [12-08-simular-box-docker](2026-12/12-08-simular-box-docker/prd.md) | planning | 仅PRD计划，无安装或普通账户授权验收证据，全部实施待续。 | [总结](2026-12/12-08-simular-box-docker/summary.md) |
| [12-09-huangguo-response-fix](2026-12/12-09-huangguo-response-fix/prd.md) | in_progress | 虽in_progress，分页/固定诊断及worker上线已有生产搜索证据。 | [总结](2026-12/12-09-huangguo-response-fix/summary.md) |
| [12-09-instabox-latest-deploy-1209](2026-12/12-09-instabox-latest-deploy-1209/prd.md) | review | b7864e8三服务及schema10上线，5条视频标题精确恢复。 | [总结](2026-12/12-09-instabox-latest-deploy-1209/summary.md) |
| [12-09-jmcomic-batch-download](2026-12/12-09-jmcomic-batch-download/prd.md) | review | 最多10本跨页多选，冻结UUID/body，71浏览器/25状态。 | [总结](2026-12/12-09-jmcomic-batch-download/summary.md) |
| [12-09-media-albums](2026-12/12-09-media-albums/prd.md) | review | 三类个人合集/schema10，实时ACL与回收过滤；目标迁移后另有部署证据。 | [总结](2026-12/12-09-media-albums/summary.md) |
| [12-09-trellis-private-connections](2026-12/12-09-trellis-private-connections/prd.md) | review | 连接值移入忽略文件、文档别名化；不清理已有Git历史。 | [总结](2026-12/12-09-trellis-private-connections/summary.md) |
| [12-09-uav-batch-download](2026-12/12-09-uav-batch-download/prd.md) | review | 最多10条跨页多选，部分失败/未知受理恢复，86浏览器/12入库。 | [总结](2026-12/12-09-uav-batch-download/summary.md) |
| [12-09-uav-download-progress](2026-12/12-09-uav-download-progress/prd.md) | review | 真实TSV字节/分片与独立阶段；未知总量不虚构百分比。 | [总结](2026-12/12-09-uav-download-progress/summary.md) |
| [12-09-uav-import-title](2026-12/12-09-uav-import-title/prd.md) | review | 统一获取标题门禁，精确历史修正保留路径/个人状态。 | [总结](2026-12/12-09-uav-import-title/summary.md) |
| [12-10-instabox-latest-deploy-1210](2026-12/12-10-instabox-latest-deploy-1210/prd.md) | review | 2ca7f22仅主应用上线，31资产字节验证，未生产登录播放。 | [总结](2026-12/12-10-instabox-latest-deploy-1210/summary.md) |
| [12-10-plugin-nas-private-network](2026-12/12-10-plugin-nas-private-network/prd.md) | review | 按来源私网授权/冻结及隔离代理已本地验收；0c10796未有目标部署证据。 | [总结](2026-12/12-10-plugin-nas-private-network/summary.md) |
| [12-10-video-stream-player](2026-12/12-10-video-stream-player/prd.md) | review | Range及FLV/TS MSE、受限续播/生命周期补丁；已随后续任务上线。 | [总结](2026-12/12-10-video-stream-player/summary.md) |
| [12-10-all-tasks-archive-1210](2026-12/12-10-all-tasks-archive-1210/prd.md) | planning | 25原活动加维护自身归档、93项导航；只做文档/摘要/引用和隐私核验。 | [总结](2026-12/12-10-all-tasks-archive-1210/summary.md) |

## 2026-12-21 批次（42 项）

| 任务与 PRD | 原状态 | 实际交付 / 边界 | 总结入口 |
| --- | --- | --- | --- |
| [12-10-browser-chunk-download](2026-12/12-10-browser-chunk-download/prd.md) | review | 原文件达到 64 MiB 且浏览器支持时，以 8 MiB 顺序 Range 写盘 | [任务回顾](2026-12/12-10-browser-chunk-download/summary.md)、[批次详表](2026-12/ARCHIVE-SUMMARY-2026-12-21.md#12-月-10-日任务) |
| [12-10-instabox-latest-deploy-1210-r2](2026-12/12-10-instabox-latest-deploy-1210-r2/prd.md) | review | 12 月 10 日通过 `ssh instabox` 发布 `17f6084` 三服务，schema 10→12 | [任务回顾](2026-12/12-10-instabox-latest-deploy-1210-r2/summary.md)、[批次详表](2026-12/ARCHIVE-SUMMARY-2026-12-21.md#12-月-10-日任务) |
| [12-10-jmcomic-page-budget](2026-12/12-10-jmcomic-page-budget/prd.md) | completed | 默认预算 1500 页，来源可调 | [任务回顾](2026-12/12-10-jmcomic-page-budget/summary.md)、[批次详表](2026-12/ARCHIVE-SUMMARY-2026-12-21.md#12-月-10-日任务) |
| [12-10-local-media-upload](2026-12/12-10-local-media-upload/prd.md) | review | 视频、漫画、小说、图片共用可恢复分片，独立可写根、确认账本、禁止覆盖发布及扫描入库 | [任务回顾](2026-12/12-10-local-media-upload/summary.md)、[批次详表](2026-12/ARCHIVE-SUMMARY-2026-12-21.md#12-月-10-日任务) |
| [12-10-managed-media-recycle](2026-12/12-10-managed-media-recycle/prd.md) | review | 允许通过发布门禁的精确下载/采集条目回收 | [任务回顾](2026-12/12-10-managed-media-recycle/summary.md)、[批次详表](2026-12/ARCHIVE-SUMMARY-2026-12-21.md#12-月-10-日任务) |
| [12-10-upload-settings](2026-12/12-10-upload-settings/prd.md) | review | 上传默认启用，专属持久卷 | [任务回顾](2026-12/12-10-upload-settings/summary.md)、[批次详表](2026-12/ARCHIVE-SUMMARY-2026-12-21.md#12-月-10-日任务) |
| [12-10-video-series](2026-12/12-10-video-series/prd.md) | review | 下载意图→入库季集→纠错/分页→播放器选集与上下集 | [任务回顾](2026-12/12-10-video-series/summary.md)、[批次详表](2026-12/ARCHIVE-SUMMARY-2026-12-21.md#12-月-10-日任务) |
| [12-11-first-screen-loading](2026-12/12-11-first-screen-loading/prd.md) | planning | 仅有首屏等待链调查与优化计划；无实现、性能采样或回归证据 | [任务复盘](2026-12/12-11-first-screen-loading/summary.md)、[需求记录](2026-12/12-11-first-screen-loading/prd.md) |
| [12-11-huangguo-download-retry](2026-12/12-11-huangguo-download-retry/prd.md) | planning | 同任务优先按有效清单和分片账本续传 | [任务回顾](2026-12/12-11-huangguo-download-retry/summary.md)、[批次详表](2026-12/ARCHIVE-SUMMARY-2026-12-21.md#12-月-11-日任务) |
| [12-11-instabox-latest-deploy-1211](2026-12/12-11-instabox-latest-deploy-1211/prd.md) | planning | 原状态 planning，证据为 `baf0ba6` 三服务已切换 | [任务回顾](2026-12/12-11-instabox-latest-deploy-1211/summary.md)、[批次详表](2026-12/ARCHIVE-SUMMARY-2026-12-21.md#12-月-11-日任务) |
| [12-11-job-task-recovery](2026-12/12-11-job-task-recovery/prd.md) | review | 可恢复已取消的非 BT 任务并保留原操作 ID | [任务回顾](2026-12/12-11-job-task-recovery/summary.md)、[批次详表](2026-12/ARCHIVE-SUMMARY-2026-12-21.md#12-月-11-日任务) |
| [12-11-recycle-write-fix](2026-12/12-11-recycle-write-fix/prd.md) | planning | 原状态 planning，已有生产变更：仅使同卷 `/collection/complete` 子挂载可写，父状态根和其他媒体仍只读。 | [任务回顾](2026-12/12-11-recycle-write-fix/summary.md)、[批次详表](2026-12/ARCHIVE-SUMMARY-2026-12-21.md#12-月-11-日任务) |
| [12-11-runtime-slim](2026-12/12-11-runtime-slim/prd.md) | completed | 清理可重建的本机运行缓存，保留插件、唯一草稿、业务数据、源码包和实际验收 | [任务回顾](2026-12/12-11-runtime-slim/summary.md)、[批次详表](2026-12/ARCHIVE-SUMMARY-2026-12-21.md#12-月-11-日任务) |
| [12-11-validation-scripts-slim](2026-12/12-11-validation-scripts-slim/prd.md) | completed | 合并 JMComic/UAV 重复入口，保留独立场景断言 | [任务回顾](2026-12/12-11-validation-scripts-slim/summary.md)、[批次详表](2026-12/ARCHIVE-SUMMARY-2026-12-21.md#12-月-11-日任务) |
| [12-12-cloudflare-nas-https](2026-12/12-12-cloudflare-nas-https/prd.md) | completed | Caddy 接入 NAS HTTPS，Cloudflare Full (strict)，固定镜像及证书卷 | [任务回顾](2026-12/12-12-cloudflare-nas-https/summary.md)、[批次详表](2026-12/ARCHIVE-SUMMARY-2026-12-21.md#12-月-12-日任务) |
| [12-12-moviepilot-https](2026-12/12-12-moviepilot-https/prd.md) | completed | 新增独立 MoviePilot HTTPS，延用相同代理和源证书校验 | [任务回顾](2026-12/12-12-moviepilot-https/summary.md)、[批次详表](2026-12/ARCHIVE-SUMMARY-2026-12-21.md#12-月-12-日任务) |
| [12-12-oci-cli-install](2026-12/12-12-oci-cli-install/prd.md) | completed | 本机隔离安装 OCI CLI 3.98.0，校验安装包，既有用户 PATH 保留 | [任务回顾](2026-12/12-12-oci-cli-install/summary.md)、[批次详表](2026-12/ARCHIVE-SUMMARY-2026-12-21.md#12-月-12-日任务) |
| [12-12-oci-n8n-https](2026-12/12-12-oci-n8n-https/prd.md) | completed | 独立 n8n、runner、PostgreSQL 卷与网络 | [任务回顾](2026-12/12-12-oci-n8n-https/summary.md)、[批次详表](2026-12/ARCHIVE-SUMMARY-2026-12-21.md#12-月-12-日任务) |
| [12-12-oracle-admin-ingress](2026-12/12-12-oracle-admin-ingress/prd.md) | completed | OCI 规则和宿主桥接分层配置 | [任务回顾](2026-12/12-12-oracle-admin-ingress/summary.md)、[批次详表](2026-12/ARCHIVE-SUMMARY-2026-12-21.md#12-月-12-日任务) |
| [12-12-oracle-auto-compose](2026-12/12-12-oracle-auto-compose/prd.md) | completed | OCI ARM64 三自有服务及六个助手管理组件 | [任务回顾](2026-12/12-12-oracle-auto-compose/summary.md)、[批次详表](2026-12/ARCHIVE-SUMMARY-2026-12-21.md#12-月-12-日任务) |
| [12-13-download-runtime-settings](2026-12/12-13-download-runtime-settings/prd.md) | review | 管理端 66 项下载策略热更新 | [任务回顾](2026-12/12-13-download-runtime-settings/summary.md)、[批次详表](2026-12/ARCHIVE-SUMMARY-2026-12-21.md#12-月-13-日任务) |
| [12-13-huangguo-segment-stall](2026-12/12-13-huangguo-segment-stall/prd.md) | review | 修正分片尾部断流续传 | [任务回顾](2026-12/12-13-huangguo-segment-stall/summary.md)、[批次详表](2026-12/ARCHIVE-SUMMARY-2026-12-21.md#12-月-13-日任务) |
| [12-13-jmcomic-address-settings](2026-12/12-13-jmcomic-address-settings/prd.md) | completed | 来源级配置站点/API/图床，自发现和手动刷新显示实际生效快照 | [任务回顾](2026-12/12-13-jmcomic-address-settings/summary.md)、[批次详表](2026-12/ARCHIVE-SUMMARY-2026-12-21.md#12-月-13-日任务) |
| [12-13-jmcomic-huangguo-download-limits](2026-12/12-13-jmcomic-huangguo-download-limits/prd.md) | completed | 只交付代码/文档分析：共享门禁与两插件的数值、入口与调用链 | [任务回顾](2026-12/12-13-jmcomic-huangguo-download-limits/summary.md)、[批次详表](2026-12/ARCHIVE-SUMMARY-2026-12-21.md#12-月-13-日任务) |
| [12-13-jmcomic-target-address](2026-12/12-13-jmcomic-target-address/prd.md) | completed | 固定依赖源码分析明确默认 API 候选、图床与更新入口 | [任务回顾](2026-12/12-13-jmcomic-target-address/summary.md)、[批次详表](2026-12/ARCHIVE-SUMMARY-2026-12-21.md#12-月-13-日任务) |
| [12-13-oci-free-quota-audit](2026-12/12-13-oci-free-quota-audit/prd.md) | completed | 当日只读核对实例、区间、配额、数据卷和费用 | [任务回顾](2026-12/12-13-oci-free-quota-audit/summary.md)、[批次详表](2026-12/ARCHIVE-SUMMARY-2026-12-21.md#12-月-13-日任务) |
| [12-13-oci-huangguo-rollout](2026-12/12-13-oci-huangguo-rollout/prd.md) | completed | 仅发布 OCI worker `d62cac3057` 对应补丁，保留 NAS 及其他容器 | [任务回顾](2026-12/12-13-oci-huangguo-rollout/summary.md)、[批次详表](2026-12/ARCHIVE-SUMMARY-2026-12-21.md#12-月-13-日任务) |
| [12-13-oci-latest-deploy-1213](2026-12/12-13-oci-latest-deploy-1213/prd.md) | completed | OCI 原生 ARM64 发布 `a546716` 的 NAS 与 worker | [任务回顾](2026-12/12-13-oci-latest-deploy-1213/summary.md)、[批次详表](2026-12/ARCHIVE-SUMMARY-2026-12-21.md#12-月-13-日任务) |
| [12-14-moviepilot-complete-flow](2026-12/12-14-moviepilot-complete-flow/prd.md) | planning | 仅记录访问域名保存和只读观察；下载器、授权站点与端到端流程未验收 | [任务复盘](2026-12/12-14-moviepilot-complete-flow/summary.md)、[需求记录](2026-12/12-14-moviepilot-complete-flow/prd.md) |
| [12-14-nas-alias-https](2026-12/12-14-nas-alias-https/prd.md) | completed | 两条 NAS 入口别名并存 | [任务回顾](2026-12/12-14-nas-alias-https/summary.md)、[批次详表](2026-12/ARCHIVE-SUMMARY-2026-12-21.md#12-月-14-日任务) |
| [12-14-upload-image-pixel-limit](2026-12/12-14-upload-image-pixel-limit/prd.md) | review | 12 月 21 日最终移除上传图片/散图/CBZ 的解码和像素准入，保留 512 字节签名、32 MiB 单图与 CBZ 结构/CRC | [任务回顾](2026-12/12-14-upload-image-pixel-limit/summary.md)、[批次详表](2026-12/ARCHIVE-SUMMARY-2026-12-21.md#12-月-14-日任务) |
| [12-19-adun003-data-volume](2026-12/12-19-adun003-data-volume/prd.md) | completed | 受控确认 OCI 现有 iSCSI 卷身份及空白后挂载 `/mnt/data` | [任务回顾](2026-12/12-19-adun003-data-volume/summary.md)、[批次详表](2026-12/ARCHIVE-SUMMARY-2026-12-21.md#12-月-19-日任务) |
| [12-19-adun003-nas-data-migration](2026-12/12-19-adun003-nas-data-migration/prd.md) | completed | collection/data/uploads 显式绑定新数据盘 | [任务回顾](2026-12/12-19-adun003-nas-data-migration/summary.md)、[批次详表](2026-12/ARCHIVE-SUMMARY-2026-12-21.md#12-月-19-日任务) |
| [12-19-adun003-vscode](2026-12/12-19-adun003-vscode/prd.md) | completed | 独立 code-server、认证和数据盘 HOME/工作区，经专用入口访问 | [任务回顾](2026-12/12-19-adun003-vscode/summary.md)、[批次详表](2026-12/ARCHIVE-SUMMARY-2026-12-21.md#12-月-19-日任务) |
| [12-19-adun003-vscode-toolchains](2026-12/12-19-adun003-vscode-toolchains/prd.md) | completed | 上线独立派生工具链镜像，新 Bash 可用 | [任务回顾](2026-12/12-19-adun003-vscode-toolchains/summary.md)、[批次详表](2026-12/ARCHIVE-SUMMARY-2026-12-21.md#12-月-19-日任务) |
| [12-19-comic-preview-1498282](2026-12/12-19-comic-preview-1498282/prd.md) | completed | 以独立章节目录给出可选页数，来源展示页数差异显式显示 | [任务回顾](2026-12/12-19-comic-preview-1498282/summary.md)、[批次详表](2026-12/ARCHIVE-SUMMARY-2026-12-21.md#12-月-19-日任务) |
| [12-19-comic-series-cancel](2026-12/12-19-comic-series-cancel/prd.md) | completed | 正常取消不报 500/ERROR，混合真实错误和 deadline 不吞 | [任务回顾](2026-12/12-19-comic-series-cancel/summary.md)、[批次详表](2026-12/ARCHIVE-SUMMARY-2026-12-21.md#12-月-19-日任务) |
| [12-19-comic-series-plan](2026-12/12-19-comic-series-plan/prd.md) | review | 已实现，不是只有计划：多章成漫集、单章保持原入口、跨任务补章/版本/继续阅读，schema 13 同步备份和离线维护。 | [任务回顾](2026-12/12-19-comic-series-plan/summary.md)、[批次详表](2026-12/ARCHIVE-SUMMARY-2026-12-21.md#12-月-19-日任务) |
| [12-19-oci-latest-comic-series](2026-12/12-19-oci-latest-comic-series/prd.md) | completed | OCI 原机构建 `0495ec6` 并仅更新 NAS | [任务回顾](2026-12/12-19-oci-latest-comic-series/summary.md)、[批次详表](2026-12/ARCHIVE-SUMMARY-2026-12-21.md#12-月-19-日任务) |
| [12-19-oci-native-latest](2026-12/12-19-oci-native-latest/prd.md) | completed | OCI 原机 ARM64 发布 `c9637ee`，仅重建 NAS，保持 worker 和其他组件 | [任务回顾](2026-12/12-19-oci-native-latest/summary.md)、[批次详表](2026-12/ARCHIVE-SUMMARY-2026-12-21.md#12-月-19-日任务) |
| [12-19-oci-recycle-write](2026-12/12-19-oci-recycle-write/prd.md) | completed | 最后生效的机器覆盖曾把完成区硬编码成只读 | [任务回顾](2026-12/12-19-oci-recycle-write/summary.md)、[批次详表](2026-12/ARCHIVE-SUMMARY-2026-12-21.md#12-月-19-日任务) |
| [12-19-prod-uav-ffmpeg](2026-12/12-19-prod-uav-ffmpeg/prd.md) | completed | FFmpeg 实际已安装，初次探针失败后缓存清空 | [任务回顾](2026-12/12-19-prod-uav-ffmpeg/summary.md)、[批次详表](2026-12/ARCHIVE-SUMMARY-2026-12-21.md#12-月-19-日任务) |
| [12-24-comic-album-jmcomic-incremental](2026-12/12-24-comic-album-jmcomic-incremental/prd.md) | review | 漫画详情将同库普通漫画追加为手工章节并保持原条目与个人状态；JMComic 单本、选章、批量按来源与完整入库求差集，仅下载缺失章节，目标或覆盖变化需重预览。 | [总结](2026-12/12-24-comic-album-jmcomic-incremental/summary.md) |
| [12-25-settings-impact-help](2026-12/12-25-settings-impact-help/prd.md) | review | 为 66 项下载设置、18 项宿主配置和上传行为补充字段级影响说明；本机主服务/执行端与 Edge 验收通过，原生桌面宿主和目标 NAS 仍待验证。 | [总结](2026-12/12-25-settings-impact-help/summary.md) |
| [12-27-frontend-view-module-refactor](2026-12/12-27-frontend-view-module-refactor/prd.md) | review | 按业务拆分 web/src 视图、组件与 features；本机生产构建及多场景浏览器回归通过，已记录基线超时和生产 NAS/真实上游待验。 | [总结](2026-12/12-27-frontend-view-module-refactor/summary.md) |
| [12-28-download-incremental-scan](2026-12/12-28-download-incremental-scan/prd.md) | review | 下载按最终下载 ID 目录增量扫描；schema 15 持久合并/恢复范围；全库默认每 360 分钟。50,000 个范围外文件回归通过，本机 fake qB 之外的真实 NAS 吞吐仍待验收。 | [总结](2026-12/12-28-download-incremental-scan/summary.md) |
