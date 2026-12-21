# Research: NAS 数据卷迁移对后续部署的影响

- Query: 将生产 `collection`、`data`、`uploads` 迁至 `/mnt/data/nas_data/` 并保留原位置软链接后，部署、容器启动、构建、备份、上传与回收安全身份如何保持兼容。
- Scope: internal，辅以官方文档入口；仅本地只读检索和报告写入，没有执行 SSH、OCI 或生产变更。
- Date: 2026-12-14（客户端 Asia/Shanghai；远端证据若为其他日期，保留其原始时间）。

## Findings

### 范围与资料

当前 `.trellis/.current-task` 指向另一任务；本报告遵循父代理指定目录，不改动该指针。真实 SSH 连接值不读取、不记录；运维入口只称 `ssh instabox`，本地记录为 `.trellis/local/instabox-connection.md`。

| 文件 | 用途与关键位置 |
|---|---|
| `compose.yaml:15` | 基础 `/data`、`/uploads` 使用 Docker 命名卷，不能直接当作 OCI 实际宿主绑定。 |
| `compose.collection.yaml:7` | 主应用 `/collection` 只读；`:9` 仅完成子树受权限开关控制；`:11` 凭据只读。 |
| `compose.collection.yaml:40` | worker 获取根及凭据根可写；容器内固定 `/collection`、`/run/nas-collection`。 |
| `compose.uploads.yaml:7` | 只有上传目录存在通用 `UPLOAD_PATH` 覆盖，无法单独覆盖全部本轮数据。 |
| `deploy/compose.instabox.yaml:9` | 该已受跟踪覆盖固定另一宿主目录，不应为了 OCI 改掉 Instabox 的路径。 |
| `.dockerignore:7` | 已排除 `data`、`media`，但当前未排除 `uploads`、`collection` 等运行目录。 |
| `.gitignore:7` | 同样只有 `data/`、`media/` 等，缺运行上传及采集目录的专门排除。 |
| `.runtime/deploy/comic-cancel/ops.py:19` | 当前一次性部署工具固定生产根并从 `.env` 渲染最终 Compose；不是受跟踪的维护入口。 |
| `.runtime/deploy/comic-cancel/rollout.py:39` | 实际镜像宿主覆盖是 `deploy/compose.host.yaml`；`:46` 从 `.env` 读取 `COMPOSE_FILE` 顺序。 |
| `.runtime/deploy/comic-cancel/rollout.py:102` | 旧备份逐项 `tarfile.add`，默认不解引用顶层软链接，迁移后不能直接复用为完整数据备份。 |
| `.runtime/deploy/comic-cancel/stage-release.py:30` | 源码归档只接受白名单普通文件、独立暂存目录和 SHA；没有把源码归档直接解压到活跃运行数据根。 |
| `.runtime/deploy/comic-cancel/freeze.py:16` | 冻结 Git 受跟踪源码，而非递归上传整个部署根；这一边界应继续保持。 |
| `internal/app/upload_runtime.go:73` | 上传根检查完整祖先链，不能直接给原生进程配置带软链接的上传路径。 |
| `internal/app/upload_runtime.go:160` | 上传根持久绑定 `dev:inode`；跨盘复制后必须处理已验证的身份迁移。 |
| `internal/app/upload_owner.go:14` | 会话归属 marker 冻结上传根及四个目录身份，不能仅重写根标记。 |
| `internal/app/recycle_files_linux.go:10` | 文件身份为真实设备与 inode；`:23` 同卷不覆盖 rename，不自动复制。 |
| `internal/collectionworker/service.go:132` | worker 会创建根，随后要求 EvalSymlinks 后仍是原路径；容器内映射路径需保持不变。 |

已使用 codegraph MCP 的 `codegraph_explore` 先查部署和上传身份，再用 `rg` 定位配置与精确源码。部分广义 codegraph 查询返回很多无关 symbol，因此本报告以具体文件实际源码为准。

### 推荐的部署结构

**长期以显式新宿主路径为容器绑定源；原软链接仅供旧运维路径兼容。** 容器内 `/data`、`/uploads`、`/collection`、`/collection/complete`、`/run/nas-collection` 全部保持原值，不改数据库库路径、既有来源路径或 API 配置。

