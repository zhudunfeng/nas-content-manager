# 全部任务总结与后续工作

更新：2026-12-10（Asia/Shanghai）。本页覆盖全部 **93项任务**：原历史归档67项、本批原活动25项、本次归档维护1项；归档后活动任务为0。逐项导航见[完整任务索引](TASK-INDEX.md)。

## 总结入口与证据

- [2026-12-10批次总结](2026-12/ARCHIVE-SUMMARY-2026-12-10.md)：25项业务/运维任务及维护自身的实际交付、决策、验证和待办。
- [2026-12-02历史总结](2026-12/ARCHIVE-SUMMARY.md)：原14项及维护任务，包含家庭共享、私有运行时和五项自动化。
- [2026-11历史总结](2026-11/ARCHIVE-SUMMARY.md)：早期52项的系统基础、采集、下载及未完成路线。
- [本轮维护与核验](2026-12/12-10-all-tasks-archive-1210/summary.md)：原状态/父子关系/摘要快照、路径修复、完整性和隐私检查。

本批原状态为review21、in_progress3、planning1。Simular Docker只有计划，Huangguo已有真实上线却仍为in_progress；归档CLI自动写completed不能证明交付。[原始快照](2026-12/12-10-all-tasks-archive-1210/research/pre-archive-inventory.json)保留这些事实。本轮只核对文档及归档，没有重跑产品测试或访问远端。旧总结按各自日期和环境保留，后续任务补充进展，不将历史本机结果升级为生产验收。

## 当前交付地图

| 领域 | 已有交付及证据 | 尚需区分的边界 |
| --- | --- | --- |
| 媒体内核与家庭共享 | Go/SQLite、Vue、五类媒体、扫描/封面/鉴权Range、个人状态，admin/viewer及按库ACL；[runtime](../../spec/backend/runtime-contract.md)、[家庭](../../spec/backend/family-sharing-contract.md) | 当前schema10；快照需25张核心表，离线维护显式支持5–10。历史schema6/8结果不可当当前头结论 |
| 下载/采集/自动化 | qB/Torznab、RSS、外部服务、持久冻结意图、独立发布/扫描、能力设置、偏好/需要处理/模板/成品入库；[收集](../../spec/backend/collection-contract.md)、[自动化](../../spec/backend/automation-contract.md) | Instabox qB/Jackett/MoviePilot已安装/API可连接，站点和真实载荷仍有缺口；容器运行不能代替完整业务验收 |
| 插件及入库体验 | JMComic/UAV、目录/空间/Jable/黄果修复、获取标题精确入库、搜索最多10项多选、真实UAV进度；[最新批次](2026-12/ARCHIVE-SUMMARY-2026-12-10.md)、[UAV](../../spec/backend/uav-contract.md)、[JMComic](../../spec/backend/jmcomic-contract.md) | 现场搜索/预览、隔离真实下载、本机协议各自记账；旧生产任务没有被本次归档自动恢复 |
| 内容管理 | 同卷回收/恢复/保留期，个人漫画/视频/图片合集与原阅读器；[回收](../../spec/backend/recycle-contract.md)、[合集](../../spec/backend/media-album-contract.md) | 代码已随12月8/9日部署；普通媒体原只读挂载保持，生产回收rw及已登录合集交互不因部署而自动通过 |
| 阅读与播放器 | 漫画300页默认分组/近屏加载/图片页码；MP4 Range，FLV/TS/M2TS按需MSE、控制/续播/重连；[网页](../../spec/frontend/app-contract.md)、[播放器](../../spec/frontend/video-playback-contract.md) | TS和无索引FLV顺播且不改旧进度；Safari/真移动/长片/M2TS专用样本仍需验。播放器已发布主应用 |
| Windows私有运行时 | 显式启用后固定依赖准备、真实最终位置探针、离线复用和受控生命周期；[JMComic Windows](../../spec/backend/jmcomic-windows-contract.md)、[UAV Windows](../../spec/backend/uav-windows-contract.md) | 真实干净机、完整正式发行及不同平台验收不能由本机短样本或交叉编译代替 |
| 插件NAS私网 | 每来源显式授权，服务端注入/冻结、认证隔离代理、全部DNS答案及IP端口限制；[私网合同](../../spec/backend/plugin-private-network-contract.md)、[本地证据](2026-12/12-10-plugin-nas-private-network/verification.json) | 本地实现/真实解析器/受控网络已验且提交0c10796；没有目标部署证据，容器路由与真实NAS服务仍待验 |
| 部署与维护 | 固定来源、生产SQLite快照隔离预演、增量运行时复用、当前静态资源图及配置摘要核验；[部署合同](../../spec/backend/runtime-contract.md)、[操作文档](../../../docs/instabox-deployment.md) | 最新记录主应用为2ca7f22、worker为huangguo-r1、助手为b7864e8；本页只引用2026-12-10已有记录，没有重新读取线上状态 |
| 备份基础 | 一致性快照、存储、专属根及受控发布内部基础；[快照](../../spec/backend/backup-contract.md)、[存储](../../spec/backend/backup-storage-contract.md)、[发布](../../spec/backend/backup-publish-contract.md) | 完整持久执行/调度/轮转/恢复闭环仍未交付，不能把临时快照当完整备份产品 |

