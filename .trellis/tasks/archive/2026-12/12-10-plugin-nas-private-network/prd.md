# UAV 与 JMComic 的 NAS 私网授权

## Goal

允许管理员为 UAV、JMComic 收集来源显式启用 NAS 私网访问，使搜索、预览、下载和 UAV 媒体中继使用一致策略。

## Requirements

- 复用来源 `allowPrivate`，新旧来源默认关闭；表单可保存、编辑、关闭。
- 授权只属于对应来源。后台注入搜索参数，预览与任务冻结授权，使用 `omitempty` 保留旧请求哈希。
- 受控代理允许授权请求连接 RFC1918、IPv6 ULA 和环回的 HTTP(S) 服务及合法端口；公网仍仅使用 NET_PORT_0006/NET_PORT_0010。
- 每次连接检查全部 DNS 答案并固定 IP；保留链路本地、云元数据、保留地址、非 HTTP(S)、凭据转发与跨域会话限制。
- 普通 web 来源保持只允许公网。失败诊断须具体、中文、脱敏。
- 不自动重试生产旧任务、不提交 Git、不改变部署中的账号、媒体或连接配置。

## Acceptance Criteria

- [x] 两个插件来源可保存与重新读取独立授权，切换类型清理旧授权。
- [x] 搜索、预览、下载及中继授权完整传递；旧 JSON/哈希和已接受任务兼容。
- [x] 真实 HTTP/CONNECT 代理验证默认拒绝、授权成功、端口及 DNS/地址限制，并验证普通网页隔离。
- [x] Go vet/test/build、Vue typecheck/build 和必要插件回归通过；生成的临时单元测试删除。
- [x] 文档、spec、验证证据及总结完整，无真实 SSH 连接值泄露。

## Technical Approach

复用现有来源授权与受控代理，增加独立认证的授权代理和内部上下文选路，禁止共享可变策略。预览/任务及私有搜索 DTO 使用可选授权字段。无需数据库迁移或运行时依赖更新。

## Research / References

- `internal/collectionworker/proxy.go`：现有代理统一拒绝私网且限定 80/443。
- `internal/app/collection_api.go` 与 `web/src/components/CollectionSourceDialog.vue`：固定插件当前拒绝/清除私网标志。
- `internal/collectionworker/tools.go`：工具环境清空代理排除规则，需保持该边界。
- `.trellis/spec/backend/{collection-contract,jmcomic-contract,uav-contract,uav-access-contract}.md`。

## Decision

使用每个来源的显式授权，覆盖相关阶段并冻结任务意图。保持未来按来源细分地址授权的扩展空间；当前不增加任意代理、任意站点、脚本或 Cookie 接口。用户已明确要求允许插件访问 NAS 私网，本次无需重复申请授权。

## Out of Scope

任意内网扫描、非 HTTP 协议、插件依赖升级、生产任务自动重试。部署需按实际修改范围完成验证后处理，不复用上一任务的验收结果。

> `NET_` 网络端点与来源见[本地记录](../../../../local/markdown-network-endpoints.md)。
