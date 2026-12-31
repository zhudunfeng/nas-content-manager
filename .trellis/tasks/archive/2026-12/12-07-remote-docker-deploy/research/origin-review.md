# 来源校验修复独立审查（2026-12-07）

## Findings (fixed)

- `scripts/verify_origin.py`：原脚本将任意 400/409 视作同源空请求进入业务参数校验，但实际 `setup` 在检查账号数量前先验证用户名，空 JSON 应始终返回 400 与明确用户名错误。已收紧为准确状态和错误文本；拒绝场景也核对准确 403 来源错误。
- 同脚本补充错误端口、带用户信息的来源、显式空 Origin，共 15 场景、32 断言。所有请求仍仅发送 `{}`，不提交凭据；逐请求确认不设置会话，并确认前后首次设置状态一致。

## Findings (not fixed)

无未修复问题。Go 来源实现无需修改。生产平台如剥离空 Origin，需要将该平台行为与 Go 中间件边界区分记录，不能伪造生产通过结果。

## Verification

- 完整审查 `request_origin.go`、`config.go`、`server.go`，覆盖显式配置完整比较、默认 Host、无 Origin CLI 兼容、非法/重复/空 Origin、Fetch Metadata 优先拒绝、Forwarded 永不建立信任、安全日志不保留来源/凭据。
- 配置连线核对：`.env.example` 提供 `PUBLIC_ORIGIN`，基础 Compose 传入 `NAS_PUBLIC_ORIGIN`，Instabox 模板给出实际公网 HTTPS 地址，Cookie 设置独立。运行时和 API 规范已由根任务同步。
- 独立临时 Go 语法边界测试 3 例通过：无 IPv6 括号和多端口错误被拒绝；包编译通过。新增 `request_origin_review_temp_test.go` 已删除。
- 修改 Go 文件 `gofmt -l` 无输出；`git diff --check` 通过。根任务已单独完成全包 vet/test/build，未无意义重复。
- Python AST 解析通过。
- 本机真实独有应用实例 + 新验证器 **15 场景/32 断言通过**；明确公网来源为 `NET_URL_0421`，监听实际为随机回环端口，模拟代理 Host 改写。证据：`.runtime/verify/origin-review-0cef37081876/origin-evidence.json`，应用日志同目录。创建的自有应用在 finally 中关闭；未创建管理员或会话。
- 生产 Docker 重建及实际公网/浏览器验证由根任务继续，本文不据本机检查声明生产已通过。

源码可稳定打包部署；后续未再改动 Go。

> `NET_` 网络端点与来源见[本地记录](../../../../../local/markdown-network-endpoints.md)。
