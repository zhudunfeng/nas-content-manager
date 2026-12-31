# 开放 Oracle 两个服务入站端口

用户明确要求使用 OCI 开放 NET_PORT_0007 和 NET_PORT_0004。沿用目标实例实际关联的 NSG，新增缺失的 TCPNET_PORT_0007、TCPNET_PORT_0004 有状态入站，来源 CIDR NET_IP_0003，源端口不限。保留其他云规则，避免重复。

## 验收

- [x] 实际实例 VNIC 与本地授权连接记录一致，指定 NSG 仅包含目标 VNIC。
- [x] 两条 TCP 规则已补齐并独立回读，既有规则保留。
- [x] 已从公网检查 TCP/HTTP，并尝试核对当前监听；SSH握手被关闭，当前Docker映射未能重新读取，保留此前回环绑定证据及本次HTTP未通过边界。
- [x] 保存脱敏证据及后续事项，不提交或归档。

## 边界与来源

本次授权是 OCI 入站配置，产品代码与其他管理端口不在范围内。此前部署证据显示 MoviePilotNET_PORT_0007、JackettNET_PORT_0004 仅绑定宿主回环；此次以实际探测为准，不能把云规则完成说成容器已改为公网监听。真实 SSH 连接值仅读取 `.trellis/local/instabox-connection.md`。

## 追加 Docker 配置授权

用户随后要求修改 Docker 对应配置，使NET_PORT_0007与NET_PORT_0004实际可以公网访问。允许调整这两个服务的宿主发布入口，并重建必要的专用入口容器；保留现有数据、凭据、固定助手管理身份及其他服务。先恢复SSH管理连接并核对实际映射，再选择不破坏固定模板验证的部署方案。

- [x] 实际Docker配置变更持久化，两个指定端口可以公网HTTP访问。
- [x] 既有服务身份、镜像、数据挂载和助手兼容性保留，记录回退步骤与真实验证结果。

实际交付：在宿主 `deploy/compose.admin.yaml` 增加专用 `nas-admin-ingress` 服务，并追加到 `.env` 的 COMPOSE_FILE。使用 host 网络，仅绑定实际VNIC私网地址的NET_PORT_0007与NET_PORT_0004，透明转发到同端口宿主回环。原九容器保持身份/镜像/端口不变，保留固定助手契约。宿主INPUT新增仅匹配enp0s6与两个TCP端口的有标签规则，并持久化到既有netfilter-persistent配置。公网MoviePilot200、Jackett登录页200、主应用健康200，见 `docker-public-check.json`。

复用父任务临时工具 `.runtime/deploy/oracle-20261212/oci_network.py` 和本机 OCI 环境；参考 `.trellis/spec/backend/runtime-contract.md` 的 OCI public ingress 场景、父任务 `verification.json`。

> `NET_` 网络端点与来源见[本地记录](../../../../local/markdown-network-endpoints.md)。
