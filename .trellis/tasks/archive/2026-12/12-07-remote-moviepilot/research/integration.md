# Research: MoviePilot 3.2.8 初始化与接入

- Query: 核对固定 MoviePilot 3.2.8 的真实初始化、API 认证、栖库来源创建，以及连接既有 qBittorrent 的最小配置与副作用。
- Scope: mixed；本地生产合同与官方上游源码，只做研究，不操作远端、账号或业务数据库。
- Date: 2026-12-07

## Findings

### 结论与最小执行路径

1. 沿用项目固定摘要模板部署，实际容器及匿名 HTTP 就绪仅代表组件需要配置。模板不能注入任意账号环境变量。
2. 访问 MoviePilot 的首次初始化页面；官方 v3.2.8 提供公开的 GET/POST `/api/v1/login/initialization`，创建首个管理员并保存同一次提交中的 API Key。Docker 正常启动路径不需要查找随机管理员密码日志。
3. 用户已经选择自行创建现有栖库管理员；不能重放聊天密码、重置账号或伪造栖库会话。MoviePilot 若同样由用户初始化，后续只需取得用户设置的 MoviePilot API Key，并使用真实的栖库管理员会话完成来源创建。无需用户交出 MoviePilot 管理员密码。
4. 栖库 API 基址采用状态返回的实际 `serviceUrl`，通常是同一引擎 bridge 内的 `NET_URL_0422<安装身份前12位>-moviepilot:NET_PORT_0001`。浏览器初始化走宿主回环管理端口的 SSH 转发；不能把容器内部 DNS 当作用户公网地址。
5. 使用栖库现有来源接口保存 MoviePilot API Key，执行原有来源测试。必须看到实际版本探测和认证 ping 成功，才能称为已接入。
6. 若本次接入还包括既有 qB，读取 qB 已发布凭据与实际偏好后，通过 MoviePilot 正式设置 API 添加下载器。使用 `/downloads/moviepilot` 独立子目录、独立种子标签和不监控的目录配置，媒体目标为 `/data/library/moviepilot`。不启动下载、整理、刮削或媒体索引同步来代替连接验证。

### Files found

| 路径 | 用途 |
| --- | --- |
| `internal/enginehelper/collection_templates.go` | 固定 MoviePilot 镜像、端口、私密卷、共享目录与环境变量。 |
| `internal/enginehelper/templates.go` | 组件容器名及既有 qB 固定模板、共享 `/downloads` 挂载。 |
| `internal/enginecontract/collection.go` | 部署参数、目录告知版本及显式接受要求。 |
| `internal/app/collection_components.go` | 已认证的组件部署控制面与状态适配。 |
| `internal/app/collection_models.go` | 来源输入与公开来源 DTO；含 `allowPrivate`、`externalService` 与 `connection`。 |
| `internal/app/collection_api.go` | 来源创建、修订、测试路由与真实管理员会话要求。 |
| `internal/app/collection_external_store.go` | 私密连接输入、独立秘密文件保存及受控出站网络。 |
| `internal/externalapi/client.go` | `X-API-KEY` 请求头、版本门禁与有限响应处理。 |
| `internal/externalapi/moviepilot.go` | v3 业务信封、公开版本加独立认证的生产 Probe。 |
| `internal/app/collection_moviepilot.go` | 既有六阶段 MoviePilot 业务入口。 |
| `compose.engines.yaml` | 主应用及助手所在 bridge、只读资源挂载及媒体授权子树。 |
| `docs/collection.md` | 外部工具来源、凭据输入与完成目录独立登记的用户流程。 |
| `docs/api.md` | 来源 HTTP 接口及外部控制面说明。 |
| `.trellis/tasks/archive/2026-12/12-07-remote-moviepilot/prd.md` | 本次部署授权、验收及凭据边界。 |

### Code patterns：固定部署合同

