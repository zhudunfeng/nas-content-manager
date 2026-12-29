# OCI 数据盘部署与维护

ADUN003 的 NAS 持久数据使用 `/mnt/data/nas_data`，后续容器直接绑定真实数据路径。原 `/opt/nas-content-manager/collection`、`data`、`uploads` 软链接只保留给运维兼容，不作为 Compose 的宿主来源。容器内 `/data`、`/uploads`、`/collection` 路径、数据库中的媒体库路径和业务记录 ID 保持；跨卷复制会改变物理设备号与 inode，必须按下述迁移规则重绑定相关持久身份。

| 新宿主路径 | 容器路径 | 权限 |
|---|---|---|
| `/mnt/data/nas_data/media` | NAS `/media` | 直接绑定，默认只读 |
| `/mnt/data/nas_data/data` | NAS `/data` | 读写，保持原 UID/GID |
| `/mnt/data/nas_data/uploads` | NAS `/uploads` | 读写，staging 和 complete 仍同卷 |
| `/mnt/data/nas_data/downloads` | NAS `/downloads` | 直接绑定，默认只读 |
| `/mnt/data/nas_data/downloads`（挂载到旧宿主路径） | 托管组件 `/downloads` | 读写，和 NAS 使用同一目录 |
| `/mnt/data/nas_data/collection-media` | NAS `/collection-media` | 直接只读绑定，仅授权 `library` 子树为媒体根 |
| `/mnt/data/nas_data/collection-media`（挂载到旧宿主路径） | MoviePilot、AutoBangumi、Sonarr、Radarr `/data` | 读写，与 NAS 共享同一目录 |
| `/mnt/data/nas_data/collection/data` | NAS `/collection` | 只读 |
| `/mnt/data/nas_data/collection/data/complete` | NAS `/collection/complete` | 沿用原已授权完成区读写设置 |
| `/mnt/data/nas_data/collection/secrets` | NAS `/run/nas-collection` | 只读 |
| `/mnt/data/nas_data/collection/data` | worker `/collection` | 读写 |
| `/mnt/data/nas_data/collection/secrets` | worker `/run/nas-collection` | 读写 |

