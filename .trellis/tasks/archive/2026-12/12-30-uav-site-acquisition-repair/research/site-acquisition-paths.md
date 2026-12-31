# Research: UAV 非黄果站点获取路径与现有覆盖

- Query: 盘点 Huangguo 以外24个固定站点的搜索、预览、解析、获取和错误传播路径，确认现有验证边界与适合修复的位置。
- Scope: internal / mixed
- Date: 2026-12-30

## Findings

### 站点范围和运行路径

- UAV 固定源目前锁定 UAV-Downloader 3.8.4，提交 `d40f09457fbd38dd7dc94580637242afafaf3939`，源包 SHA-256 为 `88934f8920f836b064212a6d997a0eedb9a8149e38d112569d8c766dae208b41`。已搜索站点为 `jable`、`missav`、`hanime1`、`huangguo`、`supjav`，另有20个仅链接适配器。见 `.trellis/spec/backend/uav-contract.md:9`。
- 非黄果范围由4个可关键词搜索站点和20个仅 URL 站点组成。搜索入口只接受五个可搜索站点，兼容站点的搜索按协议返回400。见 `internal/collectioncontract/uav_options.go:57-60`、`internal/collectioncontract/uav.go:99-123`、`scripts/verify_uav.py:664-674`。
- 搜索在浏览器应用 API、worker API、固定 Python 桥接三层传递。应用向 `/v1/uav/search` 转发；worker先检查全局 UAV 能力、并发与运行预算，再执行桥接并校验输出。见 `internal/app/collection_uav.go:9-77`、`internal/collectionworker/uav.go:270-322`。
- Python 桥接固定导入五个可搜索上游模块并安装共用受控 transport。四个非黄果搜索适配器复用上游 browser 抓取，再依据对应页面结构、候选结果和真实下一页链接形成结果。此路径共享 `install_transport`、运行时依赖和响应校验，因此若四站搜索同时失败，应先用线上阶段诊断区分共用 transport/进程环境与单站页面解析。见 `internal/collectionworker/uav_bridge.py:1127-1143`、`internal/collectionworker/uav_bridge.py:785-842`。
- 所有25站预览最终进入固定上游解析器；20个兼容站从固定 `sites_91porn` 或 `sites_javdb` 类映射到 `LEGACY_CLASSES`，并通过精确入口域名和规范 URL 校验。见 `internal/collectionworker/uav_bridge.py:32-44`、`internal/collectionworker/uav_bridge.py:1006-1078`。
- 桥接错误经 `safe_bridge_error`、Go `decodeUAVBridgeOutput` 和 `safeExecutionError` 进入 worker/API。非黄果桥接错误由通用安全错误分类收敛，应用还会在错误无效时采用固定 fallback。精确 UI 文案需要关联具体路由、worker 状态码及错误类别，不能只凭“服务暂不可用”判断站点解析器根因。见 `internal/collectionworker/uav_bridge.py:1081-1109`、`internal/collectionworker/uav_diagnostics.go:109-139`、`internal/collectionworker/tools.go:751-772`、`internal/app/collection_worker.go:85-101`。

### 现有验证覆盖

- `scripts/verify_uav_bridge.py:471-489` 使用固定 upstream parsers、替换 HTTP transport 的受控响应，对5个可搜索站逐一执行搜索和解析。它验证适配器代码路径，但响应由本地夹具构造，不证明线上可访问。
- `scripts/verify_uav_bridge.py:830-846` 对全部20个 URL-only adapter 执行实际上游 parser，覆盖规范链接、结果标题与 HLS 清单，并拒绝非 HTTPS、外域、fragment 和额外 query。网络仍由本地 transport fixture 替代。
- `scripts/verify_uav.py:664-674` 对全部20个兼容站执行应用预览，确认公开响应不泄露 media URL，并断言关键词搜索被拒绝；完整可持久任务/下载/入库仅对 `jableorg` 多走了一条路径，见 `scripts/verify_uav.py:667-671`。这不足以作为20站线上下载可用的证据。
- 现有五站搜索夹具覆盖响应解析和错误边界，Huangguo 有专门分页/错误集成夹具。所有协议夹具、真实上游解析器夹具、浏览器测试、线上站点结果与目标 NAS 运行证据应分开记录。相关验证要求见 `.trellis/spec/backend/uav-access-contract.md:115-118`。

### 上游版本差异的决策背景

