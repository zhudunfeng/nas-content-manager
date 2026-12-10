# UAV 搜索多选实现记录

2026-12-09。实现范围仅为 UAV 弹窗和收集中心的一处事件接线；未修改 API、worker、后端状态机或其他任务。

## 实际修改

- `web/src/components/CollectionUAVDialog.vue` 增加规范单视频编号去重的内存选择，沿用 `collectionBatchLimit=10`；跨页和同条件搜索保留选择，提供本页全选、清空、摘要逐条取消，整页超额时禁止静默截断。
- 保留“选择并预览”和单链接入口。搜索多选通过“预览已选 N 条”进入顺序预览面板，再确认同一视频目标后逐条创建任务；搜索标题仅用于摘要，预览和任务标题仍由服务端决定。
- 每条独立保存预览、状态、错误、冻结后的完整 body/UUID、实际任务与去重原任务编号；任务已受理后不重发，未知结果重试保持原体，过期预览不影响已发请求的对账。
- 明确409去重仅查回原任务；读取失败提供“重新读取原任务”，不会重发未受理的新计划。单条流程也补齐同一只读定位行为。
- 来源 ID/修订、站点、模式、关键词、链接及访问/镜像/线路/画质变化推进元数据代数并取消旧预览。顺序预览在每条前检查代数，迟到成功与错误不能恢复旧状态。混合批次只使尚无冻结 input 的行失效；已发送的任务请求不因来源轮询而取消或重写。
- `CollectionCenter.vue` 新增 UAV `created` 事件刷新监听。批次首项受理保持弹窗，只有用户显式“查看任务”才卸载弹窗并打开原详情。
- 原生复选框关联中文名称、选择状态和提示；44px 标签/操作、语义主题色、键盘焦点与长标题换行沿用项目现有布局。跨页选择不写 localStorage 或 sessionStorage，卸载取消请求并释放计时器。

## 已执行检查

```text
python -B scripts/project_env.py -- npm.cmd --prefix web run typecheck
git diff --check
```

- `vue-tsc --noEmit` 退出0。
- 空白检查退出0；仓库既有 LF/CRLF 提示不属于检查失败。
- `web/package.json` 未提供独立 lint 命令，本次未声称执行 ESLint。
- 未创建临时单元测试源。完整生产构建、真实浏览器和下载入库集成由主代理执行，不能把此实现自查当为已通过的产品验收。

## 约束与下一步

- 需要主代理验证真实隔离搜索多选、至少两个独立任务与视频标题/入库/Range/播放器，及部分预览失败、未知提交同体恢复、来源修订竞争、四宽度双主题。
- 本实现不代表真实 UAV Python/yt-dlp、公开站点、Linux挂载、Docker或目标NAS成功。未提交、部署或归档。
- 来源与协议依据：本任务 `prd.md`、`research/uav-batch.md`，`.trellis/spec/frontend/app-contract.md`、`.trellis/spec/backend/uav-contract.md`、`.trellis/spec/backend/uav-access-contract.md`，以及已有 `CollectionJMComicDialog.vue` 批次模式。
