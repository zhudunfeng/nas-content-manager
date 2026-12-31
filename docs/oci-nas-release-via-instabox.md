# 通过 Instabox 发布 OCI NAS

操作机冻结源码和发起 SSH，Instabox 使用已有 OCI CLI 查询目标，目标 OCI 实例负责原生 ARM64 构建、数据库迁移和 Compose 切换。可和本机 OCI CLI 接入方式并用。[OCI 发布路径选择](oci-storage-deployment.md#后续发布)

## 1. 确认实例与 SSH 路径

在操作机执行 `ssh instabox`。用忽略的本机记录 `.trellis/local/instabox-connection.md` 核对别名对应的授权账号和身份。实例 SSH 使用已授权的实例身份，首次遇到未知主机公钥时先独立核对指纹并登记，再继续。[连接记录规范](../.trellis/spec/guides/private-connection-records-guide.md)

在 Instabox 上执行以下 Bash 命令。`OCI_COMPARTMENT_ID` 取已授权的目标区间，`OCI_REGION` 取目标实例区域，`OCI_INSTANCE_ID` 来自第一步查询。以 ADUN003 为例，应唯一对应 `ap-osaka-1` 内状态为 `RUNNING` 的 `VM.Standard.A1.Flex` 实例。VNIC 结果按 `is-primary` 核对实际 SSH 地址，并在实例上对照 IMDSv2 返回的实例 ID。保留脱敏结论，完整查询响应留在受保护会话。

```bash
# Instabox 上既有 OCI CLI 的可执行路径。
oci=/data/home/lib/oracle-cli/bin/oci
"$oci" --version
"$oci" compute instance list --compartment-id "$OCI_COMPARTMENT_ID" --region "$OCI_REGION" --all --output json
"$oci" compute instance list-vnics --instance-id "$OCI_INSTANCE_ID" --region "$OCI_REGION" --output json
```

回到操作机。以下示例中的 `OCI_TARGET_KEY` 是本机实例 SSH 身份文件的路径，`OCI_TARGET_USER` 是已授权的实例登录用户，`OCI_TARGET_HOST` 是主 VNIC 核对出的地址。将身份文件留在操作机。ADUN003 的部署根为 `/opt/nas-content-manager`。

```bash
ssh -J instabox -o StrictHostKeyChecking=yes -o IdentitiesOnly=yes \
  -i "$OCI_TARGET_KEY" "$OCI_TARGET_USER@$OCI_TARGET_HOST"
```

登录后从目标实例内运行下列命令，确认 IMDSv2 返回的 `id` 与 Instabox 查到的 `OCI_INSTANCE_ID` 一致。

```bash
curl --fail --silent --show-error --connect-timeout 5 \
  -H 'Authorization: Bearer Oracle' NET_URL_0605 | jq -er '.id'
```

继续核对主 NAS 容器、当前镜像及实际 Compose 项目和文件顺序。用 `scripts/deploy_oci.py` 的默认只读模式确认数据盘身份及有效挂载，并分别核对 Docker 镜像存储和私有发布目录的余量。[OCI 数据盘部署与维护](oci-storage-deployment.md)

## 2. 冻结、传输与原机构建

1. 确定提交及发布服务范围。用 `git -c core.autocrlf=false archive` 和显式构建文件清单冻结源码。逐个归档成员与该提交的 Git blob 比对，生成路径、大小和 SHA256 清单，同时记录整个传输包的 SHA256。排除运行目录、生产覆盖、私密配置和持久数据。
2. 在实例以 `umask 077` 创建本次独有的暂存目录，记录返回的绝对路径。`PACKAGE_TAR` 是操作机上的已核验源码包，`OCI_STAGING_DIR` 是本次暂存目录。在操作机执行以下传输命令。

   ```bash
   scp -J instabox -o StrictHostKeyChecking=yes -o IdentitiesOnly=yes \
     -i "$OCI_TARGET_KEY" "$PACKAGE_TAR" \
     "$OCI_TARGET_USER@$OCI_TARGET_HOST:$OCI_STAGING_DIR/package.tar"
   ```

3. 在实例核对包摘要、提交、成员及逐文件摘要。拒绝绝对路径、越界成员、符号链接、硬链接和白名单之外的内容。验证通过后将源码解到部署根下本次独有的 `.runtime/deploy/<发布标识>/source/`，校验归档中的 `source/` 前缀与清单的相对路径一致。移除本轮临时传输包和空暂存目录，保留受限发布目录内的证据。
4. 用实例 Docker 在冻结源码上完成前端和 Go 构建，在同源 backend 构建阶段运行 `go vet ./...` 与 `go test ./...`，再用独立标签构建运行镜像。记录完整构建终态、ARM64 架构、镜像 ID、提交标签、源码摘要及镜像内 `/app/nas` 的 SHA256。候选启动前重新绑定这些标识。

## 3. 演练、切换与验收

1. 用支持 STRICT 表的 SQLite 在运行实例上生成一致性备份，再在无网络、仅挂载隔离数据的候选容器启动新镜像。核对迁移目标版本、完整性、外键、旧表保护摘要及健康检查。若既有数据异常需要写库修复，先确定影响记录、演练并取得该修复的授权。12 月 29 日补回的媒体记录属于该次发布。
2. 记录旧镜像、实际有效配置、持久挂载及其他容器身份。核对候选配置差异只涉及计划中的服务。跨版本切换先停止相关写入方，确认进程退出，保存主库和存在的 WAL/SHM；在隔离目录导出、核验一致性备份，再执行已批准的写入或迁移。沿用原项目、文件顺序和数据盘守护。
3. 主 NAS 发布时，通过现有镜像覆盖文件指定已验收镜像。在部署根使用当前项目的既有 Compose 参数执行 `docker compose up -d --no-deps --no-build --pull never --wait --wait-timeout 120 nas`；常规发布入口及适用范围见 [OCI 数据盘部署与维护](oci-storage-deployment.md#后续发布)。
4. 核验真实运行镜像与二进制摘要、数据库及业务记录、挂载与无关容器身份。逐入口以标准 CA 校验 HTTPS 健康、首页和构建资源。若 Cloudflare 注入统计脚本，只做已知脚本和标签间空白的可解释规范化，同时逐资源校验字节摘要。
5. 若启动失败，按停服后确认的数据库版本选择兼容镜像。保留该次失败证据与历史备份。恢复历史数据库属于独立决策，须先核对切换后的写入。[OCI 运行规范](../.trellis/spec/backend/runtime-contract.md#scenario-oci-release-with-an-incompatible-schema-downgrade)

本路径在 ADUN003 的 `ecb9928` 发布中实测通过。实例身份、构建终态、数据库一致性、容器身份及公网资源的实测范围见 [归档总结](../.trellis/tasks/archive/2026-12/12-29-latest-oci-nas-deploy/summary.md)。

> `NET_` 网络端点与来源见[本地记录](../.trellis/local/markdown-network-endpoints.md)。
