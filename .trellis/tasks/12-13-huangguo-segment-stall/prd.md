# 修复 Huangguo 并发分片下载末尾卡住

## Goal

修复 UAV Huangguo 插件并发下载时最后几个 HLS 分片长期等待、无法产出完整视频的问题，保留分片完整性和离线解码门禁。

## Requirements

- 从实际代码、固定版本依赖和隔离故障夹具定位原因，先复现再修改。
- 并发、重试、断点恢复和取消必须有界；慢/失败分片不得造成永久等待或静默跳过。
- 成功必须包含全部分片并通过既有视频完整性校验；保留当前动态下载参数及非 Huangguo 来源行为。
- 使用中文方法/字段注释、关键业务日志和类型；临时生成单元测试在验证后清除。

## Acceptance Criteria

- [x] 本地夹具在修改前稳定暴露末尾分片故障。
- [x] 修改后并发末尾失败恢复、永久失败有界结束及取消场景通过。
- [x] 分片完整性、续传和现有受影响验证通过：真实四并发末尾恢复、完整字节与解码、18项边界和137项UAV core。
- [x] Go 检查及必要构建通过，记录实际执行证据和限制。

## Scope

当前请求授权代码修复及隔离验证。生产任务不自动重试，生产服务部署不作为本次代码修复的前提。

## Technical Notes

- 基线：auto / 09dfb95；起始工作区干净。
- 主要模块：internal/collectionworker/uav.go、uav_relay.go、tools.go；既有 verify_uav_resume.py / verify_uav_progress.py。
- 沿用项目环境包装器，所有缓存及临时材料位于 .runtime/。
- SSH 连接信息仅留在被忽略的本地记录；任务材料统一使用 ssh instabox。

## Research References

- research/yt-dlp-tail.md：固定版本下载器分片重试、开放式 Range 和有序合并机制。
- remote-observation.json：本次只读观察的生产状态；当时为单分片并发，13/73，观察期间仍有进度，不视作历史尾部故障复现。

## Technical Approach

- 用本地 TLS 上游、真实生产 Go 中继和固定版本 yt-dlp 在末尾分片传输一半后断流，验证下载器内部重试产生的开放式 Range。
- 严格区分普通分片的开放式续传与清单 BYTERANGE 闭区间；接受可信匹配的剩余字节206，或由下载器对忽略开放式 Range 的200安全重下。
- 保留单区间、长度预算、HTTPS、作用域和末字节完整性约束，不修改默认并发或跳过缺片。
- 回归覆盖成功完整输出、永久失败有界结束和取消；再执行既有应用/worker协议夹具及Go质量检查。
