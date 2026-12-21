# Huangguo 分片恢复独立审查

日期：2026-12-13。审查范围：`internal/collectionworker/uav_relay.go`、`scripts/verify_uav_fragments.py` 及本任务 PRD、研究和红绿证据。

## Findings (fixed)

无。未发现需要修改的阻塞问题；本审查未改动产品或回归脚本。

## Findings (not fixed)

无范围内阻塞问题。

## 行为核对

- 开放式 `bytes=N-` 仅在已登记、非密钥资源上新增接受；数字溢出、后缀、多区间和预算外起点仍拒绝。
- 206 续传要求起点一致、明确总长度、真实末尾及预算匹配；剩余长度被重新限定，并继续将最后一字节保留至上游 EOF，短体和超长体不能成为完整响应。
- 对忽略开放范围的 200，仅允许没有 Content-Range 的完整重发，保留 200 语义让固定下载器重写本片。闭区间 BYTERANGE 仍严格要求匹配的 206，AES 密钥仍要求完整 16 字节。
- HTTPS、逐跳网络授权、CDN 头作用域、资源撤销及操作取消路径均沿用原实现。未调整并发、重试默认值、依赖锁、持久状态或发布门禁。
- 回归使用真实下载器进程、生产 Go 中继和受本轮证书约束的本地 TLS 上游；实际记录下载器到中继及中继到上游的开放范围计数。十二片源文件独立拼接为预期字节，成功路径比较全部字节并调用真实 FFmpeg 完整解码和时长门禁。

## 验证证据

- 红灯：`.runtime/verify/uav-fragments-20261213T073912464476Z-9b431e/result.json`。末尾两片实际断流，下载器提交两个开放范围请求但未抵达上游，无最终源文件；正确续传/忽略范围两个场景失败。该证据不同于更早的夹具参数错误，不将零请求的启动失败计为复现。
- 完整绿灯：`.runtime/verify/uav-fragments-20261213T074354406379Z-e9ef79/result.json` 与 `logs/go-relay.log`。正确 206 续传、200 整片重发两路径均有真实四请求重叠、两个中继开放范围请求、末尾各一个上游续传请求；596524 字节及摘要完全一致，十二秒视频离线封装、完整解码通过。永久失败和取消分别约 2760/2637ms 结束，未生成最终源文件。
- 补充边界：`.runtime/verify/uav-fragments-20261213T074709010847Z-9b80af/result.json`，18/18，通过起点预算、总长度溢出及 AES 范围拒绝等附加检查。
- 本审查直接执行：`gofmt -l internal/collectionworker/uav_relay.go` 无输出；Python AST 解析通过；`git diff --check` 通过；`internal/collectionworker/uav_fragments_verify_test.go` 不存在，证据均记录 overlay 测试源已清除。
- 全库 Go vet、Go 包编译检查和 Windows worker 构建由主代理本轮执行并报告通过；为避免重复测试，本审查未再启动全套构建或测试。空 Go 常驻单测套件只算包编译证据。

## 验证边界

固定下载器为安装的 `2026.10.26` 库 launcher，不冒称核验过官方独立 EXE。夹具不证明真实公网站点、生产长视频或 OCI 部署已通过。本审查未操作远端或生产下载；未提交、归档或修改既有业务数据。
