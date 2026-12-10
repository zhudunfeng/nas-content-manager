# 2026-12-10 全部活动任务归档总结

日期：2026-12-10（Asia/Shanghai）。本批归档原活动任务 25 项，另含本次维护任务 1 项。既有 67 项归档保留，最终共 93 项。导航：[全项目总结](../ARCHIVE-SUMMARY.md)、[完整任务索引](../TASK-INDEX.md)、[12月2日历史批次](ARCHIVE-SUMMARY.md)。

## 范围、原状态与证据口径

原 25 项为 `review` 21、`in_progress` 3、`planning` 1；原当前任务为 `12-10-plugin-nas-private-network`。父任务 `12-08-remote-jmcomic-space` 下挂 `12-08-remote-uav-download-space`。首次归档前保存了完整任务元数据、关系、原指针和逐文件 SHA-256，见[原始快照](12-10-all-tasks-archive-1210/research/pre-archive-inventory.json)。CLI 会自动改写 `completed` 和父子关系，原状态以快照为准。

以下证据来自 2026-12-07 至 12-10 的任务材料，按本机隔离、真实固定依赖、真实站点、目标部署分别说明。本轮只核对文档、任务覆盖、文件摘要、引用与私有记录，没有重跑业务测试、登录生产或执行远端操作。既有总结中“未提交/未归档/未部署”描述各自当时范围；后续部署任务提供增量证据，不能改写早期测试环境。当前归档前 HEAD 为 `0c10796`，工作区原本干净。

## 25项原活动任务逐项回顾

