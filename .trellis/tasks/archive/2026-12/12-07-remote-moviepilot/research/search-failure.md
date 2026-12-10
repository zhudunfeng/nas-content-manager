# Research: MoviePilot 3.2.8 资源搜索无结果与站点认证边界

- Query: 栖库调用固定 MoviePilot v3.2.8 精确资源搜索得到 HTTP 200、`success:false`、`data:null` 时，如何区分无资源、业务拒绝和连接超时；是否有适合增加到适配器的只读站点认证状态接口。
- Scope: mixed；本地生产适配器与官方固定标签源码。未连接远端，未读取任何真实凭据。
- Date: 2026-12-07

## Findings

### 最小修复建议

1. 总预算修复仍是必要前提：本地 `collectionExternalOpen` 应覆盖 RSS 客户端的短响应等待，保留原总操作 45 秒及网络边界。无资源站点可能经历多轮搜索等待，不能把响应超时当作已得到空列表。
2. 官方固定 `GET /api/v1/search/media/{media_id}` 的**已知无资源回应**有精确消息 `未搜索到任何资源`。只在已核实的 MoviePilot 3.2.8、该固定 GET 路由、`success:false` 且此精确消息的交集内，映射到本地固定中文提示，例如：`MoviePilot 未找到可下载资源，请检查用户认证、启用站点及筛选条件`。
3. 保留失败/Fault，不能将上述失败改造成 `success:true,data:[]`。官方该分支只表达搜索无候选，不能由它单独断定具体是未认证、无启用站点、过滤为空还是站点本来无资源。
4. 该路由还有媒体参数解析失败的 `success:false` 分支，消息不同；其他业务拒绝、HTTP 401/403、格式错误、超时等应保留各自既有错误分类，不能一起改为无资源。
5. 不把上游 `message` 原文回显给浏览器或日志；只在内存精确匹配已知常量，再返回项目固定提示。写接口不得继承此特例。
6. 暂不增加站点认证状态探测。已核实的候选接口均不足以安全证明“当前站点功能认证成功”；本次生产日志能提供独立原因证据，但日志不是稳定 API 合同。

### Files found

| 路径 | 用途 |
| --- | --- |
| `internal/externalapi/moviepilot.go` | `callMP` 统一处理 v3 信封，当前所有 `success:false` 都返回通用固定业务拒绝。 |
| `internal/externalapi/moviepilot_workflow.go` | `MPReleases` 基于私密媒体快照调用固定精确资源搜索。 |
| `internal/app/collection_external_store.go` | 总时限、实际出站网络策略、私网授权和中文错误包装。 |
| `internal/app/collection_rss.go` | RSS 原有 8 秒响应头和 12 秒客户端预算。 |
| `scripts/verify_external.py` | 本地真实 HTTP 协议隔离验证，适合补已知无资源及其他拒绝不误分类断言。 |

### Code patterns / line references

- 本地 `internal/externalapi/moviepilot.go:35`：`callMP` 先调用受控 `c.call`，再检查 Success。加入已知无资源识别时应保留此顺序，并确保特例不能影响认证 ping 或任何写动作。
- 本地 `internal/externalapi/moviepilot_workflow.go:162`：`MPReleases` 先核对服务器私密快照身份，再发 `/search/media/` 加正整数 TMDB ID 的 GET；此位置已有精确业务语境。
- 本地 `internal/app/collection_external_store.go:131`：一次外部操作具有应用生命周期取消及 45 秒 context 总预算。
- 本地 `internal/app/collection_rss.go:60`：RSS 网络客户端的响应头/总请求短时限，不能直接视作同步资源搜索预算。
- 上游 `app/api/endpoints/search.py:522–570`：精确资源搜索端点；549–551 为媒体参数解析失败，554–566 调用搜索并保存搜索上下文；567–568 为已知无资源分支，569–570 为成功资源数据分支。
- 上游 `app/api/endpoints/site.py:841–848`：`GET /site/auth` 只返回**可用于认证的站点目录**，不是当前认证结果。
- 上游 `app/api/endpoints/site.py:851–879`：`POST /site/auth` 执行认证并在成功时保存认证参数、重载插件与任务。它是写操作，不能拿来做无副作用健康检测。
- 上游 `app/api/endpoints/site.py:164–185`：`GET /site/` 返回站点列表且为管理权限接口；完整站点对象可能包含秘密。若未来仅需数量/启用状态，必须在内存投影并严格禁止完整响应落日志/浏览器。
- 上游 `app/api/endpoints/site.py:188–215`：`GET /site/agent` 可按 active/inactive/all 过滤；超级管理员投影会保留认证字段，不能认为此接口对任何调用者天然脱敏。
- 上游 `app/api/endpoints/system.py:445–478`：公开 `GET /system/global?token=moviepilot` 仅白名单初始化配置及前后端版本，没有当前站点认证状态。
- 上游 `app/api/endpoints/system.py:482–525`：`GET /system/global/user` 返回用户相关 UI 设置与 `runtime.system.user_global()` 投影；不能将该投影视作站点认证。
- 上游 `app/startup/composition/system.py:270–281`：上述用户投影包含用户 UUID、共享管理权限及社区权益状态，没有站点认证布尔值。
- 上游 `app/api/endpoints/system.py:623–650`：`GET /system/env` 是管理员环境快照，包含认证/索引器版本而非明确当前认证布尔值，并包含大量其他配置；不适合为了一个状态增加整份秘密环境读取。

