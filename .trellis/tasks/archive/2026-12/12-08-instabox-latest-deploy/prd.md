# 将最新项目版本部署到 Instabox

## 目标与授权

按用户“请将项目最新修改部署到 Instabox”的要求，将当前完整项目版本部署至既有 Docker 安装。开始时工作区干净，源码版本为 `91681dc`（2026-12-08），包含漫画连续阅读、漫画标题、回收站与此前 JMComic/UAV 修复。

## 范围与约束

- 通过既有 SSH 连接部署至 `/data/home/software/nas`，继续使用 8090 公网 HTTPS 入口。
- 使用冻结源码构建主应用、采集执行端与引擎助手，镜像使用本次提交专用标记。
- 切换前备份一致性 SQLite 快照、原 Compose 配置与运行身份；保留原镜像及可执行回退说明。
- 保留用户、会话、媒体库、下载记录、已接入组件、私密配置与原有目录权限。普通媒体继续按现有只读配置挂载；不因部署自动开启文件回收写权限。
- 不提交新下载、重试旧任务、批量清理镜像或更新 qBittorrent、Jackett、MoviePilot 的产品版本。系统盘空间不足时，仅完整导出并核验一个确定无容器使用的旧镜像后移除其Docker引用；直接回退生产镜像保留。

## 验收标准

- [x] 冻结源码身份与构建镜像可追溯，三个镜像构建成功。
- [x] Vue 严格类型/生产构建、Go 编译及必要静态检查通过。
- [x] SQLite 切换前快照完整，迁移后结构与数据保留检查通过。
- [x] 三个服务就绪，公网健康、真实静态资源与来源校验通过。
- [x] 下载器、索引器、MoviePilot 与 nginx 保持原容器身份，采集插件能力可用。
- [x] 记录部署证据、限制和回退入口。

## 执行方案

1. 读取 Trellis 规范与前次部署记录，检查现场容量、活动任务和运行身份。
2. 生成只含受版本控制构建输入的归档，传到远端私有部署目录；在隔离源码目录构建。
3. 先完成构建与检查，再短暂停止主应用/执行端，保存一致性数据和原配置，切换配套镜像。
4. 检查数据库、内部服务与公网入口，保留脱敏结果，记录实际范围。

## 来源

- `.trellis/tasks/archive/2026-12/12-08-comic-reader-groups/verification.md`
- `.trellis/tasks/archive/2026-12/12-08-instabox-jmcomic-directory/summary.md`
- `docs/instabox-deployment.md`
- `.trellis/spec/backend/runtime-contract.md`
- `.trellis/spec/backend/recycle-contract.md`
- `deploy/compose.instabox.yaml`
