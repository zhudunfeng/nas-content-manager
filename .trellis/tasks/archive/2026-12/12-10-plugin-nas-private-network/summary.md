# UAV / JMComic NAS 私网授权交付总结

## 实际交付

2026-12-10 在当前工作区完成来源表单、应用接口、共享协议、worker网络代理与UAV Python桥接修改。UAV/JMComic来源可勾选“允许此插件访问 NAS 私网”；默认关闭、各来源独立，类型切换清空旧授权。搜索后台注入当前授权，预览绑定来源修订，已接受任务和明确重试冻结原授权。来源权限修改后需重新搜索或预览。没有数据库迁移、依赖升级、Git提交、任务归档或本次目标部署。

实现来源：`web/src/components/CollectionSourceDialog.vue`、`internal/app/collection_{api,jmcomic,uav,preview}.go`、`internal/collectioncontract/{models,uav}.go`、`internal/collectionworker/{proxy,service,tools,jmcomic,uav,uav_diagnostics,uav_relay}.go` 和 `uav_bridge.py`。使用说明：`docs/{uav,jmcomic,collection,api}.md`。

## 可复用决策与原因

- 复用现有 `allowPrivate`，采用 `omitempty` 维持旧请求JSON字节/SHA；客户端公开搜索、预览、提交DTO不接受此权限，必须由保存来源注入。
- 两个固定认证代理持有不可变策略，内部上下文选择，避免并发权限串用。每次实际连接核验全部DNS答案，再固定IP连接；公网端口仍为NET_PORT_0006/NET_PORT_0010，授权私网可用合法自定义端口。普通web不继承插件权限。
- 私网权限允许RFC1918、ULA和环回；链路本地、保留及元数据地址仍拒绝。`NET_IP_0002`属于ULA但必须显式拦截。
- Huangguo自身存在公网DNS预检查。授权时只协调前置语法检查，实际网络批准仍由Go代理负责；关闭时恢复原函数。会话精确主机、固定入口和CDN资源范围不扩大。

长期契约：`.trellis/spec/backend/plugin-private-network-contract.md`（七节可执行契约）；关联 `collection-contract.md`、`jmcomic-contract.md`、`uav-contract.md`、`uav-access-contract.md` 及前后端索引均已同步。

## 踩坑与约束

- Python和Go压缩器输出长度不同。初次Python约23902可运行，但Go实际24234触发24000保护，UAV能力无法启动。精简中文说明并保留方法/配置及关键注释后，最终Python22222、Go22474，真实Windows子进程回归通过；不能只依据编译或Python估算认定可运行。
- 私网IPv6 CDN origin需要方括号；空userinfo须用 `is not None` 拒绝。均已有真实锁定解析器样例覆盖。
- 现有UAV浏览器脚本仍定位已移除的 `.video-stage video`，首轮停在播放器断言。改为当前 `.video-player video`，继续断言实际readyState、时长与视频宽度；全新隔离实例完整85项通过，没有放宽解码要求。
- worker容器的环回不等于NAS宿主。授权不建立路由、DNS或证书信任；固定站点入口、镜像及会话范围仍由原契约约束。
- 显式关闭来源权限不改写已接受任务的原始权限。若需要全局立即撤销历史操作，须另设计撤销/对账协议，本次不隐式改变旧任务。

## 验证证据

- `verification.json`：本次命令、构建摘要、接口/浏览器/core/collection结果和边界。
- `worker-network-verification.json`、`worker-network-test.log`：真实HTTP、TLS CONNECT、媒体中继、全部DNS答案、端口/IP/权限隔离7组测试重复3轮及最终复验；临时测试删除。
- `research/app-review.md`：4项临时测试，8个历史序列化样例、true恢复、规范化与4个公开入口注入拒绝；临时测试删除。
- `research/bridge.md`：真实固定上游解析器、两HTTP栈、私网IPv4/IPv6清单、关闭恢复、会话/分页/诊断及官方yt-dlp/FFmpeg本机HLS/AES验证。
- 本地真实应用协议：JMComic102项，UAV137项，UAV完整会话/适配101项；Edge浏览器38/85项；core44项、collection27项。重叠验证不累加为独立功能数量。Go vet/test、Vue严格类型/构建、Windows/Linux amd64应用和worker构建通过。

测试使用隔离自有实例、虚构凭据和受控站点响应。没有生产下载、账号改动、任务自动重试或目标流量。本机禁用cgo，race未执行。Linux构建是交叉编译，未冒充Docker或NAS验收。

## 未完成事项与下一步

本地实现和质量门已完成，保留未提交、未归档的review状态供检查。目标部署、Docker DNS/路由、真实NAS服务连通与真实站点搜索/下载尚未执行；如后续部署，应同步更新主应用前端与worker，再按来源开启授权并使用新预览验证。维护连接只使用 `ssh instabox` 和忽略文件 `.trellis/local/instabox-connection.md`，本任务材料不保存真实连接值。

> `NET_` 网络端点与来源见[本地记录](../../../../local/markdown-network-endpoints.md)。