引擎配置与状态、Docker 镜像层、其他命名卷及 n8n 沿用原位置。普通媒体放在宿主机 `/mnt/data/nas_data/media`，在 NAS 中仍通过 `/media` 或其子目录登记媒体库。回收目录仍位于各媒体根同卷；不要为利用数据盘另行把回收目录拆到其他文件系统。上传分片与成品保持在同一个上传挂载内。漫画及视频插件的采集下载继续使用 `/collection`。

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
# NAS 的 /downloads 默认只读；只有 DOWNLOAD_ACCESS_MODE=rw 时才设为 false。
OCI_DOWNLOAD_READ_ONLY=true
# NAS 的 /media 默认只读；只有 MEDIA_ACCESS_MODE=rw 时才设为 false，并确认应用账号可写。
OCI_MEDIA_READ_ONLY=true
```

OCI 最后一层覆盖以 `${NAS_STORAGE_ROOT}/media` 为准，基础 Compose 的 `MEDIA_PATH` 不再决定 ADUN003 的媒体挂载。旧宿主 `media` 目录只保留以便回退，不作为新容器的数据来源。

覆盖文件使用长语法 `bind.create_host_path: false`。缺少目录时 Docker 应失败，不能自动初始化空业务目录。Compose 2.35 的规范化 JSON 可省略值为 false 的字段而保留 `bind: {}`；守护按这个等价表示核对，并继续拒绝短语法产生的 `create_host_path: true`、缺少 bind 对象或非 bind 类型。

部署守护同时要求数据盘为可写 ext4、实际挂载 UUID 等于 `d57e6611-b8e4-4ed7-afbf-cdb5e07195c5`、新子目录真实位于该卷、`data`、`uploads`、`collection` 的旧位置若存在必须是精确软链接，并检查 UID/GID 1000 的既有访问权限。托管 `downloads` 与 `collection-media` 的宿主挂载均须存在，且与各自真实根的设备号和 inode 相同。UUID 使用脚本的本实例默认值或显式 `--expected-uuid` 参数；脚本不会自动读取 `NAS_STORAGE_UUID` 环境变量，不能只修改该变量便更换预期卷。若迁移到另一实例，须同步更新调用参数和 Docker 开机检查中的固定 UUID，再重新验收。

## 后续发布

| 接入路径 | OCI 查询位置 | SSH 与发布位置 |
|---|---|---|
| 本机 OCI CLI | 在操作机使用已授权的 OCI CLI 查询实例和主 VNIC | 通过既有 OCI SSH 接入目标实例，在实例部署根构建及发布 |
| Instabox OCI CLI + SSH 跳转 | 通过 `ssh instabox` 在 Instabox 上执行既有 OCI CLI | 从操作机经 Instabox 跳转到目标实例，在实例部署根构建及发布。见 [Instabox 路径操作手册](oci-nas-release-via-instabox.md) |

两条路径进入目标实例后使用同一套存储、迁移与发布检查。部署源码仅包含审阅过的源码清单。发布包排除 `data`、`uploads`、`downloads`、`collection`、`collection-media`、`engines`、`run`、`media`、`.env`、`.runtime`、迁移回退目录及卷内容，且不跟随软链接打包。`.dockerignore` 保护 Docker 构建上下文，源码传输使用独立的白名单。

```sh
# 只读检查卷身份、托管目录绑定和最终显式绑定；失败时不构建、不重建容器。
python3 -B scripts/project_env.py -- python3 -B scripts/deploy_oci.py
# 明确更新已有本地 NAS 镜像；不拉取、不构建，且不更新依赖服务。
python3 -B scripts/project_env.py -- python3 -B scripts/deploy_oci.py --apply
# 仅在本次发布同时需要更新 worker 时明确添加此参数。
python3 -B scripts/project_env.py -- python3 -B scripts/deploy_oci.py --apply --include-worker
```

需要新镜像时，先通过检查，再按当前源码冻结、候选验证及镜像身份流程构建**本次需要更新的服务**，在受保护配置中指定已验证标签后运行上述发布入口。入口不替代数据库迁移预检、静止一致备份、候选回归或发布后健康/HTTPS验收，也不宣称容器启动即业务恢复。不要直接运行无服务限制的 `docker compose up --build`，避免无意更新其他服务。

## 宿主开机

托管助手按照 `ENGINE_HOST_ROOT=/opt/nas-content-manager/engines` 识别现有组件的宿主挂载。将 `deploy/systemd/nas-downloads.mount` 和 `deploy/systemd/nas-collection-media.mount` 安装到 `/etc/systemd/system/`，文件名使用 `systemd-escape --path --suffix=mount <单元的 Where 路径>` 的输出。旧位置是持久绑定挂载，不能替换为软链接或修改 `ENGINE_HOST_ROOT`。

迁移时应先停止 NAS、助手和所有共用下载目录的容器，再复制并校验数据和权限；有下载任务或回收记录时必须另行核对持久身份。启动挂载后，让既有托管容器与助手重新打开挂载，并重建 NAS 主容器使直接挂载生效。应逐容器确认 `/downloads` 的设备号及 inode 与真实下载根一致；助手通过 `/managed/downloads` 核对。

迁移托管资源目录时，写入方为 MoviePilot、AutoBangumi、Sonarr、Radarr 和托管助手。保留 `.nas-engine-owner` 内容、权限与属主，以及原 `library` 结构和组件私密卷。通过各组件 `/data`、助手 `/managed/collection-media` 和 NAS `/collection-media` 核对所有实际挂载；不将该目录与采集插件的 `/collection` 混用。

安装 `deploy/systemd/docker-oci-storage.conf` 为 `/etc/systemd/system/docker.service.d/oci-storage.conf`，配置变更前保留原文件并执行 `systemctl daemon-reload`。Docker 的依赖会在其启动时拉起托管目录绑定，无需独立启用 mount unit。不要为验证而重启 Docker 或 iSCSI；iSCSI 服务停止动作可能卸载并注销正在使用的数据卷。

此 drop-in 通过 `RequiresMountsFor` 让 Docker 等待数据盘和托管目录绑定，并在 daemon 自动恢复容器之前执行不依赖 Docker 的 UUID 与绑定检查。它追加 `ExecStartPre`，不清空系统已有检查。**这是 daemon 全局启动依赖，下一次 Docker 启动时其他容器也等待该盘**；当前部署仅 reload，不中断无关服务。

fstab 的 `nofail` 允许系统自身在缺盘时继续启动；Docker 的独立严格依赖允许系统起来但拒绝启动业务空库。设备 30 秒等待不等于整机或 iSCSI 登录总耗时。已安装依赖和当前挂载正确不能代替实际重启或真实缺盘开机验收；本次不执行这些操作。

## 回退和保护

迁移前旧目录保留为独立回退副本，因此验收完成不会自动释放系统盘空间。不得在发布包解压、构建清理或一般回退时删除它们。需要清理时先核对新盘备份、实际业务运行位置和副本身份，再单独安排。

下载和托管资源目录的旧数据保留在绑定挂载下方。若必须回退其存储，先停止所有消费者并检查新写入，卸载宿主绑定后校验旧目录，按最新一致数据反向同步，再恢复旧 Compose 和对应启动守护。避免卸载正在使用的绑定，或用旧目录覆盖迁移后的新数据。

回退镜像继续使用新数据位置和显式覆盖；不能撤销覆盖让旧 Compose 把软链接或空目录当新状态。若必须回退存储，先停止全部相关写入方并评估上线后新写入，按最新一致数据反向同步、校验，再切换源路径、软链接和启动守护。保留新旧数据库，禁止自动用历史数据库覆盖已产生的新业务。取消 Docker 全局挂载依赖必须与存储回退一起审阅，不得只删除 guard 以绕过缺盘错误。

## 运行目录

ADUN003 的构建缓存、临时文件和部署验收记录实际保存于 `/mnt/data/nas_data/.runtime`，通过 `/opt/nas-content-manager/.runtime` 的精确软链接访问。该目录没有应用容器挂载；迁移前检查活动文件、部署锁和 Unix 套接字，使用保留数字属主、权限、硬链接与扩展属性的复制，确认内容一致后再切换。旧终端若仍停在迁移前的目录，须重新 `cd /opt/nas-content-manager/.runtime`，以免继续在旧副本中操作。确认没有进程占用且不再需要回退后，再安排旧副本清理。

按[构建环境说明](project-build-environment.md)保留 `.runtime` 相对入口，不能把其他软链接加入运行目录树，也不能用源码包覆盖生产链接。构建环境校验仅对这个固定入口和预期数据盘放行；普通工作区规则保持不变。

## 备份来源与一致性

旧的临时发布脚本若对 `/opt/nas-content-manager/data` 直接执行 `tar.add(..., recursive=True)`，默认可能只保存软链接本身，不能再当作数据库备份使用。备份前先执行存储守护，解析并核对来源确为 `/mnt/data/nas_data/data` 且在预期 UUID 上，再以已验证的真实目录为归档源；归档成员应是目录内容，不能仅有一个指向数据盘的链接。不要用无范围限制的全局跟随软链接选项，以免把其他指向外部的路径、令牌或媒体意外纳入。

整目录备份必须先停止 NAS、采集执行端和其他写入方，确认进程退出，再一起保存 SQLite 主文件及存在的 WAL/SHM 和所需私密引用；不能复制活跃主文件后把它称为一致快照。可以复用应用既有经过验证的数据库快照机制做数据库单独备份，但它不包括采集令牌、上传原件、媒体或 worker 状态。回退副本和备份均为私密数据，只留在受限运行目录，不进入源码包或构建上下文。
