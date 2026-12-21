# 部署 Huangguo 分片恢复修复到 OCI Docker

## Goal

将用户已授权的当前工作区分片续传修复部署到既有OCI计算实例Docker，验证真实运行版本、服务健康和持久状态。

## Requirements

- 冻结 auto 当前代码及未提交修复，记录提交基线和源码摘要，不执行Git提交。
- 用OCI API核对既有实例和SSH目标；先只读盘点，按真实源码差异更新自有服务。
- 复用原Compose配置、端口、数据卷和插件设置；保留旧镜像与独立备份、失败恢复路径。
- 构建和镜像核验完成后再切换，验证认证能力、HTTPS入口与其他容器身份。
- 真实连接值只读忽略的本地记录，所有材料用ssh instabox。

## Acceptance Criteria

- [x] OCI目标身份、当前状态与SSH部署根一致。
- [x] 源码冻结与镜像ARM64、修复文件和标签可核验。
- [x] 发布前备份及失败恢复材料齐备。
- [x] 新容器实际镜像、就绪和公开入口验证通过。
- [x] 其他服务、持久配置和用户数据保持，记录实际验收及限制。

## Scope

用户明确授权上线现有修复；不创建管理员、不修改下载策略、不发起或手工重试生产媒体下载，不变更云资源或网络规则。

## Technical Notes

- HEAD 09dfb95 相对上次部署 a546716 仅增加部署记录，产品源码差异为当前未提交的 internal/collectionworker/uav_relay.go；最终以远端源码摘要和容器状态为准。
- 本地修复证据：../12-13-huangguo-segment-stall/{summary.md,verification.json,review.md}。
- 既有SSH包装器 .runtime/deploy/oracle-admin-20261212/remote.py，独立运维文件放 .runtime/deploy/oci-huangguo-20261213/。
- 禁止 down -v、prune 或清理持久下载/媒体、证书及其他产品卷。
