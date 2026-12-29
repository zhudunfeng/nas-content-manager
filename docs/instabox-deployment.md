# Instabox Docker 部署

通过 Instabox 接入 OCI 实例发布 NAS 的操作见 [Instabox OCI CLI 与 SSH 跳转发布](oci-nas-release-via-instabox.md)。

本次部署根为 `/data/home/software/nas`，源码、Compose、数据和默认媒体均位于此目录。公网 8090 入口为 https://8090-agretztk6jvgdgjzjqgjca36ou.instabox.tech 。管理员由使用者首次打开网页自行创建，部署过程不导入本机开发账号或数据库。

SSH 操作统一使用本机已有别名 `instabox`。真实主机、端口和用户名仅保存在 Git 忽略的 `.trellis/local/instabox-connection.md`，由本机 SSH 配置解析；新工作副本需先向授权维护者取得本地连接配置。

## 服务与目录

基础、托管引擎、采集三个 Compose 文件叠加 `deploy/compose.instabox.yaml`。主应用、引擎助手和采集执行端分别构建；采集镜像包含固定漫画/视频插件依赖。2026-12-07 已按用户确认初始化 qBittorrent 和 Jackett，并部署 MoviePilot；其余三种外部资源组件仍保留网页主动部署入口。搜索及外部来源需配置自己的站点或凭据。

| 宿主相对目录 | 容器位置 | 用途与权限 |
| --- | --- | --- |
| data | 主应用 /data | SQLite、缓存和私密业务状态，UID/GID 1000:1000 读写 |
| media | 主应用 /media | 默认媒体根，主应用只读 |
| engines | 助手 /managed | 安装身份、状态库、下载和连接配置，助手受控写入 |
| engines/downloads | 主应用 /downloads | 只读读取，仅 complete 子树允许入库 |
| engines/collection-media | 主应用 /collection-media | 资源组件输出，只授权 library 子树 |
| run/engine-helper | 助手 /ipc、主应用 /run/nas-engine-helper | 权限受保护的 Unix socket，主应用只读 |
| collection/data | 执行端及主应用 /collection | 状态、暂存、完成产物；主应用只读 |
| collection/secrets | 两服务 /run/nas-collection | 执行端创建私密令牌，主应用只读，宿主目录 0700 |
| .runtime/deploy | 不挂载进业务容器 | 源码摘要、构建和验证记录 |

主应用发布宿主 8090；HTTPS 由既有 Instabox 入口终止，应用启用 Secure Cookie。BT peer 固定发布 TCP/UDP 6881，qB WebUI 不发布宿主端口；Jackett 管理仅绑定 `127.0.0.1:19117`。助手使用私有 Unix socket，采集控制端口不发布到宿主。引擎助手独占 Docker socket 管理权限。

Instabox 转发后应用收到的 Host 为 `127.0.0.1:8090`。部署 `.env` 的 `PUBLIC_ORIGIN` 显式指定上述 HTTPS 公网来源，并传入 `NAS_PUBLIC_ORIGIN`，使网页写请求通过完整来源校验；其他来源和 `Sec-Fetch-Site: cross-site` 仍返回 403。应用不依据客户端可伪造的代理头放行请求。域名变更时修改此参数并重建主应用容器。

## BT 初始化与搜索来源（2026-12-07）

qBittorrent 使用固定 5.2.4-1 镜像，真实永久凭据认证、v5.2.4 版本及主应用生产适配器接入已验证。Jackett 使用固定 v0.24.3065-ls36 镜像，API Key 认证发现通过。凭据由助手私有管理，不需要手工填到网页，也不纳入部署证据。配置、下载分别保存在 `engines/qbittorrent`、`engines/jackett` 与 `engines/downloads`；只有 `downloads/complete` 可以登记入库。

Jackett 当前配置站点数为 0，搜索仍为 `configuration_required`。在本机终端保持以下 SSH 隧道运行：

    ssh -N -L 19117:127.0.0.1:19117 instabox

随后打开 `http://127.0.0.1:19117`，先设置 Jackett 管理密码，再添加自己有权使用的站点。回到栖库引擎设置点击“同步来源”；超过 8 个候选时按界面选择最多 8 个。平台公网 8090 地址提供主应用，不直接提供 Jackett 管理页。

首次 Jackett 检查暴露助手错误限定 API Key 为十六进制；固定上游实际生成 32 位小写字母数字。已修正为固定 32 位 ASCII 字母数字并只更新助手，保留现有密钥、安装身份和两引擎容器；原任务只重试 Jackett。原助手镜像保留 `instabox-20261207-before-key-fix` 标签用于诊断回退，旧版本仍有此校验问题。

