# Research: OCI Ubuntu iSCSI 数据卷连接与 UUID 持久挂载

- Query: 为 ADUN003 现有 100 GiB iSCSI 数据卷核实精确节点自动登录、Ubuntu 20.04 服务启用、systemd 网络挂载依赖、缺盘启动行为及无重启验证边界。
- Scope: mixed；本地只读审阅、官方文档只读 HTTP 访问；本研究没有执行远端命令。
- Date: 2026-12-14（本地时区 Asia/Shanghai）

## Findings

### 本地文件与相关规范

| 文件 | 用途与定位 |
| --- | --- |
| `.trellis/workflow.md` | 要求研究落盘、保持任务证据和连接资料隐私。 |
| `.trellis/tasks/archive/2026-12/12-19-adun003-data-volume/prd.md:16` | 将实例、OCI 附加信息与 107374182400 字节设备绑定；限定精确数据盘。 |
| `.trellis/tasks/archive/2026-12/12-19-adun003-data-volume/prd.md:18` | 分阶段连接和检查，保留已有文件系统；新盘初始化采用 GPT 单分区和 ext4。 |
| `.trellis/tasks/archive/2026-12/12-19-adun003-data-volume/prd.md:20` | UUID 持久挂载、中文参数说明、配置备份。 |
| `.trellis/tasks/archive/2026-12/12-19-adun003-data-volume/prd.md:23` | 不重启实例，记录自动启动验证边界。 |
| `.runtime/ops/adun003_disk_inspect.py:28` | 先核对元数据身份，再读取磁盘、挂载、iSCSI 与服务状态；本研究只审阅文件，没有运行它。 |
| `.trellis/spec/guides/private-connection-records-guide.md:7` | 真实 SSH 连接值只留在被忽略的本地记录。 |
| `.trellis/spec/guides/private-connection-records-guide.md:15` | 历史检查不能改写为本次远端验收事实。 |

`.trellis/.current-task` 当前指向另一项任务。本研究遵循委派指定目录，不更改任务指针、代码、spec 或其他任务文件；没有执行 Git 操作。连接说明统一使用 `ssh instabox` 与 `.trellis/local/instabox-connection.md`，没有读取或复制私有连接值。

### 1. OCI 连接与已有数据保护

OCI 官方流程要求先附加数据卷，再从该附加记录取得 IQN、iSCSI portal 及可选 CHAP 信息，使用 `iscsiadm` 注册节点、配置自动登录并登录；成功连接以后才检查是否需要格式化和挂载。官方并没有要求对已连接卷无条件格式化。[O1]

执行时将实例身份、精确卷附加记录、IQN、portal 与对应 sysfs/by-path 设备链关联；以实际字节数核对 100 GiB，不能单凭盘符或显示容量选择设备。配置更新与登录均约束目标 IQN 和 portal，不采用全局 discovery/login 来代替目标选择。`node.startup=automatic` 写入已有节点数据库；只修改 `/etc/iscsi/iscsid.conf` 的默认值，不能替代对已存在节点的核对。[O1][U1][U3]

已有分区、文件系统、LVM/RAID/加密等签名或占用时保留其结构，先识别再决定挂载。`lsblk`、`blkid -p`、`wipefs -n`、分区表和 holders/挂载检查相互补充；`wipefs -n` 才是只读探测，禁止将删除签名命令当成检查。即使没有识别到签名且首尾采样全零，能够证明的仍是“这些探测未发现已知结构，所读首尾区间为零”，不能证明未采样的盘中部绝对为空。初始化决定还应结合用户对该现有卷用途的授权、OCI 卷来源与当前设备映射证据；保留采样起点、长度、读失败情况和检查结果。以上是本任务的数据保护判断边界，不能写成官方保证或全盘清空证明。

### 2. Ubuntu 20.04 自动登录与服务

Ubuntu 官方指南明确以 20.04 LTS 为网络配置背景，给出自动节点和连接设置，并要求启用 `open-iscsi`、`iscsid`。[U1] 本任务至少逐目标持久化并回读 `node.startup=automatic`；指南还设置 `node.conn[0].startup=automatic`，若实际节点提供该项，宜同样对精确节点核实。指南的批量更新示例必须收窄到本任务 IQN 和 portal，不应改变其他节点。

从 Ubuntu Focal 官方 `open-iscsi` 源包 `2.0.874-7.1ubuntu6.5` 读到以下行为：[U3]

