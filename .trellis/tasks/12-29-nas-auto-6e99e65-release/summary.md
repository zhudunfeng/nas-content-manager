# NAS auto 6e99e65 发布验收

本机 OCI CLI 确认 ADUN003 实例和主 VNIC，既有 SSH 登录后通过 IMDS 再次核对。线上从 ecb9928 切换到 nas-content-manager:auto-6e99e657e5ba。冻结的 451 个文件逐项匹配 Git，原生 ARM64 镜像、Go vet/test 和前端构建通过。

[隔离验收](candidate-result.json)和[生产切换](rollout-result.json)确认 1 条历史 AVI 转 MP4 记录已修复，原条目与视频字节保留，生产成品经 FFprobe 确认可识别视频流。未使用用户账号在公网执行播放器测试。

数据库保持 schema 16、完整性通过、外键异常为零；10 个挂载、另外 15 个容器及 606 条采集执行记录保持。漫画目录、任务及新源的页数上限保持 40000。三个公网入口健康 200，分别校验 53 个前端资源：[公网验收](public-result.json)。

旧镜像与停服后一致性备份已保留。实例私有证据路径为 /opt/nas-content-manager/.runtime/deploy/nas-auto-6e99e65/，备份为该目录内的 backup-2/library.db。需要恢复服务时先核对生产 schema 与旧镜像兼容性；数据库恢复需另行核对切换后写入。
