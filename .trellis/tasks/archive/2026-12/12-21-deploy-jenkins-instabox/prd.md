# 使用 Docker Compose 部署 Jenkins 到 Instabox

## 目标
在 `ssh instabox` 上运行独立的 Jenkins Controller，宿主机部署根为 `/data/home/software/jenkins`。Jenkins 构建任务需要在 Instabox 宿主机执行该主机上的 OCI CLI（用户已确认，不是本地 Windows 电脑）。

## 需求和边界
- 使用 Docker Compose，持久化 Jenkins 数据；不替换、停止或修改其他应用。
- 连接信息仅来自 `.trellis/local/instabox-connection.md` 或本机 SSH 别名，不写入任务记录或部署文件。
- 默认不对公网开放初始化页面；先按仅回环和受控转发设计，实际验证转发能力。不开放固定入站 Agent 端口，不挂载 Docker socket。
- OCI 凭据不写入 Compose、镜像、仓库、日志或任务证据；不将个人 OCI 私钥复制到远端 Controller。不执行云资源写操作作为验收。

## 已确认方案和阻塞项
1. Jenkins Controller 由 Compose 管理；OCI 流水线限定在 `instabox-oci` 标签的受信 Agent 上。Agent 在 Instabox 宿主机以独立非特权身份执行，仅向其授权的 OCI 配置和专用工作目录开放，不授予 Docker 组或 sudo 权限。Controller 端不执行构建；Agent 优先用宿主机回环 HTTP 上的 WebSocket 接入，不增开 Agent 端口。
2. 连通后只读核查宿主机已有 OCI CLI 的可执行路径、版本、运行依赖和批准的配置方式。若 CLI 仅在其他账号私有目录可用，先确定可用安装路径，不扩大整个家目录的权限、不复制个人密钥。
3. 已用 Git Bash 自带 SSH 按用户给出的参数直连；当前阻塞是 Docker 镜像存储所在系统盘只剩约 476 MiB，不足以安全拉取并展开固定镜像。
4. 已准备 [独立 Compose](../../../../../deploy/compose.jenkins.instabox.yaml)，不包含 OCI 私钥和主机级挂载（仅绑定 Jenkins 自身目录），已在目标部署根放置 Compose 和固定镜像的 `.env`，校验通过；步骤见 [部署与 OCI Agent 手册](../../../../../docs/jenkins-instabox-deployment.md)。

## 实施顺序
1. OCI 执行主机已确认，Git Bash SSH 已恢复；不在聊天中接收私钥或 OCI 凭据。
2. 只读核实 Docker 和 Compose、磁盘、宿主机架构、目录权限、现有 Jenkins、端口及 SSH 转发；遇到现存部署不覆盖。
3. 固定经核实的官方 Jenkins LTS 镜像版本，编写独立 Compose，部署并验证访问及持久挂载。
4. 使用受信 Agent 验证 `oci --version`，再按授权执行一条限定在目标资源上的只读 OCI 调用，分别记录可执行性与认证结果。

## 验收
- [ ] Compose 配置可解析，独立 Jenkins 容器正常运行。
- [ ] `/var/jenkins_home` 挂载到指定宿主机部署根下，可由容器用户写入。
- [ ] 通过受控通道访问初始化页面，初始解锁密码不输出、不记录。
- [ ] 指定 Agent 上的 Jenkins 任务能执行 `oci --version`。
- [ ] OCI 身份在授权范围内通过非敏感、只读验证；不将 CLI 版本检查当成认证通过。

## 证据与出处

- [远端验收记录](verification.md)：配置已就位；系统盘容量阻塞启动，Agent 验收未开始。
- [预检](preflight.md)：本轮 SSH 和本地 OCI 调查。
- [既有 Instabox 部署文档](../../../../../docs/instabox-deployment.md)：SSH 别名和其他服务不受影响的边界。
- [历史 Windows OCI CLI 安装](../12-12-oci-cli-install/summary.md)：历史路径，仅作参考，不代表当前机器存在该环境。
