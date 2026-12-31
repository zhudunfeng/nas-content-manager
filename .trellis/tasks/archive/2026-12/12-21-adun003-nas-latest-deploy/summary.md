# ADUN003 最新 NAS 发布结果

## 实际交付

已在 OCI ADUN003 原机构建并通过现有 Docker Compose 上线 auto 提交 `8606076330341f8df0aea01e6212432caa205538`。本地 origin/auto 与冻结 HEAD 一致，产品工作树无未提交业务修改；472 个源文件逐一匹配 Git 原始 blob，源码摘要 `6876bbbd51f442a5a1b3c560530414decf2152ff77e64c94633d817d532f8d36`。

- 当前 NAS 镜像：`nas-content-manager:latest-6876bbbd51f4`。
- ARM64 image ID：`sha256:3caccc05e8bbbfa2cfed55afe1b43eea43822fc561e701024d02e5a6482ca005`。
- 实际 `/app/nas` SHA256：`942d31fb444eae426e78e700df9293bf88b39b33fa7760648f760312565c60a5`。
- 最新图片、漫画散图与 CBZ 上传阶段取消正文解码及像素限制，移除前端像素配置，保留签名、字节大小、归档结构和原有读取边界；历史设置与回执兼容。
- 只替换 NAS 容器。其余 14 个容器的 ID、镜像、启动时间、环境、挂载、网络及端口保持；现有 worker 的 FFmpeg 修复和实际二进制保留。
- `/mnt/data/nas_data/{collection,data,uploads}` 直接绑定、UUID、ext4/rw、UID1000 权限及七处 effective Compose 存储绑定在前后均通过。未重启 Docker/实例，未删除镜像、缓存或数据。

公网 `NET_HOST_0052`、`NET_HOST_0068`、`NET_HOST_0069` 的正常证书 HTTPS 与健康均通过，匿名上传设置请求为401；每个域名的44个前端文件与候选绑定。code-server 与 n8n 公网健康继续正常。

## 验证证据

- `oci-identity.json`、`inventory.json`：OCI 与 IMDS 目标身份、部署前15容器及实际镜像、数据盘、170个终态执行端操作。
- `source-manifest.json`、`staging.json`、`build-progress-3.json`：精确源码、110文件 worker/helper 闭包未变，真实原机构建终态 `complete && passed`；前端 npm ci/类型检查/build、Go build/vet/test 及镜像构建全部 exit0。当前 Go 包无保留单元测试，go test 属编译检查。
- `candidate-diagnosis.json`：原版设置验收器 schema12 断言失败；仅隔离挂载副本精确调整为13后78项通过，原版生命周期66项通过。原始失败保留，冻结源码未改。
- `candidate.json`：复用上述144项真实服务断言，绑定实际候选 binary/verifier/image/source；原数据库副本、live一致读、新副本、候选启动后副本全部所选事实相等。schema13、正常启动/退出、完整性检查通过。
- `foreign-keys-before.json`、`sqlite-diagnosis-4.json`：部署前已存在4条外键违规，涉及 `comic_chapter_items` 与 `jobs`；完整性为ok。完整违规行集合只留服务器私有目录，固定SHA `52f39ea29bff8a3d4d68ab9284414ec3fd3e6a65e463c4d8729fa906104e18e6`。候选、live、停机快照、正式部署后均严格匹配该集合，jobs及comic相关行摘要也保持。未修复或删除这些记录，不能报告外键零违规。
- `rollout-final.json`、`verification.json`：在独立 retry-1 目录完成一致停机快照、发布15个语义差异源文件、只改NAS镜像并恢复健康；账号/会话/进度/媒体索引/上传/漫画/job等事实摘要、worker操作/设置/身份、受保护文件保持。停止时数据库schema仍13，未自动恢复历史数据库。
- `public-final.json`：三域源站/公网健康200、匿名401、44资产、别名精确Origin允许/外部Origin拒绝、code-server/n8n200。源HTML逐字一致；公网只剥离观测到的精确Cloudflare Analytics beacon再逐字比较，其它静态文件原字节相同。
- `storage-preflight.json`、`storage-final.json`：前后七项直接绑定与数据盘护栏全部通过。
- `review.md`、`completion-check.json`、`privacy-check.json`：独立审查无剩余阻断，Python3.8语法、证据JSON、diff和连接隐私检查通过；没有生成待保留临时单元测试类。

## 失败记录与可复用决策

首次候选的数据库备份检查拒绝既有外键违规，发生于候选应用尚未运行时。经只读诊断保留该失败，默认检查仍拒绝非零；本次同schema发布只显式接受已证明的完整旧异常集合，任何新增/变化仍拒绝。没有通过修改生产数据满足验收。

首次正式切换确实发布并启动了候选，随后完整 HostConfig 比较因空 DNS 数组表示差异触发自动回退。`rollout.json` 保留 `passed:false`；其中默认 `sourceFilesPublished:[]` 不是“未曾发布”的证明。`rollout-trace.json`、`rollout-dns-diagnosis.json` 证明切换后回退及 `Dns/DnsSearch/DnsOptions` 原 `[]`、重建后 `null` 的精确差异。`recovery-verification.json` 独立证明15个源成员、配置、原镜像健康、全部数据库事实及worker状态恢复。

只规范化上述三个空可选数组，非空值继续完整比较；在全新 retry-1 目录保留独立快照、基线及结果，原基线与首次失败不覆盖。重试只更新已回退NAS的容器基线，另外14容器始终对照原始记录。重试记录实际 phase、attempted/published/restored成员，未重复构建或144项已通过行为验证。

初版公网检查因浏览器UA触发Cloudflare Analytics注入而误报仅首页字节不同，原始 `public-before.json` 和独立HTML诊断保留；精确限定统计脚本后基线与最终均通过，没有修改Cloudflare配置。旧运输器共享target.json导致并行只读诊断一次KeyError，已改为report路径摘要隔离目标文件；生产变更串行执行。

长期规则回写 `.trellis/spec/backend/runtime-contract.md` 的OCI更新情境，包括验证器过期预期、严格既有外键例外、统计脚本字节验收、空DNS语义及独立重试证据。

## 维护与回退

连接统一 `ssh instabox`，真实连接值只在忽略的 `.trellis/local/instabox-connection.md`。本轮源、有效脚本、私有配置、源原件、一致SQLite备份及结果位于服务器 `/opt/nas-content-manager/.runtime/deploy/nas-latest-8606076/`；成功切换的独立材料在其 `retry-1/` 子目录。初始ops与修正后的有效ops均保留，见 `operation-sources.json` 和 retry-1 中脚本。

立即前一NAS镜像 `nas-content-manager:comic-cancel-6029b98d`、ID `sha256:389c026aa0266cd9cc2fba0faef7ec7b8f5df7b86f0e23b31840d68ed32e2cf8` 在本轮保留。未来回退需重新核实该镜像存在、UUID/挂载正确、worker无活动任务、当前源/配置仍属于本次发布且schema13兼容，再恢复本轮源成员与 host overlay 并仅重建NAS；保留上线后的数据库写入，不能直接覆盖历史DB。更早历史回滚标签可能已由此前授权清理删除，不能假设存在。

## 未完成事项与下一步

本次部署目标已完成。4条既有关联异常未修复，后续应单独分析根因和记录归属；原始设置验证器的schema12断言仍在冻结产品源中，后续开发可修正。未做生产登录、真实大媒体上传/上游下载、全历史重复Origin头矩阵、断电或实例重启验收。没有Git提交或自动归档，保留无关工作区改动。

> `NET_` 网络端点与来源见[本地记录](../../../../local/markdown-network-endpoints.md)。
