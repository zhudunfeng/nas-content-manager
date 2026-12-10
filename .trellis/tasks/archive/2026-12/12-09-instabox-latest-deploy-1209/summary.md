# Instabox 最新合集与采集版本部署验收

日期：2026-12-09。用户明确要求将项目最新修改部署到既有 Instabox，本次已完成上线与下列实际验收；未自动提交或归档。SSH统一使用 `ssh instabox`，真实连接仅在Git忽略的本地记录。

## 实际交付

- 冻结源码 `b7864e87ce4dfd40adb62c8b0f42e7efbdbfda94` 的374个受版本控制输入，本次仅将三个Compose镜像标签改为 `instabox-20261209-b7864e8`。源码归档2042085字节，SHA256 `674b6cb00d6e4412d214e8742f856daa05c1939cda50b41ed9b8ebd1239bc818`；完整文件清单见 `source-manifest.json`。
- 主应用、引擎助手、采集执行端已构建并切换到新标签。包含个人漫画/视频/图片合集、JMComic/UAV多选下载、UAV下载进度及视频入库标题修正。
- 生产数据库schema9→10；新增两张STRICT合集表，quick_check=ok、外键错误0。两个账号、5个会话、收藏/标签/进度摘要及原主要业务数量保留。
- 57条媒体ID与其余字段保留，5条已有UAV视频只修正title/updated_at；逐条按媒体库、规范发布目录、精确文件路径、大小和修改时间绑定唯一持久获取任务，标题一致。54份原私有配置字节完全一致。没有创建账号、重置凭据、重试旧任务、提交下载或删除媒体。

## 可复用决策

- 先通过SQLite backup API制作真实生产副本，在独有且`--network none`、无端口容器验证迁移，完成后删除该容器；预演不使用生产挂载和真实媒体。
- 切换时先停止三个自有写入方，保存最新一致性快照、完整data、worker私有状态、连接与令牌、旧源码和Compose配置。源码目录整体替换，保留原副本。
- Docker/containerd在独立16GiB系统盘，采用已记录的增量运行时复用。四份依赖锁及完整Dockerfile配方与既有生产版本一致，三个Go程序与前端仍从最新冻结源码重编译，主前端包含严格类型检查。
- 复用镜像中可能保留旧散列静态文件，不能按目录同名前缀累计当前功能验收；追加从当前index入口递归核对依赖图，验证合集、多选和进度实际模块。长期规则已回写runtime-contract。

## 踩坑与约束

- 构建峰值系统盘余量曾约268MB，完成后BuildKit自动回收中间缓存，系统盘恢复约1.7GiB，数据盘约12GiB。显式私有缓存筛选第一次为空并安全终止，复核后记录skip；本次没有执行prune、删除镜像或卷，上一版三个生产镜像仍存在。
- 新增静态资源图检查首次把第三方脚本里的示例文件名当作构建资源而遇到404，属于验证器过宽匹配；改为仅跟踪实际构建资产清单中的引用。原15个公网静态字节检查此前已通过，不将失败轮累计。
- SSH传输出现一次短暂断连，重传后继续只读审计与文档同步；未因此重复切换或还原数据库。
- 普通媒体与受管完成根保持原只读挂载；部署合集代码不扩大回收写权限。真实站点搜索/下载、生产账号合集写入、容量和性能未验收。

## 验证证据

- `preflight.json`：真实生产副本schema9→10、账号/会话/个人状态摘要及原主要业务数量保留，两张STRICT合集表与完整性通过；隔离容器已删除。
- `verification.json`：三个自有服务running、重启数0、主应用healthy，完整revision正确；公网health/status、15个实际静态资源字节通过，其中部分为复用层保留旧资产，另见当前入口依赖图审计。
- `current-assets.json`：当前入口实际引用的26个资源、最新MediaAlbums/CollectionCenter/ReaderDialog模块及合集、多选、进度标记均通过公网与容器字节比对。
- `title-audit.json`：57条媒体ID及其余字段保留，5条UAV标题与唯一对应持久任务精确匹配，记录matchedTaskId及文件身份核对；没有重新下载原视频。
- `final-audit.json`：54份私有配置完全一致；`runtime-reuse.json`记录两份生产基底ID和四份依赖锁摘要；`cache-cleanup.json`明确没有执行显式清理。
- `public-origin.json`：32项真实HTTPS来源验证通过，setupRequired=false，无新账号/会话创建。
- 原qB永久凭据真实认证与v5.2.4、Jackett认证发现通过；worker的jmcomic/uav/local/web能力可用。MoviePilot/qB/Jackett/nginx四个容器ID保持原样；组件运行不等于站点用户认证或新下载通过。
- 本机Go vet、全包Go test、Vue严格类型、Python AST、差异空白及Trellis检查通过。Go全部包无保留测试文件，仅计编译；没有新增单元测试源。发布独立审查见 `research/deployment-check.md`，未发现未解决问题，独立审查没有连接生产。
- 既有业务行为回归沿用各任务原记录，未重复计为生产浏览器验收：个人合集 `.trellis/tasks/archive/2026-12/12-09-media-albums/verification.md`，UAV进度 `.trellis/tasks/archive/2026-12/12-09-uav-download-progress/verification.md`，漫画/视频多选各自verification。

## 回退材料与下一步

远端证据根：`/data/home/software/nas/.runtime/deploy/latest-20261209-b7864e8/`。保留 `source/`、`source.tar.gz`、摘要、有效Dockerfile、三份build日志、部署/审计脚本及证据。切换前一致性数据库为 `before/library.db`，完整数据 `before/data/`，旧源码 `before/source/`，worker状态 `before/collection-state/`，私有连接/令牌为 `before/engine-connections/`、`before/worker-secrets/`。

人工回退入口：

```sh
python3 -B /data/home/software/nas/.runtime/deploy/latest-20261209-b7864e8/deploy.py rollback
```

此入口会停止三个自有服务并恢复切换前数据库及旧源码；本次未执行或完整演练。恢复前必须评估上线后写入，快照恢复将丢弃更新后的数据库数据，旧schema9程序不能直接读取schema10。

本次授权部署无剩余阻塞项。后续由用户刷新原公网地址使用新功能；代码和记录由用户审阅提交，任务保持review。来源：本任务 `prd.md`、上述JSON与审查报告，`deploy/compose.instabox.yaml`、`docs/instabox-deployment.md`、`docs/verification.md`；长期规则见 `.trellis/spec/backend/runtime-contract.md` 与 `media-album-contract.md`。
