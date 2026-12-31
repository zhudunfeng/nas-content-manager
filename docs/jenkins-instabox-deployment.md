# Instabox Jenkins 与宿主机 OCI CLI

## 部署前检查

- 通过 `ssh instabox` 登录。真实连接参数仅保存在 `.trellis/local/instabox-connection.md`，不要复制到部署文件。
- 确认 Docker daemon 和 Compose 可用、镜像存储和持久数据所在文件系统都有余量、宿主回环端口可用，且现有 Jenkins 容器和目标目录不会被覆盖。实际启动前还需验证 Docker 端口发布和 Instabox 的实际网络边界，不创建公网端口映射。使用 containerd 镜像存储时同时检查其数据所在文件系统；不能把数据盘 bind mount 的可用空间当成拉取镜像的空间。空间不足时不要直接拉取、执行全局 prune 或重启现有 Docker 服务。
- 确认宿主机已有 `oci` 的可执行路径、版本和运行依赖，以及 Agent 的 Java 版本与 Controller 兼容。仅检查配置是否存在和可读，不打印内容。

## Controller

将 `deploy/compose.jenkins.instabox.yaml` 单独放入 `/data/home/software/jenkins`。核对官方 Jenkins LTS 镜像和宿主机架构后，在远端部署根设置 `JENKINS_IMAGE` 为经核验的不可变镜像引用，`JENKINS_HTTP_PORT` 默认 `NET_PORT_0062`。预建 `jenkins_home`，用选定镜像确认 Jenkins 运行 UID/GID，授予该身份读写权限；不要递归改动父目录或已有数据，不给目录全员写权限。

在部署根指定固定项目名 `jenkins`：

```bash
# 先校验配置，再启动该项目服务，不操作其他 Compose 项目。
docker compose -p jenkins -f compose.jenkins.instabox.yaml config --quiet
docker compose -p jenkins -f compose.jenkins.instabox.yaml up -d
docker compose -p jenkins -f compose.jenkins.instabox.yaml ps
```

如果 Instabox 支持 SSH 本地转发，从操作端运行 `ssh -N -L NET_PORT_0062:NET_IP_0001:NET_PORT_0062 instabox`，然后访问 `NET_URL_0602`。初始化解锁密码由授权操作员在目标主机上读取，不能进入会话日志或任务证据。暂停服务使用同一项目的 `stop`，保留 `jenkins_home`，不删除持久数据。

## OCI Agent

1. 初始化 Controller 后，在 Jenkins 中将内置节点的执行器设为 `0`，创建一个仅运行匹配标签任务的入站节点，标签为 `instabox-oci`。阻止不可信作业使用 OCI Agent：不让外部 PR 或不可信脚本使用该 Agent，限制节点和受信作业的配置权限。标签只用于调度，不能作为权限隔离。
2. 在 Instabox 宿主机为 Agent 配置独立非特权运行账号和私有工作目录。账号不能属于 Docker 或 sudo 组；只配置经过核准的 OCI 低权限身份，不复用宿主机登录用户的整个家目录。若既有 CLI 安装或配置只对其他用户开放，不改宽现有私有路径的权限。
3. 通过 Jenkins 提供的 Agent 启动方式连接宿主回环地址。优先用 WebSocket 复用 Controller HTTP 端口，不开额外 Agent TCP 端口。Agent 连接令牌和 OCI 凭据不要写到仓库、镜像、流水线脚本或控制台。
4. 从一条受信流水线指定 `agent { label 'instabox-oci' }`，在该 Agent 上先运行 `oci --version`，再用仅限指定 OCI 资源的只读查询验证认证。CLI 能执行与 OCI 认证通过是两项独立验收；验证不执行 OCI 写操作。

## 验收

记录目标 Compose 版本、镜像版本与摘要、容器运行状态、实际绑定端口、持久挂载可写结果、初始化页面 HTTP 响应，以及 Agent 在线、CLI 可执行和 OCI 只读认证结果。不得记录实际 SSH 连接参数、解锁密码、Agent 令牌和 OCI 凭据。

> `NET_` 网络端点与来源见[本地记录](../.trellis/local/markdown-network-endpoints.md)。
