# OCI VS Code 网页服务维护

ADUN003 使用独立 Compose 项目 `/opt/vscode` 运行 code-server。访问入口为 `NET_URL_0539`，使用独立访问密码登录；网页登录没有单独的用户名字段。此文档是维护约定，初始部署与验收见 `.trellis/tasks/archive/2026-12/12-19-adun003-vscode/`，开发工具链上线与重建验收见 `.trellis/tasks/archive/2026-12/12-19-adun003-vscode-toolchains/`，不能用模板存在代替运行证据。

## 部署与数据位置

| 位置 | 用途 |
|---|---|
| `/opt/vscode/compose.yaml` | 独立容器定义，来自 `deploy/vscode/compose.yaml` |
| `/opt/vscode/.env` | 已验证的派生开发镜像引用和真实数据根；服务器私有配置 |
| `/opt/vscode/secrets/access.json` | 仅服务器 root 可读的随机访问口令交付记录 |
| `/mnt/data/vscode_data/home` | 容器 `/home/coder`；配置、扩展、缓存、Git/SSH 设置与用户工具 |
| `/mnt/data/vscode_data/workspace` | 容器 `/workspace`；项目代码及开发输出 |
| `/mnt/data/vscode_data/home/.config/code-server/config.yaml` | code-server 认证与运行配置，包含私密认证材料 |
| `/opt/nas-content-manager/deploy/Caddyfile` | 既有 HTTPS 代理完整配置；只追加专属站点 |

固定容器用户为 UID/GID `1000:1000`。两个绑定都使用长语法和 `create_host_path: false`；使用真实目录，不以 NAS 的兼容软链接作为部署契约。HOME 与工作区必须由部署操作在确认数据盘后准备，仅调整本服务的新建目录属主，不能递归修改现有 NAS 数据。

镜像通过普通用户启动器补齐开发工具，再执行 `/usr/bin/code-server`，绕过官方默认入口的动态身份调整；只读根文件系统配合可写 HOME、工作区和512MiB `/tmp`。开发依赖应放在 HOME、虚拟环境或工作区；系统级包和镜像内工具的更改应通过受审阅的派生镜像完成。容器没有可用的提权能力，不挂载 Docker socket、宿主根目录或 NAS 业务数据。

## 私有环境和认证

`/opt/vscode/.env` 中每个参数必须配中文说明，且不应打印到通用日志：

```dotenv
# 已完成原机构建与验收的开发镜像标签，实际不可变镜像ID见部署证据。
CODE_SERVER_IMAGE=<verified-local-development-image>
# 已验证数据文件系统内的真实数据根。
VSCODE_DATA_ROOT=/mnt/data/vscode_data
```

密码由部署操作随机生成，配置文件显式保留 `auth: password`，且仅以 `hashed-password` 保存 Argon2 哈希。明文仅保存在服务器 root 私有 `/opt/vscode/secrets/access.json` 和用户本机忽略目录 `.trellis/local/vscode-access.txt`，禁止复制到任务证据、Git、镜像、Compose 环境变量或公开日志。运行配置文件建议模式 `0600`，由 UID1000 可读，父目录限制到本服务需要的访问范围。修改密码后仅重启此服务；旧会话是否失效须单独验证，不能假定更改配置等同于撤销全部会话。

## 更新与健康检查

使用本地私有连接记录配置的 `ssh instabox` 登录。在任何创建目录、启动或更新前，必须核实 `/mnt/data` 是挂载点，且其 UUID 精确为 `d57e6611-b8e4-4ed7-afbf-cdb5e07195c5`：

```bash
mountpoint -q /mnt/data
findmnt -n -o TARGET,UUID,FSTYPE --target /mnt/data
```

若缺盘、UUID 不符或目录已被未知内容占用，停止操作。现有 Docker 全局 systemd drop-in 会等待数据盘并执行 NAS 的 UUID/路径守卫；这为 Docker 自动恢复提供数据盘依赖，但不代替本服务更新前的目录与权限检查。守卫影响整台主机所有容器，不要通过重启 Docker 来测试单个服务。

镜像更新时先核对 Dockerfile 中官方 ARM64 基础镜像摘要和 `toolchains.env` 中工具版本及校验值，在独立、无秘密的构建上下文构建并验证，再修改受控 `.env` 的 `CODE_SERVER_IMAGE`。当前派生镜像使用本地内容指纹标签，必须同时记录并核对 Docker 镜像ID；不要仅凭标签推断来源不变。常规检查和启动命令：

