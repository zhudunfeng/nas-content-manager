# ADUN003 运行目录迁移结果

- `/opt/nas-content-manager/.runtime` 已通过原子切换成为指向 `/mnt/data/nas_data/.runtime` 的软链接。迁移约 8.4 GiB 的目录，复制清单含 99,591 个普通文件及一个未监听的旧 Unix 套接字。使用数字属主、权限、硬链接、ACL 和扩展属性保留选项，完整校验退出码为 0，差异为空。
- 目标端权限探针首次发现空 `cache` 归 root，切换脚本恢复原位置和配置，容器继续运行。确认并记录数据副本未新增、修改文件后，只把新副本的这个空目录改回部署账号，再次切换。部署账号实际写读探针、生产 Python 3.8 构建环境入口、OCI 发布预检和三个 NAS 域名 `/healthz` 均通过。15 个容器的 ID 和启动时间不变。
- `scripts/project_env.py` 只准许生产 Linux 的固定运行目录链接，并复用 `scripts/verify_oci_storage.py` 的实际数据盘检查；其他路径及下层软链接继续拒绝。Windows 本地构建入口通过实跑，Linux 负向测试覆盖错误目标、错误 UUID 和下层链接。源码打包不包含运行目录或旧副本。
- 系统盘回退副本保留为 `/opt/nas-content-manager/.runtime.pre-migration-oci-data`。暂未释放这部分系统盘空间；清理前须核对旧副本没有新写入或会话占用。受限归档含挂载与校验依据：`/mnt/data/nas_data/.runtime-migration-adun003/accepted.json`、`checksum-exit`、`deploy-guard.json`。后续使用和边界见 `docs/oci-storage-deployment.md`、`docs/project-build-environment.md` 和 `.trellis/spec/backend/oci-storage-contract.md`。
