# 部署 OCI NAS 最新版本

## Goal

通过 `ssh instabox` 检查用户指定的 Docker 容器 `c210e707c9ff`，确认当前 NAS 服务、镜像和持久挂载，再按项目 OCI NAS 流程将当前仓库最新可部署版本安全发布到确认的目标，并保存脱敏验收证据。

## Requirements

- 先确认本地工作树、当前提交、发布脚本，以及指定容器对应的 NAS 和 OCI 实例；区分 Instabox SSH 网关与 OCI 上的 NAS 实例。
- 使用 SSH 别名 `instabox`；连接参数只保留在 `.trellis/local/instabox-connection.md`。
- 使用 Instabox 上的 OCI CLI `/data/home/lib/oracle-cli/bin/oci`，通过目标环境现有授权核验目标实例、当前版本、磁盘空间、运行服务和回滚材料。
- 只读检查容器 `c210e707c9ff` 的镜像、Compose 身份、运行状态和挂载，确认它与目标 NAS 的关系。
- 构建并部署当前仓库版本；保留数据、配置、外部组件及可用回滚镜像/快照。
- 仅记录脱敏命令、构建标识、健康与版本验收结果；不把连接值、凭据或业务私密数据写入任务文件。

## Acceptance Criteria

- [x] 容器 `c210e707c9ff` 的身份、版本和持久挂载已核实，并确认与 OCI NAS 目标的关系。
- [x] 远端目标身份、OCI CLI 授权和部署前状态已核实。
- [x] 使用现代 SQLite 验证隔离迁移、生产 v16、零外键异常及受保护业务表摘要。
- [x] OCI ARM64 构建成功，运行镜像和二进制与构建一致。
- [x] 主 NAS 容器健康，10 个挂载及其余 15 个容器身份保持，三个公网入口健康、首页和全部 51 个构建资源匹配。
- [x] 一致性备份、旧镜像、原 Compose 覆盖及验收边界已记录。

## Definition of Done

- 保存脱敏部署证据和项目可复用的结果总结。
- 如远端目标或回滚前置条件无法确认，停止生产变更并记录阻塞原因。

## Technical Approach

以 `docs/instabox-deployment.md`、`docs/oci-storage-deployment.md`、`.trellis/tasks/archive/2026-12/12-19-oci-native-latest/summary.md` 和 `scripts/deploy_oci.py` 为准。先只读核验容器、SSH/OCI 目标和远端状态，再选择文档规定的部署入口；仅在确认构建、候选验收及一致性备份条件后切换 NAS 服务。

## Out of Scope

- 清理旧镜像、Docker 构建缓存、数据目录或卷。
- 修改云基础设施、实例规格、网络策略或账号凭据。
- 生产业务操作（下载、采集、删除、媒体迁移）。

## Technical Notes

- 私有连接记录：`.trellis/local/instabox-connection.md`；文档、证据统一使用 `ssh instabox`。
- 代码/部署入口：`scripts/deploy_oci.py`；OCI/NAS 运维约束见 `docs/oci-storage-deployment.md`。
- 用户指定的检查容器：`c210e707c9ff`。用户已授权使用当前会话提供的本机 ADUN003 私钥；密钥内容不写入任务材料或部署包。
- 用户给出的 OCI CLI 路径：`/data/home/lib/oracle-cli/bin/oci`。
- 用户已确认操作目标为 OCI 计算实例 ADUN003，并希望从 Instabox 上直接调用 OCI CLI 操作该实例。
- 用户提供的 ADUN003 私钥已通过 Instabox 跳转成功登录目标实例；指纹与实例元数据中的授权公钥匹配，Windows 文件 ACL 已收紧。私钥实际值不写入本任务文档。
- 当前仓库 `HEAD` 为 `ecb9928`。既有 OCI 原机发布流程见 `.trellis/tasks/archive/2026-12/12-19-oci-native-latest/summary.md`。

## Preflight Findings

