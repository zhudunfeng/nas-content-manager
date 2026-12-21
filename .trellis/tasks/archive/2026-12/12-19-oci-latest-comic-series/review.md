# OCI 最新漫集版本独立部署检查

本轮仅审查部署脚本和脱敏证据，不发起 SSH 或生产变更，不修改产品源码、运维脚本或并行任务。真实连接值不读取、不记录；运维入口统一为 `ssh instabox`。

## 当前结论

最终审查通过。静态检查、实际候选回归、生产数据库副本迁移、停机前检查、实际单服务发布和三个公网入口验收证据一致，当前没有未解决的上线阻塞。发现的恢复竞态与单服务镜像索引问题均已由主代理修复并复核；本审查未另行执行远程操作或重复验证。

## 已发现问题及处置

1. **恢复时数据库版本竞态（上线前阻塞，已修复）**：原 `rollout.py` 在停止新 NAS 前读 schema；候选仍迁移时可能先读到12、后提交13，再切回旧版。现流程先 `docker compose stop nas` 并确认 NAS PID0，再复制停止的DB/WAL/SHM，在本轮副本判定schema。确认12才恢复旧源码/镜像；确认13保留已验收的新候选。诊断失败不允许按旧schema降级，独立恢复步骤仍尝试受限有效配置。未执行故障回退演练，此处为源码检查。
2. **单服务验收镜像键错误（验收阻塞，已修复）**：原 `verify.py` 以 `image_ids['nas-collection-worker']` 访问本轮构建集合，而 `build.images` 只包含 `nas`，会产生 `KeyError`。现改为实际现有worker容器image ID；该容器同时受 `preserved` 的ID/image/环境/挂载不变断言保护。
3. **动态前端资源覆盖范围（已补充，仍保留表述边界）**：已补充ComicSeries、ReaderDialog、CollectionCenter相关JS/CSS的源站和公网字节比对。该范围加首页直接引用资源可证明本轮重点入口资源；未遍历全部依赖图，不能表述为所有动态导入资源逐字节验收。实际运行image ID、候选提取资源与二进制摘要提供额外身份绑定。
4. **候选报告格式适配（已修复，原报告保留）**：漫集套件实际输出 `comic-series-result.json`，原编排读取 `result.json` 导致套件执行后收集失败；目录差异套件原报告没有artifact字段，第二次收集将其误作通用字段。现只在本轮独有目录恢复读取已经通过的原结果，不重跑已通过套件、不改写报告；NAS候选由实际镜像提取摘要、调用命令、只读候选挂载和执行前后摘要绑定。目录差异报告明确保留 `artifactFieldPresent:false`，不伪称原套件自带产物摘要。

## 静态检查要点

- `freeze.py` 从 `auto` HEAD 原始Git blob构造归档并逐文件比对，拒绝产品脏改动；忽略 `.trellis/local`、密钥与运行材料。冻结结果由 `sourceSha256`、全部文件SHA与具体提交绑定。
- `resume-stage.py` 验证456个冻结文件及114个worker/helper相关输入，唯一容许字节差异是已确认的 `jmcomic_bridge.py` CRLF/LF等价；不因换行重建执行端，不将其描述为产品变更。初始暂存校验失败发生在构建与生产变更前，原材料保留。
- `build-release.py` 在OCI ARM64构建唯一NAS镜像，要求每阶段退出0、终态 `complete && passed`，记录实际image ID和二进制SHA；不以PID存活判成功。
- `candidate.py` 提取实际候选NAS和现有worker二进制，在无网络隔离容器中执行已有回归；生产数据库仅以SQLite backup语义生成独立副本，再用实际候选迁移。副本不挂载真实媒体或生产令牌，不登录生产账号。
- 副本迁移比较旧表完整行的排序摘要，要求旧表保持并且仅新增三张漫集表；迁移通过不等于生产切换已完成。
- `rollout.py` 仅NAS停止/重建；空闲worker操作在停机前、停止后和发布前重验；旧NAS正常退出后保留DB和WAL侧车副本，使用可信现代SQLite生成一致性备份并做完整性和外键检查。原始私密配置、状态归档及备份只在服务器本轮私有目录。
- 首笔源码写入前启用恢复标志，逐文件比较原哈希，既有文件备份、新文件登记；Compose渲染仅允许NAS image字段变化。环境按映射、挂载按目的路径比较，其他13容器ID/image/端口/网络保持，保留complete子目录RW与父目录RO。
- 发布后比较原账号/会话/媒体/个人状态/采集/上传事实、worker操作与设置；遇合法后续写入只读调查，不回写历史数据库或操作真实媒体。

