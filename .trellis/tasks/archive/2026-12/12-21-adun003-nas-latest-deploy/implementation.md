# OCI 最新 NAS 发布脚本

## 实际交付

本子任务仅在本地生成 `.runtime/deploy/nas-latest-8606076/` 下 8 个忽略的运维脚本，没有执行远端构建或生产切换。主会话负责复核并逐阶段执行。

| 脚本 | 行为 | 必需资产 |
| --- | --- | --- |
| `freeze.py` | 在本地从 auto `8606076` 精确 Git blob 归档并生成完整清单、源码摘要和唯一镜像标签 | 无 |
| `stage.py` | 验证数据卷 UUID、直接绑定、当前镜像和 worker/helper 源码闭包，保存私有基线并启动 OCI 后台构建 | `ops.py`、`build.py`、`source-manifest.json`、`source.b64` |
| `build.py` | 原 Dockerfile backend 阶段完成前端 npm ci/typecheck/build 和 Go build；无网络 Go vet/test；基于验证后的当前 NAS 工具层制作新运行镜像 | 由 stage 写入远端 |
| `progress.py` | 只读获取构建阶段、complete/passed 和有界日志 | 无 |
| `candidate.py` | 提取实际候选二进制/静态资源、隔离最新上传验收、只读备份生产 DB 并在隔离副本上验证 schema13 启动兼容 | `ops.py` |
| `rollout.py` | 仅停止/替换 NAS；停止后复制 DB/WAL/SHM 并以现代 SQLite backup 导出快照；发布语义差异源文件与唯一 NAS 镜像引用；失败同 schema 回退 | `ops.py` |
| `verify.py` | 独立读取实际镜像/二进制/精确资产集合、数据库业务摘要、worker 真实能力、源文件、非目标容器状态和挂载配置 | `ops.py` |
| `ops.py` | 有界命令私有日志、环境映射/目标路径挂载比较、HostConfig 规范化、只读数据库事实、worker 私有令牌内读取请求、数据卷护栏 | 由相关阶段载入 |

全部远程脚本 stdout 输出单个普通 JSON，适配 `.runtime/ops/prod_ffmpeg_run.py` 的外层编码传输。实际连接值仍只由 `.trellis/local/instabox-connection.md` 解析，本文统一使用 `ssh instabox`。

## 调用顺序

先通过 `python -B scripts/project_env.py -- python -B .runtime/deploy/nas-latest-8606076/freeze.py` 冻结。本机只产生归档，不构建应用。

远程阶段通过 `python -B scripts/project_env.py -- python -B .runtime/ops/prod_ffmpeg_run.py <script> --report <本轮任务证据路径> [--asset <上表资源>] --timeout <秒数>` 执行。stage 建议 180 秒，progress 90 秒，candidate 1200 秒，rollout 300 秒，verify 180 秒。只有 `build-result.json` 的 complete 与 passed 均 true 后才运行 candidate；候选成功后才切换。异步构建是否成功以终态和实际镜像摘要为准。

## 适配、边界和回退

- 所有数据访问直接使用 `/mnt/data/nas_data`。UUID 与 `/data`、`/uploads`、`/collection` 的容器实际绑定均检查，不写兼容链接或更改存储 overlay。
- 复用工具层前验证 live 与 frozen Dockerfile runtime 段完全一致；新镜像中先移除 `/app/web/dist` 再复制完整新资源，旧镜像不变。
- `verify_upload_settings.py` 遗留一处 schema12 硬编码。candidate 先运行原版并保留原结果；仅当失败文字严格对应该断言时，才将隔离只读挂载副本中的 `version == 12` 和 `schema12` 精确改为13并复跑，记录原/适配摘要、替换内容与完整未经改写结果。冻结 source 始终不变，不能声称原版通过。`verify_uploads.py --case lifecycle` 原样执行。
- 测试容器无网络，无生产媒体或配置挂载；单独现代 SQLite backup 容器只读挂载生产 DB，结果写入本轮隔离目录。候选应用只挂载该副本。
- 切换前对现有业务读一遍与切换后完全相同的 SQLite 查询，避免停机后才发现 SQL 不兼容。NAS 停止确认后复制全部存在的 SQLite 文件到独立副本，再导出一致快照。
- 本轮仍为 schema13。同版本失败只回退本轮源码、NAS 镜像与 host overlay，保留上线后业务写入，不自动恢复旧数据库。发生未知 schema 时不自动降级。
- 源码原文件及新增成员都有完整恢复计划，发布标志在第一笔源写入前设置。停止命令、实际停机确认、仅停机后进行的 DB 文件副本/版本诊断、逐文件恢复、overlay 恢复、最终服务启动分别处理错误。停止命令失败仍会独立恢复本轮可核对的源码和配置；未确认 PID0 不复制活 DB。恢复资格来自已验收旧/新版本同 schema13 且无迁移的证明，显式观测其他 schema 时保留候选避免降级。每项失败保留，最终恢复另核对实际镜像与健康状态。
- 非目标容器比较 ID、镜像、启动时间、环境映射、完整挂载记录、端口、网络及规范化 HostConfig。Docker Mounts 按目标路径、Binds 按集合语义比较。
- 没有删除镜像/缓存、清理卷、重启 Docker 或重启实例命令。旧生产镜像是本轮实际核实存在的回退点，不能使用之前已清理的历史标签。

