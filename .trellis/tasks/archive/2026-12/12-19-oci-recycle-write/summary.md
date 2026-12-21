# OCI 漫画与视频回收写入修复

## 实际交付

已修复 OCI 上“移入回收站”因媒体完成目录只读而失败的问题。通过 `ssh instabox` 修改服务器私有 `deploy/compose.host.yaml` 中 `/collection/complete` 的最终挂载行，使其遵循 `${COLLECTION_ACCESS_MODE:-ro}`，在私有 `.env` 显式追加 `COLLECTION_ACCESS_MODE=rw`，仅重建 `nas`。

有效 Compose 唯一语义变化是 NAS 完成子挂载的 `read_only`；保留实际 host `collection/data/complete` 源和只读父 `/collection`。镜像仍为 `nas-content-manager:oracle-20261219-c9637ee`，其余13个容器的身份、镜像、环境、挂载、端口与网络保持。没有改动产品代码、递归 chmod/chown 或重新构建镜像。

## 根因与复用决策

- `before.json` 与 `permissions-before.json`：实际应用为 `1000:1000`，129个采集媒体父目录归属相同账号、模式0700；两次回收错误均为 `read-only file system`。不是根据提示猜测账号权限。
- OCI 最后一个机器覆盖把 complete 子挂载硬编码为 `:ro`，因此单独设置环境变量不能生效。必须比较最终 Compose 和实际 Docker Mounts，修复最后生效的覆盖。
- 保留完整的 host complete 子路径。移除机器子挂载会使基础 named volume 的根错误映射到完成目录，不能作为简化修复。
- 保持默认只读和状态根只读，仅在目标部署显式开放完成子树。宿主 UID/ACL 和容器挂载模式分别验证，不扩大到暂存、引擎状态或其他媒体根。
- 业务数据可能合法并发变化。应用脚本将业务差异标记为只读复核，不能因此把已成功开放的权限撤回，也不能恢复旧数据库覆盖用户新写入。

长期规则已回写 [recycle-contract.md](../../../../spec/backend/recycle-contract.md) 的 scoped collection write 场景。原始研究见 [root-cause-contract.md](research/root-cause-contract.md)，具体配置差异见 [config-change.md](deploy/config-change.md)。

## 实际验证

- [preflight.json](preflight.json)：隔离候选渲染通过，仅 complete 子挂载只读标志变化；预检未改线上配置。
- [apply-result.json](apply-result.json)：`passed=true`、`businessStateStable=true`、`requiresReadOnlyReview=false`，未发生回退。切换前 SQLite 在线备份完成，SHA256 为 `122c36c992cc80a9bc8616d347beabbc342d86cc8869f3b727c65ccc0fb07935`。
- 真实 UID 下129个采集漫画/视频父目录全部可写；漫画和视频各一组自有临时 `.bin` 文件、平铺目录的同卷 rename/还原通过，inode/内容保持，探针精确清理。两个状态根拒写，未遗留探针。
- [verification.json](verification.json)：三个 NAS 域名源站及 Cloudflare 公网 HTTPS/健康/页面通过；匿名回收列表和设置 GET/PUT 均401。MoviePilot 首页、n8n readiness 正常，四种 n8n 初始化路径仍有原认证保护。
- schema12、完整性 `ok`、外键违反0；1用户、5库、182媒体、133采集任务、13上传、7上传文件、9分片、0回收记录的切换快照及不可变摘要保持。真实媒体身份/大小/时间、worker设置/私有状态、上传设置和 Caddy/HTTPS 配置保持。
- 检查范围和独立结果见 [review.md](review.md)；隐私扫描见 [privacy-check.json](privacy-check.json)。本次不涉及产品代码，无需重跑全量 Go/Vue 测试，也没有生成单元测试类。

实际运行命令通过 `python -B scripts/project_env.py --` 调用本轮忽略目录 `.runtime/deploy/oci-recycle-20261219/invoke.py`；应用参数为 `apply.py --asset probe.py --save apply-result.json --timeout 300`，验收参数为 `verify.py --asset probe.py --asset alias-verify.py --save verification.json --timeout 300`。运维脚本仅在内存发送，不导出私有配置或数据库。

## 备份、边界和下一步

服务器私有材料位于 `/opt/nas-content-manager/.runtime/deploy/recycle-write-20261219/`，包括配置原文/候选、SQLite在线备份、私有完整基线和前后业务事实；未导出或纳入仓库。精确回退见 [maintenance.md](maintenance.md)，未实际演练故障回退。

本轮验证了真实目标文件系统能力及服务边界，没有登录生产账号、创建会话、调用真实媒体回收API、移动用户媒体或操作真实回收目录。用户可刷新页面重试漫画或视频的“移入回收站”；若仍有错误，应根据新的错误类别与目标路径只读排查。

本任务交付已完成，待用户界面实际操作复核。未提交 Git、未归档；保留并行 `12-19-comic-series-plan` 当前任务指针及其文件。任务状态不是验收证据，以上实际JSON与独立审查才是依据。
