# 2026-12-02 批次归档总结（历史批次）

> 本文件保留原路径供既有 `task.json` 的 `batchSummary` 引用。它记录 2026-12-02 的批次（14 个原活动任务及 1 个归档维护任务），不是全月清单；14 项中有 4 项目录日期为 11 月。当前全月总结见[2026-12-28 汇总](ARCHIVE-SUMMARY-2026-12-28.md)，全项目逐项入口见[任务索引](../TASK-INDEX.md)。

日期：2026-12-02（Asia/Shanghai）。本批归档原有14个活动任务，另归档本次维护任务；既有52个历史归档保留。全项目入口：[全部任务总结](../ARCHIVE-SUMMARY.md)、[67项任务索引](../TASK-INDEX.md)。

## 原状态、范围与证据

原有任务review 12个、planning 2个。归档前当前任务为`12-02-usability-automation`，其上级为方案任务，下挂五个实施切片。CLI会改写状态和活动父子关系，已先保存[原始任务/关系/文件摘要快照](12-02-all-tasks-archive/research/pre-archive-inventory.json)。本页结论来自PRD、研究、验证记录与提交；不以completed字段证明交付。

本轮仅做归档和文档检查，以下通过数均为2026-11-27、11-30、12-01或12-02的**历史本机证据**，没有重新运行产品测试。不同程序、夹具、平台与先后修复分别保留，不把重复断言合并为更大的总数。原文中的“未提交/不归档”描述当时操作范围，本次归档由用户的新指令明确授权。

## 14个原活动任务逐项复盘

