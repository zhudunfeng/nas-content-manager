# Journal - codex (Part 1)

> AI development session journal
> Started: 2026-12-12

---



## Session 1: Oracle auto 完整部署与公网规则诊断

**Date**: 2026-12-12
**Task**: Oracle auto 完整部署与公网规则诊断
**Branch**: `auto`

### Summary

auto da80933 在新 ARM64 主机部署九容器，431源码/41静态资源/schema12/worker能力验收通过；公网TCPNET_PORT_0002和TCPNET_PORT_0003超时，主网卡未观察到对应SYN，带标记UDP探测未到达。浏览器URL校验强制中止，云规则实际字段待核对；保持任务in_progress，不归档不提交。总结 .trellis/tasks/archive/2026-12/12-12-oracle-auto-compose/summary.md，证据 verification.json 与 network-diagnosis.json。

### Main Changes

(Add details)

### Git Commits

(No commits - planning session)

### Testing

- [OK] (Add test results)

### Status

[OK] **Completed**

### Next Steps

- None - task complete


## Session 2: 安装本机 OCI CLI 3.98.0

**Date**: 2026-12-12
**Task**: 安装本机 OCI CLI 3.98.0
**Branch**: `auto`

### Summary

独立安装至 D:/devtools/oci-cli，官方 wheel 摘要、版本、帮助、NSG规则帮助、pip check 与用户 PATH 验证通过。云认证尚未配置，未更改云资源；父部署任务公网验收继续。证据 .trellis/tasks/archive/2026-12/12-12-oci-cli-install/verification.json，总结同目录 summary.md。未归档，未提交。

### Main Changes

(Add details)

### Git Commits

(No commits - planning session)

### Testing

- [OK] (Add test results)

### Status

[OK] **Completed**

### Next Steps

- None - task complete


## Session 3: 完成 OCI 公网入站与网页验收

**Date**: 2026-12-12
**Task**: 完成 OCI 公网入站与网页验收
**Branch**: `auto`

### Summary

OCI认证有效。实际发现原三条规则来源为NSG自身且限制源端口，保留既有规则并补齐CIDR NET_IP_0003、源端口不限的TCPNET_PORT_0002/TCPNET_PORT_0003/UDPNET_PORT_0003；独立回读7条规则。公网首页、健康、41份静态摘要、同源401/跨站403通过。UDP DHT未获应答，SSH握手关闭未重新验收容器；首次管理员及个性化配置仍待用户。证据 .trellis/tasks/archive/2026-12/12-12-oracle-auto-compose/oci-network-after.json、oci-network-final.json、public-check.json；总结同目录summary.md。任务交付完成，未归档或提交。

### Main Changes

(Add details)

### Git Commits

(No commits - planning session)

### Testing

- [OK] (Add test results)

### Status

[OK] **Completed**

### Next Steps

- None - task complete


## Session 4: OCI 放行 TCPNET_PORT_0007 与 TCPNET_PORT_0004

**Date**: 2026-12-12
**Task**: OCI 放行 TCPNET_PORT_0007 与 TCPNET_PORT_0004
**Branch**: `auto`

### Summary

已核对实例VNIC和单实例NSG，通过OCI新增来源NET_IP_0003、源端口不限的有状态TCPNET_PORT_0007与TCPNET_PORT_0004，原八条规则保留，独立回读共十条。TCP探测握手完成但NET_PORT_0007HTTP关闭、NET_PORT_0004HTTP超时；SSH协商关闭，当前Docker映射未能重新读取。云端放行完成，未修改服务监听。证据 .trellis/tasks/archive/2026-12/12-12-oracle-admin-ingress/；总结同目录summary.md。未提交或归档。

### Main Changes

(Add details)

### Git Commits

(No commits - planning session)

### Testing

- [OK] (Add test results)

### Status

[OK] **Completed**

### Next Steps

- None - task complete


## Session 5: 完成 Docker 管理端口公网入口

**Date**: 2026-12-12
**Task**: 完成 Docker 管理端口公网入口
**Branch**: `auto`

### Summary

原MoviePilot19130与Jackett19117由固定助手管理且回环绑定。恢复物理网卡SSH后新增持久Compose服务nas-admin-ingress，仅绑定实际VNIC地址并转发这两个端口，保持原九容器身份/镜像/端口及助手ready。增加指定两端口宿主INPUT单条持久规则，复用本地固定镜像、UID1000、只读与有界资源。公网MoviePilot200、Jackett测试Cookie与重定向后登录页200、主应用健康200。证据 .trellis/tasks/archive/2026-12/12-12-oracle-admin-ingress/docker-after.json、docker-public-check.json，部署审阅副本同目录deploy/，回退同目录summary.md。任务完成，未提交或归档。

### Main Changes

(Add details)

### Git Commits

(No commits - planning session)

### Testing

- [OK] (Add test results)

### Status

[OK] **Completed**

### Next Steps

- None - task complete


## Session 6: 完成 Cloudflare HTTPS 回源与 Caddy 维护记录

**Date**: 2026-12-12
**Task**: 完成 Cloudflare HTTPS 回源与 Caddy 维护记录
**Branch**: `auto`

### Summary

已完成 Docker Caddy 标准80/443、有效自动证书、Cloudflare Full (strict)及HTTPS来源。真实入口41份资源核对（40份精确、首页已知Analytics转换）、32项来源断言通过；最终只读配置校验及11容器健康证据已保存。用户自行登录，自动化未使用凭据。维护/回退见 .trellis/tasks/archive/2026-12/12-12-cloudflare-nas-https/maintenance.md；总结和限制见同目录 summary.md。未提交Git或归档。

### Main Changes

(Add details)

### Git Commits

(No commits - planning session)

### Testing

- [OK] (Add test results)

### Status

[OK] **Completed**