- `internal/enginehelper/collection_templates.go:28`：模板为 `jxxghp/moviepilot-v3:3.2.8@sha256:51cf8fe90a474bde2d79bbbccb5ce83f926b4da887b6fcc7c9457730095d6ebb`，服务端口 NET_PORT_0001，宿主配置端口 NET_PORT_0007，只发布到 `NET_IP_0001`。
- `internal/enginehelper/collection_templates.go:58`：私密卷名称按完整安装身份、组件与角色派生；MoviePilot 配置卷挂 `/config`，cache 卷挂 `/moviepilot/.cache`。这些是命名 Docker 卷，不能把它们描述成全部位于宿主 bind 目录。
- `internal/enginehelper/collection_templates.go:74`：下载角色挂 `/downloads`，独立资源角色挂 `/data`；bind 模式来源是 `ENGINE_HOST_ROOT` 下相应子目录。
- `internal/enginehelper/collection_templates.go:108`：仅固定 PUID、PGID、时区、umask 和关闭自动更新的环境变量。生产容器严格核对完整环境、挂载、镜像与权限，不应临时添加 `API_TOKEN` 或账号变量绕过初始化。
- `internal/enginehelper/templates.go:34`：容器名为 `nas-engine-` 加安装身份前 12 位及组件名。
- `compose.engines.yaml:24`：主应用只授权 `/collection-media/library`；MoviePilot 的 `/data/library/moviepilot` 才对应可供后续栖库登记的媒体子目录。推荐宿主对应 `engines/collection-media/library/moviepilot`，实际根取远端有效 `ENGINE_HOST_ROOT`。
- `compose.engines.yaml:33`：主应用加入 `engine_bridge`，可访问引擎容器 API；内部服务地址与宿主 SSH 管理端口具有不同用途。

### 官方 v3.2.8 首次初始化

官方源码路径与行号按本次直接获取的标签内容记录；这些是版本标签证据，不是固定容器摘要与源码逐字一致的证明。

- `app/runtime/config.py:198-221`：API 默认监听 NET_PORT_0047，Nginx 默认 NET_PORT_0001；`SUPERUSER` 默认空；`SUPERUSER_PASSWORD` 不再参与部署时账号初始化，密码哈希由数据库保存；`API_TOKEN` 默认 `None`。
- `app/api/routers.py:73`：登录路由前缀 `/login`；`app/api/endpoints/login.py:43-66` 提供公开初始化状态；`:69-148` 提供首次创建。
- `GET /api/v1/login/initialization` 返回 v3 信封，`data.initialized` 表示是否已有用户。仅未初始化时可能返回部署固定的 `configured_username`，避免把已部署用户身份公开。
- `POST /api/v1/login/initialization` 的请求如下。字段名称必须精确，成功返回 `success:true`；已初始化返回 HTTP 409，不能重试成重置流程。

```json
{
  "username": "<用户选定管理员名>",
  "password": "<用户选定强密码>",
  "confirm_password": "<同一密码>",
  "api_key": "<用户设置并保存的API凭据>"
}
```

| 参数 | 中文解释与约束 |
| --- | --- |
| `username` | 首个管理员名，去除首尾空白后 1–50 字符；如部署固定了 `SUPERUSER`，只能使用该值。 |
| `password` | 管理员密码，6–50 字符，字母、数字、特殊字符中至少两类。 |
| `confirm_password` | 再次确认密码，必须与 `password` 完全相同。 |
| `api_key` | 后续服务认证使用的 API Key，去除首尾空白后 16–256 字符。 |

