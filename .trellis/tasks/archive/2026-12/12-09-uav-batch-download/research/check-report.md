# UAV 搜索批量下载独立复核

## Findings (fixed)

- 无需修复的业务缺陷。本次复核未修改 `web/src/components/CollectionUAVDialog.vue` 或 `CollectionCenter.vue`。
- 对真实业务路径核对：跨页选择按规范视频编号去重并限制 10 条；逐条预览与确认提交分离；任务请求在发送前冻结 UUID、预览和目标；已受理任务不重发；显式 409 只读原任务；来源刷新仅废弃未冻结行；父中心 `created` 只刷新列表，显式 `open-task` 才进入详情。

## Findings (not fixed)

- 无待修复问题。规范同步已由主代理负责，当前 `.trellis/spec/frontend/app-contract.md` 的 UAV search batches、错误矩阵及验收规则覆盖本次实现，无额外复核文档改动。

## Verification

- Lint：项目 `web/package.json` 没有独立 lint 命令；未宣称执行 ESLint。业务文件 `git diff --check -- web/src/components/CollectionUAVDialog.vue web/src/components/CollectionCenter.vue` 通过。
- TypeCheck：通过。独立执行 `python -B scripts/project_env.py -- node D:/adunsoftware/nodejs/node_modules/npm/bin/npm-cli.js --prefix web run typecheck`，`vue-tsc --noEmit` 退出码 0。
- Tests：独立真实 Vue setup 状态探针 **47 项通过**。使用当前真实 SFC 经 compiler-sfc/TypeScript 编译，运行真实 Vue `effectScope/setup/ref/reactive/computed/watch`；复用真实 UAV 站点目录、批次常量、`ApiError` 和 UUID 方法，仅替换 API 传输及未挂载子组件。传输故意不因 abort 自动完成，从而检验业务自身拒绝迟到结果。
- 状态覆盖：去重及 10 条上限、整页超限不截断、同查询分页/刷新保留、跨页移除、忙碌保护；关键词/站点/模式/链接/访问/镜像/线路/画质及来源身份/修订/停用/删除同步失效；单条与批次迟到成功/错误隔离；逐条预览独立失败、过期与重读；混合批次来源刷新保留已发请求并废弃未发预览；未知结果不阻塞其他条目、完整冻结请求在过期和来源不可用时恢复；409 原任务读取失败后仅 GET 恢复；卸载后停止后续预览/提交和受理事件。
- 独立证据：`.runtime/uav-search-batch-review-state.json` 包含当前业务源 SHA256、47 条实际断言和验证边界；临时探针 `.runtime/uav-review-state.cjs` 已执行后删除，未增加永久单元测试源。
- 集成证据交叉核对：主代理提供且本复核读取 `.runtime/verify/uav-search-batch-recheck/result.json`；记录 86 项浏览器断言通过，包含四宽度双主题、键盘焦点、来源竞争、两个独立任务入库、标题相等和播放器等。生产构建、真实执行端/FFmpeg、Range 与详细 12 项协议断言由主代理执行并记录，复核未重复运行。
- 边界：独立 setup 探针属于受控状态证据，不替代真实浏览器布局、真实站点、Docker 或目标 NAS 验收。集成运行沿用明确标注的离线桥接/下载协议 fixture，不宣称真实站点联网下载。
- 探针修正记录：首轮探针错误地尝试复用已冻结组件建立下一批；业务按契约拒绝 `leaveBatch()`，导致后续探针请求未发生。已改为每个场景独立 setup 实例并完整重跑通过；首轮探针问题不计作业务缺陷或通过证据。
