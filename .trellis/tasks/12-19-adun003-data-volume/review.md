# ADUN003 数据卷独立复核

本记录针对指定任务目录开展；`.trellis/.current-task` 指向其他任务，未改动指针。复核者只写本文件，未运行 SSH、OCI 或远端操作，未修改运维脚本。脚本问题交由原作者修正，避免共同编辑。

## 初次已读材料

- 本任务 `prd.md`、`check.jsonl`、`inventory.json`、`research/iscsi-mount.md`。
- `.runtime/ops/adun003_volume_run.py`、`.runtime/ops/adun003_volume_setup.py`、复用的 `.runtime/deploy/oci-recycle-20261219/remote.py`。
- `.agents/skills/trellis-check/SKILL.md`、`.agents/skills/trellis-finish-work/SKILL.md`、`.trellis/spec/guides/private-connection-records-guide.md`、`.trellis/spec/backend/oci-storage-contract.md`。

## Findings (fixed)

- 文件：`.runtime/ops/adun003_volume_setup.py`。初版固定 LUN0，不能覆盖 OCI 实际使用其他 LUN 的设备映射。父代理发现后由作者改为枚举精确 portal 与 IQN 的数字 `lun-*` 非分区链接，所有链接必须有效且只对应唯一真实整盘；已重新读取确认。
- 文件：`.runtime/ops/adun003_volume_setup.py`。初版把空 GPT 分区的 `PART_ENTRY_*` 误判为内容签名。作者新增 `unsigned()`：普通整盘只忽略 `DEVNAME`，本轮 `own_partition()` 已验证的分区才额外忽略明确白名单分区身份字段；`PTTYPE`、未知字段和任何 wipefs 签名继续阻断。已重新读取确认，且 `own_partition()` 新增分区容量边界。
- 文件：`.runtime/ops/adun003_volume_setup.py`。初版根设备链遍历无条件访问分区的 `slaves` 目录。父代理已要求作者修正为目录存在时才递归，分区父盘仍无条件加入排除链；已读取最新源码，且 `connect-retry.json` 实际得出根链 `8:0`、`8:1`，关闭此项。
- 文件：`.runtime/ops/adun003_volume_setup.py`。初次远端 connect 在 util-linux 2.34 的无签名 `wipefs --no-act --json` 成功但空 stdout 时解析失败。作者保留非空内容必须为合法 JSON 的要求，并将成功空 stdout 解释为空签名；已读取源码和原失败记录，重试成功。
- 文件：`.runtime/ops/adun003_volume_setup.py`。实际证据暴露 fuser 用法错误被当作空结果。父代理修正为直接传递受控设备绝对路径，并同时要求返回 1、stdout 和 stderr 均空；初次挂载前新增相同实时检查。已读取源码确认。修复当前代码不消除下一节记录的历史缺口。
- 文件：`.runtime/ops/adun003_volume_setup.py`。初次 mount 在旧版节点普通文件布局下停止。父代理扩展备份为精确匹配唯一 `host,port` 或 `host,port,tpgt` 对象，同时兼容普通文件和目录、拒绝链接/特殊文件、保持私有备份；已读取源码及 `mount-retry.json`，重试通过。
- 文件：`.runtime/ops/adun003_volume_setup.py`。初次 verify 将活动挂载的 systemd `What=/dev/sdb1` 归一化误判为缺少 UUID。父代理改为核对 fstab 生成文件中的唯一 UUID `What=`，同时要求运行时来源解析到同一块设备；已读取源码和保留的原失败 `verify.json`，`verify-retry.json` 通过。
- 文件：`.runtime/ops/adun003_mount_accept.py`。主脚本只按 UUID 文本与挂载点查重，独立验收新增 `findmnt --fstab --evaluate` 并以实际块设备号核对别名；`systemd-acceptance-final.json` 确认目标只存在 `/dev/sdb1` → `/mnt/data` 一条持久记录，本次别名疑问关闭。

## Findings (not fixed)

