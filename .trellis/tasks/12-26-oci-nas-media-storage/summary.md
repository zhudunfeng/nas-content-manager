# ADUN003 普通媒体和托管资源目录迁移结果

- NAS `/media` 已直接只读绑定 `/mnt/data/nas_data/media`。新旧目录均为空，一个已有媒体库的容器路径保持不变，无媒体条目或回收记录需要迁移。只重建 NAS 主容器，仍使用原镜像；第一阶段其他 14 个容器均未重启。旧普通媒体目录和目标原有权限均保留。
- 随后 NAS `/collection-media` 也直接只读绑定 `/mnt/data/nas_data/collection-media`。停止 NAS、助手和四个托管资源组件后，保留数字属主、权限、归属标记和五个库目录，复制并校验。原数据保留在宿主持久绑定下方；旧组件路径、镜像和私密卷均保持。qBittorrent、采集执行端等另外 9 个容器的 ID 和启动时间均未变化。
- 生产确认两项 NAS 直接挂载、四个组件 `/data` 及助手 `/managed/collection-media` 指向正确目录；后六者共享同一设备和 inode。标记的内容、模式和数字属主不变，UID/GID 1000 读写探针通过。助手确认四个组件均运行且 HTTP 可响应。三个 NAS 域名的 HTTPS 健康检查均为 200。第二阶段的初次运行时检查把 Docker 挂载数组顺序误当作配置变化；恢复分支保留新数据目录，之后按挂载目标逐项核对，证明没有源、权限、镜像或私密卷偏差。最终验收无须再次重启服务。
- 持久配置：`deploy/compose.oci-storage.yaml`、`scripts/verify_oci_storage.py`、`deploy/systemd/nas-collection-media.mount`、`deploy/systemd/docker-oci-storage.conf`。开机模式和 Docker 依赖关系均验收，后续 `scripts/deploy_oci.py` 核对 10 个显式绑定；实例和 Docker 均未为此切换重启。保留部署配置和原始回退快照，发生新写入时不能自动切回旧目录。
- 经验与来源：同一组件的 Docker 挂载列表顺序不保证稳定，应按容器目标比较挂载集合，并从运行进程核对设备号与 inode。共享资源目录需保留托管模板使用的固定宿主来源，不能令 NAS 和组件读取不同副本；见 `docs/oci-storage-deployment.md` 与 `.trellis/spec/backend/oci-storage-contract.md`。生产验收和回退记录位于 `/opt/nas-content-manager/.runtime/deploy/oci-nas-media-storage/` 与 `/opt/nas-content-manager/.runtime/deploy/oci-nas-collection-media/`（受限目录）。
