# ADUN003 数据迁移与后续部署独立复核

本复核仅写本文件及父代理明确追加委派的 `research/identity-runtime-audit.py`，其他文件只读；未执行 SSH、OCI、Docker 或任何远端操作。`.trellis/.current-task` 指向其他任务，按父代理指定目录复核，保持指针和其他工作区修改。

## 当前结论

实现、静止全量副本、精确身份转换、直接绑定切换及恢复验收已闭环，无剩余阻断。容器直接绑定 `/mnt/data/nas_data` 新位置，原路径软链接只作为兼容入口；最终通过证据为 `acceptance-retry3.json`，不是文件名含 final 但实际失败的报告。本次没有重启实例或 Docker，也没有进行真实缺盘启动、生产登录或媒体写入演练。

## 已发现的必须处理项

1. **上传卷物理身份不可直接沿用。** `internal/app/recycle_files_linux.go` 使用 `Dev:Ino`；`upload_runtime.go` 初始化上传根并核对 `.qiku-upload-root.json` 的 identity，`upload_targets.root_identity` 和 `uploads.root_identity` 同样冻结该值。`upload_owner.go` 的会话 marker 还冻结上传根及四个暂存目录身份。跨盘复制必然改变设备/目录 inode，必须停机下验证旧身份、复制对应和内容/元数据后，进行仅限本轮新副本的精确身份重绑定；不允许弱化产品安全校验或只盲改根 marker。
2. **当前有一项 ready 回收记录。** `probe.json` 表明 `recycle_entries` 为 1，不应按历史数量 0 假设。`recycle_entries` 的 parent/bin/payload 身份及 manifest 页身份同样使用物理对象编号。如果记录位置位于迁移子树，须核对旧凭据与实体、逐一校验复制后的内容和元数据后重绑定新身份；位于未迁移媒体根的记录保持原样。不能跳过或删除回收记录，也不能用恢复用户媒体作为验收探针。
3. 直接绑定新宿主位置应同时保留 NAS `/collection` 只读、`/collection/complete` 原读写策略、凭据只读，以及 worker 状态/凭据可写；不能把整个采集根开放给主应用写入。
4. Docker 的自动恢复绕过手工 Compose 部署检查；宿主开机依赖与 UUID guard 必须覆盖 daemon 启动路径。全局 daemon 依赖会影响其他容器的下次启动，必须如实记录，当前不重启 daemon。

## 已读事实

- 本任务 `prd.md`、`inventory.json`、`probe.json`、`check.jsonl`，OCI 存储契约及当前任务指针指向的上下文（仅读取，不切换）。
- 三个源为系统盘真实目录；目标根为空且位于指定 UUID 的 ext4 读写挂载。已有 inventory 是快照，写入和切换前仍须实时重检。
- 当前仅 NAS 与 worker 的 bind 涉及迁移子树；其他 12 个容器应比较 ID、Image、StartedAt 和配置保持。
- 当前 collection_tasks 均 completed/failed、jobs completed、uploads 均终态，不能用此快照替代停机前的活动操作检查及进程退出确认。

## 首版源码复核

- `deploy/compose.oci-storage.yaml` 用长语法明确七项宿主绑定，全部禁止 `create_host_path`，容器内位置与 RO/RW 分层保持；完成区权限使用独立布尔量并要求与原 `COLLECTION_ACCESS_MODE` 一致。
- `scripts/verify_oci_storage.py` 先验证真实挂载 UUID/ext4/rw、规范非链接真实根和目录所在设备；boot 模式不依赖 Docker，普通模式按数字 UID/GID 检查权限；有效 Compose 必须最后使用存储覆盖且七项来源/权限精确匹配。
- `scripts/deploy_oci.py` 默认只读检查，`--apply` 才更新 NAS；worker 必须明确加入。执行前重新检查，不拉取、不构建、不更新依赖，健康/业务验收另行进行。
- Docker drop-in 对 daemon 全局添加数据挂载依赖及不调用 Docker 的启动前身份检查，不覆盖原 `ExecStartPre`；文档明确其他容器下次 daemon 启动也依赖该盘，当前不重启。
- `.dockerignore` 已补采集、上传、引擎、socket运行目录及迁移备份排除。该规则只保护 Docker 构建上下文，不能代替源码包白名单，文档有明确区分。
- 父代理迁移首版的 `precopy` 仅在线复制，不删除原源；固定实例/UUID、跨卷、源目录 inode、初始目标为空、受影响容器仅两项、容量余量及一次三根 rsync 的硬链接保护符合预同步门槛。此阶段副本不具备数据库一致性声明。
- 已向父代理反馈目标/源嵌套挂载重检和 Python 3.8 条件表达式分支的路径校验精度；切换逻辑尚待物理身份模块补全后复核。

