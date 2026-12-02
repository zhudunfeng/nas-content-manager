# Research: 统一能力设置的接口与桌面生命周期设计

- Query: 如何让管理员在网页中保存原生漫画/视频开关、连接外部 BT 服务，并复用 Docker 安装能力，同时保持配置优先级、凭据边界和真实就绪状态？
- Scope: internal；仅研究当前源码与仓库规范，不新增第三方依赖。
- Date: 2026-12-02

## Findings

### 建议结论

采用应用层定义的强类型能力设置接口，由桌面启动器实现并通过 `app.RunOptions` 注入。网页仍只访问应用的管理员 API，不直接接触 Windows IPC。原生 profile 配置是低优先级的持久来源，环境与显式 CLI 继续覆盖；Docker 管理动作复用已有 helper 与引擎初始化接口。

前端必须分别展示“已保存”“本次有效配置”“运行探测结果”。配置文件写入、依赖下载完成、服务进程存在，均不能替代真实能力就绪。配置来源、覆盖原因、待应用操作和失败原因应来自后端，不能由浏览器猜测。

以下 DTO/API 为实现建议，不是已经存在的接口；负责后端的实现者应先与前端约定最终名称。此研究不覆盖另外四项功能的最终自动化 DTO。

### 文件清单

| 文件 | 用途 |
| --- | --- |
| `internal/app/server.go` | 应用启动选项、管理员鉴权、同源保护、请求收尾与严格 JSON 解析。 |
| `internal/desktop/launcher.go` | 桌面控制器、串行停止/启动、配置保存、原生与 Docker 分支。 |
| `internal/desktop/config.go` | 严格 schema2 desktop.json、CLI 覆盖、原子保存。 |
| `internal/desktop/environment.go` | 进程环境与真实程序目录 .env 的不可变快照。 |
| `internal/desktop/collection_config.go` | 固定插件、三种采集模式、固定 IPC 动作。 |
| `internal/desktop/collection_controller.go` | 采集进程所有权、模式切换与真实能力回报。 |
| `internal/desktop/collection_managed.go` | 插件开关、受控子进程环境、私有运行时选择。 |
| `internal/desktop/collection_initialization.go` | 独立插件准备进度、探测和一次受控激活。 |
| `internal/desktop/ipc_windows.go` | 当前用户专用命名管道及有限动作协议。 |
| `internal/desktop/bt_config.go` | 原生 profile 的 bt.json 与环境覆盖；目前只读。 |
| `internal/app/download_config.go` | 下载参数、根目录、qB 凭据的最终权威校验。 |
| `internal/app/torrent_search_config.go` | 有界 Torznab 来源与私密 API Key 校验。 |
| `internal/app/engine_api.go` | 已有引擎状态、探测、初始化、重试、启动、来源同步 API。 |
| `internal/app/engine_runtime.go` | 托管连接、身份及运行时探测。 |
| `internal/enginecontract/models.go` | 应用与 helper 的已有强类型协议。 |
| `web/src/components/EngineStatusCards.vue` | 可复用引擎状态卡。 |
| `web/src/components/EngineSetupDialog.vue` | 可复用初始化、首次告知、任务恢复与来源同步交互。 |
| `web/src/components/CollectionSourceDialog.vue` | 外部服务接入、私密凭据只写、完成目录高级设置。 |
| `web/src/components/CollectionComponentDeploy.vue` | 可复用固定外部组件部署交互。 |

### 已有代码模式与约束