### Next Steps

- None - task complete


## Session 7: 增加 MoviePilot HTTPS 域名代理

**Date**: 2026-12-12
**Task**: 增加 MoviePilot HTTPS 域名代理
**Branch**: `auto`

### Summary

NET_HOST_0053 已通过同一Docker Caddy转发到宿主NET_PORT_0007对应的容器NET_PORT_0001；DNS橙云已正确，未改云规则。仅HTTPS代理重建，其他十容器身份/镜像不变。有效证书、Cloudflare页面200及15份入口资源精确比较、原NAS健康和已有Chrome域名登录页已验证。配置、证据、回退与限制见 .trellis/tasks/archive/2026-12/12-12-moviepilot-https/summary.md。未登录或修改产品设置，未提交Git或归档。

### Main Changes

(Add details)

### Git Commits

(No commits - planning session)

### Testing

- [OK] (Add test results)

### Status

[OK] **Completed**

### Next Steps

- None - task complete


## Session 8: OCI 部署 n8n 与独立 HTTPS 域名

**Date**: 2026-12-12
**Task**: OCI 部署 n8n 与独立 HTTPS 域名
**Branch**: `auto`

### Summary

已通过 ssh instabox 部署独立 /opt/n8n Compose：固定 n8n3.5.6、匹配外部运行器及 PostgreSQL18.7；Cloudflare NET_HOST_0054 Proxied 与 Caddy HTTPS 完成。主就绪、broker/runner健康、9份资源、注册保护、空注册400及重建持久性通过；原NAS/MoviePilot正常，其他十旧容器身份不变。用户自行创建管理员，首次访问口令只存忽略的本机私有文件，未建账号或真实工作流。配置、证据、维护/回退与剩余验收见 .trellis/tasks/archive/2026-12/12-12-oci-n8n-https/summary.md；长期契约写入 runtime-contract；未Git提交或归档。

### Main Changes

(Add details)

### Git Commits

(No commits - planning session)

### Testing

- [OK] (Add test results)

### Status

[OK] **Completed**

### Next Steps

- None - task complete


## Session 9: OCI 免费计算与存储额度只读核查

**Date**: 2026-12-13
**Task**: OCI 免费计算与存储额度只读核查
**Branch**: `auto`

### Summary

已核查大阪主区域全部可访问区间，ADUN003为1 OCPU/6GB，cp策略限制2/12；PAYG订阅与官方付费A1规则核对，卷150/200GB，尚余50GB。现有计算/卷报表费用0，两个非当前卷产生历史存储费0.032775661604SGD，GET404边界已记录。云资源无变更；完整查询、汇总对账、1728文件隐私扫描通过。来源 .trellis/tasks/archive/2026-12/12-13-oci-free-quota-audit/summary.md 与 verification.json。未归档、未提交。

### Main Changes

(Add details)

### Git Commits

(No commits - planning session)

### Testing

- [OK] (Add test results)

### Status

[OK] **Completed**

### Next Steps

- None - task complete


## Session 10: 分析 JMComic 与 Huangguo 下载限制

**Date**: 2026-12-13
**Task**: 分析 JMComic 与 Huangguo 下载限制
**Branch**: `auto`

### Summary

完成源码静态限制清单，报告见 .trellis/tasks/archive/2026-12/12-13-jmcomic-huangguo-download-limits/research/download-limits.md。确认默认共享2任务、45分钟获取、UAV原文件半预算、常规3次执行、JMComic整本10000页硬上限与Huangguo续传摘要/搜索深度限制；补充3份既有spec。codegraph索引425文件，81条源码路径与行号引用静态核验通过，Trellis context验证及git diff --check通过；未执行实际下载或目标验收，业务代码未改，无新单元测试。

### Main Changes

(Add details)

### Git Commits

(No commits - planning session)

### Testing

- [OK] (Add test results)

### Status

[OK] **Completed**

### Next Steps

- None - task complete


## Session 11: JMComic动态地址与自动更新回显

**Date**: 2026-12-13
**Task**: JMComic动态地址与自动更新回显
**Branch**: `auto`

### Summary

交付来源六类地址动态编辑、默认开启API与图床更新、实际地址和时间前端回显；72项地址集成、106项基础回归、97项浏览器和真实2.7.12依赖离线验证通过，Go/Vue构建通过。配置与观察分离、任务冻结、Windows压缩启动及同秒迟到快照排序规则已写入spec。证据与边界见.trellis/tasks/archive/2026-12/12-13-jmcomic-address-settings/summary.md和verification.md。未提交、未部署、未访问真实站点。

### Main Changes

(Add details)

### Git Commits

(No commits - planning session)

### Testing

- [OK] (Add test results)

### Status

[OK] **Completed**

### Next Steps

- None - task complete


## Session 12: 下载限制前端即时配置与安全恢复

**Date**: 2026-12-13
**Task**: 下载限制前端即时配置与安全恢复
**Branch**: `auto`

### Summary

交付66项动态设置，原请求/实际预算分离，同任务安全恢复，JM106/黄果56/UAV137/地址72/core56及Vue通过；临时单测已清理。真实站点/Docker/NAS与原生HLS网络专项待验，未提交部署。来源 .trellis/tasks/archive/2026-12/12-13-download-runtime-settings/summary.md

### Main Changes

(Add details)

### Git Commits

(No commits - planning session)

### Testing

- [OK] (Add test results)

### Status

[OK] **Completed**

### Next Steps

- None - task complete


## Session 13: OCI部署 auto 最新下载设置与地址配置

**Date**: 2026-12-13
**Task**: OCI部署 auto 最新下载设置与地址配置
**Branch**: `auto`

### Summary