本地只读验证已对 `verify_oci_storage.py`、`deploy_oci.py`、迁移脚本执行 Python 3.8 AST 及内存 compile，通过；未导入远端入口，未生成 pycache。实施者报告另有 12 项隔离守护断言：真实挂载正例、错误 UUID、仅目录无挂载、七项绑定、旧来源拒绝、完成区权限冲突，以及 Compose 2.35 的 `bind:{}` 默认 false 与 true/缺失/非对象/非 bind 等拒绝边界；没有对应持久测试报告，按该报告范围记录，不称为生产缺盘测试。

## 身份模块稳定版复核

已审 `research/identity-rebind.py` 稳定版：

- Linux Dev/Ino 十六进制格式与产品源码一致，回收 parent、同级 `.qiku-recycle-bin`、随机 token 路径与产品一致，文件长度和 mtime 使用纳秒；仅 ready 回收、终态上传可进入计划。
- 三根原新副本全树的结构、权限、属主、mtime、xattr、完整文件字节和范围内硬链接图必须完全一致，再比较 schema13、DDL 和全部表行。迁移范围外的硬链接或特殊文件保守拒绝。
- 只允许更新上传 root identity、回收 parent/bin/payload/manifest identity；旧身份必须与当前旧对象匹配，新对象必须是复制等价对象。已发布 prepared 缺失时，精确映射为其固定 complete/contentType/id 成品目录，不能猜测目录。
- 计划 hash 绑定全树摘要、全库事实及精确更新；apply 必须在日志模式、SQL 和 marker 写入之前匹配 `--expected-plan`。写锁取得后再次核对全部原数据库事实，避免仅提交后才发现计划不同。
- marker 替换保留属主、权限、xattr/ACL、文件 mtime 和父目录 mtime；失败回滚识别原/新明确字节，不覆盖未知正文。事务内与提交后全库差异都必须等于白名单计划，旧数据库文件及 marker 字节保持。
- 模块只写已复制的新数据，旧数据只读；没有改变普通产品的身份门禁。跨进程崩溃的恢复仍须在写入方停止时分析现场，不能由镜像回退覆盖数据库。
- 原 schema13 数据库为 WAL 模式，正常停机后 WAL/SHM 均消失时，现代 SQLite 在只读 bind 中使用普通 `mode=ro` 会因创建 sidecar 失败。已复核后续兼容修正：必须双端明确无 WAL/SHM 才用 immutable 读取静止库；apply 初期仍只读，计划匹配后才关闭目标只读连接、以 rw 重开并切换日志模式。不能对恢复后的活动 WAL 库使用 immutable 忽略真实事务。

新增独立只读运行时核对脚本 `research/identity-runtime-audit.py`，已通过 Python 3.8 AST/内存 compile。它按恢复后的 `/state`、`/collection`、`/uploads` 只读绑定核对上传根/表/暂存身份、适用 ready 回收实体及页元数据，并以 UID/GID1000 只读验证遍历和 marker 读取，不创建上传、不恢复或删除媒体。父代理实际执行已通过，结果在 `acceptance-retry3.json`，执行源码 SHA256 与本审计脚本一致。

## 已阅实际阶段