1. **prepare 历史原始打开者检查没有生效。** `prepare.json` 中各次 `fuser -- /dev/sdb...` 实际返回 1、stdout 为空，stderr 却为 `No process specification given` 和用法说明；本机该版本未按意图接受该用法。原 `guard_disk()` 只检查返回码和 stdout，将工具用法错误误判为无人打开。已立即反馈父代理：改为可信设备绝对路径参数并将非空 stderr 视为失败。此前已经执行的格式化无法补出过去时点的有效 fuser 结果，此历史缺口必须保留，禁止通过重新格式化“补验”。其他已采集的根盘、挂载、holders、签名、抽样与 sfdisk 自身使用检查证据仍成立。

宿主服务范围说明：基线覆盖根挂载和应用容器，父代理确认应用服务均由这些容器承载；除本轮 iSCSI 外不修改宿主服务。最终只能按此证据声明应用容器未重启，不能泛化为已对全部宿主服务逐一比对。

## 已核对的安全边界

- 每阶段在构造运维状态前经无代理 IMDS v2 核对实例身份；配置字段白名单及大小固定为 `107374182400` 字节。
- 只通过精确 portal、IQN 的数字 LUN by-path 解析唯一真实整盘，不按 `/dev/sdX` 选择；多个真实设备、失效链接或不匹配的映射均停止。
- 写盘前排除根设备祖先和 slaves、全部当前挂载、swap、holders、非普通设备；检查在 GPT 和 mkfs 前重复执行。原始打开者检查的初版缺陷见上，不能将调用过 fuser 等同于有效检查。
- 已识别文件系统提前返回，不走格式化；未知签名、多分区或歧义保留并停止。GPT 重入须匹配本轮预先落盘的磁盘与分区 UUID。
- 新盘证据仅为没有已知签名、首尾 1 MiB 抽样为零，不能证明卷中部所有扇区为空。`mkfs.ext4` 未使用 `-F`，未执行 `wipefs -a`。
- 配置修改前备份 fstab 和精确节点配置，UUID 跨设备唯一性另行检查。中文说明覆盖 fstab 的各个参数。
- 只对精确节点更新自动登录；执行 `systemctl start`，未出现 restart/stop iSCSI。实际 `open-iscsi.service` 的 ExecStop 含卸载和注销动作，禁止以重启服务充当开机测试。
- chown 只限本轮计划 UUID 对应的新文件系统顶层，并检查顶层仅有 `lost+found`；已有文件系统不修改所有权。
- 写入探针使用随机独占名称、操作账号权限、目录文件描述符和 inode 核对，只删除本轮创建的探针，不批量清理。

## Verification

