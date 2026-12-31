# 现有使用流程与交互门槛

- 研究问题：当前哪些操作需要用户理解技术结构，哪些现有交互已经在简化流程？
- 范围：当前源码、使用文档与既有评估；静态检查。
- 日期：2026-12-01，Asia/Shanghai。
- 基准：security / e5247ec，开始时工作树干净。

## 检索方法

先执行 Trellis get_context，确认开发者 zdf、UAV review 背景和既有规划；读取 frontend/backend spec 索引。CodeGraph sync 实际同步 43 个变化文件，之后 status 为 321 文件、7570 节点、20799 边。通过 query setup、CollectionSourceDialog 定位，再用当前源码读取与 rg 核实。CodeGraph 只用作定位，缺失结果不作为功能不存在的唯一依据。

Windows 的 project_env 不直接运行 .cmd；调用已安装 CodeGraph shim 的 node 入口，仍继承项目 .runtime 环境，无需改变系统环境。

## 流程事实与用户影响

| 场景 | 已有实现与来源 | 使用负担 | 可以复用的简化方向 |
| --- | --- | --- | --- |
| 首次进入 | App.vue:503 显示创建账户/添加目录/开始浏览步骤；App.vue:130-153 创建账户后初始化原页面；LibraryDialog.vue:63-85 提供已挂载目录浏览与添加扫描 | 步骤提示已有，但账户创建后的下一步主要由空状态按钮承担；用户仍需选择名称、类型和目录。原生授权根与网页创建库是两次不同操作 | 增加可续接、可跳过的引导，展示“选择目录→建议名称/类型→确认扫描”，保留目录授权与建库的区别 |
| 启用获取能力 | docs/windows.md:88-117 列出同级 .env、托管模式/插件开关和重启方式；缺失依赖已可自动准备 | 用户需懂开关、模式、配置优先级和修改后生效方式；只加来源不会启用被关闭的运行时 | 用本机能力设置向导呈现关闭/待准备/准备中/就绪/失败，保存前展示生效方式，复用现有准备与重检流程 |
| Windows BT | docs/bt-windows.md:9-65 包含 qB WebUI 配置、下载根隔离、PowerShell 私密目录与密码、sources.json、bt.json | 接入已有引擎仍需编辑多个文件，路径映射及凭据操作负担明显 | 图形化填写、测试、路径预检、原子保存；凭据继续留在本机私密边界。已有外接引擎和托管部署分别识别 |
| 来源配置 | CollectionSourceDialog.vue:20-62、173-245 按来源类型提供条件字段；外部来源已有选择服务→连接/部署→保存并检测，完成目录折叠 | 不能笼统认定来源表单全量暴露；部分来源仍需要先理解来源类型、执行端和根/子路径 | 延续现有折叠，用“漫画搜索/视频搜索/订阅/导入文件”引导到相应类型，聚合能力检测与下一步 |
| 搜索和下载 | CollectionCenter.vue:145-157 保存漫画/视频来源后可直接进入搜索；CollectionUAVDialog.vue:203-215 已将访问/镜像/线路/画质折叠 | 已有快捷衔接，不应再列为未实现；目标库仍需要按请求配置 | 复用现有对话框和高级区，增加明确的同类型目标建议及成功配置记忆 |
| 入库目标 | CollectionTargetFields.vue:40-46 共用类型/已有库/新建库字段；服务端仍须验证路径与类型 | 用户多次面对相同目标选择；“所有同类库”不等于每个库都能接收该来源的产物 | 按管理员+来源+类型记忆有效目标；失效、权限或挂载变化时重选；新建库仍保留明确授权 |
| 故障发现 | App.vue:98-100 普通反馈约4.5秒；App.vue:528 有持久扫描任务和重试；CollectionCenter.vue:299-328 有能力、来源错误、获取与入库状态；EngineStatusCards.vue:29-43 会保留旧状态并标明失败 | 状态并非不存在，但散在后台任务、下载、收集、引擎与桌面诊断；需要用户判断下一步 | 增加聚合“需要处理”视图，持久引用已有任务/错误，展示原因、影响、可执行修复入口和最近检测时间 |
| 设置和维护 | App.vue:529 展示只读空间/扫描/工具参数和临时快照下载；server.go:500-503 返回这些参数；README.md:123-138 明确持久备份尚未开放 | 用户需要编辑部署配置，备份依赖手动下载；不应把内部存储能力称为已经可用的定时备份 | 先健康聚合和可解释修复，再按现有备份路线补执行、历史、定时、轮转及恢复演练 |
| 家庭成员 | App.vue:87-94、507-529 已按 admin/viewer 限制管理导航；docs/accounts.md 记录按库授权和个人状态隔离 | 家庭权限和精简管理入口已交付，仍可改善无授权提示、首次成员引导和内容导航 | 复用现有角色/服务端ACL，不再新建第二套“简洁模式”权限机制；偏好只调整展示 |

文件均为仓库相对路径；Vue 组件位于 web/src/components/，App.vue 位于 web/src/，server.go 位于 internal/app/。

## 交互指导来源与适用性

应用 ui-ux-pro-max，查询 progressive disclosure advanced settings 返回不相关排版结果，已弃用；按技能要求收窄为 form complexity，核对所得 Forms / Submit Feedback 与 Accessibility / Form Labels：提交应显示处理中/成功/错误，字段需关联可见标签。仅采用这两项匹配结果，未把误检当作高级配置指南。

主会话尝试 web.run 检索及打开 NET_HOST_0048 details/error-summary，但工具未返回可用正文或引用；不使用该来源支持结论。外部模式以另一个研究文件中已实际核验的官方文档为准。

## 推导与建议边界

- “配置分散、技术概念负担较重”是由静态流程推导的可用性假设，尚无用户访谈、录屏或任务完成率实测。
- 目录类型建议只能基于已授权目录内的有界样本。混合目录、漫画图片与照片的歧义应显示建议供确认，不能静默归类。
- 新网页设置不能越过桌面本机控制面、改写 Compose 挂载或修改用户级环境；需按运行方式设计受控配置接口。
- 统一展示可以汇总，但来源已保存、工具已就绪、下载已完成、产物已验证、条目已入库、浏览器可解码是不同事实。
- 没有运行产品、浏览器或NAS验证，没有读取真实凭据；性能与收益目标只能作为候选验收指标。

## 相关规范与既有规划

- .trellis/spec/frontend/app-contract.md
- .trellis/spec/backend/cross-platform-contract.md
- .trellis/spec/backend/bt-windows-contract.md
- .trellis/spec/backend/engine-bootstrap-contract.md
- .trellis/spec/backend/collection-contract.md
- .trellis/spec/backend/family-sharing-contract.md
- .trellis/tasks/archive/2026-12/11-30-nas-capability-gap-assessment/assessment.md
- .trellis/tasks/archive/2026-11/11-23-nas-evolution-plan/roadmap.md

既有评估中的“家庭共享尚缺”已被后续实现更新，本轮以当前代码和 accounts.md 为准；旧计划只作索引，不当作当前功能状态。

> `NET_` 网络端点与来源见[本地记录](../../../../../local/markdown-network-endpoints.md)。
