# OCI 免费配额只读检查结果

检查时间：2026-12-13 00:58（Asia/Shanghai，云 API 证据 UTC 为前一日）。只读检查，未修改实例、卷、网络、订阅或配额策略。

## 实际情况与结论

当前尚未充分使用免费额度。仅订阅大阪 ap-osaka-1，也是主区域；遍历所有区间，包括根区间共 1 个。当前只有实例 ADUN003，RUNNING，VM.Standard.A1.Flex，1 OCPU / 6GB。OCI 原生容器实例 0 个，没有其他裸金属/虚拟机参与当前 A1 分配；宿主 Docker 容器不独立消耗云端实例配额。

| 项目 | 当前分配 | 当前策略有效上限 | 按策略还可分配 |
| --- | ---: | ---: | ---: |
| A1 OCPU | 1 | 2 | 1 |
| A1 内存 GB | 6 | 12 | 6 |
| 启动卷 + 块卷 GB | 150（50 + 100） | 200 | 50 |
| AMD E2.1.Micro 台数 | 0 | 2 | 2（还需启动卷与实际区域容量） |

租户已有配额策略 cp（描述“锁定配额”），将 A1 AD/区域 CPU 限制为 2、内存限制为 12；通用 compute-core/compute-memory 先清零再放行指定型号。通用块存储先清零，再允许 total-storage-gb=200。不能把服务原始 value=250 核或更大的区域服务 limit 当作免费额度，也不能把 cp 的人为限制视作 Oracle 免费标准。

账务 OSP API 确认 plan_type=PAYG、upgrade_state=UPGRADED，Organizations API payment_model 同为 PAYG。Oracle 官方价格页明确 paid tenancy 首 3,000 OCPU 小时和 18,000GB 小时/月免费，31 天连续运行约等效 4 OCPU / 24GB（实际 2,976 / 17,856）。故本账户按该价格页可理解为 A1 典型长期免费计算预算仅用了 25%，当前 cp 有效限制用了 50%。扩大到 4/24 还需调整 cp；本次未授权扩大，不作更改。月度总池包括历史 A1 用量，不能仅用当前快照承诺全月不收费。

Oracle Always Free 主文档目前写 1,500/9,000（2/12），Arm 页面仍写 all tenancies 3,000/18,000。此分歧、适用范围与未找到生效/过渡日期的边界见 research/free-tier-rules.md。本账户已确认 PAYG，因此使用明确面向 paid tenancy 的价格页说明，原文短摘录保存 paid-a1-source.json。

200GB 启动卷/块卷额度已用 150GB，即75%，剩余50GB。该50GB可扩现有卷或给一台小实例作50GB启动卷；不能同时消费两次。若新增两台各50GB启动卷的micro，总量将达到250GB，超出200GB。免费备份计数 API 为0/5，但通用 backup-count 受当前配额策略限制 effective_quota=0，不能声称现在一定可以创建5份备份；要创建时还需单独核查和授权调整策略。

## 已返回计费记录

本月查询范围 UTC 2026-12-01 至 2026-12-13（为覆盖当天的 DAILY 边界；报告可能延迟），A1 CPU 已记录约12.2831 OCPU小时、内存73.6992 GB小时，二者 computed_amount=0。现有启动卷与数据卷均记为 B91445 Block Volume - Free，费用0。

租户并非本月绝对零费用：已返回 B91961 容量0.019665394331 SGD，B91962 性能0.013110267273 SGD，合计0.032775661604 SGD。按资源拆分确认所有正费用均来自两个不在当前清单的历史 volume OCID；分别 GET 均404 NotAuthorizedOrNotFound。结合现清单可判断不是当前两卷的报表费用，但404本身无法区分删除与无权限，因此不写“已经确认删除”。这些历史费用不会因当前资源合规自动消失，也不是最终结算发票。未创建监控或费用告警。

## 可复用决策与约束

- 资源快照、服务限制、租户自定义策略、计费免费标准和实际累计费用必须分开；不要以 service-limit available 直接推断免费。
- 查询卷 SDK 本版本 list_boot_volumes/list_volumes 使用关键字 compartment_id/availability_domain，不能传位置参数。
- Usage API group_by 最多4项；HOURLY范围最多36小时。全月使用DAILY，以UTC午夜边界覆盖当天；聚合汇总时间字段可为空，定位历史收费资源必须按resourceId与日期拆分。
- 某些服务维度 filter 与返回 display service 名称不匹配时会得到空集。本次由无过滤查询后本地筛选与总额交叉校验，不能将一次空集宣称免费。
- 来源：inventory.json、cost-usage.json、supplement.json、historical-cost-check.json、paid-a1-source.json、research/free-tier-rules.md。工具位于被忽略的 .runtime/deploy/oci-free-quota-20261213/，全部只读，不读取或打印凭据，不使用 SSH。
- 本次是只读外部运维审计，没有产品代码/接口/部署变更；按 trellis-update-spec 审查，不将会变化的Oracle价格数字或本账户现状写成产品长期契约。以本任务可复查证据为准。

## 验证与下一步

完整库存六组查询成功，费用/用量查询成功，按资源费用拆分与汇总一致；历史卷404已如实记录。审阅工具调用仅有list/get与usage查询，无云资源写操作。产品代码未修改，不运行无关Go测试，也未生成单元测试类。

若用户后续要求提升性能，可先在当前cp内将现实例改为2 OCPU/12GB；若目标是按已确认的PAYG价格页充分利用4/24，需先调整cp并重新确认当月用量和预估费用。扩容可能涉及停机，实际修改须在新请求中具体执行。当前检查完成，任务保持未归档、未提交。