父代理提供的本轮实际 `inventory.json` 已说明仅主应用、worker 两个容器引用三个迁移目录；其他 12 个容器不在本轮目标内。新宿主映射应为：

| 宿主新源（相对 `/mnt/data/nas_data`） | 容器目标 | 访问方式 |
|---|---|---|
| `data` | NAS `/data` | RW |
| `uploads` | NAS `/uploads` | RW |
| `collection/data` | NAS `/collection` | RO |
| `collection/data/complete` | NAS `/collection/complete` | 按已有 `COLLECTION_ACCESS_MODE` 保持；当前实例 RW |
| `collection/secrets` | NAS `/run/nas-collection` | RO |
| `collection/data` | worker `/collection` | RW |
| `collection/secrets` | worker `/run/nas-collection` | RW |

最小可维护变更：新增受跟踪 `deploy/compose.oci-storage.yaml`，只覆盖上述两服务的精确挂载目标，在生产既有 `COMPOSE_FILE` 的宿主/HTTPS 覆盖之后追加。用必填 `NAS_HOST_DATA_ROOT` 参数显式指向 `/mnt/data/nas_data`；可采用每项长格式 bind 并设 `create_host_path: false`。不在此覆盖固定镜像标签，不覆写无关媒体、引擎、网络、端口或环境；生产镜像身份仍由既有宿主覆盖控制。

与仅依赖软链接相比，显式源便于 `docker inspect` 直接审阅，也减少部署工具对链接处理方式的依赖；但两者均不能保留跨盘文件 inode，下一节的身份迁移仍是必要工作。

### 必须处理的持久身份

#### 上传根和会话

`internal/app/upload_runtime.go:160-174` 通过真实句柄取得身份并要求 `.qiku-upload-root.json` 中的 version/identity 匹配。`upload_api.go:91-95` 在既有目标使用时比较 `upload_targets.root_identity`；`:181` 在新会话前再次核对。`uploads.root_identity` 随每个会话冻结（`:200-206`、`upload_models.go:70-71`）。

`upload_owner.go:54-68` 的 `.qiku-upload-session.json` 同时冻结 `root` 和会话根、`parts`、`receiving`、`prepared` 四个目录的真实身份；`:88-124` 每次写入、整理、清理前重新核对。迁移仅改 root marker 或数据库任一处都会造成另一处拒绝。

一次性迁移应在两个服务停止、源端无写入、完整内容/元数据比对成立后，对原始身份逐一核验，再将目标副本中必要 marker 与数据库记录精准重绑定为新目录身份，保留原版本和审计映射。不能给产品加“身份不符自动接管”、忽略 marker、批量重新生成会话或创建新上传根来绕过检查。已经整体发布后缺少 prepared 的情况必须按原状态机原规则处理，不凭目录缺失猜测成功。

#### 回收记录

`recycle.go:43` 保存 `parent_identity`、`bin_identity`、`payload_identity`，`recycle_manifest.go:12` 的页 manifest 也保存每页身份，`recycle_cleanup.go:46,100,135,150` 分别核对。父代理的最新只读探针不是历史 0 条，而是 **1 条 ready 回收记录**；需以其实际 `library_path` 判定是否属于迁移的宿主映射范围。

对需要迁移的 ready 记录，必须先核验源 parent/bin/payload 与 manifest 的完整身份、字节、size、mtime，再在目标副本同一事务内只更新其允许的身份字段，保留业务 ID、相对路径、token、状态、期限、removed 事实和其他记录。不能将其误判为空回收站，也不能用移动真实用户媒体来测试。unknown、moving、restoring、purging 或不符合原清单的事实应阻断并分析。

#### 其他身份边界

worker `service.go:132-155` 的 root canonical 检查、进程独占锁在当前容器内 `/collection` 下重新建立；保持内部路径即可，不能把 `/collection` 改为带链接路径。备份根 marker 的持久归属主要绑定 store_id（`backup_root.go:464-468`），而 root/lock 句柄身份在租约期间持有，不等同于上传的跨进程 dev/inode marker；仍需现场确认备份配置与数据覆盖范围，不能根据此研究假设所有备份根都受本轮迁移影响。