auto a546716 两个ARM64自有镜像已更新，14容器正常，另外12容器身份不变；42份资源与数据库完整性通过，66项设置接口认证探测通过。首次SQLite只读备份失败已保留证据并修正独立副本备份，私密材料仅留服务器。来源 .trellis/tasks/archive/2026-12/12-13-oci-latest-deploy-1213/summary.md；未提交未归档。

### Main Changes

(Add details)

### Git Commits

(No commits - planning session)

### Testing

- [OK] (Add test results)

### Status

[OK] **Completed**

### Next Steps

- None - task complete


## Session 14: 修复 Huangguo 并发分片尾部恢复

**Date**: 2026-12-13
**Task**: 修复 Huangguo 并发分片尾部恢复
**Branch**: `auto`

### Summary

修复分片内部开放式Range重试被中继拒绝；真实四并发十二片末尾断流恢复、18项边界及137项UAV集成通过。Windows/ARM64构建及独立审查通过；未部署OCI。任务证据：.trellis/tasks/archive/2026-12/12-13-huangguo-segment-stall/summary.md

### Main Changes

`uav_relay.go` 新增受预算和末尾校验约束的开放范围恢复，保留200整片重写和闭区间严格206的区别；新增可复用真实下载器/中继验证，并回写UAV规范与验证说明。详见本任务summary.md和verification.json。

### Git Commits

(No commits - implementation remains in the working tree)

### Testing

- [OK] 四并发十二片末尾断流恢复，596524字节及摘要一致，完整封装/解码通过；18项范围边界、137项UAV core通过。
- [OK] Go vet/全部包编译、Windows和Linux ARM64 worker构建、独立审查、临时Go覆盖源清理与连接信息隐私检查通过。

### Status

[OK] **Local implementation completed; task retained for review**

### Next Steps

- OCI容器尚未更新；后续部署须保留生产状态和回退镜像，任务记录未提交、未归档。


## Session 15: OCI上线Huangguo分片恢复修复

**Date**: 2026-12-13
**Task**: OCI上线Huangguo分片恢复修复
**Branch**: `auto`

### Summary

16:23仅更新采集worker；445文件冻结含未提交补丁，ARM64镜像及实际二进制核验；OCI内四并发十二片/完整解码/18边界通过。13个其他容器、66设置、17操作及197594478字节失败分片保持；公网健康和数据库通过。证据：.trellis/tasks/archive/2026-12/12-13-oci-huangguo-rollout/summary.md。未提交或归档。

### Main Changes

仅更新OCI采集worker，主应用持续运行；当前未提交补丁通过445文件摘要及镜像标签标识。备份、回退材料和验收见 `.trellis/tasks/archive/2026-12/12-13-oci-huangguo-rollout/summary.md`。私密材料只留服务器。

### Git Commits

(No commits - deployed working-tree patch; records remain uncommitted)

### Testing

- [OK] OCI ARM64候选运行时四并发十二片恢复、完整解码及18项边界通过，实际worker镜像/二进制核对一致。
- [OK] 14容器运行，13个其他容器身份保持；66设置、17操作、原失败分片、schema12与原业务数量保持，NAS/MoviePilot/n8n公开检查通过。

### Status

[OK] **Completed**

### Next Steps

- 上线完成；原失败任务未自动重试，用户可自行点击重试。旧镜像及服务器私密备份保留，未提交、未归档。


## Session 16: OCI NAS 双 HTTPS 域名上线

**Date**: 2026-12-19
**Task**: OCI NAS 双 HTTPS 域名上线
**Branch**: `auto`

### Summary

已将 nas1/NET_HOST_0069 反代现有8090；严格每站Origin验证后转换，应用与Compose不变。48项隔离预检和165项发布后来源检查、证书/Cloudflare/资源/旧站点全部通过，仅重建Caddy，其余13容器保持。记录 .trellis/tasks/archive/2026-12/12-14-nas-alias-https/summary.md；私有连接仅ssh instabox；未使用真实凭据登录、未下载媒体、未提交或归档。

### Main Changes

(Add details)

### Git Commits

(No commits - planning session)

### Testing

- [OK] (Add test results)

### Status

[OK] **Completed**

### Next Steps

- None - task complete


## Session 17: OCI 原机构建并上线 NAS 最新修改

**Date**: 2026-12-19
**Task**: OCI 原机构建并上线 NAS 最新修改
**Branch**: `auto`

### Summary

按用户要求在OCI原生ARM64 Docker构建auto/c9637ee，仅更新nas；前端类型/Vite和Go vet/test通过，134候选及142源站/公网来源检查通过，新像素设置懒加载资源三域名一致。其余13容器、schema12业务事实及worker/上传设置保持。精确Git归档需禁用autocrlf；回退只恢复镜像/源码不覆盖新DB写入。证据 .trellis/tasks/archive/2026-12/12-19-oci-native-latest/summary.md；实际连接仅ssh instabox；未提交或归档。

### Main Changes

(Add details)

### Git Commits

(No commits - planning session)

### Testing

- [OK] (Add test results)

### Status

[OK] **Completed**

### Next Steps

- None - task complete


## Session 18: OCI 漫画与视频回收目录写权限修复

**Date**: 2026-12-14（客户端日期；目标机观测时间保留在验收JSON的UTC字段）
**Task**: `.trellis/tasks/archive/2026-12/12-19-oci-recycle-write/`
**Branch**: `auto`

### Summary

OCI 最终机器覆盖硬编码 complete 为只读；修复该行遵循访问模式，并仅在私有环境启用完成子树RW，重建同镜像NAS。根因、实际交付、复用决策和边界见 [任务总结](../../tasks/archive/2026-12/12-19-oci-recycle-write/summary.md)，恢复流程见 [维护说明](../../tasks/archive/2026-12/12-19-oci-recycle-write/maintenance.md)。长期规则见 [回收合同](../../spec/backend/recycle-contract.md)。

### Testing

