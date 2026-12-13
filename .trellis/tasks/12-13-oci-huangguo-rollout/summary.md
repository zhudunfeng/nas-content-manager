# OCI Huangguo 分片修复上线

2026-12-13 **16:23（Asia/Shanghai）**切换并独立验收通过。目标为既有 ADUN003 / ap-osaka-1，OCI API确认RUNNING且VNIC匹配 `ssh instabox`。未变更实例、配额或网络规则。

## 实际交付

- 仅更新 `/opt/nas-content-manager` 的 Compose 服务 `nas-collection-worker`；主应用继续运行，其他13个容器的编号和镜像保持。
- 新镜像：`nas-collection-worker:oracle-20261213-hg-d62cac3057`；ARM64，实际image ID `sha256:f5278f59f54e735d26c46e53549bbed3e15d59fd1e6f8637312ad195542df8a7`。
- 实际运行二进制SHA256：`f372e8fd7a72365c649d4b2b5126da7f360109d8977e2dea6952e0e398b373f8`，与构建结果一致。
- 发布基线为 `auto / 09dfb95aae48bae33241cba67ffa8be6572fd928` 加明确未提交修复，完整445文件源码摘要 `d62cac3057d68587be67b57fa6c446f68096e3a94963ee9654591e8c85811d2e`。HEAD相对上次版本只有记录变化，实际产品差异仅 `internal/collectionworker/uav_relay.go`，因此未重建主应用或helper。
- 冻结源码、旧源码备份和本轮仅3个来源文件的发布都按摘要核对；Compose有效配置只改变worker镜像引用，挂载、端口、环境和Caddy文件均保持。

## 真实验证与证据

- `oci-target.json`：OCI只读身份确认；`before.json`：14容器及业务状态基线。
- `source-manifest.json`、`build-result.json`：445文件冻结、实际本机ARM64 Docker构建、源码标签和二进制摘要。
- `probe-result.json`：在该OCI实例的候选镜像运行时内，以冻结生产源码独立编译的ARM64测试程序运行。四并发十二片末尾两片断流，206续传与200整片重发均完成596524字节，摘要一致，完整解码和十二秒时长通过；永久失败、取消及18项范围边界通过。临时容器已删除，测试无外网、未挂载生产卷。测试程序与实际服务二进制分别核验，不混同证据。
- `rollout-result.json`：16:23:34开始切换，16:23:37认证就绪、数据核验完成。原服务正常退出，操作集合及不可变业务字段在停止后和启动后均保持。
- `verification.json`：14容器运行，所有已配置健康检查为healthy；web/JMComic/UAV能力可用，66字段/值、设置修订号及applying=0保持。源站和公网NAS健康200，匿名设置GET/PUT均401，原HTTPS主页正常，MoviePilot和n8n readiness均200。
- 数据库schema12、完整性和外键通过，保留1用户、4媒体库、18媒体、3来源、17采集任务。17个执行端操作意图、终态及续传绑定保持；失败暂存3文件共197594478字节逐字节摘要一致。
- `review.md`：发布前独立审查及两项收紧措施；`local-check.json` / `privacy-check.json`：本地语法、源文件一致性和隐私检查。

## 备份与回退

服务器独立材料目录：`/opt/nas-content-manager/.runtime/deploy/huangguo-20261213-d62cac3057/`。私密备份只留在服务器：`state.before.private.tar.gz`、`library.before.db`、`source.before.tar.gz`、`compose.host.yaml.before`、`baseline.private.json`；目录700、文件600，摘要见 `retention.json`。旧worker镜像 `oracle-20261213-a546716` 及其实际image ID已核验仍保留。

主应用持续在线时，通过旧worker镜像内的现代SQLite对真实WAL执行只读连接+SQLite backup，生成一致性快照并验证完整性。`backup-result.json`保存的是发布前时点：`backupComplete=true`；其中继承的`passed=false`代表当时整个切换尚未完成，最终上线状态以 `rollout-result.json` 和 `verification.json` 的 `passed=true` 为准。

恢复范围为worker镜像、Compose和本轮源码。脚本在第一笔源码写入前启用恢复，新增文件也有成员记录；即使停止失败也尝试配置恢复，旧worker恢复须验证旧image ID及认证就绪。本次未触发回退，也未执行完整回退演练。历史数据库恢复需单独决策，不能覆盖发布后新写入；这些材料不包含完整媒体和其他产品卷的灾备。

## 可复用决策与踩坑

- 单worker更新先检查严格终态，停止后再次比较操作成员与业务字段，避免把新任务当原终态继续发布。worker没有HEALTHCHECK，部署和回退都必须认证就绪核验。
- 宿主Python3.8/SQLite较旧：STRICT数据库必须由可信容器SQLite处理，路径包含检查使用兼容写法。初次只读盘点及空构建目录准备遇到该兼容问题，修正后重试；生产服务当时未改动。
- 容器创建的SQLite副本可能默认644；本次收紧为600并核验，后续容器备份显式设umask077。私密目录始终700，备份未传到本机。
- 未提交修复用归档叠加已验收文件并记录内容摘要，不把Git HEAD当作完整发布身份。规则已回写 `.trellis/spec/backend/runtime-contract.md`。

## 限制与下一步

用户请求的上线已完成。没有发起或重试真实站点下载，没有新建/重置管理员，也没有修改原并发、重试、超时或其他设置。用户可在原失败任务点击重试；是否复用分片仍由既有清单摘要和续传账本校验决定。代码和任务记录未Git提交、未归档。

原代码修复和本地红绿灯来源：`../12-13-huangguo-segment-stall/{summary.md,verification.json,review.md}`。本次操作脚本与大体积隔离材料留在忽略目录 `.runtime/deploy/oci-huangguo-20261213/`，所有实际SSH连接值仅在忽略的本地连接记录中。