最终远端 54 项检查通过，已有管理员保留，下载任务为 0；未执行关键词搜索、真实 BT 载荷或 Peer 传输验收。脱敏证据位于 `.trellis/tasks/archive/2026-12/12-07-remote-bt-initialize/bt-verification.json`，远端原件为 `.runtime/deploy/bt-verification.json`。

## MoviePilot 部署与资源搜索（2026-12-07）

MoviePilot 使用固定摘要 `jxxghp/moviepilot-v3:3.2.8@sha256:51cf8fe90a474bde2d79bbbccb5ce83f926b4da887b6fcc7c9457730095d6ebb`。容器 `nas-engine-6194ed049645-moviepilot` 位于既有 `nas_instabox_engines` 网络，栖库连接地址为内部 `http://nas-engine-6194ed049645-moviepilot:3000`。用户已自行初始化并保存 API 连接；容器健康、API 连接和站点用户认证分别验收。

| 持久位置 | MoviePilot 容器位置 | 用途 |
| --- | --- | --- |
| `/data/home/software/nas/engines/downloads` | `/downloads` | 与受管下载器共享的下载目录 |
| `/data/home/software/nas/engines/collection-media` | `/data` | 独立资源输出，建议复制到 `/data/library/moviepilot` |
| `nas-collection-6194ed049645bc33f43dcf687856adcb-moviepilot-config` | `/config` | 助手拥有的专用 Docker 命名卷 |
| `nas-collection-6194ed049645bc33f43dcf687856adcb-moviepilot-cache` | `/moviepilot/.cache` | 助手拥有的专用 Docker 命名卷 |

后两个卷由 Docker 存储管理，不是部署根内的 bind 目录。栖库继续只读挂载资源完成区；外部下载、复制整理与栖库登记入库分别进行。跨独立挂载采用复制，不能依赖硬链接或原子移动。

管理端口仅发布到宿主 `127.0.0.1:19130`。本机保持以下转发后访问 `http://127.0.0.1:19130`：

    ssh -N -L 19130:127.0.0.1:19130 instabox

栖库路径为“资源收集 → 来源 → MoviePilot → 管理 → 搜索获取”。先搜索影片资料，确认片名及年份，再“查找下载资源”。2026-12-07 修复外部 API 误用 RSS 的 8 秒响应头/12 秒请求时限问题，版本、认证和资源读取共享原 45 秒总预算；真实超时有独立提示。固定版本返回“未搜索到任何资源”时，页面提示“MoviePilot 未找到可下载资源，请检查用户认证、启用站点及筛选条件”，保持失败，不伪装成成功空列表。

当前 MoviePilot 日志报告用户未认证、未开启有效站点。这与栖库管理员登录、MoviePilot 独立管理员登录和 API Key 认证不同。需在 MoviePilot 完成自己的站点用户认证并启用有权使用的资源站点；已有 Jackett 不会自动成为 MoviePilot 站点。下载器和目录配置需独立核对，不以部署健康检查代替。

## 维护

2026-12-11已将黄果视频安全分片续传与失败/取消收集任务删除功能部署到主应用、引擎助手和采集执行端，统一标签为 `instabox-20261211-152e304`。从当前源码重新构建了三个 Linux/amd64 程序和前端；Dockerfile、依赖锁与生产运行层完全一致，因此复用现有运行层，没有重建基础镜像。schema12 隔离预检及切换前备份通过；发布后主应用健康、41 个公网静态资源摘要、两个账号、120 项私有配置、任务和个人状态、四个独立组件身份及 worker 能力验证通过。原 `baf0ba6` 镜像保留用于回退，未清理镜像或构建缓存。完整脱敏证据见任务总结及 `ssh instabox:/data/home/software/nas/.runtime/deploy/latest-20261211-152e304/`。本轮未在生产创建下载任务、重试黄果视频或删除用户任务。

2026-12-11已将当前提交 `baf0ba6` 的主应用、引擎助手和采集执行端部署为 `instabox-20261211-baf0ba6`。本次先在 schema12 数据库副本中完成隔离预检，再短暂停止三个自有服务并切换；主应用健康、41 个公网静态资源摘要、两个账号、私密配置摘要和四个独立组件容器保持通过。主应用新增专属上传绑定 `/data/home/software/nas/uploads:/uploads:rw`，普通媒体及采集根的既有权限未改变。切换前将旧三个镜像导出到 `.runtime/deploy/latest-20261211-baf0ba6/rollback-images-17f6084.tar`，归档 SHA-256 为 `882c3113594e9d57a9edd042ea2c095e6fe7c2c4cfbe426e4a3e210455b63437`。部署后按授权运行 `scripts/prune-instabox-images.sh --apply`，删除16个未被容器或 Compose 使用的旧镜像；三个自有仓库各保留一个新版本，qBittorrent、Jackett、MoviePilot 和 nginx 未受影响。Docker 构建缓存未清理。完整脱敏证据和限制见 `.trellis/tasks/archive/2026-12/12-11-instabox-latest-deploy-1211/summary.md` 及远端 `.runtime/deploy/latest-20261211-baf0ba6/`。