[应用证据](../../tasks/archive/2026-12/12-19-oci-recycle-write/apply-result.json) 和 [最终验收](../../tasks/archive/2026-12/12-19-oci-recycle-write/verification.json) 均通过：129个父目录可写、漫画和视频两组文件/目录移动还原探针通过并清理、两个状态根拒写；13个其他容器、182媒体等业务事实与设置保持，三个NAS域名和原产品正常。独立检查见 [review.md](../../tasks/archive/2026-12/12-19-oci-recycle-write/review.md)，[隐私扫描](../../tasks/archive/2026-12/12-19-oci-recycle-write/privacy-check.json) 无秘密命中。无产品代码变更，未运行全量Go/Vue测试。

### Status and Next Steps

线上修复与目标验收已完成；没有调用真实媒体回收API或移动用户媒体，用户可刷新重试。未提交Git或归档；当前任务指针保留给并行漫画分集规划。用户可在审阅这些运维记录与规范后自行提交。


## Session 19: 修复漫画1498282预览并在OCI上线

**Date**: 2026-12-14（客户端日期；目标机UTC时间见JSON）
**Task**: `.trellis/tasks/archive/2026-12/12-19-comic-preview-1498282/`
**Branch**: `auto`

### Delivery and Decisions

漫画1498282专辑标注185与当前目录182不一致，旧等式拒绝预览，应用又隐藏具体422原因。已改为当前完整冻结目录计数，显示来源统计差异及未列出页面无法确认，保留逐页清单/损坏/缺页/漂移/预算发布门禁；安全422原因可见。详细实际交付、边界及来源见 [任务总结](../../tasks/archive/2026-12/12-19-comic-preview-1498282/summary.md)，维护/回退见 [runbook](../../tasks/archive/2026-12/12-19-comic-preview-1498282/deploy/runbook.md)。

### Verification

本地core107、专项27、真实依赖离线bridge、browser25与16截图通过；OCI原机构建与实际新镜像隔离回归通过，1498282元数据预览200/182+185。仅NAS和worker更新，其他12容器、回收RW/状态RO、数据库/来源配置/设置保持；3域名和142项Origin检查通过。142条worker文件字节差异只读确认均为既有启动operation.updatedAt刷新，其他字段与终态保持，0新增。原始false证据保留，复核无未决问题。来源：[completion-check](../../tasks/archive/2026-12/12-19-comic-preview-1498282/completion-check.json)、[独立检查](../../tasks/archive/2026-12/12-19-comic-preview-1498282/review.md)。

### Status and Next Steps

修复与上线完成，用户可刷新重试预览并依据差异提示决定是否采集当前目录。没有真实下载该作品或创建生产会话，不证明来源未列出的页面。未提交或归档，当前任务指针仍归并行漫画分集规划；用户可审阅后自行提交代码和记录。


## Session 20: OCI上线NAS漫集最新版本

**Date**: 2026-12-19
**Task**: OCI上线NAS漫集最新版本
**Branch**: `auto`

### Summary

已在OCI原机构建并部署auto@0495ec6。122项候选回归及生产库副本41旧表迁移保持通过；NAS-only切换到schema13，其余13容器保持，3域名和142项Origin检查通过。备份与完整证据见 .trellis/tasks/archive/2026-12/12-19-oci-latest-comic-series/summary.md 和 completion-check.json；目标机UTC证据与客户端日期上下文分别保留。未提交、未归档，保留并行漫画任务指针。

### Main Changes

(Add details)

### Git Commits

(No commits - planning session)

### Testing

- [OK] (Add test results)

### Status

[OK] **Completed**

### Next Steps

- None - task complete


## Session 21: 修复OCI漫集取消错误并优化查询

**Date**: 2026-12-19
**Task**: 修复OCI漫集取消错误并优化查询
**Branch**: `auto`

### Summary

已修复并部署auto@0495ec6上两个未提交补丁，源6029b98d。四handler正常取消不写ERROR/500，真实错误保留；任务路径预筛与同页摘要批量化，同副本实际配置旧请求45秒截止未完成、优化约5.4秒，172发布谓词Item集合一致。OCI候选79项含jobs-idle前置通过，schema13和16组事实/143操作保持，3域名142Origin通过，观察约188秒无ERROR。临时单元源已按路径清除，详情 .trellis/tasks/archive/2026-12/12-19-comic-series-cancel/summary.md；未提交/归档、保留并行任务指针，目标UTC与客户端日期分别保留。

### Main Changes

(Add details)

### Git Commits

(No commits - planning session)

### Testing

- [OK] (Add test results)

### Status

[OK] **Completed**

### Next Steps

- None - task complete


## Session 22: ADUN003 数据卷连接与持久挂载

**Date**: 2026-12-19
**Task**: ADUN003 数据卷连接与持久挂载
**Branch**: `auto`

### Summary

现有100GiB数据卷连接为精确目标设备，GPT/ext4挂载到/mnt/data，约98G可用，节点自动登录与UUID网络挂载和读写验收通过，原根及14容器身份和启动时间不变。历史初始化前fuser用法缺口已保留，挂载前修正新检查通过；未重启或缺盘测试。证据见.trellis/tasks/archive/2026-12/12-19-adun003-data-volume/summary.md；只使用ssh instabox私有入口，不提交不归档。

### Main Changes

(Add details)

### Git Commits

(No commits - planning session)

### Testing

- [OK] (Add test results)

### Status

[OK] **Completed**

### Next Steps

- None - task complete


## Session 23: ADUN003 NAS迁移并直接绑定新数据位置

**Date**: 2026-12-19
**Task**: ADUN003 NAS迁移并直接绑定新数据位置
**Branch**: `auto`

### Summary

