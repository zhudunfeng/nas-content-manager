# 最新版本 Instabox 部署交付记录

2026-12-10 15:42:58（北京时间）完成用户授权的最新版本部署。任务保留 review，未自动 Git 提交或归档。连接统一使用 `ssh instabox`；真实连接值仅存在忽略的本地记录中。

## 实际交付

- 来源提交 `17f608419a4d9684c4c92fc1e3fa37e553cf4f8f`，另有明确的 `deploy/compose.instabox.yaml` 三个镜像标签更新；434 份源码和配置冻结，源码摘要 `7cd39313a03b519a79e4ce66a1d1dc491ad8afb7fb0bc9c30debb9a26a25bc64`。完整清单见 [source-manifest.json](source-manifest.json)。
- 主应用、助手和采集执行端统一标签 `instabox-20261210-17f6084`，包含来源级 NAS 私网授权、JMComic 页数预算、浏览器分片下载、本地上传代码及剧集基础流程。三个新镜像身份和程序摘要见 [build-verification.json](build-verification.json) 与 [verification.json](verification.json)。
- 生产 schema10→12 已完成；两个账号、五个会话、73 条媒体、5 个下载、49 个采集任务、原合集和个人进度保留。80 份私有配置、原任务状态、所有持久挂载与端口一致。qB、Jackett、MoviePilot、nginx 四个独立容器身份保持。
- 不修改已保存来源的 `allowPrivate`。在“资源收集 → 来源 → 编辑”中单独开启插件 NAS 私网权限。上传仍按默认关闭，须按 `docs/uploads.md` 配置专属可写卷。

## 可复用决策

- 系统盘受限，先核对三份 Dockerfile 和四份依赖锁，再复用已验收的生产运行层；前端 `npm ci` 完整构建和三个 Linux/amd64 程序仍从冻结源码重新编译。这是增量发布，不是干净基础层重建。来源：[构建证据](build-verification.json)、远端 `Dockerfile.nas*`、`.trellis/spec/backend/runtime-contract.md`。
- 应用与 worker 必须一并更新，因为私网授权和冻结漫画页数跨越两服务。只更新页面不能改变旧 worker 的传输权限。来源：插件私网、JMComic 契约和三程序摘要。
- 新镜像只移除自身 `/app/web/dist` 后复制精确资产，避免旧哈希文件混入当前验收；原镜像仍保留。40 个文件均比较本地、运行容器和公网真实字节。来源：[生产验收](verification.json)。
- 迁移先用真实 SQLite backup 副本在无网络/无端口候选验证；停写后再备份生产数据库、数据、源码、连接和 worker 私有状态，然后明确切换三个服务。来源：[preflight.json](preflight.json)、[switch.json](switch.json)。
- Docker 网络专项使用冻结包编译的独立 Linux 测试探针，在同网络短期容器只读健康接口；不挂业务卷、不读取秘密、不创建生产任务。来源：[plugin-network-verification.json](plugin-network-verification.json)。长期约束已回写 runtime-contract。

## 验证证据

