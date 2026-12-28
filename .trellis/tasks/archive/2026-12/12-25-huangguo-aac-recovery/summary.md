# 黄果 AAC 故障恢复

- 生产任务 `e24ad4e6-fd05-408b-8fa8-a15e8e9381da` 已下载 48/48 分片。原始 MPEG-TS 和封装后 MP4 都因 AAC 重复声道元素拒绝发布；视频轨完整解码 7,069 帧。原始诊断见 [只读排查](../12-25-oci-uav-e24ad4e6-aac-diagnosis/summary.md)。
- 默认仍严格封装与校验。仅黄果有限 HLS 遇到白名单 AAC 错误时，在原任务当前时限内用现有 TS 尝试一次离线音轨重编码，直接复制视频。保留两个文件的暂存上界，限制软恢复的错误数和错误率，重跑严格全片和独立音轨时长校验。未知错误、超出阈值、取消、存储或时长异常不发布。源码：[后处理](../../../../../internal/collectionworker/uav.go)、[恢复规则](../../../../../internal/collectionworker/uav_aac.go)、[运维规范](../../../../spec/backend/uav-contract.md)。
- Windows 的 Go 检查、构建与包测试通过；Windows 核心 HTTP 集成在已有超限请求路径遇到连接重置。故障文件只读挂载至无外网 OCI 容器，实际 Go 修复路径通过故障恢复、正常视频不触发恢复、其他站点拒绝及缺尾拒绝，另有诊断白名单和限额断言。用同版 FFmpeg 的手工探针观察到 22 条已知 AAC 诊断，恢复录像仍为 7,069 帧、236.39 秒，输出的音视频及单独音轨均严格解码通过。临时 Go 验收文件已从源码树移出。
- OCI 发布候选基于原生产 worker 镜像工具层及其冻结源码，只更换本轮三个实现文件以生成新二进制。OCI 隔离集成通过 137 项实际应用、worker 与 FFmpeg 的断言（下载器和桥接替换成离线协议样例）。隔离样本恢复未触发生产任务，也不等同于原任务完成入库。生产回放证据在经 `ssh instabox` 使用的私有目录 `/opt/nas-content-manager/.runtime/deploy/nas-auto-e5ef5db/aac-audit/`，包含 `candidate-test.log`、`native/build-result.json` 和 `native/integration-result.json`。
- ADUN003 已运行 `nas-collection-worker:aac-1e8c4ce1957b`，四项原有能力、下载设置和三个 NAS 域名均已复核。其他 14 个容器未重启；487 条操作记录除启动过程会刷新的 `operation.updatedAt` 外完全一致。前次发布校验观察到该重写并自动切回；用隔离 worker 实测并核对 `saveLocked` 后，最终检查只去掉这个时间字段。来源：`native/rollout-result.json`。任务保留失败状态，可由用户发起原任务重试。
