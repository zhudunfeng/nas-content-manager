# Research: UAV 非黄果站点获取链路

- Query: 梳理全部非黄果 UAV 站点的搜索、预览与获取路径，定位可从仓库确认的共用故障边界、版本约束和回归入口。
- Scope: mixed（内部代码、项目规范与官方上游发行说明）
- Date: 2026-12-30

## Findings

### 站点范围与代码归属

- 仓库契约和 UI 目录登记了 25 个固定站点。可搜索站点是 `jable`、`missav`、`hanime1`、`huangguo`、`supjav`。其余 20 个只接受规范单视频 URL，分别是 `jableorg`、`thisav`、`pigav`、`porn5f`、`tube85`、`porn91`、`pornbest`、`javdblive`、`hanimexyz`、`porntw`、`pornjp`、`pornhk`、`pornhoho`、`pornnvr`、`video01`、`pornlulu`、`mien321`、`aapp11`、`seselah`、`xjishi`。固定清单和 `searchable` 标记见 `web/src/features/collection/uav/uav.ts:12-39`；后端搜索白名单见 `internal/collectioncontract/uav_options.go:57-60`。
- 20 个兼容站点使用固定精确域名、路径规则和上游 legacy parser 类，不提供关键词搜索。视频身份是规范 URL 的 SHA-256 摘要。入口规则见 `internal/collectioncontract/uav_options.go:40-54,210-265`，类映射见 `internal/collectionworker/uav_bridge.py:32-44,1014-1028`。目录登记不代表公网当前可达。
- 四个非黄果可搜索站点都经过固定 UAV 3.8.4 parser。Jable/MissAV/Hanime1/SupJav 的详情预览和获取也走同一组 parser 类。解析失败会使预览失败，获取阶段会重新解析资源。主调用见 `internal/collectionworker/uav_bridge.py:785-842,995-1074` 和 `internal/collectionworker/uav.go:347-386,423-431,435-450`。

### 跨层请求路径与不可用诊断

- 搜索从 `web/src/features/collection/uav/useUAVSearch.ts:51-79` 发起，进入 `POST /api/collection/sources/{id}/uav/search`。应用先调用 `collectionWorkerReady`，其中包括读取 `/v1/capabilities` 和执行端读写目录挑战，然后才检查 UAV 能力、来源状态并转发 `/v1/uav/search`。应用入口见 `internal/app/collection_uav.go:10-68`，就绪检查见 `internal/app/collection_worker.go:156-208`。
- worker 的 UAV 能力是全局运行时能力，依赖启用状态、受信 Python、锁定包探测、固定 yt-dlp 版本与 FFmpeg。它不按站点单独报告可用性。初始化和能力判定见 `internal/collectionworker/uav.go:74-150`。因此任一全局能力或 worker 映射探针失败，都可在站点 parser 运行前让所有站点请求不可用。
- 应用预览也先执行 worker 就绪和能力检查，再调用 worker 预览，见 `internal/app/collection_preview.go:234-252`。非黄果站点的 parser 错误经 `safe_bridge_error` 映射为受控中文诊断；常见类别有站点 HTTP 错误、连接失败、超时、响应 JSON 异常及页面结构异常，见 `internal/collectionworker/uav_bridge.py:1081-1109`。搜索在解析器运行失败时返回 502，见 `internal/collectionworker/uav.go:270-323`。应用只转发经中文、长度及敏感内容校验的诊断，见 `internal/app/collection_worker.go:94-153`。
- 因此单独看到“服务暂不可用”不足以区分 worker/能力检查失败、网关或 JSON 响应异常、站点网络拒绝、站点页面结构变化、链接解析失败。需要关联实际 HTTP 状态、应用 `traceId`、worker capability/reason 与固定中文 parser 诊断。不要把多站共用症状直接推成某个站点 parser 根因。

### 故障假设排序与验证入口

以下排序仅基于“非黄果站点均失败，黄果可用”这一描述和本地静态代码，尚无线上状态或请求证据。

