# UAV 非黄果站点视频获取修复

## 2026-12-31 上游升级与回归

用户选择将固定上游升级到 3.8.8。以下 3.8.4 计划和发布记录保留为上一轮历史基线。本轮使用上游 `v3.8.8` 标签指向的精确提交和原始源码归档，沿用现有站点入口、会话及媒体约束。

- [x] 同步 Go/Python 探测、Linux 容器源码锁、Windows 私有运行时契约及自动安装资产，校验版本、提交和归档 SHA-256 一致。
- [x] 使用真实 3.8.8 解析器和受控传输回归五个搜索站点及 20 个仅链接适配器，覆盖上游变化影响的路径及黄果基线。
- [x] 运行应用、worker、浏览器、媒体和 Windows 运行时回归。按环境分别记录通过项与未验证项。
- [x] 通过 `ssh instabox` 在目标 OCI ARM64 原生构建并仅切换采集 worker，验证生产 3.8.8 能力、挂载、主 NAS 健康及回退镜像。
- [ ] 由用户完成线上浏览器搜索、预览及获取验收。
- [x] 完成 Trellis 质量检查、规格同步和复盘。历史生产发布证据不计入本轮验收。

本轮结果见 [3.8.8 验收](verification-3.8.8.md)。

## Goal

修复线上 UAV 视频获取插件中黄果以外站点统一显示“服务暂不可用”的问题，恢复所有受支持非黄果站点的可用路径，并保持黄果现有能力与回归基线。

## What I already know

- 用户确认范围是全部非黄果站点。
- 该范围包括四个可关键词搜索站点（Jable、MissAV、Hanime1、SupJav）和20个仅链接适配器。仅链接适配器不提供关键词搜索，按其既有契约验证 URL 预览与获取。
- 搜索、预览和获取是不同链路。现有统一错误文案不能单独确定故障层。
- UAV 上游版本固定为3.8.4。整体升级可能改变黄果和其它站点行为，当前离线对照不足以证明升级可解决全部站点问题。
- 本地固定桥接/HTTP fixture 通过不能证明真实线上站点可用。
- `ssh instabox` 与目标实例 SSH 已通过核验。当前生产 worker 的 UAV 固定能力检查通过，运行 UAV 3.8.4。
- 用户确认授权对固定配置站点进行低频只读搜索/预览和受控媒体获取验收。目标实例的 Jable、Huangguo 搜索返回 HTTP 200；MissAV、Hanime1、SupJav 返回统一 HTTP 502 解析错误。目标出口对后三站出现站点浏览器验证响应后，停止了这些站点的进一步请求。
- 线上响应正文和会话值不进入任务记录。站点挑战属于需要用户会话或站点许可的访问限制，不用挑战绕过、代理轮换或其它站点访问路径替代。

## Requirements

- 修复全部四个非黄果关键词搜索适配器及其后续预览、获取路径。
- 修复全部20个仅链接适配器的 URL 预览及获取路径，保留不支持关键词搜索的现有契约。
- 保留黄果搜索、预览、获取的现有行为，并将其列入回归基线。
- 区分本地受控 fixture、实际上游 parser、浏览器流程、线上站点与目标 NAS 部署证据，不以一种证据替代另一种。
- 保留严格 URL/host、网络访问、会话隔离、媒体校验和错误脱敏边界。

## Acceptance Criteria

- [x] 四个非黄果可搜索站点的搜索、预览和获取本地受控协议回归通过。
- [x] 全部20个仅链接站点的 URL 预览、任务获取与媒体验证本地受控协议回归通过，且关键词搜索继续按协议明确拒绝。
- [x] Huangguo 搜索、预览、获取本地受控协议回归通过。
- [x] 固定桥接、worker、application 与浏览器入口的本地回归通过，诊断信息可用于区分失败层且不泄露敏感值。
- [ ] 用户在升级后自行完成浏览器搜索、预览和获取回归；站点返回浏览器验证/拒绝时按站点许可与会话边界记录阻断，不绕过挑战。
- [x] 通过 Instabox 仅发布经验证的采集 worker 镜像；确认目标 ARM64 架构、worker 运行状态、UAV 3.8.4 能力、主服务身份与采集挂载保持不变。

## Local Validation Evidence

验证日期：2026-12-30。以下证据全部来自本机受控站点或传输协议夹具，不代表公网站点当前可用或线上 NAS 已恢复。

