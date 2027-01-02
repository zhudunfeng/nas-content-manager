# NAS auto b019ce1 发布验收

本机 OCI CLI 核对 ADUN003 及主 VNIC，既有 SSH 登录后经实例元数据再次核对。生产主服务已从 6e99e65 升至 b019ce1。452 个源码文件逐项核对 Git，OCI ARM64 运行镜像、Go vet、Go test 与前端构建通过。

线上采集执行端仍为已验收的 UAV 3.8.8 修复版。比对其归档、镜像 ID 和 64 个构建依赖文件，只有两个文本文件的行尾格式不同；使用现有执行端可以避免冗余重启。相应版本证据见 [采集执行端归档](../archive/2026-12/12-31-uav-site-session-verification/summary.md)。

[隔离候选](candidate-result.json)通过；本机上传媒体回归通过 45 项，包括即时增量入库、AVI 转码和播放 Range 校验，结果保存在 .runtime/verify/uploads-20261231T134456908339Z-86b0b4/result.json。未在生产触发媒体扫描或外部下载，也未进行浏览器登录验收。

[生产切换](rollout-result.json)仅替换 NAS 主容器，数据库仍为 schema 16 且无外键异常，10 个挂载、其余 15 个容器和 651 条采集执行记录保留，漫画页数上限保持 40000。三个公网 HTTPS 入口健康均返回 200，各自核对首页及共 53 个发布资源，见[公网验收](public-result.json)。边缘首页仅规范化已知统计脚本和标签间空白。

保留旧镜像、旧 Compose 覆盖与一致性备份。实例私有证据在 /opt/nas-content-manager/.runtime/deploy/nas-auto-b019ce1/，备份为该目录的 backup-2/library.db。需恢复时先核对现有 schema，再使用旧镜像；单独恢复数据库前应核对切换后的新写入。