2026-12-10 15:42（北京时间）已将最新提交 `17f6084` 部署到主应用、引擎助手和采集执行端，统一标签为 `instabox-20261210-17f6084`。包含 UAV/JMComic 来源私网授权、漫画默认 1500 页预算、浏览器分片下载、本地上传代码和剧集下载/入库/播放基础流程。434 份源码冻结构建，复用经过三份 Dockerfile 和四份依赖锁核对的原运行层；三个 Linux 程序和前端全部重新编译，当前静态目录精确替换为 40 个新文件。生产副本先验 schema10→12，切换前备份后上线；两个账号、五个会话、73 条媒体、5 个下载、49 个采集任务和 80 份私有配置保留，四个独立组件/代理容器身份保持。公网全部资源、32 项来源边界、两种尺寸 Edge 登录页、插件能力及 Docker 私网策略 6 组检查通过。完整证据与回退范围见[本次部署记录](../.trellis/tasks/archive/2026-12/12-10-instabox-latest-deploy-1210-r2/summary.md)。

UAV/JMComic 按“资源收集 → 来源 → 编辑 → 允许此插件访问 NAS 私网”单独授权，已有来源的选择保持；实际 NAS 地址仍需容器网络可达，环回地址代表执行端容器。本地上传保持默认关闭，启用时依照 [上传说明](uploads.md) 单独配置专属可写卷，不会把原 `/media` 改为可写。回退材料在 `.runtime/deploy/latest-20261210-17f6084/`；由于数据库已升级到 schema12，旧程序回退必须使用切换前快照并核对上线后业务写入，本次未执行回退。真实生产下载、长片播放和指定 NAS 媒体端点未计为本轮验收。

2026-12-10 08:47（北京时间）将最新提交`2ca7f22`的主应用更新为`nas-content-manager:instabox-20261210-2ca7f22`，新增MP4续播/重连与播放控制、FLV及TS/M2TS流式解封装，并补齐FLV探测白名单。只切换主应用，其余六个容器身份保持；助手及黄果修复执行端继续使用原镜像。新前端按冻结锁文件完整安装构建，主程序交叉编译为Linux/amd64，复用已核对的原系统工具层。真实数据库副本先隔离验收；生产schema10、两个账号、五个会话、60条媒体及个人状态保留，60份私有配置一致。公网31个静态文件和当前入口依赖图、32项来源边界通过。完整证据与回退方式见[本次部署记录](../.trellis/tasks/archive/2026-12/12-10-instabox-latest-deploy-1210/summary.md)。回退材料在`.runtime/deploy/latest-20261210-2ca7f22/`，其`release.py rollback`仅恢复原源码及主应用，不恢复数据库；本次未执行回退。生产视频解码、长片吞吐及移动设备兼容性不计为本次验收。

2026-12-09已将源码`b7864e8`部署到三个自有服务，镜像标签统一为`instabox-20261209-b7864e8`，包含个人合集、漫画/视频多选下载、UAV进度与标题修复。数据库schema9→10先经生产副本隔离验证，再切换；原账号/会话/个人状态、54份私有配置及外部组件身份保留。完整部署、回退入口与证据见[最新部署验收](../.trellis/tasks/archive/2026-12/12-09-instabox-latest-deploy-1209/summary.md)；[上次验收](../.trellis/tasks/archive/2026-12/12-08-instabox-latest-deploy/summary.md)保留历史事实。当前`/media`继续只读，物理回收仍受原文件写权限和受管媒体保护规则限制。

同日19:06（北京时间）仅将采集执行端更新为`nas-collection-worker:instabox-20261209-huangguo-r1`，修复黄果作品整页展开超过100集导致的笼统格式错误。黄果改用每页最多100集的有界逻辑分页，搜索与预览失败区分具体原因和HG诊断编号。候选真实搜索两页为100/89集、重叠0，生产第一页100集成功；原账号、数据库、任务及54份私有配置核对未变，其他六个容器身份保留。主应用与助手继续使用`instabox-20261209-b7864e8`。证据及限制见[黄果修复验收](../.trellis/tasks/archive/2026-12/12-09-huangguo-response-fix/verification.md)，回退材料位于`.runtime/deploy/huangguo-response-fix/`；其`release.py rollback`只恢复原文件和执行端，不覆盖上线后的数据库，执行前要求无活动采集任务。本轮未创建生产下载。

Docker镜像和containerd快照位于16GiB系统盘，与`/data`数据盘可用空间不同。上次复用原生产工具/依赖层发布，有效Dockerfile保存在`.runtime/deploy/latest-20261208-91681dc/`。以后全量重建前分别检查`df -h /var/lib/docker /var/lib/containerd /data`，预留基础层解包空间。上次移除的未使用旧执行端镜像`instabox-20261208-uav-space-fix`已完整保存为该目录下`rollback-uav-space-fix.tar`，需要时可用`docker image load -i`恢复；直接回退版本仍保留在Docker中。