| 任务与原状态 | 实际交付和可复用决策 | 验证证据、边界与下一步 |
| --- | --- | --- |
| [Codex SSH 配置](12-07-codex-instabox-ssh/summary.md) · review | 保存系统 `instabox` 别名和当时 Codex SQLite 单项配置；先核对真实存储格式、备份再事务更新。客户端内存加载与持久保存分开 | [研究](12-07-codex-instabox-ssh/research/codex-ssh-storage.md)、[PRD](12-07-codex-instabox-ssh/prd.md)：SSH 非交互认证及只读配置核对通过；当时应用内加载/远程运行时连接未验。特定客户端内部格式不提升为项目产品合同 |
| [BT 初始化](12-07-remote-bt-initialize/summary.md) · review | 实装固定 qB/Jackett，修复 32 位字母数字 Key 被 hex-only 误拒；只更新助手，以原任务/revision 重试失败步骤 | [目标54项](12-07-remote-bt-initialize/bt-verification.json)、[Key验证](12-07-remote-bt-initialize/research/key-validation.md)：Windows28/2 skip、Linux30；Jackett 0站点仍需配置，未验真实载荷/Peer。合同：[引擎](../../../spec/backend/engine-bootstrap-contract.md) |
| [首次 Docker 部署](12-07-remote-docker-deploy/summary.md) · review | 三自有服务和持久挂载上线；显式唯一 `NAS_PUBLIC_ORIGIN` 解决代理改写 Host，继续拒绝跨站和伪造代理头 | [目标62项](12-07-remote-docker-deploy/deployment-evidence.json)、[来源32断言](12-07-remote-docker-deploy/public-origin-evidence.json)、[审查](12-07-remote-docker-deploy/research/origin-review.md)：当时schema8/users0；管理员随后由用户创建。健康/依赖不等于下载可用。合同：[runtime](../../../spec/backend/runtime-contract.md) |
| [MoviePilot](12-07-remote-moviepilot/summary.md) · in_progress | 固定3.2.8部署与真实API接入；外部API使用45秒总预算，不沿用RSS短时限；精确已知无资源响应翻译为固定错误 | [目标50项/API读取](12-07-remote-moviepilot/verification.md)、[上游研究](12-07-remote-moviepilot/research/search-failure.md)：完整本地88及core44；站点用户未认证/无有效站点，下载器目录和最终下载/入库待验，未完成登录浏览器点击。合同：[外部整合](../../../spec/backend/external-collection-contract.md) |
| [漫画分组与页码](12-08-comic-reader-groups/summary.md) · review | 连续阅读默认300页、可设1–1000；设备草稿与生效值分离，导航/观察代次保护全书位置；近屏并发加载，页码按实际图片定位 | [最终80项](12-08-comic-reader-groups/verification.md)、[独立审查](12-08-comic-reader-groups/research/check-report.md)：真实605页、503为0、四宽度双主题及横屏错误态；后续部署见12月8日任务。海量库/慢盘容量另验。合同：[网页](../../../spec/frontend/app-contract.md) |
| [镜像保留脚本](12-08-instabox-image-retention/summary.md) · review | 默认预览，`--apply` 才删除；按镜像ID/创建时间保留容器及Compose引用，区分containerd摘要行为和共享层 | [研究/18场景](12-08-instabox-image-retention/research/docker-image-retention.md)、[脚本](../../../../scripts/prune-instabox-images.sh)：目标只读预览前后清单一致；未执行真实删除/测量回收空间，应用前重新核对引用。合同：[引擎维护](../../../spec/backend/engine-bootstrap-contract.md) |
| [Jable 预览](12-08-instabox-jable-preview/summary.md) · review | 固定站点选择兼容媒体传输，不把来源会话/自定义UA转给CDN；状态诊断与清单验证分层 | [现场根因](12-08-instabox-jable-preview/research/live-root-cause.md)、[总结](12-08-instabox-jable-preview/summary.md)：隔离/生产各两条原失败预览HTTP200，worker单独上线，固定bridge/HLS离线回归通过；未生产下载。合同：[UAV](../../../spec/backend/uav-contract.md) |
| [JMComic 目录](12-08-instabox-jmcomic-directory/summary.md) · review | 按章节正文识别空数组并有界换节点；旧三次目录错误仅一次显式恢复，检查操作事实/检查点/暂存/发布身份 | [根因](12-08-instabox-jmcomic-directory/research/live-root-cause.md)、[总结](12-08-instabox-jmcomic-directory/summary.md)：本地73/144及bridge；真实隔离下载438/438、162/162页，生产只读预览通过；未发布到生产，旧任务需用户明确重试。合同：[JMComic](../../../spec/backend/jmcomic-contract.md) |
| [12月8日部署](12-08-instabox-latest-deploy/summary.md) · review | 冻结`91681dc`，三自有程序及网页重编译，schema8→9；先真实生产快照隔离迁移，再停服备份切换 | [迁移](12-08-instabox-latest-deploy/preflight.json)、[生产](12-08-instabox-latest-deploy/verification.json)、[私有配置审计](12-08-instabox-latest-deploy/final-audit.json)：账号/会话保持；系统盘ENOSPC后采用明确记录的运行时复用，不能称全新基础层构建；生产阅读交互/容量未验。合同：[部署](../../../spec/backend/runtime-contract.md) |
| [漫画入库标题](12-08-jmcomic-import-title/summary.md) · review | 任务主标题覆盖数字章节展示名；路径不重命名，原ID/状态保留，历史修正需精确发布身份且每轮最多256 | [验证97/148及core52](12-08-jmcomic-import-title/verification.md)、[研究](12-08-jmcomic-import-title/research/title-flow.md)：修复前真实失败保留，临时24/6场景清源；不将离线协议当上游站点验收。后随12月8日部署。合同：[JMComic](../../../spec/backend/jmcomic-contract.md) |
| [内容回收站](12-08-nas-content-recycle-bin/summary.md) · review | 管理员同卷回收、恢复/清空/到期；中文页面配置保留期默认30天，schema9两表；先记意图，目录保存完整页manifest | [最终44项及16安全场景](12-08-nas-content-recycle-bin/summary.md)、[存储研究](12-08-nas-content-recycle-bin/research/storage.md)：多套迁移/备份/家庭回归分产物记账；随后代码已部署，但普通媒体只读挂载未扩大，真实rw/断电/拔盘/FULL仍待验。合同：[回收](../../../spec/backend/recycle-contract.md) |
| [JMComic 空间/重复资源](12-08-remote-jmcomic-space/summary.md) · in_progress | PRD追加记录空间修复已部署；有明确证据的交付为fingerprint409返回原`existingTaskId`、只读定位原任务，不给新UUID建立别名；原空间清单未逐项闭合 | [PRD](12-08-remote-jmcomic-space/prd.md)、[75项与部署](12-08-remote-jmcomic-space/verification.md)：保留原验收缺口，不由子任务或归档状态推定全过；生产重复提交UI和原失败任务实际恢复待验。子项见下一行。合同：[收集](../../../spec/backend/collection-contract.md) |
| [UAV 空间误判](12-08-remote-uav-download-space/summary.md) · review，原属上一任务 | 未知总量以`reserveSpace(0)`检查底线，实际写入/文件数/余量与最终门禁继续限制；候选线路重试不得预扣完整上限 | [110项及27/75回归](12-08-remote-uav-download-space/verification.md)：旧worker在0字节失败、新产物通过；目标worker上线且依赖就绪，原生产失败任务尚未重试。本机缺curl_cffi不代表目标失效。合同：[收集](../../../spec/backend/collection-contract.md) |
| [Simular Box Docker](12-08-simular-box-docker/summary.md) · planning | 只有安装/普通用户授权的[需求计划](12-08-simular-box-docker/prd.md)，没有执行交付；目标与Instabox分开 | 四项验收均未完成，无主机/系统/权限探测及安装输出；恢复时先取得平台认可访问条件，安装后用目标普通账户新会话验证。无新产品规则，复用[基线](../../../spec/backend/baseline-contract.md) |
| [Huangguo 分页/诊断](12-09-huangguo-response-fix/summary.md) · in_progress | 实际已实现并上线：每页100单集、真实续页、去重及时间/工作预算，完整固定中文诊断；状态滞后 | [验证](12-09-huangguo-response-fix/verification.md)、[生产](12-09-huangguo-response-fix/production.json)、[研究](12-09-huangguo-response-fix/research/protocol.md)：候选两页100/89，生产原失败搜索200/100集；Go实际23730低于24000并真实启动。未生产下载/入库或登录网页交互。合同：[UAV](../../../spec/backend/uav-contract.md) |
| [12月9日部署](12-09-instabox-latest-deploy-1209/summary.md) · review | 冻结`b7864e8`，三服务上线，schema9→10；新增合集/多选/进度/标题，57条媒体身份保留，5条UAV标题精确恢复 | [迁移](12-09-instabox-latest-deploy-1209/preflight.json)、[当前26资源图](12-09-instabox-latest-deploy-1209/current-assets.json)、[标题审计](12-09-instabox-latest-deploy-1209/title-audit.json)：旧散列静态资源不能计当前功能；54份私密配置一致。未生产合集写入/站点下载；回退会恢复旧DB，需评估新写入。合同：[runtime](../../../spec/backend/runtime-contract.md) |
| [JMComic 搜索多选](12-09-jmcomic-batch-download/summary.md) · review | 最多10本跨页选择，复用全本批次/预览/独立任务；搜索意图与页响应分开，发送后的UUID/body保留，来源代次阻止迟到污染 | [71浏览器/25状态](12-09-jmcomic-batch-download/verification.md)、[研究](12-09-jmcomic-batch-download/research/jmcomic-batch.md)：两本真实图片入库/阅读与未知提交恢复；上游为固定协议。后随12月9日部署，目标已登录业务流程另验。合同：[网页](../../../spec/frontend/app-contract.md) |
| [个人合集](12-09-media-albums/summary.md) · review | 漫画/视频/图片按类型个人组织；schema10、实时ACL/回收过滤，删合集保留内容；未知创建结果先GET核对，不重放POST | [接口34/浏览器50](12-09-media-albums/verification.md)、[架构](12-09-media-albums/research/architecture.md)：权限、迁移、个人隔离/原阅读器通过，历史回归分开记录；12月9日已做真实schema10部署，生产登录写入/容量仍未验。合同：[合集](../../../spec/backend/media-album-contract.md) |
| [私有连接记录](12-09-trellis-private-connections/summary.md) · review | 实值集中到忽略的本地记录，版本文档用`ssh instabox`，清理五份文档并补工作流规则 | [审计](12-09-trellis-private-connections/verification.json)：当时工作区/暂存及提交说明无命中，旧HEAD文件曾有历史值；忽略规则不能清历史。本次重新核验当前材料，未重写历史。长期规则：[私有记录](../../../spec/guides/private-connection-records-guide.md) |
| [UAV 搜索多选](12-09-uav-batch-download/summary.md) · review | 最多10条跨页选择，顺序预览/独立提交，单集身份不混淆；`created`刷新与`open-task`导航分离，首项受理不卸载批次 | [浏览器86/入库12/状态47](12-09-uav-batch-download/verification.md)、[研究](12-09-uav-batch-download/research/uav-batch.md)：真实隔离视频入库/播放器与同体恢复；CodeGraph局部滞后需按当前源码核对。后随12月9日部署，实时站点另验。合同：[网页](../../../spec/frontend/app-contract.md) |
| [UAV 下载进度](12-09-uav-download-progress/summary.md) · review | 可选`uavProgress`区分解析/下载/封装/验证，官方TSV仅真分母显示百分比；首个有效计数立即保存，阶段/终态优先，详情3秒轮询/隐藏暂停 | [接口40/浏览器15](12-09-uav-download-progress/verification.md)、[研究](12-09-uav-download-progress/research/progress.md)：真实官方本机HTTP/HLS及状态44/API9，重叠不累加；后随12月9日部署，公开上游/容量待验，旧worker明确进度不可用。合同：[UAV](../../../spec/backend/uav-contract.md) |
| [UAV 入库标题](12-09-uav-import-title/summary.md) · review | 统一漫画/视频已获取标题门禁，UAV保留1200字节预算；精确清单/版本匹配，原地修改标题及更新时间，不动路径/个人状态 | [UAV132/选项101及专项](12-09-uav-import-title/verification.md)、[研究](12-09-uav-import-title/research/title-flow.md)：旧产物失败复现，临时40/34清源；目标5条历史标题在12月9日部署另有证据，不把本机结果当真实上游。合同：[UAV](../../../spec/backend/uav-contract.md) |
| [12月10日播放器部署](12-10-instabox-latest-deploy-1210/summary.md) · review | 冻结`2ca7f22`，仅更新主应用，fresh npm ci后嵌入网页、复用已核对系统层；同schema10的镜像/源码回退不自动覆盖DB | [候选](12-10-instabox-latest-deploy-1210/preflight.json)、[生产](12-10-instabox-latest-deploy-1210/verification.json)、[公网浏览器](12-10-instabox-latest-deploy-1210/public-browser.json)：31资产字节、六容器/60配置保持、32来源边界通过；未生产账号解码/长片性能，回退未完整演练。合同：[runtime](../../../spec/backend/runtime-contract.md) |
| [插件 NAS 私网授权](12-10-plugin-nas-private-network/summary.md) · review | 每来源显式`allowPrivate`，服务端注入并冻结任务；独立认证不可变代理，全部DNS答案核验和固定IP，旧false JSON/hash兼容 | [协议/浏览器](12-10-plugin-nas-private-network/verification.json)、[网络证据](12-10-plugin-nas-private-network/worker-network-verification.json)、[桥接研究](12-10-plugin-nas-private-network/research/bridge.md)：102/137/101协议、38/85浏览器、网络7组三轮分别记录；Go22474及真实启动通过。已提交`0c10796`，任务无目标部署证据；Docker路由/真实站点待验。合同：[私网](../../../spec/backend/plugin-private-network-contract.md) |
| [视频播放器](12-10-video-stream-player/summary.md) · review | MP4保留Range、FLV/TS/M2TS按需MSE，缓冲/重试/常用控制；父阅读器唯一进度队列，TS/无索引FLV顺播不覆盖进度；固定mpegts销毁补丁 | [浏览器40/core52](12-10-video-stream-player/verification.md)、[设计](12-10-video-stream-player/research/player-design.md)：真实FLV销毁竞态复现/修复，版本/摘要失配拒绝构建；12月10日已发布主应用。Safari/真移动设备/长片、M2TS专用样本仍待验。合同：[播放器](../../../spec/frontend/video-playback-contract.md) |

