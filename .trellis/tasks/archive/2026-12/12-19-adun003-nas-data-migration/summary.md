# ADUN003 NAS 数据迁移交付记录

## 目标与决定

用户明确授权迁移 collection、data、uploads 到 `/mnt/data/nas_data` 下对应目录，原位置保留兼容软链接；后续又明确要求容器部署**直接绑定新数据位置**。本轮选择显式 Compose 新宿主绑定，原软链接仅用于旧运维入口。容器内路径和已有 RO/RW 边界保持。

## 已执行证据

- `inventory.json`、`probe.json`：OCI/IMDS 与已挂载 UUID 确认，三个源约 6.21 GB，只有 NAS 与采集执行端引用目标目录，其余 12 个容器不在变更范围。
- `precopy.json`：在线预同步完成，没有停止服务，不把活动副本当一致性备份。
- `stage-final.json`：真实 Compose 2.35.1 合并后仅七处绑定源及不自动建目录语义变化；镜像、网络、端口和环境保持。生产环境尚未切换的暂存阶段有独立记录。
- `quiesce-final.json`：两个写入方退出、宿主残余占用检查通过，rsync 完整 checksum 差异为空，静止源/目标数据库 44 个业务表完全相等，schema13、完整性与外键通过，143 个 worker 操作均终态。
- `identity-dry.json`：28,906 个对象完整内容、元数据、ACL/xattr、硬链接关系等价；数据库含 sqlite_sequence 的 45 表一致。计划只改变 upload_targets、uploads、recycle_entries 物理身份及两个 marker；1 个根、2 个目标、13 条上传、1 个仍存在会话、1 条回收记录的 33 页，41 个身份映射。全部非身份事实保持。计划 SHA256 为 `58d462c005d6fd539d74f879c2a0f38cbfce78df1c7676ba1df19581c967968e`。

- `identity-apply.json`：实际 plan/tree/before 与 dry 相同，实际 after 精确等于计划 after；41 个身份映射和两个 marker 按白名单更新，masked 全库事实、schema、全部行数、源库字节与源 marker 保持。只写新副本，没有更改正常产品校验。
- `cutover.json`：原目录保留到 root 私有 `originals/`，三个兼容软链接已安装，原 `.env` 上追加存储覆盖与新根；仅重建 NAS 和 worker，沿用原镜像，未重启 Docker。
- `verify.json`：NAS healthy，实际七项挂载来源与新盘设备/inode 一致，原读写边界保持；其他 12 个容器 ID、StartedAt、Image 和完整配置保持。143 份 worker 操作文件集合和全部业务字段保持，仅产品启动逻辑正常更新 `operation.updatedAt`，且均落在本轮启动与验证窗口内。数据盘 `98G / 已用5.9G / 可用93G`，系统盘仍为 `49G / 已用23G / 可用26G`。
- **最终公网/运行态验收为 `acceptance-retry3.json`**：读取活动数据库真实 WAL，22 张关键业务表与身份转换计划 after 完全相同。schema13、完整性、外键通过；UID/GID1000 可遍历并读取上传及回收对象；1 根、2 目标、13 上传、1 会话、1 ready 回收的 33 页身份/元数据正确。三个 NAS 域名健康200、匿名受保护接口401、各32条Origin断言通过；入口只含已核实 Cloudflare 统计脚本差异和标签间空白，JS/CSS字节摘要与本机源站一致。两容器日志双通道共21条结构化启动日志无ERROR。未登录、未新建上传或下载、未恢复或删除用户媒体。

失败阶段证据原样保留；文件名含 final 但 `passed=false` 的报告不视为通过。独立复核见 `review.md`，本地收尾证据见 `completion-check.json` 与 `privacy-check.json`。

## 后续部署修改