```bash
sudo docker compose --project-directory /opt/vscode config --quiet
sudo docker compose --project-directory /opt/vscode up -d --no-build --pull never --wait --wait-timeout 180 code-server
sudo docker compose --project-directory /opt/vscode ps
sudo docker compose --project-directory /opt/vscode logs --tail 80 code-server
```

容器内 `/healthz`200 是存活证据。发布验收还应验证公网有效证书、HTTP 跳转、匿名登录门槛、正确和错误密码、工作区静态资源及已认证 WebSocket。日志只在私有终端检查，导出前排除口令、Cookie、令牌和项目内容。不要将运行状态替代编辑器实际可用性验证。

需要重建以验证持久化时，先记录独立探针文件及配置指纹，再执行只针对 `code-server` 的 `--force-recreate`，确认原始内容与配置保留，最后删除本次探针。不要删除命名卷或数据目录来进行此项检查。

## 网络和代理

服务不发布NET_PORT_0061或其他宿主端口。只有 code-server 和现有 Caddy 加入外部 `vscode_proxy` 网络；独立网络必须显式创建，Caddy 的维护 Compose 文件也需持久声明该外部网络，不能只做临时 `docker network connect`。

`deploy/vscode/vscode.caddy` 是专属站点片段。将它按差异追加到实时完整 Caddyfile，保留现有 NAS、MoviePilot、n8n 站点和注册保护。不要从旧任务快照覆盖整个文件。Caddy 默认保留 Host/Origin、转发 WebSocket；不要设置 `auth: none`、通配受信 Origin 或清空 Origin。

固定 code-server4.150.0 的认证 Cookie 默认缺少 `Secure`，也不根据 `X-Forwarded-Proto` 补充。本站在 `reverse_proxy` 内使用 `header_down Set-Cookie "^(.*)$" "$1; Secure"`，逐条保留上游 Cookie 并追加 HTTPS 限制；不会合并不同 Cookie，也不会在没有 Cookie 的响应中创建它。登录、退出和重建后的会话验证都需核实该规则，不能只检查 HttpOnly/SameSite。

Cloudflare 中该域名应指向同一 OCI 源站并开启代理，SSL/TLS 沿用 Full (strict)，WebSockets 保持可用。编辑器响应发送 `Cache-Control: no-store`；若已有强制缓存规则覆盖响应头，应为该主机建立缓存绕过规则。Rocket Loader 若已启用，需仅为本主机关闭，避免编辑器 nonce 脚本被改写后白屏。OCI 沿用已存在的NET_PORT_0006/NET_PORT_0010入口，不新增公开编辑器端口。

当前 Caddy 使用 `admin off` 和单文件只读挂载：原子替换 Caddyfile 后须先用相同镜像和现有私密环境校验候选配置，再只重建 `nas-https`。普通 restart 不能保证替换单文件绑定的 inode。Caddy 更新前后记录其他容器身份和健康，证书卷必须保留。

## 备份与回退

备份包括 `/opt/vscode` 的部署配置，以及数据根中的 HOME、工作区和认证配置。停止本服务后备份能避免编辑器状态或正在写入的代码不一致；只复制代码会丢失扩展、设置和密码。备份同样包含秘密和项目源码，需要受限保存。

停用服务只执行 `sudo docker compose --project-directory /opt/vscode stop code-server`，保留全部数据。镜像回退前确认旧版本能读取当前用户状态；恢复已有的固定摘要后只重建该服务。代理回退必须确认当前文件仍匹配本轮候选指纹，再按差异移除本域名及对应网络声明并只重建代理；发现后续人工编辑时先合并，不盲目恢复旧完整快照。先确认网络没有其他使用者，再决定是否移除。

用户可在 `/workspace` 持久工作区自行初始化项目；本服务不默认克隆源码仓库或安装编辑器扩展。实例重启和真实业务项目的验收应单独记录，不能从容器的自动重启策略或简单编译样本推断已经测试。

## Java、Node、Python 和 Go 开发工具

`deploy/vscode/Dockerfile` 在固定官方 code-server 基础上构建开发镜像。`toolchains.env` 是管理器、默认运行时和校验值的单一版本清单；`install-toolchains.sh` 仅在镜像构建时下载工具。预置 SDKMAN! 与 Java21、nvm 与 Node24、uv 与 Python3.13，以及 voidint/g 与固定稳定 Go；实际补丁版本及原机构建结果见 `.trellis/tasks/archive/2026-12/12-19-adun003-vscode-toolchains/`。系统包含 C/C++ 编译器、make、pkg-config、zip/unzip 和常用原生扩展头文件。

