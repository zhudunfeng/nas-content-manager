# 修复 Instabox 媒体移入回收站写入失败

## Goal

修复 Instabox 中点击“移入回收站”时提示“无法写入媒体目录，请检查挂载是否可写及应用账号权限”的问题。仅对当前媒体库实际使用的采集完成子目录开放同卷回收所需写入，采集状态根、暂存区、下载区和普通媒体目录继续保持只读。

## What I Already Know

- 生产数据库中的媒体库根目录均为容器内 `/collection/complete`。
- Instabox 主应用以 UID/GID `1000:1000` 运行；采集完成区宿主目录归属用户 UID/GID 1000，目录权限为 `0700`。
- 当前主容器将采集数据卷挂载到 `/collection`，`docker inspect` 显示 `RW=false`；远端 `.env` 未设置 `COLLECTION_ACCESS_MODE`，Compose 默认值为 `ro`。
- 回收站创建同卷 `.qiku-recycle-bin` 并在原父目录内移动文件；只读挂载会在创建回收目录时被映射成该错误。
- `/downloads`、`/media`、`/collection-media` 当前也为只读，但本实例已登记媒体库都不在这些根下；本次不扩大它们的写权限。
- 现有回收站合同已定义 `COLLECTION_ACCESS_MODE=rw` 是回收已发布采集媒体的显式开关；宿主目录权限仍需满足运行账号写入。

## Requirements

- 备份远端现有 `.env` 到权限受限的部署证据目录，不输出或记录其秘密内容。
- 修改 Compose 挂载，将采集状态根 `/collection` 固定为只读，并单独挂载 `/collection/complete` 子树。
- 仅在 Instabox `.env` 设置 `COLLECTION_ACCESS_MODE=rw` 控制完成子树，保留其余部署参数不变。
- 仅重建 `nas` 主应用容器；不重建采集执行端、下载引擎或外部 MoviePilot/Jackett/qBittorrent/nginx 容器。
- 验证容器 `/collection` 保持只读、`/collection/complete` 变为可写挂载，运行账号能在完成区创建和删除一次无业务副作用的探测文件，服务健康正常。
- 不移动、清除或修改现有媒体文件和回收站记录；不更改媒体数据库或任务状态。

## Acceptance Criteria

- [x] 远端 `.env` 变更前副本存在且权限为私有；不含秘密的变更摘要可核对。
- [x] 主应用 `/collection` 保持 RO，`/collection/complete` 实际挂载为 RW；`/media`、`/downloads` 和 `/collection-media` 仍为 RO。
- [x] UID/GID `1000:1000` 可在 `/collection/complete` 创建并删除探测文件，且不能写 `/collection` 状态根。
- [x] 主容器健康检查通过，Instabox 公网健康端点返回成功。
- [x] 远端配置与验收证据记录在 `ssh instabox:/data/home/software/nas/.runtime/deploy/recycle-write-fix-20261211/`，不含真实 SSH 连接值或凭据。

## Definition of Done

- 生产容器仅按本任务限定范围重建并通过挂载、写入和健康复验。
- 更新 Instabox 操作文档，说明不同媒体根目录分别需要的访问模式。
- 记录实际交付、决策、边界、证据和后续事项；不提交 Git、不归档 Trellis 任务。

## Technical Approach

在 Compose 中将 `/collection` 状态根固定为只读，并将同一卷的 `/collection/complete` 单独挂载；在 Instabox 远端 `.env` 备份后添加带中文解释的 `COLLECTION_ACCESS_MODE=rw`，只开放完成子树。通过 `docker compose up -d --no-deps nas` 只重建主应用，再用 `docker inspect`、容器内 UID 探测、健康检查和公网健康端点验证结果。此路径保留同卷回收语义，不向应用开放暂存、私密状态、下载区或普通媒体区写权限。

## Out of Scope

- 改变普通 `/media` 或下载 `/downloads` 的挂载权限。
- 开放 `/collection-media`、采集暂存区以外的其他根目录写权限。
- 代用户执行实际媒体移动、恢复或永久清理。
- 修改回收站业务逻辑、数据库模式、任务状态或容器镜像。

## Technical Notes

- 回收实现：`internal/app/recycle.go`、`internal/app/recycle_paths.go`。
- 媒体挂载：`compose.collection.yaml`、`deploy/compose.instabox.yaml`。
- 长期安全边界：`.trellis/spec/backend/recycle-contract.md`。
- Instabox 连接只使用 SSH 别名 `instabox`；私密连接记录位于 `.trellis/local/instabox-connection.md`。
- 本地 Trellis 与检查命令优先经 `python -B scripts/project_env.py -- ...` 运行。
