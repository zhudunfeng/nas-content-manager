# 静态方案质量与证据复核

- 日期：2026-12-01（Asia/Shanghai）。
- 范围：本任务 PRD、proposal.md、三份研究及 JSONL 上下文；以当前源码和现行契约抽查关键判断。
- 角色与所有权：独立 Trellis 复核，仅写本文件；未修改业务、主方案、其他任务或 spec。
- 结论：未发现影响本轮分析交付的阻塞问题。建议已区分现有能力、需新增的闭环和候选验收目标。

## 已复核的关键判断

| 主题 | 实际证据 | 判断 |
| --- | --- | --- |
| 家庭角色与导航 | `web/src/App.vue:87-94`，`.trellis/spec/backend/family-sharing-contract.md:20-30` | 家庭共享、服务端授权和精简管理导航已存在，方案准确按复用处理 |
| 已有新手提示 | `web/src/App.vue:503`、`:518`，`LibraryDialog.vue` | 已有视觉步骤与空状态；建议新增的是可恢复的接续向导，未称当前毫无引导 |
| 插件自动准备 | `docs/windows.md:88-104`，JMComic/UAV 原生契约 | 明确启用后的私有依赖准备已存在；能力设置界面及配置生效协作属于新增工作 |
| 来源保存后搜索衔接 | `web/src/components/CollectionCenter.vue:148-156` | 保存启用的 JMComic/UAV 来源已有直接进入搜索逻辑，报告没有重复列作缺失 |
| UAV 高级选项 | `web/src/components/CollectionUAVDialog.vue:203-215` | 高级访问/镜像/线路/画质已有折叠，方案保留现状并扩展到其他复杂配置 |
| RSS 自动化与配置门槛 | `CollectionSubscriptionDialog.vue:43-44,71,78`，`internal/app/collection_rules.go:113-192`，`CollectionCenter.vue:313-314` | 定时规则、自动模式与试运行已有；普通用户手写正则是具体门槛，模板与解释属于建议 |
| 目标库合法性 | `internal/app/collection_import.go:75-96`，`CollectionTargetFields.vue:18-46` | 后端同时校验类型和最终路径；按类型推荐仍须重新验证路径兼容，库删除不能静默重建 |
| 获取/发布/入库事实 | `.trellis/spec/backend/collection-contract.md` 的恢复与导入契约 | 摘要视图没有取代既有状态机；下载完成与扫描覆盖、浏览器可解码有明确区分 |
| 失败与未知结果 | `internal/collectionworker/retry.go:11-69`，collection/UAV access 契约 | 同一意图三次执行上限、确认停止、发布归属检查均存在；方案未建议未知写入盲目重发或更换冻结选择 |
| 外部完成目录 | `docs/components.md:35-48` | 部署/API 管理已有，成品仍需预览导入；持续发现与自动导入准确列为新增闭环 |
| 备份状态 | `.trellis/spec/backend/backup-publish-contract.md:7`，`web/src/App.vue:529` | 当前内部根/发布能力不含执行、计划或轮转；方案按既有路线接续，没有当作已完成 |

以上 Vue 短文件名位于 `web/src/components/`。主要先用 CodeGraph `query retry` 定位，随后读取真实方法、前端模板及专属契约；CodeGraph 空结果不用于缺失判断。

## 文档与任务一致性

- 方案首段、分期表和 PRD 明确为静态分析。五分钟、减少一半重复配置、正则输入为零均标为候选目标，未称实测收益。
- PRD 勾选表示本轮分析已交付；任务保持 planning，并明确平台和首要旅程仍可调整，没有把建议变成已获实施确认。
- 外部研究列出官方一手文档及读取日期；滚动文档没有被当作本项目固定版本运行证据。本复核未重跑网络抓取，也未使用无法核对的 web citation 编号。
- 初次文档链接检查时，唯一缺项是当时尚未生成的本文件；写入后复查6份Markdown、13个本地文档/JSONL引用，缺项为零。
- 对已有研究中的显式 `file:line` 引用进行了程序范围校验：50 处可解析引用均未超出当前文件行数。此检查只证明范围存在；上述重点判断另外用源码抽查含义。
- 原 UAV review 任务及 `.current-task` 保留；本次 `git status --short` 仅出现新任务目录，既有跟踪文件无修改。

## 验证与适用范围

- 本地文档引用和 JSONL 路径：通过项目环境中的 Python 检查，13项全部存在。
- Trellis 上下文：主会话记录 `task.py validate` 通过，implement4项、check5项；当前任务类型为 docs。
- 证据含义：已抽查上表相关方法、模板、文档与现行契约。
- Lint：不适用，本轮无业务或脚本源码改动。
- TypeCheck：不适用，本轮未改 TypeScript、Vue 或接口类型。
- 产品测试/浏览器/NAS：未运行；本轮不声称产品验收通过。
- 未生成单元测试类，没有需要清除的新增临时单测。

文档任务按 `.agents/skills/trellis-finish-work/SKILL.md` 的质量门执行：核对事实证据、来源链接、任务覆盖与一致性，不冒认产品测试。

## Spec 评估

本轮没有新增 API 签名、数据库迁移、配置执行或实现约定，候选产品方案不写为现行可执行 spec。将来实施能力设置、持久事件、默认目标或订阅模板时，再补充相应接口、来源优先级、错误矩阵、迁移和回归断言。已有 collection、UAV、家庭权限及备份规范继续作为实现边界。

## 未修复事项与下一步

- 没有本轮必须修改的实现缺陷或阻塞文档问题。
- README 数据库版本和 collection 部分安装说明的滞后已在研究与方案注明；本轮不据此否认新能力，后续可另做文档同步。
- 后续由用户旅程和平台选择确定第一片实施范围；真实新手操作耗时、失败率和目标 NAS 行为仍需实测。
