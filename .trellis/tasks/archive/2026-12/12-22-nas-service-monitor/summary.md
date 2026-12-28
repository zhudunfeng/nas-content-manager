# NAS服务监控交付记录

2026-12-22，本地实现与验证完成，任务保持 review。没有提交、归档或部署，用户原有JMComic任务与代码改动保留。此状态不代表目标NAS验收通过。

## 实际交付

- 管理员桌面侧栏与手机“更多”新增服务监控，按需加载，适配四种宽度和明暗主题。
- 管理员 `GET /api/monitor` 返回实例运行时间、CPU、内存、Go堆与协程、五个固定服务状态，以及配置目录所在文件系统的总量/已用/当前可用和使用率。
- 默认15秒自动刷新、手动刷新、暂停、隐藏恢复、12秒请求超时；失败保留标记过期的快照，卸载或会话变化立即停止并隔离迟到响应。
- 新增[使用说明](../../../../../docs/monitor.md)、API说明、监控spec及长期集成验证脚本。

实现来源：`internal/app/monitor*.go`、`internal/app/server.go`、`internal/app/collection_settings.go`、`web/src/monitor.ts`、`web/src/components/ServiceMonitor.vue`，以及App导航、类型和图标的最小接入。没有schema迁移、新配置或额外监控依赖。

## 可复用决策

- 监控只读固定事实。SQLite真实Ping、qB后台快照保留原同步时间并对过旧结果降级；搜索仅有配置显示configured。worker只做有界GET capabilities及协议检查，避免复用写nonce的ready流程。来源：[研究](research/monitor-architecture.md)、`monitor_services.go`、`collection_settings.go`。
- 各路径报告所在文件系统，不加总可能同卷的卡片，不递归扫描目录。已用为total-free，可用保留系统预留/配额语义；缺失目录不退回父目录。空值与真实零值分开表达。来源：`monitor_storage.go`、平台磁盘文件、`ServiceMonitor.vue`。
- CPU差分首样为空、Go堆单独标注，容器可见资源不宣称物理NAS或容器quota。无新后台采样goroutine，以短缓存和串行gate限制并发探测。来源：`monitor_system_*.go`、`monitor.go`。
- 会话变化清理和每次await后的代次校验同时使用；超时、卸载和迟到响应分别验证，避免只在超时后卸载却误称证明在途卸载。来源：`ServiceMonitor.vue`、`scripts/verify_monitor.py`。

以上长期规则已回写[监控契约](../../../../spec/backend/monitor-contract.md)，并由[后端](../../../../spec/backend/index.md)和[前端](../../../../spec/frontend/index.md)索引引用。

## 踩坑与约束

- 普通mutex等待不响应context；审查改为可取消gate，20轮40子场景通过。gate保障排队取消，不能终止挂死的native文件系统调用，禁止以无限goroutine伪造取消。证据 `.runtime/verify/nas-monitor-build/gate-review-checks.json`。
- 现有非读取路由兜底返回404，初轮验证误期望405；修正脚本和spec，失败轮保留，不计入通过结果。
- 共享formatSize会把0显示为破折号，监控显式处理0 B和null；配置事实、历史成功和实时健康不能混用。来源：[研究](research/monitor-architecture.md)和监控spec。
- 构建必须绑定审查后产物，旧53项集成不能替代最终gate修复后的验收；保留用户改动并明确工作区为dirty。所有临时单测源执行后删除，证据保留在.runtime。

## 验证证据

- 最终监控62项通过（25真实API、21真实浏览器、14展示夹具、2产物身份），0未处理异常，清理成功：`.runtime/verify/nas-monitor-final-integration-1/result.json`。
- 最终核心媒体、鉴权、扫描、用户状态和SQLite快照56项通过：`.runtime/verify/nas-monitor-final-core-1/run-manifest.json`。
- Vue严格类型及生产构建、Go格式/vet/test、Windows构建、Linux amd64/arm64交叉构建通过：`.runtime/verify/nas-monitor-build/final-checks.json`。清源后Go test仅作编译证据，另有实施31子场景及gate40子场景行为记录。
- 最终exe SHA256 `d8470b31f06fc56d071b220f9e590cce85bc499a0a268919d6cc32b7da4d1394`；前端集合SHA256 `f05ed764c6b49875104c8c9b2b59958ed5d564cc62cba8572a91d017bd147968`。

命令、各轮构建身份、截图、失败轮和限制详见[verification.md](verification.md)。本地.runtime证据不纳入Git，也不能整体上传含隔离凭据和数据库的验证根。

## 未完成与下一步

本地交付范围已完成。目标NAS尚未部署，真实Linux运行、容器资源范围与配额、目标挂载权限/容量、真实qB/worker状态、长时间并发和慢网络挂载仍需实机验收；只用 `ssh instabox`，真实连接值保留于 `.trellis/local/instabox-connection.md`。SMART、任意服务启停、时序趋势和告警不在本次范围。
