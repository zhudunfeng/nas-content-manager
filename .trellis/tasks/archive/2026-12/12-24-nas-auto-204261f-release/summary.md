# ADUN003：NAS auto 204261f 生产发布

- 从本地与远端一致的 auto 提交 `204261ff69b02731ff134e8ce5be778264cfd7a2` 冻结 480 个源码路径。OCI ARM64 构建的生产镜像为 `nas-content-manager:auto-204261ff69b0`。前端与 Go 构建、Go vet/test 通过。另两个 NAS 自有服务有 120 项相关构建输入未变，仅替换主服务。见 `stage.json`、`source-manifest.json`、`build.json`。
- 同一镜像的隔离运行通过漫画与 JMComic 99 项集成断言（上游使用回环协议样例）及图片上传和封面 83 项断言。见 `comic.json`、`verification.json`。
- 直接启动的迁移演练因生产历史外键问题回滚，未影响生产。两条既有漫画章节引用与两条任务引用指向不存在的条目。采用冻结版本的 v14 DDL，在单一受限连接和事务中完整保留 1,003 条章节关系并核对精确异常集合，验证通过后才提交。模拟回退验证了旧镜像可重新打开；若已有 v14 手工章节则拒绝下迁。见 `gates-first.json`、`migration-blocker.json`、`migration.json`。历史孤立引用未修复，后续如需清理应单独评估业务影响。
- 首次切换在停机后的只读备份遇到 WAL/SHM 访问失败，确认配置未变后启动原容器。重试把一致性备份留在停机前，停机校验以应用 UID 读取挂载，之后按演练执行迁移。仅重建 NAS 主容器，其他 14 个容器未重建或重启。真实数据盘绑定、数据库完整性、章节关系校验、采集执行端四项能力和引擎助手均通过。见 `rollout-first.json`、`restore-original.json`、`rollout.json` 与 `.trellis/spec/backend/oci-storage-contract.md`。
- 三个域名验收通过：公网与源站健康状态 200、各 49 个静态资源与运行镜像一致、匿名上传设置与图片封面保持 401。VS Code 和 n8n 也正常。见 `public.json`。没有登录生产账号或运行真实站点下载。
- 核验所有容器及 Compose 的引用后，归档旧 NAS 镜像并移除该镜像和临时构建镜像；余下 15 个镜像均被引用。回退材料见 `cleanup.json` 和经 `ssh instabox` 访问的私有路径 `/opt/nas-content-manager/.runtime/deploy/nas-auto-204261f/retry-1/`。不可直接把停机前备份覆盖到有新写入的生产库；数据库仍为 v14 时不能只切换回旧镜像。
