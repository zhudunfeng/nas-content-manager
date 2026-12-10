# 部署最新合集与采集更新到 Instabox

## 目标与授权

用户要求将当前项目最新修改部署到既有 Instabox。此次冻结本地 `b7864e8` 的受版本控制构建输入及本次镜像标签修改，更新三个自有服务，保留账号、会话、媒体、下载、连接与外部组件。沿用用户既有部署授权，无阻塞问题。

## 已确认背景

- 远端当前为 `instabox-20261208-91681dc`，主应用 healthy，三个自有服务均运行。
- 最新修改包括个人漫画/视频/图片合集、JMComic/UAV 多选下载、UAV 下载进度与入库名称修正；数据库需要 schema9→10。
- Docker/containerd 在独立16GiB系统盘，剩余约1.2GiB；数据盘约13GiB。基础工具及四份插件依赖锁没有代码变更，可核对后复用生产运行时层。
- 生产根 `/data/home/software/nas`；连接仅使用 `ssh instabox`，真实值见 Git 忽略的 `.trellis/local/instabox-connection.md`。

## 执行范围

1. 保存当前运行身份、数据库一致性副本与私有配置摘要；确认无活动采集，检查两块盘。
2. 冻结并逐文件校验上传输入；从最新源码构建三个程序及严格类型检查后的前端，标注版本与有效 Dockerfile、运行时基底。
3. 在无网络、无发布端口的隔离容器验证真实生产副本 schema9→10、完整性及原个人状态/业务数据保留。
4. 短暂停止三个自有服务，备份最新数据库/配置/任务状态/源码，再切换；外部 qB、Jackett、MoviePilot、nginx 保持原容器。
5. 验证生产 schema10、容器健康/重启计数、原私有配置、挂载只读边界、助手与 worker、qB/Jackett 原凭据认证、真实公网前端字节和来源检查。
6. 保存证据、回退入口和维护说明；未授权自动提交或归档。

## 验收标准

- [x] 三个自有镜像 `instabox-20261209-b7864e8`，完整 revision 标签对应冻结源码，构建日志可追溯。
- [x] 隔离迁移和生产 schema10 检查通过，账号/会话/个人状态及既有业务数据保留。
- [x] 原外部组件容器身份、私有连接、持久挂载及媒体权限保持。
- [x] 公网 health/status/首页及实际 JS/CSS 与镜像构建一致，包含合集与批量/进度界面。
- [x] 来源验证通过；新增下载、第三方站点搜索、媒体删除不属于此次部署验收。
- [x] 回退材料、证据、文档和项目有用的总结落盘，私有连接审计通过。

## 技术与质量边界

沿用 `.trellis/spec/backend/runtime-contract.md` 的受限系统盘升级契约；生产副本迁移不替代账号重新初始化。复用运行时必须比较四份依赖锁且记录基底身份。不能用本机已完成的合集/批量/进度浏览器回归冒充本次生产交互测试。构建通过不等于真实站点下载已通过。若上线后回退数据库，必须先评估新写入。

## 来源

- `.trellis/tasks/archive/2026-12/12-08-instabox-latest-deploy/summary.md`
- `.trellis/tasks/archive/2026-12/12-09-media-albums/summary.md`、`verification.md`
- `.trellis/tasks/archive/2026-12/12-09-uav-download-progress/summary.md`
- `.trellis/tasks/archive/2026-12/12-09-jmcomic-batch-download/summary.md`
- `.trellis/tasks/archive/2026-12/12-09-uav-batch-download/summary.md`
- `.trellis/spec/backend/media-album-contract.md`、`backup-contract.md`
- `docs/instabox-deployment.md`、`deploy/compose.instabox.yaml`