### External references / versions

所有外部结论限官方 `jxxghp/MoviePilot` 的 `v3.2.8` 标签，2026-12-07 通过保持 TLS 校验的只读请求核对：

- `https://raw.githubusercontent.com/jxxghp/MoviePilot/v3.2.8/app/api/endpoints/search.py`
- `https://raw.githubusercontent.com/jxxghp/MoviePilot/v3.2.8/app/api/endpoints/site.py`
- `https://raw.githubusercontent.com/jxxghp/MoviePilot/v3.2.8/app/api/endpoints/system.py`
- `https://raw.githubusercontent.com/jxxghp/MoviePilot/v3.2.8/app/startup/composition/system.py`
- `https://raw.githubusercontent.com/jxxghp/MoviePilot/v3.2.8/app/api/endpoints/user.py`
- `https://codeload.github.com/jxxghp/MoviePilot/tar.gz/refs/tags/v3.2.8`（本次 9,210,879 字节，仅在内存中遍历源码；未写入仓库）

### 建议回归断言

- 超过原 RSS 时限的同步资源搜索，在原 45 秒总预算内能正常返回候选。
- 成功空数组与已知 `success:false` 无资源回应是两个不同事实；后者保留失败和固定配置引导。
- 同路由不同业务拒绝、其他路由同名消息、写接口同名消息不命中特例。
- 超时、HTTP 权限拒绝、无资源和 JSON 格式错误不能互相覆盖；公开错误没有上游 URL、凭据或原始消息。

### Related specs

- `.trellis/spec/backend/external-collection-contract.md`：固定版本门禁、45 秒总预算、固定中文错误、不能伪造空结果、只读与业务写入分离。
- `.trellis/spec/backend/collection-component-contract.md`：匿名部署就绪不代表来源 API 或站点认证已完成。
- `.trellis/tasks/archive/2026-12/12-07-remote-moviepilot/prd.md`：本次只修复连接/搜索错误，不自动填写站点账号、绕过认证或提交下载。

## Caveats / Not Found

- 本研究未连接远端、未运行真实搜索，父代理提供的生产 `success:false` 及站点日志观察不属于本研究独立验收。
- 没有发现适合本次最小修复、能仅以一个明确布尔值证明当前站点认证状态的只读端点；这不是声称整份项目绝对不存在此能力。
- `GET /site/auth` 的“认证站点”是可选目录；管理员已登录、API ping 成功与 MoviePilot 站点用户认证是不同事实。
- 首次通过 web 工具打开 raw 的返回内容为空；随后通过项目环境包装下的 Python urllib 读取官方 raw/codeload。一次 TLS EOF 通过重新发起正常 TLS 请求恢复，没有关闭证书校验。
- 早期给父代理的即时消息误写了无资源分支行号；已更正为此文件记录的 567–568，精确中文消息本身未变。版本标签源码仍需与固定镜像实际版本/回应一起核验。
