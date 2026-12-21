# OCI 数据盘部署与维护

ADUN003 的 NAS 持久数据使用 `/mnt/data/nas_data`，后续容器直接绑定真实数据路径。原 `/opt/nas-content-manager/collection`、`data`、`uploads` 软链接只保留给运维兼容，不作为 Compose 的宿主来源。容器内 `/data`、`/uploads`、`/collection` 路径、数据库中的媒体库路径和业务记录 ID 保持；跨卷复制会改变物理设备号与 inode，必须按下述迁移规则重绑定相关持久身份。

| 新宿主路径 | 容器路径 | 权限 |
|---|---|---|
| `/mnt/data/nas_data/data` | NAS `/data` | 读写，保持原 UID/GID |
| `/mnt/data/nas_data/uploads` | NAS `/uploads` | 读写，staging 和 complete 仍同卷 |
| `/mnt/data/nas_data/collection/data` | NAS `/collection` | 只读 |
| `/mnt/data/nas_data/collection/data/complete` | NAS `/collection/complete` | 沿用原已授权完成区读写设置 |
| `/mnt/data/nas_data/collection/secrets` | NAS `/run/nas-collection` | 只读 |
| `/mnt/data/nas_data/collection/data` | worker `/collection` | 读写 |
| `/mnt/data/nas_data/collection/secrets` | worker `/run/nas-collection` | 读写 |

本次只迁移上述三目录。引擎、普通媒体、Docker 镜像层、其他命名卷及 n8n 沿用原位置。回收目录仍位于各媒体根同卷；不要为利用数据盘另行把回收目录拆到其他文件系统。上传分片与成品保持在同一个上传挂载内。

## 跨卷身份迁移

不能把 rsync 字节一致或数据库完整性通过等同于业务迁移完成。上传根标记、上传目标与会话，以及回收站记录可能持久保存物理 `Dev:Ino`；复制到另一文件系统后，即使容器路径完全不变，这些值也会改变。

迁移必须在 NAS 和采集执行端均停止、全部相关写入方退出时，核对每项旧物理身份与已验收旧目录一致，再把已精确关联到新目录的身份一次性离线重绑定。保留记录 ID、业务路径、内容摘要和权限；只更新能证明属于本轮复制的物理身份。遇到不匹配、缺失、未知状态或其他卷记录时停止分析，不能清空标记、删除会话、重建上传根或放宽产品的正常身份守护来绕过。一次性迁移结果须保留逐类数量与前后摘要证据；正常版本部署不重复执行重绑定。

## 生产配置

保留实例既有 `.env` 和 Compose 文件顺序，仅在 `COMPOSE_FILE` 最后追加 `deploy/compose.oci-storage.yaml`，勿用示例覆盖私密配置或镜像标签。Linux 既有文件列表通常以冒号分隔；若设置 `COMPOSE_PATH_SEPARATOR`，按它的值追加。

```dotenv
# 已挂载数据盘的真实业务根，不使用旧位置软链接。
NAS_STORAGE_ROOT=/mnt/data/nas_data
# 原完成区权限为 rw；仅该子树允许 NAS 回收和恢复写入。
COLLECTION_ACCESS_MODE=rw
# 长语法 read_only 需要布尔值，false 必须与上一项 rw 保持一致；只读部署用 ro/true。
OCI_COLLECTION_COMPLETE_READ_ONLY=false
```

覆盖文件使用长语法 `bind.create_host_path: false`。缺少目录时 Docker 应失败，不能自动初始化空业务目录。Compose 2.35 的规范化 JSON 可省略值为 false 的字段而保留 `bind: {}`；守护按这个等价表示核对，并继续拒绝短语法产生的 `create_host_path: true`、缺少 bind 对象或非 bind 类型。

部署守护同时要求数据盘为可写 ext4、实际挂载 UUID 等于 `d57e6611-b8e4-4ed7-afbf-cdb5e07195c5`、新子目录真实位于该卷、旧位置若存在必须是精确软链接，并检查 UID/GID 1000 的既有访问权限。UUID 使用脚本的本实例默认值或显式 `--expected-uuid` 参数；脚本不会自动读取 `NAS_STORAGE_UUID` 环境变量，不能只修改该变量便更换预期卷。若迁移到另一实例，须同步更新调用参数和 Docker 开机检查中的固定 UUID，再重新验收。

## 后续发布