1. **非黄果共享代理/请求传输与站点访问策略**。这是最贴近跨站共同故障的假设。所有站点请求通过 `install_transport` 强制 worker 代理，并按每站精确 host、镜像和浏览器会话配置请求；Huangguo 有独立 transport/parser 包装与专属公开播放流程。先核对 worker 对各站实际返回的 HTTP/连接/重定向类别，以及代理 DNS/出口对这些精确主机的策略。入口见 `internal/collectionworker/uav_bridge.py:434-634,785-842`；Huangguo 专属传输见 `internal/collectionworker/uav_bridge.py:260-430`。
2. **固定 parser 与当前站点页面/API 漂移**。该方向可解释部分站点，尤其 MissAV：官方 3.8.8 明确补了 JavaScript-only listings 搜索处理，而线上锁定 3.8.4。但这条证据只覆盖 MissAV 搜索，不能解释全部 24 个非黄果适配器同一时间不可用。验证入口是把每个搜索站/URL-only 站的脱敏失败类别与 3.8.4 parser 的 fixture 断言对照，再针对可复现的单站 markup/API 变化编写实际 parser 回归。代码入口见 `internal/collectionworker/uav_bridge.py:785-842,1006-1074`，本地 parser harness 为 `scripts/verify_uav_bridge.py`。
3. **站点主机、镜像、挑战或保存会话状态变化**。适配器允许域名与会话 host 是固定列表，保存会话仅支持精确来源域的 clearance 与匹配 UA。单个站点域名变化会导致站点失败；多站同时挑战或源站策略变化也可能由受控错误映射呈现为相近提示。验证入口是按站点记录精确 host 与 HTTP/挑战类别，核对其是否属于当前允许列表，见 `internal/collectionworker/uav_bridge.py:32-44,91-126,469-534` 和 `.trellis/spec/backend/uav-access-contract.md`。
4. **worker 全局 UAV 能力或 app-worker 通信故障**。该路径在站点解析前会统一影响所有站点。若黄果是在相同线上 worker、相同时间窗、相同搜索/预览路径成功，这个假设相对前三项较弱，但仍应读取 capabilities 与目录挑战结果作为首个低成本分流检查。入口见 `internal/app/collection_worker.go:156-208`、`internal/app/collection_uav.go:21-58`、`internal/collectionworker/uav.go:131-150`。
5. **前端/边界错误展示掩盖具体失败**。前端优先显示 `ApiError.message`，无可解析 JSON 时使用固定通用 fallback；实际状态和 trace 对区分网关、worker 与 parser 路径有帮助。验证入口见 `web/src/features/collection/uav/useUAVSearch.ts:32-35,70-76` 和 `web/src/utils/api.ts:64`。

建议先用无敏感信息的失败类别、HTTP 状态及 trace 归属分流，再针对固定 parser 或 transport 的可复现失败做修复。线上原始日志、URL、Cookie、响应正文和连接参数均不应写入研究材料。

### 运行时锁定与上游信息

- 当前执行端与桥接锁定 UAV-Downloader `3.8.4`、提交 `d40f09457fbd38dd7dc94580637242afafaf3939`、源码归档 SHA-256 `88934f8920f836b064212a6d997a0eedb9a8149e38d112569d8c766dae208b41`。独立固定位置包括 `internal/collectionworker/uav.go:26-30`、`internal/collectionworker/uav_bridge.py:17-19`、`internal/uavruntime/contract.json` 和构建/引导资产。仓库内的审核源码快照位于 `.trellis/tasks/archive/2026-12/12-01-uav-full-integration/research/upstream-source/`。
- 官方 `v3.8.8` 发行说明列出 MissAV JavaScript-only listing 的搜索修复。它说明固定 3.8.4 与站点变化可能造成 MissAV 单站问题，但这条说明不能解释或证明其余三个搜索站和 20 个 URL-only 适配器故障。发行说明见 [UAV-Downloader v3.8.8](../../../../../local/markdown-network-endpoints.md#net_url_0012)。
- 更换上游 parser 版本涉及源码 provenance、运行时清单/资产、worker 与桥接版本约束和解析器回归。现有契约要求使用审核固定源码，不允许请求或 worker 启动时下载 mutable 上游代码，见 `.trellis/spec/backend/uav-contract.md:5-11` 和 `.trellis/spec/backend/uav-windows-contract.md`。版本升级不能作为未经验证的单一部署修补。

### 回归入口和证据边界

- `scripts/verify_uav_bridge.py` 运行固定真实 parser，但替换站点传输为本地协议 fixture，并覆盖站点注册、解析器、受控代理、响应校验和媒体/HLS 边界。脚本末尾明确结果范围是“真实固定包解析 + 替代站点传输 + 真实本机原生 HLS”，不证明公网或 Docker 运行，见 `scripts/verify_uav_bridge.py:1025-1031`。
- 归档的 2026-12-01 worker 证据记录了 20 个 legacy parser、输入边界和固定 parser 回归通过，同时明确测试站点传输为替代 fixture，真实公网请求为 0。见 `.trellis/tasks/archive/2026-12/12-01-uav-full-integration/research/worker-validation.md:48-58`。这只证明当时的本地 parser/边界回归，不证明 2026-12-30 的站点状态或线上 NAS。
- 适用规范包括 `.trellis/spec/backend/uav-contract.md`、`.trellis/spec/backend/uav-access-contract.md`、`.trellis/spec/backend/plugin-private-network-contract.md`、`.trellis/spec/backend/logging-guidelines.md` 和 `.trellis/spec/guides/private-connection-records-guide.md`。线上验收应只通过 `ssh instabox` 引用跳板，并遵守私有连接记录规范。

## Caveats / Not Found

- 本次研究未连接线上环境，也未采集线上响应状态、trace 或执行端能力结果。当前根因尚未证明，线上回归仍需在获得有效 `ssh instabox` 访问后完成。
- 没有验证任何站点在当前时点是否可从目标 NAS 网络访问，也没有使用真实会话或站点凭据。已有 fixture 和历史测试不能替代此证据。
- 官方发行说明只支持对 3.8.8 MissAV 搜索变化作有限判断；未发现可据此认定全部非黄果站点均由同一 parser 变更导致故障的证据。

> `NET_` 网络端点与来源见[本地记录](../../../../../local/markdown-network-endpoints.md)。
