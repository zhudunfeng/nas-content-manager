# 全部任务总结与后续工作

更新：2026-12-02（Asia/Shanghai）。本页覆盖**66个既有任务**：52个历史归档、14个本次归档；另含1个本次归档维护任务，共67个任务。完整逐项导航见[全部任务索引](TASK-INDEX.md)。

## 总结入口与证据口径

- [2026-11总结](2026-11/ARCHIVE-SUMMARY.md)：50个批量任务逐项复盘，并单列密码显隐和归档知识维护任务，覆盖当时52个归档。
- [2026-12总结](2026-12/ARCHIVE-SUMMARY.md)：本次14个任务的实际交付、可复用经验、历史验证与待办。
- [本次归档维护总结](2026-12/12-02-all-tasks-archive/summary.md)：原状态、父子关系、文件摘要、引用修复和最终归档检查。

本次归档前14个任务为review 12个、planning 2个；生命周期与交付情况并不一致。UAV预览诊断任务虽仍标planning，已由提交`da9ceb9`和历史验证记录证实修复；自动化方案保留planning，但选定五项已有后续实施。归档CLI自动写入completed不能替代实现或验收，详见[归档前快照](2026-12/12-02-all-tasks-archive/research/pre-archive-inventory.json)。

各月总结保留当时日期、源码和环境边界。2026-11总结中的schema6、单管理员、需手动配置、S09尚属规划等判断已有后续进展，当前行为以最新spec及实现为准，不能直接照搬历史结论。

## 当前实际交付