- `scripts/verify_uav.py --case access`：270项通过，真实 application、worker 和 FFmpeg，覆盖四个非黄果搜索站及20个 URL-only 站点的预览、持久任务、真实媒体校验和入库流程。站点响应由本地协议样例生成，真实站点搜索和获取均为0。证据：`.runtime/verify/uav-access-20261230T004909806257Z-e45bea/result.json`。
- `scripts/verify_uav.py --case core`：137项通过，包含黄果搜索分页、预览、任务获取、媒体验证、入库和播放。站点桥接与下载器使用本地协议样例。证据：`.runtime/verify/uav-20261230T005439016021Z-8d5a1b/result.json`。
- 固定 UAV parser、transport fixture 与原生 HLS 验证通过。覆盖五个搜索/解析适配器、20个 legacy adapter 和媒体边界。真实站点请求为0。证据：`.runtime/verify/uav-real-bridge-f1b44612cf2146f79c3b51f56fcae902/result.json`。
- 浏览器入口85项通过，覆盖五个可搜索站、20个仅链接站、黄果和实际受控任务入库播放。UI 搜索响应为受控样例。证据：`.runtime/verify/uav-20261230T005558839163Z-a2f0fb/browser-085618/result.json`。
- `go test ./...`、`go vet ./...`、`scripts/verify_uav.py` Python AST 检查、`npm --prefix web run build` 和 Trellis task validation 均通过。
- 本次只加入跨层回归覆盖，没有发现可由本地 fixture 复现的生产桥接缺陷，因此没有猜测性修改 parser 或上游锁定版本。
- 线上 worker 的 `--check-uav` 可用且固定版本为3.8.4；目标诊断将 Jable、Huangguo 搜索与三站访问挑战区分开。未保存响应正文、媒体地址、请求头或会话。尚未运行线上预览或媒体获取。

## Instabox Deployment Evidence

验证日期：2026-12-30。发布经 `ssh instabox` 跳板进入已核验的 OCI ARM64 实例完成。

- `nas-collection-worker:uav-20261230T1030Z` 的镜像摘要为 `sha256:e0ca527b10fcaec8573e602de93dee540695d62d209dc67d55f76c273571011c`。目标实例架构为 `aarch64`，镜像元数据为 `arm64`。
- 候选镜像在无网络、只读根文件系统的临时容器内通过 `--check-uav`。发布后运行容器再次通过该检查并报告固定 UAV 3.8.4 可用。
- 运行时 Compose 临时覆盖经过完整配置比较，唯一差异是 `nas-collection-worker` 的 image。只重建该服务，使用 `--no-deps --no-build --pull never`。
- worker 新容器处于运行状态，采集数据与 secrets 挂载源、目标及读写权限和发布前相同。原 worker 镜像仍保留在本机，可用于按同一 Compose 路径回退。
- `nas` 主服务容器 ID 与镜像摘要保持不变，发布后健康状态为 healthy。未执行数据库写入、媒体获取或站点浏览器请求。
- 发布证据文件为 [`verification.md`](verification.md)。目标站点发布后的搜索、预览和媒体获取尚未在线验收，等待用户自行进行浏览器验证。

## Definition of Done

- 修复代码通过适用的 Go、Python、前端和 UAV 回归验证。
- 黄果基线保持通过。
- 文档和验收证据保留线上与本地验证边界，不包含真实 SSH 连接值、会话、凭据或敏感日志。
- 完成 Trellis 检查与相关规格评估。

## Open Questions

- 被站点要求浏览器验证的站点，需通过产品现有的精确域名会话设置提供用户授权会话，或等待站点允许当前出口。挑战出现后停止对该站点的在线请求。

## Research References

- [`research/site-acquisition-paths.md`](research/site-acquisition-paths.md) — 全部站点的桥接路径、现有 fixture 覆盖和版本约束。
- [`research/non-huangguo-site-paths.md`](research/non-huangguo-site-paths.md) — 跨层故障边界、假设排序及可验证入口。

## Research Notes

本地受控回归不能证明站点当前可用。目标 worker 的固定依赖和 Jable/Huangguo 搜索正常，三站出现站点浏览器验证响应；共享应用与 worker 链路工作正常。worker 已发布并保持安全诊断，挑战站点按会话/站点许可边界验收，发布后的浏览器回归由用户执行。

### Feasible Approaches

**Approach A: 线上分层诊断后做最小定点修复（推荐）**

