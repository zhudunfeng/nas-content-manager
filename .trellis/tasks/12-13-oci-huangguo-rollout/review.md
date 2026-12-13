# OCI 单 worker 发布脚本独立审查

日期：2026-12-13。本次只做本地只读审查和语法/冻结输入核验，未执行远端命令，未读取连接秘密，未触发生产任务。除本报告外未修改文件。

## Findings (fixed by owner)

- `.runtime/deploy/oci-huangguo-20261213/rollout.py`：最初回退路径在 `compose up --wait` 返回后即标记服务恢复，但 worker 没有容器健康检查。已向主代理指出，主代理补充 Bearer `/v1/settings` 有界轮询、运行状态和原 image ID 校验后才记录恢复成功。
- 同一脚本：初次任务状态检查与停止之间存在新任务/状态变化窗口，原操作快照只写入而未比较。已向主代理指出，主代理补充严格终态白名单、旧 worker 正常退出后的完整业务字段快照比较，以及上线后再次比较。出现新增/变化会在源码发布前中止并恢复原服务。

## Findings (not fixed)

更新后的脚本未发现其他阻止本轮切换的具体问题。该判断是发布前静态审查，不代表已经上线或远端验收成功。

## 审查要点

- 构建及 ARM64 隔离分片探针必须成功后才允许进入切换。重新核验冻结文件摘要、镜像实际 ID、ARM64 架构和源码标签；有效 Compose 比较归一化后只允许 worker 的 image 字段变化。
- 仅停止/重建 `nas-collection-worker`，使用 `--no-deps --no-build --pull never`；主应用持续运行。其他容器编号与基线逐一比较，不执行卷删除或镜像清理。
- 在线数据库备份使用旧 worker 镜像内的 SQLite，整个实际 data 目录只读挂载；`mode=ro` 连接实际数据库并通过 SQLite backup 语义读取 WAL，未使用 immutable 或直接复制活跃 main 文件。副本位于可写独立目录，执行完整性、外键和 schema/计数检查，并限制备份时间。
- worker 已停止后保存私有状态、动态设置、凭据和配置；失败任务的暂存仅计算摘要，不清理、改名或重试。上线后要求暂存字节/成员摘要及原操作意图、终态、分片续传绑定保持。
- 首次源码写入前启用发布恢复标记；备份源成员并记录原来不存在的新文件。失败时，即便停止新 worker 失败也继续尝试恢复 Compose/source，移除仅本轮新增文件，并核验原镜像及认证就绪。
- 回退不自动恢复历史数据库，不覆盖主应用继续运行产生的新业务写入。备份是本轮应用状态和配置快照，不包含大媒体载荷或其他产品卷的完整灾备。

## 验证

- 本审查直接执行本地只读验证：冻结 `source.tar.gz` 的归档 SHA256 与清单一致，445 个普通文件的成员集合及逐文件 SHA256 与 `source-manifest.json` 完全一致，无重复成员。
- `sourceDigest`：`d62cac3057d68587be67b57fa6c446f68096e3a94963ee9654591e8c85811d2e`。
- 本地 `build-progress.json` 记录 `complete=true`、ARM64、相同源码摘要和镜像 `sha256:f5278f59f54e735d26c46e53549bbed3e15d59fd1e6f8637312ad195542df8a7`；脚本运行时还会重新检查实际镜像。
- 更新后的 `rollout.py` Python AST 解析通过；未重复产品构建或故障夹具测试。
- 审查时任务目录尚无收集后的 `probe-result.json` / `rollout-result.json`。主代理必须按运行时门禁继续核实实际 ARM64 探针、备份、切换、worker 就绪、HTTPS 与其他服务验收结果后，才可报告部署完成。

## 来源

- `prd.md`、`source-manifest.json`、`stage.json`、`before.json`、`build-progress.json`。
- `.runtime/deploy/oci-huangguo-20261213/{rollout.py,build.py,probe_prepare.py,probe_remote.py}`。
- `.trellis/spec/backend/runtime-contract.md` 的 Updating owned OCI application images、`.trellis/spec/backend/uav-contract.md` 的中继完整性与验证证据边界。
