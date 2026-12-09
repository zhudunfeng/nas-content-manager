# JMComic 搜索多选交付总结

2026-12-09，本任务已实现并完成本地验收，生命周期为review；未自动提交、部署或归档。

## 实际交付

- 搜索结果可多选最多10本，支持跨页保留、全选本页、清空、摘要逐本取消；改关键词、排序、时间或来源清理选择。空选禁止预览，超额整页选择有解释且不静默截断。
- “预览已选 N 本”进入原批量面板，逐本读取全本预览；确认目标漫画库后“确认下载 N 本”。每本独立反馈、失败隔离，已受理不重发，重复资源定位原任务。
- 来源更新时拒绝迟到预览及错误，并停止旧批次读取；仅未发送条目需要重新预览，冻结UUID/完整请求及原任务事实保留。
- 单本选章、手工编号、正式下载发布扫描和现有阅读器保持原路径。业务仅改`web/src/components/CollectionJMComicDialog.vue`；无新API、数据库迁移或第三方依赖。

## 可复用决策、约束与踩坑

- 复用现有最多10本全本批次：搜索选择只携带ID和显示摘要，最终标题以服务端预览为准；有界内存状态避免跨账号缓存与无限列表累积。
- 将“清理当前页响应”和“搜索意图失效”分开，分页不清空选择；同ID来源修订也必须触发失效。请求取消不足以保护未取消的预览，成功、异常、顺序循环均需来源代数校验。
- 已发送请求属于幂等恢复身份，不能因来源轮询或预览过期换UUID。混合批次只使尚无冻结input的行失效。
- 几何测试遵循已有两帧绘制等待；来源竞争测试等待实际请求就绪，不能以100ms网络假设代替条件等待。中间失败完整保留，不算通过轮。
- 长期规则已回写`.trellis/spec/frontend/app-contract.md`，使用说明同步`docs/jmcomic.md`与`docs/api.md`，避免在摘要重复维护协议。

## 验证证据

- 严格类型和生产构建通过（212模块），真实Vue setup状态探针25项通过；最终浏览器71项通过，异常0、清理成功。包括正式跨页多选、两个独立任务、真实图片入库和阅读，以及服务已经接受后丢响应的同UUID/完整body恢复。
- 四宽度双主题、44px、键盘/原生模态及长标题布局通过；代表最终截图已人工回读。前端集合SHA256为`fa21afde4de002c0d3f634f588c3394d9d060711131cdef08b0744c107f686cd`，脚本及前端当前内容均与result一致。
- 完整命令、分层证据、失败记录和产物摘要见[验证记录](../../../.trellis/tasks/12-09-jmcomic-batch-download/verification.md)。独立审查见`.trellis/tasks/12-09-jmcomic-batch-download/research/check-report.md`。
- 未留临时单元测试源，保留`scripts/verify_jmcomic_search_batch.py`作为集成回归入口。

## 未完成事项与下一步

- 实现及本地验收无已确认遗留问题。上游为固定协议样例，未执行真实站点、Python桥接、Docker、容量或目标NAS验收，不能将本地fixture结果当远端成功。
- 下一步由用户审阅提交；部署更新后，在目标环境搜索多选两本并核对任务、标题和阅读。若需连接目标，统一使用`ssh instabox`或本地私有连接记录路径。用户提交后再按归档规范处理本任务。

## 来源路径

- 需求与决策：`.trellis/tasks/12-09-jmcomic-batch-download/prd.md`。
- 研究、实现与复核：该任务`research/`。
- 正式入库及阅读：`.runtime/verify/jmcomic-search-batch-final-recheck/result.json`及同目录截图；受控状态探针`.runtime/jmcomic-search-batch-review-state.json`。
- 契约：`.trellis/spec/frontend/app-contract.md`、`.trellis/spec/backend/jmcomic-contract.md`、`.trellis/spec/backend/collection-contract.md`。
