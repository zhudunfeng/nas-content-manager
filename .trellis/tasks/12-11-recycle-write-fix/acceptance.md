# Instabox 回收挂载修复验收

## 生产配置

- 变更项：Instabox `.env` 中设置 `COLLECTION_ACCESS_MODE=rw`。
- 变更前 `.env` 私有备份：`ssh instabox:/data/home/software/nas/.runtime/deploy/recycle-write-fix-20261211/env.before`，权限 `0600`。
- 主应用 Compose 只重建 `nas`；运行镜像仍为 `nas-content-manager:instabox-20261211-baf0ba6`，UID/GID 为 `1000:1000`。

## 验收结果

- Compose 与运行态都确认 `/collection` → `/data/home/software/nas/collection/data` 为只读，`/collection/complete` → `/data/home/software/nas/collection/data/complete` 为可写。
- 容器 UID/GID `1000:1000` 对 `/collection` 状态根写入被拒；在 `/collection/complete` 创建并删除临时探测文件成功。
- `/media`、`/downloads`、`/collection-media` 和连接/秘密挂载保持只读。
- `nas-nas-1` 健康状态为 `healthy`；公网 `/healthz` 返回 `{"status":"ok"}`。
- 未对用户媒体执行移动、恢复或永久删除；真实页面操作留待用户下次点击验证。

## 证据

- 脱敏远端结果：`ssh instabox:/data/home/software/nas/.runtime/deploy/recycle-write-fix-20261211/verification.json`
- 变更前 Compose 文件副本保存在同一目录，文件名为 `compose.collection.before.yaml` 和 `compose.instabox.before.yaml`。
- Compose 渲染、挂载来源/模式及用户身份已通过远端 `docker compose config` 与 `docker inspect` 核对。
