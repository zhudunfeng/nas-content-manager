# OCI NAS 下载目录迁移结果

- ADUN003 已上线：NAS `/downloads` 直接只读绑定 `/mnt/data/nas_data/downloads`。原下载根只有空的 `staging` 和 `complete`，NAS 下载记录、操作和回收记录均为 0，qB 没有恢复文件。等当时运行的漫画采集完成并入库后，停止相关写入方，以 `rsync -aHAX --numeric-ids` 复制并通过校验模式比对。旧目录内容仍保留在宿主绑定下，可用于受控回退。
- 托管助手仍使用固定 `ENGINE_HOST_ROOT`，宿主 `engines/downloads` 通过 systemd 持久绑定到新位置。保留原 qBittorrent、MoviePilot、AutoBangumi、Sonarr、Radarr 和助手容器，重启以重新打开挂载；仅重建 NAS 主容器，仍使用原镜像。采集执行端在内的其他八个容器的 ID 和启动时间均保持不变。
- 生效 Compose 仅改变 NAS `/downloads` 的来源和自动建目录选项。运行时七个命名空间检查到相同的设备和 inode；UID/GID 1000 实际写读探针通过。八项绑定检查、开机模式守护、Docker 对 mount unit 的依赖均通过；错误 UUID 和下载权限配置不一致被明确拒绝。三个 NAS 域名 `/healthz` HTTPS 200，qB WebUI HTTP 200，MoviePilot 与 AutoBangumi 健康检查通过。最近的漫画采集保持为 `completed/imported`。
- 首次切换的临时 shell 权限探针因引号解析失败，回退至原配置。确认旧 NAS 健康后，改用类型明确的 Python 读写探针重新上线，上述结果来自成功的一次。未重启实例或 Docker，未提交新的下载任务；开机依赖通过配置及当前实例检查，实际重启恢复未在本次复验。
- 可复用决策：助手按固定宿主来源验证其托管容器，不能只改 NAS 的挂载或用软链接替换这一来源。让 NAS 直接绑定、旧宿主路径用持久绑定后，生产发布守护同时检查两侧物理身份。配置和操作说明见 `deploy/compose.oci-storage.yaml`、`scripts/verify_oci_storage.py`、`deploy/systemd/nas-downloads.mount`、`deploy/systemd/docker-oci-storage.conf`、`docs/oci-storage-deployment.md` 和 `.trellis/spec/backend/oci-storage-contract.md`。生产证据及回退快照位于 `/opt/nas-content-manager/.runtime/deploy/oci-nas-downloads-storage/`（受限目录）。