- 当前契约明确要求运行时版本、提交、依赖来源和哈希固定为3.8.4。运行时探测在桥接入口执行版本及 direct-source provenance 校验。见 `.trellis/spec/backend/uav-contract.md:9`、`internal/collectionworker/uav_bridge.py:1120-1125`。
- 已有上游3.8.8源码树位于 `.runtime/uav-upstream-388-20261230`。前序差异调查记录3.8.4到3.8.8的站点源码变化涉及 `base.py`、`huangguo.py`、`missav.py`、`supjav.py`，而 `jabletv.py` 与 `hanime1.py` 未变。MissAV 的静态卡片解析和空结果判断有所增强，但纯 JavaScript 搜索页仍不保证可解析。SupJav 的 HLS 播放列表授权参数处理有所增强。该范围不能单独解释“四个搜索站和20个 URL adapter 全部故障”，且上游黄果实现也发生变化，直接整体升级会扩大黄果回归面。
- 3.8.8 仅作为离线对照材料。当前实现策略和验收需以锁定3.8.4为基线；如方案确需升级，必须更新完整固定来源 provenance，并对黄果基线及全部24个非黄果站点重新验证。相关约束见 `.trellis/spec/backend/uav-contract.md:9,116-118`。

### 线上证据边界

- 本任务需要的线上访问入口是 `ssh instabox`。前序连接尝试在 SSH 公钥认证阶段失败，未取得线上 worker/API/容器诊断。不得改用其它用户名、密钥或凭据来源；生产错误日志、配置、任务数据和会话信息也不在本研究中读取。
- 因此目前没有证据判断线上故障是 worker 请求未到达、站点 HTTP/Cloudflare 拒绝、镜像/解析器变化、预览解析失败、下载器传输失败，或 UI fallback。线上验收必须保留为待完成，直到授权连接可用并且取得不含敏感内容的最小状态/错误类别证据。

### 文件与代码模式

- `.trellis/spec/backend/uav-contract.md` — 固定上游版本、搜索协议、桥接错误边界及验证区分。
- `.trellis/spec/backend/uav-access-contract.md` — 20个 URL-only adapter、transport/session/mirror 约束及现有验证器职责。
- `internal/collectioncontract/uav_options.go` — 站点精确 host 集、可搜索站清单、URL adapter 约束。
- `internal/collectioncontract/uav.go` — 搜索入参和桥接响应独立验证。
- `internal/app/collection_uav.go` — 应用搜索端点和到 worker 的转发。
- `internal/app/collection_worker.go` — worker 错误诊断过滤与 API fallback。
- `internal/collectionworker/uav.go` — 启动 capability、固定 bridge 进程、worker 搜索生命周期。
- `internal/collectionworker/uav_bridge.py` — 固定模块导入、共享 transport、四站搜索、全部 URL-only adapter 路由、解析与安全诊断。
- `internal/collectionworker/uav_diagnostics.go` — bridge JSON 和黄果诊断校验。
- `internal/collectionworker/tools.go` — worker 通用安全错误映射。
- `scripts/verify_uav_bridge.py` — 上游解析器与本地 transport fixture 验证，覆盖5个搜索站及20个 URL-only adapter。
- `scripts/verify_uav.py` — 应用/worker/媒体生命周期 fixture，兼容站预览全覆盖及单站耐久获取验证。
- `.runtime/uav-upstream-388-20261230/src/uav_downloader/sites/` — 离线3.8.8适配器源码对照。

### 相关规格

- `.trellis/spec/backend/uav-contract.md`
- `.trellis/spec/backend/uav-access-contract.md`
- `.trellis/spec/backend/collection-contract.md`
- `.trellis/spec/backend/plugin-private-network-contract.md`

## Caveats / Not Found

- 未获得线上错误链和站点响应。统一 UI 文案本身不足以区分 API 502/422、worker 503、桥接进程失败、预览解析失败或获取任务失败。
- 受控 HTTP fixture 能证明固定上游解析器在给定页面结构下的代码路径，不代表当前各站页面结构、站点状态、DNS、TLS、出口策略或 Cloudflare challenge 与夹具一致。
- 20个兼容站当前按 URL-only 设计，没有关键词搜索功能。修复范围应验收其 URL 预览与实际获取链，不应要求添加站内搜索。
- 真实线上验收当前因 `ssh instabox` 公钥认证失败而未执行。不得据此声称线上站点恢复。
