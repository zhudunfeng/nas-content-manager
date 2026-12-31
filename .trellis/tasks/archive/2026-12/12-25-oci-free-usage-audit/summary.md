# OCI 2026 年 12 月免费额度核对

只读查询覆盖账户全部已订阅区域（主区域大阪 `ap-osaka-1`）和唯一活动区间（根区间）。账务订阅返回 `PAYG / UPGRADED`，计费币种 SGD。未变更云资源、网络、计费配置或配额。

| 项目 | OCI 已用 | 免费上限 | 剩余 |
| --- | ---: | ---: | ---: |
| A1 CPU（OCPU 小时） | 483.4364 | 3,000/月 | 2,516.5636 |
| A1 内存（GB 小时） | 2,900.62 | 18,000/月 | 15,099.38 |
| 公网出站（GB） | 10.1149 | 10 TB/月 | 约 9.99 TB |
| 启动卷和块卷（GB） | 150（50 + 100） | 200 | 50 |
| 启动卷和块卷备份 | 0 | 5 | 免费额度 5；有效配额 0 |
| AMD E2.1.Micro 实例 | 0 | 2 | 2；仍受启动卷空间与实际容量限制 |

本月已返回费用 SGD 0.032775661604。按资源分组后，两笔卷容量和性能费用来自当前清单以外的两个历史卷；在查询窗口内，当前两卷、A1 和公网出站均无费用。未发现原生容器实例、对象存储桶或 OCI Load Balancer。

当前 `ADUN003` 已运行在 `VM.Standard.A1.Flex` 的 2 OCPU / 12 GB。租户策略 `cp` 的有效上限也是 2 OCPU / 12 GB。Limits API 同时返回已使用 1 OCPU / 6 GB，和 Compute List/Get 的实例实际规格不同。不可把 Limits API 的 1 OCPU / 6 GB 可用计数当作可立即分配的余量。通用备份配额挡住了创建备份，虽然免费备份计数还有 5。

## 验证口径与可复用做法

- 使用 OCI 的 USAGE 和 COST 两份逐日报表交叉核对。查询起于 `2026-12-01T00:00:00Z`；API 返回的首个计量日为 `2026-12-12`（UTC），与本期 PAYG 账务开始相符。报告汇总已返回的记录，当天分桶可能未完整，不代表最终账单或升级前的完整计量。
- SKU `B93297`、`B93298` 分别是 A1 CPU 和内存，SKU `B93455` 是 `Outbound Data Transfer Zone 2`。报表把后者单位显示成 `GB Months`；按 Oracle 网络定价的出站 GB/月解释，不能乘以天数，也不能当作网卡流量或全月预测。
- [Oracle Cloud Price List](../../../../local/markdown-network-endpoints.md#net_url_0525) 明确写付费租户 A1 免费标准为每月 3,000 OCPU 小时和 18,000 GB 小时；[Always Free Resources](../../../../local/markdown-network-endpoints.md#net_url_0524) 的 A1 段正文写 1,500/9,000。当前核算使用明确面向 PAYG 的价格页口径；若按较低口径，当期已记录用量仍在免费线内。[Oracle Networking Pricing](../../../../local/markdown-network-endpoints.md#net_url_0584) 列出日本始发公网出站每月前 10 TB 免费。Always Free 文档列出 200 GB 共用卷空间、5 份共用备份和 2 台 E2.1.Micro。
- 本地忽略目录证据：`.runtime/deploy/oci-free-audit-1225-raw.json` 与 `.runtime/deploy/oci-free-audit-1225-detail.json`。实际实例规格用 Compute 的 List/Get 复核；COST 和 USAGE 中三个量值相符，按卷分组费用等于总费用。无生产改动，不运行项目测试。后续如要扩容或建备份，先核对租户策略和计费口径，因为还有月度免费小时或免费备份计数不等于现在可以增加资源。

> `NET_` 网络端点与来源见[本地记录](../../../../local/markdown-network-endpoints.md)。
