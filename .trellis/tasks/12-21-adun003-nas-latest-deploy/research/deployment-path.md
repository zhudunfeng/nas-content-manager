# Research: 最新 NAS 修改的 OCI 发布路径

- Query: 在 ADUN003 原机构建当前 auto 分支最新 NAS，定位可复用构建、候选验收、快照、切换和回退入口，并保持现有数据盘与 worker 修复。
- Scope: internal；只读检查本地源码、既有运维脚本和规格；未执行远程命令或变更。
- Date: 2026-12-14（会话客户端日期；下述材料中的 Git 时间和既有证据时间保留原值）。

## Findings

### 本轮构建范围

本地 HEAD 为 `8606076`，其前序上传调整提交为 `edcc52b`。`git diff 5979338..8606076 --name-only -- cmd internal web Dockerfile Dockerfile.collection-worker compose.yaml compose.collection.yaml go.mod go.sum` 仅列出：

- `internal/app/upload_config.go`
- `internal/app/upload_settings.go`
- `internal/app/upload_store.go`
- `internal/app/upload_validate.go`
- `web/src/components/UploadSettingsCard.vue`
- `web/src/uploads.ts`

这些改动属于主应用及其前端，没有 worker、helper、Go 依赖或其运行材料变更。`Dockerfile:3` 构建前端，`Dockerfile:11` 构建包含 webembed 的 NAS，`Dockerfile:27` 与 `Dockerfile:28` 发布主二进制和静态资源。故本轮只需构建、替换 `nas`，保留已完成 FFmpeg 修复的 worker。此结论仍须用线上源文件摘要与当前 worker 身份核对，不能把本地 Git 差异当作线上一致性证据。

最新上传行为及已有验收记录见 `.trellis/tasks/archive/2026-12/12-14-upload-image-pixel-limit/summary.md`：移除上传阶段图片正文解码和像素数量限制，保留签名、格式、大小、CBZ CRC/路径/数量等检查；新设置不返回像素字段，历史持久文件与请求回执兼容。已有本地设置 78 项、生命周期 66 项、浏览器 20 项验收，不等于 OCI ARM64 候选验收。

### 可复用入口及关键参数

| 文件 | 可复用内容 | 本轮必须调整或复核 |
| --- | --- | --- |
| `.runtime/deploy/comic-cancel/freeze.py:16`、`:22` | Git 原始字节归档、路径白名单、每文件 SHA256、整体源码摘要 | 改成本轮 OUT/TASK；工作树无产品修改时应允许空 approved 列表，不能继承旧补丁文件；发布冻结的 HEAD 并绑定镜像 revision/source digest |
| `.runtime/deploy/comic-cancel/build-release.py:20` | ARM64 原机构建；先 backend 阶段完成前端类型检查和 Go build，再 go vet/go test，最后运行镜像 | 新 OUT、唯一镜像标签和 check 镜像标签；`--cpus 1 --memory 3g --pids-limit 256` 限制检查；每阶段真实 exitCode、镜像 ID、二进制 SHA256；不能只看 PID |
| `.runtime/deploy/comic-cancel/progress-release.py:11` | 只读收集 build-result.json、PID 和有限日志尾部 | 新 OUT；只有 complete=true 且 passed=true 才可进入候选/切换 |
| `.runtime/deploy/comic-cancel/ops.py:18`、`:56`、`:61`、`:68` | 有界命令、私有日志、读取容器、按项目/服务选中、渲染 effective Compose | 新 OUT；配置与完整 inspect 仅留服务器私有目录；不要输出秘密 |
| `.runtime/deploy/comic-cancel/ops.py:81` | 仅允许 NAS 替换，其他容器身份、镜像、环境、目标路径挂载、端口、网络保持 | 当前 TARGETS 必须仅 nas；保持环境为 key/value 映射比较，Mounts 按 Destination 比较；可扩充完整 HostConfig.Mounts 按 Target 比较和 StartedAt |
| `.runtime/deploy/comic-cancel/ops.py:111`、`:128`、`:142` | 容器内从 token 文件读取凭据调用私有 worker 路由，有界 readiness，持久操作终态与摘要 | 改用直接 `/mnt/data/nas_data/collection/data/private-state`；只读检查现有 worker，不触发预览/下载或重新运行旧失败分片 |
| `.runtime/deploy/comic-cancel/ops.py:159` | 可信现代 SQLite 容器读取事务、隔离副本 backup API、完整性/外键和不可变事实摘要 | data 默认根改为 `/mnt/data/nas_data/data`；worker image 必须用本次实际运行且仍存在的 ID，不能硬编码已删旧标签 |
| `.runtime/deploy/comic-cancel/rollout.py:14` | 新镜像及候选验收绑定、配置唯一镜像替换、源文件恢复计划、短暂停 nas、私有状态备份、只重建 nas、同 schema 恢复 | 所有硬编码 OUT、数据路径、候选字段按本轮重建；确认 schema13 不变；先完成构建再停机；保留当前 nas 镜像直至验收结束 |
| `.runtime/deploy/comic-cancel/verify.py:14`、`:73` | 镜像/二进制确认、origin/public health、HTML/静态资源摘要、匿名 API 401、Caddy Origin 矩阵、其他产品检查 | 选本轮上传设置相关静态 chunk；无代理访问检查避免本机继承代理造成伪 403；不需要生产登录或媒体写入 |
| `.runtime/ops/prod_ffmpeg_run.py:12`、`.runtime/ops/prod_ffmpeg_driver.py:10` | 通用脚本与明确资产上传、ASCII/base64 JSON 证据传输；参数 script、`--report`、`--asset`、`--timeout` | 可直接用此既有运输层执行本轮新脚本；它使用 `ssh instabox` 的本地私有记录，完整秘密配置不返回本机 |
| `scripts/verify_oci_storage.py:64`、`:105` | UUID、真实 rw ext4、数字 UID/GID1000 可访问性，以及最终 effective Compose 七处绑定检查 | 每次生产写入/重建前执行；`deploy/compose.oci-storage.yaml` 必须最后生效，create_host_path=false，保留回收站所需完成区写权限 |