- `app/schemas/initialization.py:26-55` 定义上述长度、复杂度与相同密码校验。
- `app/api/endpoints/login.py:83` 使用初始化锁；先确认未初始化，再保存 `SUPERUSER`/`API_TOKEN`，最后创建启用的超级管理员；失败会尝试回滚已更新配置。
- `app/runtime/config.py:1014-1036` 的来源优先级是显式构造参数、进程环境、`app.env`、secret 文件。`:1233-1238` 禁止经设置 API 修改环境变量管理的值。即使官方支持 `API_TOKEN` 环境变量，也不适合临时改动本项目严格固定容器模板；首次初始化仍需要提交 `api_key`。
- `app/foundation/environment.py:126` 的配置文件是配置目录下 `app.env`。`API_TOKEN` 空值保持 `None`；非空但不足 16 字符才会被随机安全值替代（`app/runtime/config.py:128-143`）。不能据此宣称未初始化实例自动生成了可用 API Key。
- 本次不建议调用 `scripts/local_setup.py` 的本地安装/同步管理员命令；该脚本存在不同的旧式初始化兼容行为，不等于 Docker 入口初始化合同，也可能修改既有身份。

### 端口与认证

- `docker/nginx.template.conf:35` 监听 `NGINX_PORT`；`:46-50` 上游为容器内回环 `NET_IP_0001:${PORT}`。
- `docker/nginx.common.conf:56-72` 将 `/api` 代理给后端，因此从容器服务 NET_PORT_0001 和回环映射 NET_PORT_0007 都可访问 `/api/v1/...`。不需要额外发布 NET_PORT_0047。
- `app/adapters/web/security/access.py:48-52` 定义 `X-API-KEY`；`:307-345` 校验 `API_TOKEN` 并绑定当前有效超级管理员。仅 token 存在不等于账号已初始化。
- `app/api/endpoints/system.py:444-478` 的 `/global?token=moviepilot` 是供登录 UI 使用的非敏感版本响应，不能证明认证成功。
- 同文件 `:668-673` 的 `/ping` 需要真实认证，成功信封为 `success:true`。

### 栖库来源创建与连接验收

生产路由见 `internal/app/collection_api.go:18-27`，所有来源接口复用现有管理员会话。保存 API 连接并不执行 Probe，必须随后调用来源测试。

最小创建请求为 `POST /api/collection/sources`，示例仅含占位符，不含真实凭据：

```json
{
  "kind": "external",
  "name": "MoviePilot",
  "enabled": true,
  "allowPrivate": true,
  "externalService": "moviepilot",
  "connection": {
    "baseUrl": "http://<状态返回的实际MoviePilot容器名>:NET_PORT_0001",
    "apiKey": "<首次初始化时设置的API Key>"
  }
}
```

| 参数 | 中文解释 |
| --- | --- |
| `kind` | 固定外部应用来源类型。 |
| `name` | 栖库展示名称。 |
| `enabled` | 启用此来源，仍不触发资源下载。 |
| `allowPrivate` | 明确授权调用实际私网服务；内网 HTTP 携带凭据必须为 true。 |
| `externalService` | 固定适配器类型，必须为 `moviepilot`。 |
| `connection` | 仅写的私密连接配置，公开来源列表不会回显。 |
| `connection.baseUrl` | 实际可从主应用访问的 API 实例基址；不附 `/api/v1`，不含账号、查询参数或片段。 |
| `connection.apiKey` | MoviePilot 正式设置的 API Key，不能以管理员密码代替。 |

- `internal/app/collection_models.go:39-55` 为完整输入；API-only 来源可以不指定 `rootId`/`path`（`collection_api.go:209`）。完成目录映射是后续登记步骤。
- `internal/app/collection_external_store.go:18-21` 定义 `baseUrl`/`apiKey`；`:96-118` 保存独立秘密文件；HTTP 需要显式私网授权。数据库保存秘密引用，不复制到普通记录。
- 创建返回 HTTP 201 和 `source`；修订已有来源时使用 `PATCH /api/collection/sources/{id}`，保留原来源并携带当前 `revision` 和 `kind`（`collection_api.go:175`）。先查现有来源，避免重复创建。
- `POST /api/collection/sources/{id}/test`，JSON `{}`，是原有只读连接验证入口（`collection_api.go:274`）；需要真实管理员会话和同源请求头。
- `internal/externalapi/moviepilot.go:55-79` 先调用 `/api/v1/system/global?token=moviepilot`，随后独立调用 `/api/v1/system/ping`；`client.go:75` 将凭据放在 `X-API-KEY`。
- `internal/externalapi/client.go:138-142` 仅精确 `3.2.8`（允许版本 `v` 前缀）开启六阶段扩展；仅 major 3 时只能确认基础能力。
- `internal/externalapi/moviepilot.go:34-51` 同时验证 HTTP 与 `success` 信封，需要数据的调用也不能缺失/空 `data`；不能将匿名首页 200、容器 running 或保存来源成功当作 API 已接入。

