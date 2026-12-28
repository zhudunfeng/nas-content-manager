# 迁移 OCI NAS 运行目录到数据盘

- 将 `/opt/nas-content-manager/.runtime` 完整迁移到 `/mnt/data/nas_data/.runtime`，原位置保留精确软链接。保持运行文件权限、属主和层级，不修改容器或其他数据目录。
- 核对挂载、空间、当前写入方、活动套接字和挂载消费者；先复制再做全量校验，原路径切换可回退。不得终止已有登录终端。
- 继续支持 ADUN003 的 `scripts/project_env.py` 构建部署入口。只接受该 Linux 部署根的指定链接及已验证数据盘；本地和所有其余链接继续拒绝。
