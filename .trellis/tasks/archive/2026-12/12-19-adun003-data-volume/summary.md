# ADUN003 数据盘交付记录

## 实际交付

现有 OCI 100 GiB iSCSI 数据卷已通过精确目标登录并识别为 `/dev/sdb`。检查时没有分区和已知文件系统签名；初始化阶段重新检查根盘链、挂载、holders、swap、签名和首尾各 1 MiB 零样本后，创建 GPT 单分区及 ext4，当前 `/dev/sdb1` 以 UUID `d57e6611-b8e4-4ed7-afbf-cdb5e07195c5` 挂载于 `/mnt/data`。文件系统约 98G，可用约 98G；精确可用字节见 `verify-retry.json`。

已设置精确节点 `node.startup=automatic`，`iscsid.service`、`open-iscsi.service` 均 enabled/active；fstab 使用 UUID、网络盘语义、可选启动和 30 秒设备等待超时。UID/GID 1001 可创建、读回并删除独占探针；仅为本轮新建文件系统顶层赋予该账号所有权，未递归修改权限。

原根挂载以及 14 个应用容器的 ID、镜像、StartedAt、状态与初始基线完全相同。没有迁移 Docker、下载、数据库或媒体路径，没有重启实例、Docker 或已有 iSCSI 服务。

## 可复用决策与来源

- 云端 ATTACHED、guest 识别、文件系统、实际挂载是四个独立状态。绑定 IMDS 实例、OCI 精确卷目标、by-path IQN/portal/LUN 和精确容量，不能猜测 `/dev/sdb` 的身份。来源：`connect-retry.json`、`research/iscsi-mount.md`。
- `open-iscsi.service` 停止时会执行卸载及会话登出，所以只 enable/start，不通过 restart 模拟启动。持久 UUID 以 fstab 和生成文件为准；systemctl 对活动挂载的 What 可归一为实际设备。来源：`inventory.json`、`verify.json`、`verify-retry.json`。
- `nofail` 的 remote-fs Wants 链接、无 Requires/Before 以及网络服务顺序已实际核对。30 秒仅指设备等待，不代表全部启动耗时。来源：`systemd-acceptance-final.json`。
- 长期规则已写入 `.trellis/spec/backend/oci-storage-contract.md`；操作经 `ssh instabox`，真实连接值仍仅位于 `.trellis/local/instabox-connection.md`。

## 踩坑、保留失败与证据边界

1. 初次 `connect.json` 登录成功后，因为 util-linux 2.34 的 wipefs 在无签名时退出 0、正文为空，JSON 解析安全停止。兼容仅接受该成功空输出，非空非法 JSON 仍失败。该次未分区或格式化；`connect-retry.json` 完成实际设备检查。
2. 原始 `prepare.json` 的 fuser 使用了旧工具不支持的 `--`，退出 1 的用法错误被误判为空结果。因此**初始化前 fuser 原始打开者门禁未有效完成**，不能追认通过。该阶段根盘链、挂载、holders、swap、签名、零样本及 sfdisk 自身 `Checking that no-one is using this disk right now ... OK` 是有效的其他证据。已修为绝对设备路径且要求退出 1 和双输出流均空，`mount-retry.json` 挂载前实际新检查通过；没有为补证再次格式化。
3. `mount.json` 因旧版节点数据库使用精确 `host,port` 普通文件，原脚本仅接受目录而在配置前安全停止。已扩为唯一精确 portal 文件或 TPGT 目录并拒绝链接，私有备份后完成 `mount-retry.json`。
4. `verify.json` 因活动 What 归一为 `/dev/sdb1` 而停止；修正验证为生成文件必须持久绑定 UUID，同时运行设备号必须相同。原失败保留，`verify-retry.json` 全项通过。
5. `systemd-analyze verify` 退出 0，存在既有 snapd 未识别 RestartMode、device 不接受 After 排序及其离线模型中的 inactive 设备诊断；未宣称零警告。实际 mount 单元的网络/open-iscsi After、Requires 及 active/mounted 另行通过。
6. 首尾样本不证明全盘每个扇区为空；没有实际重启或缺盘启动测试。自动启动配置与当前依赖已验证，不能宣称未来每次重启必然成功。

## 备份与回退

配置变更前的 `/etc/fstab` 和精确节点原配置保留在实例私有目录：`/opt/nas-content-manager/.runtime/ops/adun003-data-volume/run-20261219T063347Z-93d91f359465/`，分别为 `fstab.before`、`node.before`、`backup-map.json`。目录 0700、备份 0600；不上传节点正文或认证信息。

如后续需要移除配置，先确认没有业务使用 `/mnt/data`，比较当前 fstab/节点与本轮记录，再选择只移除本轮 UUID 条目和恢复对应节点参数。已有数据盘绝不重新格式化；未经单独授权不停止 iSCSI、不登出会话、不卸载已开始使用的数据卷，也不自动用旧整份 fstab 覆盖并发变更。未执行回退演练。

## 验证与剩余事项

- 实际阶段：`connect-retry.json`、`prepare.json`、`mount-retry.json`、`verify-retry.json`。
- 补充实际只读依赖/别名/容量验收：`systemd-acceptance-final.json`；原始 `systemd-acceptance.json` 保留。
- 本地临时脚本位于被忽略的 `.runtime/ops/`，通过 Python 3.8 AST/无 pycache 编译；本轮无产品改动和新增单元测试源码，不重复运行产品构建或回归。
- 当前任务指针 `.trellis/tasks/archive/2026-12/12-19-comic-series-plan` 保持；本任务不提交、不归档。
- 后续若要让 NAS/下载服务使用此容量，需要单独配置或迁移其数据路径；本轮只交付可用数据挂载。整机重启验收由后续维护窗口决定。
- 时间证据保留目标原始 UTC；本轮客户端日期为 2026-12-14，与远端报告时间不一致，未修改目标时钟或改写证据。
