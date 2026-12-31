# OCI 与 Docker 两个管理端口配置结果

## 实际交付

2026-12-12 已按用户明确授权，向目标实例关联的 `ig-quick-action-NSG` 新增 TCPNET_PORT_0007（MoviePilot）与 TCPNET_PORT_0004（Jackett）两条公网入站规则：来源类型 CIDR_BLOCK，来源NET_IP_0003，源端口不限，目的端口分别NET_PORT_0007、NET_PORT_0004，均有状态。修改前确认实例公网VNIC与本地授权连接记录一致，NSG仅绑定这个VNIC。原八条规则完整保留，新增两条后共十条。

发现原有一条NET_PORT_0007规则仍以NSG自身作为来源，且限制源端口NET_PORT_0007；该规则不能代替公网入站，已补齐正确规则并保留既有条目。

用户随后授权修改Docker对应配置。已恢复SSH并实际核对MoviePilotNET_PORT_0007、JackettNET_PORT_0004均为回环发布。两者由固定助手模板管理，直接改容器映射会使模板验证失败，因此新增专用Compose服务 `nas-admin-ingress`，host网络仅绑定实际VNIC地址的两个端口并转发到同端口回环。复用已验证本地ARM64执行端镜像ID，使用UID1000、只读文件系统、无Linux capabilities、无新权限、128MiB/32进程/0.25CPU限制；唯一只读挂载为转发脚本，不挂载Docker socket或业务凭据。普通HTTP、重定向和WebSocket以原始TCP流透传。

配置已持久化在宿主 `deploy/compose.admin.yaml`、`deploy/admin-ingress.py`，并追加到 `.env` 的COMPOSE_FILE；本任务 `deploy/` 保留同份不含机器地址和凭据的审阅副本。原九容器ID、镜像和端口保留，新增入口为第十个容器，健康检查通过。宿主INPUT新增且仅新增一条匹配enp0s6、TCPNET_PORT_0007/NET_PORT_0004、有 `nas-admin-ingress` 标签的ACCEPT规则，保存到 `/etc/iptables/rules.v4`；原INPUT规则及Docker NAT/FORWARD未改动。

## 验证证据

- `oci-network-before.json`：实例关联、原规则以及两个缺失公网入口。
- `oci-network-after.json`：新增两个规则ID、既有ID保留和变更后规则。
- `oci-network-final.json`：独立无变更回读，十条规则，两项指定TCP入站均覆盖。
- `public-check.json`、`host-check.json`：云规则阶段的历史失败检查。后续确认本机Mihomo TUN干扰SSH及探测路径；不能把被代理捕获的TCP握手解释成目标主机握手。仅为验证socket指定当前物理网卡后SSH恢复，不修改全局路由或代理设置。
- `docker-after.json`：原九容器ID/镜像/端口不变，新增入口健康、UID1000和固定镜像、只读挂载、助手ready及六产品running，含主机防火墙单条规则与持久配置校验结果。
- `docker-public-check.json`：通过物理出口真实公网验证，MoviePilotNET_PORT_0007 HTTP200且页面标识匹配；JackettNET_PORT_0004保持测试Cookie并跟随同入口重定向后进入 `/UI/Login`，HTTP200且Jackett标识匹配；主应用NET_PORT_0002健康HTTP200。
- 远端原始材料 `.runtime/deploy/oracle-admin-20261212/host-before.json` 保存九容器身份和挂载基线；同目录 `docker-after.json`、`firewall-before.json`、`firewall-after.json` 保存实施事实。临时工具在本机同路径目录。

没有修改主应用、助手或采集产品代码及依赖；新增转发脚本经过语法检查、真实Compose规范解析、实际容器健康和公网页面验收。未创建单元测试类，未把产品单元测试空跑作为验收。

## 可复用决策与约束

- 显式授权开放的管理端口可以补齐对应OCI规则，但仍须把云规则、服务监听和HTTP结果分别记录。
- 复用父任务的实际VNIC/NSG核对和规则幂等工具，只覆盖本次两个端口，使用独立任务和临时证据目录避免覆盖原部署记录。来源：`.runtime/deploy/oracle-admin-20261212/network.py`、`.runtime/deploy/oracle-20261212/oci_network.py`。
- 长期规则已由 `.trellis/spec/backend/runtime-contract.md` 的OCI场景覆盖；补充显式管理端口授权与端口绑定验收边界。
- 显式管理公网授权不要求破坏固定模板：独立host网络入口可在实际网卡地址绑定与回环相同的端口，只转发至固定回环后端；此路径走宿主INPUT，需有限规则，不能套用普通Docker DNAT/FORWARD结论。已补充同一runtime契约。来源：本任务 `deploy/`、`docker-after.json`。

## 未完成与下一步

用户要求的OCI云端放行和随后Docker公网入口均完成。MoviePilot与Jackett登录页面可公网访问；账号、产品站点和真实业务载荷仍由用户按需配置。本次不创建账号、不读取输出管理Key或页面Cookie，不改变产品认证配置。

## 维护与回退

在宿主 `/opt/nas-content-manager` 可运行 `sudo docker compose ps nas-admin-ingress`、`sudo docker compose logs --tail=100 nas-admin-ingress`、`sudo docker compose up -d --no-deps --no-build --pull never nas-admin-ingress`。完整栈生命周期现在包含该入口；原固定六产品仍由助手管理。

回退只需先 `sudo docker compose stop nas-admin-ingress`，再 `sudo docker compose rm -f nas-admin-ingress` 移除本次无数据入口容器，随后从 `.env` 的COMPOSE_FILE删除 `deploy/compose.admin.yaml` 及两个NAS_ADMIN参数。只删除带 `nas-admin-ingress` 注释的那条INPUT规则，并从 `/etc/iptables/rules.v4` 删除对应行，不恢复整个规则集或重建Docker链。部署前 `.env` 与IPv4配置备份分别为 `.runtime/deploy/oracle-admin-20261212/env.before`、`iptables.rules.v4.before`；若之后存在用户修改，按差异处理，不能盲目覆盖。两个部署文件可保留供恢复，不删除业务数据或卷。OCI入站规则与服务生命周期独立，回退入口不自动删除云规则。

本任务完成，未提交Git或归档。真实连接值仅读取 `.trellis/local/instabox-connection.md`，证据中统一以 `ssh instabox` 指代。

> `NET_` 网络端点与来源见[本地记录](../../../../local/markdown-network-endpoints.md)。
