# 迁移 OCI NAS 普通媒体和托管资源目录到数据盘

- ADUN003 的 NAS 主容器将 `/media` 直接绑定到 `/mnt/data/nas_data/media`，保留现有只读权限和容器路径。不得改动 `/downloads`、采集、上传、镜像或其他服务。
- 切换前确认两个目录的内容、绑定消费者、活跃任务和 `/media` 关联记录。若发现数据或持久物理身份，先核对迁移方案，禁止覆盖目标或把已登记媒体当作空目录处理。
- OCI 末尾 Compose 覆盖和部署检查须固定真实数据盘、要求媒体目录预先存在，并延续 `MEDIA_ACCESS_MODE` 的读写边界。验证运行时挂载、三个公网健康检查和未变更容器身份。
- 按用户追加要求，将 NAS 的 `/collection-media` 直接只读绑定到 `/mnt/data/nas_data/collection-media`。四个托管资源组件须继续用同一内容，通过 systemd 持久宿主绑定保留模板认可的 `/data` 来源和助手的 `/managed/collection-media`。保留认领标记、数字属主、目录结构、组件私密卷和工作状态；不迁移插件 `/collection`。