### 备份、源码发布与回退

Python `tarfile.open(...,'w:gz')` 默认 `dereference=False`。旧临时 `rollout.py:102-105` 对 `ROOT/'data'` 调用 `archive.add(..., recursive=True)`，迁移后可能只收录顶层链接，而非 SQLite 和缓存正文；归档成功不是完整备份证明。受跟踪的后续部署入口应使用预检绑定的新真实数据路径，或逐项受限解引用，只允许既定三条兼容链接落在核验 UUID 的数据卷内，不能全局跟随任意链接。

数据库必须在停止 NAS 后复制 DB/WAL/SHM 完整静止事实并校验，或走项目现有 SQLite 一致快照机制；复制活跃库主文件不成立。回退镜像/源码不代表恢复旧数据，存储切换后有新写入时不能自动回指旧原目录造成丢失。

源码归档仅含受跟踪白名单普通源码，独立暂存并校验摘要；禁止 `tar -x` 直接覆盖部署根的 `data`、`collection`、`uploads` 或同步时用删除选项移除兼容链接。未来代码如确实出现同名顶层受跟踪路径必须显式拒绝/区分。旧一次性部署材料可保留为历史证据，但不能作为唯一长期修复。

### 开机恢复与缺盘保护

当前 Compose `restart: unless-stopped`（基础 `compose.yaml:10`、worker `compose.collection.yaml:39`）由 Docker daemon 自动恢复，可能绕过人工部署包装脚本。仅设置 fstab `_netdev,nofail` 不保证 Docker 在盘挂载以后启动；`create_host_path: false` 只拒绝缺目录，不能独自阻止缺盘时已有同名 stub 目录被当作有效源。

必须在开机启动链核对真实挂载 UUID。两个可行边界：

1. 最小宿主更改：Docker.service 的 drop-in 使用 `RequiresMountsFor=/mnt/data/nas_data` 并 `ExecStartPre` 运行存储检查，安装后只 daemon-reload、不重启当前 Docker。代价是此盘缺失时所有 Docker 容器开机启动都会被阻挡，SSH 和系统本身仍可启动；不能描述成仅影响两容器。
2. 更细粒度：由专用 NAS systemd 服务依赖数据盘启动两容器，移除它们由 daemon 自行启动的 restart policy；其他容器不依赖该数据盘。但它改变既有手动 stop、自动重启和故障恢复语义，需要额外实现与验收，不宜隐式替换。

父代理应在 PRD 明确选择和范围，不以静态 enabled 状态声称已经通过整机重启。之前数据卷任务的 `research/iscsi-mount.md` 已核实 `open-iscsi.service` 的 stop 会卸载并登出，不能用 restart 模拟启动验收。

### 构建与版本控制排除

`.dockerignore` 及 `.gitignore` 应补充明确的顶层运行目录 `uploads`、`collection`（如适用，当前宿主还有 `engines`、`run` 等也应核对但不泛化忽略源码名），避免运维者直接在生产根构建或误加入上传数据与采集私密文件。已忽略目录不等于删除或移动内容；不执行 Docker prune、卷删除或递归权限修正。

### 建议验证

- Compose 渲染：基础、collection、现有生产覆盖再叠新存储覆盖；除两个服务上述挂载源和 `create_host_path` 外，其余镜像、环境、端口、网络、权限语义逐项一致。验证默认 RO 与显式 RW 的 complete 子树。
- 预检失败路径：错误 UUID、数据盘未挂载、同名根盘 stub、缺失目录、错误软链接、异常路径/别名、错误 mount 源均须拒绝，不能 mkdir 接管。
- 独立本地 Linux/Docker 夹具：旧目录复制到新盘/目录并换绑，校验 marker/两表/会话四目录与 ready 回收 manifest 的精准更新，不关闭产品 fail-closed。
- 源码和备份：以链接夹具证明源码发布不覆盖链接、备份归档含实际 DB 及数据文件而非仅顶层链接。不能把 `archive.add` 返回当成功备份依据。
- 生产切换：只停止/重建两个受影响服务；两者 images/二进制保持，其他 12 容器 ID/StartedAt/配置不变。校验旧路径精确软链、新路径在目标卷、原数据库业务事实仅允许已计划身份映射变化。
- 实际 NAS 上传能力、worker 认证能力、健康及三域名资源检查；只用本轮自有临时文件做读写/rename 探针，不能移动用户媒体或创建真实下载。
- 开机链：检查生成依赖/实际 UUID 守护/服务单元，记录未执行重启与缺盘测试，不重启 Docker 或 iSCSI 进行无授权演练。