### MoviePilot 接入既有 qB 的配置入口

本节是配置合同研究，不表示远端已执行，也不授权内容下载或旧任务接管。

- `app/schemas/system.py:68-78` 的 `DownloaderConf` 只有 `name`、`type`、`default`、`config`、`enabled`、`path_mapping`。**没有 `monitor` 字段**，不能用一个被忽略的伪字段关闭自动整理。
- `app/application/settings/contract.py:281-286` 将 `Downloaders` 注册为对象列表，支持按 `name` 的单项 upsert。
- 推荐先 `GET /api/v1/system/settings/describe/Downloaders` 取得合同和 `revision`，再 `POST /api/v1/system/settings` 使用 `operation:"upsert_list_item"` 及 `expected_revision` 添加唯一名称。此操作不替换整个现有下载器列表。
- `app/api/endpoints/settings.py:118-144` 为 describe，`:205-224` 为统一更新；`app/schemas/system.py:139-187` 定义精确更新请求。
- 旧 `POST /api/v1/system/setting/Downloaders` 也存在，但提交的是完整值；若有已有条目，不能直接用单元素数组覆盖它们。

示例统一设置请求：

```json
{
  "setting_key": "Downloaders",
  "operation": "upsert_list_item",
  "expected_revision": "<最近一次读取的revision>",
  "value": {
    "name": "栖库受管 qB",
    "type": "qbittorrent",
    "default": true,
    "enabled": true,
    "path_mapping": [],
    "config": {
      "host": "http://<实际既有qB容器名>:NET_PORT_0061",
      "username": "<已发布的qB用户名>",
      "password": "<已发布的qB密码>",
      "category": false,
      "sequentail": false,
      "force_resume": false,
      "first_last_piece": false,
      "incomplete_files_ext": false
    }
  }
}
```

| 参数 | 中文解释 |
| --- | --- |
| `setting_key` | 正式系统设置键 `Downloaders`。 |
| `operation` | 按名称添加或替换一个下载器配置，保留其他条目。 |
| `expected_revision` | 最近读取的版本，防止覆盖并发管理员修改。 |
| `value` | 当前待增加的单个下载器对象。 |
| `value.name` | 唯一名称，同时是默认匹配身份。 |
| `value.type` | 官方客户端类型 `qbittorrent`。 |
| `value.default` | 是否设为默认；仅在已有默认语义核实后使用 true。 |
| `value.enabled` | 启用客户端连接，不创建下载任务。 |
| `value.path_mapping` | MoviePilot 路径到 qB 路径的有序映射；两者都挂 `/downloads` 时可为空。 |
| `NET_HOST_0051` | 同一受管 bridge 内 qB HTTP 地址；不可填写宿主回环地址指向 MoviePilot 自身。 |
| `config.username` / `config.password` | 使用已发布的既有 qB 凭据，不重置。 |
| `config.category` | qB 自动种子管理开关；false 避免分类重定位语义。 |
| `config.sequentail` | 官方保留的顺序下载参数拼写，示例关闭。 |
| `config.force_resume` | 强制启动开关，示例关闭。 |
| `config.first_last_piece` | 首尾分块优先开关，示例关闭。 |
| `config.incomplete_files_ext` | **必须替换为 qB 当前真实值**；示例 false 只是占位。MoviePilot 建连时会同步此全局偏好。 |