- `debian/open-iscsi.service:23` 通过 `iscsiadm -m node --loginall=automatic` 登录持久节点，后续执行存储激活脚本；并不是由 fstab 创建 iSCSI 会话。
- `debian/open-iscsi.service:4` 至 `:6` 规定网络在线及 iscsid 顺序，并位于 `remote-fs-pre.target` 之前；`:30` 将它安装到 `sysinit.target` 的 Wants。
- `debian/iscsid.service:4` 至 `:6` 同样配置网络与远端文件系统前置顺序；`:19` 提供开机启用入口。
- `debian/open-iscsi.service:22` 说明 `iscsiadm` 可通过 socket 激活 iscsid；`debian/iscsid.socket:6` 定义其监听；`debian/rules:75` 至 `:78` 默认启用 socket 而不默认启用 iscsid.service。因此 iscsid.service 原来显示 disabled，单独看并不足以认定自动登录一定失效。
- 对本任务显式启用 `open-iscsi.service` 与 `iscsid.service` 符合 Ubuntu 指南。必须以实例实际安装版本、`systemctl cat`、drop-in 和 enabled/active 状态为准；本源包用于解释机制，不证明实例当前文件与之完全一致。
- `debian/open-iscsi.service:25` 至 `:27` 停止服务会执行卸载、同步和退出会话。不要用 restart/stop 该服务来“验证开机”，以免中断已经挂载的数据卷；`enable` 和 `daemon-reload` 不等于此类会话重启。

### 3. fstab 参数和缺盘启动行为

对新建 ext4 的示意条目如下；实际操作应使用已核实的唯一文件系统 UUID。已有文件系统采用实际类型和检查策略，不照抄 ext4 类型。每条配置旁保留中文解释。[U2]

```fstab
# UUID 为目标文件系统唯一标识；/mnt/data 为数据挂载点；ext4 为本例文件系统类型。
# defaults 使用默认挂载策略；_netdev 按网络盘建立启动顺序；nofail 允许缺盘时继续启动。
# x-systemd.requires 拉起并等待 iSCSI 登录服务；device-timeout 只限制设备出现的等待时间。
# 0 禁用 dump；2 为本例非根 ext4 的文件系统检查顺序。
UUID=<已核实的文件系统UUID> /mnt/data ext4 defaults,_netdev,nofail,x-systemd.requires=open-iscsi.service,x-systemd.device-timeout=30s 0 2
```

| 参数 | Focal systemd 的实际含义 |
| --- | --- |
| `defaults` | 沿用默认挂载策略；此条目会参与开机挂载。 |
| `_netdev` | 将 ext4 等网络块设备上的文件系统强制识别为网络挂载，放入远端文件系统顺序，拉入并等待 `network-online.target`，排在 `network.target` 之后。 |
| `nofail` | 使 `remote-fs.target` 对挂载使用 Wants 而非 Requires，且取消挂载在该 target 之前的顺序；挂载失败本身不会阻止启动继续。 |
| `x-systemd.requires=open-iscsi.service` | 在生成的挂载单元上同时建立 Requires 和 After，确保开始挂载前先处理 iSCSI 登录服务；它不会取代设备本身的依赖。 |
| `x-systemd.device-timeout=30s` | 等待 fstab 所指设备出现的时间限制。这个参数只在 fstab 中生效；不能把它直接放入独立 `.mount` 的 Options 后宣称有效。 |

上述依赖由 Focal 的 `systemd.mount(5)` 明确规定；该文档也说明 fstab 在开机或管理器重新加载时生成原生挂载单元。[U2]

缺盘时，该挂载可能因服务失败、设备未出现或挂载失败而失败，`nofail` 允许系统继续启动。**30 秒不是整台实例的启动总等待上限，也不是 iSCSI 登录或 mount 命令的超时。** 网络就绪、iSCSI 登录重试、服务自身超时和其他依赖有各自行为；源包服务还配置了远端文件系统前置顺序。任何另行强制依赖 `/mnt/data` 的业务单元也可能等待或失败。因此可证明的目标是“该 fstab 条目使用可选网络挂载语义”，不能无重启承诺所有启动路径都无等待。[U2][U3]

`nofail` 也意味着目录存在不代表数据卷已挂载。后续业务使用该路径前必须检查真实挂载源，防止缺盘时将数据写进根文件系统中的空目录；本任务不迁移或重建业务服务。

### 4. 不重启情况下的验证与证据边界

实施线程可收集以下证据；本研究没有执行这些检查，也未将其标记为已通过：

