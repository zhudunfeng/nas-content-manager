# Research — UAV 3.8.8 站点会话与 Huangguo 回归边界

- Query — 核对上游正常浏览器会话导入、桥接传输、采集请求和生产验收的契约，确认可复现差异。
- Scope — internal，固定上游源码、当前仓库代码、锁定 Python 请求库和本地合成 HTTP 回显。
- Date — 2026-12-31。

## Findings

### 正常浏览器会话与本地入口

- 上游 `v3.8.8` 要求用户在浏览器完成站点验证后按域名导入 `cf_clearance` 和匹配 User-Agent，并说明浏览器和执行端出口的关联。见 `.runtime/uav-upstream-388-20261230/src/uav_downloader/i18n/locales.py:837-850`。域名查找与持久化入口见同目录上一级的 `core/config.py:788-837`。项目使用私有、按来源修订绑定的会话文件，桥接只写当前进程配置。
- 上游 `sites/base.py:177-267` 在匹配的镜像试用会话时，通过请求库的 `cookies` 参数传递会话。栖库面向来源的契约支持显式匿名、自动和必须使用已保存会话，请求级过滤见 `internal/app/collection_uav_auth.go:86-107` 和 `internal/collectionworker/uav_bridge.py:91-125,467-517`。前端搜索弹窗初始选匿名，所选来源或镜像已有会话时仍需主动选择自动或已保存会话，入口藏在折叠选项。见 `web/src/components/collection/uav/CollectionUAVDialog.vue:41,71-79,347-351`。
- 对已保存会话而仍走匿名的情形，可以在非黄果站点明确提示并提供现有访问选择。是否改变默认值属于交互决策，现有接口默认匿名契约由独立验证覆盖。Huangguo 优先保持默认匿名和原有操作选择。

### 已复现的 Cookie 构造差异

- 桥接 `internal/collectionworker/uav_bridge.py:476-502` 移除上游显式 Cookie 并重新选择精确域名会话，但把会话写入原始 `Cookie` 头。Requests 的 `PreparedRequest.prepare_cookies` 在显式 Cookie 头存在时不重新构造该头，来源刚建立的同站 Cookie 无法随请求发送。锁定 Requests 源码见 `.runtime/tools/uav-private-388/runtimes/uav/Lib/site-packages/requests/models.py:697-718`。锁定 curl-cffi 独立加载显式头和 Cookie 容器，见同运行时的 `curl_cffi/requests/utils.py:724-791`。
- 使用固定运行时的两个请求库访问合成的环回 HTTP 回显，只记录请求头个数和无敏感性的键名，未读写站点数据。设置一个与目标域匹配的合成引导 Cookie 后，手工设置显式头使 Requests 发一个头且缺失引导 Cookie，使 curl-cffi 发两个头。改用请求级 `cookies` 后，两者均发一个头，其中同时有授权会话与引导 Cookie。
- Hanime1 上游搜索与详情均在相同会话上先访问首页，再读取搜索或详情页。首页会建立常规会话和 XSRF Cookie。见 `.runtime/uav-upstream-388-20261230/src/uav_downloader/sites/hanime1.py:138-156,409-439,467-481,568-587`。因此需要用真实请求构造验证其正常会话，现有替代请求参数断言无法验证线上发送的 Cookie 组合。
- 修正时继续在每一次实际 HTTPS 请求按精确主机重新生成请求级会话。每跳去除调用方显式会话和持久 `cf_clearance`，保留同源、适用路径的站点自产 Cookie，以及既有外域 Cookie 隔离与响应污染清除。Huangguo 匿名播放接口不附带任何站点会话，仍执行独立的 Cookie 清理、目标核验和禁止重定向。见 `internal/collectionworker/uav_bridge.py:369-428,534-631`。

### 诊断缺口

- 上游 `sites/base.py:167-175,232-267` 区分明确浏览器挑战、普通 HTTP 错误、重定向违规和传输异常。首要挑战依据为挑战响应头或固定响应体标记。状态码本身不足以说明挑战。
- 非黄果视频构造时，上游 crawler 已将异常捕获到 `_last_error`，见 `.runtime/uav-upstream-388-20261230/src/uav_downloader/sites/base.py:750-790`。桥接 `internal/collectionworker/uav_bridge.py:1045-1055` 对非黄果通常把该异常覆盖成通用不可用或解析失败。因此 `safe_bridge_error` 的类型化挑战映射没有覆盖这条预览路径。搜索遇到上游聚合的普通 `RuntimeError` 时也可能丢失 HTTP/网络类型，见同文件 `:1082-1113`。
- 黄果播放 API 的传输明确跳过会话注入，但 `check_access` 仅检查模式和域名。当元数据请求同域配置过会话而匿名播放 API 返回 401/403 时，可能误报已保存会话失效。匹配所选会话与本次请求实际使用会话是两个独立条件。见 `internal/collectionworker/uav_bridge.py:495-525`。
- 诊断宜在受控传输边界或固定类型上保留可证实的挑战、拒绝、网络、解析阶段，限定固定消息、状态码、来源和阶段。上游 `MirrorsBlockedError` 可能把 URL 当作原文，不能直接向 Go 或浏览器返回。

### Huangguo 的验收边界

- 保留搜索列表加单集展开及固定连续页验证，保留预览阶段的片段身份核验及独立匿名播放元数据调用。对应 `internal/collectionworker/uav_bridge.py:714-795,996-1004,1043-1078`。
- 媒体注册和下载保留已有公开寻址、安全中继、有限完整 MPEG-TS、独立 MP4 校验以及发布后扫描。对应 `internal/collectionworker/uav.go:347-401,423-600` 和 `internal/collectionworker/uav_relay.go:154-196,248-370`。
- 受控回归入口是 `scripts/verify_uav_bridge.py:432,693,892,991`、`scripts/verify_uav.py --case access` 和 `scripts/verify_uav_browser.py`。加强同站多 Cookie 的线路回归，继续验证相邻镜像、外域和 Huangguo 播放 API 无会话披露。上线前要求既有 Huangguo 搜索、单集预览、实际获取的目标证据。

### Related specs

- [UAV 站点访问契约](../../../spec/backend/uav-access-contract.md)
- [UAV 插件契约](../../../spec/backend/uav-contract.md)
- [插件 NAS 私网契约](../../../spec/backend/plugin-private-network-contract.md)
- [上次 3.8.8 验收](../../archive/2026-12/12-30-uav-site-acquisition-repair/verification-3.8.8.md)

## Caveats / Not Found

- 本研究未使用真实站点会话、请求真实站点或触及生产数据，已复现的 Cookie 行为来自合成请求。线上各站失败原因、各站是否存在匹配来源会话、生产出口与浏览器是否一致仍需通过授权路径核实。
- 普通浏览器会话导入的可用性受会话期限、域名、访问信息和站点规则影响。本地传输验证不能证明真实站点已允许当前访问。