1. `internal/app/server.go:67` 的 `RunOptions` 目前只有 `Listener` 与 `Ready`。`internal/desktop/launcher.go:495` 已经在同一进程调用 `app.RunWithOptions`，因此新增中立接口是最小桥接点，不需要增加另一套 HTTP 服务或管道协议。接口放在 app，desktop 依赖 app，避免反向导入环与 Windows 类型泄入 CLI。
2. `internal/app/server.go:340` 的 `auth` 先验证会话与账号绑定，再以成员路由白名单限制管理操作；新 API 应统一挂在此保护下。`server.go:365` 已有严格 JSON 解码，`server.go:395` 已有标准响应。复用现有同源写入与请求大小限制。
3. `internal/desktop/launcher.go:309` 的 `request` 无返回值，队列满时只弹本机提示。网页保存不能直接复用后宣称成功；需要可判断的入队结果与持久操作身份。
4. `internal/desktop/launcher.go:341` 的生命周期线程先 `stop`，再保存配置并启动；`internal/app/server.go:151` 明确等待全部已准入 handler 退出。HTTP handler 内同步等待这次重启完成，会出现“重启等待当前 handler、handler 等待重启”的循环等待。
5. `internal/desktop/config.go:23` 的 schema2 没有 JMComic/UAV 字段；严格读取不允许随意缺失已要求字段。新增独立 profile 能力文件比静默改 schema2 更容易保持兼容；若选择升级 schema，必须显式迁移并保留旧字节备份。
6. `internal/desktop/environment.go:85` 按存在性合并 `.env` 后进程环境，大小写不敏感。`environment.go:100` 保留值与存在性；显式空值也覆盖 `.env`，不能改成“非空才覆盖”。当前快照仅保存合并结果，没有逐项来源，精准展示 process/dotenv 来源需补充来源元信息。
7. `internal/desktop/collection_managed.go:122` 的环境构造仅允许固定键；插件 `_ENABLED` 在 `collection_managed.go:143` 按存在性读取，并只接受精确 `true`/`false`。不能让网页字段变成任意环境键、命令、Python 路径或下载地址。
8. `internal/desktop/collection_initialization.go:293` 和 `:301` 的探测，及 managed worker 启动目前都读原 `c.environment.lookup`。新增保存值的 effective lookup 必须在开关判断、初始化、探测与最终启动四处一致使用，否则会出现“网页已启用，但准备探测仍禁用”等状态分裂。
9. `internal/desktop/bt_config.go:15` 已有独立 schema1 的下载与搜索配置。`bt_config.go:150` 保留旧布尔环境开关的明确覆盖，`:155` 保留非空环境字段的覆盖；应沿用其各字段既有空值语义，不能把插件的存在性规则机械套用给全部参数。
10. `internal/desktop/launcher.go:458` 只将下载根的 `complete` 加入有效媒体根，staging 仍隔离。网页不能额外授权整个下载根或下载中的文件。
11. `internal/app/download_config.go:61` 拒绝带凭据/查询/片段的 qB URL；`:106` 密码文件 1–4096 字节，去一次 BOM、仅去尾部换行、保留合法空格，禁止内嵌换行与 NUL。表单不能擅自 trim 密码。
12. `internal/app/engine_api.go:18` 已有完整托管安装控制面；`:33` 的 mode 来自启动配置。Docker 下不得仅因为 helper 可连接就允许从 disabled/external 切到 managed，仍需正确部署配置、固定组件身份与卷授权。

### 建议给前端的最小 DTO

建议 `GET /api/capabilities` 返回以下逻辑结构。实际命名可以简化，但所有状态含义应保留。