已上线验收的版本：

| 管理器 | 默认开发环境 |
|---|---|
| SDKMAN! 5.24.1 / native0.8.1 | Temurin JDK21.0.13+9 |
| nvm0.40.3 | Node.js24.24.0 / npm11.21.3 |
| uv0.14.0 | Python3.13.18 |
| voidint/g1.8.0 | Go1.27.5 ARM64 |

镜像标签为 `nas-code-server-dev:toolchains-fd47bfc7ef3348a7`，不可变镜像ID为 `sha256:6b8192181ac3b4f69335ff2faf1fd49e6be4762f5673b36abc736908ebe96533`。这是一轮实际部署结果，不表示未来自动跟随最新发行版。Java/Go 编译执行、Node 执行、uv 离线虚拟环境、普通用户只读根环境、重复初始化、容器重建后的数据与默认选择保留，以及公网认证和 WebSocket 已实际通过；未用这些样本声称任意业务项目或扩展均已验证。

完整 HOME 的绑定会遮住镜像原有 `/home/coder`，因此预装工具放在镜像 `/opt/vscode-devtools/seed`。普通用户启动器 `/usr/local/bin/vscode-entrypoint` 首次启动时将缺失文件补入持久 HOME，保留已存在文件、默认版本和 shell 配置；版本清单指纹完成标记位于 `~/.local/state/vscode-devtools/`。种子文件与完成标记先写同目录临时文件，再以不覆盖方式原子发布，复制失败不会留下被下次误认为完整的目标文件。管理器目标目录中已有符号链接时不沿链接写入；发生目录冲突应人工检查，不能删除用户目录后重试。

HOME 中的 `~/.sdkman`、`~/.nvm`、`~/.g`、`~/.local/share/uv/python`、`~/.local/bin`、`~/go` 以及缓存随数据盘保存。终端 `.bashrc`、`.profile` 和已有 `.bash_profile` 追加带标记的环境加载块，不替换原内容；不完整加载块会中止初始化并保留原文件，须检查后修复。环境脚本不存在时跳过，允许回退到旧镜像。编辑器启动时也加载相同环境，扩展进程无需手动执行 source。uv 和 g 是可执行命令，sdk 和 nvm 是 Bash 函数；SDKMAN! 沿用普通 Bash 语义，不将其命令放在启用 nounset 的脚本中执行。

在新的 Bash 终端中使用：

```bash
sdk version
sdk current java
nvm --version
nvm current
uv --version
uv venv --python 3.13 .venv
g --version
go version
```

额外工具版本仍通过对应管理器安装到持久 HOME，不需要修改只读系统根。切换默认版本后，已启动扩展可能保留旧 PATH/JAVA_HOME，应重新加载窗口或重启编辑器；Shell 中的临时版本选择不会自动改变已运行的其他进程。升级镜像只补齐新清单中的缺失文件，不覆盖用户默认选择，因而“新镜像默认版本”不等于“既有 HOME 被强制切换”。删除已完成初始化的工具目录不会自动触发重装，应通过对应管理器修复，或在确认数据并备份后有针对性处理初始化状态。

后续构建必须沿用 deny-all 的 `.dockerignore` 允许列表，构建上下文不包含 `/opt/vscode/secrets`、`.env`、`.ops`、HOME 或工作区。先按新源码指纹选择一个独立候选标签，临时覆盖构建引用，不改动当前 `.env` 中已验收的镜像标签；下面的 `reviewed-new-source-id` 必须替换为本轮实际来源标识：

```bash
# 使用新的来源指纹标签，避免覆盖已经验收的旧镜像标签。
candidate_image='nas-code-server-dev:reviewed-new-source-id'
sudo env CODE_SERVER_IMAGE="$candidate_image" docker compose --project-directory /opt/vscode build code-server
sudo docker image inspect --format '{{.Id}}' "$candidate_image"
```

构建完成不会替换正在运行的容器；通过新建隔离 HOME、离线初始化和 Java/Go 编译、Node 执行、uv 离线虚拟环境验证后，记录候选镜像ID并更新 `.env`，再执行上文只针对 code-server 的 `up` 命令。避免复用现网镜像标签构建另一个候选，否则仅恢复旧 `.env` 无法保证回退到旧镜像字节。回退时恢复旧镜像引用和配套入口，保留所有 HOME/工作区数据，不回退或覆盖认证配置。详细回退材料存放在服务器 `/opt/vscode/.ops/toolchains/`。

> `NET_` 网络端点与来源见[本地记录](../.trellis/local/markdown-network-endpoints.md)。