三目录迁移和兼容软链完成，两个容器直接绑定新盘；22表与上传/回收身份保持，三域96条Origin断言通过，其他12容器保持。证据：.trellis/tasks/archive/2026-12/12-19-adun003-nas-data-migration/summary.md；未重启、未删除原副本、未提交。

### Main Changes

# ADUN003 NAS 数据迁移交付记录

## 目标与决定

用户明确授权迁移 collection、data、uploads 到 `/mnt/data/nas_data` 下对应目录，原位置保留兼容软链接；后续又明确要求容器部署**直接绑定新数据位置**。本轮选择显式 Compose 新宿主绑定，原软链接仅用于旧运维入口。容器内路径和已有 RO/RW 边界保持。

## 已执行证据

- `inventory.json`、`probe.json`：OCI/IMDS 与已挂载 UUID 确认，三个源约 6.21 GB，只有 NAS 与采集执行端引用目标目录，其余 12 个容器不在变更范围。
- `precopy.json`：在线预同步完成，没有停止服务，不把活动副本当一致性备份。
- `stage-final.json`：真实 Compose 2.35.1 合并后仅七处绑定源及不自动建目录语义变化；镜像、网络、端口和环境保持。生产环境尚未切换的暂存阶段有独立记录。
- `quiesce-final.json`：两个写入方退出、宿主残余占用检查通过，rsync 完整 checksum 差异为空，静止源/目标数据库 44 个业务表完全相等，schema13、完整性与外键通过，143 个 worker 操作均终态。
- `identity-dry.json`：28,906 个对象完整内容、元数据、ACL/xattr、硬链接关系等价；数据库含 sqlite_sequence 的 45 表一致。计划只改变 upload_targets、uploads、recycle_entries 物理身份及两个 marker；1 个根、2 个目标、13 条上传、1 个仍存在会话、1 条回收记录的 33 页，41 个身份映射。全部非身份事实保持。计划 SHA256 为 `58d462c005d6fd539d74f879c2a0f38cbfce78df1c7676ba1df19581c967968e`。

- `identity-apply.json`：实际 plan/tree/before 与 dry 相同，实际 after 精确等于计划 after；41 个身份映射和两个 marker 按白名单更新，masked 全库事实、schema、全部行数、源库字节与源 marker 保持。只写新副本，没有更改正常产品校验。
- `cutover.json`：原目录保留到 root 私有 `originals/`，三个兼容软链接已安装，原 `.env` 上追加存储覆盖与新根；仅重建 NAS 和 worker，沿用原镜像，未重启 Docker。
- `verify.json`：NAS healthy，实际七项挂载来源与新盘设备/inode 一致，原读写边界保持；其他 12 个容器 ID、StartedAt、Image 和完整配置保持。143 份 worker 操作文件集合和全部业务字段保持，仅产品启动逻辑正常更新 `operation.updatedAt`，且均落在本轮启动与验证窗口内。数据盘 `98G / 已用5.9G / 可用93G`，系统盘仍为 `49G / 已用23G / 可用26G`。
- **最终公网/运行态验收为 `acceptance-retry3.json`**：读取活动数据库真实 WAL，22 张关键业务表与身份转换计划 after 完全相同。schema13、完整性、外键通过；UID/GID1000 可遍历并读取上传及回收对象；1 根、2 目标、13 上传、1 会话、1 ready 回收的 33 页身份/元数据正确。三个 NAS 域名健康200、匿名受保护接口401、各32条Origin断言通过；入口只含已核实 Cloudflare 统计脚本差异和标签间空白，JS/CSS字节摘要与本机源站一致。两容器日志双通道共21条结构化启动日志无ERROR。未登录、未新建上传或下载、未恢复或删除用户媒体。

失败阶段证据原样保留；文件名含 final 但 `passed=false` 的报告不视为通过。独立复核见 `review.md`，本地收尾证据见 `completion-check.json` 与 `privacy-check.json`。

## 后续部署修改

- `deploy/compose.oci-storage.yaml`：新真实宿主路径七项长语法绑定，禁止自动建目录，主应用采集根只读、完成区延续 rw、令牌只读。
- `scripts/verify_oci_storage.py`：真实挂载 UUID、路径与 UID1000 权限检查，最终有效 Compose 检查，独立无 Docker 开机检查。
- `scripts/deploy_oci.py`：默认只检查；显式 apply 后只更新已验证的现有本地镜像，默认仅 NAS，worker 需 include-worker。
- `deploy/systemd/docker-oci-storage.conf`：Docker 全局启动挂载依赖和 ExecStartPre 身份检查；当前只 daemon-reload，不重启 Docker。下次 daemon 启动其他容器也会等待数据盘，缺盘时系统可启动而 Docker 不启动空库。
- `.dockerignore`：排除上传、采集、引擎、run、数据和回退归档，防止构建带入媒体及凭据。源码传输仍必须使用白名单，不能用 dockerignore 代替发布包过滤。
- `docs/oci-storage-deployment.md`：明确绑定、身份迁移、后续发布、备份及回退；长期合同见 `.trellis/spec/backend/oci-storage-contract.md`。

## 踩坑与实际边界

