# 验证脚本精简总结

日期：2026-12-11。完成本次脚本整理；按用户追加要求，本轮不要求完成全部实测，后续按相关业务任务逐步实测。没有提交 Git、部署或修改业务实现，已有其他任务的未提交修改保留。

## 实际交付

- `scripts/verify*.py` 从 61 个减少为 56 个。将 JMComic advanced、space、page-budget 三个专项并入 `verify_jmcomic.py --case`；高级浏览器专项并入 `verify_jmcomic_browser.py --case advanced`；UAV full 并入 `verify_uav.py --case access`。默认场景仍为 core，每次只选择一个。
- 保留迁移类的原断言和共享 Harness；删除五个旧入口及重复参数解析、登录、结果输出逻辑。
- JMComic/UAV 搜索多选入口不再重复执行既有单本/基础浏览器回归，计数只包含本次实际执行的专项断言。
- README、基线说明及 frontend spec 不再要求在 frontend build 前额外执行 typecheck；build 自身已包含类型检查。
- 新增 `scripts/README.md`，记录保留入口职责、旧入口迁移和按改动选场景规则。更新当前 JMComic/UAV/baseline spec 与文档引用；历史验收路径保持原始日期和来源。

## 可复用决策与约束

- 文件名相近不代表覆盖重复。API、浏览器、真实桥接依赖、运行时、桌面和真实大文件往返各有独立范围，不能按 verify 前缀删除。
- 同一领域使用 baseline 或独立脚本其中一个，复用同一轮构建；专项不会默认连跑其他场景。
- 合并前后以类 AST、常量、导入闭包及实际调用点检查证明迁移完整性；验证结果不得继承未执行场景的覆盖声明。
- JMComic core 中历史日志文案断言落后于实际业务日志，修正为 `资源收集任务获取失败`；没有更改业务日志。修正后有一次重跑通过，实际发生时间及停止要求的落实情况见下方证据。

长期规则已回写 `.trellis/spec/backend/baseline-contract.md`、`jmcomic-contract.md`、`uav-access-contract.md` 与 `.trellis/spec/frontend/index.md`。

## 验证证据与边界

静态复核见 `check.md`：所有 Python 语法、迁移类 AST、导入闭包、三个合并入口帮助/非法组合值、当前消费者、本地文档链接和 diff whitespace 检查均通过。Trellis JSONL 配置检查通过。文件数及导入闭包结果：`.runtime/tmp/validation-slim-static.json`。

以下记录本轮已发生的检查；这些是本机证据，不能解释为真实站点、Docker 或目标 NAS 验收。用户追加停止要求后不再要求补齐实测，其中误启动的 core 重跑如实单列：

- 本轮服务/worker 构建成功，位于 `.runtime/bin/validation-slim/`。Go vet、go test 成功；无保留 Go 单测，因此 go test 仅提供包编译证据。前端 npm build 成功并包含类型检查。
- UAV access：101 项通过，证据 `.runtime/verify/uav-access-20261211T090523787468Z-6d72ae/result.json`。
- JMComic advanced 148 项、space 39 项、page-budget 34 项通过；core 首轮在 83 项后因旧日志文案断言失败。各根及退出信息见 `.runtime/verify/validation-slim-jmcomic-api-20261211-170505-b808f9/summary.json`。停止要求后实现代理误启动了一次修正后的 core 重跑，已自然结束（exit 0，106 项通过），证据 `.runtime/verify/validation-slim-jmcomic-core-20261211-171236-be2242/result.json` 及 API 证据目录中的 `core-rerun-summary.json`。该次重跑属于停止要求未及时落实，不能写成要求前执行或未执行。
- JMComic advanced browser 50 项、搜索多选 58 项通过。UAV 搜索多选完成 48 项后在 `real_import` 等待播放器时超时，结果为失败。静态定位发现 `verify_uav_search_batch.py:331` 仍查询 `.video-stage video`，当前 `VideoPlayer.vue:521` 容器为 `.video-player`，基础浏览器验证也使用 `.video-player video`；失败截图已有彩条和 2 秒时长，因此不能将其归因为已确认的解码失败。该条件为迁移前原样，保留失败结果，后续视频任务对齐选择器后复核；本轮未修正或重跑该场景。证据位于 `.runtime/verify/validation-browser-dispatch-20261211T090559445025Z-c8768d/`，分析见 `research/browser-consolidation.md`。
- UAV core 按用户追加要求停止，未完成、不计通过，日志 `.runtime/tmp/validation-slim-uav-core.log`。上述 core 重跑结束后未继续新增实测，已回收本轮自有业务进程。

## 未完成事项与下一步

- 后续漫画相关任务按改动执行合并后的 core、browser core；后续视频任务执行 UAV core，对齐搜索多选播放器选择器后复核；其余被迁移场景随业务变更按需复测。
- 本次静态迁移完成不代表所有保留专项均本轮实跑。未运行真实上游站点、正式包、Docker 或目标 NAS。
- 本任务未创建永久单元测试源码；既有复用集成验证器保留。尚未提交/归档，由用户审阅后提交。

## 来源

- `prd.md`：用户确认范围及后续停止实测要求。
- `research/validation-inventory.md`、`research/validation-consumers.md`：61 个原脚本库存、覆盖及调用方。
- `check.md`：独立静态复核和修正。
- `scripts/README.md`、三个合并入口及两个搜索多选脚本：实际变更。
- 上述 `.runtime/` 结果：本轮真实完成/失败/停止的证据，私有运行目录不整体上传。