```ts
/** 单字段的保存值、有效值和来源，用于解释覆盖。 */
interface CapabilitySetting<T> {
  saved: T | null // 当前 profile 已保存值；未保存使用 null。
  effective: T // 本次进程实际采用值。
  source: 'cli' | 'process' | 'dotenv' | 'profile' | 'default' | 'deployment'
  overridden: boolean // 保存值是否被更高优先级覆盖。
  editable: boolean // 当前运行方式是否支持通过网页保存。
  reason: string // 覆盖或不可编辑的中文解释。
}

/** 真实插件探测结果；准备依赖与就绪状态分别表达。 */
interface CollectionPluginSetting {
  id: 'jmcomic' | 'uav'
  enabled: CapabilitySetting<boolean>
  readiness: 'disabled' | 'initializing' | 'ready' | 'unavailable' | 'error'
  reason: string
  initialization?: {
    state: string // 复用现有后台准备状态，不虚构百分比。
    stage: string // 实际准备阶段。
    downloadedBytes: number // 真实已下载字节。
    totalBytes: number // 未知总量使用已有协议约定。
  }
}

/** 一次配置应用的持久身份，刷新和响应丢失后可恢复。 */
interface CapabilityApplyOperation {
  id: string // 后端持久化 UUID，与请求幂等键对应。
  revision: number // 本次保存后的 profile 配置修订号。
  state: 'saved' | 'queued' | 'stopping' | 'starting' | 'applied' | 'failed'
  restartRequired: boolean // 是否需要启动器应用或完整进程重启。
  message: string // 不含凭据的中文说明。
}

/** 能力设置聚合响应。 */
interface CapabilitySettingsReply {
  runtime: 'desktop-native' | 'desktop-docker' | 'service'
  revision: number // 仅属于能力配置，不与业务规则 revision 混用。
  native: {
    editable: boolean
    reason: string
    collectionMode: CapabilitySetting<'disabled' | 'managed' | 'external'>
    plugins: CollectionPluginSetting[]
  }
  bt: {
    editable: boolean
    reason: string
    downloads: {
      mode: CapabilitySetting<'disabled' | 'external' | 'managed'>
      root: CapabilitySetting<string>
      engineRoot: CapabilitySetting<string>
      url: CapabilitySetting<string>
      username: CapabilitySetting<string>
      passwordConfigured: boolean // 只报告是否保存，不返回凭据或私密文件内容。
    }
    search: {
      mode: CapabilitySetting<'disabled' | 'external' | 'managed'>
      sources: Array<{ id: string; name: string; url: string; apiKeyConfigured: boolean }>
    }
  }
  operation: CapabilityApplyOperation | null
}
```

不建议复制整个 engine status DTO 到新模型：已有 `GET /api/engines` 和 `GET /api/collection/capabilities` 分别负责运行事实，页面可并行读取并复用现有组件；新响应聚焦可保存配置及来源。若后端聚合已有 DTO，应直接复用真实类型，避免创建另一套 readiness 枚举。来源 URL 的公开范围仍需遵守现有来源安全展示边界。

### 建议写入与操作接口

| API | 最小入参 | 结果与约束 |
| --- | --- | --- |
| `GET /api/capabilities` | 无 | 返回配置来源、可编辑边界、实际生效值及最近操作。 |
| `PUT /api/capabilities/native` | `requestId, revision, collectionMode, jmcomicEnabled, uavEnabled, apply` | 管理员固定字段；校验并持久化后 202 返回 `operation`。支持被覆盖时“已保存但本次未生效”的真实回执。 |
| `PUT /api/capabilities/bt` | `requestId, revision, downloads, search, apply` | 只接收受控外部连接 DTO；网页不提交 passwordFile/sourcesFile 路径。 |
| `GET /api/capabilities/operations/{id}` | 操作 UUID | 页面刷新/进程重启后恢复已接受的配置操作。若仅保留最后一次操作，也可由 GET 聚合端点恢复，但必须说明保留范围。 |
| `POST /api/engines/probe` | 现有协议 | 检测当前实际连接；不是保存候选参数，也不是安装。 |
| 现有 `/api/engines/initializations*` | 现有协议 | Docker 初始化、任务恢复与重试，复用原 UUID、revision 和首次告知。 |

`downloads` 建议固定为 `{mode:'disabled'|'external',root,engineRoot,url,username,passwordAction:'keep'|'replace'|'clear',password?}`；`search` 建议固定为 `{mode:'disabled'|'external',sources:[{id,name,url,apiKeyAction:'keep'|'replace'|'clear',apiKey?}]}`。`keep` 只有在对应已保存身份仍匹配时才成立；从地址 A 改成 B 不能默默复用 A 的凭据。是否允许 clear+enabled 由最终校验决定，不能保存不完整却显示已启用。

如果要支持“检测未保存表单”，必须增加明确的临时 probe API，保持有界、显式私网授权和凭据只在内存使用；现有 probe 只检测有效配置，前端不能将其结果归给尚未保存的表单。

