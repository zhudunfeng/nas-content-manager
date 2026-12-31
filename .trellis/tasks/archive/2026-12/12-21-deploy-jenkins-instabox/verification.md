# Instabox 远端验收记录

## 实际交付

- 用户在 Git Bash 成功登录后，改用 Git for Windows 自带的 SSH，按私有记录的直连参数、严格主机密钥校验连接成功。Windows 系统 OpenSSH 的先前失败仅属历史结果。
- Instabox 为 Linux x86_64，Docker Engine `29.8.2`，Compose `5.6.0`。目标目录预检为空且可写；没有同名容器或 `NET_PORT_0062` 端口冲突。
- `/data/home/software/jenkins/compose.jenkins.instabox.yaml` 和仅含镜像、端口的 `.env` 已就位，未覆盖现存内容。远端 `docker compose ... config --quiet` 成功；Compose SHA-256 与仓库文件一致：`dca516ef84c7e0e7da731b7e2c2471c55f21a10a79f9136bf53ce335874611e1`。
- 从官方 `jenkins/jenkins` 仓库清单核验 `2.580.3`（LTS，JDK 21） linux/amd64 镜像，部署引用固定为 `jenkins/jenkins@sha256:50a6f7adaa81e7631583adc8736ed5e71ffcbed686855349f41c4c0aa98490cb`。只查询发布清单和部分镜像层末尾字节，未把镜像拉进主机镜像库。
- `/data/home/bin/oci` 与其工具安装路径均能返回 `3.98.0`。用 **当前 SSH 登录身份** 进行了 OCI region 列表只读查询，成功返回正数；没有记录资源明细、配置或凭据，也没有云写操作。这不是 Jenkins Agent 的身份或流水线验收。

## 阻塞与约束

- Docker 使用 containerd 快照，内容存储 `/var/lib/containerd` 在系统盘。系统盘空闲 `499388416` B（约 476 MiB），数据盘空闲 `8924536832` B（约 8.3 GiB）。Jenkins bind mount 放在数据盘不等于镜像也放在数据盘。
- 镜像层无缓存；官方清单压缩层合计 `247084458` B。对最大的层做只读 HTTP Range，压缩层总量加上已抽查四层的解压 tar 大小约 `680287658` B（649 MiB）；用于说明空间风险，不当作精确的 Docker 占盘量。
- `docker system df` 显示镜像和容器可回收量只有几十 kB，构建缓存和卷显示无可回收空间；没有执行 prune、删除现有文件、重启 Docker 或迁移目录。
- 已确认宿主机父目录 `/data/home` 为 0700。专用非特权 Agent 不默认可读现有 CLI/OCI 配置；需独立放置工具或有针对性地授予访问权限，并配置批准的低权限 OCI 身份，不放开家目录权限或复制个人密钥。
- 目标 Compose 项目最终容器数仍为 0。未实际拉取镜像、创建持久数据目录、启动服务、访问 Jenkins 或配置 Agent。当前任务保持进行中、未归档。

## 下一步

1. 扩容系统盘或在经批准的维护窗口迁移镜像存储；建议为部署预留至少 2 GiB。再次核查 Docker 实际使用的镜像存储文件系统及自由空间。
2. 预建 Jenkins 持久目录并匹配官方镜像运行身份，再启动、验证实际端口边界和 HTTP 初始化页面。
3. 为专用 Agent 创建独立工具访问和受控 OCI 身份，建立 WebSocket 接入，使用受信流水线验证 `oci --version` 与一项限定资源的只读云调用。

## 来源

- `deploy/compose.jenkins.instabox.yaml`、`docs/jenkins-instabox-deployment.md`。
- Git 忽略的临时探针：`.runtime/jenkins-instabox/{preflight.sh,registry.sh,verify-preflight.sh,stage.sh,disk.sh,layers.sh}`。

> `NET_` 网络端点与来源见[本地记录](../../../../local/markdown-network-endpoints.md)。