## 已读取的实际证据

- [staging.json](staging.json)：`0495ec6`、源摘要 `0409ce31e9dcadbcd482ef9ec18fc25a43dc8e5f4a019b11bfbbb790a6238480`，456文件、114闭包文件校验通过，现有143个执行端操作，生产服务未改变。
- [build-progress.json](build-progress.json)：实际目标UTC `2026-12-19T05:11:54.838658+00:00` 构建完成，三个阶段均退出0；ARM64镜像 `sha256:e6e1041684efcb4d6fcbf9bdaf31ad7661ede76660e262e3c8c97c24724fd048`，实际NAS二进制 `1ccbb5e309ceeaefa61d1908e3e96e348b0ea17b6476d1b932e580f0dce109b6`。该时间为目标机证据，非客户端日期推断。
- [candidate-result.json](candidate-result.json)：同一源摘要、镜像ID与NAS二进制；漫集79项、目录差异27项、上传schema16项均通过。副本schema12→13，41张旧表完整行摘要保持，只新增 `comic_chapter_items/comic_series/comic_task_chapters`，integrity ok、外键违反0。现有worker镜像及二进制摘要与初始清单一致。没有真实漫画下载或生产会话。
- [preflight.json](preflight.json)：候选和构建通过，停机将使用的现代SQLite查询已实际通过，13组不可变事实可读；143个worker操作均终态，全部容器仍保持，发布前可用空间 `27678584832` 字节，高于2GiB门槛。
- [rollout-result.json](rollout-result.json)：本轮只重建NAS，其他13容器ID/image/环境/挂载/端口/网络保持；实际运行镜像及二进制与候选一致。schema12→13，原业务计数和13组不可变摘要均保持，143个worker操作字节、设置与保护文件保持，`requiresReadOnlyReview:false`。一致性数据库备份SHA256 `db29e7d73c9180a529d276637f9f186aac45e1ed64054d9fb34a22e22a1df870`，没有自动数据库恢复或故障回退。
- [verification.json](verification.json)：schema13完整性ok、外键违反0；1用户、5库、192媒体、3来源、143采集任务、13上传、7上传文件、9分片和0回收记录保持。nas/nas1/nas2均通过正常CA/SNI的源站与公网HTTPS、Cloudflare响应、候选首页及每域名8个重点JS/CSS源站/公网字节比对；Origin合计142项、匿名受保护路由401。MoviePilot200、n8n readiness200及四种setup保护401；worker二进制与初始/候选摘要保持。
- 本地通过项目环境封装对9份脚本做AST语法解析；没有重复构建、产生单元测试源码或变更线上状态。

## 最终复核待办

- [x] 单服务验收worker镜像键修复。
- [x] 候选回归与生产数据库副本迁移实际通过，绑定同一NAS镜像/二进制。
- [x] 部署前磁盘空间与精确数据库查询通过。
- [x] 实际发布schema13、原业务事实及其他13容器保持。
- [x] nas/nas1/nas2 HTTPS与Origin保护、相关动态资源覆盖及原产品健康通过。
- [x] 备份摘要、恢复边界、未覆盖项及完整性结论落盘。

## 最终边界与文档复核

本轮没有生产账号登录、真实采集或漫画图片下载，没有故障回退演练，不能扩展为真实用户浏览器阅读或上游站点全链路验收。旧schema12镜像不能直接打开当前schema13；现有备份是恢复材料，不是已演练恢复的证明。只读生产证据中的13组摘要覆盖所列原业务事实，副本的41张旧表完整行比较不能替代生产数据库所有表/媒体文件的逐字节保持声明。

`deploy/runbook.md` 与runtime合同新增的不兼容schema恢复场景忠实描述实际实现及未演练边界。后续复核原证据保护提醒已关闭：runbook删除直接重复运行的示例，要求独立脚本及新的服务器/本地证据名；本地运维 `verify.py` 新增已有 `verification.json` 拒绝覆盖门禁，未重跑或改写本轮已完成证据和产品。

另用本地只读命令复核completion-check所绑定的7份证据SHA256均吻合，Origin数组合计142项、三个入口各8份重点资源吻合；未发起新的远程探测。

依据：`.trellis/spec/backend/runtime-contract.md`、`.trellis/spec/backend/comic-series-contract.md`、本任务 `prd.md`；本轮运维源码在被忽略的 `.runtime/deploy/oci-comic-series/`。