| 任务与原状态 | 实际交付 | 可复用决策、约束和来源 | 验证证据与剩余工作 |
| --- | --- | --- | --- |
| [JMComic启用准备](11-27-jmcomic-enable-runtime/summary.md) · review | 共用安全安装内核、漫画独立依赖、双插件串行准备和至多一次激活 | 安装就绪与worker能力分开；最终位置真实探针；取消/清理屏障。见下文运行时与发行及[设计](11-27-jmcomic-enable-runtime/research/parity-design.md) | [最终验证](11-27-jmcomic-enable-runtime/research/final-validation.md)：漫画/双插件7组、UAV7组、环境11、双插件25、发布131及ZIP24文件；干净Windows/真实站点/正式发行另验 |
| [Windows UAV自动初始化](11-27-windows-uav-auto-init/summary.md) · review | 明确启用后固定依赖后台准备、原子发布、离线复用和失败重检 | final目录而非stage探针；248 UTF-16路径预算；失败不污染旧generation。见[路径根因](11-27-windows-uav-auto-init/research/native-path-analysis.md) | [最终验证](11-27-windows-uav-auto-init/research/final-validation.md)：联网/离线7组、环境11、双插件25、发布131；Linux仅交叉构建，真实设备与站点待验 |
| [家庭共享](11-30-family-sharing/summary.md) · review | 多用户、admin/viewer、显式库授权、个人状态隔离和schema7迁移 | SQL实时授权、写入CAS/撤销会话、真实Cookie加公开页身份绑定；专用连接迁移且不先重命名旧users。见[家庭契约](../../../spec/backend/family-sharing-contract.md) | [最终验证](11-30-family-sharing/research/final-validation.md)：同程序后端554另core44、家庭网页80/账号网页138；NAS ACL、Linux运行、性能、升级待验 |
| [NAS能力缺口评估](11-30-nas-capability-gap-assessment/summary.md) · review | assessment与四领域研究/质量复核，只交付评估 | 优先恢复、故障可见、维护和作品组织；按当前代码增量判断，不重复建路线。后续家庭共享及自动化已更新部分缺口 | [评估](11-30-nas-capability-gap-assessment/assessment.md)、[复核](11-30-nas-capability-gap-assessment/research/quality-review.md)为静态证据；本任务没有产品运行测试；备份/作品/字幕/维护仍待做 |
| [JMComic下载错误诊断](12-01-jmcomic-download-error-diagnostics/summary.md) · review | 固定中文异常分类、worker/app再校验、持久任务/事件同因 | 唯一JSON错误字段逐token拒绝重复键、转义重复和大小写别名；原stderr不上浮。见[诊断契约](../../../spec/backend/jmcomic-contract.md) | [验证](12-01-jmcomic-download-error-diagnostics/verification.md)：最终73、高级144、collection27、core44、发布131；真实依赖离线验证通过，未新增浏览器/真实站点/NAS验收 |
| [UAV完整整合](12-01-uav-full-integration/summary.md) · review | 五站搜索、20兼容链接、私密浏览器会话、镜像/七provider/画质、冻结重试 | 维持固定3.8.4；精确域会话与手动选择严格执行；实际请求准备/CookieJar检查，压缩可信Python源码避Windows命令行上限 | [最终验证](12-01-uav-full-integration/research/final-validation.md)：新增95、原UAV109、core44/collection27、网页85；真实TS/AES下载/解码但替代上游传输。真实用户会话/站点/设备待验 |
| [UAV预览诊断](12-01-uav-video-preview-resource-error/summary.md) · planning | 已实现受限中文原因穿过bridge→worker→app→现有错误框；原planning元数据滞后 | 提交`da9ceb9`证实交付；原因过滤与安全回退不能放宽，日志不含关键词/地址/凭据。见[UAV契约](../../../spec/backend/uav-contract.md) | [历史记录](../../../../docs/verification.md#2026-12-01-uav-视频搜索预览诊断)：协议109、网页48、工程检查；当时真实固定Python解析全套未跑，后续完整整合另有离线证据；真实站点仍待验 |
| [降低门槛与自动化方案](12-01-usability-automation-plan/summary.md) · planning | proposal与三份研究/质量复核；后续实施已覆盖选定五项 | 复用collection/download/job；候选向导、通知、备份维护不提前当交付；“五分钟/减半”未测量 | [方案](12-01-usability-automation-plan/proposal.md)、[静态复核](12-01-usability-automation-plan/research/quality-review.md)；五项成果转见实施任务，其余建议和收益测量待做 |
| [五项自动化总任务](12-02-usability-automation/summary.md) · review | 管理网页/API/桌面桥、schema8、目标偏好、异常中心、模板和成品导入 | 配置状态分离、真实目标CAS、映射授权代际、实际扫描覆盖；不新增第二执行器。见下文自动化与持久化 | [最终验证](12-02-usability-automation/research/final-validation.md)：完整53、网页51、原生19、下载42；最后归一化单独6项同SHA回归，其他轮次未冒称同产物重跑；目标环境/负载待验 |
| [统一能力设置](12-02-capability-settings/summary.md) · review | 管理员统一状态与检测、原生私密保存/明确应用 | 响应发送后串行应用；保存/生效/上层覆盖/真正就绪分开，CLI/Docker保留部署所有权 | 共享[父任务证据](12-02-usability-automation/research/final-validation.md)中的原生19与网页检测/未知响应；真实服务连接及干净机待验 |
| [记住入库目标](12-02-target-preferences/summary.md) · review | 同账号/来源/方式/类型偏好及有效目标建议 | 真实路径和库编号；首次/复用绑定受原请求CAS保护；删库不复活建库授权，迟到建议不覆盖手选 | 共享父任务完整53及网页，最后直接BT6项另验；实际NAS路径/权限待验 |
| [统一需要处理](12-02-attention-center/summary.md) · review | 持久去重、知悉、原实体跳转、修复恢复和复发重开 | 底层权威事实完整读取后才解决；读取失败保留旧事实，知悉不重试也不解决 | 共享父任务专项与真实网页离线→知悉→跳转→恢复；离站通知及完整备份事件尚未接通 |
| [订阅模板](12-02-subscription-templates/summary.md) · review | SxxExx单集模板、可折叠高级规则、真实候选试运行 | 明确授权后自动；季包/多集简写/多发行/重叠/实际文件不符保持人工处理；不以matched代表可执行数 | 共享父任务专项/网页；真实RSS与Peer传输待验，更多规则/缺集能力仍需单独设计 |
| [外部成品自动入库](12-02-external-auto-import/summary.md) · review | 授权完成目录映射、稳定观察、只读登记、持久去重/恢复和实际条目 | 默认60秒且至少两次成功观察、默认不补抓历史；钉住根身份/授权代际，未完成暂存仍不可读 | 共享父任务完整53及网页真实映射入库；稳定性仅启发式，生产者完成协议/NAS故障/长期运行待验 |

## 运行时与发行

- Windows路径预算必须用最终generation目录、真实原生DLL和中文深路径验证；stage通过不足以发布。跨插件复用安全引擎，配方/库存/命名空间/加载器独立，避免完整性规则漂移。来源：[UAV路径分析](11-27-windows-uav-auto-init/research/native-path-analysis.md)、[JMComic总结](11-27-jmcomic-enable-runtime/summary.md)。
- 初始化事件、用户停用和主服务退出竞争时，只有controller串行所有者能决定激活；取消和清理错误保留身份并等待资源释放，不能按普通网络失败继续重启。来源：[JMComic独立复核](11-27-jmcomic-enable-runtime/research/quality-review.md)、[跨平台契约](../../../spec/backend/cross-platform-contract.md)。
- 开发包首次联网准备、准备后离线复用、完整离线发行和干净机验收分别说明；本机短样本或交叉构建不代表目标运行。长期规则已存在[漫画Windows](../../../spec/backend/jmcomic-windows-contract.md)和[视频Windows](../../../spec/backend/uav-windows-contract.md)，本批不复制另一套版本规则。

## 诊断、会话与验证陷阱

- 安全中文错误由每个信任边界单独验证，禁止把原异常/stderr/URL/秘密直接写入API或日志。Go结构体严格解码仍可能接受重复字段和大小写别名；JMComic采用唯一字段token检查。来源：[诊断复核](12-01-jmcomic-download-error-diagnostics/research/quality-review.md)。
- UAV的普通父域Cookie仍可能经CookieJar自动组装到媒体子域；应隔离来源Cookie并检查真实PreparedRequest和curl jar，替换整个Session.request会漏检。来源：[UAV复核](12-01-uav-full-integration/research/quality-review.md)。
- Go RE2过大重复量在包初始化panic，空测试包编译不会发现；增加真实进程启动与边界输入。Windows嵌入源码压缩固定引导只作用于可信代码，用户数据仍走stdin。来源：[UAV最终验证](12-01-uav-full-integration/research/final-validation.md)。

长期规则已分别进入[JMComic](../../../spec/backend/jmcomic-contract.md)、[UAV](../../../spec/backend/uav-contract.md)、[UAV访问](../../../spec/backend/uav-access-contract.md)和[前端契约](../../../spec/frontend/app-contract.md)；没有新增待迁移的产品契约。

## 自动化与持久化

- 偏好只建议新任务，已接受意图被冻结；首次建库/复用已有库都绑定真实ID并清除create授权，后来的选择受原请求CAS保护。映射新授权不能继承旧任务的回写权。来源：[实施报告](12-02-usability-automation/research/automation-implementation.md)、[四项复核](12-02-usability-automation/research/final-backend-review.md)。
- size/mtime稳定只用于明确完成目录，失败读取不建立历史基线；acceptedCount不等于imported，必须等待原任务实际扫描覆盖。当前自动化不替代独立媒体库原扫描范围，也不拥有外部服务编排权。来源：[自动化契约](../../../spec/backend/automation-contract.md)。
- Vue可选Boolean缺省可能变false，“默认启用”的参数必须显式true默认；网页真实请求是发现偏好没有加载的证据。新订阅/跨来源历史去重会改变夹具共享状态，应隔离场景或安排顺序，不能削弱生产CAS/去重。浏览器复制独立静态资产，防止并发Vite重建干扰证据。来源：[前端实施](12-02-usability-automation/research/frontend-implementation.md)、[最终验证](12-02-usability-automation/research/final-validation.md)。

相应规则已进入[自动化](../../../spec/backend/automation-contract.md)、[能力设置](../../../spec/backend/capability-settings-contract.md)、[前端](../../../spec/frontend/app-contract.md)与[跨层检查](../../../spec/guides/cross-layer-thinking-guide.md)。本次只增归档前关系快照和资料导航的流程说明。

## 未完成事项和下一步

1. 在一个真实目标NAS组合补挂载/ACL、Linux/Docker/ARM实际运行、真实外部服务/会话及升级验收，按现有长期脚本记录产物和环境；不能复用本机fixture结果代替。
2. 接续S03持久备份执行、历史/计划/轮转与恢复；S04通知、S10容量和历史生命周期仍有缺口。原始规划见[11月总结](../2026-11/ARCHIVE-SUMMARY.md)。
3. 自动化方案已实施五项，首次向导、离站通知、长期维护和新手收益测量尚未交付；按[方案总结](12-01-usability-automation-plan/summary.md)决定下一切片。
4. 作品组织、元数据、文件重关联、字幕/兼容诊断、批量管理和组件维护仍按现有路线推进；11月30日评估关于家庭共享/部分自动化的判断已被后续交付更新。

本次归档维护任务另见[自身总结](12-02-all-tasks-archive/summary.md)；实际文件完整性、链接修复和生命周期检查见[归档审计](12-02-all-tasks-archive/research/archive-verification.json)。