## 检查与限制

8 个脚本均通过 `ast.parse(..., feature_version=(3, 8))`，命令经 project_env 执行。该检查只是 Python3.8 语法证据，不等于远端运行通过；实际 OCI 构建、候选、切换、公网与生产验收以主会话执行结果文件为准。

没有生成临时单元测试文件，没有改动产品代码或锁文件，没有提交或归档任务。公网 TLS/全静态资源/Origin 边界由主会话单独脚本验收。

## 首轮候选失败后的精确续跑

主会话执行原版设置验收时按预期遇到 schema12 旧断言，隔离适配后78项通过，原样上传生命周期66项通过。随后一致副本的 FK0 检查失败。原副本尚未启动候选；生产一致只读事务也确认同样4条历史外键违规，涉及 `comic_chapter_items`、`jobs`，数据库完整性为 ok。初次失败及原副本保留，不修删业务记录。

新增 `candidate-resume.py` 与 `compatibility-program.txt`，通过主会话的新 `.runtime/ops/nas_latest_run.py` 运行；必需资产为最新 `ops.py` 和 `compatibility-program.txt`。续跑精确绑定既有3份结果、原/适配验收器字节、候选源码/实际镜像/二进制，不重复已通过144项。新建 `compatibility-clone-resume`，要求原副本、生产、新副本、候选启动后副本的 schema、计数、业务摘要和完整 FK 集合精确一致；新增 jobs 全行摘要。候选若拒绝启动或改变任何检查事实则保留失败停止。

`ops.database(..., allow_existing_foreign_keys=False)` 默认仍拒绝非零 FK。仅本轮显式 true 的调用可接受服务器私有基线中固定4条完整集合；同时核对固定摘要 `52f39ea29bff8a3d4d68ab9284414ec3fd3e6a65e463c4d8729fa906104e18e6`，不能接受新增、变化或减少。完整 FK 行保留服务器 chmod600 私有文件，对外报告真实4条、涉及表、摘要及 `existingOnly=true`。schema/counts/immutable hashes/integrity/FK 由同一只读 BEGIN 事务读取；停机备份的目标副本也核对完整集合。

rollout 的切换前事实必须等于候选启动后事实，停机快照必须等于切换前事实；切换后及最终验证继续比较真实业务摘要，并对每次 FK 检查显式使用同一固定基线。原 FK0 失败从未计为通过。该例外仅为同 schema13 部署兼容性，数据修复是独立事项。

另提供 `persist-operation-sources.py`，接收显式白名单脚本资产并保存到本轮服务器私有目录，各文件记录摘要。已有不同 `ops.py` 先以 create-only 方式保留为 `ops.stage-before.py` 再原子保存实际审阅版本；其它不同历史命名拒绝覆盖。此步骤用于确保远端留存的运维材料与 ASSETS 实际执行版本一致，不修改生产源码或服务配置。

## 首次切换回退及独立重试

首次切换实际发布了源文件并启动新 NAS，随后完整 HostConfig 比较因 Docker 将三项默认 DNS 列表从 `[]` 渲染为 `null` 而误判。主会话保留原 `rollout.json` 失败、诊断及成功恢复旧镜像健康的证据。首次记录中的 `sourceFilesPublished=[]` 仅在成功分支赋值，不代表未执行发布，不能据此声称“从未切换”。

`ops.preserved` 仅对已实证的 `Dns`、`DnsSearch`、`DnsOptions` 三个值在 None 时规范为 `[]`，非空内容完整比较，其它 HostConfig 仍严格核对。rollout 追加逐阶段、每文件尝试/已发布/已恢复进度，并独立写 `rollout-progress.json`；原失败文件不改。

新 `retry.py`（资产最新 ops.py、rollout.py）在执行前证明原源码/config/旧镜像健康已恢复，DB、worker设置/操作/能力与最初 cutover 相同。保留原 baseline，另存 retry baseline 仅替换当前已恢复 NAS 记录，其余14容器使用原记录。新建不可覆盖的 `OUT/retry-1`，复制冻结源码、候选、构建/候选结果与私有基线，实际 ops/rollout 定向该子目录，因此本次停机快照、SQLite backup、原文件、进度与结果全部独立，不重复构建或144项行为验收。`verify-retry.py`（资产 ops.py）对应验证该次切换。脚本原始失败保留，实际重试是否通过仍以主会话执行结果为准。