通过 `ssh instabox` 进入实例部署根；真实 SSH 连接值仅保存在被忽略的 `.trellis/local/instabox-connection.md`。部署源码只能包含审阅过的源码清单，禁止覆盖或删除 `data`、`uploads`、`collection`、`engines`、`run`、`media`、`.env`、`.runtime`、任何迁移回退目录和卷内容，也禁止跟随软链接打包。`.dockerignore` 只保护 Docker 构建上下文，不能替代 tar/rsync 源码发布白名单。

```sh
# 只读检查卷身份和最终七项显式绑定；失败时不构建、不重建容器。
python3 -B scripts/project_env.py -- python3 -B scripts/deploy_oci.py
# 明确更新已有本地 NAS 镜像；不拉取、不构建，且不更新依赖服务。
python3 -B scripts/project_env.py -- python3 -B scripts/deploy_oci.py --apply
# 仅在本次发布同时需要更新 worker 时明确添加此参数。
python3 -B scripts/project_env.py -- python3 -B scripts/deploy_oci.py --apply --include-worker
```

需要新镜像时，先通过检查，再按当前源码冻结、候选验证及镜像身份流程构建**本次需要更新的服务**，在受保护配置中指定已验证标签后运行上述发布入口。入口不替代数据库迁移预检、静止一致备份、候选回归或发布后健康/HTTPS验收，也不宣称容器启动即业务恢复。不要直接运行无服务限制的 `docker compose up --build`，避免无意更新其他服务。

## 宿主开机

迁移后安装 `deploy/systemd/docker-oci-storage.conf` 为 `/etc/systemd/system/docker.service.d/oci-storage.conf`，配置变更前保留原文件并执行 `systemctl daemon-reload`。不要为验证而重启 Docker 或 iSCSI；iSCSI 服务停止动作可能卸载并注销正在使用的数据卷。

此 drop-in 通过 `RequiresMountsFor=/mnt/data/nas_data` 让 Docker 等待数据盘，并在 daemon 自动恢复容器之前执行不依赖 Docker 的 UUID 检查。它追加 `ExecStartPre`，不清空系统已有检查。**这是 daemon 全局启动依赖，下一次 Docker 启动时其他容器也等待该盘**；当前部署仅 reload，不中断这些服务。

fstab 的 `nofail` 允许系统自身在缺盘时继续启动；Docker 的独立严格依赖允许系统起来但拒绝启动业务空库。设备 30 秒等待不等于整机或 iSCSI 登录总耗时。已安装依赖和当前挂载正确不能代替实际重启或真实缺盘开机验收；本次不执行这些操作。

## 回退和保护

迁移前旧目录保留为独立回退副本，因此验收完成不会自动释放系统盘空间。不得在发布包解压、构建清理或一般回退时删除它们。需要清理时先核对新盘备份、实际业务运行位置和副本身份，再单独安排。

回退镜像继续使用新数据位置和显式覆盖；不能撤销覆盖让旧 Compose 把软链接或空目录当新状态。若必须回退存储，先停止全部相关写入方并评估上线后新写入，按最新一致数据反向同步、校验，再切换源路径、软链接和启动守护。保留新旧数据库，禁止自动用历史数据库覆盖已产生的新业务。取消 Docker 全局挂载依赖必须与存储回退一起审阅，不得只删除 guard 以绕过缺盘错误。

## 备份来源与一致性

旧的临时发布脚本若对 `/opt/nas-content-manager/data` 直接执行 `tar.add(..., recursive=True)`，默认可能只保存软链接本身，不能再当作数据库备份使用。备份前先执行存储守护，解析并核对来源确为 `/mnt/data/nas_data/data` 且在预期 UUID 上，再以已验证的真实目录为归档源；归档成员应是目录内容，不能仅有一个指向数据盘的链接。不要用无范围限制的全局跟随软链接选项，以免把其他指向外部的路径、令牌或媒体意外纳入。

整目录备份必须先停止 NAS、采集执行端和其他写入方，确认进程退出，再一起保存 SQLite 主文件及存在的 WAL/SHM 和所需私密引用；不能复制活跃主文件后把它称为一致快照。可以复用应用既有经过验证的数据库快照机制做数据库单独备份，但它不包括采集令牌、上传原件、媒体或 worker 状态。回退副本和备份均为私密数据，只留在受限运行目录，不进入源码包或构建上下文。