- [local-build-checks.json](local-build-checks.json)：Vue 严格类型、生产构建、Go vet、Go test 和三个 Linux 构建通过。保留 Go 套件为空，因此 Go test 只计编译证据；原本地功能覆盖见各功能任务，不重复计成本轮目标交互。
- [build-verification.json](build-verification.json)：复用运行层配方核对、基础镜像、有效 Dockerfile、三份新镜像身份及程序摘要。
- [preflight.json](preflight.json)：生产副本实际 schema10→12，quick_check=ok、外键零违规、历史主要表数量及账号/会话/个人状态摘要保持；候选容器已移除。
- [verification.json](verification.json)：生产 schema12、主应用 healthy/重启0、三个实际程序摘要、80份私有配置、四个原组件、所有挂载与端口、原任务、40个公网文件及插件能力通过；qB5.2.4与Jackett认证发现通过。MoviePilot仅证明原容器运行，不计站点认证或资源搜索成功。
- [preservation-verification.json](preservation-verification.json)：来源、外部连接、订阅、目标偏好、导入映射和个人合集共7表逐行摘要与切换前完全一致；三个自有服务有界启动日志未出现ERROR或panic标记。主应用12条WARN全部为来源边界验收主动触发的“已拒绝跨站修改请求”。
- [plugin-network-verification.json](plugin-network-verification.json)：实际 Docker DNS 和私网自定义端口的6组验证，覆盖授权直连/代理、未授权拒绝、代理认证隔离、元数据/保留地址及公网特殊端口拦截。探针 SHA256 `7958a02a0d1cc727771fb4982ba3e7931918a4ea95c6026a931c8b703c554abe`；临时单测源已删除，拥有的短期容器已移除。
- [public-origin.json](public-origin.json)：真实 HTTPS 入口32项来源边界，未创建账号或会话。
- [public-browser.json](public-browser.json)：独立 Edge 的1440×1000、390×844登录页，无横向溢出、pageerror或失败请求；原生同源空 setup POST 返回400参数错误，初始化状态保持。
- [private-connection-audit.json](private-connection-audit.json)：受跟踪、暂存、未忽略新增文件无真实 SSH 连接值，私有记录被忽略且未跟踪。

## 踩坑与约束

- 副本验收使用真实新表名 `video_download_series`；发布探针按实际健康协议读取，不假设 worker 镜像内有 curl。
- 私网授权只授予传输策略，不建立额外路由/DNS。测试确认同 Docker 网络 NAS 服务可达，不是指定用户 NAS 媒体端点或上游站点的验收。容器 NET_HOST_0002 指向自身。
- 新上传代码上线不自动授予普通媒体写权限；专属根为显式启用契约，保持既有环境不变。
- 发布后系统盘约0.89GiB、数据盘约11.06GiB可用。没有删除镜像、卷、媒体或显式执行 prune；旧版本保留。后续完整重建前须重新测量两个文件系统。
- 发布后文档和验收记录单独同步，不改冻结构建清单，不将其声称为新二进制构建输入。
- `add_session.py` 默认会自动提交任务与日志记录。本次遗漏 `--no-commit` 后确认新增提交仅属工具记录且父提交仍是原HEAD，随即仅撤销该提交并保留全部文件修改；最终没有新增Git提交或推送。长期命令示例已补上 `--no-commit`，后续日志必须显式使用该参数。来源：`.trellis/workflow.md`、`.trellis/scripts/add_session.py`。

## 回退与下一步

远端材料根为 `/data/home/software/nas/.runtime/deploy/latest-20261210-17f6084/`，包含冻结源码和归档、三个 Linux 产物、有效 Dockerfile、私有诊断日志、发布脚本和 JSON 证据。`before/library.db` 是停服后的一致性快照，`before/data/`、`before/source/`、`before/collection-state/`、`before/engine-connections/`、`before/worker-secrets/` 保存原数据及配置。之前的三个镜像仍保留。

人工核对上线后业务写入并确认无活动任务后，可使用：

```sh
python3 -B /data/home/software/nas/.runtime/deploy/latest-20261210-17f6084/release.py rollback
```

该入口停止三个服务，恢复旧源码及切换前数据库，将上线后数据库移到 `failed-version/` 保留。schema12 不能直接交给 schema10 旧程序；恢复快照会回到切换前业务点，必须先处理之后的业务变化。本次没有执行或完整演练回退。

部署授权范围无剩余阻塞。未新增/重试生产下载、未操作生产影片播放、未验证指定 NAS 媒体端点/真实站点下载、长片吞吐或移动设备兼容性。相关范围可在有明确样本与操作授权后另行验证。源码与记录留给用户审阅提交，任务不自动归档。

> `NET_` 网络端点与来源见[本地记录](../../../../local/markdown-network-endpoints.md)。