### 相关规范

- `.trellis/spec/backend/oci-storage-contract.md`：精确卷身份、UUID、缺盘行为和未重启边界。
- `.trellis/spec/backend/upload-contract.md:35`：上传根稳定身份、隔离、同卷 staging/complete。
- `.trellis/spec/backend/recycle-contract.md:28` 及 scoped collection write 场景：真实身份、同卷不覆盖移动、父 RO/完成子树受控 RW。
- `.trellis/spec/backend/backup-contract.md`、`backup-publish-contract.md`：一致性快照与严格归属，不能递归追随任意链接。
- `.trellis/spec/guides/private-connection-records-guide.md`：私有连接不得进入归档、日志、研究或提交内容。

## Caveats / Not Found

- 本研究未执行 SSH/OCI；实例现状来自父代理实际 inventory/probe，研究本身不作为生产验收。尚未检查后续实现文件或迁移结果。
- 没有发现受跟踪的 OCI 专用部署覆盖或升级入口；`deploy/compose.instabox.yaml` 属另一宿主。当前 OCI `deploy/compose.host.yaml` 的存在来自旧运维源码与父代理现场信息，其完整私有配置未读取。
- 可用工具清单没有 web 搜索接口；尝试只读 HTTPS 获取 Docker 官方 Compose/bind/restart 文档时连接被重置，未得到可引用正文。因此不把下列官方入口记为本轮已成功获取依据：`https://docs.docker.com/reference/compose-file/services/`、`https://docs.docker.com/engine/storage/bind-mounts/`、`https://docs.docker.com/engine/containers/start-containers-automatically/`。实现仍需在实际 Docker Compose 版本渲染验证长格式参数。
- 一次代理 HTTP 兜底命令因本地 PowerShell 引号嵌套语法失败，没有产生文档证据，也没有执行远端操作。未修改用户代理设置或安装软件。
- 初始讨论引用历史回收计数 0；父代理最新探针已明确 1 条 ready，本报告已按新事实修正，实际迁移仍需逐项处理其范围与完整身份。

## 实现交接补充

- 实现代理已产出 `deploy/compose.oci-storage.yaml`，实际参数名为 `NAS_STORAGE_ROOT`（替代研究初始建议名），并以 `OCI_COLLECTION_COMPLETE_READ_ONLY` 布尔项控制长格式的 `read_only`，要求与已有 `COLLECTION_ACCESS_MODE=ro|rw` 一致；本实例既有 RW 应使用 false。
- 配套受跟踪入口为 `scripts/verify_oci_storage.py`、`scripts/deploy_oci.py`，宿主启动 drop-in 为 `deploy/systemd/docker-oci-storage.conf`，维护说明 `docs/oci-storage-deployment.md`。研究未将这些刚生成文件视为已完成生产验收，最终须父代理渲染及实际验证。
- 上传状态实际为 published6、cancelled1、expired5、failed1。failed 会在启动 `reconcileUploadParts` 中再次核对会话身份，不能因无活动传输就不迁移其 staging marker。
- 一次性转换模块 `research/identity-rebind.py` 已生成（不属于产品运行代码）；默认 dry-run，apply 必须传入 dry-run 的 `--expected-plan`。计划摘要绑定全树 manifest、全数据库事实和每条精确身份更新，写前比较。所有原 marker 验证后才原子替换，保留 owner/mode/xattrs/mtime/父mtime；目标事务可回滚，原副本只读。它不会降低正常产品的稳定身份检查。
- `research/identity-rebind-validation.json` 保留本地 10 组隔离断言与明确模拟边界。生成的两个临时夹具源码已删除；模块保留用于本次受审转换，不属于待删除单元测试。实际可信 worker 镜像中的现代 SQLite 与全量生产副本 dry/apply 仍由父代理独立完成。
