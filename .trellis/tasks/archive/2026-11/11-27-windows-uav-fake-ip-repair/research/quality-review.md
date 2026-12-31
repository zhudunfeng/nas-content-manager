# Windows UAV Fake-IP 修复独立复核

复核日期：2026-11-27（Asia/Shanghai）。

## Findings (fixed)

本次复核未发现需要追加修改生产代码或现场配置的问题。主线程完成的下列修复已通过独立回读确认：

- File：原 Clash 配置根下的 `profiles/Script.js` 与 `clash-verge.yaml`。
- Issue：Clash Fake-IP 将 UAV 搜索域名解析到 `NET_IP_0007` 保留网段，与原执行端逐次连接的公网地址校验冲突，修复前两站原 worker 搜索均为 502。
- Fix：仅追加去重的 `+.jable.tv`、`+.huangguoai.com`、`+.fs1.app` 三项过滤。第三项为已安装固定上游声明的 Jable 镜像；持久脚本保留已有过滤项，拒绝不兼容模式或数组。原目录备份、候选校验和命名管道热重载均保留，重载返回 204。

复核直接在内存比较原私密备份、候选和当前 YAML：候选及当前配置均严格等于“原配置加三项过滤”，其余字段语义完全相同，过滤项数量为 0 → 3。原备份哈希与计划一致，当前文件哈希与应用回执一致；持久脚本与已检查的 `NEW_SCRIPT` 完全一致。

## Findings (not fixed)

- `live-after.json` 中黄果的 `test` 查询仍为 502，不能将该条查询标记为成功。单次固定上游诊断记录了 12 个 HTTP 200 响应，异常栈落在已安装 `huangguo.py:695`；复核该行确认为单页剧集展开上限异常，原桥接 `_MAX_EPISODES_PER_PAGE = 100`。这项现有保护未修改。`live-focused.json` 记录另一关键词经实际原 worker 返回 200、40 条，证明黄果搜索链路能够完成。两种查询结果分别保留。
- `final-verification.json` 中 JMComic 仍缺少自己的私有运行时材料，属于原有独立问题；UAV 能力为可用、版本 3.8.4。
- 本任务验证本地就绪和搜索，没有执行媒体下载，不能据此声称下载已验证。

## Verification

- Lint：项目生产代码检查不适用，本次生产源码 `git diff` 为空。三个临时 Python 工具通过 AST 解析与 `compile`；持久 JavaScript 通过 `node --check`。
- TypeCheck：未运行项目静态类型检查器，本次没有接入项目构建的代码变更。对 `repair_dns.py`、`live_probe.py`、`diagnose_huangguo.py` 共 18 个方法逐一检查，均有中文方法注释，除 `self` 外的入参与所有返回值均有类型注解。
- Tests：限定范围验证通过。Node 隔离语义检查 9 项通过，覆盖实际配置的精确追加、原过滤保留、去重、重复执行幂等性、缺省 DNS/过滤，以及不兼容模式和格式拒绝。没有生成临时单元测试类。
- 真实 DNS：复核只读查询观察到 `NET_HOST_0042`、`NET_HOST_0043`、`NET_HOST_0036` 均返回公网地址，未继续落入 Fake-IP 保留网段。公网地址判定与站点内容可用性分别验证。
- 核心状态：复核只读命名管道 `GET /version`、`GET /configs` 均为 200，版本 `v1.19.15`、TUN 启用，三项过滤均存在。原配置 TUN 对象与当前对象完全相同。
- 原 worker 搜索：修复前两站均 502；修复后 Jable 200 / 24 条；黄果另一关键词 200 / 40 条。黄果默认 `test` 查询的限制按前述单独记录。成功结果依据 `live-after.json`、`live-focused.json`，原始诊断依据 `huangguo-diagnostic.json`。
- 保全证据：已核对 `final-verification.json`，7 个原程序/配置文件、6 张关键业务表摘要保持一致，桌面和采集状态均为 `ready`，UAV 3.8.4 可用。`info.md` 记录主线程现场观测的原四个进程 PID 保持不变：Clash Verge 58932、Mihomo 27984、桌面 59668、worker 37416。

## 资料一致性与秘密边界

已核对 `prd.md`、`info.md`、`research/clash-dns.md`、计划/应用回执与现场结果的一致性。研究文档描述的是配置合成与应用前预检，其现场结果由 `info.md` 和最终验证证据补齐，没有把预检当成站点成功。

复核扫描了本任务及临时目录顶层的 16 个生成文件；只在内存读取原配置的秘密字段和订阅地址进行匹配，未发现原秘密值被复制。原始 YAML 备份及候选位于原 Clash 配置目录，项目生成输出中没有这些私密配置副本。诊断仅输出类型、文件名/行号、域名、HTTP 状态和数量，不输出凭据、订阅、节点、搜索标题、媒体链接或异常原文。

没有修改生产源码、主程序、环境文件、数据库、安全规则、资源预算或原 UAV 运行时修复材料。当前项目 API、配置签名与数据模型契约未变化；本机操作结论保存在任务资料中，无需将用户机器路径提升为项目通用规范。


> `NET_` 网络端点与来源见[本地记录](../../../../../local/markdown-network-endpoints.md)。