| 领域 | 可确认的交付 | 当前契约与来源 |
| --- | --- | --- |
| 媒体内核 | Go/SQLite与Vue；视频、图片、漫画、小说、音乐；扫描、封面、搜索、原文件消费及个人状态 | [运行时](../../spec/backend/runtime-contract.md)、[网页](../../spec/frontend/app-contract.md)，原始任务见11月总结 |
| 下载与获取 | qB/Torznab、RSS规则、固定来源适配器、持久请求/冻结意图、独立发布与实际扫描入库 | [下载](../../spec/backend/download-contract.md)、[收集](../../spec/backend/collection-contract.md)、[外部整合](../../spec/backend/external-collection-contract.md) |
| Windows运行时 | JMComic/UAV明确启用后自动准备私有固定依赖，最终位置真实探针、失败隔离、离线复用和受控生命周期 | [本批双插件复盘](2026-12/ARCHIVE-SUMMARY.md#运行时与发行)、[JMComic Windows](../../spec/backend/jmcomic-windows-contract.md)、[UAV Windows](../../spec/backend/uav-windows-contract.md) |
| 插件诊断与UAV整合 | 受限中文诊断跨bridge/worker/app传递；五站搜索、20链接适配器、私密浏览器会话、镜像/线路/画质与冻结重试 | [JMComic](../../spec/backend/jmcomic-contract.md)、[UAV](../../spec/backend/uav-contract.md)、[UAV访问](../../spec/backend/uav-access-contract.md) |
| 家庭共享 | admin/viewer、按库授权、个人状态隔离、旧库迁移及共享浏览器换号边界 | [家庭共享](../../spec/backend/family-sharing-contract.md)、[交付总结](2026-12/11-30-family-sharing/summary.md) |
| 使用与自动化 | 统一能力设置、记住入库目标、持久需要处理、单集订阅模板、外部成品自动只读登记 | [自动化](../../spec/backend/automation-contract.md)、[能力设置](../../spec/backend/capability-settings-contract.md)、[交付证据](2026-12/12-02-usability-automation/research/final-validation.md) |
| 备份基础 | 一致性快照、备份存储、专属根和受控发布内部基础 | [快照](../../spec/backend/backup-contract.md)、[存储](../../spec/backend/backup-storage-contract.md)、[根与发布](../../spec/backend/backup-publish-contract.md)；完整恢复闭环仍待交付 |

当前schema8在保留历史1–7定义的基础上增加四张自动化表；快照核验21张核心表，离线账号维护显式支持5/6/7/8。schema7家庭迁移和11月schema6结果均是历史验证，不能替代当前版本判断。来源：[自动化契约](../../spec/backend/automation-contract.md)、[家庭共享契约](../../spec/backend/family-sharing-contract.md)。

## 对后续开发最有用的决策

1. **复用同一事实来源。** 获取成功、发布成功和实际入库分别判断；待处理中心投影原任务事实，知悉不能代替解决。异步重试保留原UUID、请求体、修订和目标，不另造执行内核。来源：[收集契约](../../spec/backend/collection-contract.md)、[自动化契约](../../spec/backend/automation-contract.md)。
2. **目标与授权必须绑定真实身份。** 偏好只建议新任务；实际库编号绑定原请求，`libraryId>0`清除建库授权，删库失效。映射每次明确保存形成新授权身份，旧任务不能改写新映射。来源：[目标/映射复盘](2026-12/12-02-usability-automation/summary.md)。
3. **保存、应用和就绪分别展示。** 桌面私密修订最后原子选择，HTTP响应后才排队应用；CLI/环境/.env优先级和显式空值保留。初始化ready仍须真实worker能力确认。来源：[能力设置](../../spec/backend/capability-settings-contract.md)、[跨平台](../../spec/backend/cross-platform-contract.md)。
4. **权限必须覆盖整个调用链。** 新管理路由默认拒绝成员；媒体直链和状态写同时检查实时库授权；跨标签、迟到失败和退出结果不能污染新账号。来源：[家庭共享](../../spec/backend/family-sharing-contract.md)、[前端契约](../../spec/frontend/app-contract.md)。
5. **验证绑定具体产物和环境。** 协议夹具、实际固定依赖、浏览器受控响应、交叉编译、真实站点和NAS运行分别记账。仅替换整个网络入口会漏掉CookieJar真实装配；应覆盖实际PreparedRequest。空Go测试套件只证明编译。来源：[UAV最终验证](2026-12/12-01-uav-full-integration/research/final-validation.md)、[基线契约](../../spec/backend/baseline-contract.md)。

这些长期规则已经存在于相应backend/frontend spec，本次归档只补导航和归档清单，不重复建立另一份产品规则。具体踩坑、原因和来源见两个月度总结。

## 未完成事项与建议下一步

| 顺序 | 尚未完成或需要补验 | 继续依据 |
| --- | --- | --- |
| 1 | 实体NAS、Linux/Docker/ARM运行，挂载/ACL、真实外部服务、干净Windows、长期负载与升级验收 | [最新自动化边界](2026-12/12-02-usability-automation/research/final-validation.md)、[基线契约](../../spec/backend/baseline-contract.md) |
| 2 | S03持久备份执行器、完成登记/历史、调度/轮转和隔离恢复演练 | [原备份任务](2026-11/11-23-nas-backup-recovery/prd.md)、[冻结接缝](2026-11/11-23-nas-backup-recovery/executor-manual-contract.md)；备份仍为database-only |
| 3 | S04离站通知、容量与任务历史维护；当前需要处理中心不等于所有事件/通知/备份故障已接通 | [能力缺口评估总结](2026-12/11-30-nas-capability-gap-assessment/summary.md)、[原事件](2026-11/11-23-nas-events-notifications/prd.md)、[容量维护](2026-11/11-23-nas-storage-maintenance/prd.md) |
| 4 | 可恢复首次使用向导、端到端新手耗时/重复操作收益测量、更多订阅和外部生产者集成 | [方案与已实施映射](2026-12/12-01-usability-automation-plan/summary.md)；五分钟/减少一半操作仍为候选指标 |
| 5 | 作品/系列与本地元数据、文件移动重关联、字幕/轨道诊断、筛选批量管理和组件维护 | [11月路线](2026-11/ARCHIVE-SUMMARY.md)、[11月30日评估](2026-12/11-30-nas-capability-gap-assessment/assessment.md)；按具体场景拆最小切片 |

外部成品目录自动入库已交付本地切片，不能继续把整个S09说成从未实施；它仍依赖生产者约定的完成目录，稳定size/mtime不证明任意写入方已关闭文件。通用插件市场、任意飞牛FPK兼容、硬件转码等仍属于条件性扩展。

本次只检查文档、任务覆盖与归档完整性，没有重跑业务、浏览器、真实站点或目标NAS测试。最终结果见[归档审计](2026-12/12-02-all-tasks-archive/research/archive-verification.json)，提交由用户审阅后执行。
