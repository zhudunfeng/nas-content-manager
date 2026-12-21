# 在 OCI 原机构建并部署 NAS 最新修改

## 目标与授权

用户要求将当前 NAS 最新修改上线，并明确要求直接在 OCI 实例内构建和部署。发布源为当前 `auto` 分支最新受跟踪代码；本机只冻结和传输源码，不构建镜像。现有 SSH 入口使用 `ssh instabox`，真实连接值仅在忽略的 `.trellis/local/instabox-connection.md`。

## 已知上下文

- 当前 HEAD 为 `c9637ee`，工作区产品源码干净，仅现有 `.codegraph/daemon.pid` 修改。
- 精确 Git 对象归档并逐文件校验后，冻结 445 文件，内容清单摘要 `d8019ee27820effc11291cbbe368bd002ab7b56bf6b6309a91eba6724b6e4ee2`。语义差异为 5 个 app 文件、2 个 web 文件以及文档和验证脚本（见 `staging.json`）。
- worker 的 Huangguo 分片修复源码、已验收镜像保持一致；只构建/更新 `nas`，保留其余 13 个容器。首次归档发现 Windows autocrlf 造成字节差异，已禁用归档转换并逐成员对 Git blob；422 个线上旧文件仅换行差异，不为此重建或发布无关服务。
- 服务器本轮独立材料目录为 `.runtime/deploy/native-20261219-c9637ee-v2/`，首次诊断基线保留，不覆盖历史。
- 部署根 `/opt/nas-content-manager`，Compose 项目 `nas`；保留 helper 管理的产品、Caddy、独立 n8n/PostgreSQL/runners。
- 保留三个 NAS 域名及 MoviePilot/n8n 域名、HTTPS 证书卷、严格 Origin 规则、账号与全部媒体/任务/设置。

## 实施要求

- 先确认 OCI 目标身份、当前容器/镜像/有效 Compose、磁盘和内存、任务活动状态。
- 将冻结源码与完整摘要发送到独立服务器 staging，检测现有源码差异；仅重建确有产品差异的自有服务，不执行全栈更新。
- 在 OCI 原生 ARM64 Docker 内构建，用明确提交与内容摘要标签标识；保留旧镜像。构建完成并通过适用校验后才安排短暂停机。
- 发布前备份配置、源码成员及应用/worker 私有状态；SQLite 由可信容器现代 SQLite 以一致性备份方式核验，不忽略 WAL，不把私有材料导出到仓库。
- 切换仅允许目标服务镜像变化，挂载/环境/网络/端口保持；失败恢复旧镜像及原来源文件，不能覆盖后续编辑或历史数据库写入。
- 不新开浏览器，不创建或重置账号，不发起实际下载，不清理持久卷或全局 Docker 缓存，不自动 Git 提交或归档。

## 验收

- [x] OCI 目标身份、资源和运行基线已核实。
- [x] 当前 HEAD/源码清单冻结，远端哈希一致，镜像确实在 OCI 上构建成功并有实际 ARM64 镜像/二进制身份。
- [x] 最新上传像素设置功能的适用验证在候选环境通过，不修改生产设置。
- [x] 限定服务已切换并就绪，账号/库/媒体/任务及既有运行策略保持，无意外配置变化。
- [x] 三个 NAS HTTPS 入口、静态资源和来源校验通过，MoviePilot/n8n 及其他容器保持正常。
- [x] 完整记录实际交付、验证、限制与精确回退材料；工作区不包含秘密或真实 SSH 连接值。

## 参考

`.trellis/spec/backend/runtime-contract.md` 的自有 OCI 镜像更新和 NAS 别名场景；`.trellis/tasks/archive/2026-12/12-13-oci-latest-deploy-1213/summary.md`、`../12-13-oci-huangguo-rollout/summary.md`、`../12-14-nas-alias-https/summary.md`。
