# 修复本机 Windows UAV 与 Clash Fake-IP 冲突

## 目标与授权

用户在确认搜索失败来自 Fake-IP 与执行端公网校验冲突后，明确要求“修复此问题”。本任务修复当前机器现有配置并进行真实搜索验证，不更换应用或削弱网络安全边界。

## 已知事实

- 程序目录：`E:/test/qiku-0.1.0-windows-amd64-development`；UAV 3.8.4 本地依赖已就绪。
- 当前 `NET_HOST_0042` 和 `NET_HOST_0043` 被 Windows DNS 解析到 `NET_IP_0005`、`NET_IP_0006`。
- 当前运行 Clash Verge 与 Mihomo，TUN 已启用，DNS 为 fake-ip 模式。
- `internal/collectionworker/proxy.go` 明确拒绝保留网段，不能删除或放宽此校验。
- Clash 用户配置目录：`C:/Users/Administrator/AppData/Roaming/io.github.clash-verge-rev.clash-verge-rev`。

## 要求与范围

1. 查清 Clash DNS 持久配置与运行配置的生成/重载关系。
2. 优先只为受影响站点及其必要镜像补充 Fake-IP 过滤；保留 TUN、代理选择、订阅、规则、凭据及其他用户配置。
3. 在原配置目录建立本任务专属备份，不将包含节点/凭据的配置复制到仓库或输出。
4. 先验证候选配置，再按官方/本地受支持接口重载，避免终止用户代理进程。
5. 对修改进行精确回读、真实 DNS 和执行端搜索验证。发生失败先判明层次，不能因站点限制而关闭安全校验或伪报成功。
6. 不修改生产源码、主程序、`.env`、账号/业务数据库或原运行时修复材料。
7. 临时工具留在 `.runtime/verify/windows-uav-fake-ip-repair/`，函数注释/日志使用中文，入参与返回值注明类型。配置新增项注明中文解释。

## 验收

- [x] 持久规则只增加目标过滤项，其他原配置保持语义一致，备份可回滚。
- [x] 运行中的 DNS 配置已生效，两个搜索域名返回公网 IP。
- [x] 通过实际原执行端调用验证两站搜索（成功结果或可识别空结果）；任何剩余网络/站点失败如实记录。
- [x] 原 UAV 本地就绪状态保持正常，用户代理 TUN 及原有配置保留。
- [x] 独立复核完成，研究与验证证据已脱敏落盘。

## 排除项

不改公网IP判定、不增加任意代理URL入口、不删除下载/并发/响应限额、不承诺站点认证或反爬限制可用、不执行媒体下载。

## 工作流

本任务使用独立目录，完成后恢复原 `.current-task` 指向的 `11-26-windows-dotenv`，不实施该任务。

## 实际验证与边界

- 持久全局增强脚本只为 `+.jable.tv`、`+.huangguoai.com`、`+.fs1.app` 追加去重过滤，Mihomo 候选检查通过，管道热重载返回 204。
- 原执行端修复前两站搜索均 502；修复后 Jable 搜索 200 / 24 条，黄果另一次关键词搜索 200 / 40 条。详见 `live-before.json`、`live-after.json`、`live-focused.json`。
- 黄果 `test` 关键词仍触发现有“整页分集展开超过 100 集”保护。脱敏栈定位至固定上游 `huangguo.py:695`，该行明确抛出 expanded page exceeds the episode safety limit。诊断观察的站点响应均为 200；该特定搜索未标记为已通过，也未放宽现有限额。
- 原四个 Clash/核心/桌面/worker 进程 PID 保持不变，未重启。7 个原程序/配置文件和 6 张关键业务表摘要保持一致。
- 本任务只验证搜索和本地能力，没有下载媒体。JMComic 缺材料属于原有独立问题。
- 现有代码契约已规定公网校验与黄果有限分集展开；本次没有改变项目 API、配置签名或数据模型。按 update-spec 评估，不将本机 Clash 路径与配置修复提升为新的项目代码契约；操作细节保存在本任务研究与信息文件。

> `NET_` 网络端点与来源见[本地记录](../../../../local/markdown-network-endpoints.md)。