最新部署证据：[12月9日schema10上线](2026-12/12-09-instabox-latest-deploy-1209/summary.md)、[黄果worker上线](2026-12/12-09-huangguo-response-fix/summary.md)、[12月10日播放器上线](2026-12/12-10-instabox-latest-deploy-1210/summary.md)。当前源码HEAD为0c10796，包含尚未记录目标发布的私网授权变更。

## 后续开发应保留的决策

1. **事实来源统一。** 任务UUID/body与发布门禁、实际扫描覆盖是权威事实；未知提交不换身份，409只导航原任务，进度100%不代表完成。见[收集](../../spec/backend/collection-contract.md)、[进度总结](2026-12/12-09-uav-download-progress/summary.md)。
2. **身份和授权贯穿异步链路。** 库/路径/文件版本与任务revision精确绑定；前端成功、失败和循环都验证来源/账号代次。权限由保存来源注入，接受任务冻结意图；不能共享切换全局代理策略。见[标题](2026-12/12-09-uav-import-title/summary.md)、[私网](../../spec/backend/plugin-private-network-contract.md)。
3. **文件操作先有持久意图与完整身份。** 回收目录manifest防止新增/替换页误删，恢复不覆盖；合集只管理个人关联且实时过滤ACL；显示标题不靠磁盘重命名。见[回收](../../spec/backend/recycle-contract.md)、[合集](../../spec/backend/media-album-contract.md)。
4. **发布及回退绑定产物、schema和写入。** 两块盘空间分别核验，先隔离验证生产一致性副本，锁文件/基底与实际入口资源逐项核对；旧schema回退要评估新写入，同schema镜像回退不必自动覆盖数据库。见[runtime](../../spec/backend/runtime-contract.md)。
5. **能力就绪与真实验收分开。** 固定Go压缩启动必须实际执行；认证、站点、下载、入库分别确认；真实解析器替代HTTP、本机网络和目标NAS不同。清源后Go空测试套件只证明编译。见[基线](../../spec/backend/baseline-contract.md)、[本批约束与来源](2026-12/ARCHIVE-SUMMARY-2026-12-10.md#可复用结论与长期规范)。

上述持久规则已存在于对应spec；本轮只补归档引用核验清单和知识导航。真实SSH值仅在忽略的本地记录中，文档统一使用ssh instabox；[私有记录指南](../../spec/guides/private-connection-records-guide.md)区分工作区脱敏与历史清理，未重写Git历史。

## 未完成事项与建议下一步

| 顺序 | 后续事项 | 继续依据 |
| --- | --- | --- |
| 1 | 部署私网授权的主应用/前端/worker，再验Docker DNS/路由、新来源预览和真实服务 | [私网总结](2026-12/12-10-plugin-nas-private-network/summary.md)；0c10796提交不等于线上生效 |
| 2 | 配置Jackett与MoviePilot站点认证/下载目录，选择真实资源验载荷及入库；明确恢复JMComic/UAV原失败任务 | [BT](2026-12/12-07-remote-bt-initialize/summary.md)、[MoviePilot](2026-12/12-07-remote-moviepilot/summary.md)、[空间父任务](2026-12/12-08-remote-jmcomic-space/prd.md)；父任务原清单未逐项闭合 |
| 3 | 补目标回收rw/ACL、登录后的合集/重复任务UI/解码、故障恢复、长片/弱网/平台和回退演练 | [回收](2026-12/12-08-nas-content-recycle-bin/summary.md)、[播放器](2026-12/12-10-video-stream-player/verification.md)、[最新部署](2026-12/12-10-instabox-latest-deploy-1210/summary.md) |
| 4 | Simular Box Docker安装与普通账户新会话验证 | [未实施计划](2026-12/12-08-simular-box-docker/summary.md)，先解决原平台可用访问条件 |
| 5 | S03完整备份/恢复，S04离站通知、容量/历史维护，首次向导及收益测量 | [历史12月待办](2026-12/ARCHIVE-SUMMARY.md#未完成事项和下一步)、[11月路线](2026-11/ARCHIVE-SUMMARY.md)；已交付需要处理和部分自动化不能当通知/备份全部完成 |
| 6 | 作品/系列与本地元数据、重关联、字幕轨道、批量维护等剩余切片 | [能力评估](2026-12/11-30-nas-capability-gap-assessment/assessment.md)；个人合集已补齐一部分组织需求，按当前实现重新拆最小切片 |

最终材料与归档核验见[本次审计](2026-12/12-10-all-tasks-archive-1210/research/archive-verification.json)。本轮不自动暂存或提交，用户审阅后提交。