- 本地 Python 语法：通过。通过 `python -B scripts/project_env.py -- python -B -c ...` 对 runner、setup、独立 mount accept、复用 remote 执行 Python 3.8 AST 语法解析和内存 compile；最终另对全部 8 个 `adun003_*.py` 脚本重复执行同样检查，全部通过。未导入或执行其远端入口，未生成 pycache。
- JSON：逐阶段和最终 JSON 解析通过；`completion-check.json` 保存的 5 项实际证据 SHA-256 均独立重算匹配。
- Lint / TypeCheck：不适用产品代码门禁，本轮无产品代码变更；脚本语法检查通过，不将它称为完整产品 lint/type-check。
- Tests：已复核实际阶段与独立只读验收证据；未新增单元测试源码，未运行产品回归。
- connect：已读取 `connect.json` 原失败及 `connect-retry.json` 成功证据，并与本地当前目标逐字段比对 identity。重试为 `ok=true`，唯一整盘 `/dev/sdb` 为 `107374182400` 字节，无分区、FSTYPE、UUID、PTTYPE，`blkid={}`、`signatures=[]`；根链 `8:0`/`8:1` 与目标 `8:16` 分离，holders 和其他挂载排除通过。两次 connect 均未执行 sfdisk 或 mkfs；初次仅创建精确节点并完成登录后停止，原失败未覆盖。
- prepare：已读取 `prepare.json`，`ok=true`，其记录的操作脚本哈希与读取时源码一致。格式化前唯一 `/dev/sdb` 无分区、文件系统、分区表和签名，首尾各 `1048576` 字节采样为零；唯一 GPT 分区 `/dev/sdb1` 从扇区 2048 开始、大小 `209713119` 扇区。本轮 `mkfs.ext4` 不含强制参数，生成 ext4 UUID `d57e6611-b8e4-4ed7-afbf-cdb5e07195c5`。原始打开者检查存在上列历史缺口，故不把脚本 `ok=true` 解读为所有准备门禁均有效。
- mount：原 `mount.json` 在启动参数、fstab 变更和挂载前停止，原失败保留。`mount-retry.json` 为 `ok=true`，改正后的 fuser 实际返回 1、stdout/stderr 均空；UUID 全设备探测只返回 `/dev/sdb1`，候选 fstab 校验无错误或警告；精确节点更新、服务 enable/start、daemon-reload 和 `mnt-data.mount` start 均通过。只调整新文件系统顶层所有权，UID/GID `1001` 的独占写入、读回和删除通过。备份目录为 `/opt/nas-content-manager/.runtime/ops/adun003-data-volume/run-20261219T063347Z-93d91f359465`。
- systemd：已读取 `systemd-acceptance.json`、`systemd-acceptance-final.json` 及最新只读验收脚本。最终 `passed=true`；挂载单元来自 `/etc/fstab`，具有 open-iscsi Requires/After 与 network-online After/Wants，`remote-fs.target.wants` 链接正确，无对应 requires 链接，且挂载单元没有 Before=remote-fs.target。设备 `JobRunningTimeoutUSec=30s`。`systemd-analyze verify` 返回 0，但 stderr 有既有 snapd 未识别 RestartMode、设备单元忽略网络 After 及离线模型 inactive 设备诊断；保留为真实诊断，不能称零警告。最终解析全部 fstab 设备来源，目标设备仅映射 `/mnt/data` 一条，`fstabAliasUnique=true`。
- verify：`verify.json` 归一化误判原失败保留，`verify-retry.json` 为 `ok=true`，记录的操作脚本哈希与读取时源码一致，无命令超时。实际 `/mnt/data` 对应 `/dev/sdb1`、ext4、目标 UUID、`rw`；文件系统容量 `105088192512` 字节、可用 `105071390720` 字节（df 显示约 98G）。两项 iSCSI 服务均 enabled/active，fstab UUID 记录唯一，操作账号探针再次通过。
- 保留性：独立直接对比初次 connect 与最终 verify 的 docker inspect 原始行，14 个容器的 ID、Image、StartedAt、status 全部相同；原根挂载不变。未出现 stop/restart、容器重建或重复格式化补验。
- 隐私：已读取最终本地 `adun003_volume_finalize.py` 和 `privacy-check.json`；后者对 1989 个受跟踪或未忽略文本文件（含解码后的阶段 JSON）及暂存内容静默扫描，无命中路径；私有连接记录已忽略且未受 Git 跟踪。仅引用统计，不复制真实连接值。研究来源中发行版同名文本误命中已改为域名、发行版、包版本与归档哈希引用后重新通过。
- 完成汇总：`completion-check.json` 为 `passed=true`，明确 `historicalPreformatFuserCheckValid=false`、`instanceRebootTested=false`、`missingVolumeBootTested=false`，当前任务指针保持、未提交、未归档；与本独立复核一致。
- 实例重启、真实缺盘启动：未执行；以后即使当前挂载和静态依赖通过，也不推断已完成这两项验收。

## 最终记录边界

本复核支持当前精确卷挂载、操作账号读写与静态开机配置通过；保留 prepare 的历史 fuser 缺口、未实际重启及未模拟缺盘启动的边界。`summary.md` 已记录私有备份位置和不覆盖并发 fstab、未经另行授权不卸载或登出的回退边界；未执行回退演练。隐私与最终证据哈希检查已关闭。没有其余待修代码事项，不将源码 `ok=true`、enabled 状态或任务状态当作缺失验证的替代品。
