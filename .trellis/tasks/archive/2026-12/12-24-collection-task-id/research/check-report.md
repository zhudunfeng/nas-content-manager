# 任务 ID 展示独立审查

## Findings (fixed)

无。当前改动符合 PRD，未发现需要修复的确定问题。

## Findings (not fixed)

无。浏览器四宽度、双主题和读取失败场景由主代理继续验收，不将静态审查视为浏览器结果。

## Verification

- 代码范围：`web/src/components/CollectionTaskDialog.vue:221`，只增加任务 ID 文本。
- 身份：直接绑定当前响应式任务的 `task.id`，未截断、改写或生成新标识；初始快照和后续详情/操作响应均沿用现有任务状态路径。
- 展示：`code` 文本经 Vue 转义，保留原值和选择复制能力；继承 `field-hint` / `collection-callout` 的 `overflow-wrap:anywhere` 及主题颜色。没有增加焦点目标或改变弹窗行为。
- 规范：未新增方法、实体字段或配置，无额外类型和中文注释缺口；未改变 API 或状态流转。
- Lint：项目未配置独立 lint 命令；`git diff --check` 通过。
- TypeCheck：`python -B scripts/project_env.py -- npm --prefix web run typecheck` 通过，执行 `vue-tsc --noEmit`。
- Build：实现代理已执行包含类型检查的生产构建并报告通过；审查未修改产品代码，因此未重复生产构建。
- Tests：本次为展示性模板增补，无新增单元测试文件。真实浏览器验证与最终验收证据由主代理记录。
- Spec：任务 ID 完整展示可同步至现有前端应用契约；由主代理处理，未在本报告中新增独立规则。

来源：`prd.md`、`web/src/components/CollectionTaskDialog.vue`、`web/src/components/collection.css:63`、`web/src/style.css:118`、`.trellis/spec/frontend/app-contract.md`。
