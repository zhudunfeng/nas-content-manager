# 部署 auto 最新修改到 OCI Docker

## 目标与授权

用户明确要求将当前项目最新修改部署到既有 OCI 计算实例 Docker。以本次开始时干净的 auto 分支 HEAD 为冻结来源，当前短提交 a546716。沿用既有 ssh instabox 本地连接记录和 /opt/nas-content-manager 部署，不创建新实例，不调整付费配额。

## 要求

- 通过已有 OCI 认证核对实例身份、运行状态及当前资源；真实 SSH 参数仅保留在忽略的 .trellis/local/instabox-connection.md。
- 读取现有 Compose 和容器状态，按差异更新自有应用、采集 worker 及必要 helper；保留持久数据、安装身份、所有额外产品、Caddy 与独立 n8n。
- 构建前冻结源码清单；只传递构建所需源文件，排除私密文件、本地环境、媒体及任务记录。
- 更新前保留旧镜像、配置和一致性数据库备份；先构建后短暂停机切换，可按原版本回退。
- 验证真实镜像、架构、挂载、健康、最新前端资源及相关 API 的认证边界；不创建管理员、不启动真实媒体下载。

## 验收

- [x] OCI 实例仍为已授权目标且运行。
- [x] 冻结源码逐文件摘要与远端构建输入一致。
- [x] 所需自有镜像构建通过，实际容器运行新镜像。
- [x] 数据库一致性、管理员状态、原挂载和额外容器保持。
- [x] NAS HTTPS 健康与前端资源通过，下载设置 API 确认部署且保留授权。
- [x] 回退材料、实际验证及边界写入 summary.md，隐私扫描和 diff 检查通过。

## 方案与步骤

1. 本地代码/历史记录及 OCI/远端只读盘点，确定更新集合。
2. 冻结源码并上传独立暂存路径；ARM64 构建，保留当前运行版本。
3. 停止相关写入进程、备份状态，原子发布输入并仅重建需要更新的服务。
4. 独立验证源站与 Cloudflare HTTPS、数据和其他服务，整理操作与回退记录。

## 约束与来源

现有部署记录：../12-12-oracle-auto-compose/summary.md、../12-12-oci-n8n-https/maintenance.md。现有产品修改验收：../12-13-download-runtime-settings/summary.md、../12-13-jmcomic-address-settings/verification.md。运维遵循 .trellis/spec/backend/runtime-contract.md、backup-contract.md 及 guides/private-connection-records-guide.md。仅执行本次部署必要检查，不修改产品功能或重写已提交源码。