- 容器 `c210e707c9ff` 是已退出的 `oci-a1-upgrader`（镜像 `local/oci-a1-upgrader:3.98.0`），不是 NAS，也没有 NAS 数据目录挂载。
- `/data/home/lib/oracle-cli/bin/oci` 版本为 3.98.0；Instabox 上的 OCI 配置可只读确认 ADUN003 位于 `ap-osaka-1`，规格为 `VM.Standard.A1.Flex`，状态为 `RUNNING`。
- 已经通过 `ssh instabox` 跳转并以 `ubuntu` 登录 ADUN003。用户提供的私钥指纹与实例授权公钥匹配，来宾系统为 Ubuntu 20.04.6；此前“没有匹配私钥/无法 SSH”的记录已被此项新证据取代。
- 当前 NAS 主容器 `nas-nas-1` 健康；worker、helper、Caddy、n8n 和外部产品均运行。只读存储及 Compose 守护检查通过：ext4/UUID、12 个目录、托管绑定和 10 个 NAS 显式绑定一致。
- 本地 `auto` 与已 fetch 的 `origin/auto` 均为 `ecb9928`；跟踪文件干净，当前任务目录是唯一未跟踪项。生产基线与此源码之间有应用和 Compose 差异，发布范围限定为主 `nas` 服务，不更新 worker/helper 或外部产品。
- 实例元数据与 OCI API 身份匹配。基线为 `0b3ef69`，数据库 v14，完整性正常，四条外键异常与 12 月 27 日基线摘要一致。目标为 v16；同版本外键例外不得延用于跨版本迁移。仅在满足迁移条件后切换，保留原配置与数据库。
- 构建、候选和生产切换分别验收。使用独立目录及新标签，复用旧流程的检查规则，不直接执行旧版路径固定的脚本。

## Decision

用户已明确确认补回两条记录并完成切换。仅在目标核实、停服一致性备份和演练通过后，按四份历史记录与当前章节交叉核验的原 ID 插入两条缺失媒体索引，设 missing=1、scan_token 为空。保留既有业务记录及文件。只切换主 NAS 到 `ecb9928`，迁移至 v16 后使用兼容镜像恢复服务。

## 执行顺序

用户在关联线程确认 ADUN003，并要求本轮继续升级部署。采用既有 OCI 原机发布流程，按以下条件验收。

1. 复用上一轮验证成功的本机身份与 OCI 查询，确认当前实例、运行镜像、服务状态、存储守护和空闲空间。候选和生产阶段分别记录实际结果。
2. 将归档文件逐项与 Git 提交及发布清单比对，确认包含 Docker 构建所需文件。核对候选镜像标签、镜像 ID、架构与二进制摘要。只在需要时构建，并保留原镜像。
3. 在实例内使用支持 STRICT 表的 SQLite 对运行中的 WAL 数据库在线备份。核查两条缺失父记录的历史来源，在隔离副本上验证可逆性与完整数据保留。只读线上检查和隔离演练属于本次范围。生产修复须有可靠原始行及独立授权。
4. 迁移前后检查完整性、外键及旧表记录摘要，并用新镜像请求健康入口。对生产切换前的最新一致备份使用相同判据。记录其恢复位置及镜像回退条件。
5. 只切换主 NAS 服务，验证实际运行二进制、数据库 v16、持久挂载、其他容器身份及公网 HTTPS。发布后只保留脱敏结果。

已考虑的主要失败情形为 SSH 配置指向不同账号、旧候选标签与源码不符、旧库孤立引用、停机备份以及迁移后写入无法由旧版安全读取。候选构建和隔离验证可独立推进。生产数据修复的授权与具体写入内容必须单独确认。

## 2026-12-29 实施进度

- 用户要求完成 NAS 升级。已通过 Instabox 上的 OCI CLI 核对 ADUN003，原机构建 ecb9928。440 项源码与 Git 对照一致，前端构建、Go vet、Go test 和 ARM64 镜像构建通过。构建材料位于实例私有目录 .runtime/deploy/native-20261229-ecb9928-v1/。
- 在线备份的隔离副本迁移至 v16，完整性正常，四条外键异常仍存在。四份历史快照的两条媒体父记录仅扫描标记不同，原路径与采集任务成品目录拼接章节相对路径一致，文件缺失。隔离副本补回两条原记录，设 missing=1、scan_token 为空，保留原业务行。修复前后演练结果见 [验收记录](verification.json)。
- 修复后演练的 v14 和 v16 均通过完整性和零外键异常检查。候选健康，新增三张表。隔离启动将一条采集任务转入待对账，生产切换后立即核验 606 条采集任务状态一致。
- 用户确认补回并完成切换。停服后生成一致性备份，核对业务表后以单事务插入两条历史索引。仅切换主 NAS 的镜像引用，v16、完整性、外键、镜像哈希、容器健康和公网 HTTPS 验收通过。生产结果见 [切换记录](rollout.json) 和 [公网验收](public-verification.json)。
