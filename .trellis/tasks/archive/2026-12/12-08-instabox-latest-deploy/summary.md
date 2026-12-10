# Instabox 最新版本部署验收（2026-12-08）

## 实际交付

- 部署源码 `91681dc6a017a96600347cf573bcc19a6b12fe21`，包含漫画连续阅读分组/页码、漫画标题、回收站与此前 JMComic/UAV 修复。三个自有服务统一镜像标签 `instabox-20261208-91681dc`。
- 冻结361个受版本控制构建输入，逐文件验证摘要。归档SHA256 `835c006a8d42f814dd697b08280367f6eb492df9df593bfa3ccaeb7a460477c5`。
- 源码及数据仍位于 `/data/home/software/nas`；普通媒体与受管根保持原只读授权。生产SQLite由schema8升级到9，两个账号、会话和个人状态摘要、原业务数量及非活动采集任务状态保留。

## 可复用决策

- 先使用SQLite backup API制作一致性副本，在无网络、无发布端口的独占容器验证迁移，再短暂停服备份切换。该隔离容器已删除。
- 源码目录整体替换，保留原副本，避免旧文件残留污染后续构建；`.env`及所有业务数据原位保留。
- 明确区分全量基础层构建与复用生产运行时的增量发布；长期约束已写入 `.trellis/spec/backend/runtime-contract.md`。

## 踩坑与约束

- Docker/containerd位于独立16GiB系统盘。原Dockerfile编译前后端成功，导出时重复解包FFmpeg/LLVM系统层触发ENOSPC；`/data`空间充足不能解决该错误。
- 最终主应用复用 `instabox-20261208-duplicate-resource` 系统工具层，执行端复用 `instabox-20261208-jmcomic-directory` 依赖层；四份插件依赖锁核对一致。三个自有程序与前端全部从冻结源码重新编译。
- 一个无容器使用的旧执行端镜像 `instabox-20261208-uav-space-fix` 完整导出为数据盘上的 `rollback-uav-space-fix.tar`，校验成员及摘要后移除Docker引用。归档351864320字节，SHA256 `a0997e184c12df53f566393f03ce5e59eff62d5e47a1d7fead2308155139cde7`；直接回退生产镜像仍保留。
- 最终系统盘约1.2GB、数据盘约14GB余量。后续全量基础层重建仍须单独检查Docker存储余量。

## 验证证据

- 本机 `go vet ./...`、`go test ./...` 退出0；当前包没有保留单元测试，空套件不计行为覆盖。远端Docker实际完成严格Vue类型/生产前端构建及三个Linux Go程序编译。
- [隔离迁移](preflight.json)：schema8→9、quick_check=ok，账号/会话/个人状态摘要与原业务表数量保留。
- [生产验收](verification.json)：三个服务running、重启计数0、主应用healthy、镜像revision正确、挂载/只读边界正确。公网healthz=ok、setupRequired=false，首页与五个真实JS/CSS资源字节等同容器构建，包含ReaderDialog与ComicPageImage。
- [来源校验](public-origin.json)：32项断言通过，同源空请求进入参数校验，跨站/伪造代理头被拒绝；无账号或会话创建。
- qB原永久凭据真实认证、有效Cookie与v5.2.4核验通过；Jackett原API Key认证发现成功。JMComic/UAV/local/web实际能力可用。
- MoviePilot、qB、Jackett、nginx四容器ID不变。MoviePilot运行健康不代表站点用户认证通过，本次未搜索或提交影片下载。
- 部署后[追加审计](final-audit.json)核对18份原私有配置/连接文件字节与备份一致，没有输出私密内容。
- 阅读器原80项隔离浏览器验收见 `.trellis/tasks/archive/2026-12/12-08-comic-reader-groups/verification.md`；本次核对其真实公网构建资产，不重复计为生产浏览器交互验收。

## 回退、来源及未完成范围

- 远端证据、构建日志、有效Dockerfile和备份：`/data/home/software/nas/.runtime/deploy/latest-20261208-91681dc/`。
- 原数据库：`before/library.db`；原完整数据：`before/data/`；原采集状态：`before/collection-state/`；原源码及配置：`before/source/`。
- 人工回退入口：`python3 -B /data/home/software/nas/.runtime/deploy/latest-20261208-91681dc/deploy.py rollback`。它会停服并恢复切换前数据库；实际回退前须评估上线后新增业务数据。本次未执行回退。
- 需求：`prd.md`；部署版本：`deploy/compose.instabox.yaml`；维护说明：`docs/instabox-deployment.md`；项目验证：`docs/verification.md`。
- 用户要求的最新版本部署及上述验收已完成，无剩余部署阻塞项。未新增下载、重试旧任务、删除媒体或进行容量测试；未自动提交、归档，任务保留review。