- 先在 `ssh instabox` 可用后检查不含站点内容或凭据的 worker capability、HTTP 状态/错误类别与请求阶段，再按共享传输、单站 parser、下载资源解析分别实施修复。
- 优点是能对应真实故障层，避免对无故障站点扩大改动；可以把全部非黄果站点和 Huangguo 的固定回归一次跑全。
- 约束是外部站点挑战不能通过请求重试、代理/IP 轮换或降低验证边界来解决。挑战站点需接受产品支持的用户会话，或保持待验收并注明原因。

**Approach B: 先升级固定 UAV 上游并同步修复锁定资产**

- 以3.8.8替代3.8.4，并更新审核源码 provenance、运行时清单和桥接约束后做完整回归。
- 优点是可以接收已知上游修复，例如 MissAV JavaScript-only 搜索改进。
- 风险是当前上游差异只能解释有限站点行为，没有证据覆盖全部非黄果适配器；同时上游黄果代码有变化，扩大回归和回滚范围。

### Expansion Sweep

- 后续扩展：保留固定版本/来源审计，站点专属补丁必须由可重复解析器 fixture 覆盖。
- 相邻流程：按支持能力区分可搜索站和 URL-only 站，搜索之外还要检查预览和实际获取重新解析资源的链路。
- 故障边界：站点拒绝、解析失败、worker 不可用和下载媒体失败分别记录固定安全错误类别；未知响应不当作空结果或成功。

## Decision (ADR-lite)

**Context**：生产 worker 的版本和能力正常，Jable/Huangguo 搜索可用；MissAV、Hanime1、SupJav 搜索遇到站点浏览器验证响应，通用安全错误隐藏了挑战类别。

**Decision**：用户选择 Approach A。对站点挑战增加固定脱敏诊断，按实际可达性完成本地和目标验收；保持 UAV 3.8.4、精确会话作用域、受控网络和媒体完整性边界。

**Consequences**：如果选择 Approach A，修复按线上故障分类收敛。如果选择 Approach B，需要扩大锁定资产变更范围并验证 Huangguo 与全部24个非黄果站点。

## Technical Approach

1. 按 [`docs/oci-nas-release-via-instabox.md`](../../../../../docs/oci-nas-release-via-instabox.md) 通过 Instabox 上的 OCI CLI 核对目标实例与主 VNIC，再经 `ssh instabox` 跳转。先检查 worker 全局 UAV capability、请求失败阶段及 HTTP/连接错误类别，不导出原始响应正文、Cookie、任务或会话数据。
2. 按证据定位共享 transport/出口、站点 parser、预览解析或下载媒体链路。只修改被复现链路及其必要校验，不放宽固定 URL、代理、host、会话和媒体完整性边界。
3. 通过现有受控 bridge fixture 扩展回归，覆盖四个可搜索站的搜索/预览/任务获取，20个 URL-only 适配器的预览/任务获取，以及 Huangguo 全路径基线；同时验证应用、worker 和浏览器入口。
4. 运行项目 Go、Python、前端/UAV 验证，并通过 Instabox 发布 worker，分别记录 fixture 与目标容器证据。发布后的站点浏览器回归由用户执行，站点挑战继续按会话与许可边界处理。

代码遵循本项目中文方法/字段注释、关键逻辑中文行注释和中文业务日志要求，公开/内部方法显式标注入参出参类型，配置参数均有中文说明。

## Out of Scope

- 为20个 URL-only 适配器新增关键词搜索能力。
- 在没有对应线上根因证据时整体升级 UAV 上游或修改与此故障无关的媒体、任务和站点契约。
- 引入任意站点 URL、通用代理、任意请求头、任意脚本或不受控的网络回退。

## Technical Notes

- 站点路径、固定版本及既有验证范围见 [`research/site-acquisition-paths.md`](research/site-acquisition-paths.md)。
- 相关代码入口包括 `internal/collectionworker/uav_bridge.py`、`internal/collectionworker/uav.go`、`internal/collectionworker/uav_diagnostics.go`、`internal/collectionworker/tools.go`、`internal/app/collection_uav.go`、`internal/app/collection_worker.go`、`scripts/verify_uav_bridge.py` 和 `scripts/verify_uav.py`。
- Instabox OCI CLI 与 SSH 发布步骤见 [`docs/oci-nas-release-via-instabox.md`](../../../../../docs/oci-nas-release-via-instabox.md)。
- 规格包括 `.trellis/spec/backend/uav-contract.md`、`.trellis/spec/backend/uav-access-contract.md` 和 `.trellis/spec/backend/plugin-private-network-contract.md`。
- 线上连接只使用别名 `ssh instabox`，真实值仅在本地忽略记录中。