1. 宿主旧版 SQLite 不支持 STRICT，因此改用既有可信 worker 镜像内现代 SQLite，不升级宿主或产品依赖。
2. Compose 规范化 JSON 省略 false；新绑定实际 `bind:{}` 对应禁止自动建目录，旧短语法为 true。原 `stage.json` 安全失败保留；修正语义比较且保留类型守护后重试通过。
3. Docker inspect 的挂载数组顺序不代表配置变化；原 `quiesce.json` 在停止前因数组顺序比较安全失败。按 Destination 排序后保持所有字段逐值核对，不忽略真实挂载变化。
4. 停机后仅有 library.db，无 WAL/SHM，但库头仍为 WAL。只读挂载中普通 mode=ro 尝试创建 sidecar 导致失败；原 `quiesce-retry.json`、数据库诊断记录保留。仅在真实停机且双端 WAL/SHM 均不存在时使用 immutable 读主库，绝不忽略活动 WAL。运行态检查仍读取真实 WAL 事务。
5. 文件相同不代表物理身份可移植。一次性离线转换先证明旧身份、全量复制和精确计划，apply 在任何写入前核对计划摘要；没有放松正常产品的上传或回收身份门禁。目标仅在计划匹配后切换 DELETE 日志以避免 root-owned sidecar，源库字节保持。
6. 旧 tar 对原 data 软链接默认可能只备份链接。今后必须先验证真实卷并受限解析到新 data 目录，停止全部写入方后备份真实内容；不能全局无范围跟随链接。
7. apply 远端成功后，本地收集器因执行期间编辑后续 verify 代码触发源 hash 守护，未落原报告。没有重跑 apply；从私有操作目录只读取回唯一原始成功报告，校对远端 state、计划、完整预期 after 后写入 `identity-apply.json` 并保留 collectionNote。该报告执行源摘要是原调用 `8103e4bd…`，不是后续 cutover/verify 的 `896a39f8…`；不能伪称两者相同。后续验收收集器改为先持久化报告、再判断本地源是否变化。
8. `acceptance.json` 在宿主 Python3.8 解释既有 Origin 检查脚本泛型注解时失败；`acceptance-final.json` 在读取公共API时失败，独立诊断确认默认 urllib User-Agent 收到Cloudflare 403纯文本，而明确 `NAS-Storage-Acceptance/1` 得200 JSON；`acceptance-retry2.json` 因新增严格HTML字节比较发现Cloudflare单一Analytics脚本而失败。最终仅为该子命令启用延迟注解与诚实验收UA；核实页面逐行差异后只剥离指定统计脚本和标签间空白，所有原Origin断言及JS/CSS字节比较保留，未改变Cloudflare、产品或权限规则。最终为 `acceptance-retry3.json`。
9. `docker logs` 可将产品stderr写入命令stderr，验收显式合并两通道并核对存在日志，不能用空stdout宣称无ERROR。实际本轮NAS有18条、worker有3条结构化启动日志。

## 备份与恢复边界

原三个目录切换后保留于实例 `/opt/nas-content-manager/.runtime/ops/adun003-nas-data-migration/originals/`，父目录 root 私有；原 .env、有效 Compose 和发布配置备份同样保存在该私有操作根。不上传私密目录或配置正文。连接统一使用 `ssh instabox`；真实连接值仅来自 `.trellis/local/instabox-connection.md`。

保留旧副本意味着暂时没有释放对应系统盘空间。验收不自动删除旧副本。后续存储回退必须停写，考虑新盘已产生的业务写入，复制最新数据并重新核对身份；不得直接用旧数据库覆盖新数据，也不得只撤销存储覆盖或 Docker guard 去运行空库。未执行实例重启、真实缺盘启动或故障回退演练。

## 本地验证与范围

两份维护脚本的 Python3.8 AST/编译、存储/Compose 拒绝矩阵和默认只检查行为均有隔离验证。身份转换 10 组夹具检查通过，WSL DrvFS 的 chmod/chown 有明确模拟边界，不能代替实际 Linux 静止副本校验；当前生产现代SQLite/full schema13的静止与运行态证据已补齐。临时夹具源已删除。产品代码和镜像未修改，本轮不重复 Go/前端构建。

当前任务指针保持 `.trellis/tasks/archive/2026-12/12-19-comic-series-plan`，本轮不提交、不归档。目标 UTC 证据照原样保留，未为匹配客户端日期而改写时间。

## 未完成与下一步

本轮迁移、直接绑定和无重启验收已完成。未执行实例/Docker重启、实际缺盘开机、故障回退或真实媒体写入演练；当前依赖与guard检查不替代这些验证。原系统盘数据副本保留，需另行决定清理。下次发布先按 `docs/oci-storage-deployment.md` 检查真实卷、构建所需候选镜像，再经维护入口更新；不重跑一次性身份转换，不使用旧脚本对软链接做数据库备份。


### Git Commits

(No commits - planning session)

### Testing

- [OK] (Add test results)

### Status

[OK] **Completed**

### Next Steps

- None - task complete


## Session 24: ADUN003正常重启与数据盘自动恢复验收

**Date**: 2026-12-19
**Task**: ADUN003正常重启与数据盘自动恢复验收
**Branch**: `auto`

### Summary

授权正常重启一次，iSCSI/UUID挂载在Docker前自动恢复，14原容器自动运行，7绑定、22表及三域96项Origin检查通过。证据：.trellis/tasks/archive/2026-12/12-19-adun003-nas-data-migration/reboot-completion-check.json。

### Main Changes

用户在迁移完成后明确授权实例重启，已执行一次正常systemctl reboot并核对新boot ID。

- 正确iSCSI会话与UUID数据盘自动恢复，挂载约9.89秒active，Docker约34.79秒active且本次启动guard退出0。
- 14个原容器ID/镜像/设置保持并自动运行，已有healthcheck全部健康；未手动恢复、未重建容器。
- 7处直接绑定仍指向新数据盘，143份worker操作仅启动updatedAt变化；22关键业务表和上传/回收身份保持。
- 三个域名共96条Origin断言、页面资源及匿名访问边界通过，两容器23条结构化启动日志无ERROR。
- 原未重启报告、前置expired白名单遗漏、重启中SSH拒绝及n8n预热报告保留；不把过渡失败改为成功。
- 来源：.trellis/tasks/archive/2026-12/12-19-adun003-nas-data-migration/reboot-completion-check.json、reboot-verify-attempt3.json、reboot-acceptance.json、summary.md。
- 未测试真实缺盘启动或故障回退；旧副本保留，不提交、不归档，其他任务指针保持。


