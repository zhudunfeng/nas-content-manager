# Instabox 最新版本部署与镜像清理验收

## 实际交付

- 当前 HEAD `baf0ba6` 已冻结并部署到 Instabox 三个自有服务，统一镜像标签 `instabox-20261211-baf0ba6`：主应用、引擎助手、采集执行端。
- Compose 新增主应用专属上传目录 `/data/home/software/nas/uploads:/uploads:rw`；原媒体、采集、引擎和私密目录挂载保持原边界。
- 生产切换前使用 schema12 数据库副本完成 `--network none` 隔离预检；切换时完成源码、数据库、环境、采集状态、引擎连接和私密状态备份。
- 切换前将旧三个自有镜像导出到远端数据盘归档 `.runtime/deploy/latest-20261211-baf0ba6/rollback-images-17f6084.tar`，归档 SHA-256 为 `882c3113594e9d57a9edd042ea2c095e6fe7c2c4cfbe426e4a3e210455b63437`。
- 按用户授权运行一次预览和一次 `bash scripts/prune-instabox-images.sh --apply`，删除16个未被容器或当前 Compose 保护的旧镜像。三个自有仓库各保留一个新标签；qBittorrent、Jackett、MoviePilot、nginx 容器和镜像均保留。未清理 Docker 构建缓存、卷或容器。

## 可复用决策

- Compose 渲染 JSON 省略 `read_only` 时按 Compose 默认值解释为可写；只有显式 `read_only: true` 才拒绝。发布助手和 `runtime-contract.md` 已记录此边界。
- 受限系统盘发布继续复用已核对的生产运行层，只重编译冻结源码中的三个程序和前端；不进行完整基础层重建。
- 镜像清理必须先导出紧邻旧版本到数据盘，并只允许按脚本预览结果执行；当前容器、当前 Compose 镜像和共享外部组件镜像由脚本保护。

## 踩坑与约束

- 首次构建预检因把 Compose 未输出的 `read_only` 当作失败而停止；修正后补充了默认值规范化和已有解包目录的精确复用校验。
- 远端系统盘在构建前约 814 MiB 可用，数据盘约 9.6 GiB；构建过程中必须避免完整基础层重建和全局 prune。
- 旧镜像层与新镜像共享，删除16个标签后 Docker 的虚拟镜像大小基本不变；这是共享层保留，不代表清理失败。

## 验证证据

远端发布证据保存在 `ssh instabox:/data/home/software/nas/.runtime/deploy/latest-20261211-baf0ba6/`，主要文件：

- `build-verification.json`：三个候选镜像构建成功、运行层和有效 Dockerfile 核对。
- `compose-preflight.json`：完整 Compose、三个镜像标签和 `/uploads` 挂载核对。
- `preflight.json`：schema12 隔离数据库副本通过。
- `baseline.json`、`switch.json`：切换前状态摘要和切换完成记录。
- `verification.json`：线上健康、41 个静态资源、2 个账号、111 项私密配置摘要、4 个独立组件容器、三个新镜像及插件能力通过。
- `rollback-images-17f6084.tar`：旧镜像回退归档；切换后再次校验 SHA-256 和 tar 可读。

部署后复验结果：`release.py verify` 返回 `passed: true`；三个自有仓库分别只剩 `instabox-20261211-baf0ba6`，全部7个运行容器保持运行，其中主应用 healthy。

## 未完成事项与下一步

- 本轮未执行真实站点搜索、生产下载、长片播放或指定 NAS 媒体端点访问；健康和插件 capability 只证明服务边界，不等于真实上游可用性。
- 未自动提交或归档 Trellis 任务。若要关闭任务，先按 `.trellis/spec/guides/archive-retrospective-guide.md` 复核本摘要和远端证据，再由维护者执行归档。

## 来源

- 任务要求与验收边界：`prd.md`
- 发布助手：远端 `.runtime/deploy/latest-20261211-baf0ba6/release.py`；本地冻结副本位于 `.runtime/deploy/latest-20261211-baf0ba6/release.py`
- 镜像清理脚本：`scripts/prune-instabox-images.sh`
- Compose：`deploy/compose.instabox.yaml`
- 长期部署合同：`.trellis/spec/backend/runtime-contract.md`
- 操作文档：`docs/instabox-deployment.md`