- `deploy/compose.oci-storage.yaml`：新真实宿主路径七项长语法绑定，禁止自动建目录，主应用采集根只读、完成区延续 rw、令牌只读。
- `scripts/verify_oci_storage.py`：真实挂载 UUID、路径与 UID1000 权限检查，最终有效 Compose 检查，独立无 Docker 开机检查。
- `scripts/deploy_oci.py`：默认只检查；显式 apply 后只更新已验证的现有本地镜像，默认仅 NAS，worker 需 include-worker。
- `deploy/systemd/docker-oci-storage.conf`：Docker 全局启动挂载依赖和 ExecStartPre 身份检查；当前只 daemon-reload，不重启 Docker。下次 daemon 启动其他容器也会等待数据盘，缺盘时系统可启动而 Docker 不启动空库。
- `.dockerignore`：排除上传、采集、引擎、run、数据和回退归档，防止构建带入媒体及凭据。源码传输仍必须使用白名单，不能用 dockerignore 代替发布包过滤。
- `docs/oci-storage-deployment.md`：明确绑定、身份迁移、后续发布、备份及回退；长期合同见 `.trellis/spec/backend/oci-storage-contract.md`。

## 踩坑与实际边界

1. 宿主旧版 SQLite 不支持 STRICT，因此改用既有可信 worker 镜像内现代 SQLite，不升级宿主或产品依赖。
2. Compose 规范化 JSON 省略 false；新绑定实际 `bind:{}` 对应禁止自动建目录，旧短语法为 true。原 `stage.json` 安全失败保留；修正语义比较且保留类型守护后重试通过。
3. Docker inspect 的挂载数组顺序不代表配置变化；原 `quiesce.json` 在停止前因数组顺序比较安全失败。按 Destination 排序后保持所有字段逐值核对，不忽略真实挂载变化。
4. 停机后仅有 library.db，无 WAL/SHM，但库头仍为 WAL。只读挂载中普通 mode=ro 尝试创建 sidecar 导致失败；原 `quiesce-retry.json`、数据库诊断记录保留。仅在真实停机且双端 WAL/SHM 均不存在时使用 immutable 读主库，绝不忽略活动 WAL。运行态检查仍读取真实 WAL 事务。
5. 文件相同不代表物理身份可移植。一次性离线转换先证明旧身份、全量复制和精确计划，apply 在任何写入前核对计划摘要；没有放松正常产品的上传或回收身份门禁。目标仅在计划匹配后切换 DELETE 日志以避免 root-owned sidecar，源库字节保持。
6. 旧 tar 对原 data 软链接默认可能只备份链接。今后必须先验证真实卷并受限解析到新 data 目录，停止全部写入方后备份真实内容；不能全局无范围跟随链接。
7. apply 远端成功后，本地收集器因执行期间编辑后续 verify 代码触发源 hash 守护，未落原报告。没有重跑 apply；从私有操作目录只读取回唯一原始成功报告，校对远端 state、计划、完整预期 after 后写入 `identity-apply.json` 并保留 collectionNote。该报告执行源摘要是原调用 `8103e4bd…`，不是后续 cutover/verify 的 `896a39f8…`；不能伪称两者相同。后续验收收集器改为先持久化报告、再判断本地源是否变化。
8. `acceptance.json` 在宿主 Python3.8 解释既有 Origin 检查脚本泛型注解时失败；`acceptance-final.json` 在读取公共API时失败，独立诊断确认默认 urllib User-Agent 收到Cloudflare 403纯文本，而明确 `NAS-Storage-Acceptance/1` 得200 JSON；`acceptance-retry2.json` 因新增严格HTML字节比较发现Cloudflare单一Analytics脚本而失败。最终仅为该子命令启用延迟注解与诚实验收UA；核实页面逐行差异后只剥离指定统计脚本和标签间空白，所有原Origin断言及JS/CSS字节比较保留，未改变Cloudflare、产品或权限规则。最终为 `acceptance-retry3.json`。
9. `docker logs` 可将产品stderr写入命令stderr，验收显式合并两通道并核对存在日志，不能用空stdout宣称无ERROR。实际本轮NAS有18条、worker有3条结构化启动日志。

## 备份与恢复边界

原三个目录切换后保留于实例 `/opt/nas-content-manager/.runtime/ops/adun003-nas-data-migration/originals/`，父目录 root 私有；原 .env、有效 Compose 和发布配置备份同样保存在该私有操作根。不上传私密目录或配置正文。连接统一使用 `ssh instabox`；真实连接值仅来自 `.trellis/local/instabox-connection.md`。

