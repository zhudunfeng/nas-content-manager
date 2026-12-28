# NAS auto 0b3ef69 生产发布验收

- 已在 OCI ADUN003 原生 ARM64 构建并部署本地与远端 auto 一致的提交 `0b3ef69c2e1a08276befa96494dbc1b13adf27bc`，冻结 375 个文件并逐项匹配 Git 对象。前端 Vue 类型检查、Vite 构建、Go vet/test 及实际非 root 镜像候选检查通过。
- 只更换 NAS 主容器，保持 14 个其他容器和 509 条采集执行端操作记录；执行端实际二进制与上一轮验收一致，且上一轮的漫画桥接 SHA256 等于冻结提交，助手依赖变化仅为主服务轮询路由。数据盘和全部 Compose 绑定经官方生产守护核对，通过校验。整本目录、现用漫画来源、新来源默认均为 40,000 页，保留其他下载预算。未提交新的线上采集任务。
- 一致 SQLite 备份存于生产私有发布目录的 `backup-2/library.db`。schema 14、已有四条外键违规的精确摘要和漫画业务行在发布后保持；历史快照仅供恢复，不应覆盖上线后写入。
- 第一次公网验收按首页原始摘要失败，自动恢复旧镜像且健康检查通过。复查证实边缘插入本仓库既有验证器已处理的 Cloudflare 统计脚本；最终要求源站原始首页、去除该唯一脚本的公网首页、所有 49 个资源逐域精确匹配，三域健康均为 200，没有改动 Cloudflare。
- 候选首轮静态检查用 `/index.html`，Go 将该路径重定向为 `/`；重新使用真实首页且明确检查下载退出状态，保留首轮证据。Windows 本机的代理链路在 SSH 握手前关闭；通过为本次 SSH 固定物理网卡出站恢复，沿用原身份和已知主机验证，未更改代理或防火墙。
- 来源：经 `ssh instabox` 查看 `/opt/nas-content-manager/.runtime/deploy/nas-auto-0b3ef69/` 下的 `source-manifest.json`、`build-result.json`、`candidate-result.json`、`rollout-first-public.json`、`rollout-result.json`。沿用规则参见 [发布合同](../../../../spec/backend/runtime-contract.md) 和 [存储合同](../../../../spec/backend/oci-storage-contract.md)。

- 已归档并核验旧镜像的标签与摘要，删除 3 个无引用历史镜像标签和 1 个临时构建镜像；留有引用的历史标签保留，全部 15 个生产容器身份与启动时间通过对账。回退镜像归档位于生产数据盘的 `/mnt/data/nas_data/image-rollback/before-auto-0b3ef69c2e1a.tar`。恢复需先导入已验收归档，再按私有 Compose 备份切回；不覆盖当前数据库。来源 [清理证据](cleanup.json)。
