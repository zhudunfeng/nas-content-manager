# OCI 完成子树写权限修复候选

仅调整实例机器覆盖 `deploy/compose.host.yaml` 的一条挂载和私有 `.env` 的一个参数：

```diff
 services:
   nas:
     volumes:
       - /opt/nas-content-manager/collection/data:/collection:ro
-      - /opt/nas-content-manager/collection/data/complete:/collection/complete:ro
+      # 仅已发布完成子树可显式启用回收写入，采集状态根保持只读。
+      - /opt/nas-content-manager/collection/data/complete:/collection/complete:${COLLECTION_ACCESS_MODE:-ro}
```

私有 `.env` 原字节保留后追加：

```dotenv
# 允许主应用回收已发布采集媒体，仅作用于complete子挂载，不开放状态或暂存根。
COLLECTION_ACCESS_MODE=rw
```

独立预检使用相同项目根及原有 Compose 文件顺序，替换机器覆盖为私有候选；完整有效配置仅允许 NAS `/collection/complete` 的 `read_only` 从 true 变为 false。真实 host complete bind 不变，父 `/collection`、其他挂载、镜像、环境、端口和网络不变。预检不写入线上配置。

应用前生成 SQLite 在线一致性备份并记录媒体身份及业务摘要；只重建同镜像 `nas`。回退仅在现文件仍等于原字节或本轮候选时恢复两文件，再以原配置仅重建 NAS，不回写数据库或真实媒体。

验收执行实际应用 UID 的所有受影响父目录可写检查；代表漫画/视频父目录仅创建非媒体扩展名的自有临时文件和目录，验证同卷移动、还原和精确清理。它验证操作系统能力，不等同于调用真实媒体回收 API；实际条目由用户重试。