- `precopy.json` 实际完成在线约 6.21 GB 预复制，保留源目录且未停止服务；不将其称为一致性数据库备份。
- 原 `stage.json` 的 Compose false 省略兼容失败保留；父代理严格比较完整有效 Compose，仅将七项 bind 宿主源与禁止创建目录的规范化语义作为预期变化，不放宽读写边界。
- 初次 `quiesce.json` 在容器 mount 数组顺序变化的完整基线比较处停止，未执行 stop；后续只对 mounts 按 Destination 排序，不改变字段比较。
- `quiesce-retry.json` 确实停止 NAS 和 worker、最终 rsync/checksum 无差异，然后在只读 SQLite sidecar 初始化失败处停止，尚未切换软链、环境或数据库身份。`database_probe.json`、`database-probe-detail.json` 的业务结果为 `passed=false`，不能因外层诊断阶段 `ok=true` 记为通过；后续 `database-probe-immutable.json` 是满足无 WAL/SHM 事实后的成功只读诊断。
- 以上失败均保留原报告，不改写为后续成功。最终静止、计划、apply、切换和恢复验收仍需单独证据。
- `quiesce-final.json` 已成功：两个写入方停止、143 份终态 worker 操作、最终全量 checksum 无差异，schema13 的 44 张非内部表在重绑定前完整一致，完整性/外键均通过；所有命令退出码为零。
- `identity-dry.json` 已独立用断言核对：`applied=false`，28,906 树对象等价，原库及 marker 未变；45 张表（含 `sqlite_sequence`）的实际 after 精确等于 before，所有表行数/结构不变。预计仅 `recycle_entries`、`upload_targets`、`uploads` 三表的白名单身份变化，masked 前后相同；涉及 1 上传根、2 目标、13 上传、1 暂存 marker、1 ready 回收及 33 页。审阅计划摘要为 `58d462c005d6fd539d74f879c2a0f38cbfce78df1c7676ba1df19581c967968e`。
- `identity-apply.json` 已独立用断言核对：实际应用的计划摘要、前置全树摘要、完整 before 数据库和类别计数均与 dry 相同，actualAfter 精确等于 dry 的 expectedAfter。41 个身份映射及 2 个 marker 按计划变更；masked 全库、schema 与全部行数不变，旧数据库字节和旧 marker 未改，所有命令退出码为零。
- `cutover.json` 与 `verify.json` 已按实际执行脚本核对：三个兼容链接精确指向新根，原源保留在受限 `.runtime/ops/adun003-nas-data-migration/originals`；有效覆盖最后生效且 7 bind 检查通过。两目标使用原镜像，环境/命令/用户/端口/网络/重启策略保持，NAS healthy。逐 bind 在容器进程根下 stat 的 Dev/Ino 与新盘实体一致，原 RO/RW 边界保持；其余 12 容器与完整原基线相同。143 个 worker 操作逐文件完整 JSON 仅 `operation.updatedAt` 位于重启窗口内变化，原副本字节摘要保持。
- `acceptance.json` 首轮退出码 1：子命令 `verify_origin.py` 未完成，没有最终报告；虽前序检查已执行，不从中间流程推断运行时或公网最终验收已通过。该失败证据保留，后续成功须独立报告。
- apply 远端成功后，本地收集器因后续 verify 编辑触发源 hash 守护。`identity-apply.json` 保留 `collectionNote`，从受限服务器读取原始成功报告而非重跑 apply；其原执行源码摘要 `8103e4bd…` 与后续切换的 `896a39f8…` 不相同，未冒称当前源相同。完整 dry/apply 计划与数据库事实已独立交叉断言通过。
- `acceptance-final.json`、`acceptance-retry2.json` 亦为失败，连同首轮报告保留：宿主 Python3.8 注解求值、默认 urllib UA 收到 Cloudflare 403 非 JSON、严格 HTML 对比发现单一 Cloudflare Analytics 注入，分别有明确诊断。最终没有跳过 Origin 原断言，仅对执行器延迟注解并使用明确验收 UA；页面比较仅移除一个固定 Cloudflare beacon 及标签间空白，JS/CSS 仍逐字节匹配本机源站。
- **`acceptance-retry3.json` 最终通过，已独立断言源码摘要和结果。** 活动 SQLite 使用普通 `mode=ro` 事务读取真实 WAL，上传 1 根/2 目标/13 行/1 会话以及 1 条 ready 回收的 33 页身份和元数据正确；UID/GID1000 可遍历读取。schema13、完整性/外键通过，22 张关键业务表与 apply 预期 after 完全一致。三域名 HTTPS health200、匿名受保护 API401、每域32条 Origin 断言全部通过；两容器双通道共21条结构化日志无 ERROR。安装后的 Docker mount Requires/After 与启动前 guard 及当前 `--boot` 检查通过，不作为重启验收。
- `completion-check.json` 的八份证据摘要已独立重算匹配；生产暂存六份维护文件与本地规范化文本 SHA256 匹配。最终 acceptance 执行源码 `2811d8ed…`、运行时审计 `cf487358…` 与当前文件匹配。`privacy-check.json` 记录2026份文本及暂存项无真实私有连接命中，本地私有记录受忽略且未跟踪；未复制私密正文。`summary.md` 已保留实际交付、长期决策、失败与边界、证据路径及后续部署/回退规则，现有存储 spec 已同步。

