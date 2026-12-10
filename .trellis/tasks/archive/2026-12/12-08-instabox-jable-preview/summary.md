# Instabox Jable 预览修复验收

- 实际交付：`internal/collectionworker/uav_bridge.py` 的 Jable 主、子清单改用固定上游媒体传输；`internal/collectionworker/uav_relay.go` 为 Jable 登记的资源选择固定兼容标识。401/403 保留中文拒绝说明，不包含上游地址或内容。
- 可复用决策：由固定站点身份选择媒体传输，不把来源会话或用户保存的 User-Agent 传给 CDN；有限清单、受控代理、重定向范围和资源预算继续生效。只根据站点约束拒绝黄果的 fMP4，不因使用专用传输而改变 Jable 格式校验。已补充 `.trellis/spec/backend/uav-contract.md`。
- 踩坑与约束：旧错误混合了 HTTP 状态和清单验证失败。对这批现场样例保留 URL 和 Referer，只变更客户端标识，HTTP 403 变为 200；样例不存在被截断的查询签名。详见 [根因证据](research/live-root-cause.md)。
- 本地验证：`scripts/verify_uav_bridge.py` 通过，包含两项 Jable CDN 回归、五站解析、会话隔离及真实原生 HLS 的普通和 AES-128 样例。远端 `go test` 和 `go vet` 对 worker 与采集契约包通过。Instabox 镜像构建与 Compose 校验通过。
- 线上验证：2026-12-08 切换 `nas-collection-worker:instabox-20261208-uav-jable-preview`。隔离 worker 和生产 worker 各对两条原失败请求返回 HTTP 200，标题和身份均存在，文件数组为空，未返回媒体地址、请求头或清单。公网 `/healthz` 返回正常；对比容器 ID 证明其他服务未重建。部署时无活动采集任务。
- 运维与边界：远端证据、配置备份和构建日志在 `/data/home/software/nas/.runtime/deploy/jable-preview/`，上一个 `instabox-20261208-uav-space-fix` 镜像保留供回退。本次只验证真实预览与离线下载回归，未提交真实下载任务。