1. 对目标节点回读启动参数，并将 `iscsiadm -m session -P 3`、sysfs 设备路径、设备字节数和文件系统 UUID 串联。持久化节点不能只用本次活动会话代替。[O1][U3]
2. 记录实际 `open-iscsi`/systemd 包版本，读取 `systemctl cat` 与 `is-enabled`/`is-active`；`enabled` 证明开机入口存在，`active` 证明当前状态，二者均不证明下次重启能够连接。[U1][U3]
3. 配置备份后检查 fstab 语法与 UUID 唯一性，执行 `systemctl daemon-reload`；检查 `/run/systemd/generator/` 中 `mnt-data.mount`、目标 Wants 链接和设备超时 drop-in。通过 `systemctl show` 确认实际 Requires/After/Wants/Before，核实网络依赖、iSCSI 服务依赖以及 nofail 取消的 target 前置顺序；可用 `systemd-analyze verify` 检查生成单元，保留真实诊断。[U2]
4. 在目标尚未交给业务使用时，通过生成的 `mnt-data.mount` 启动并读取结果，能验证当前环境的 systemd 挂载路径。已经手工挂载时重复 start 可能直接成功，不能冒充完整启动事务。`mount -a` 或 `mount /mnt/data` 成功仅证明当前挂载，不能独自验证 `x-systemd.*` 的开机顺序。[U2]
5. `findmnt`/`lsblk`/`df` 核对实际来源、类型、容量和挂载选项；操作账号创建唯一探针、读回并仅删除本轮创建的文件。记录现有根挂载和服务状态，避免把文件系统预留空间导致的可用容量差异误判为卷不是 100 GiB。

无重启无法实际覆盖：从无 iSCSI 会话启动时的网络就绪、启动阶段登录重试、设备发现与 fsck 顺序、目标丢失时的整机启动耗时和后续自动恢复。已有会话与挂载成功、静态依赖图正确属于当前验证；整机重启和真实缺盘开机均应保留为未执行，不主动断开数据卷制造测试。

### 官方依据（4 项）

检索说明：先调用了 `web.run`，查询 OCI iSCSI、Ubuntu Focal systemd.mount 和 iscsiadm；工具返回空白、没有可用正文或引用 ID。随后使用官方站点只读 HTTPS 获取并核对以下来源，访问均为 HTTP 200。没有以搜索摘要代替正文，也没有进行远端主机操作。

| 编号 | 官方来源、版本与用途 |
| --- | --- |
| [O1] | Oracle Cloud Infrastructure，Connecting to iSCSI-Attached Block Volumes；2026-12-14 访问。提供精确附加信息、注册、自动登录与登录后按需格式化的流程。地址：`https://docs.oracle.com/en-us/iaas/Content/Block/Tasks/connectingtoavolume_topic-Connecting_to_iSCSIAttached_Volumes.htm` |
| [U1] | Canonical Ubuntu Server，iSCSI initiator (or client)；页面明确采用 Ubuntu 20.04 LTS 背景，页面最后更新 2026-12-14，2026-12-14 访问。提供自动节点/连接配置及启用两个服务的说明。地址：`https://documentation.ubuntu.com/server/how-to/storage/iscsi-initiator-or-client/` |
| [U2] | Ubuntu Focal 官方手册，systemd.mount(5)；适用于 Focal systemd 245 系列，2026-12-14 访问。提供 `_netdev`、`nofail`、`x-systemd.requires` 和设备等待参数语义。地址：`https://manpages.ubuntu.com/manpages/focal/en/man5/systemd.mount.5.html` |
| [U3] | Ubuntu Launchpad 官方 Focal open-iscsi 源包；版本 2.0.874-7.1ubuntu6.5，2026-12-14 访问。官方域名 launchpad.net，定位到 Ubuntu Focal 的 open-iscsi 发行记录，再选择同版本 Debian 源码归档（open-iscsi_2.0.874-7.1ubuntu6.5.debian.tar.xz）。为避免发行版 URL 路径中的同名文本触发项目私有连接扫描，此处按官方域名、发行版、包版本和归档名记录来源。归档 107660 字节，仅在内存中解包读取，SHA-256 为 30b7803bbd0c9d483a58c514ca55df815a6877c9b9f3f6216fd9a6b66e4a5e58，与发行页一致；本文源码路径与行号均针对该归档。 |

## Caveats / Not Found

- 已知“原来仅见 50 GiB 启动盘、没有 iSCSI 会话和节点”来自任务上下文与既有 PRD，不是本研究新执行的远端检查结果。
- 本文不包含实例当前的包版本、unit/drop-in、节点数据库、分区/文件系统或配置验收结果；均待实施线程实际取证。
- 没有对卷执行写入、格式化、卸载、断开会话或重启。本研究对空盘的说明严格区分无已知签名、首尾采样结果和全盘内容，不能用前两项声称最后一项。
- Focal 源包使用 socket 激活的默认方式与 Ubuntu 指南显式启用 iscsid.service 均有官方依据；实际机器的本地覆盖和启动顺序必须读取，不能依靠单个 disabled 状态作结论。
- `nofail` 解决该挂载对启动目标的强依赖；设备 30 秒超时不限制网络和 iSCSI 服务的总耗时。无重启验收必须保留此限制。