### Git Commits

(No commits - planning session)

### Testing

- [OK] (Add test results)

### Status

[OK] **Completed**

### Next Steps

- None - task complete


## Session 25: ADUN003 code-server HTTPS与数据盘部署验收

**Date**: 2026-12-19
**Task**: ADUN003 code-server HTTPS与数据盘部署验收
**Branch**: `auto`

### Summary

独立Compose部署/opt/vscode，官方ARM64固定镜像，HOME与工作区直接绑定/mnt/data/vscode_data。公网vscode域名、认证/退出Secure Cookie、三份资源和同源WebSocket通过；编辑器重建保留数据，其他容器不变。任务证据.trellis/tasks/12-19-adun003-vscode；维护模板deploy/vscode与docs/oci-vscode-deployment.md，长期约束oci-vscode-contract.md。访问口令仅保存在本机忽略目录与服务器私密文件，历史失败完整保留。未提交或归档。

### Main Changes

(Add details)

### Git Commits

(No commits - planning session)

### Testing

- [OK] (Add test results)

### Status

[OK] **Completed**

### Next Steps

- None - task complete


## Session 26: ADUN003 code-server Java Node Python Go 工具链上线

**Date**: 2026-12-19
**Task**: ADUN003 code-server Java Node Python Go 工具链上线
**Branch**: `auto`

### Summary

通过ssh instabox原机构建固定来源ARM64派生镜像，预装SDKMAN Java21、nvm Node24、uv Python3.13、voidint-g Go1.27.5。断网新HOME及生产HOME编译执行、Bash与扩展PATH、重建持久化、公网认证/资源/WS均通过；15容器正常且其他14容器ID及启动时间不变。工具种子原子无覆盖初始化；中断复制/标记和shell块检测已审查。原失败与候选证据保留，维护文档/spec已同步。14脚本和3Shell检查及2094文本隐私扫描通过；未Git提交或归档。来源:.trellis/tasks/archive/2026-12/12-19-adun003-vscode-toolchains/summary.md

### Main Changes

(Add details)

### Git Commits

(No commits - planning session)

### Testing

- [OK] (Add test results)

### Status

[OK] **Completed**

### Next Steps

- None - task complete


## Session 27: 修复NAS视频插件FFmpeg启动探测并生产发布

**Date**: 2026-12-19
**Task**: 修复NAS视频插件FFmpeg启动探测并生产发布
**Branch**: `auto`

### Summary

完成有界启动重试与安全分类日志；OCI原机ARM64构建，隔离和生产能力/本地封装完整解码通过，143操作业务字段及其他14容器保持。证据：.trellis/tasks/archive/2026-12/12-19-prod-uav-ffmpeg/summary.md。未提交或归档。

### Main Changes

(Add details)

### Git Commits

(No commits - planning session)

### Testing

- [OK] (Add test results)

### Status

[OK] **Completed**

### Next Steps

- None - task complete


## Session 29: ADUN003上线auto最新NAS上传修改

**Date**: 2026-12-21
**Task**: ADUN003上线auto最新NAS上传修改
**Branch**: `auto`

### Summary

已原机构建并部署auto 8606076/源码6876bbbd；隔离144项上传行为、44精确资产、三域HTTPS及七存储绑定通过；14非目标容器和数据库/worker事实保持。保留原schema断言失败及DNS空值误判回退，独立retry-1成功。既有4外键异常未改，详细证据和回退在.trellis/tasks/12-21-adun003-nas-latest-deploy/summary.md。无提交或归档。

### Main Changes

(Add details)

### Git Commits

(No commits - planning session)

### Testing

- [OK] (Add test results)

### Status

[OK] **Completed**

### Next Steps

- None - task complete


## Session 30: 复核图片上传旧像素提示与HEIC误标

**Date**: 2026-12-21
**Task**: 复核图片上传旧像素提示与HEIC误标
**Branch**: `auto`

### Summary

确认实际运行新NAS binary942d31fb；用户头像2.png线上已入库，原文件SHA17c2ec19与本地附件及生产账本相同，已有Chrome实际图片显示正常。旧任务像素error来自升级前持久记录，一条显式重试后揭示两张jpg实际ftypheic格式不一致。未新建上传、改产品或重复部署；证据与限制见.trellis/tasks/12-21-upload-stale-pixel-error/summary.md，规格已补历史错误和真实文件验收边界。

### Main Changes

(Add details)

### Git Commits

(No commits - planning session)

### Testing

- [OK] (Add test results)

### Status

[OK] **Completed**

### Next Steps

- None - task complete


## Session 28: OCI ADUN003仅保留当前部署Docker镜像

**Date**: 2026-12-19
**Task**: OCI ADUN003仅保留当前部署Docker镜像
**Branch**: `auto`

### Summary

按用户只保留最新版要求，删除17个未使用镜像，32减至15；15个容器身份及健康、公网4入口保持。构建缓存5.375GB未清理，未宣称实际磁盘释放。证据：.trellis/tasks/12-19-adun003-docker-image-cleanup/summary.md。

### Main Changes

(Add details)

### Git Commits

(No commits - planning session)

### Testing

- [OK] (Add test results)

### Status

[OK] **Completed**

### Next Steps

- None - task complete


## Session 31: 移除图片上传格式与后缀一致性校验

**Date**: 2026-12-21
**Task**: 移除图片上传格式与后缀一致性校验
**Branch**: `auto`

### Summary

共享上传准入改为仅有界读尽原字节，保留32MiB、读取错误、清单后缀和CBZ完整性。生命周期73、核心56、真实JPEG5及临时单元6通过，原核心编排导出失败已保留并仅恢复证据。详见 .trellis/tasks/12-21-upload-image-extension-relax/summary.md。未部署生产、未转码HEIC、未提交或归档。

