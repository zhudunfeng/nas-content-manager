# Huangguo 并发分片末尾恢复修复

日期：2026-12-13（Asia/Shanghai）。基线 `auto / 09dfb95aae48bae33241cba67ffa8be6572fd928`，本轮起始工作区干净。代码和记录留在工作区，未提交或归档。

## 实际交付

- `internal/collectionworker/uav_relay.go` 支持固定下载器同次 HTTP 重试的 `bytes=n-`。验证206起点、尾部、总长和实际正文长度；服务器完整200重发时保留完整响应语义，下载器安全重写分片。
- 不改并发默认值或重试次数；不跳片。清单闭区间、密钥、预算、HTTPS/来源作用域和完整解码限制保留。
- `scripts/verify_uav_fragments.py` 是可重复执行的本地真实下载器/中继故障验证，临时 Go 源只通过 overlay 注入，结束后删除。规范已回写 `.trellis/spec/backend/uav-contract.md`，实际验证记入 `docs/verification.md`。

## 根因与可复用决策

- `--no-continue` 影响首次读取旧片，但固定 HttpFD 在同次断流重试时仍会读取当前 `.part` 大小并发送开放式 Range；原中继只接受闭区间，提前400拒绝，增加重试次数不能修复协议不匹配。
- 并发下载完成计数接近总数不等于有序拼接已完成；必须验证中继请求、完整有序字节及真实解码。
- 普通片段内部恢复与清单 BYTERANGE 不同：开放范围可以安全接受完整200重下，闭区间仍须严格206；禁止把200伪装为206后追加导致重复内容。

## 验证证据

- 红灯：`.runtime/verify/uav-fragments-20261213T073912464476Z-9b431e/result.json`。末尾2片实际断流，下载器向中继发送2个开放Range；中继向上游0个，无法产出最终媒体。
- 最终全量绿灯：`.runtime/verify/uav-fragments-20261213T075121873834Z-c08c1f/result.json`。正确206恢复与200完整重发均四并发、十二片596524字节，摘要 `70a423759b7112815d321faa63a43623f9c101e013478f196b54dd9b62270767`，实际封装/完整解码/十二秒时长通过；永久失败及取消有界结束；18项范围边界通过。
- 真实应用/worker/FFmpeg，离线桥接/下载器的既有core：`.runtime/verify/uav-20261213T075049746012Z-677ce3/result.json`，137项通过。首次标准入口在worker认证请求遇到本机WinError10054；显式对urllib使用空代理后同一测试完整通过，首次失败证据保留在 `.runtime/verify/uav-20261213T074849583875Z-548187/result.json`。
- Go vet、go test全部包（无保留单测，仅包编译证据）、Windows应用/worker构建、Linux ARM64 worker交叉构建、gofmt、Python AST、Trellis上下文与差异检查通过。逐项计数和源码/产物摘要见 `verification.json`。
- 独立 Trellis 审查未发现阻塞问题，未修改最终实现；报告见 `review.md`。
- 来源分析与外部抓取限制：`research/yt-dlp-tail.md`；生产只读状态：`remote-observation.json`。当时生产13/73且单并发，仍在推进，不能声称复现了用户历史尾部现场。

## 边界、未完成事项和下一步

本修复阶段使用固定版本库启动器，非官方独立EXE；真实中继连接本轮TLS夹具，不代表所有CDN行为。本阶段未执行真实站点下载、浏览器验收或Linux目标运行，也没有修改线上设置、重试生产任务或部署容器。

随后按用户授权，**2026-12-13 16:23（Asia/Shanghai）已部署OCI采集worker并验收通过**；服务器ARM64隔离回归、实际镜像和二进制、公网入口及原分片保留证据见 `../12-13-oci-huangguo-rollout/summary.md` 和该任务 `verification.json`。原失败任务未自动重试。

生产连接信息仍仅保存在忽略的本地记录中，材料统一使用 `ssh instabox`。任务保持未归档，便于审阅和后续部署引用。
