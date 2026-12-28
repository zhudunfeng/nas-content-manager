# 服务日志与trace交付总结

## 实际交付

管理员新增“服务日志”，可从桌面侧栏、手机更多和监控页进入，聚合主应用、已配置worker及已启用helper的近期安全日志。支持来源、精确级别、时间、字面关键词与Trace ID筛选，显示局部故障、有限留存、截断和旧快照，支持本次结果分页、手动刷新及默认关闭的15秒自动刷新。

每个应用处理请求将同一标识放入请求头/响应头`X-Trace-ID`和JSON对象顶层`traceId`；成功和拒绝一致，受信任app→worker/helper透传。完成记录包含路由模板、方法、状态和耗时，关键请求业务日志使用context关联。媒体/HTML/文件和遗留顶层数组通过头携带，保持正文与流式行为。后台日志可无trace，长期异步工作仍以原任务/操作编号关联。

## 可复用决策

- 选择共享slog采集、固定服务API和有界轮转journal，保留原日志目的地；只读固定来源避免把任意路径、Docker权限或工具原始stderr暴露给页面。
- 安全窗口内存2000条，消息1024字节、12字段/160字节值、4096字节单条编码，journal4MiB加一轮转。先脱敏再落盘；写盘异常memory-only，不阻止业务。
- 远端各2秒/1MiB，并行固定两个来源，原始完整必填形状校验再类型/内容校验、重新脱敏。字段名也有固定白名单；未知自由字段及分组前缀不进入安全窗口。
- JSON元数据用RawMessage保持int64，strict helper/desktop HTTP解码仅移除经校验的顶层扩展，控制管道及持久业务协议保持原有约定。trace在upload最终64KiB编码前加入。

长期契约：[logging-guidelines.md](../../../../spec/backend/logging-guidelines.md)，验证器规则同步至[baseline-contract.md](../../../../spec/backend/baseline-contract.md)。

## 踩坑与约束

- typed零值不能证明必填键存在，需要在raw JSON逐层拒绝缺失、null、重复、大小写别名和未知字段。
- 日志键名和WithGroup前缀同样可能携带秘密，不能只脱敏value。原输出结构与安全查询窗口分别处理。
- ServeMux的Pattern会随request指针复制丢失；同步中间件保留指针，使外层完成日志读到匹配路由。Store关闭等待必须覆盖外层完成日志。
- helper首次卷认领检查目录为空，journal只能在认领后创建。后台任务ctx不能替换为浏览器请求ctx，以免断开页面取消持久操作。
- 新增trace改变顶层对象精确比较。长期验证器校验并移除仅顶层HTTP扩展后比较业务；raw专项、嵌套字段及控制/持久JSON不剥离。

## 验证证据

最终Windows主服务SHA256`f1d33b9db9a7bce87400b4b6935e1e28f5292df08bbbb665d74264c5a521fcf3`。日志78项、监控62项、核心56项、浏览器下载38项、播放器40项、漫画阅读83项通过；共享10组和后端6组临时专项通过后清源，前端类型/生产构建与14项源码断言通过；Go vet/test和三个服务三平台9构建通过。具体计数范围、命令、摘要、预检失败和限制见[verification.md](verification.md)。独立检查：[check-report.md](research/check-report.md)；架构比较：[log-architecture.md](research/log-architecture.md)。

## 未完成与下一步

本轮完成本地实现，保持review，未提交、归档或部署。Linux为交叉构建，helper为定向handler/协议验证；目标NAS的实际部署、私有socket、磁盘写入与跨服务联查尚待验收。Windows软链接子用例因权限跳过，race检测因CGO/gcc不可用未执行；多GiB、长期负载、断电与真实外部服务原生日志不在本轮证据内。

后续按用户指示审阅/提交，部署后用`ssh instabox`核对三来源状态和实际请求关联；如需长期审计或外部服务原生日志，应另建明确留存与来源协议任务。用户说明：[docs/service-logs.md](../../../../../docs/service-logs.md)，接口：[docs/api.md](../../../../../docs/api.md)。