冲突建议区分：400 参数无效；403 成员无权限；409 revision 冲突/历史任务限制变更；429 或明确 409 操作队列忙。`requestId` 相同且内容相同应返回同一操作，内容不同应拒绝。网络断开后先查原请求身份，不生成新 UUID 重复应用。

### 保存与激活顺序

1. 在配置锁内读取新鲜 snapshot，校验 revision、允许的运行模式、固定插件和实际覆盖来源；不要拿旧 desktop Config 覆盖托盘刚刚保存的根目录等字段。
2. 根据候选值构造完整 effective lookup，保留启动器固定 listener/worker 地址、令牌、私有工具等覆盖。通过现有 `app.LoadConfigWithLookup` 验证最终下载路径、业务目录、媒体根与私密来源文件。
3. 私密内容写入服务器生成的 profile 内私有 generation 文件，再原子切换 bt.json 的引用；不能覆写浏览器提供的任意绝对路径。失败应保留旧配置与旧凭据，日志只写阶段和结果。
4. 原子持久化能力修订及操作身份；入队成功与失败都应有可恢复结果，不能“写入成功但丢失应用意图”。可以用持久 pending 操作作为启动恢复来源，由串行控制器领取，不要求数据库事务覆盖文件与 channel。
5. HTTP 返回已保存/已接受回执后，后台生命周期执行 stop/start。不得在 handler 中等待停服完成。仅依赖一个任意毫秒数延时也不足以保证响应已完成；应使用明确的响应完成通知、独立 apply 阶段或同等生命周期交接。
6. 沿现有 controller 进行清理、停止、重新启动，保留 cleanup 错误；失败保持已保存与应用失败两种事实，下一次读取能解释重试/完整重启。进程退出后不得凭 pending 文件直接宣布 applied，仍需实际启动与探测。
7. 插件准备遵循现有 Windows amd64、固定清单、私有运行时和实际 worker 探测。自定义 Python 与 external 模式不触发自动下载；准备整批结束最多触发一次受控激活。

### 配置优先级与生效解释

| 来源 | 优先级/行为 | 界面解释 |
| --- | --- | --- |
| 显式 CLI | 最高；保持已有 Options 语义 | 显示受启动参数覆盖，网页保存不会改变当前覆盖。 |
| 进程环境 | 高于 .env，保留字段既有空值语义 | 显示受进程环境覆盖；外部修改需完整进程重启。 |
| 真实程序目录 .env | 启动时只加载一次 | 显示受程序 .env 覆盖；托盘重检不重读文件。 |
| profile JSON | 低于上面来源；能力网页的保存位置 | 原生模式受控保存，通过 lifecycle 应用。 |
| 默认/包内清单 | 没有更明确来源时使用 | 明确默认是否启用，与实时可用分别呈现。 |
| Docker deployment | 环境/卷及 helper 权限来自实际部署 | 网页只执行已授权的固定 helper 操作；不可编辑部署配置时说明原因。 |

能力 profile 可使用独立 schema1 文件，desktop.json 仍保持 schema2；这是兼容性建议而非必须文件名。进程环境快照保持不可变，仅 wrapper 注入低优先级 profile 值。禁止 `os.Setenv`、用户环境设置、注册表或网页改 `.env`。

### 外部 BT 的运行边界

- 原生 bt.json 继续只接入已安装的 qB/搜索服务，不获取它们的进程所有权；原生关闭模式不停止用户引擎。
- profile 下密码与来源文件由应用生成路径，API 永不回显其内容；保存时验证普通文件、大小、编码、严格字段、来源数量和 URL。
- root 变更、qB 身份变更必须考虑历史任务与 publication ownership。不能以保存新连接的方式偷偷接管旧任务；不支持的活跃变更明确拒绝或要求清理后操作。
- final validator 使用最终有效媒体根，只授权 `<root>/complete`，普通媒体原挂载与 staging 发布门禁保持原有约束。
- 普通 service/CLI 没有 desktop bridge 时，GET 如实返回由部署配置管理。若产品要求该方式也支持网页保存，需要另行实现应用级持久配置与启动合并，单纯禁用按钮不足以声称已支持。

### 前端实现约束