- `app/modules/qbittorrent/qbittorrent.py:36-76` 定义真实客户端参数；`:213-223` 及 `:283` 说明建连会读取并可能修改 qB 全局 `incomplete_files_ext`。因此保存前读取实际 qB `/api/v2/app/preferences` 并沿用该 bool，不能凭默认 true 连接后悄悄改变既有全局设置。
- 同文件支持 `apikey`（非空时改用 Bearer）或用户名密码，不能混用未确认的认证方式。
- `app/modules/__init__.py:510-526` 的 `path_mapping` 每项是 `[MoviePilot存储路径,qB路径]`，按完整路径段替换；共享 `/downloads` 的部署无需跨根变换。
- `app/runtime/config.py:535` 的 `TORRENT_TAG` 默认为 `MOVIEPILOT`。`app/modules/qbittorrent/__init__.py:331-355` 默认按系统标签列任务；建议给本次实例设置独立标签，以免混入其他 MoviePilot 实例任务。标签不是权限边界，不能使用 include-all 查询来宣称接管旧任务。
- `app/modules/qbittorrent/__init__.py:188-197` 在主动提交一个已存在种子的场景可能追加标签、移除“已整理”标签；因此验证仅用连接和模块测试，不提交种子。
- 可先读取 `/api/v1/system/modulelist` 或 `module-catalog` 取得实际模块 ID，再调用 `/api/v1/system/moduletest/{实际ID}`；不要猜测模块 ID 或发起下载验证。对应 `app/api/endpoints/module.py:50-76`、`:165-178`。

### 目录与任务隔离

`app/schemas/system.py:423-447` 的真实模型为 `TransferDirectoryConf`：

- `download_path` 使用 `/downloads/moviepilot`，`storage` 为 `local`。
- `library_path` 使用 `/data/library/moviepilot`，`library_storage` 为 `local`。
- `monitor_type:null` 表示不自动监控；`downloader`/`monitor` 会开启相应整理入口。
- `transfer_type:"copy"`，`overwrite_mode:"never"`，`scraping:false`；保留后续独立整理和刮削确认。
- 不使用跨两个独立 mount 的硬链接或假定可原子移动；不把原媒体只读挂载改为组件写入口。
- `Directories` 是正式系统设置键，创建前同样读取现值及合同，按唯一名称 upsert。仅配置已授权独立子目录，不递归扫描或自动处理历史下载内容。
- 目录配置存在且文件挂载一致，仍不代表已完成栖库媒体入库；完成区应走现有预览、登记与扫描流程。

### External references：官方固定版本

以下均为官方 `jxxghp/MoviePilot` 的 `v3.2.8`，通过 web 工具及官方 raw/codeload 只读获取核对；行号以本次直接获取源文件为准：

