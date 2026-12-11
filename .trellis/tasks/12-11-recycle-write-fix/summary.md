# 回收站写入权限修复总结

## 实际交付

- 查明 Instabox 所有已登记媒体库都指向容器内 `/collection/complete`；其父卷 `/collection` 因未设置 `COLLECTION_ACCESS_MODE` 按 Compose 默认值只读，导致回收目录创建失败并显示“无法写入媒体目录”。
- Compose 保持 `/collection` 状态根只读，只为同卷 `/collection/complete` 增加独立访问模式挂载。生产设置为 `COLLECTION_ACCESS_MODE=rw` 后只重建主应用容器。
- 生产挂载和服务复验通过：父状态根写入被拒，完成区 UID/GID 探测文件创建/删除成功；其他媒体根仍只读；容器及公网健康检查通过。

## 可复用决策

- 为已发布采集媒体启用回收能力时，将完成目录作为同一底层卷的独立子挂载；不要为了可回收而开放整个采集状态根。
- Docker 的 RW 标志和宿主 UID/GID/ACL 是两项独立条件。验收应分别检查实际挂载及运行账号的真实 create/delete 行为。
- 不用真实用户媒体作为权限探测；使用完成目录内创建后立即删除的唯一临时文件。

## 踩坑与约束

- 回收失败是部署挂载模式问题，不需要改动回收 API、数据库或容器镜像。
- `COLLECTION_ACCESS_MODE=rw` 只应用于 `/collection/complete`；下载、普通媒体、引擎资源、采集暂存和私密状态继续保持各自原权限。
- 本轮未在网页中移动真实媒体，最终用户操作路径仍待用户实际复测。

## 验证证据

- 远端脱敏 JSON：`ssh instabox:/data/home/software/nas/.runtime/deploy/recycle-write-fix-20261211/verification.json`
- 变更前私有环境备份：同目录 `env.before`（权限0600）；Compose 变更前备份：`compose.collection.before.yaml`、`compose.instabox.before.yaml`。
- 质量证据：远端 Compose 渲染断言、`docker inspect` 运行态挂载核对、容器 UID/GID 探测、容器 `healthy`、公网 `/healthz` 成功。

## 未完成事项与下一步

- 请用户刷新栖库页面后重试“移入回收站”；若该条目不是 `/collection/complete` 下的内容，应按其媒体库根路径启用对应专用挂载开关并单独复验。
- 未提交 Git，也未归档 Trellis 任务；无代码级媒体操作测试需求，因为本轮只调整部署挂载权限。

## 来源

- 需求与范围：`prd.md`
- 生产验收：`acceptance.md`
- 回收挂载合同：`.trellis/spec/backend/recycle-contract.md`
- Compose：`compose.collection.yaml`、`deploy/compose.instabox.yaml`
- 操作文档：`docs/instabox-deployment.md`
