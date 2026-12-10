# Huangguo 搜索分页与诊断归档回顾

日期：2026-12-10。归档前状态为 `in_progress`，但 [verification.md](verification.md)、[production.json](production.json) 已记录 2026-12-09 实现、上线和真实搜索通过。状态滞后不抹去交付，也不扩大验收范围。

## 实际交付

- 固定上游解析器按实际单集构造每页 100 条逻辑页，以额外真实单集判断 `hasNext`；作品/单集身份去重，跟随合法连续下一列表，并保留总时间及工作量预算。
- 搜索和预览使用完整固定中文阶段诊断，跨 Python、worker、应用边界重新验证，未知正文不向用户暴露。
- 2026-12-09 19:06（Asia/Shanghai）仅生产 worker 切换到 `instabox-20261209-huangguo-r1`；主应用及其余六容器保持原身份，账号、会话、任务及 54 份私有配置保留。

## 可复用决策、原因与约束

- 列表作品数不等于展开后的单集数；逻辑分页应有去重、真实续页和工作预算。动态上游结果不提供跨页固定快照。
- HTTP 200 不保证协议内容有效；诊断只允许精确文案及有限 HTTP 状态，不能只检查错误编号后透传未知文本。
- Windows 启动程序需检查 Go 实际压缩结果并启动真实固定 Python；保留 24000 字符限制。最终启动程序 23730 字符，Python 单方估算不足以证明可运行。
- 主应用 `/healthz` 为 `{"status":"ok"}`，worker 为 `{"ok":true}`；worker 镜像没有 curl，候选验证应使用已有 Python。两次候选误判没有切换生产。
- 长期规则已有 [UAV 契约](../../../../spec/backend/uav-contract.md)、[访问契约](../../../../spec/backend/uav-access-contract.md) 和 [部署契约](../../../../spec/backend/runtime-contract.md) 覆盖，本轮无需另建重复规则。

## 验证证据

- [修复前现场](before-diagnostic.json) 与 [固定解析器复现](research/before-fix.json)：整页展开超过 100，旧链路返回笼统错误。
- [桥接验证](bridge-verification.json)、[实施报告](research/implementation-report.md)：真实固定解析器、替代 HTTP 传输及禁站点网络的分页、预算、会话、诊断回归通过；这些是离线证据。
- [独立审查](research/check.md)、[诊断验证](quality-diagnostics.json)：桥接 66 条固定文案、扩展 HTTP 模板、应用 1127 条文案及 1002 个状态实例等分别验证；不累加为独立功能数量。临时测试源码已删除，清源后 Go test 只作编译证据。
- [候选验收](preflight.json)：真实站点两页分别 100/89 集，跨页无重叠；深页受预算拒绝并提供 `HG-S026` 建议。
- [生产验收](production.json)：原失败搜索返回 HTTP 200、100 集、`hasNext:true`，耗时 2.31 秒；健康、schema10、原数据与服务身份核对通过。[构建证据](build-verification.json) 保留增量运行时复用边界。

## 未完成事项和下一步

未创建生产下载、重试旧任务或验证最终影片入库；未进行新的已登录网页交互。需要用户选定实际资源后再单独验收下载/入库。本次只汇总既有证据，没有新增远端测试。回退材料位于远端 `.runtime/deploy/huangguo-response-fix/before/`，原回退入口只恢复文件/worker、不恢复数据库，未完整演练。连接统一使用 `ssh instabox`。