- 初始化状态与创建：[NET_URL_0423](../../../../../local/markdown-network-endpoints.md#net_url_0423)
- 初始化请求约束：[NET_URL_0424](../../../../../local/markdown-network-endpoints.md#net_url_0424)
- 路由前缀：[NET_URL_0425](../../../../../local/markdown-network-endpoints.md#net_url_0425)
- 环境配置、默认值与来源顺序：[NET_URL_0426](../../../../../local/markdown-network-endpoints.md#net_url_0426)
- app.env 定位：[NET_URL_0427](../../../../../local/markdown-network-endpoints.md#net_url_0427)
- API Key 校验：[NET_URL_0428](../../../../../local/markdown-network-endpoints.md#net_url_0428)
- 版本与认证 ping：[NET_URL_0429](../../../../../local/markdown-network-endpoints.md#net_url_0429)
- Nginx 入口：[NET_URL_0430](../../../../../local/markdown-network-endpoints.md#net_url_0430)
- API 代理：[NET_URL_0431](../../../../../local/markdown-network-endpoints.md#net_url_0431)
- 设置端点：[NET_URL_0432](../../../../../local/markdown-network-endpoints.md#net_url_0432)
- 设置更新/下载器/目录 DTO：[NET_URL_0433](../../../../../local/markdown-network-endpoints.md#net_url_0433)
- Downloaders 单项更新合同：[NET_URL_0434](../../../../../local/markdown-network-endpoints.md#net_url_0434)
- qB 客户端及全局后缀副作用：[NET_URL_0435](../../../../../local/markdown-network-endpoints.md#net_url_0435)
- qB 标签筛选与已有任务行为：[NET_URL_0436](../../../../../local/markdown-network-endpoints.md#net_url_0436)
- 路径映射：[NET_URL_0437](../../../../../local/markdown-network-endpoints.md#net_url_0437)
- 模块连接测试：[NET_URL_0438](../../../../../local/markdown-network-endpoints.md#net_url_0438)
- 官方版本归档（仅在内存中阅读，未写入仓库）：[NET_URL_0439](../../../../../local/markdown-network-endpoints.md#net_url_0439)

### Related specs

- `.trellis/spec/backend/collection-component-contract.md`：固定摘要/挂载/权限；组件部署与实际 API 认证分离；不能猜账号或从日志提取随机密码；媒体目标只用独立授权根。
- `.trellis/spec/backend/external-collection-contract.md`：凭据保存在独立秘密文件；明确私网授权；不自动接管 qB；整理 copy、禁止覆盖、独立刮削；未知版本不能推断业务能力。
- `.trellis/spec/backend/runtime-contract.md`：应用生命周期、真实管理员鉴权及运行配置。
- `.trellis/workflow.md`：研究落盘、实现与验收分离；本研究不能替代真实部署证据。
- `.trellis/tasks/archive/2026-12/12-07-remote-moviepilot/prd.md`：本次已接受目录授权，仍需真实 API 验证；保持原身份及既有服务。

## Caveats / Not Found

- 本研究未连接远端，未读取任何真实 token/密码/session，也未创建管理员、来源、下载器或目录配置。所有示例都是占位，不是已执行证据。
- GitHub API 目录树请求遇到公开速率限制 403，改为官方 codeload 归档及 raw 文件；一次下载发生瞬态 TLS EOF，后续官方 raw 请求正常。没有关闭 TLS 验证。
- 没有解析固定镜像摘要中的实际源码 commit。标签源码可证明当前上游合同，但仍需部署后实际检查版本、初始化端点与匿名/认证响应，不能以相同标签代替镜像产物核验。
- 首次初始化 API 是写操作。若用户希望自己创建 MoviePilot 管理员，应只准备入口，由用户提交，再使用 API Key 接入；不能根据过去一次“生成随机管理员”的旧回复覆盖其后“由我自行创建”的明确选择。
- 来源创建必须使用真实栖库管理员会话。远端本机访问、SSH 权限与 Docker 权限均不能替代该应用鉴权；无合法会话时应保留待填连接候选，而不是修改数据库或伪造 session。
- 研究没有验证 Jackett 作为 MoviePilot 原生索引器的配置接口，也未安装第三方插件。不得据既有 Jackett 已部署而宣称 MoviePilot 站点搜索已经配置；用户未提供站点账号时只能报告站点配置待完成。
- 连接 qB 会执行构造器中的全局后缀同步。保存前后必须验证该真实 bool 未变；仅看 MoviePilot HTTP 成功不能证明原 qB 偏好保留。
- `DownloaderConf` 没有 monitor；关闭自动整理使用目录 `monitor_type:null`。不能混淆两个设置层。
- 媒体目标应为 `/data/library/moviepilot`，不是 `/data/moviepilot`；前者对应项目只读授权的 `/collection-media/library/moviepilot`。

> `NET_` 网络端点与来源见[本地记录](../../../../../local/markdown-network-endpoints.md)。