## 可复用结论与长期规范

1. **发布按构建产物和实际入口验收。** 独立系统盘与数据盘分别测余量，固定输入/锁文件/基底身份；运行时复用如实记录。前端从当前 `index.html` 追踪依赖，不能累计残留旧散列资产。先隔离验证真实生产SQLite快照，再停实际写入方备份和最小切换；回退是否恢复DB要按schema兼容单独判断。来源：三次最新部署总结；规则已在 [runtime七节部署合同](../../../spec/backend/runtime-contract.md#scenario-instabox-upgrades-on-a-constrained-system-disk)。
2. **任务身份、观察状态与实际交付分开。** 未知提交冻结原UUID/body，重复资源409只导航原任务；进度100%不等于验证、发布或入库。未知下载总量的上限不是预测预留量；首个有效进度与终态需要可靠持久化。来源：空间、多选、进度任务；规则已在 [收集](../../../spec/backend/collection-contract.md)、[UAV](../../../spec/backend/uav-contract.md)、[网页](../../../spec/frontend/app-contract.md)。
3. **显示元数据与媒体路径分开。** 已获取标题通过持久任务及精确发布门禁传到索引，历史修复保留ID和用户状态；回收目录有完整manifest、合集实时应用所有权/ACL。当前schema10须同步快照25表、离线支持和真实历史迁移。来源：标题/回收/合集任务；规则已在 [回收](../../../spec/backend/recycle-contract.md)、[合集](../../../spec/backend/media-album-contract.md)、[账号](../../../spec/backend/account-contract.md)。
4. **网络授权须贯穿真实传输。** 权限由来源注入并冻结，代理策略不可共享切换；全部DNS答案、实际IP/端口、CDN/精确会话边界分别检查。容器环回不等于宿主，授权不创建路由。固定Python和Go压缩结果不同，必须执行真实子进程，保留24000保护。来源：私网、Jable、Huangguo任务；规则已在 [私网](../../../spec/backend/plugin-private-network-contract.md)、[UAV访问](../../../spec/backend/uav-access-contract.md)。
5. **能力和验收不按状态推断。** API认证、站点认证、下载配置、获取成功与入库分别确认；Simular只存在计划，Huangguo虽in_progress已有生产证据。历史本机夹具、交叉编译、实际站点和NAS运行分别记账。来源：MoviePilot、Simular、Huangguo、各验收记录；规则已在 [基线](../../../spec/backend/baseline-contract.md)、[归档指南](../../../spec/guides/archive-retrospective-guide.md)。

本轮复核后，上述持久产品规则已有对应可执行spec，无需再复制一份合同；仅更新总结导航及归档引用核验清单。旧任务总结中的相对路径按新位置修正，原始输入清单/归档前快照保留历史路径，便于复核。

## 未完成事项与建议下一步

| 优先级 | 下一步 | 来源及限制 |
| --- | --- | --- |
| 1 | 安排插件私网授权的应用/前端/worker同步部署，再验证Docker DNS/路由及新预览 | [私网总结](12-10-plugin-nas-private-network/summary.md)。最新已记录主应用仍为`2ca7f22`，worker为黄果修复版；不能因本地`0c10796`已提交就认定上线 |
| 2 | 配置Jackett站点和MoviePilot用户认证/有效站点/下载目录，选择实际资源后验真实下载及独立入库 | [BT](12-07-remote-bt-initialize/summary.md)、[MoviePilot](12-07-remote-moviepilot/summary.md)。需要用户自己的站点设置，不由归档自动重试 |
| 3 | 从原任务明确重试并验证JMComic/UAV生产失败恢复；补生产重复资源UI及登录后的合集/播放器业务验收 | [空间父任务](12-08-remote-jmcomic-space/prd.md)、[UAV空间](12-08-remote-uav-download-space/verification.md)、[播放器部署](12-10-instabox-latest-deploy-1210/summary.md)。父任务原空间清单仍未逐项闭合 |
| 4 | 取得Simular Box可用访问条件后另开安装任务 | [计划与未实施边界](12-08-simular-box-docker/summary.md)。不使用Instabox充当该目标 |
| 5 | 目标NAS回收rw/ACL、故障/断电/容量、真实移动/Safari/M2TS专用样本、长片/弱网和回退演练 | [回收](12-08-nas-content-recycle-bin/summary.md)、[播放器](12-10-video-stream-player/verification.md)。本轮不补做这些测试 |
| 6 | 延续历史路线的完整备份恢复、离站通知/维护、首次向导、元数据/重关联等剩余切片 | [12月2日待办](ARCHIVE-SUMMARY.md#未完成事项和下一步)、[11月总结](../2026-11/ARCHIVE-SUMMARY.md)。个人合集已局部补齐内容组织，不能再笼统写全部未实施 |

## 本次维护任务

[12-10-all-tasks-archive-1210](12-10-all-tasks-archive-1210/summary.md) 原状态 `planning`，只交付归档、全量导航与证据整理；原始快照25项及维护自身26项快照、逐文件保全/链接和隐私检查见其 `research/`。最终核验见[archive-verification.json](12-10-all-tasks-archive-1210/research/archive-verification.json)。Git提交由用户审阅后执行。