保留旧副本意味着暂时没有释放对应系统盘空间。验收不自动删除旧副本。后续存储回退必须停写，考虑新盘已产生的业务写入，复制最新数据并重新核对身份；不得直接用旧数据库覆盖新数据，也不得只撤销存储覆盖或 Docker guard 去运行空库。未执行实例重启、真实缺盘启动或故障回退演练。

## 本地验证与范围

两份维护脚本的 Python3.8 AST/编译、存储/Compose 拒绝矩阵和默认只检查行为均有隔离验证。身份转换 10 组夹具检查通过，WSL DrvFS 的 chmod/chown 有明确模拟边界，不能代替实际 Linux 静止副本校验；当前生产现代SQLite/full schema13的静止与运行态证据已补齐。临时夹具源已删除。产品代码和镜像未修改，本轮不重复 Go/前端构建。

当前任务指针保持 `.trellis/tasks/archive/2026-12/12-19-comic-series-plan`，本轮不提交、不归档。目标 UTC 证据照原样保留，未为匹配客户端日期而改写时间。

## 初次迁移交付边界与下一步

本轮迁移、直接绑定和无重启验收已完成。未执行实例/Docker重启、实际缺盘开机、故障回退或真实媒体写入演练；当前依赖与guard检查不替代这些验证。原系统盘数据副本保留，需另行决定清理。下次发布先按 `docs/oci-storage-deployment.md` 检查真实卷、构建所需候选镜像，再经维护入口更新；不重跑一次性身份转换，不使用旧脚本对软链接做数据库备份。

## 后续明确授权的实例重启验收

用户随后明确允许重启实例，本节是后续阶段；上文和原 `completion-check.json` 的未重启标记保留为初次迁移历史，不将其改写。

- `reboot-preflight-retry.json`：14 个原容器全部运行且具自动恢复策略，139 completed/4 failed采集任务、1034 completed jobs、13个终态上传、1个ready回收，无进行中的任务或待入库上传；143份worker操作均终态。iSCSI自动连接、fstab精确UUID以及必要服务开机启用确认。
- `reboot-reboot.json`：通过systemd调度一次正常 `systemctl reboot`，未强制断电、未重建容器。重启前boot ID为 `0613c070-fc96-49b1-b724-5f515aefb6a3`。
- **`reboot-verify-attempt3.json`**：重启后boot ID为 `168acf58-3a4c-4e9c-8d54-4d44683c97e3`。正确iSCSI会话自动恢复，UUID不变，数据盘在启动后约9.89秒变为active，Docker约34.79秒active且本次ExecStartPre存储guard退出0。14个原容器ID、镜像与设置保持并自动运行，全部已有healthcheck健康；未做手动恢复。7项绑定设备/inode对应新盘，143份操作仅本轮启动updatedAt变化。
- `reboot-acceptance.json`：重启后运行态身份、schema13完整性/外键、22张关键业务表、1上传根/2目标/13上传/1会话/1回收33页全部保持。三个域名共96条Origin断言、匿名401、页面和资源核对通过，两个容器双通道23条结构化启动日志无ERROR。该复用只读脚本自身不执行reboot，仍输出其原始 `instanceRebootTested=false`；本次真实重启结论以独立新boot ID、实际启动顺序和 `reboot-completion-check.json` 为准，未篡改原报告。

保留重启前置首轮失败 `reboot-preflight.json`：终态白名单漏列既有 expired，未触发重启；经源码和实际计数确认后补精确终态并要求无待入库published。`reboot-verify-attempt1.json` 为正常重启中的SSH拒绝；attempt2时n8n尚在健康检查预热，未手动干预，attempt3自动恢复健康。未把前两次过渡状态当最终成功。

真实缺盘启动、故障回退和媒体写入演练仍未执行；旧系统盘副本仍保留，新盘约可用93G。原部署手册中的不主动重启边界适用于未授权阶段，后续授权和实际重启证据以本节为准。