### Main Changes

(Add details)

### Git Commits

(No commits - planning session)

### Testing

- [OK] (Add test results)

### Status

[OK] **Completed**

### Next Steps

- None - task complete


## Session 32: OCI上线图片上传格式校验移除

**Date**: 2026-12-21
**Task**: OCI上线图片上传格式校验移除
**Branch**: `auto`

### Summary

OCI ADUN003原机构建auto 93ed94b，仅NAS更新到latest-0736c2e812dd。候选151断言、数据库副本、三域44资产、真实运行进程与七处直接绑定通过；14非目标容器和业务事实保持。原设置schema12失败与隔离schema13适配分别保留；4项既有FK异常保持未修复。详见 .trellis/tasks/12-21-oci-upload-extension-deploy/summary.md。未自动重试历史任务、未提交或归档。

### Main Changes

(Add details)

### Git Commits

(No commits - planning session)

### Testing

- [OK] (Add test results)

### Status

[OK] **Completed**

### Next Steps

- None - task complete


## Session 33: 修复生产图片预览与本地上传入口

**Date**: 2026-12-23
**Task**: 修复生产图片预览与本地上传入口
**Branch**: `auto`

### Summary

OCI 已发布独立图片预览修复。前端上传入口点击反馈通过本地浏览器故障复现和上传回归，尚未生产发布。证据见两个 Trellis 任务的 summary.md。

### Main Changes

(Add details)

### Git Commits

(No commits - planning session)

### Testing

- [OK] (Add test results)

### Status

[OK] **Completed**

### Next Steps

- None - task complete


## Session 34: 漫画详情加入漫集与 JMComic 增量下载

**Date**: 2026-12-24
**Task**: 漫画详情加入漫集与 JMComic 增量下载
**Branch**: `auto`

### Summary

已实现同库普通漫画手工追加漫集章节与 JMComic 增量差集预览；2026-12-24 Windows 夹具验证通过（漫集99、浏览器61、JMComic 148、核心基线64），临时 Go 单测已清除，真实站点与人工验收待执行。归档总结 .trellis/tasks/archive/2026-12/12-24-comic-album-jmcomic-incremental/summary.md。

### Main Changes

(Add details)

### Git Commits

(No commits - planning session)

### Testing

- [OK] (Add test results)

### Status

[OK] **Completed**

### Next Steps

- None - task complete


## Session 35: 能力设置影响说明收尾

**Date**: 2026-12-25
**Task**: 能力设置影响说明收尾
**Branch**: `auto`

### Summary

补齐 66 项下载和 18 项宿主配置影响说明及上传生效提示。主服务使用本地说明并验证其余执行端字段定义。双主题四宽度、真实保存及旧文案执行端兼容复验通过。目标 NAS 与桌面实际重启待验收。归档总结见 .trellis/tasks/archive/2026-12/12-25-settings-impact-help/summary.md。

### Main Changes

(Add details)

### Git Commits

(No commits - planning session)

### Testing

- [OK] (Add test results)

### Status

[OK] **Completed**

### Next Steps

- None - task complete


## Session 36: 优化漫集、剧集与合集详情加载性能

**Date**: 2026-12-25
**Task**: 优化漫集、剧集与合集详情加载性能
**Branch**: `auto`

### Summary

完成三类详情查询优化。同库本地 HTTP 对照匹配 17 个场景，API 与浏览器回归及核心基线通过。证据见 .trellis/tasks/12-25-media-detail-performance/summary.md，NAS 部署和实测待安排。

### Main Changes

(Add details)

### Git Commits

(No commits - planning session)

### Testing

- [OK] (Add test results)

### Status

[OK] **Completed**

### Next Steps

- None - task complete


## Session 37: 优化漫画阅读与分集导航高优先级路径

**Date**: 2026-12-25
**Task**: 优化漫画阅读与分集导航高优先级路径
**Branch**: `auto`

### Summary

交付章节版本、上下章、上下集、目录与 CBZ 页索引及请求级发布门禁优化。最终 HTTP 对照、漫集与剧集 API/浏览器、605 页阅读器及核心回归通过。证据见 .trellis/tasks/12-25-reader-navigation-performance/summary.md。NAS 部署待安排。

### Main Changes

(Add details)

### Git Commits

(No commits - planning session)

### Testing

- [OK] (Add test results)

### Status

[OK] **Completed**

### Next Steps

- None - task complete


## Session 38: 中优先级媒体加载优化

**Date**: 2026-12-25
**Task**: 中优先级媒体加载优化
**Branch**: `auto`

### Summary

剧集、合集、下载清单、下载与采集任务、待处理中心已完成本地回归。实测、限制和目标环境待验事项见 .trellis/tasks/12-25-media-workflow-list-performance/summary.md。

### Main Changes

(Add details)

### Git Commits

(No commits - planning session)

### Testing

- [OK] (Add test results)

### Status

[OK] **Completed**

### Next Steps

- None - task complete


## Session 39: 前端分包重构归档与维护规范

**Date**: 2026-12-27
**Task**: 前端分包重构归档与维护规范
**Branch**: `auto`

### Summary

页面、组件、业务逻辑、路由与会话按归属拆分；AGENTS.md 指向长期前端目录规范；历史本机浏览器证据、验证限制和生产待验事项见 [前端重构归档](../../tasks/archive/2026-12/12-27-frontend-view-module-refactor/summary.md)。

### Main Changes

(Add details)

### Git Commits

| Hash | Message |
|------|---------|
| `60314dd` | (see git log) |

### Testing

- [OK] (Add test results)

### Status

[OK] **Completed**

### Next Steps

- None - task complete

> `NET_` 网络端点与来源见[本地记录](../../local/markdown-network-endpoints.md)。
