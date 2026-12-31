# OCI 最新版本部署交付

2026-12-13 14:49（Asia/Shanghai）完成部署，14:50完成独立验收。冻结来源为 `auto` 提交 `a54671661a79ff6b6b9b3bc0b01f2867d31cf8af`；本次未修改产品代码，未提交或推送 Git，任务未归档。

## 实际交付

- OCI实时API核对实例ADUN003处于RUNNING，A1/1 OCPU/6GB，VNIC与忽略的本地SSH连接记录匹配；通过 `ssh instabox` 更新既有 `/opt/nas-content-manager`。未新增实例或变更云规则、配额。证据：[oci-target.json](oci-target.json)。
- 冻结并核对444份受跟踪构建输入，在独立暂存目录原生构建ARM64镜像。主应用和worker使用 `oracle-20261213-a546716` 标签及镜像revision标记，前端vue-tsc/Vite和两个Go构建均通过。[source-manifest.json](source-manifest.json)、[build-result.json](build-result.json)。
- 仅替换 `nas` 与 `nas-collection-worker`，带入66项下载策略设置及JMComic地址配置。helper代码无变化，其他12容器身份/镜像保持；14容器全部运行，有健康检查的容器均healthy。挂载、端口和环境变量映射全部保持，Caddy文件摘要保持。[rollout-result.json](rollout-result.json)、[verification.json](verification.json)。
- 公开入口 `NET_URL_0486`，健康200；42份新静态资源源站摘要全部匹配，Cloudflare非首页资产精确匹配，首页按既有Analytics变换单独验收资源引用。MoviePilot页面及n8n readiness均200。无需变更域名。[verification.json](verification.json)。
- 数据库schema12，integrity_check为ok、外键违反0；保留1账号、4媒体库、16媒体条目、3来源和15采集任务。管理员仍已初始化，不创建或重置账号。worker认证设置接口返回66字段/值、applying=0，web/JMComic/UAV能力可用；主应用设置GET/PUT在宿主和公网匿名请求均401。

## 备份与恢复

私密材料只在服务器 `.runtime/deploy/latest-20261213-a546716/`：原 `compose.host.yaml.before`、`source.before.tar.gz`、`state.before.private.tar.gz`、`library.before.db`、`baseline.private.json`。数据库备份摘要和一致性检查见 [backup-result.json](backup-result.json)。旧镜像标签保留。备份含账号哈希及私密状态，不能复制到任务记录或仓库。

完整状态包包含应用data、collection/secrets、worker private-state、机器配置等；不含大体积媒体/上传/完成目录和其他产品卷。它是本次更新的状态备份，不是整机灾难恢复备份。现有媒体及额外产品卷未改动。

回退前通过 `ssh instabox` 核对没有后续部署或配置变更，停止上述两个服务并保存回退前的新状态。恢复原机器镜像引用及原源码集合；对照冻结清单，仅移除本次新增、摘要仍匹配的源码文件，不能删除用户后来改动。执行 `docker compose config --quiet` 后用 `up -d --no-deps --no-build --pull never --wait --wait-timeout 120 nas-collection-worker nas` 启动旧镜像。schema12未改变，因此镜像/源码回退保留现有数据库；如需恢复历史业务状态，需单独决定并配套恢复数据库和相关私密状态，避免覆盖发布后的新写入。禁止down -v、全局prune或删除媒体/证书/产品卷。

## 踩坑、可复用决策和证据

1. 首次尝试在备份阶段遇到SQLite `unable to open database file`，尚未发布源码；异常处理恢复旧服务。即使进程已退出，WAL模式的只读目录也不能假设可重新打开。保留完整静止数据库及侧车，在独立可写副本回放并使用SQLite backup导出；不改变在线库挂载权限，不以immutable忽略在线WAL。隔离副本先验证通过后重试，第二次切换完成。证据：[rollout-result.json.attempt1](rollout-result.json.attempt1)、[backup-fix-probe.json](backup-fix-probe.json)。
2. 发布前独立脚本审查修复了部分源码覆盖失败未恢复、回滚停止失败阻断配置恢复两个问题。首次写入前标记发布阶段，保留原文件集合、追踪新增文件，回退各步骤分别记真实结果。新worker无Docker健康检查，不能只靠Compose的running；切换成功前实际认证读取新设置，并核对新镜像ID和未更新容器身份。
3. 长期约束已回写 `.trellis/spec/backend/runtime-contract.md` 的OCI应用更新场景。本地临时运维工具在忽略的 `.runtime/deploy/oci-latest-20261213/`，远端构建日志和完整基线只留服务器。独立镜像构建先完成，再短暂停机备份及切换，减少业务中断。

## 未验证边界和下一步

未使用个人账号执行真实站点搜索/下载，没有保存或改变现有下载策略；管理员可在“能力设置 → 下载限制与运行策略”使用新功能。此次不复跑既有产品集成测试，历史功能测试见 `../12-13-download-runtime-settings/summary.md`；本次新证据是实际ARM64镜像构建、部署及生产只读验收。浏览器会话未操作，未打开任何Chrome窗口。记录可供审阅后自行提交。

> `NET_` 网络端点与来源见[本地记录](../../../../local/markdown-network-endpoints.md)。