### 切换与快照建议

1. 用 OCI 身份和远端 IMDS 确认 ADUN003，保存当前15容器、NAS/worker镜像、effective Compose、源码清单和挂载基线；全量原始配置只写权限受限的服务端本轮目录。
2. 验证 `/mnt/data` 的 UUID 为 `d57e6611-b8e4-4ed7-afbf-cdb5e07195c5`，执行 `scripts/verify_oci_storage.py`，保留直接 `/mnt/data/nas_data` 绑定与最后生效存储 overlay。
3. 冻结 HEAD 源码到全新 staging，原机构建单个 NAS。将 OCI 标签、源码摘要、原机构建架构、二进制摘要和前端资源绑定到同一结果。测试使用隔离路径，不挂生产状态。
4. 在新镜像隔离运行适用的上传设置/生命周期验收，核对新接口与历史设置兼容；不在生产创建测试账号或上传测试媒体。
5. 构建/候选通过后，仅短暂停 NAS。确认退出且所有数据库写入 owner 已停止，把 DB、所有存在 WAL/SHM 复制到**本轮隔离可写副本**，再用现代 SQLite 的 backup API 导出并 integrity/foreign-key 检查。不要对正在运行的主 DB 做简单文件复制。
6. 仅更新实际 host overlay 的 NAS 镜像，以及本轮已计划/备份的产品源文件。用原 effective Compose 证明除 NAS 镜像外语义相同，再 `docker compose up -d --no-deps --no-build --pull never --wait --wait-timeout 120 nas`。
7. 验证 NAS image ID/二进制/前端摘要、schema13、DB事实、worker能力、三域名 TLS/health/匿名401和其它容器保留性。只在新证据通过后报告完成。

### 旧脚本不能原样执行的具体问题

- `.runtime/deploy/comic-cancel/stage-release.py` 硬编码旧任务目录与 `comic-preview-1498282` 已验收闭包，其来源早于 FFmpeg worker修复，不能拿它要求当前 worker源码回到旧版本。
- `.runtime/deploy/comic-cancel/candidate.py:49` 及 `:51` 依赖历史 worker标签和临时候选工具链，最新版清理后可能不存在。应从当前运行容器取已验证 ID；工具链构建必须使用现有可信构建阶段。
- `.runtime/deploy/comic-cancel/rollout.py:95` 与 `ops.py:161` 通过 ROOT/data兼容链接读DB；本轮应直接使用新路径。更严重的是 `rollout.py:103` 的 `tarfile.add(ROOT / 'data', ...)` 默认不解引用链接，迁移后可能仅归档链接而遗漏数据。状态备份应显式针对新根的真实目录，记录实际成员，避免复制全部媒体。
- `.runtime/deploy/oci-comic-series/rollout.py:81` 仍有 schema12→13 首次迁移假设，不适用于当前 schema13 的上传更新。优先借鉴后续 comic-cancel同schema流程。
- 旧 `prepare-release.py` 会生成旧目录文件并修改旧 task.json；不要执行它覆盖历史证据。新建本轮独立运维脚本。
- 已删除的旧NAS/worker镜像句柄不能作为本轮回退。以此次 preflight 实际当前 NAS image ID 为保留回退点，验证存在；同 schema回退只恢复本轮源/config/image，保留上线后数据库写入，不能自动恢复历史DB。
- 原运维脚本支持 Python3.8 依赖 `from __future__ import annotations`；不要引入 `str.removeprefix` 或无保护 `Path.is_relative_to`。环境/mount数组顺序不稳定，应按映射比较。

### Related specs

- `.trellis/spec/backend/runtime-contract.md:169`：Updating owned OCI application images；固定 source、先构建后停机、最小服务变更、WAL一致快照、同schema回退、宿主Python3.8。
- `.trellis/spec/backend/runtime-contract.md` 的 OCI storage 和 Docker image cleanup情境：直接真实数据路径、UUID护栏、latest-only用户决定、effective Compose、unordered inspect比较、镜像/缓存/文件系统空间区别。
- `.trellis/spec/backend/upload-contract.md` 与 `capability-settings-contract.md`：本轮上传新行为和历史配置兼容。
- `.trellis/spec/guides/private-connection-records-guide.md`：真实连接值只在忽略的本地记录，所有共享材料使用 `ssh instabox`。

## External References

本轮未新增外部版本或依赖，未查询外部文档。现有 Dockerfile固定工具链与锁文件保持原样；不能把本地已知版本视为最新依赖推荐。

## Caveats / Not Found

- 本研究不包含本轮在线 inventory、构建、候选、备份、切换或公网结果；上述为待执行建议。
- `.trellis/.current-task` 在研究开始时仍指向旧 `12-19-comic-series-plan`，已通知主会话。按父代理明确指定，仅写本任务 research。
- 所有旧 .runtime脚本均带历史任务假设，仅可审阅后按本轮上下文适配，不能直接重跑 mutating阶段。
- 本任务用户只要求部署 NAS最新修改，无需升级 n8n/code-server/MoviePilot、修改 DNS/防火墙或清理构建缓存。