2026-12-09增量发布继续复用`instabox-20261208-91681dc`生产层，四份依赖锁与完整Dockerfile配方一致，三个程序及前端全部重编译；本次有效Dockerfile、源码摘要、迁移/公网验收和切换前备份位于`.runtime/deploy/latest-20261209-b7864e8/`。构建器自动回收中间缓存后，系统盘约1.7GiB、数据盘约12GiB可用；本次未执行镜像删除或显式缓存清理，上一版三个镜像仍保留。数据库回退入口为该目录的`deploy.py rollback`，本次没有执行回退；恢复前须评估上线后写入，旧schema9程序不能直接读取schema10。

先通过用户指定的 SSH 连接登录，再进入部署根：

    ssh instabox
    cd /data/home/software/nas

部署根的 `.env` 从 `deploy/instabox.env.example` 创建，含固定项目名和完整 Compose 文件组合，各参数带中文解释。因此后续可直接执行：

    python3 -B scripts/project_env.py -- docker compose config --quiet
    python3 -B scripts/project_env.py -- docker compose ps
    python3 -B scripts/project_env.py -- docker compose logs --tail=100
    python3 -B scripts/project_env.py -- docker compose up -d --build

清理本地旧镜像时，先在部署根运行预览，核对后再执行删除：

    bash scripts/prune-instabox-images.sh
    bash scripts/prune-instabox-images.sh --apply

脚本按镜像创建时间为每个仓库保留最新的一个镜像 ID；同一 ID 的标签别名不占额外版本。运行中和已停止的容器、当前 Compose 配置引用的镜像，以及其他仓库仍需保留的共享镜像都会受到保护，因此个别仓库可能仍有多个版本。脚本也会清理无引用的悬空镜像，仅操作本地 Docker 镜像，不会删除容器、卷或构建缓存。

执行时请避开其他清理操作、镜像构建、拉取、重新打标签和部署。未被引用的旧版本可能是回滚镜像；如仍需要，先用 `docker image save` 导出到有足够空间的存储，再执行清理。如果 Docker 清单、Compose 配置或镜像引用无法确认，脚本会报错并停止后续删除。

来源边界验收可以重复运行，脚本只发送空 JSON，不创建账号：

    python3 -B scripts/project_env.py -- python3 -B scripts/verify_origin.py --base-url https://8090-agretztk6jvgdgjzjqgjca36ou.instabox.tech --public-origin https://8090-agretztk6jvgdgjzjqgjca36ou.instabox.tech --output .runtime/deploy/public-origin-evidence.json

需要停止完整部署时，先停止助手拥有的动态引擎和组件，等待命令成功，再停止三个 Compose 服务：

    python3 -B scripts/project_env.py -- docker compose exec -T nas-engine-helper /nas-engine-helper stop-all
    python3 -B scripts/project_env.py -- docker compose stop

重新启动 Compose 后，已手动停止的动态引擎仍使用网页中的“启动”动作恢复。不要删除数据目录或执行带 `-v` 的 down 命令。

## 媒体与备份

将自己的媒体放入宿主 `media` 目录，在网页添加媒体库时选择 `/media` 或其子目录。各媒体根默认只读；回收站要在对应根目录创建同卷回收目录，因此须按媒体库实际位置设置访问模式并重建主应用容器：`/media` 使用 `MEDIA_ACCESS_MODE=rw`，`/downloads/complete` 使用 `DOWNLOAD_ACCESS_MODE=rw`，`/collection/complete` 使用 `COLLECTION_ACCESS_MODE=rw`。采集部署会将 `/collection` 状态根保持只读，只对 `/collection/complete` 子目录应用该开关，暂存和私密状态不开放写入。操作前还须确认宿主目录允许应用 UID/GID 写入；Instabox 主应用使用 UID/GID `1000:1000`。`/collection-media` 等没有对应写开关的资源根继续只读。回收站保留天数直接在管理员网页“设置 → 回收站设置”配置，默认 30 天，无需修改环境变量或重启。下载和采集完成区仍受发布及入库门禁控制。未提供的外部目录不会自动挂载。

网页数据库备份不包含媒体、载荷、引擎配置及采集令牌。升级前保存镜像身份和一致性数据库快照；整栈备份须在所有写入方停止后保存上述持久目录。回滚需要对应版本的镜像与数据，不能假设旧程序能读取未来 schema。

构建和部署证据以当前 Trellis 任务的 summary 及远端 `.runtime/deploy` 为准；工具依赖探测与容器健康不证明真实站点搜索、BT 载荷或大影片性能已经通过。