## worker 恢复时的预期持久变化

经 codegraph 读取实际源码，`internal/collectionworker/service.go:197` 的启动恢复对每份 JSON 无条件调用 `saveLocked`，而 `:625` 中该方法设置 `Operation.UpdatedAt` 为当前 RFC3339Nano 并重新序列化。因此恢复后不能以整份文件字节相同作为验收条件；保留停机前字节基线和失败记录，再逐文件、逐字段证明仅 `operation.updatedAt` 在本轮 worker 启动时间窗口内变化，其余所有 JSON 字段及文件集合必须保持。该规则不能扩大为忽略所有时间戳。启动只会额外恢复 running/canceling/publishing 等非终态，本轮静止守护已拒绝它们；scheduler 只调度 queued，同样被拒绝。实例身份文件、令牌及设置不属于这一允许变化。

另有三个独立本地行为断言已通过：默认 `deploy_oci.py` 只执行存储和 Compose 检查、不得启动 subprocess 更新，`applied=false` 且只选 NAS；覆盖文件非末尾、覆盖完全缺失两个场景均拒绝。测试通过内存导入/替身和仓库 `.runtime/` 下自动清理的临时环境文件进行，未生成测试源码或改生产配置。

## 复核与验证清单

- [x] 迁移脚本的精确实例、挂载 UUID、源/目标路径、权限和失败停止守护。
- [x] 所有写入方静止、最终同步校验与重绑定前一致数据库；恢复后关键业务、私密身份与既有设置保持。
- [x] 上传及适用回收记录的离线物理身份重绑定与业务不变量证明，运行时身份审计通过。
- [x] 软链接切换、独立回退副本和不会回写旧数据库的失败处理。
- [x] Compose 只改变预期直接宿主绑定，两个目标服务镜像及容器内部路径保持。
- [x] 版本控制中的部署入口、构建排除规则和宿主启动依赖，实际安装依赖与当前 guard 通过。
- [x] 实际迁移、服务重建、挂载/权限/HTTPS与其他服务保持的证据。
- [x] Python 3.8 AST/内存编译、必要隔离行为验证和隐私结果。

没有新增单元测试源码。已进行运维脚本 Python 3.8 AST/内存 compile 及上述独立行为断言；当前无产品源码变更，未运行产品 lint/type-check，不将运维脚本语法验证写成完整产品回归。

## Findings (fixed)

- 上传与回收物理身份在跨盘后不可沿用：一次性模块以完整静止副本及精确计划重绑定，产品正常门禁保持；已通过实际 dry/apply 与运行态验证。
- 首版验收误将 worker 启动更新时间当作字节丢失：按实际产品源码改为只允许 `operation.updatedAt` 位于本轮启动窗口，其他全字段和旧字节保持，143份逐文件通过。
- 静止 WAL 库只读、Compose false 省略、挂载数组顺序、验收 Python/UA/Analytics 兼容问题均已按具体事实修正；失败报告保留，没有弱化业务或权限断言。

## Findings (not fixed)

无剩余阻断。原系统盘副本按要求保留，清理需单独决定；实例/Docker重启、真实缺盘启动及故障回退未演练，均明确记录为范围边界。

## Verification

- Lint：适用脚本语法与差异空白检查通过；未改产品代码，不宣称运行产品 lint。
- TypeCheck：未改 Go/TypeScript；Python3.8 AST/内存 compile 通过，不宣称静态类型工具结果。
- Tests：默认只检查、缺失/顺序错误覆盖等独立行为断言通过；实际静止同步、身份计划/apply、7绑定、143操作、22业务表、12非目标容器、三域名共96条 Origin 及只读运行态审计通过。
