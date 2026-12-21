# NAS 漫集版本 OCI 运维记录

仅通过 `ssh instabox` 操作，真实连接值保留在忽略的 `.trellis/local/instabox-connection.md`。本轮构建和发布根为 `/opt/nas-content-manager/.runtime/deploy/oci-comic-series/release/`，完整配置、业务副本、状态归档和诊断仅留服务器。

## 已执行顺序

本地运维脚本在 `.runtime/deploy/oci-comic-series/`，所有本地命令经 `python -B scripts/project_env.py --` 包装。本轮初始结果读取失败的材料未删除，已通过原摘要复核后继续，没有重复产品构建或覆盖原套件报告。

1. `freeze.py`：冻结 auto `0495ec61e4c6afa47849422a4df9c0c80dfa17ee` 的456个Git原始文件；源摘要 `0409ce31e9dcadbcd482ef9ec18fc25a43dc8e5f4a019b11bfbbb790a6238480`。不含工作树产品补丁。
2. `inventory.py` 与 `stage-release.py`：只读核对生产，独立解包。初始闭包检查因历史桥接文件CRLF/LF不同停止，尚未构建或改生产。`resume-stage.py` 逐文件散列确认唯一差异换行等价后继续，114个worker/helper输入未发生逻辑变化。
3. `build-release.py`：OCI ARM64原机构建、Vue类型/Vite与Go vet/test全部完成，只生成NAS运行镜像。
4. `candidate.py`：提取实际NAS和原worker二进制，在无网络容器执行漫集79、目录差异27和上传schema16项；随后用SQLite在线只读backup语义生成生产库副本，在空媒体根迁移12→13。41张旧表完整行摘要不变，仅增加3张漫集表。
5. `preflight.py`：确认精确SQL、原容器及配置不变、143个worker操作终态、磁盘余量超过2GiB。
6. `rollout.py`：仅停止NAS，正常退出后复制DB/WAL/SHM到独立目录，用现代SQLite生成一致性 `library.before.db`，完整性和外键通过，再归档应用状态与私密配置。发布42个必要源码文件及唯一NAS镜像引用，Compose仅重建NAS。
7. `verify.py`：核对运行镜像和二进制、业务事实、三个源站和公网HTTPS、首页直接资源与ComicSeries/ReaderDialog/CollectionCenter重点动态资源、Origin矩阵、匿名访问保护及原MoviePilot/n8n。

重复调用发布脚本会因已有 `rollout-result.json` 被拒绝。当前验收脚本也增加已有 `verification.json` 时拒绝重复执行的保护。后续复核须先复制为新脚本，为服务器 `verification.json`、`verified-business.private.json` 和本地 `--save` 目标分别选择新的证据名，并调整保护条件；仅省略 `--save` 不能防止服务器证据被覆盖。优先直接读取本轮既有结果，不能把该一次性验收脚本当成无写入查询反复运行。

## 产物与备份

- NAS引用：`nas-content-manager:oci-comic-series-0409ce31`
- NAS镜像：`sha256:e6e1041684efcb4d6fcbf9bdaf31ad7661ede76660e262e3c8c97c24724fd048`
- NAS二进制：`1ccbb5e309ceeaefa61d1908e3e96e348b0ea17b6476d1b932e580f0dce109b6`
- 原worker镜像保持：`sha256:b894f83a4e72a8b49bb5416cf407002dca9080227ea914862430c0001c8905bd`
- 原worker二进制保持：`de643379b7c35dcbbeb896efadb6f6cb49518be58d22a77d820960a0ad486749`
- 停机一致备份：`release/library.before.db`，SHA256 `db29e7d73c9180a529d276637f9f186aac45e1ed64054d9fb34a22e22a1df870`
- 原始停止副本：`release/database-stopped-copy/`
- 私有状态归档：`release/state.before.private.tar.gz`
- 必要原源码：`release/source-originals/`，计划摘要为 `release/source-plan.private.json`
- 原配置：`release/.env.before`、`compose.host.yaml.before`、`Caddyfile.before`、`compose.https.yaml.before`

## 恢复边界

schema13不能使用旧schema12程序直接启动。部署脚本失败处理先停止NAS并确认PID0，再复制静止数据库判断实际版本，防止读到12之后迁移提交13的竞态。

- 数据库仍为12：只有当前源码和Compose仍匹配本轮原值/候选值时，恢复本轮改动并启动原镜像。
- 数据库已经13：保留已验收的新源码和镜像，仅恢复该兼容候选可用性，不切回旧镜像。
- schema无法判定：不降级、不回写数据库，独立尝试当前已核验的受限配置；如仍失败，保留诊断并人工处理。

本轮没有触发恢复，也未演练故障回退。恢复历史数据库属于单独有数据取舍的操作，本轮没有授权自动丢弃发布后的写入。禁止删除媒体、Docker卷或全局清理缓存。