- 管理员能力页可复用 EngineStatusCards/EngineSetupDialog 和现有来源/部署对话框。按钮区分保存、检测、初始化与应用，不能让一次 probe 误表示候选表单已生效。
- 仅根据服务端 `editable` 和 `reason` 展示保存能力，不能从浏览器平台或 User-Agent 推断后端运行方式。
- 使用现有 `api.ts`、账号代际与 AbortController；账号切换清空表单凭据、旧操作、轮询和旧响应写入。admin 导航不能泄入 member 白名单。
- 复用读取器与 DialogShell 生命周期，保持移动端五项底栏；新表单在 375px 仍能换行，长路径不撑开页面。
- 密码留空不自动等价于清除；明确 keep/replace/clear 意图，提交后清除本地敏感值。保存成功但被上层覆盖必须展示 effective 原值及中文解释。

### 推荐验证情景

1. 环境 true/false/空值与 profile 冲突；.env 修改后内部重启仍保持快照，完整重启才读取新值。
2. 开关与初始化使用同一 effective lookup；两个插件独立失败，禁用/退出等待所有 owned 子进程清理。
3. 保存时 HTTP 不等待自己退出；响应未知可凭原 requestId 找回，队列忙与旧 revision 不误报成功。
4. 旧 schema2 和没有能力文件的 profile 正常启动；损坏文件不重置成默认；托盘与网页并发更新不丢无关字段。
5. 秘密不出现在响应、错误、日志、SQLite DTO；合法空格密码保留，换地址保留旧密码被拒绝，原子保存失败保持旧配置。
6. 下载根路径越界/重叠被最终校验拒绝；staging 不可读，历史 qB 身份不可被新表单覆盖接管。
7. Docker 复用实际 helper 任务与首次告知；helper 不存在、离线、资源冲突、未配来源和数据面就绪分别呈现。
8. 成员 API 返回 403，账号切换没有前一管理员的状态/秘密残留；375px 表单与操作按钮可用。

### Related Specs

- `.trellis/spec/backend/cross-platform-contract.md`：配置优先级、不可变 .env、完整收尾、平台与进程所有权。
- `.trellis/spec/backend/jmcomic-windows-contract.md`、`uav-windows-contract.md`：托管 worker、私有依赖、真实能力与自动准备。
- `.trellis/spec/backend/bt-windows-contract.md`：原生 BT 配置及外部引擎边界。
- `.trellis/spec/backend/download-contract.md`、`torrent-search-contract.md`：下载目录、发布门禁、连接与搜索凭据。
- `.trellis/spec/backend/engine-bootstrap-contract.md`：Docker helper、组件身份、初始化与告知。
- `.trellis/spec/backend/collection-component-contract.md`、`external-collection-contract.md`：固定组件部署、外接服务与完成目录授权。
- `.trellis/spec/backend/family-sharing-contract.md`、`.trellis/spec/frontend/app-contract.md`：成员白名单、账号代际与界面生命周期。

### External References

本轮是内部架构研究，未新增联网调查或版本建议。依赖版本与下载来源继续使用仓库现有固定清单和 release/bootstrap 合约；同类产品交互调研可参考既有 `../12-01-usability-automation-plan/research/comparable-patterns.md`，无需改变既有安装来源。

## Caveats / Not Found

- 当前源码没有网页到 launcher 的配置桥、原生 BT 写接口、能力操作持久账本或逐字段环境来源元信息；上述 API/DTO 是建议，交付状态不能据此标记完成。
- 当前命名管道不是网页控制接口；固定动作协议不能直接承载任意 JSON 配置，更不能变为命令执行通道。
- 运行中 qB 身份/下载根变更的完整迁移策略不在已有简单配置读取器中；必须由实施方结合历史下载门禁处理。
- 本研究仅静态查阅源码与规范，未运行产品构建、真实 Windows 托盘、Docker、qB、远端来源或 NAS 验收。执行证据应由 implement/check 记录。
- 本 researcher 只能写当前任务 research/；前端五项实施必须由 implement 角色承接。研究完成不表示 web/src 已修改。
