# 功能验证记录

## P0 内容任务与首页导航回退（本地）

Windows 回环实例使用实际主服务、获取执行端、媒体索引和 Edge。检查恢复的首页和桌面、手机导航，管理员从原菜单打开内容任务，以及四种视口、双主题、家庭角色授权、BT 选集与结果回链。BT 使用受控协议夹具。回退后核心媒体、家庭共享、服务监控和服务日志回归通过。证据和目标 NAS 验收范围见 [Trellis 交付记录](../.trellis/tasks/12-27-navigation-task-experience/summary.md)。

最新验证日期：**2026-12-22（Asia/Shanghai）**。各章节保留相应实施日期和历史结果。本记录区分已经执行的检查与目标设备待验事项，不将编译成功、稀疏文件或短视频样本视为完整 NAS 性能验收。

## 本地上传图片封面与详情（隔离验收）

用当前生产镜像的独立实例复现了“封面返回 SVG 占位、同一 HEIF 大图可读”。OCI ARM64 后端候选通过 83 项断言，覆盖缓存可用与不可用、同时打开封面与大图、真实 JPEG 尺寸、原件字节和授权门禁。实际浏览器在四档宽度和两种主题验证列表、详情和大图；损坏正文回退提示，切换后正常恢复。四类上传读取回归通过 30 项。详见[任务验收](../.trellis/tasks/12-23-local-image-cover/summary.md)，候选验证不代表已切换生产容器。

后续完整镜像已部署到 ADUN003，仅更换 NAS 主容器。三个域名的 HTTPS、46 个静态资源和匿名访问门禁均通过，其他 14 个容器未重启。详见[生产发布记录](../.trellis/tasks/12-23-nas-image-cover-rollout/summary.md)。

## OCI Huangguo 修复上线（2026-12-13 16:23）

仅将采集执行端更新为 `nas-collection-worker:oracle-20261213-hg-d62cac3057`，主应用与其他13个容器身份保持。445份冻结源码含当前未提交分片修复，ARM64镜像、源码摘要及实际运行二进制独立核验。OCI候选镜像运行时内，冻结源码编译的ARM64测试程序通过四并发十二片末尾断流恢复、596524字节完整摘要、完整解码及18项范围边界；该隔离探针不是实际服务二进制，后者另由镜像与文件摘要确认。

上线后web/JMComic/UAV能力、66项设置、17个原执行操作及约197.6MB失败分片保持；数据库schema12、完整性/外键通过，1用户、4媒体库、18媒体、3来源、17任务保持。NAS源站与公网健康200、匿名设置GET/PUT401、MoviePilot和n8n readiness200。在线SQLite一致性备份和旧镜像保留，仅本轮worker短暂重建；没有修改下载参数或触发真实站点重试。详见[部署验收与回退记录](../.trellis/tasks/archive/2026-12/12-13-oci-huangguo-rollout/summary.md)。

## Huangguo 并发分片尾部恢复（2026-12-13，本地）

修复生产 HLS 中继拒绝下载器内部重试 `Range: bytes=n-` 的协议不匹配。普通分片开放式续传要求匹配起点、完整末尾和总长预算；上游忽略该开放范围返回完整 200 时，保留 200 语义供下载器清空并重写当前分片。清单闭区间 BYTERANGE、16 字节 AES 密钥、HTTPS 作用域、缺片拒绝和离线解码门禁保持。

新增 `scripts/verify_uav_fragments.py`：本机固定 yt-dlp 2026.10.26 库启动器、真实 Go 中继和 FFmpeg，四并发获取连续十二片，在最后两片各传输一半后断流。修复前观测两个开放式请求到达中继并被拒绝，无法完成；修复后正确 206 续传与完整 200 重发均得到全部 596524 字节，摘要一致，完整封装、解码和十二秒时长门禁通过。永久失败和取消约三秒内结束且无最终媒体；18 项开放/闭合范围、溢出、短/超长正文及密钥范围边界通过。临时 Go 覆盖源已清除。

既有真实应用/worker/FFmpeg 的 UAV core 协议夹具 137 项通过；桥接和下载器在该 core 场景为离线替身，真实下载器证据来自上述独立分片回归。core 首次本机请求遇到 WinError10054，显式将验证进程 urllib 代理设为空后完整通过，未修改产品网络策略。Go vet、全部包编译、Windows 主服务/worker 构建与 Linux ARM64 worker 交叉构建通过；空 Go 单测套件不计行为断言。

汇总、红绿灯证据路径及产物摘要见[修复验证记录](../.trellis/tasks/archive/2026-12/12-13-huangguo-segment-stall/verification.json)。这些结果不代表真实站点或 OCI 运行验收；本轮没有部署容器、重试生产任务或进行生产媒体下载。

## 最新版本 Instabox 部署（2026-12-10 15:42）

源码 `17f608419a4d9684c4c92fc1e3fa37e553cf4f8f` 加明确的部署镜像标签调整，434 份受控输入冻结，三个自有服务统一更新为 `instabox-20261210-17f6084`。本地锁文件全新安装、Vue 严格类型/生产构建、Linux Go vet/包编译与三个程序构建通过；空 Go 单测套件不计行为覆盖。远端核对三份 Dockerfile 和四份插件依赖锁后复用原生产运行层。主应用新镜像移除自身旧静态目录，再复制完整新资源，原镜像保留。

真实生产数据库副本在无网络/无端口候选容器先验 schema10→12，切换前 SQLite 一致性快照、原数据/源码与私有状态备份保留；候选已删除。生产完整性/外键通过，原两个账号、五个会话、73 条媒体、5 个下载、49 个采集任务及个人状态摘要保持，80 份私有配置和原任务状态一致；qB、Jackett、MoviePilot、nginx 四个容器身份保持。主应用 healthy，三个程序实际 SHA256 与冻结产物一致，助手和 JMComic/UAV/local/web 能力可用；qB5.2.4 原凭据认证及 Jackett 认证发现通过。

40 个新前端文件的公网、容器、本地摘要全部一致；真实 HTTPS 来源边界32项、Edge 1440×1000/390×844 登录页及原生同源空请求通过，无浏览器错误或失败请求。冻结 collectionworker 包另编 Linux 专项探针，在实际 Docker collection 网络验证6组私网连接、默认拒绝、代理认证隔离及保留地址策略；只读取真实 NAS 服务 healthz，没有生产任务或媒体写入，临时测试源和拥有的短期容器已清除。这不证明指定 NAS 媒体端点或真实上游下载。

本地上传继续默认关闭；未自动修改任何来源的私网授权。未新建或重试生产下载，未执行生产影片播放或完整回退演练。系统盘最终约0.89GiB、数据盘约11.06GiB可用，未删除旧镜像或执行 prune。所有证据、输入及产物摘要、回退限制见[本次部署总结](../.trellis/tasks/archive/2026-12/12-10-instabox-latest-deploy-1210-r2/summary.md)，历史本地功能回归与本轮目标验证分别记载。

## UAV / JMComic 来源 NAS 私网授权（2026-12-10，本地）

两个固定插件来源增加“允许此插件访问 NAS 私网”，默认关闭且按来源保存。搜索由后台读取授权，预览与已接受任务冻结授权，显式重试保留原意图；普通网页仍使用公网策略。独立认证代理逐连接检查全部 DNS 答案并固定 IP，授权后放行 RFC1918、ULA 与环回合法端口，继续拦截保留、链路本地、元数据（含 `NET_IP_0002`）地址。同步修复黄果私网 IPv6 CDN origin、空 userinfo 校验和 Windows 桥接启动长度；实际 Go bootstrap22474字符。

本机真实应用/worker协议样例：JMComic102项、UAV137项、UAV会话与兼容适配101项；Edge浏览器分别38/85项，覆盖来源保存、类型切换、四宽度双主题、错误和真实读播。真实 HTTP、TLS CONNECT、媒体中继及混合DNS的7组专项重复3轮通过；历史JSON/SHA与公开入口注入边界通过。真实锁定UAV解析器（替代站点传输）、Windows子进程、官方yt-dlp与FFmpeg本机HLS/AES回归通过。core44项、collection27项、Go vet/test、Vue严格类型与生产构建、Windows/Linux amd64主程序和worker构建通过。空保留Go测试套件仅计编译，新增临时测试已执行并删除；本机cgo关闭，未执行race检测。

UAV浏览器首轮在旧播放器CSS类定位处失败，修正验证脚本为当前播放器根节点后，在全新隔离实例完整通过；未把首轮结果当作通过。以上未部署到Instabox，不证明真实站点、Docker DNS或NAS路由；没有生产下载或旧任务自动重试。证据和产物摘要见[本次验证](../.trellis/tasks/archive/2026-12/12-10-plugin-nas-private-network/verification.json)，交付和下一步见[任务总结](../.trellis/tasks/archive/2026-12/12-10-plugin-nas-private-network/summary.md)。

## Instabox 视频播放器版本部署（2026-12-10）

最新提交`2ca7f2204d0280573d30b049b89beb7a2c6db417`的378个受控文件冻结，前端按新锁文件`npm ci`及严格类型/生产构建，主程序Go1.27.4交叉编译Linux/amd64。主应用增量镜像为`instabox-20261210-2ca7f22`，基底系统工具层与59个运行时/未改服务输入逐字节核对；其余六个容器保持原身份，黄果修复执行端保留。真实生产数据库副本先在无网络、无公网端口候选容器启动，schema10及原主要业务状态保留，随后只切换主应用。

生产quick_check=ok、外键错误0，两个账号、五个会话、60条媒体、个人状态及原任务状态保留，60份私有配置字节一致；公网health/status、31个构建文件字节及30个当前入口可达文本资源核对通过，其中包含播放器与mpegts懒加载模块。来源校验32项通过；qB原凭据认证及v5.2.4、Jackett认证发现通过。Go vet/test/build通过，空Go测试套件仅计编译。新构建的30个HTML/JS/CSS与播放器任务最终40项Windows浏览器验收产物摘要一致，另一个文件为favicon；历史验收不计为本次生产视频解码。完整证据及限制见[部署总结](../.trellis/tasks/archive/2026-12/12-10-instabox-latest-deploy-1210/summary.md)。

真实独立Edge浏览器1440×1000、390×844公网登录页可见，无横向溢出、脚本异常或失败请求，原生同源空setup请求返回400参数提示且setupRequired=false。未使用生产账号，不宣称目标播放器解码或真实下载通过。

## Instabox 最新版本部署（2026-12-09）

源码`b7864e87ce4dfd40adb62c8b0f42e7efbdbfda94`的374个冻结文件已用于实际Docker构建，主应用/助手/worker统一为`instabox-20261209-b7864e8`。复用上一版运行时层，四份插件依赖锁和完整Dockerfile配方核对一致；严格Vue类型、生产前端及三个Linux Go程序重新编译成功。生产副本在无网络无端口容器先验schema9→10，再停止三个自有服务备份并切换，隔离容器已删除。

生产schema10、quick_check、外键和两张STRICT合集表通过。两个账号、5个会话、个人状态摘要、57条媒体及原主要业务数量保留，54份私有配置字节一致，原非活动采集操作身份/状态一致。既有UAV视频标题按持久任务修正5条，仅title/updated_at改变，媒体编号和其余字段保持。三个新容器运行且无重启，主应用healthy；MoviePilot/qB/Jackett/nginx容器身份未变，qB原凭据认证及v5.2.4、Jackett认证发现、四类worker能力通过。

公网健康/初始化状态及前端字节检查通过，来源验证32项通过。已有合集/批量/进度Windows浏览器回归不计为本次生产交互；没有提交新下载、删除媒体、重置账号或进行真实站点/容量测试。上一版镜像与切换前完整数据库/源码/私密配置备份保留，未实际执行回退。完整证据、当前入口依赖资源审计与边界见[本次部署记录](../.trellis/tasks/archive/2026-12/12-09-instabox-latest-deploy-1209/summary.md)。

## 2026-12-09 漫画、视频、图片个人合集

新增“我的合集”，按漫画/视频/图片分别创建个人合集，支持改名、删除、分页、搜索加入/移出及详情归属选择；管理员和成员各自隔离。原阅读器和播放器复用，图片切换保留当前合集页。schema10两张STRICT表，计数/封面/成员实时过滤库授权和回收状态，删除合集保留原媒体及个人状态。契约见`.trellis/spec/backend/media-album-contract.md`，完整证据见[任务验证记录](../.trellis/tasks/archive/2026-12/12-09-media-albums/verification.md)。

- 真实隔离接口**34项**、最终Edge浏览器**50项**通过；覆盖三类操作、幂等、多合集、修订冲突、分页、账号隔离、授权与回收恢复、真实重启、schema9迁移、快照和离线改密。浏览器验证四宽度双主题、44px、Escape/焦点、原读播/视频解码、图片前后切换，及真实POST已接受但响应中断后的只读核对；受控503和迟到响应单独标记。页面异常0、进程清理成功，代表原图已回读。
- 最终证据`.runtime/verify/media-albums-browser-20261209T091655837839Z-fcb57c/result.json`，前端集合SHA256 `1f38d8dfa800b86b6b0961968874fe23365966a2e88a6937e8d4290f475b7e11`；接口证据`.runtime/verify/media-albums-20261209T090020034008Z-1199b6/result.json`。同一Go产物原核心52、账号/离线169、快照38、备份存储18、家庭329、回收15项通过；各专项独立计数，路径见任务记录。
- 独立审查统一前后端内部控制字符校验，11项名称边界通过；后端4项临时行为专项覆盖迁移冲突、精确结构和并发容量边界。Go格式/vet/包编译/构建、Vue严格类型/生产构建、AST、空白和Trellis校验通过。临时测试源已清理，清源后Go test只计编译；保留两份可复用合集集成脚本。

首两轮浏览器因统计刷新busy时序及Playwright等待调用错误中止，修正验证器后最终完整通过；失败记录保留，不累计中间31/49项。以上为Windows隔离应用、真实FFmpeg/SQLite和Edge，未运行Docker、Linux/NAS部署、挂载ACL或容量性能验收；5GiB sparse仅证明HTTP偏移。未自动提交、部署或归档，任务保持review。

## Instabox 最新版本部署（2026-12-08）

源码 `91681dc` 已部署为主应用、助手、执行端三份 `instabox-20261208-91681dc` 镜像，包含漫画连续阅读、漫画标题与回收站。schema8→9 在现有数据库隔离副本先验通过，随后生产切换；两个账号、会话、个人状态摘要和原业务数量保留，原非活动采集任务状态一致。公网健康、五个实际前端资源字节、32项来源边界验证通过；qB永久凭据认证及5.2.4版本、Jackett认证发现、JMComic/UAV/local/web能力通过，MoviePilot/qB/Jackett/nginx四容器身份不变。

原全量基础层导出遇到系统盘空间不足；最终复用已验收生产系统/插件依赖层，四份依赖锁核对一致，所有自有程序和前端均从冻结源码重编译。只将一个无容器使用的旧镜像完整导出到数据盘后移除Docker引用，直接回退镜像保留；并非干净基础层全量构建。详细身份、备份、回退及边界见[本次部署验收](../.trellis/tasks/archive/2026-12/12-08-instabox-latest-deploy/summary.md)。本次没有新增下载或执行媒体删除，既有媒体仍只读。

## Instabox 实际 Docker 部署（2026-12-07）

MoviePilot固定3.2.8组件已通过50项目标部署检查，用户自行初始化并保存来源API连接。后续资源搜索故障修复已实际构建并只更新主应用，保留其余6容器及账号/来源/业务数量，公网健康为ok。外部API等待覆盖RSS的8/12秒限制并共享原45秒总预算；真实取消、超时和固定版本无资源响应分别给安全中文提示。

本地慢网络回归88项、最终完整外部工作流88项、独立core44项通过；前两份重叠不累加。生产适配器使用已保存连接重新Probe并搜索《超凡蜘蛛侠2》（2014），11秒后得到准确无资源提示；MoviePilot日志报告站点用户未认证/无有效站点。没有提交下载、整理或入库。浏览器自动化无法可靠识别Chrome当前URL而停止，未宣称真实点击验收。完整证据与限制见 [MoviePilot验证记录](../.trellis/tasks/archive/2026-12/12-07-remote-moviepilot/verification.md)。

已在用户指定的远端 Linux amd64 Docker 主机部署主应用、私有引擎助手和采集执行端。源码、应用数据、默认媒体、引擎状态、采集产物与秘密目录均位于 /data/home/software/nas；实际业务挂载使用该目录下的 bind，不导入本机数据库。维护与挂载说明见 [Instabox 部署](instabox-deployment.md)。

| 实际检查 | 结果与范围 |
| --- | --- |
| 目标 Docker 构建 | 三个镜像实际构建成功，包含 Vue 严格类型/生产构建与 Linux Go 编译 |
| 运行与映射 | 更新后 62 项只读检查通过：三个服务运行、无异常重启、主应用 healthy、目录/只读边界/端口/恢复策略、显式公网来源、助手与四组件入口 |
| 采集执行端 | 经真实令牌认证的生产 /v1/capabilities 报告 local、web、jmcomic 2.7.12、uav 3.8.4 可用；未配置 rclone 远程来源 |
| 数据库 | 现有 SQLite 只读 quick_check 为 ok、schema8、users=0；首次管理员由用户自行创建 |
| HTTPS 公网与浏览器 | 真实 Edge 158、1440×1000 和 390×844；健康接口、首次设置页面和静态资源正常；原生 fetch 的空 setup JSON 返回 400 用户名参数错误；无 pageerror 或失败静态资源 |
| 公网写请求边界 | 实际 HTTPS 入口 15 场景、32 断言通过：同源进入参数校验，外站/错误协议端口/非法或空来源/伪造代理头返回 403，无 Cookie 写入且 setup 状态不变 |
| 本机工程检查 | Go vet、构建、全包 go test 通过；临时来源行为检查 61 项、独立语法检查 3 项、真实隔离来源验证 32 项、原五媒体核心回归 44 项通过；临时单测已删除，最终无保留单元测试的 go test 仅计包编译 |

目标构建暴露并修正两项镜像问题：采集 Go 构建遗漏内部包；虚拟环境 Python 符号链接经工具规范化后脱离依赖环境。Dockerfile 现复制完整 internal 源码闭包，并以 --copies 创建独立解释器。固定桥接直接运行只用于诊断，最终以未改动的生产执行端实际能力接口验收。可复用约束已回写 collection-contract。

随后用户实际提交 setup 暴露了此前 GET/页面验证遗漏的代理边界：平台把 Host 改为 `NET_IP_0001:NET_PORT_0002`，原后端直接比较 NET_HOST_0030 造成误拦截。新增严格 `NAS_PUBLIC_ORIGIN` 并通过 Compose 显式指定 HTTPS 入口，不自动信任代理头，跨站保护保留。修复后重建并替换主应用，助手及执行端保持原容器，原镜像保留 `instabox-20261207-before-origin` 回退标记。行为约束已写入 runtime-contract 与 API 文档。

脱敏目标证据见 [deployment-evidence.json](../.trellis/tasks/archive/2026-12/12-07-remote-docker-deploy/deployment-evidence.json)，公网来源边界见 [public-origin-evidence.json](../.trellis/tasks/archive/2026-12/12-07-remote-docker-deploy/public-origin-evidence.json)，真实浏览器见 [public-browser-evidence.json](../.trellis/tasks/archive/2026-12/12-07-remote-docker-deploy/public-browser-evidence.json)。本次没有创建管理员、配置真实站点、安装动态 BT/外部资源实例或执行载荷下载；容器/依赖就绪不代表实际站点、账号授权、BT 传输或大影片性能验收。此前各章节的“未部署”表述保留其历史环境含义。

## Instabox BT 初始化补充验收（2026-12-07）

在上节部署交付后，用户已自行创建管理员，并明确接受 qBittorrent 首次使用告知。本轮通过既有私有助手初始化固定摘要 qBittorrent 5.2.4-1 与 Jackett v0.24.3065-ls36；原任务 `7309cf4ae06aa063c1320be98bc1c204` 最终 completed、revision35，qB attempt1、Jackett attempt2。

- 远端 **54 项检查通过**：实际镜像摘要/归属/网络/安全选项/映射与端口、永久凭据真实登录（HTTP204和有效会话）、v5.2.4版本、主应用生产适配器接入日志及持久身份、Jackett认证发现、目录权限、健康与数据库保留。主应用、执行端、nginx和两引擎均保持原容器；仅助手因必要修复而更新。证据：[bt-verification.json](../.trellis/tasks/archive/2026-12/12-07-remote-bt-initialize/bt-verification.json)。
- 首次 Jackett 超时原因是助手将32字符密钥错误限制为hex，认证HTTP接口本身正常。按固定上游实际字符集改为32位ASCII字母数字；现有密钥和配置未重置。保留[首次失败](../.trellis/tasks/archive/2026-12/12-07-remote-bt-initialize/bt-first-attempt.json)，修复后只重试失败步骤。
- 真实文件读取临时行为测试：Windows 28通过、2符号链接能力skip；相同测试在WSL Linux执行30子场景全过。helper vet/构建/gofmt/diff、清理后包编译及独立复核通过；新增单测源码已删除。详见[行为证据](../.trellis/tasks/archive/2026-12/12-07-remote-bt-initialize/research/key-validation.md)与[复核](../.trellis/tasks/archive/2026-12/12-07-remote-bt-initialize/research/quality-review.md)。本次未改前端，未重复网页或五媒体全套回归。

当前数据库 schema8、users=1、admins=1、downloads=0、quick_check=ok，公网 setupRequired=false；本轮未创建、重置或登录主应用管理员。Jackett 已安装但配置站点为0，搜索仍为 `configuration_required`；须通过[部署说明中的 SSH 隧道](instabox-deployment.md)配置自己的站点并同步来源。未执行关键词搜索、真实Peer传输、载荷下载或大影片性能验收。

## 统一能力设置与五项自动化（2026-12-02）

完成统一能力设置、按账号与来源记住入库目标、持久“需要处理”入口、SxxExx订阅模板和外部成品自动入库。新增schema8持久域，继续使用原下载、发布、只读登记、实际扫描与权限门禁。用法见[获取与自动化](automation.md)，逐项来源、精确产物和保留的失败记录见[本轮验收](../.trellis/tasks/archive/2026-12/12-02-usability-automation/research/final-validation.md)。

| 实际验证 | 结果与范围 |
| --- | --- |
| 自动化完整专项 | **53项通过**；真实7→8、目标/CAS/重放、稳定发现/重启去重/授权隔离、异常恢复、订阅实际入库、已有库绑定、快照及离线维护 |
| 最后修正的定向回归 | **6项通过**；直接BT已有库接受即清除建库授权、同冻结目标实际入库、删库失效；主程序SHA与最终重建一致 |
| 网页 | **51项通过**＝真实应用/浏览器46＋受控界面3＋产物身份2；四宽度、双主题、键盘、真实映射入库/目标建议/异常恢复、跨标签页退出和成员拒绝 |
| 原生设置 / 下载 | **19项 / 42项通过**；真实桌面保存和应用/重启、私密配置、受控连接检测；下载发布/实际扫描/丢失响应恢复及重启去重 |
| 共享能力回归 | 采集27、家庭329、备份存储18、快照38、基础媒体52项通过；基础媒体含本机真实FFmpeg/ffprobe及5GiB稀疏HTTP偏移 |
| 工程检查 | 最终Go vet/包编译、Windows三入口构建通过；前端严格类型/Vite构建、Python AST/gofmt/diff和Trellis上下文通过；Linux amd64/arm64主服务/worker四份交叉构建通过 |

各轮保留独立产物身份。53项专项、网页、原生设置和下载回归先于最后一处目标偏好归一化；该修正以最终同SHA主程序的6项定向回归验收，未冒充全套相同产物重跑。临时Go测试源码已执行后清除，最终无测试文件的 `go test` 只计编译。详细修复和可复用规则已回写相关spec。

本机使用真实Windows应用/Edge/文件系统与受控RSS、qB、Torznab协议。稳定大小/mtime只用于明确约定的成品目录，默认60秒且至少两次成功观察；默认不补抓历史成品。真实NAS挂载权限、外部生产服务、Peer传输及Linux/Docker/ARM运行仍需目标环境验收，交叉编译不作为运行证明。本次没有执行部署、提交或任务归档。

## UAV 搜索、会话认证与线路完整整合（2026-12-01）

五站搜索与单视频链接、20个上游兼容链接适配器已接入原收集任务和视频入库；可选择匿名、保存的精确域名浏览器会话或自动模式，以及镜像、SupJav七条播放线路和画质。手动选择失败不替换，已接受任务冻结会话与选项，来源编辑或重启不改变重试意图。认证指 `cf_clearance` 与匹配 User-Agent，没有账号密码登录接口。使用见 [UAV说明](uav.md)，版本矩阵与完整本地证据见[最终验证记录](../.trellis/tasks/archive/2026-12/12-01-uav-full-integration/research/final-validation.md)，独立复核见[质量记录](../.trellis/tasks/archive/2026-12/12-01-uav-full-integration/research/quality-review.md)。

| 实际检查 | 结果与范围 |
| --- | --- |
| 新增整合 | **95项通过**；真实应用/worker/FFmpeg/发布/扫描/Range，替代站点协议；会话保留/替换/清空、20站链接、冻结重试、严格选择和秘密隔离 |
| 原有回归 | 最终程序UAV **109**、基础媒体 **44**、采集 **27项通过**；JMComic **73项**在最后桥接传输修复前通过，之后未改漫画/共享后端路径 |
| 浏览器 | **85项通过**、21张截图；四宽度/双主题、会话生命周期、迟到响应/固定UUID、真实任务入库及播放器，使用协议夹具和专项受控UI响应 |
| 实际固定包与原生下载 | 五站搜索/解析、20兼容解析、认证搜索10/解析10/拒绝10、镜像5/手动线路10/画质12通过；Requests实际PreparedRequest5及curl jar5、恢复/投毒拒绝各2通过；真实yt-dlp/FFmpeg普通TS和AES128成功，缺片/不支持清单失败 |
| 工程质量 | Go vet/包编译、Vue严格类型/Vite构建、Python AST/gofmt/diff通过；Windows真实worker能力探针通过；Linux amd64/arm64四份交叉构建通过 |

临时Go行为测试已执行后删除，保留证据和长期集成验证器；无测试文件的最终 `go test` 仅计编译。修复了Go正则初始化panic、Windows过长Python命令行、会话首行丢失和父域Cookie自动泄露/外域投毒；没有降低媒体发布门禁。最终源码22份与二进制六份摘要一致，精确路径和失败记录见最终报告。

认证测试使用假会话与替代站点传输，真实固定包/真实下载器和协议回归分开计数。未执行真实公网站点、真实用户会话、Docker/Linux运行或目标NAS验收；需要在实际网络、挂载和权限环境单独确认。任务保留review，未自动提交或归档。

## 家庭共享与多用户隔离（2026-11-30）

管理员在「设置 → 家庭共享」创建、编辑、停用账号，设置 `admin/viewer` 和显式媒体库授权，或重置密码。只读成员可以消费授权内容及维护自己的收藏、标签和进度，保留本人改密与会话管理。服务端默认拒绝成员管理路由，所有内容和衍生资源检查库权限；网页按角色提供导航，换号清理旧状态。使用见[账号说明](accounts.md)，接口见[API](api.md)，详细产物和证据见[最终验证记录](../.trellis/tasks/archive/2026-12/11-30-family-sharing/research/final-validation.md)，独立审阅见[质量记录](../.trellis/tasks/archive/2026-12/11-30-family-sharing/research/quality.md)。

所有后端最终回归使用同一 Windows 程序 `.runtime/bin/nas-family.exe`，21,748,736 字节，SHA-256 为 `fb9b5bca7eb4fa0f9f830e25dbec3adf0cbbce07e7a5c6b5473c1b2df7a08eb8`。

| 本轮实际检查 | 结果与范围 |
| --- | --- |
| 家庭共享真实 HTTP/SQLite | **329 项**：真实 schema6→7、原账号/会话/状态保留，两名成员隔离，空授权、全路由/直链/HEAD/Range、管理拒绝、撤权/停用/角色/重置、重启、快照、多用户离线找回 |
| 既有账号与离线维护 | **169 项**＝在线83＋离线86；真实历史5/6维护、当前7、多用户主管理员找回、Windows Console/ACL、版本漂移和取消 |
| 备份存储迁移与备份 HTTP | **18＋38 项**；当前schema7/17张核心表、原业务列与序列、外键、并发一致性、正常退出和慢流租约 |
| 基础媒体 core | **44 项**；真实本机 FFmpeg/ffprobe、五媒体、认证、个人状态及快照；未启用5GiB稀疏检查 |
| 家庭共享真实浏览器 | **80 项**＝真实应用/浏览器71＋受控界面7＋资产身份2；四独立上下文、真实跨标签页，创建/授权/停用/恢复/重置、无授权空态、四宽度、双主题与换号边界 |
| 原账号安全浏览器 | **138 项**＝真实应用/浏览器122＋受控界面14＋资产身份2；本人会话/改密、表单、键盘/弹窗/Escape/焦点、四宽度双主题及秘密检查 |
| 静态与构建 | Go vet、Go test、gofmt、Vue严格类型检查与Vite构建通过；37个验证脚本AST通过；Linux amd64/arm64交叉构建通过 |

后端四组共 **554 项**，另有 core44；不重复计入旧产物、失败运行或浏览器受控断言。两个浏览器结果均绑定最终前端资产集合 SHA-256 `1d3aaabfcee68fcd6a0c4054b3d5d10766a4b57da21ee68e883846864d84eb2d`，验收前后摘要一致，清理无失败。家庭共享375px浅色、1440px深色和账号移动端弹窗截图已人工查看；自动几何覆盖375/768/1024/1440。core运行早于最终网页构建，其网页摘要不同，仅作为后端基础媒体证据。

schema7迁移移除历史 `users CHECK(id=1)`，保留既有ID、摘要、会话和个人状态，增加角色/停用与授权表；离线找回明确支持5/6/7，当前版本只重置启用的主管理员ID1，保留其他成员。账号、角色、授权、启停或密码变更撤销目标全部旧会话。已准入媒体流可完成，后续请求和Range重新鉴权。共享浏览器绑定头只是公开账号绑定，不能替代真实Cookie。

本轮保存了首次触控尺寸与成员管理哈希失败，并修复实际界面；旧退出请求迟到清空新会话的问题经独立审阅修复并受控复验。另两次小屏检查读取到了视口调整前的首帧几何，稳定截图正常；验证器等待两帧后同样严格检查无溢出，最终80项通过。历史失败仍为失败，不改写结果。详情及精确路径见最终验证记录。

Go空测试套件只计编译，另有3项已执行的临时Go行为测试，源码按项目要求删除；长期集成脚本保留。旧401、进度和退出迟到响应使用route控制，只计界面边界，不冒充真实服务成功/失败。Linux/Docker/ARM执行、实体NAS挂载/权限/升级、性能和磁盘故障仍待目标环境验收。没有自动提交、归档、打发行包或替换用户安装目录。

## Windows JMComic 与 UAV 启用策略一致（2026-11-27）

Windows x64 原生托管模式明确开启 JMComic、且未指定自定义 Python 时，与 UAV 一样优先复用有效随包/profile 依赖，缺失时自动准备固定材料、在最终目录真实探针成功后原子发布，并受控载入。漫画有独立解释器和库存，仅开启漫画不安装视频工具。双插件按漫画→视频准备，普通失败互不阻断，本轮最多统一载入一次。使用见 [Windows 漫画说明](jmcomic-windows.md)，完整命令、产物摘要及边界见[主线证据](../.trellis/tasks/archive/2026-12/11-27-jmcomic-enable-runtime/research/final-validation.md)，审查见[质量记录](../.trellis/tasks/archive/2026-12/11-27-jmcomic-enable-runtime/research/quality-review.md)。

- 最终程序真实联网/离线验收 **7 组通过**；只读程序 ACL、中文空格 profile、异 CWD、System32-only PATH、污染 Python 环境下，漫画九份材料、真实 JMComic 2.7.12 worker、认证 API 和图像/AES/CA 探针通过。单漫画准备 28.167 秒，双插件 108.820 秒；双插件仅一次自动载入，离线全部 SHA/mtime/current 原字节不变。
- false/disabled/external/错误显式 Python 零初始化；下载失败保留基础媒体 ready、无半成品和无限重试；主动重检、实际下载中停用/退出清理、无迟到激活与映像释放通过。最终程序 UAV 自动准备 **7 组**回归通过，含真实 H.264 编码、ffprobe 1.0 秒及解码。
- 最终程序 `.env` **11 项**、主桌面生命周期、真实托盘与 10 尺寸图标检查通过；两次退出 0.412/0.096 秒，EXE 即时独占访问、原位替换、5 GiB 稀疏慢流中断与账号配置保留通过。
- 本轮完整双插件真实私有运行时矩阵 **25 项通过**，实际观察漫画 26 个、视频 25 个原生映像；双向部分失败隔离、显式解释器优先级、真实 IPC、worker 异常恢复、启动取消/父强杀、嵌套 Job 回收、独立哨兵保留、映像替换和同 profile 立即重启通过。
- 共享引擎真实缓存还原漫画 **620 文件**、视频 **791 文件**并在最终位置真实探测，失败/取消保留旧选择、CRC/来源/ZIP/路径等针对性测试通过；桌面 **11 组**行为测试通过。审查修复主服务退出结果待处理时的过期自动激活。新增临时单元测试源码已删除，CGO 禁用导致 race detector 未执行，不计为通过。
- Go vet/test、格式与 Python AST、Vue 类型检查通过；空 Go 套件仅计编译。两套资源逐字节确定性核对通过，UAV 原配方与资源兼容；Linux amd64/arm64 core+worker 共 4 次交叉构建通过，未在 Linux 执行。
- 发布边界 **131 项**和最终 ZIP **24 文件**校验通过；交付归档的三个 EXE 与受测候选逐字节一致，十二份文档及配置示例与当前源码一致。仍为带内嵌网页的开发验证包，首次准备需要网络；本轮未重新构建既有 `web/dist`。

本机证据不替代干净 Windows 普通用户、真实漫画/视频站点、Linux/Docker/ARM 运行时或正式分发的许可/对应源码人工审查。未自动提交、归档或改动现有安装目录；升级保留 `.env` 与 `qiku-data`。

## Windows UAV 开启后自动初始化（2026-11-27）

Windows x64 原生托管模式明确开启 UAV、且未指定自定义 Python 时，缺少依赖会在基础媒体就绪后后台准备固定 Python、UAV、yt-dlp 与 FFmpeg。优先复用有效随包/profile依赖，完整库存和最终位置真实 worker 探针通过后才原子发布，再串行短暂重启载入。使用见[Windows视频说明](uav-windows.md)，实际命令、产物摘要和边界见[主线验证](../.trellis/tasks/archive/2026-12/11-27-windows-uav-auto-init/research/final-validation.md)，独立检查见[质量审查](../.trellis/tasks/archive/2026-12/11-27-windows-uav-auto-init/research/quality-review.md)。

- 最终带内嵌网页的开发包，实际仅复制两个EXE到只读程序目录，在中文空格profile、异cwd、System32-only PATH及污染Python环境下完成 **7组**长期脚本验收。20份真实固定物料联网还原，实际UAV能力ready；整轮102.676秒，成功联网准备65.732秒。随后真实H.264编码、ffprobe时长1.0秒及解码通过，退出全部原生映像可独占访问。
- 错误代理下载失败仍保持媒体ready，无半成品、无无限重试；停用和退出等待取消清理，无迟到激活。false/disabled/external/错误显式Python均零初始化。断网重启复用原代次，所有文件摘要、mtime和current原字节完全不变。
- 修复集成发现的Windows原生DLL路径问题：旧stage真实探针通过不代表改名后的路径可加载。固定物料在本机251–260个UTF-16单元失败；最终目录缩短为`gen-<32hex>`、预算248单元，并在最终位置探测后发布。独立完整Initialize故障/取消注入确认旧选择保留、候选精确清理，见[根因记录](../.trellis/tasks/archive/2026-12/11-27-windows-uav-auto-init/research/native-path-analysis.md)。
- 最终包.env配置 **11项**通过；主桌面生命周期、内嵌网页、真实托盘及10尺寸图标检查通过，退出0.081秒/0.027秒，含5GiB稀疏慢流中断、原位替换和配置账号保留。原生运行时和桌面针对性临时行为测试均有独立证据，新增临时Go测试源码已删除；空`go test ./...`只计编译检查。
- 最终包双插件真实私有运行时矩阵 **25项**通过，观察漫画26个、视频25个原生映像；只读ACL、自定义解释器优先级、双向部分失败隔离、IPC启停/重检、父强杀、启动取消、嵌套Job回收、独立哨兵保留、映像替换及同profile立即重启均通过。
- 最终Go vet/test、Windows包构建、Linux amd64/arm64 core+worker共4次交叉构建、5个Python脚本AST和资源逐字节`--check`通过。发布边界 **131项**及最终ZIP **24文件**校验通过；开发包保留原发行身份，首次初始化需要网络。

本机与短视频样本不替代干净Windows普通用户、真实视频站点下载、Linux/Docker/ARM运行时或正式发行的许可/对应源码人工审查。本轮未修改现有安装目录、全局环境、系统Python或用户数据；新功能需切换到新程序后生效。

## Windows 原生 BT 搜索与下载（2026-11-26）

原生桌面新增独立 `bt.json`，持久连接已有 qBittorrent 与 Jackett／Prowlarr；修复 Windows 引擎盘符、大小写、反斜杠与尾分隔符等价比较，以及 PowerShell UTF-8 BOM、Windows 非法种子文件名。搜索结果继续经过原文件选择、完成发布和五媒体入库门禁。使用方法见 [Windows BT 说明](bt-windows.md)，详细证据见[后端验证](../.trellis/tasks/archive/2026-11/11-26-bt-windows-native/research/backend-validation.md)、[独立配置复核](../.trellis/tasks/archive/2026-11/11-26-bt-windows-native/research/quality-review.md)及[主线验证](../.trellis/tasks/archive/2026-11/11-26-bt-windows-native/research/final-validation.md)。

- 真实 Windows 桌面 EXE 配合受控 Torznab／qB 完成 **12 项**端到端断言：中文空格 profile、独立启动目录、BOM、profile 相对私密文件、搜索转种子、先选集后传输、移动发布、原字节读取、重启幂等、独立停用与历史访问；退出不停止外接服务，日志不泄露凭据或私密地址。最后 null／非法 UTF-8 修复后已重建并复跑。
- Windows 引擎路径完整下载 **36 项**通过；最终代码 POSIX 映射完整下载 **42 项**通过，后者含新增六类非法文件名负例。两轮覆盖五媒体、v1/v2/hybrid、丢失添加响应恢复、拒绝外部任务、移除保留载荷与发布门禁。搜种 **43 项**、引擎接入 **35 项**通过；受控服务不等同真实 Peer。
- 独立临时 Go 配置矩阵包含 **64 项行为条件检查**（6 个测试函数、29 个无效 JSON 子例，35 个 Go PASS 条目），验证严格字段、null／非法 UTF-8、64 KiB 原始字节预算、BOM、模式独立性、环境及旧开关优先级、profile 路径。临时 Go 测试源码已删除；最终空 `go test ./...` 只作为编译证据。
- 基础媒体 core **52 项**通过，含真实本机 FFmpeg／ffprobe、五媒体、鉴权、个人状态、数据库快照与 5 GiB 稀疏 HTTP 偏移；稀疏文件不代表真实大视频解码性能。原桌面 **17 类**生命周期回归通过，含真实控制 IPC、退出释放、中文空格及原账号恢复。
- 引擎说明在真实隔离应用与本机 Chromium 上完成 **33 项**浏览器检查：375／768／1024／1440 宽、深浅主题，无页面／弹窗／说明横向溢出，Tab 焦点、Escape 关闭与焦点恢复正常；另人工查看手机浅色和桌面深色截图。
- Go vet、Vue 严格类型及 Vite 构建通过；最终源码 Linux amd64／arm64 交叉编译通过，未在 Linux 执行。发布边界自测 **131 项**通过。真实 Windows 开发归档 **23 文件**校验通过，BT／来源样例和四份相关说明实际随包；直接从包中取出的 GUI 桌面 EXE 再次通过 BT **12 项**。开发包未附 FFmpeg 和第三方 BT 引擎，不是完整离线发行版。全部本地构建、测试与新浏览器进程均从项目环境包装器启动，缓存和临时目录限定在 `.runtime/`。

本轮没有自动安装或接管 Windows 第三方引擎，没有执行 Docker／WSL。公网索引器、真实 qB Peer 传输、干净 Windows 普通用户、Linux 容器及实体 NAS 仍待单独验收；未将协议样本、编译或开发包等同这些结果。

## Windows 原生 UAV 五站运行与分发（2026-11-26）

新增 UAV 独立 embedded Python、`--check-uav`、桌面单 worker 多插件能力、固定下载器材料装配及 release schema 3；Jable、MissAV、Hanime1、黄果和 SupJav 沿用原搜索、发布和播放流程。使用与排错见 [Windows 原生视频](uav-windows.md)，构建材料见 [发布流程](release.md)，详细本机证据见[实施验证记录](../.trellis/tasks/archive/2026-11/11-26-uav-windows-native/research/implementation-validation.md)与[独立复核记录](../.trellis/tasks/archive/2026-11/11-26-uav-windows-native/research/quality-review.md)。

- 实际离线装配 Windows x64 CPython **3.14.4**、UAV **3.8.4** 固定源码，784 份运行时/许可文件。UAV Python/Go 交叉校验及真实 embedded probe **70 项**通过，含五站模块、AES、CA、空 PATH、污染 Python 环境与中文空格迁移；共享辅助改动后原 JMComic 真实运行时回归 **49 项**通过。
- 真正私有 Python、固定官方 **yt-dlp.exe 2026.10.26** 和本机真实 FFmpeg 完成离线解析/HLS：五站搜索与解析、SupJav 七类 provider/十项回退，有限 HLS 与 AES-128 均成功解码；缺片、不支持的加密按预期失败，无 FFmpeg 网络回退。站点传输使用受控样例，未证明公网可用。
- 最终候选主服务/worker 完成 UAV **102** 项协议、core **44**、collection **27** 项回归；本轮原 JMComic 协议 **66** 项通过。协议 fixture 与上条真实依赖验证分开记录。原生桌面 **17 类**及真实托盘十尺寸图标、退出后即时文件释放检查通过。
- 真实私有运行时的 JMComic-only **14 项**、UAV-only **20 项**、双插件组合 **24 项**桌面矩阵通过，组合实际观察漫画 26 个、视频 25 个原生映像；含只读 ACL、双向部分故障隔离、取消/父强杀、嵌套 Job、独立哨兵保留、映像替换和同 profile 重启。矩阵与最终候选的154份生产输入一致，构建选项与摘要差异有记录，详见[桌面验证](../.trellis/tasks/archive/2026-11/11-26-uav-windows-native/research/worker-desktop-validation.md)。
- 独立复核修复下载器版本门槛及旧 schema 1/2 合法工具包兼容。发布边界自测 **131 项**、下载器材料自测 **36 项**通过；真实 UAV 785 成员专项归档正例及三类重算摘要负例通过。真实基础开发包构建并通过17文件归档核验，明确缺工具和可选插件，未作为完整视频包。
- 全仓 Go vet/包编译、Windows 三入口、Vue 严格类型与 Vite 构建通过；PowerShell 5.1/7 实际解析及中文空格参数透传通过。Linux amd64/arm64 为交叉编译证据，未在 Linux 执行。临时单元测试源码已清除，保留可重复集成脚本；空 Go 测试集只计编译。

本轮尚未取得干净 Windows 11 普通用户、真实公网站点、Docker、ARM64 运行或实体 NAS 验收；完整下载器对应源码与组件材料仍需维护者实际准备并人工审核。机器材料校验不代替该审核，本次未生成虚假声明、提交、发布或部署。

## Windows 原生 JMComic 运行与分发（2026-11-26）

实现随包私有 Python、桌面托管 worker、`disabled|managed|external` 三模式、桌面配置 v1→v2 原字节备份迁移、私有控制管道、Windows Job 所有权和故障降级；原搜索、选章、批量、发布、阅读及数据库 schema 6 保持原契约。使用与故障处理见 [Windows 原生漫画说明](jmcomic-windows.md)，详细结果见[主线验收报告](../.trellis/tasks/archive/2026-11/11-26-jmcomic-windows-native/research/final-validation.md)。

- 真实装配 Windows x64 CPython **3.14.4**、JMComic **2.7.12**；运行时 620 份成员、50,123,069 字节，包含本机扩展、标准库、CA、元数据和许可。Python／实际 Go 加载器的完整性及污染环境交叉验证 **49 项**通过；禁用网络入口的缓存重建清单一致。真实私有解释器执行固定桥接离线套件 **22 个检查点**通过，网络调用为 0，不代表真实站点搜索下载。
- 最终统一候选位于 `.runtime/verify/jmwindows-final-20261126-2/`，19 条命令全部退出 0；由同一实际发行包解压的应用／worker 完成原漫画 **66**、高级漫画 **144**、UAV **102** 项协议回归，以及核心媒体 **44**、资源收集 **27**、发行边界自检 **91** 项。上游使用协议 fixture；媒体检查使用真实 FFmpeg 和生成样本，其余未选择的 baseline 组不计通过。
- 同批原桌面 **17 类**、托管 worker **20 项**、托管桌面 **14 组**通过。实际 PSAPI 观察 **26 个**已加载私有 Python／Pillow／curl／AES／SSL 映像，覆盖启动取消、父强杀、嵌套 Job、独立哨兵保留、映像独占／改名／原位覆盖、同 profile 重启及 worker 故障期间媒体健康／主动重检。真实依赖生命周期 fixture 不等于真实公网下载中断。
- 实际生成并严格校验 Windows amd64 含漫画运行时的 **636 文件开发包**；可审阅程序目录为 `.runtime/bin/jmwindows-final-20261126-2/`。全仓 Go vet／包编译、gofmt、Python AST／类型注解检查、Vue 严格类型与生产构建通过；发布 PowerShell 在 5.1 和 7.6.4 实际解析通过。Linux amd64／arm64 主服务和 worker 共四份交叉构建通过，未执行。独立复核另完成失败退出中文日志定点行为回归 30 次，临时测试源码已删除；清源后的 Go 空测试集只计编译。
- `artifacts.json` 保存最终归档与七份二进制身份；`final-audit.json` 回读为 passed，169 份发行构建输入无漂移，摘要一致，新增临时 Go 测试、行尾空白和确切最终产物活进程均为空。第一候选因与独立审查修复重叠而触发源码漂移拒绝，完整保留失败证据，未混入最终通过结果。

本轮来自现有 Windows x64 开发机，未取得干净 Windows 11 普通用户、ARM64、真实公网站点、Docker、Linux 执行或物理 NAS 验收。当前包使用 `--development-without-tools`，未纳入 FFmpeg 完整发行材料，不能称完整离线媒体发行版。任务进入 review，未自动提交、部署或归档，未操作用户实例或全局环境。

## 收集任务恢复与 JMComic 详情验证（2026-12-11）

- 使用最终源码构建的主服务和 worker，`scripts/verify_jmcomic.py` 的真实应用与 worker 集成验证 **106 项通过**：覆盖已取消 JMComic 任务沿用原操作编号恢复、详情漫画编号、恢复后再次取消及既有发布/隔离行为。上游由固定协议样例提供，未访问真实漫画站点；结果：`.runtime/verify/jmcomic-20261211T004918350585Z-adc3ce/result.json`。
- 同一最终构建的 `scripts/verify_jmcomic_browser.py` **47 项通过**：详情显示漫画编号；原操作重试耗尽后显示执行端提示，可在详情打开同来源、同编号的预览并主动确认；保留四种视口、明暗主题、弹窗与阅读回归。真实应用和 worker 使用固定上游协议样例；未执行真实站点搜索或下载。浏览器无未处理异常；证据：`.runtime/verify/jmcomic-20261211T004657959589Z-4d7b56/browser-084717/result.json`。
- `go vet ./...`、`go test ./...`、Go 主服务/worker 最终构建、Vue 严格 typecheck 与 Vite 生产构建通过。取消的本地只读登记任务会重新校验冻结文件后继续入库；此分支已由状态流检查，未作为本轮独立的端到端场景执行。没有目标 NAS 或真实来源验收。

## JMComic 漫画插件验证（2026-11-25）

新增固定的可选 `jmcomic` 来源，复用原资源收集任务、发布、漫画库扫描和阅读，不改变 schema 6。本轮没有执行真实漫画站点搜索或下载，没有运行 Docker 或连接真实 NAS。

- `scripts/verify_jmcomic.py` 使用真实 Go 主服务与 worker、明确的上游协议样例，**66 项断言全部通过**。覆盖鉴权／同源、分页／空／错、参数白名单、元数据预览、固定漫画分类、稳定请求重试、两章四图发布入库及鉴权阅读、不完整／非图片产物隔离、失败重试、实际获取中的取消、重启、旧本地收集兼容、禁用／缺依赖／离线降级。协议样例没有执行真实 Python 桥接。
- 真实安装 `jmcomic==2.7.12` 及固定依赖，`pip check` 通过；`scripts/verify_jmcomic_bridge.py` 保留实际选项、API 搜索逻辑、下载器及图像转换，只替换域名发现、外部元数据、搜索响应和图片传输。**11 个离线检查点通过**，包括分页、数字搜索重定向、两章四图的 3 JPEG／1 GIF 解码、部分失败、文件数／字节预算拒绝、脱敏协议与显式代理绑定；真实网络调用为 0。真实 Go worker 使用真实虚拟环境和脱敏子进程环境完成探测，能力返回 `available=true,version=2.7.12`。
- 独立传输补验使用真实 curl-cffi、生产 `runTool` 环境及认证公网代理：随机端口 HTTP／HTTPS 哨兵请求被端口白名单拒绝，哨兵连接数为 0；标准 NET_PORT_0006／NET_PORT_0010 环回请求被 IP 策略拒绝，另有 6 项 `publicDial` 私网地址拒绝断言通过。随机端口哨兵本身不作为单独的 IP 拒绝证据。没有公网请求；证据在 `.runtime/verify/jmcomic-real-proxy-20261125T012540798742400/report.json`，临时测试和自有代理／哨兵／子进程均已清理。
- `scripts/verify_jmcomic_browser.py` **38 项断言通过**：375／768／1024／1440 px、明暗主题、内边距和无横向溢出、Escape焦点恢复、来源类型切换清理、分页／空／错、编号变更清除预览、固定漫画目标、任务跳转、实际入库图片阅读翻页。迟到搜索隔离通过；第1000页、长文本、过期和未知提交重试使用明确标注的 UI 可控响应，不能当作后端证据。浏览器无未处理页面异常。
- 独立 Trellis 复核修复来源表单隐藏字段残留、第1000页越界导航、布尔配置范围不符，并通过输入边界、历史 JSON 字节快照和身份摘要绑定三组临时行为回归。生成的临时单元测试已清除；保留可重复的集成脚本。最终空套件 `go test ./...` 只计编译。
- Go vet、包编译、Windows 主服务与 worker 构建、Vue 严格 typecheck 和 Vite 生产构建通过；无 CGO 的 Linux amd64／arm64 主服务与 worker 交叉编译通过。Linux CPython 3.11 两种架构的依赖 wheel 解析与完整哈希下载通过，未在 Linux 运行依赖或二进制。最终 Windows 二进制的原回归 **core 52／collection 27／release 83 项**全部通过；core 包含 5 GiB 稀疏文件的偏移协议检查，不能代表真实性能。结果清单在 `.runtime/verify/baseline-20261125T011700441856Z-12dba1/run-manifest.json`。初次基线因缺少显式 FFmpeg 路径被标记 blocked，补齐参数后重新执行，没有把该次阻塞当作通过。

使用与启用步骤见 [JMComic 部署说明](jmcomic.md)。依赖与桥接证据、独立审查及浏览器复现见[后端验证](../.trellis/tasks/archive/2026-11/11-25-jmcomic-plugin/research/backend-validation.md)、[质量报告](../.trellis/tasks/archive/2026-11/11-25-jmcomic-plugin/research/quality-check.md)和[页面验收](../.trellis/tasks/archive/2026-11/11-25-jmcomic-plugin/research/browser-validation.md)。真实站点可访问性、接口变化、Docker 镜像构建／启动、NAS 权限与存储网络仍待目标环境验收。隔离浏览器与样例服务已关闭，不自动提交或归档。

## 搜种扩展验证（2026-11-18）

本轮新增可选 Torznab 适配器，通过已配置的 Prowlarr／Jackett 搜索，并复用原 BT 添加、选集、发布及五类入库。不增加 SQLite 迁移，不自动安装站点插件。**按用户要求，未执行任何 Docker 命令。**

### 真实应用、受控协议与原功能回归

- 最终 Windows 源码构建运行 `scripts/verify_torrent_search.py`，**43 项断言全部通过，exit 0**。实际运行 Go 应用、SQLite 和原下载协调器，Torznab／qB 为本机受控实现，不是实际索引站点或 BT 传输。
- 覆盖鉴权／同源、关键词和配置来源、类别参数、64 位体积、不同 XML namespace 前缀、未知元数据、来源部分失败／全部失败／成功空结果、10 秒超时、并发 429、2 MiB／DTD／畸形响应、100 条来源截断和身份去重。
- 覆盖浏览器／日志脱敏、密钥横跨标题截断边界、无 Cookie 转发、跨源／同源管理端点拒绝、跨源 HTTP 重定向拒绝、磁力重定向、无效种子及 8 MiB 上限。
- 搜索得到的 HTTP 种子经原文件选集、异步移动、发布后，**仅所选的一篇小说入库且读取原字节一致**。直接磁力与代理磁力同样先停在等待选集。重启丢失缓存后，已接受请求仍返回原任务且不再次取种；关闭搜种不访问来源，也不删除原下载和媒体。
- 针对复核发现的标题截断、无身份同名、可用来源替换及 hybrid 桥接／冲突，临时后端行为回归合计 **9 个顶层测试、30 个子用例通过**，执行后已按 AGENTS.md 清除。最终无测试文件的 `go test` 只计编译检查。
- 同一最终二进制重跑原 `scripts/verify_downloads.py`，**36 项断言通过**；原 `scripts/verify.py --large-file` **52 项断言通过**，保留五类内容、音乐、收藏进度、备份，以及 5,368,709,243 B 稀疏样本的大偏移 Range／HEAD／suffix／416／304。该稀疏样本仅证明协议。

可重复运行命令、隔离结果和边界见[搜种运行时验收](../.trellis/tasks/archive/2026-11/11-18-torrent-search/research/search-runtime-validation.md)，独立代码复核见[质量报告](../.trellis/tasks/archive/2026-11/11-18-torrent-search/research/search-quality-check.md)。

### 页面、构建与部署资料

- 真实 Go 服务提供生产页面，完成登录→下载中心→搜索→来源部分失败仍保留结果→体积排序→成功空结果／失败错误→选择种子→确认小说→原两文件清单→只选第一章并锁定。最终 API 为 `state=downloading`、`selectionLocked=true`、`ready=false`，两个复选框按锁定选择禁用。
- 恶意 HTML 样本标题按文本展示，没有生成图片节点。搜索、添加、详情切换时只有一个原生模态框；Esc 关闭搜索后焦点回到“搜种”，body overflow 恢复。
- 真实页面在 **375／768／1024／1440 px、明暗两主题**下无文档／弹窗横向溢出，手机底栏仍为五项。浏览器唯一控制台错误是主动测试全部来源失败产生的预期 HTTP 502，警告和未处理页面异常为 0。
- 前端可控 API 专项另覆盖 45 条结果的 20／20／5 分页、排序不重复联网、取消／迟到响应隔离、过期、未配置、下载器离线仍可搜但禁加、失败添加保持同一请求键。该检查不代替真实应用接口验证。
- 最终通过 strict vue-tsc、Vite 生产构建、`gofmt`、`go vet`、空套件 `go test`、Windows 构建，以及无 CGO 的 Linux amd64／arm64 交叉编译。Python 脚本编译、来源 JSON 和两份新 YAML 的 PyYAML 语法解析通过；YAML 解析不等于 Compose 合并和容器启动。
- Trellis implement／check 引用与最终 diff 检查通过，CodeGraph 已同步，任务进入 review；本轮新增临时 Go 单测文件已清除。
- 部署提供已有索引服务接入及可选 LinuxServer Jackett 覆盖文件；镜像固定版本／多架构摘要仅经注册表 HTTP 元数据核验。来源配置字段、密钥权限、反向代理、故障与停用步骤见[搜种部署文档](torrent-search.md)。

页面记录与截图位置见[真实页面验收](../.trellis/tasks/archive/2026-11/11-18-torrent-search/research/search-browser-acceptance.md)和[前端专项](../.trellis/tasks/archive/2026-11/11-18-torrent-search/research/search-frontend-validation.md)。

### 本轮手动验收边界

真实 Prowlarr／Jackett 与站点账号搜索、来源类别支持／下载代理兼容、Docker 构建启动、NAS UID／ACL／secret 权限和网络，以及真实大影片下载同时播放的吞吐及恢复仍由用户验收。未将受控 fixture、交叉编译或注册表核验写成真实站点／容器成功。所有本轮隔离服务与浏览器已关闭；未自动 Git 提交或归档。

## BT 下载扩展验证

本轮完成可选 qBittorrent 集成、下载中心、安全发布门禁及五类内容自动入库。SQLite 由 v1 增量迁移为 v2；原 `/media` 保持只读，下载数据由独立引擎写入专用卷。**按用户要求，本轮未执行任何 Docker 命令。**

### 真实应用与真实下载器

在 Windows 本机解包官方 qBittorrent **5.2.4 / WebAPI 2.15.1**，使用隔离双实例与唯一回环 Peer。真实应用联调结果 `passed=true`：

- 认证实际返回 HTTP 204、空正文与 `QBT_SID_<WebUI端口>`；生产 Go 适配器已保存并回送实际受限名称，同时兼容旧 `SID`。失败状态、失败正文、空／任意名称 Cookie 仍拒绝。
- 从应用提交本机磁力，取得完整元数据后引擎为 `stoppedDL`，下载载荷 **0 B**，`ready=false`。
- 确认只选择一篇 65,536 B 小说后，实际完成 BT 传输、移动到 complete、`ready=true`、`imported`，API 原字节与种源一致，只有一个内容条目，任务仍做种。
- 未选篇的 priority 为 0，API progress 曾为 0.5，仍未入库。独立 2 MiB 协议探针也观察到未选文件分片进度；这印证了必须按锁定清单发布，不能把目录里所有实体都开放。
- 独立协议探针还验证停止添加种子、移动结束与 `deleteFiles=false` 保留文件移除。首次不收敛的探针如实保留失败记录，未放松完成判据。

真实应用结果见 [qb-5.2.4-app-probe.json](../.trellis/tasks/archive/2026-11/11-17-bt-download/research/qb-5.2.4-app-probe.json)，来源、重现步骤及协议样本见[实施探针](../.trellis/tasks/archive/2026-11/11-17-bt-download/research/bt-implementation-probes.md)。该实测限 v1 BT；纯 v2／hybrid 只完成解析与身份编排验证。独立官方 Linux 镜像已固定版本和摘要，但没有拉取或运行容器。

### 编排、门禁与旧功能

- 可复用 `scripts/verify_downloads.py` 使用真实应用、SQLite 和可控假 qB，最终 HTTP 204／新 Cookie 名称轮 **36 项断言全部通过，exit 0**。覆盖认证／同源、上传与 JSON 限额、路径、身份去重、外部冲突、文件选择与版本、任务动作／限速、异步移动、五类入库、目录漫画未选页、SID 过期、离线读取、应用重启、入库失败重试、提交响应中断后对账及保留文件移除。生产 60 秒故障退避未缩短；该脚本不证明真实 BT。
- 临时后端行为回归验证解析／身份、命令恢复、迟到清单和绑定的条件修订、ready 在元数据／校验／空清单前冻结、请求限额及脱敏。认证补充 **14 个子项**验证 HTTP 200／204、受限会话名称、合法端口与下一次实际请求回送。
- 主代理另完成 **4 组门禁／迁移回归**，独立 reviewer 再次通过：staging／未知／未选／归档／关闭功能、尺寸／mtime／版本变化、v1→v2 保留收藏标签和 12 秒进度，以及合成 Linux 深层挂载别名。真实 Linux bind mount 尚未执行。
- 用最终 Cookie 修复后的 Windows 构建重启原隔离数据目录，`scripts/verify.py --large-file` 再次 **52 项全通过**。包括五类媒体、真实音乐格式／时长／封面、收藏进度、TXT／CBZ／EPUB、备份、鉴权和 5,368,709,243 B 稀疏样本的大偏移 Range／HEAD／suffix／416／304。
- 备份独立查询为 `user_version=2`、`integrity_check=ok`，含 `downloads`、`download_files`、`download_operations`。临时迁移回归两次打开旧库后保留原音乐及个人状态；降级需还原匹配的 v1 快照。

可重复的原媒体回归命令与临测范围见[运行时回归记录](../.trellis/tasks/archive/2026-11/11-17-bt-download/research/bt-runtime-validation.md)，独立复核见[质量报告](../.trellis/tasks/archive/2026-11/11-17-bt-download/research/bt-quality-check.md)。按项目要求，新增临时 Go 单测已清除；最终 `go test ./...` 的空套件结果仅计编译，不计行为覆盖。

### 页面与构建

- 前端可控接口验收：20,000 文件／200 页完整加载后才可确认；非连续实际索引提交为 114,541 B，低于 256 KiB；检查幂等重试、版本过期、轮询无重叠、隐藏页暂停、搜索竞态、上传 boundary 与焦点恢复。
- 实际 Go 页面验收：磁力添加、只选第一章及锁定、任务限速、暂停、离线历史／未知速率、恢复连接；已入库小说跳入原 TXT 阅读器并恢复 12/20 进度。
- 修复并复验未登录直接 `/#downloads`：完整刷新只请求 `/api/status` 200，无过早私有请求和 401；登录后恢复下载页。关闭模块时仍读取历史任务，写操作禁用。
- 375／768／1024／1440 px、两种主题无横向溢出；手机底栏五项，下载中心位于“更多”。最终页面控制台错误／警告为 0。浏览器证据及截图位置见[页面验收](../.trellis/tasks/archive/2026-11/11-17-bt-download/research/bt-browser-acceptance.md)。
- 最终源码通过 `gofmt`、`go vet ./...`、`go test ./...`、Windows 构建及无 CGO 的 Linux amd64／arm64 交叉编译；前端 strict vue-tsc 与 Vite 生产构建通过。
- Python 验证／真实探针脚本语法、三份 YAML 的 PyYAML 语法解析、Trellis implement／check 引用及 `git diff --check` 通过，CodeGraph 已同步。YAML 解析不等于 Compose 合并或容器启动。

### 本轮边界与手动验收

Docker 构建／启动／重启、官方 Linux 镜像初始化、目标 NAS UID／ACL／secret 权限、Linux 实际 bind mount、真实 pure v2／hybrid BT、空间耗尽／挂载失联／引擎或 NAS 掉电恢复，以及真实 50–100 GiB 影片下载同时播放的起播／拖动／吞吐／峰值资源，仍待目标环境验证。稀疏文件只能证明协议，回环小样本只能证明对应流程。步骤见 [BT 部署文档](downloads.md)。

本轮不自动 Git 提交或归档；隔离浏览器与原媒体服务已停止，真实 qB 探针通过自身 finally 清理应用与双 qB 进程。下载集成脚本同样在结束后释放自己的进程。

## 音乐扩展验证

本轮在原四类型版本上增加音乐，复用鉴权文件流、个人状态与 SQLite schema v1，没有新增部署服务、环境参数或数据库迁移。以下为本轮实际执行结果；后面的首版章节保留原四类型的历史基线。

### 接口与旧库兼容

- `scripts/verify.py` **52 项断言全部通过**：生成真实的 12 秒音频样本，覆盖 MP3（含大写后缀）、M4A、AAC、FLAC、OGG、OPUS、WAV、AIF、AIFF 的扫描、稳定 MIME、时长和原文件读取。MP3 内嵌封面成功提取，无封面音频以 `no_cover` 正常完成，重扫不重复执行无封面探测。
- 覆盖音乐类型过滤、统计、鉴权、HEAD、Range 精确字节和 416，以及中文标签搜索、收藏、秒数进度、重复扫描 ID 与个人状态保留、源文件不改写。原四类型的集成与数据库快照完整性同时通过。
- 保留 **5,368,709,243 字节**稀疏样本的 64 位协议回归，偏移 0、4,294,967,313、5,368,709,179 均返回精确字节。这是 HTTP 协议验证，不是实际大影片播放或性能基准。
- **旧库兼容 9 项断言通过**：复制首版四类型快照，在 4 个媒体库、9 个内容、2 条个人状态、6 条进度的基础上新增音乐；逐行比较原用户、媒体库、内容、收藏／标签和进度记录均保留，`integrity_check=ok`，`user_version=1`。重启后会话、音乐收藏和 4 秒进度仍保留。
- 后端临时行为回归覆盖缺少工具、损坏音频、取消、空库统计、占位图标题转义和重扫；执行后已清除本轮临时单元测试文件。保留可重复执行的接口集成脚本。

本轮接口命令：

```powershell
python -X utf8 scripts/verify.py --root .runtime/music/verify/media --large-file --ffmpeg D:/adunsoftware/ffmpeg/ffmpeg-master-latest-win64-gpl-shared/bin/ffmpeg.exe
```

该 FFmpeg 路径为本机工具位置。脚本仅适用于隔离验证实例，不能用真实业务实例或媒体目录作为样本目录。

### 真实页面与播放边界

- 在生产构建页面新建音乐库，浏览挂载子目录，完成扫描、音乐列表、详情、中文标签、收藏和标签搜索的真实 UI 流程；新增的 WAV 样本显示 12 秒时长。
- 原生 `audio` 使用 `preload="metadata"` 与鉴权原文件 URL，实际发出 `bytes=0-` 和 `bytes=524288-` 请求；未使用整首音频 Blob。真实播放时间前进，暂停／seek 保存到 6 秒，关闭再打开恢复到 6 秒。关闭时旧元素已暂停且 `src=null`。
- 独立慢请求验证：1500 ms 延迟下连续 seek 2→4→6→8 秒，只发送 2 秒与最终 8 秒，正常写入最大并发为 1，关闭后数据库为 8 秒。保存队列仅保留一条在途和一个最新待写位置，关闭同步释放媒体。
- `pagehide` 在旧的 3 秒请求未完成时立即发出 7 秒 keepalive，队尾再次提交最新位置，隔离样本最终为 7 秒。页面卸载同步属于尽力而为；没有服务端顺序字段，不能据此宣称请求必达或严格顺序保证。
- 元信息加载前关闭时 `readyState=0`，未提交进度，原 7 秒记录保留。真实 404 媒体请求触发播放错误后，中文格式／编码与转码边界说明、重试、下载入口可见，关闭也未写入零进度。
- 独立视频回归真实播放并保存到 2.355064 秒，重开时原生 `video` 的 `readyState=4`，恢复到相同位置，关闭立即释放 `src`。
- 音乐列表、播放器及首页在明暗两主题和 **375、768、1024、1440 px** 下均无横向溢出；375 px 音频控件宽 327 px，五类型建库选择区无溢出。手机底栏五项，更多菜单可访问漫画、小说与管理，Esc 关闭后焦点回到更多按钮。
- 原图片真实加载、CBZ 下一页、TXT 正文、EPUB 排版与翻页已冒烟回归；EPUB iframe 仍为 `sandbox="allow-same-origin"`，脚本数为 0，关闭后 iframe 被移除。

截图保存在被 Git 忽略的 `.runtime/music/player-desktop.png`、`player-dark-375.png`、`player-light-375.png`、`library-mobile.png`、`library-desktop-dark.png`。验证使用本机 Chromium；不同浏览器对音频封装／编码的支持及物理 NAS 的吞吐尚待目标环境确认。音频转码、歌单、歌词和全局后台播放器不属于本轮功能。

### 构建与收尾

最终源码通过 `gofmt`、`go vet ./...`、`go test ./...`、Windows 构建及 `CGO_ENABLED=0` 的 Linux amd64／arm64 交叉编译；前端严格类型检查和 Vite 生产构建通过。临时单元测试清除后的 `go test` 仅为包编译检查，行为覆盖来自上述集成和浏览器验证。`scripts/verify.py` 语法检查、`git diff --check` 和 Trellis 任务上下文校验通过，CodeGraph 已同步。

本轮没有运行 Docker，部署由用户手动验证；不能将历史 Compose 校验或交叉编译当成本轮容器运行验证。本机隔离测试服务和浏览器会话在验证完成后关闭，测试端口已释放。

## 首版历史基线

## 环境与样本

- Windows 本机，Node.js 22.14.0、npm 10.9.2、Go 1.27.4；FFmpeg/ffprobe 可用。
- Go 程序直接提供生产构建的 Vue 页面，主验证地址 `NET_IP_0001:NET_PORT_0002`。
- 所有媒体、数据库、随机验证凭据和截图隔离在被 Git 忽略的 `.runtime/`；不是用户真实媒体库。
- 样本包含真实 4 秒 H.264 MP4、两张 PNG、图片目录漫画、CBZ、UTF-8/GB18030 TXT、无 DRM EPUB。
- 大文件协议样本是 **5,368,709,243 字节**的稀疏文件；它没有有效视频内容，预期无法探测或播放。

## 构建与静态检查

| 检查 | 结果与范围 |
| --- | --- |
| `go fmt ./...`、`go vet ./...` | 通过 |
| Windows 原生构建 | 通过；最新源码可运行 |
| `CGO_ENABLED=0` Linux amd64、arm64 交叉编译 | 两种架构均通过；不代表目标容器已运行 |
| `npm --prefix web run typecheck` | 通过，严格 TypeScript/Vue 检查 |
| `npm --prefix web run build` | 通过，包含本地动态加载的 EPUB 阅读组件 |
| `npm --prefix web audit` | 全量依赖检查报告 0 个已知漏洞；这是当日结果，不替代持续更新 |
| `python -m py_compile scripts/verify.py` | 通过 |
| `docker compose config --quiet` | 通过，单服务配置有效 |
| Trellis 任务上下文校验 | implement/check 引用均有效，已沉淀前后端实际契约 |

按项目要求，新增临时单元回归文件在执行后清除。因此最终 `go test ./...` 输出为 `[no test files]`；该命令仅确认当前包可编译，不将空测试套件计作行为覆盖。可重复运行的接口集成脚本保留在 `scripts/verify.py`。

## 接口集成：33 项断言

对最终后端重跑以下命令，**33 项全部通过**；独立质量复核实例也完成同组断言：

```powershell
python -X utf8 scripts/verify.py --large-file --ffmpeg D:/adunsoftware/ffmpeg/ffmpeg-master-latest-win64-gpl-shared/bin/ffmpeg.exe
```

FFmpeg 路径为本机验证路径，其他环境应改为实际位置。脚本会生成／更新隔离样本；请勿对真实业务实例运行。

覆盖：

- 健康检查、首次设置／登录、持久会话、退出、未登录 401、跨站写入 403。
- 授权根目录边界、四类扫描、真实条目入库、标签／收藏／进度写入及中文标签搜索。
- UTF-8 和 GB18030 解析、目录漫画与 CBZ 的真实 PNG 页面及 `1, 2, 10` 自然排序。
- 封面、EPUB 原文件读取、一致性备份及 SQLite `integrity_check=ok`。
- 大于 4 GiB 的 HEAD 长度且无正文，起始和偏移 **4,294,967,313**、**5,368,709,179** 的精确 Range 字节，Suffix Range、416、304 和媒体鉴权。

## 后端边界与回归

实现阶段的临时回归验证过重复扫描幂等、媒体离线／空挂载保留索引、源文件不删除、目录穿越／外部软链接拒绝、恶意 CBZ 路径、低剩余空间保护、运行任务启动恢复为 queued。

独立复核另执行四组回归各 10 次，以及取消原子性回归 20 次，全部通过，修复并验证：

1. 任务取消、立即重试、迟到取消与旧执行器收尾的竞态。领取、句柄登记、取消、重试及收尾共享生命周期锁；旧执行器停止前返回 409，取消的任务不自动重新排队。
2. TXT 多空行样本的内存放大。逐行迭代替代全量 `strings.Split`；4 MiB 空行样本的解析总分配约 13.6 MiB，该数值属于特定回归样本。
3. 封面 URL 与缓存键均纳入文件大小和修改时间，保留 mtime 的大小变化不会复用旧版本。

真实 FFmpeg 样本已完成元数据探测并生成 11,648 字节封面；协议假视频的探测失败在任务页可见，未伪装成功。

## 浏览器流程与界面

已在自动化 Chromium 浏览器使用实际生产页面完成：

- 新数据目录创建管理员 → 空库引导 → 选择已挂载根／子目录 → 添加图片库 → 后台扫描出现两项真实内容 → 退出并重新登录。
- 全局中文标签搜索、详情收藏／标签编辑、媒体库目录浏览、任务状态与失败原因、设置中 FFmpeg 状态、下载数据库备份。
- 元信息接口模拟 503 时保留明确错误；随后内容列表成功不会将错误覆盖或显示“添加第一个媒体库”的虚假空库状态。解除故障后可恢复。
- 首页明暗主题均在 **375、768、1024、1440 px** 检查，均未发现横向溢出。移动端底部导航与阅读器布局已检查，漫画工具栏改成分行排列，方向／页码控件可操作。
- 图片原图实际加载，200% 缩放、相邻图片切换成功。
- 漫画实际页面加载，自然排序，单页／双页／连续模式、阅读方向、页码定位和关闭重开进度成功。
- GB18030 TXT 正文、章节跳转、字号／行距／纸色及关闭保存已检查，示例保存到第 62 / 124 段。
- EPUB 使用二进制输入实际排版，目录／字号／纸色可用；前后翻页可移动视口。示例 CFI `epubcfi(/6/2!/4/44/1:0)` 保存后，关闭重开的水平阅读位置均为 1760 px。
- EPUB iframe 为 `sandbox="allow-same-origin"`，不开放脚本；检查到脚本数为 0，并具有禁止脚本、外部连接、嵌套 frame、表单提交的 CSP。

视频专项：真实 MP4 元信息为 4 秒、640×360。原生 video 使用 `preload="metadata"` 与直接文件 URL；浏览器实际发出 `bytes=0-`、`bytes=196608-`、`bytes=360448-` 请求。播放时间前进、暂停／seek、保存 1 秒并重开恢复成功。关闭后 DOM 无 video，旧元素 `src=null` 且暂停，没有整片 Blob 下载链路。

本机截图保留在 `.runtime/verify/home-light.png`、`home-dark-final.png`、`comic-mobile-final.png`，不纳入源代码提交。窗口宽度模拟不是物理手机、Safari 或电视客户端的兼容性认证。

## EPUB 资源边界

独立复核复现过两项库默认行为：伪造 EOCD 为 1 个条目时 JSZip 仍读取 5001 个；伪造解压大小时 JSZip 在实际输出后才报告大小不符。现已增加结构和真实流式解压预检，不能仅依赖 JSZip 的解析成功或最终错误作为资源限制。

新增的 **37 项临时回归全部通过并清理**，包括合法普通／数据描述符 ZIP、5000 边界、5001 伪造计数、截断及变量越界、ZIP64、分卷、加密、本地头／目录不一致、重叠、EOCD 注释、声明及实际大小限制、损坏 DEFLATE、开始前／进行中取消、缺失安全解压能力，以及 HTTP 401 触发会话失效事件。

实际预检按最多 1 KiB 压缩输入流式解压，只计数输出，超出声明、32 MiB 单项或 256 MiB 总量即取消。之后才交给 EPUB 组件。独立复核再次重放 5 项均通过：伪造计数、伪造实际解压大小、合法 DEFLATE、预取消、不支持原生能力；伪造大小样本在首个 16 KiB 输出块后即取消。最终构建已在浏览器复验合法 EPUB；不支持原生 raw-DEFLATE 解压的浏览器会得到明确提示。

## 重启、备份与恢复

1. 停止旧主实例，用最终复核后的二进制及相同数据目录重新启动。原浏览器会话有效，图片收藏／中文标签、视频 1 秒进度仍保留。
2. 从设置页下载备份，对文件执行 `PRAGMA integrity_check`，结果 `ok`；包含 4 个媒体库、9 个内容、2 条个人状态、6 条进度。
3. 将备份复制为全新 `.runtime/restore/data/library.db`，没有携带旧 WAL/SHM，也没有缓存；独立端口启动后可读取原收藏、标签和播放进度。
4. 对恢复实例重新扫描图片库，封面重新生成为 JPEG，收藏和标签保持不变。

这证明当前首版快照的离线恢复路径可用；未覆盖未来版本升级／降级迁移，也没有模拟物理磁盘故障。

## 用户手动部署与目标设备待验事项

- 原媒体交付阶段按当时要求仅由用户手动验证Docker；2026-11-18用户追加授权的BT引擎隔离远程验收见下节。此前原生测试实例已停止，NET_PORT_0002/NET_PORT_0065/NET_PORT_0064测试端口已释放。
- Linux amd64／arm64交叉编译通过；本次另运行了Linux amd64测试容器，arm64及各厂商容器管理器仍需目标设备验收。
- 没有真实 100 GiB 影片、长时间 4K/HDR 或 NAS 网络吞吐／峰值 RSS 基准。稀疏样本只证明文件长度、偏移和 HTTP 字节语义；短 MP4 只证明基础浏览器播放流程。
- 未验证硬件转码、HLS、转封装、CBR、PDF、HEIC、RAW、DRM、多用户权限；这些不属于首版已交付功能。

目标 NAS 上建议补测：实际镜像启动及 UID/GID 读取权限、真实大影片起播与接近片尾 seek、数小时播放／网络中断恢复、并发播放下 RSS/CPU/磁盘/带宽、物理移动端浏览器。以真实硬件与样本结果决定性能阈值。

## 2026-11-18 BT引擎初始化实施验收

本轮按追加授权在独立数据、端口和资源上执行。实现包括可选私有Unix-socket助手、固定镜像模板、持久幂等任务/事件/恢复、随机永久凭据、运行时自动接入及来源选择、下载中心管理界面。默认基础部署仍不访问Docker；主库保持schema v2。

### 本地与跨平台检查

- `go vet ./...`、双命令构建、Linux amd64/arm64交叉构建通过；临时行为测试执行后删除，最终`go test ./...`无测试文件仅代表编译检查。
- 助手真实Linux行为测试11组通过（另含拉取安全3个子场景）：pwritev2兼容分支、严格清单、拉取流错误/真实层进度、创建响应丢失对账、归属矩阵、tmpfs、持久幂等/恢复、严格私有HTTP、原子凭据与目标UID访问。安装级flock另1组通过。
- 应用临时6组运行时测试及独立复核2组404/Key脱敏测试通过后删除。跨进程锁在真实Linux默认安全策略下通过。
- `scripts/verify_engine_bootstrap.py`35项断言通过：真实Go应用/SQLite/生产下载适配器、受控回环qB/Torznab；覆盖401/403/400/413/409、无助手unknown、managed空启动、重复清单不重登、0/9来源/显式选择、DTD拒绝、旧连接保留、重启和secret边界。
- 原`verify_downloads.py`36项、`verify_torrent_search.py`43项通过；两者是受控引擎集成，不代表真实BT传输。
- `verify.py --large-file`52项通过：五类真实样本/FFmpeg元数据与音频封面、鉴权/状态/快照、5GiB稀疏文件HEAD/大偏移Range/suffix/416/304；未将稀疏文件解释为解码或吞吐基准。
- 前端strict typecheck、生产构建、托管Compose合并校验和diff空白检查通过。浏览器45项断言通过，明暗主题×375/768/1024/1440共8组无横向溢出，含Tab/Esc/焦点/单模态、告知非预勾选、幂等重试/刷新恢复、任务日志隔离、来源上限和移动五项底栏。真实隔离应用验证认证和助手未启用；其他引擎状态/操作使用明确标记的fixture。证据见任务`research/ui-verification-result.json`及`verify-engine-ui.js`。

### 授权Linux Docker实测及限制

测试宿主为Docker20.10.3/API1.41、x86_64、3.10.0-1127内核。先保存基线，使用随机任务标签与专用`/tmp`根；没有修改daemon配置、停动既有容器或执行全局prune。

- 实际构建并运行了应用/助手专属scratch验收镜像；主应用UID1000，经只读连接目录及Unix socket访问root助手。GET仅检测无创建副作用，缺失状态、告知拒绝、durable requestId幂等/目标冲突、失败重试及助手重启保留任务均通过。
- 应用真实生产qB适配器在内部bridge以容器DNS连接固定5.2.4，通过实际会话Cookie和版本验证。官方镜像离线PBKDF2永久密码首启及重启后仍可认证；未读取临时密码日志，也未关闭Host/CSRF校验。未添加任何BT载荷任务。
- Jackett固定GHCR镜像实际拉取成功。默认seccomp以EPERM阻断`pwritev2`，导致.NET无法写配置；同机临时放宽seccomp的**诊断容器**对该调用返回ENOSYS，运行时回退写入成功。产品增加拉取前兼容性预检并明确失败，未自动降低安全策略。
- 仅在上述诊断容器中进一步确认：空站点发现返回0，设置管理密码并持久化后，Torznab API Key发现仍正常，匿名管理访问被重定向到认证。真实已配置站点同步/关键词搜索/BT载荷未实测；0/9/选择来源分支由受控集成覆盖。
- qB官方镜像直接拉取受仓库网络超时限制。宿主已有阿里云加速；显式探测加速端点返回403，重试固定摘要仍失败，未更改全局源。为验证真实qB首启，通过本机原registry获取同一固定摘要，校验index/platform/config/每个压缩层和diffID后导入远程。Docker load不保留canonical RepoDigests，产品未放宽digest验证，因此该机助手完整自动拉取→两引擎成功闭环**尚未验证通过**。
- scratch验收镜像不等于完整生产Dockerfile及FFmpeg发行镜像构建。arm64仅交叉编译；真实站点、长时BT传输、目标NAS吞吐和百GiB影片性能仍需兼容环境补验。

脱敏远程证据保存在忽略目录`.runtime/engine-bootstrap/`；任务中另有独立代码审查记录。不应把测试期间的诊断容器当作正式部署配置。

### 清理核验

2026-11-18已完成远程精确清理：任务标签容器0、任务网络0、跟踪的测试镜像及非基线父层0，专用`/tmp`根已删除。清理以任务标签、精确ID、基线和引用共同验证，无force镜像删除、无全局prune。测试前的66个容器、7563个镜像及全部原网络仍保留；卷清单与基线一致，均为3354个。测试用明文随机凭据也已从本机忽略目录删除。完整脱敏结果见`.runtime/engine-bootstrap/cleanup-result.json`。

## 2026-11-18 Linux/Windows兼容与桌面启动验收

本节是独立的双平台实现任务，不能将上节旧远程Docker结果算作Windows Desktop验证。本轮未启动Docker、未安装或修改Docker/WSL系统配置、未连接旧远程daemon，也未创建容器、镜像、网络或卷；Linux运行检查仅使用已安装的WSL1发行版。Docker部署由用户手动验收。

### 共享运行时与业务回归

- Windows实际行为测试覆盖数据根跨进程独占、锁失败前不触碰数据库/恢复缓存、真实listener与端口占用、启动失败清理、本实例令牌就绪检查、有序关闭、内嵌动态资源、配置优先级和安全工具定位；新增临时单测运行后删除。
- 已安装的Ubuntu-22.04为WSL1，不是WSL2。Linux `/tmp`中的flock、跨进程排斥、符号链接别名、实际HTTP/SQLite/Ready及关闭、静态资源与工具查找测试通过。WSL1异常允许SO_REUSEADDR重复监听，故该环境的端口冲突子例明确排除；Windows实际冲突用例通过，未修改产品监听安全语义。
- 当前代码重新执行五媒体/真实FFmpeg与音频封面/5GiB稀疏Range回归52项、下载36项、搜种43项、引擎接入35项，全部通过。后面三组使用受控回环qB/Torznab，未查询真实站点或传输BT载荷。稀疏文件不代表影片解码、持续吞吐或百GiB性能基准。

### Windows桌面入口

真实GUI发布EXE以headless参数执行隔离集成检查：中文/空格/分号路径、任意工作目录、实际端口避让、内嵌网页和数据库就绪、真实当前用户命名管道、重复启动、跨profile共享数据根拒绝、退出、本机复启保留管理员及实例身份、重复JSON键拒绝且不覆盖配置均通过。原媒体样本字节保持不变。重启过程不需要重新构建或下载资源，但本轮没有禁用网卡来模拟物理断网。

原生“首次启动”对话框及中文提示已由Windows可访问性接口实际读到。桌面自动化工具随后出现截图捕获超时和输入几何不可用，未据此声称目录选择器/托盘交互全部验收。应用本身已正常就绪且配置保存，通过固定quit命令有序退出；日志确认安全停止。

### 命名卷与停止协议

Linux临时测试9项通过、1项因WSL1 fsuid写权限能力限制明确跳过。实际文件/SQLite/Unix socket覆盖固定六角色卷元数据、精确挂载、安装标记与数据库绑定、只读检测不认领、非空/外来/符号链接拒绝、任务持久性、固定stop-all幂等、真实镜像不符拒停、初始化冲突、停止后禁止新启动及异常停止响应对账；Docker侧是进程内受控传输。

WSL1会报告fsuid切换成功但拒绝目标身份写入，不能作为Docker Linux权限证据。产品仍执行真实写权限探针并拒绝失败，不自动放宽权限。实际Desktop/WSL2卷归属、UID/GID、qB/Jackett初始化与停止时序须人工部署验收。重新启动Compose也不表示动态引擎自动启动，需按页面现有“启动”动作恢复。

### 发布和目标环境边界

发布脚本支持Windows amd64、Linux amd64/arm64，内嵌网页、架构检查、双层SHA-256、固定镜像清单和工具许可证/对应源码材料门禁。发布边界回归52项通过，涵盖路径穿越、重复JSON/归档成员、大小写别名、保留清单覆盖、可变镜像、错误架构及完整材料核对。

最终重新生成的三份开发归档均通过逐包内外摘要与结构校验。Windows最终内嵌GUI包再次通过隔离headless集成；Linux amd64最终归档在WSL1的Linux临时目录实际解压、跨cwd启动、读取内嵌HTML/CSS/JS、检查SPA/脚本404并接收SIGTERM退出0。Linux ARM64仅交叉编译与包校验，未在ARM设备运行。

本轮三目标成品为明确标识的development验证包，缺少经过再分发审核的固定FFmpeg材料；不是完整离线发行版。本机用于真实媒体验证的工具是现有移动版本，不将它改名伪装为固定发布版本。正式工具清单、各架构动态依赖及许可证/源码审核仍由发行维护者提供。干净Windows11普通用户完整离线五媒体、完整Docker Desktop部署、ARM64实际运行和目标NAS性能均未完成验收。

最终全量质量与归档执行记录见`.trellis/tasks/archive/2026-11/11-18-windows-one-click/research/quality-review.md`和`research/implementation-result.md`。离线`docker compose config`仅证明模板可解析，不能代替部署验证。

## 2026-11-18 管理员密码规则首轮验收（后续已收紧字符范围）

本节保留用户追加“不可以包含中文”之前的实际结果。当时允许四类字符之外附加中文或空格；当前已禁止，以下含中文创建成功仅为历史事实。当前规则与验收以随后“禁止中文密码追加验收”为准。

新管理员密码保留 10–72 个 UTF-8 字节范围，并同时要求 ASCII 大写字母、小写字母、数字和可打印标点。前端创建表单与后端 `/api/setup` 一致；登录不套用新复杂度，不改写已有密码或数据库结构。

- 前后端共用的 53 组输入矩阵通过：9/10/72/73 字节、中文多字节边界、缺失四类之一、32 个 ASCII 标点、全角/中文/空格/表情不能代替必需类别，以及合法密码前后空格原样保留。
- 临时 Go 行为测试使用独立 SQLite 与真实本机 HTTP，验证无效 setup 返回 400 且不落库、有效 setup 返回 201 和 HttpOnly 会话、bcrypt 匹配未修改输入；存量弱密码登录成功、错误密码 401、重复设置 409 且原哈希不变、日志不含密码。独立复核重跑通过；临时测试源按项目要求执行后删除。
- 1000 个自动生成的隔离验证密码均满足新规则；五个脚本所有应用 setup 自动凭据复用同一生成方法，不改变无关 BT 引擎凭据。
- 浏览器连接隔离本机实例：弱密码在发出 setup 前被拦截，符合规则的含中文密码创建成功，退出后原密码登录成功。登录页不展示新建复杂度提示，较弱候选密码可正常提交到登录接口，由后端决定匹配结果。
- 创建表单在 375/768/1024/1440 宽度和深浅主题下的密码提示均无横向溢出，`aria-describedby` 正确关联。截图位于忽略目录 `.runtime/password-policy/setup-375-dark.png` 和 `setup-1440-light.png`。登录错误 401 和退出时在途任务轮询 401/中文提示为本轮观察到的预期错误路径。
- 使用本机已有 FFmpeg 执行 `python -X utf8 scripts/verify.py --large-file`，隔离五媒体/音乐/备份/5 GiB 稀疏 Range 回归 52 项通过。首次以系统 GBK 重定向输出时验证脚本在打印勾号处停止，指定 UTF-8 后完整通过；不涉及产品密码行为失败。
- Go 格式、vet、行为测试和构建，Vue 严格类型检查和生产构建，五个 Python 脚本语法检查均通过。本轮未执行 Docker 部署；稀疏文件仍仅证明 HTTP 偏移语义。隔离应用已停止，临时样本、数据库和凭据已清理。

详细复核记录见 `.trellis/tasks/archive/2026-11/11-18-password-policy/research/quality-review.md` 与 `research/implementation-result.md`。

## 2026-11-18 禁止中文密码追加验收

新建管理员密码仅允许 U+0021–U+007E：10–72 位英文字母、数字和英文标点，同时具备大写字母、小写字母、数字与英文特殊字符。不允许中文、全角字符、空格、控制字符或表情，即使已具备四类字符也拒绝附加非法字符；不 trim、不替换、不截断。前后端及提示一致，旧账户按原哈希登录。

- 前后端共用完整 71 组矩阵均通过，覆盖长度和类别、全部 32 个英文标点、中文含扩展汉字、全角、重音、空白/控制字符/表情，以及末尾 LF/CRLF。前端采用检索非法字符，避免 JavaScript `$` 对末尾换行的宽松匹配。
- 临时 Go 测试使用隔离 SQLite 与真实回环 HTTP：非法 setup 400 且无账户/会话落库，合法 setup 201 且有 HttpOnly 会话、bcrypt 匹配原样输入并可登录；已有弱密码和中文密码登录 200，错误密码 401，重复合法 setup 409 且原哈希不变，日志无密码。完整执行后已删除新增临时测试源。
- 独立复核对实际前端函数执行 65,553 项断言通过，包含全部 BMP 码元与补充 Unicode；Go 格式/vet、严格 Vue 类型检查、CLI 构建与前端生产构建通过。
- 浏览器实际连接隔离 CLI 与生产页面：中文/全角/表情在提交前被拦截，绕过前端直接提交中文返回 400 且仍需首次设置，合法 ASCII 创建 201、退出后原密码登录 200、再次退出 200，登录页没有新建复杂度提示。375/768/1024/1440 × 深浅主题 8 组无密码提示横向溢出，提示可访问关联正确；375 深色截图已人工查看。
- 浏览器已关闭，隔离实例已停止，数据库、锁及临时实例目录已删除；核验测试进程和 11774 监听均为 0。只保留忽略目录内矩阵、脱敏日志和截图。本轮未执行 Docker，也未重复首轮五媒体/5 GiB 稀疏 Range 的 52 项回归；不能将首轮结果记为此次重跑。

本轮详细记录见 `.trellis/tasks/archive/2026-11/11-18-password-policy/research/ascii-implementation-result.md` 与 `research/ascii-quality-review.md`。

## 2026-11-18 Windows 会话缓存清理脚本验收

新增固定入口 `scripts/clean-session-temp.ps1`，默认只预览并生成 `.runtime/session-temp-cleanup/manifest.json`；`-Execute` 只消费已有清单。Go 编译与依赖缓存分别显式选择，测试浏览器需要准确 profile 名称，默认仅选择带当前仓库路径边界标记的 Node 编译缓存。

- PowerShell 7.6.4 与 Windows PowerShell 5.1.19041.6456 的解析器均为 0 错误，脚本保留 UTF-8 BOM。实现验证在两版运行时中各通过 55 项隔离断言，独立复核各通过 34 项；所有可删除样本均位于 E 盘仓库自建 fixture，未将隔离结果当作真实 C 盘删除验收。
- 覆盖清单首次写入/原子覆盖、ISO 时间兼容、空清单、路径与目录边界、兄弟项目排除、字段/目标篡改、重解析点及祖先链接、活动进程与查询失败阻断、普通浏览器保留、只读/锁定文件、变更/新增/缺失文件、空目录、部分失败、重试和幂等。9 文件隔离场景首次准确记录 5 删除、1 缺失、2 变化保留、1 锁定失败，共 74 个已确认删除的逻辑字节；解锁重试后第三次运行删除 0 字节。
- 两版 PowerShell 真实默认只读预览均识别 139 个 Node 缓存文件、5,733,716 逻辑字节。最终全选预览匹配先前盘点：Go 编译 13,752 文件、模块 10,936 文件、校验 1 文件、指定浏览器 354 文件，加 Node 合计 **25,182 文件、1,735,601,734 逻辑字节，约 1.62 GiB**。精确绝对路径、长度与创建/修改时间保存在已忽略的清单中。随后读回全部计划文件：缺失 0、元数据变化 0，相关目标当前空闲，确认真实缓存仍保留。
- 独立复核修复了 PowerShell 将 `File.Replace` 的 `$null` 备份参数绑定为空字符串的问题，以及仓库路径子串误匹配同名前缀兄弟项目的问题。临时验证源已通过 E 盘精确单文件删除清除，隔离 fixture 与临时 JSON 发布文件均无残留。
- 本轮维护脚本没有改动 Go/Vue 应用和密码逻辑，未运行 Docker、全应用构建或 PSScriptAnalyzer；解析器检查不等于 PSScriptAnalyzer。README、专门用法文档和跨平台维护契约已同步。

先前真实 C 盘递归删除命令被工具自动审批拒绝，本轮没有改用脚本或其他 API 重试真实 C 盘删除。现有缓存仍保留；预览的 1.62 GiB 不是已回收空间。用户可审阅清单、关闭相关构建/测试浏览器后手动执行。详细实现和独立复核记录位于 `.trellis/tasks/archive/2026-11/11-18-session-temp-cleanup/research/`。

## 2026-11-18 项目内构建环境验收

新增 `scripts/project-env.json` 统一配置，默认将可控构建缓存和临时文件写入仓库 `.runtime/`。Python 通用入口、PowerShell 当前终端初始化、开发/发布/验证脚本和 CI Go 检查已接入；原有 `bin/`、`web/dist/` 等项目内产物布局保持一致。

- 实现环境回归 61 项、独立复核 49 项通过。覆盖配置边界、污染环境覆盖、不可写失败、真实临时文件及缓存重置、导入无副作用、参数/退出码、中文空格项目路径、junction 拒绝和外部哨兵保留。新增临时测试源及专属样本均已删除。
- PowerShell 5.1/7 实际解析和严格无错误点源通过。修复 Windows npm/npx 批处理隐式解释元字符的问题，改为原生 Node CLI；Windows 环境 JSON 不再包含仅大小写不同的重复键，解析失败立即终止。真实 Go、npm 和 Python 查询的受控目录均指向本仓库。
- `go vet ./...`、`go test ./...`、Windows CLI 构建、严格 Vue 类型检查和 Vite 生产构建通过。当前无保留 Go 单测，`go test` 仅作为包编译证据。首次官方 Go 代理请求超时后，仅验证子终端临时使用 `NET_URL_0079` 完成检查，未改默认代理或校验配置。
- 修复后的发布边界回归 68 项通过；真实生成 Windows amd64、Linux amd64/arm64 三份开发归档并逐一通过架构、结构和内外摘要核验。归档在 `.runtime/project-env-validation/releases/`，复用已构建网页且不携带 FFmpeg，不能作为完整离线发行版。本轮 Linux 目标为交叉构建与归档核验，没有在 Linux/ARM 实机执行，也没有运行 Docker。
- Git Bash 的 Shell 解析、外部工作目录调用和相对参数保真检查通过，未扩大为 Linux 实机证据。CodeGraph 已同步，Trellis 上下文与 Git 空白检查通过；发布锁和嵌入暂存已清理。

配置只影响初始化进程及其后续子进程，不更改用户/系统环境，不迁移或清理旧 C 盘缓存。已启动的 IDE/MCP 需在配置后重新启动；Go 工具遥测、操作系统、安装器、Docker/WSL 存储和显式外部输出不在绝对隔离承诺内。具体用法见 `docs/project-build-environment.md`，实现和复核证据见 `.trellis/tasks/archive/2026-11/11-18-project-local-runtime/research/`。

## 2026-11-18 Windows 完整退出与程序文件释放验收

本轮以构建后主 EXE、自有媒体工具映像及程序目录能否立即替换为首要验收。修复 Windows 媒体工具后代进程残留、活动 HTTP 请求未完成收尾、命名管道异步内存未固定导致跨进程控制超时，以及正常取消可能掩盖聚合清理错误的问题。没有改动前端业务界面，没有运行 Docker 或连接旧远程服务器。

- 使用最终代码构建 Windows GUI 子系统 EXE，显式加载已有 `web/dist`，以独立中文程序目录、profile 和真实命名管道运行 `scripts/verify_desktop.py`。5 GiB 稀疏慢流退出 **0.775 秒**、空闲退出 **0.336 秒**；这是本轮实测值，不是所有设备的耗时保证。
- 准确等待主进程后，首先对 EXE 零共享读写、原位重命名、实际覆盖相同路径并校验 SHA-256，再重命名/恢复整个隔离程序目录。没有先等待负向 IPC 或人为休眠。覆盖后的 EXE 立即以同一配置启动，账号、实例身份与端口保持。HTTP/IPC 消失，数据库、锁、日志和源文件释放也通过检查。
- 临时原生行为测试覆盖挂起启动并归入私有 Job、退出前关闭新进程准入、准确进程 HANDLE 等待、父工具仍运行/已结束、并发派生、继承管道、独立进程保留与工具 EXE 立即独占/改名/覆盖；另覆盖请求接纳竞争、启动取消、重复退出、强制 GC 下独立短命 IPC 客户端和原生托盘消息泵/产品菜单派发。没有按 EXE 名称通杀进程。
- 最终 GUI EXE 重跑五媒体/音乐/快照/大偏移 Range **52 项**通过，随后 `quit` 有序退出码为 0、耗时 **0.274 秒**，主 EXE 与全部源文件等 **25 项**独占检查通过。下载编排 **36 项**、搜种 **43 项**、托管接入 **35 项**亦通过；这三组使用受控回环协议替身，不代表真实站点、BT 载荷或 Docker 部署验证。
- 独立 Windows 文件 fixture **24 项**、gofmt、vet、完整临时 Go 行为测试、Windows 构建及 Linux amd64/arm64 交叉构建通过。新增三个临时 Go 测试源执行后已删除；删后空测试套件仅作为编译证据。Trellis 校验、CodeGraph 同步通过。Race detector 因本机缺少 GCC 未执行，Linux 本轮没有实机运行。

修复前故障、中间失败、fixture 本身的 PID 发布/启动预算修正和最终通过记录均保留在 `.trellis/tasks/archive/2026-11/11-18-windows-complete-exit/research/`；最终集成命令及边界见 `integration-validation.md`。本轮没有物理鼠标点击系统托盘，也未用完整发行包验证第三方共享 DLL 加载/卸载；普通附加文件和工具 fixture 不能替代这一验收。稀疏文件不代表真实超大影片解码或吞吐性能。

只读枚举确认本轮隔离应用进程为 0，桌面脚本临时目录正常回收，新增临时 Go 测试源已清除。样本目录 `E:\vscodeProjects\nas-content-manager\.runtime\windows-exit\verify` 的递归删除被工具自动审批策略拒绝，未改用其他方式重试；该忽略目录仍含本轮自建样本、数据库/profile 和随机测试凭据，不能记为清理完成。脱敏日志和 JSON 结果已另存至其父目录。

## 2026-11-19 Windows desktop 品牌图标验收

桌面 EXE 预置十尺寸 ICO 对应的 Windows amd64 资源，托盘和窗口加载独立大小品牌图标。普通构建与原有 Windows 发布脚本自动内嵌；图标源和再生说明在 `assets/windows/`。

- `generate_windows_icon.py --check` 与 `go generate ./cmd/nas-desktop` 一致性检查通过。
- 普通 GUI 构建和使用原有发布脚本生成的内嵌网页开发包，均运行 `scripts/verify_desktop.py --with-tray` 通过。新增检查将 EXE 内十帧资源与源 ICO 逐字节比较，检查真实托盘窗口的独立大小图标句柄，并在原位覆盖重启后再次检查。
- 两次集成保留全部原有文件释放断言；退出后先独占打开并实际覆盖 EXE、校验摘要，再重命名程序目录和同配置立即重启。内嵌开发包本机慢流/空闲退出分别为 0.092/0.030 秒；此为本机实测，不是通用时限承诺。
- gofmt、Go vet/包编译、Linux amd64/arm64 交叉编译和发布边界 68 项通过。Trellis 上下文、CodeGraph 同步、Python 语法及 Git 空白检查通过。没有新增临时单测源；本轮隔离应用进程与临时 profile/生成目录均无残留。

可复用验证示例（在仓库根运行，二进制路径替换为本轮成品）：

```powershell
# 发布包已内嵌网页；普通开发构建另加 --web-dir web/dist。
python -B scripts/project_env.py -- python -B scripts/verify_desktop.py --binary 'path/to/栖库.exe' --with-tray
```

本轮没有物理鼠标点击或 Explorer 截图验收，没有重启 Explorer/清理图标缓存，没有执行 GitHub 云端 Actions、Docker 或 Linux 实机测试。开发包复用已有网页且不含 FFmpeg，不能称为完整离线工具包。详细命令、产物摘要与边界见 `.trellis/tasks/archive/2026-11/11-19-windows-desktop-icon/research/implementation-validation.md`；本轮未处理上节记录的旧样本残留。

## 2026-11-20 多来源资源收集实施验收

新增来源、RSS订阅与候选、统一获取任务、受控执行端、网页视频/提取音频、本地登记/复制和remote复制；复用原BT选文件、发布与扫描。获取和入库分别持久化，schema v3保留旧数据，秘密独立保存。部署及参数说明见 `docs/collection.md`。

- 最终多来源真实app+worker集成32项通过，使用真实rclone v1.76.0本地alias remote，覆盖RSS/受控qB桥接、登记/复制、精确Range、幂等、新编号重复409、秘密分离、重启、worker离线读取及BT删库关联撤销和文件保留。
- 真实yt-dlp 2025.12.08与FFmpeg执行隔离1秒HTTP fixture：MP4 9263字节、MP3 2235字节完整获取、发布、实际扫描入库；媒体接口鉴权206逐字节匹配，无会话401。未放宽生产代理策略，不能称为公网站点验证。
- 真实Edge/Playwright36项通过，375/768/1024/1440及两主题、焦点/Escape、来源与订阅、实际本地入库播放、RSS到原下载选文件、响应丢失原请求重试、批次部分失败和独立列表错误。截图检查后补齐弹窗内边距，再构建复验；预期注入的中断/422/503与未处理脚本错误分别记录。
- 最终后端累计19项临时行为用例通过（自动规则另含6子场景），覆盖历史窗口、版本/目标冲突、不确定派发对账、独立入库重试、RSS编辑、媒体库删除和256项轮转、已完成BT状态镜像；worker和桌面临时行为矩阵也已通过。新增临时Go测试执行后按要求删除，保留两份可复用集成脚本。
- 原下载36项、搜种43项、托管接入35项、五媒体/音乐/备份/5GiB稀疏Range52项及发行边界76项通过。Go vet、清理后包编译、严格Vue类型检查和Vite生产构建通过；Linux amd64/arm64、Windows amd64三程序及Windows桌面入口交叉构建通过。稀疏文件只证明协议，不代表媒体性能。

真实Compose CLI规范化、固定v1/v2清单和实际inspect数据校验矩阵通过；当前Docker daemon不可用，没有构建/运行worker镜像、三容器完整停止、目标NAS权限/跨卷/网络卷、真实云盘账号或公网BT载荷验收。公网样例DNS返回`NET_IP_0004`保留地址，正确被代理拒绝；固定容器yt-dlp 2026.10.26仍待目标环境验证。Linux是交叉编译证据，未在Linux内核上执行进程组和权限测试。

详细命令、证据路径、最终修订及未覆盖条件保存在 `.trellis/tasks/archive/2026-11/11-19-resource-collection-plan/research/runtime-validation.md`、`browser-acceptance.md`、`backend-verification.md`、`worker-tool-versions.md`、`quality-review.md`。没有连接真实用户来源、部署、提交或归档任务。

## 2026-11-20 外部自动化与 MoviePilot 六项能力验收

新增 MoviePilot、AutoBangumi、Sonarr/Radarr 的固定 API 适配器、私密连接、持久动作记录及单窗口管理。接入采用“选服务→填地址和凭据→检测连接”三步，高级完成目录按需展开。MoviePilot 3.2.8 支持集成搜索、订阅、下载/暂停/继续、单文件复制整理、元数据刮削及媒体库索引刷新；原外部入口与独立完成目录预览/扫描仍保留。

- 最终真实应用连接四个本地 HTTP 协议服务，`scripts/verify_external.py --workflow` **83 项通过**。覆盖固定鉴权/路径/载荷、schema3→4保留、UUID幂等与冲突、revision、重启、不确定提交/只读对账/人工确认、秘密不进入DTO/主库/备份/日志，以及完整六阶段流程。结果位于 `.runtime/verify/external-complete-20261120/result.json`。
- MoviePilot 专项覆盖私密资源快照、一次性选择、准确下载器/hash启停、预览无副作用、整理目标实际不覆盖策略及文件版本重读、策略/文件变化拒绝、刮削覆盖确认与部分失败不确定、固定索引同步任务、限制有副作用GET自动重放，以及越界路径、过期与未知版本拒绝。整理只确认外部受理/回执，未冒充实际媒体入库。
- 最终单次实际浏览器通过真实应用API和适配器调用本地协议服务，搜索下载、订阅、暂停/继续、整理、刮削、索引刷新均保留成功提交回执；真实revision409没有新增动作，真实上游503保留旧快照且可恢复。四尺寸×两主题无横向溢出，独立检查手机明色及桌面暗色截图，无页面脚本错误。证据为 `.runtime/external-app-ui-acceptance-evidence/report.json`，passed=true、errors=[]；不含网络拦截。另有 `.runtime/external-ui-evidence/report.json` 的界面fixture覆盖UUID恢复、人工未确认、焦点/Escape及错误分区，后者仅为呈现证据。
- 独立复核执行8项临时Go行为测试后清除，修复配置根重叠、空文件版本、路径大小写/盘符根、启停回执身份、未知调度状态及秘密文件失败清理。最终 `go vet ./...`、清理后 `go test ./...`、Windows主程序构建、严格Vue类型检查和Vite生产构建通过。清理后的Go测试仅为包编译证据。Linux amd64/arm64主程序交叉构建通过。
- 本轮已有收集app+worker回归27项、下载36项、搜种43项、托管接入35项、五媒体/音乐/备份/5GiB稀疏Range52项通过。回归使用本轮前段构建，随后修改局限于新外部工作流并由最终83项和浏览器验证覆盖；此轮收集回归未重跑真实rclone或yt-dlp。

可复用后端验收命令（预先构建主程序，根目录须不存在）：

```powershell
python -B scripts/project_env.py -- python -B scripts/verify_external.py --binary .runtime/verify/nas-external-final.exe --root .runtime/verify/external-new-run --workflow
```

本轮没有连接真实用户实例、安装第三方套件或改动真实媒体。MoviePilot六阶段能力限定已核实的精确3.2.8版本，未知版本不会推断开放。索引刷新是从已配置媒体服务器同步到MoviePilot，不代表触发Emby/Plex扫盘；目标媒体服务器、插件和NAS权限仍需真实部署验收。Linux仅交叉构建，未运行Linux/Docker；稀疏Range不证明解码或吞吐性能。详细协议依据和质量记录位于 `.trellis/tasks/archive/2026-11/11-20-collection-external-api/research/`。

## 2026-11-20 密码显示与隐藏验收

登录、创建账户、确认密码及外部服务API凭据统一使用小眼睛按钮，默认隐藏，各字段独立切换；清空、重新打开及切换外部服务后恢复掩码。

- 真实Vue组件浏览器矩阵24场景通过：三类页面×375/768/1024/1440宽度×明暗主题，覆盖反复切换、原值与原生属性保持、独立状态、键盘和可见焦点、44px按钮、禁用、清空/重挂载、准确标签及提示关联、无溢出与无意外提交。
- 最终创建账户间距复验8组合通过，规则至确认标签间距均为22px；外部服务空值/非空值切换复验另8组合通过。独立375px登录抽样通过，最终手机浅色及桌面深色截图已目视检查。
- 最终 `python -B scripts/project_env.py -- npm --prefix web run build` 通过，包含严格Vue类型检查与Vite生产构建。临时测试源码已删除，浏览器已关闭；结果和截图位于 `.runtime/verify/password-visibility/`，详细记录位于 `.trellis/tasks/archive/2026-11/11-20-password-visibility/research/`。

上述浏览器检查在独立context拦截全部API，仅验证真实前端组件、原密码策略及提交值；没有向用户后端创建账户、登录或保存外部凭据，也不构成真实后端认证通过的证据。

## 2026-11-20 平台部署资源组件验收

新增 MoviePilot、AutoBangumi、Sonarr、Radarr 的固定Docker部署入口，嵌入原来源弹窗。Linux托管配置与Windows清单v3提供能力，旧v1/v2保留原部署边界；部署、组件首次配置、API认证接入和本地完成目录导入各自展示真实结果。使用说明见[组件部署](components.md)。

- 真实应用→生产私有Unix socket→隔离helper协议服务 **55项**通过：会话/来源/严格参数、GET无部署、四模板与授权、持久请求幂等、丢回执与应用重启、任务范围、层进度/游标、启动/失败重试、禁用/旧助手/离线和11秒慢响应。没有更换产品传输；Windows Python缺少AF_UNIX时用仓库内Go桥承接真正Unix socket。
- 浏览器 **30项**通过，未拦截API：实际来源按钮提交部署、层进度、刷新恢复、服务切换、503原UUID恢复、失败revision重试、首次配置入口与连接预填、空凭据默认掩码、离线仍可连接已有服务、键盘Space/Esc及焦点恢复。375/768/1024/1440×明暗共8组均为一个dialog/一个form，44px控件可达、无横向溢出；远程主机名只显示NAS端口和SSH指引。无pageerror，手机与桌面viewport截图已目视检查。证据 `.runtime/verify/cmp-1120c/browser-result.json`。
- 最新构建追加真实浏览器跨组件预填5项通过：MoviePilot→Sonarr清理旧自动入口，保留用户自填入口和手选完成目录，证据 `cmp-1120c/browser-prefill-result.json`。Linux `/collection-media/library` 自动目录由实际Vue SFC setup专项23项覆盖；后者是无DOM组件逻辑证据。
- helper六组临时行为测试与app五组代理测试通过；四组件×bind/volume模板、私密卷nonce/外来资源拒绝、GET无写、匿名探针、丢create响应对账、SQLite重开、六组件停止门禁及错误任务回执均有断言。最终SQLite专项补验锁内完整签名、不同revision无绑定及活动任务结束后不绕过状态校验新建任务。新增临时单测已清除，保留集成脚本 `scripts/verify_components.py`；浏览器、自有fixture进程和socket已回收。
- 真实Compose CLI离线规范化六组合通过：桌面v1、v2+worker、v3、v3+worker、Linux托管及托管+worker。48项桌面临时断言核验精确媒体根、只读/写入挂载、环境和角色身份；发布自检83项通过。离线规范化没有部署Docker服务。
- 本轮原功能回归：MoviePilot等外部API含六阶段 **83项**、收集app+worker **27项**、下载 **36项**、搜种 **43项**、托管接入 **35项**、五媒体/音乐/备份/5GiB稀疏Range **52项**全部通过。真实rclone、公网站点和BT载荷未在本轮重跑。
- 最终审查修复后的Go vet、清理单测后的全包编译、前端严格类型检查与生产构建通过；重新完成Windows amd64应用/桌面/助手，以及Linux amd64、arm64应用/助手交叉构建。CodeGraph同步成功。最终独立审查及补充质量检查见任务的 `research/quality-review.md`，最终协议55项证据为 `.runtime/verify/cmp-final/result.json`。

本轮未拉取或运行四个真实产品镜像、连接用户账号或修改真实媒体。Linux文件权限、Docker Desktop实际卷、首次初始化、目标NAS网络/UID/ACL、真实媒体服务器和掉电恢复仍需目标环境验收；交叉编译和协议fixture不能替代这些证据。详细命令及结果位于 `.trellis/tasks/archive/2026-11/11-20-collection-component-install/research/runtime-validation.md`。

## 2026-11-23 S01 可重放回归基线

新增有界编排 `scripts/verify_baseline.py`、长期编排自检、脚本矩阵及真实NAS验收档案模板。业务API、数据库和原有验证器在本步骤未改。使用方式见 [基线说明](baseline.md)，实际命令与产物见 `.trellis/tasks/archive/2026-11/11-23-nas-validation-baseline/implementation.md`。

- Windows本机使用同一构建实际运行两次core，各 **52项**通过，分别使用独立目录和端口；覆盖鉴权、五媒体、扫描/收藏标签进度、SQLite快照与5GiB稀疏Range。证据 `.runtime/verify/s01-core-1/`、`s01-core-2/`。稀疏文件只证明HTTP偏移，不能作为真实解码/吞吐/目标性能成绩。
- 实际领域组合 `.runtime/verify/s01-domain/run-manifest.json` 全部passed：下载 **36项**、固定外部协议与工作流 **83项**、发布边界 **83项**。前两项是实际应用与本地协议fixture；发布为既有self-test，不能冒充真实BT、第三方产品或正式发行归档验收。本次未选search/engines/components/collection，保留not_run，历史结果不并入本轮计数。
- 最终独立复核后编排自检 **39项**通过（`s01-review-selftest`），覆盖真实自有进程树/旁观进程、超时、端口冲突、非法/重复/链接及Windows路径别名、脱敏、结果分类。链接清理与证据保存的两次完整故障注入均实际exit1且清单failed/finishedAt正确，证据 `s01-review-finally-failure`、`s01-review-evidence-failure`；另 `s01-review-tool-cleanup` 核验真实工具exit0仍因清理错误整体failed/exit1并保留命令。这些是预期失败断言，不记产品通过。开发中的失败运行保留未覆盖。
- 本轮 `go vet ./...`、`go test ./...`、Windows主程序/worker构建、前端严格类型检查与生产构建通过。当前Go各包无保留单测，因此go test仅是包编译证据。所有命令经项目环境入口，可控缓存/临时目录位于仓库.runtime；未生成持久临时单测类。
- target模板实际只完成结构验证：`s01-target`中档案结构passed，M1 blocked、M2/M3 not_run，整体exit2。没有登录设备、导入通过声明或运行真实Docker。Linux实际权限/进程组、NAS卷与UID/ACL、真实媒体/浏览器性能、外部产品及隔离恢复/断电仍需目标证据；不阻塞S02本机实施。

公开证据限清单引用的脱敏日志/证据并需人工复核；不要上传含凭据和数据库的整个运行根。独立复核及调试复盘保存在S01的research目录。

## 2026-11-23 S02.1 账号迁移与凭据快照防线

S02仍在实施。本片增加schema5的账号修订、独立公开会话编号与有限客户端类别，兼容原密码/旧Cookie；登录使用bcrypt验证前的hash/revision快照条件建会话，避免旧验证线程在凭据更新后补建有效会话。在线改密、会话管理页面和离线重置尚未交付。实际设计和证据见 `.trellis/tasks/archive/2026-11/11-23-nas-account-lifecycle/`。

- 7个顶层临时Go行为测试通过，包含真正schema1/3/4增量迁移保留性、旧Cookie/重启、hash-only/revision-only/both确定性竞态、精确到期/同秒可变小数/纳秒时间、数据库约束、迁移失败回滚、新schema拒绝及单连接事务内会话重验。日志`.runtime/verify/s02-1-go-checks.log`，新增临时单测源已清除。
- 最终本机产物`.runtime/bin/s02-1-stable/nas.exe`（SHA256 `be86e7447505884e18ebacbc66d6f6fb3a85759e4f1a3970b5d3424e77a742f6`）完成账号 **43项**、受控外部API与真实schema3迁移 **84项**、核心五媒体/SQLite快照/5GiB稀疏Range **52项**回归。证据分别为`s02-1-account-final3`、`s02-1-external-4`、`s02-1-core-4`；外部协议fixture不代表真实产品实例，稀疏文件只证明HTTP偏移。
- 核心回归曾暴露存量Windows未读小正文连接重置。失败`core-1/core-3`和S01旧产物对照保留；最终统一security收尾覆盖成功202/logout及401/403/429，只在已知不超过64KiB且无Expect时有界消费剩余正文，一秒读取预算，保留原生Close语义和媒体无全局WriteTimeout。10个临时HTTP行为测试通过，覆盖重复真实短连接、部分/全部已读JSON、不完整/慢正文、keep-alive关闭与正常复用，以及大/分块/Expect跳过；日志`http-finish-go`、`http-keepalive-go`位于`.runtime/verify/s02-1-*`。临时源已删除。
- 本轮gofmt、Go vet、删除临时单测后的全包编译和Windows主程序构建通过；无保留单测的`go test`只记编译证据。集成输出经验证器脱敏，不能反推原始业务stdout不存在秘密；当前新增日志已源码核对。

独立复核另外6个顶层Go行为测试通过并清源，重建产物SHA与stable一致；新根`s02-1-review-account`、`s02-1-review-external`、`s02-1-review-core`分别43/84/52项通过，vet/全包编译/前端严格类型与生产构建通过。原始内存日志专项直接覆盖实际login/createSession路径的固定旧中文密码、bcrypt、bearer及SHA摘要、原始UA与清理错误标记，未使用持久脱敏器；不泛称所有stdout或未来接口均已动态验证。详见任务`research/quality-review.md`。S02.1无剩余确定问题，已进入S02.2；Windows本机结果与Linux/NAS实际锁、终端、权限和媒体性能验收分开记录。未操作真实账号、用户媒体、Docker或第三方工具安装。

## 2026-11-23 S02.2 在线账号安全与会话管理

设置页新增局部账号安全区域，支持原密码改密、实际当前会话与有界分页、指定会话撤销、再认证后退出其他会话。改密原子推进账号修订并撤销全部旧Cookie，要求重新登录；原弱/中文密码仍可作为原密码升级。S02.2本机实施与独立复核完成，S02.3停机离线重置继续实施中。

- 独立fresh产物`.runtime/bin/s02-2-review/nas.exe`，21,334,016字节，SHA256 `2d8c2ed03b85e9b4c1ddbcca87cda119df44f2f17cab726d509abcf056d3873a`。真实账号HTTP **75项**与核心五媒体/用户状态/SQLite快照/5GiB稀疏Range **52项**通过，证据为`s02-2-review-account`、`s02-2-review-core`；稀疏文件只证明HTTP偏移，不代表真实长媒体性能。
- 实施者9个顶层临时Go测试通过；独立复核另6个顶层行为测试覆盖双改密/CAS、撤销冲突优先级、事务失败/取消/精确到期回滚、修订溢出、原始行有界分页、双预算并发/容量、严格JSON/query与原始内存业务日志秘密检查。独立直接转译执行生产`password.ts` **54项**密码边界及32标点通过。本次生成的临时测试源码已删除；清源后全包`go test`仅是编译证据，不重复记作行为测试。
- 最终真实Edge/Playwright **138项**通过：**122真实浏览器、14受控呈现、2资产身份**，不将受控429/409/网络响应呈现算作实际后端执行。覆盖两个真实会话、DB独立核对当前身份/完整分页、400保留登录、各撤销与改密、秘密清理、迟到读取与未知写不重发、375/768/1024/1440×明暗、键盘/modal/Esc。结果`s02-2-review-browser-final`的cleanupFailed=false、frontendUnchanged=true；复制后前端资源清单SHA256为`3194b81659ed5e2a4bb045cea3460c243a6c362688c55387a14e2eee9759111a`。手机双主题、桌面暗色及两个确认框已目视检查。
- 复核真实复现“另一表单空密码框已显示时，同值清空不能恢复掩码”，以局部输入key重建修复，保留`s02-2-review-browser-empty-mask`失败根。另三类真实app+Edge故障注入证明含密码Playwright异常只记录类型、关闭失败整体failed且继续回收其余context/app，原始异常秘密不进入捕获输出/持久文本；预期failed运行不加进138项正常计数。浏览器原始内存秘密检查与已脱敏服务日志分别说明，未泛称扫描全部服务stdout。
- 账号验证器接入统一baseline的`account`组合；主线实际执行`s02-2-account-baseline` **75项**通过，其余8组not_run，不与上面的同类账号结果叠加计数。编排自检曾因固定单次心跳采样失败，诊断实测到活旁观者文件的暂时空值，改为有界有效心跳等待并保留回收断言；最终`s02-2-account-orchestrator-selftest-3` **41项**通过，历史失败和诊断保留。
- gofmt、Go vet、清源全包编译、Vue严格类型检查及生产构建、Python AST/导入/类型标注与局部空白检查通过。独立复核未发现剩余S02.2确定缺陷；报告为账号任务`research/quality-review-s02-2.md`、`browser-review.md`，编排记录为`baseline-account-integration.md`，保留S02.1旧报告。

本片没有离线CLI通过声明，未重跑的其它领域不并入本轮。真实Linux/NAS锁、终端、权限、容器及目标性能仍待相应环境独立验收。未操作用户实例/真实账号或媒体，未提交、部署或归档。

## 2026-11-23 S02.3 停机离线重置与账号最终本机验收

新增显式`nas account reset-password --data-dir <已有目录> [--password-stdin]`。维护分派先于正常配置/服务初始化；仅受支持schema5、原数据目录独占锁和唯一有效管理员可进入，短事务只更新hash/revision并删除旧会话。真实终端两次无回显确认，重定向必须显式旗标，错误/取消不启动业务。用法见[账号说明](accounts.md)，完整独立报告为`.trellis/tasks/archive/2026-11/11-23-nas-account-lifecycle/research/quality-review-s02-3.md`。

- 最终Windows产物`.runtime/bin/s02-3-review-http-final/nas.exe`，21,447,680字节，SHA256 `8bc6a1a144d86bd0a65e38bafc9f1388b21bf2545c9a29168d92ebdf0dbf135a`。同一产物独立账号**157项=在线83+离线74**、核心媒体**52项**通过，根分别为`s02-3-account-review-http-final`与`s02-3-core-review-http-final`。核心含五媒体、真实FFmpeg、状态/SQLite快照和5GiB稀疏Range；稀疏文件仅证明HTTP偏移，进程Job回收不是正常停服证明。
- 主线最后真实执行统一baseline的account组合，`.runtime/verify/s02-3-baseline-account-review-http-final/run-manifest.json`为passed；实际子结果157=83+74、offline requested/passed与覆盖标记均真、子进程正常exit0、相同产物SHA/大小，其余8组not_run。此轮重复账号不叠加到独立157项。编排自检44项、72个覆盖负例与变异检查见账号任务`research/baseline-account-integration.md`，不把负例重复计入44项。
- 独立复核修复bcrypt.Cost宽松预检：四个显式兼容版本、精确长度、两位ASCII成本与53字节bcrypt-base64先核对；尾缀/非法salt/digest/未知版本/带符号成本均拒绝且库不变。新增临时Go行为测试三批共九个顶层组通过并删除本轮源，清源全包`go test`只记编译。
- 保留旧候选57项后WinError10054的真实失败与30次定向29个413/1个RST对照。最终账号局部已知超64KiB分支以最多65,537实际字节、250ms局部deadline经真实MaxBytesReader收尾；共享小体defer、大体/未知/Expect skip和媒体超时不改。新产物100次独立短连接逐次413、逐次health200，无补发；分片、1TiB声明停滞、Expect首状态非100、chunked、提前EOF及精确64KiB通过。Go原生可能另加500ms半关闭等待，不能把局部预算说成整连接期限或任意网络必达保证。
- 真实Windows Console **11场景**通过，两提示分别覆盖KEY_EVENT Ctrl+C、系统CTRL_C_EVENT、Ctrl+D，另含确认不符、管道未EOF取消、终端加stdin旗标拒绝、32标点/退格和CRLF成功。模式准确503→1008→503；原始双流与可见viewport先扫描再保存安全证据，屏幕范围不扩称全滚动缓冲。真实ACL拒绝写和完整描述符长度/字节恢复通过；目录别名Junction同锁竞争通过，文件symlink实际创建返回WinError1314，仅记录替代覆盖。
- gofmt、Go vet、清源全包编译、严格Vue类型检查及Windows/Linux双架构构建通过；本片未改前端，不重复汇总历史浏览器138项。实际工具链**Go1.27.4 windows/amd64**，`go.mod`语言声明为**1.26.0**。Linux amd64产物SHA `509c94eabe0b4d166f5f0cf196f986d6ba6cd323ff4aad6d47517b9beead3a10`，arm64为`522c8cc2f71dab710d2c8fac70596f4b40e079b1c521b5b89aeb6166009bc5c2`；两者仅交叉编译，未执行。

S02按`local_complete_target_pending`记录本机完成。真实Linux/NAS锁、终端、权限、目标文件系统和部署门禁仍待验；事件接入由S04后续联调。所有本地命令经项目环境入口，未修改用户级环境、真实账号/媒体或Docker，未提交、部署或归档。

## 2026-11-23 S03.1 共用快照与独立只读检查

旧`GET /api/backup`已复用唯一快照租约：一次带context的VACUUM INTO、受限临时目录、精确成员与文件身份检查、只读SQLite结构/页长/完整性/外键核验及固定64KiB流式摘要，校验后使用同一只读句柄下载。GET/HEAD、原响应头及竞争409保持；schema仍为5，没有交付定时持久备份、恢复CLI或UI。正式契约见`.trellis/spec/backend/backup-contract.md`，完整独立报告为`.trellis/tasks/archive/2026-11/11-23-nas-backup-recovery/research/quality-review-s03-1.md`。

- 独立复核修复未知目录的无界`ReadDir(-1)`，改成最多读取两项。真实2048未知成员反例检查实测39次分配，清理拒绝后2049成员完整保留、锁释放；39不是跨平台固定承诺。最终临时Go行为测试**8顶层组/22子场景**通过，覆盖并发Close/竞争、身份替换、权限/Sync/Close/删除/空间故障、真实SQLite反例、预算与取消、64MiB真实生成中取消及Windows实际DACL/只读检查。30个pass事件不计为30条独立断言；两份本轮临时源码已精确删除，详细证据`s03-1-review-behavior-final`。
- 最终新Windows产物`.runtime/bin/s03-1-review-final/nas.exe`为**21,551,616字节**，SHA256 `49754b278cfb26c3725efbcf2f45d462fbda72617eb7442859f5a21e0b40e790`。该同一产物在全新隔离根独立完成备份**38项**、账号**157=在线83+离线74项**、核心媒体大文件**52项**。证据依次为`s03-1-review-backup-final/result.json`、`s03-1-review-account-final/result.json`、`s03-1-review-core-final/run-manifest.json`；core完成时间为原始UTC `2026-11-23T04:23:33.947+00:00`，其余8组not_run。实施者旧SHA `6915b06f8ab0f46bd4be43218fe1208f2e81e148471b2f4479ac4e4d35c815d7`的自查保留为历史，不与新SHA累加通过数。
- 备份专项有真实慢HTTP租约/第二请求409/断连清理重试、真实收藏进度事务及独立下载摘要核对；单连接VACUUM期间其它SQL可等待，不称真正并行写。自有隔离Console **3次CTRL_C_EVENT正常停服**，应用强制回收**0次**、`cleanupFailures=[]`，含慢下载中停止、DB/锁释放、原端口释放、同根立即重启和未知sentinel保留。原始应用双流秘密检查先于脱敏。core的OwnedProcess Job回收只记资源回收，不算正常停服证据；5GiB稀疏Range仅证明HTTP偏移。
- gofmt、vet、清源全包编译、Vue严格类型检查和Python AST通过。实际Go工具链为**1.27.4 windows/amd64**，语言声明1.26.0。Linux amd64交叉产物21,350,440字节、SHA `d79616cb6048eee9c08233f053e24b30a3e712c6a92ccd27017d828a04e23ea8`；arm64为20,060,219字节、SHA `899f2bffac5a5a2bbbacdee15cdfd89b0cdd81d8d88f8b8e7d3450a80622d834`。它们未执行；checks证据`s03-1-review-checks-final/result.json`。清源后的无测试全包go test只记编译。

S03.1按`local_complete_target_pending`记账，S03整体仍实施中。真实Linux/NAS权限、挂载/多卷、FULL/IOERR、拔盘/断电和大库性能待验。DB包含敏感索引、口令/会话哈希与私密引用，database-only不代表公开或整栈备份；本片不撤销快照旧会话，独立恢复准备仍属后续片。未操作用户实例、真实账号/媒体或Docker，未提交、部署或归档。

## 2026-11-23 S03.2.1 备份存储与离线维护兼容

正常启动新增 raw schemaV6 五张 STRICT 表及默认关闭的策略/未绑定store单例，同笔事务推进头版本6；重启保留storeId。没有创建持久备份根、启用策略或新增API、执行器、调度、轮转。当前快照checker只接受6；离线账号支持显式集合{5,6}，并要求事务实际user_version与预检完全相等。正式契约见`.trellis/spec/backend/backup-storage-contract.md`，独立报告为`.trellis/tasks/archive/2026-11/11-23-nas-backup-recovery/research/quality-review-s03-2-1.md`，SHA256 `0506957e6e2e1a461fc4e7362dbf40fda52c6fb9d27e80812f912b3e3211dded`。

- 独立检查用真实伪6快照复现隐藏生成列漏检，将`pragma_table_info`修为`pragma_table_xinfo`并逐列要求hidden=0、精确字段名/声明类型，保留STRICT和两单例检查。该探针不证明全部DDL约束/索引语义。最终Go行为**8顶层组、653通过叶子子场景、0失败**；658个带斜线pass事件含5个嵌套容器，不记为叶子或断言。证据`s0321-review-behavior-final`含实际事件与计数审计、原始秘密扫描通过；临时源按SHA核对后精确删除。
- fresh Windows产物`.runtime/bin/s0321-review-final-pass/nas.exe`，**21,581,824字节**，SHA256 `18a0a77fe0c10256e7eb406d0b07f64210901b8320012a78f2b02fc810a188cd`。同一产物完成storage **17项**、backup **38项**、account `--offline` **162=在线83+离线79项**、core `--large-file` **52项**；对应证据根为`s0321-review-storage-final`、`s0321-review-backup-final`、`s0321-review-account-final`、`s0321-review-core-final`。不与实施者自查或旧片相加。
- storage覆盖真实v5结构迁移、旧Cookie/业务保留、冲突全回滚、future7拒绝、默认不建根和重启身份稳定。离线维护在真实5/6中成功及双向版本漂移拒绝，即使schema cookie不变也不得写；非空备份域/授权/ownership和pending sentinel保留。13条真实Console记录的原始及可见屏幕秘密扫描、实际ACL写拒绝与完整恢复通过；不把可分享脱敏日志扩大成所有线上原始流的秘密证明。
- storage/backup分别**3次真实Console正常停服、0次活应用强制回收、cleanupFailures=[]**，原始日志先扫描后脱敏；core仍为OwnedProcess/Job回收（退出1、owned-tree-reclaimed），不算正常停服或泛称全部进程0次强制。最终两个本轮Windows产物确切路径活进程0、源码漂移[]、临时源0；实际总审计结束`2026-11-23T05:07:11.046614+00:00`。证据`.runtime/verify/s0321-review-checks-final-pass/final-audit.json`。storage/backup/account结果自身没有finishedAt，不从mtime补造。
- gofmt、Go vet、清源全包编译、Python AST/类型标注、Vue严格类型和局部空白检查通过，清源go test无测试只记编译。Go工具链1.27.4、语言声明1.26.0。新Linux amd64交编产物21,377,958字节、SHA `80018064e68585b27b6cfc1421dc506b4220dfcb0a2028da3e9b7e9ec5fb7ba1`；arm64为20,063,537字节、SHA `ac22498c66801c37d509c341d8cc15b667dde1829a4b10b0499f0289ca1caeb7`，均未运行。
- 失败历史保留且不累加：独立首轮`behavior-1`有extra-hidden叶子及其顶层失败（338通过叶子+5容器）；独立工程首轮误把git退出0的LF/CRLF stderr提示当失败，仅修runtime判定，在全新checks/artifacts根重跑。实施者storage首次因sqlite_sequence无序比较假失败，9项已完、2正常停服及**1次自有活应用强制回收**单列；core首次漏FFmpeg参数blocked、产品未运行。完整证据及自查旧SHA见独立报告，不覆盖旧根。

随机失败验证只证明可返回的注入Reader EOF/short可回滚；固定Go默认crypto/rand.Reader底层熵灾难可能runtime fatal，未动态验证其崩溃恢复，也不承诺受控返回。200运行/64所有权/2048有效键和跨表关系仍留后片服务。S03.2.1记`local_complete_target_pending`，S03整体未完；真实Linux/NAS、FULL/IOERR、拔盘/断电、多卷及生产大库性能仍待验。所有命令经项目环境入口，未提交、部署、归档或操作用户实例。

## 2026-11-23 S03.2.2 受控备份根与平台发布

新增`NAS_BACKUP_DIR`静态配置、根/锁/marker身份核验、严格owner/manifest格式及Windows/Linux无覆盖发布；保持包内能力，正常disabled/unbound启动不探测或创建备份根。未开放API、执行器、启用、调度、持久下载或轮转。正式契约为`.trellis/spec/backend/backup-publish-contract.md`；独立报告`research/quality-review-s03-2-2.md`位于S03任务下，115行/15,581字节，SHA256 `4baa31ee219316e75e2290f12f37201d97ca0f81a66d090386d81b069835bbdb`。

- 独立修复Windows扩展名前ASCII空格绕过设备名检测（32个原始red反例及4个合法名称正例保留），以及Linux首次Stat失败丢弃Close错误。后者仅静态核对/交编。最终行为证据`s0322-review-behavior-final`，实际UTC `06:05:45.664895`至`06:06:14.115372`，**24顶层、257叶子、0嵌套容器、0 skip**；5个无子测试顶层单列，不能并入叶子或与旧轮相加。47个叶子及2个无子测试为checker新增，其余以独立前缀/新根复用回归，不称全部全新设计。
- 真实Windows核验包括零共享锁/零数据Stat、junction换根及恢复后sticky阻断、未知深树49节点DACL/内容前后不变、owner实际占用句柄证明末删、目标损坏和最终移动/Close未知保同ID。没有文件symlink创建权限，不计该产品场景；SYSTEM同SID分支覆盖不代表真实SYSTEM运行。源借用同App唯一快照，不重开/Close/转属。
- 最终Windows产物`.runtime/bin/s0322-review-final/nas.exe`，**21,593,600字节**、SHA256 `9839729e64f80e052f6e5acd3114e251f8fa5fbffad8276753d2a15148a43137`；同产物四新根`s0322-review-storage-final` **17项**、`s0322-review-backup-final` **38项**、`s0322-review-account-final --offline` **162=83+79项**、`s0322-review-core-final --large-file` **52项**通过。core实际完成UTC `2026-11-23T06:08:46.306+00:00`；其它结果无finishedAt，不从mtime补造。
- storage/backup共**6次真实Console CTRL_C_EVENT正常停服、0次应用强制回收、cleanupFailures=[]**；core服务退出1、owned-tree-reclaimed仅记自有Job回收。慢下载取消后锁/DB/监听释放及同根重启通过。5GiB稀疏Range仍只证明偏移，非解码/大库性能。
- gofmt、vet、清源go test包编译、空白检查、22份Python AST/方法注解、Vue typecheck/build和三平台fresh构建通过，工程证据`s0322-review-checks-final`。Linux amd64为21,379,424字节、SHA256 `c2fda79fb9f8a0715db24acaac047951fbe2400538ec67a43918d679a4a11752`；arm64为20,067,563字节、SHA256 `c76435628240db221a1511cfe23dd53f8c485bc7cae2e9bcc2ab9edb95929486`，均仅交编。四份临时Go源按最终SHA保存txt后精确清除；193行产品源清单SHA256 `0dd6d62aa89118b7e40e6291b23f38d9ea95780eb220f01dac2471734c08d199`。
- checker最终audit实际UTC `2026-11-23T06:10:08.902760+00:00`；主线另从原始事件重算计数、重算193源及三产物、核四回归同产物/临时源txt摘要和确切二进制路径活进程，证据`.runtime/verify/s0322-mainline-closeout/evidence-readback.json`为passed。sourceDrift=[]、临时源0、确切活进程0。行为/工程及storage/backup先扫描原始输出再存脱敏证据；账号离线13条Console原始流/可见viewport另有检查，不把在线脱敏日志扩大成所有秘密的原始证明。
- 原始red、深树夹具权限设置失败、第二全量轮及实施者旧失败/自查全部保留，均不与最终轮相加。主线复盘位于任务`research/root-publisher-debug-retrospective.md`，防止重用Go junction假设或重设已有根的继承DACL。所有本地命令经项目环境入口，没有改用户环境、提交、部署、归档或操作用户实例。

本片记`local_complete_target_pending`，S03整体继续。目标事后余量不是源前峰值准入；后者、原ID无source对账及执行器属S03.2.3。真实Linux ext4/XFS/NAS、多卷/FULL/IOERR/拔盘、真实大库、进程崩溃恢复、系统崩溃及物理断电仍待验；写穿/同步协议成功不构成断电保证。

## 2026-11-23 当前修改的 Windows 可用开发包

按用户“快速在当前修改上形成一个可用版本”的新优先级，本轮交付已验收 S03.2.2 源码的成品，S03.2.3 三份未接线草稿逐字节保存 `.go.txt` 后仅精确移出自有编译路径；没有回退既存产品修改或开放未完成 API。交接报告为 S03 任务 `research/s03-2-3-draft-checkpoint.md`（SHA256 `44d640541b56f6a2114b699778f6fa7a8e7439da7ef11a2eb16b147f8716ee06`），原产品193项源摘要无漂移。

- 前端 typecheck/build、清源Go包编译通过，原12包均无测试文件，不计作新增行为测试。现有 release.py 使用本轮 web/dist、新鲜源码与 webembed 标记生成两 EXE；没有重用上轮二进制。
- ZIP为 `bin/releases/usable-20261123/qiku-0.1.0-windows-amd64-development.zip`，13,434,468字节，SHA256 `63fae8eda5f9b5b3e693350951ecbd25a9b84f0104b0309f93b82ae33bb72c74`；已解压至 `bin/usable-20261123/`。开发包未捆绑FFmpeg/ffprobe，不能作为完整离线包。操作说明见[当前可用构建](usable-preview.md)。
- 实际成品 nas.exe 为15,505,920字节，SHA256 `8b5f58c721573387c9133134ada1e3fd79249db329b27deec7aa4e465579156e`；同一个成品在四个新隔离根的 core52（`--large-file`）、backup38、account162（`--offline`）、storage17共269项通过。core使用显式本机FFmpeg/ffprobe，5GiB稀疏样本只证明偏移协议。证据为 `.runtime/verify/usable-20261123-{core,backup,account,storage}/`。
- 成品栖库.exe 为15,735,296字节，SHA256 `ba0c2a5cb3afdf278f710cfd4ea1e15aa78ee2053dff71adbcdf10d093258220`；verify_desktop.py 省略 web-dir 与 with-tray，实际 embedded/headless 模式通过17类检查：中文路径/工作目录、端口避让、内嵌HTML/健康、IPC/单实例、慢流中断、退出释放、原位覆盖及同配置立即重启等。两次退出耗时0.029/0.017秒；不代表所有设备停服上限，本轮未实际操作托盘菜单。脚本临时夹具已自行回收，主线按实际工具stdout保存在 `.runtime/verify/usable-20261123-mainline/desktop-observed-result.json`，不冒充脚本原生持久结果。
- storage/backup共6次真实Console正常停服、0次应用强制回收、cleanupFailures为空；core的自有Job回收单列。主线 readback.json 实际UTC `2026-11-23T06:31:29.992738+00:00` 为passed：四套同成品、193源零漂移、归档与包内摘要吻合、三草稿编译源0、确切交付产物活进程0。没有覆盖旧S03.2.2的历史证据。
- 本轮轻量独立检查记录在 S03 任务 `research/quality-review-usable-20261123.md`；仅检本次交付完整性，不重复计入旧S03.2.2行为数，不代替未来S03.2.3完整门禁。没有新增产品契约，因此正式backend备份spec保持原已验收内容，新增启动说明与本节记录。

当前包是Windows本机开发可用版本；真实NAS/Linux运行、Docker部署、介质故障和断电未作为本轮通过项。策略仍关闭，定时、手动持久运行、历史下载、轮转和恢复准备仍留后续。未自动提交、部署、停止用户实例或修改用户配置。

## 2026-11-25 UAV 四站视频搜索下载插件

新增可选 `uav` 来源，固定适配 Jable、MissAV、Hanime1、Huangguo（黄果）。黄果按实际单集搜索和下载；预览、稳定请求编号、取消/重试、发布与视频扫描沿用原收集链路，SQLite 保持 schema 6。配置与使用见 [uav.md](uav.md)，正式契约见 `.trellis/spec/backend/uav-contract.md`；最终报告位于 `.trellis/tasks/archive/2026-11/11-25-uav-downloader-plugin/research/mainline-verification.md`。

- 最终 Windows 主服务/worker 位于 `.runtime/bin/uav-final-20261125-2/`。同批产物通过四站协议集成 **77 项**、浏览器 **42 项**、JMComic 回归 **66 项**；统一 baseline 的核心媒体 **44 项**、资源收集 **27 项**、发布边界自检 **83 项**通过。证据分别为 `.runtime/verify/uav-final-{protocol,browser,jmcomic,baseline}-20261125-1/`，浏览器子目录为 `browser-111932`。协议集成使用真实应用/worker/FFmpeg及离线桥接/下载器替身，不代表真实站点传输。发布自检也不代表已生成发行归档。
- 独立质量复核最终 **13 个测试函数、22 个真实 yt-dlp 下载场景**通过：5 个成功、17 个预期拒绝。覆盖生产认证代理、真实 TLS、CDN 逐跳作用域、AES 密钥、缺片、截断、Range 和 chunked 正常/短/长响应；另以真实 8 秒 TS 和约 1.96 秒可解码截尾反例核验时长门禁。初期另有 9 个跨层契约/处理器测试函数通过，两个阶段分开记账。证据 `.runtime/verify/uav-independent-quality-20261125/`；全部生成的临时单元测试源码已删除，保留非编译文本与日志供复验。
- 真实固定 UAV 包离线验证四站搜索/解析/空页各 4 例、无效分支 24 例及重定向 2 例；真实原生 HLS/AES 与本地解码通过。实际环境是 Python **3.14.4**、UAV **3.8.4**、yt-dlp **2026.10.26**，不是 Python 3.12 运行验收。Linux CPython 3.12 amd64/arm64 各 20 个锁定 wheel 的选择与哈希下载通过；未执行 Linux Python、容器或 NAS。
- 最终 Go vet、清源后的全包编译、gofmt、Python AST、Vue 严格类型检查和生产构建通过。Windows 与 Linux amd64/arm64 的主服务/worker 共 6 个产物构建成功；Linux 仅交叉编译。最终工程门禁 `.runtime/verify/uav-final-checks-20261125-3/result.json` 为 passed，关联第 2 轮实际构建日志与摘要；源码及产物无漂移。早期磁盘不足、工具路径和换行检查设置导致的失败均保留，详情见最终报告，不计为通过。

HLS 解码时长下界容差为 `max(0.5 秒, EXTINF 总时长的 2%)`，只能拒绝明显丢尾；直链 MP4 没有可信预期时长，传输/解码成功不能证明原片全长。真实公网搜索下载、Docker 镜像运行和物理 NAS 验收仍未执行。最终自有浏览器/服务已回收；未自动提交、部署或归档任务。

最终主线回读 `.runtime/verify/uav-mainline-final-audit-20261125-1/result.json` 为 passed：结果计数、同批产物、独立复核源码与最终源码一致；临时测试、零长度改动文件和确切最终产物活进程均为空。任务保留为 review，等待用户审阅提交。

## 2026-11-25 SupJav 第五站增量

在已提交四站的基础上接入 SupJav，支持关键词分页搜索、规范数字编号、元数据预览、持久下载任务、视频库扫描及原播放器。自动按 EVS/FST/VAS/LUC/VOE/TV/ST 尝试线路；传输或内容错误可清理暂存后换源，取消、存储/预算、异常暂存和进程回收错误会终止。上游、依赖和 schema 6 保持原固定版本。

- 同批最终产物位于 `.runtime/bin/supjav-20261125-1/`，通过五站协议集成 **102 项**、浏览器 **47 项**、JMComic **66 项**；核心媒体 **44 项**、资源收集 **27 项**、发布边界自检 **83 项**通过。对应证据为 `.runtime/verify/supjav-{protocol,browser,jmcomic,baseline}-20261125-1/`。浏览器覆盖四种宽度和明暗主题，黄果及 SupJav 样例实际入库并由原播放器打开；主线已查看手机、SupJav 搜索和播放器截图。桥接/下载器协议替身与真实站点证据分开记账。
- 固定真实 UAV 包离线检查：五站 search/resolve/empty 各 **5**，bad **30**、重定向 **2**；SupJav 七种 provider、**10** 个 fallback、**3** 个分页反例及 **16** 个私有输入/编号边界通过，证据 `.runtime/verify/supjav-implementation-20261125-1/bridge.log`。
- 独立复核 **18 个顶层测试、68 个子场景**通过，其中 **44 个真实下载器场景**分为 SupJav **22** 和原 relay **22**。真实生产获取链路覆盖普通/PNG 包装 TS、AES 显式/默认 IV、轮换密钥、损坏尾包、短传输、缺片及原 Range/CDN 范围；修复并复测 TS 适配字段长度的三个结构反例。日志、非编译源码文本与摘要见 `.runtime/verify/supjav-quality-20261125-1/`。进程回收失败传播仅静态追踪，未做实际故障注入。
- 前端严格类型检查与生产构建、清理单元测试后的全仓 Go vet/编译及 6 个 Windows/Linux amd64/arm64 主服务/worker 构建均通过；Linux 仅交叉编译。工程门禁分别为 `.runtime/verify/supjav-{frontend,build}-20261125-1/`，最终格式、AST、Trellis 上下文、源码/产物摘要和进程清理审计见 `.runtime/verify/supjav-final-audit-20261125-1/`。新增临时单元测试源码已删除，保留可复验文本。

固定下载器不逐字节验证 AES 的 PKCS#7 填充；若改变填充后仍得到相同 TS 明文，后续结构与解码校验无法识别。仍未执行真实公网站点/CDN 搜索下载、Docker、Linux 运行或物理 NAS 验收。完整本轮报告为 `.trellis/tasks/archive/2026-11/11-25-uav-downloader-plugin/research/supjav-mainline-verification.md`，任务保留 review；未自动提交、部署或归档。

## 2026-11-25 JMComic 高级搜索与下载扩展

在原可选漫画插件上新增四种排序、四种时间范围、全本／选章预览与下载、最多十本独立批量、逐页进度和显式失败后的可信页面复用。进度字节包含复用图片，不是网络流量；恢复以完整图片页为单位，不是 HTTP 字节断点续传。固定依赖仍为 `jmcomic==2.7.12`，schema 仍为 6。使用与同步升级要求见 [jmcomic.md](jmcomic.md)，最终报告为 `.trellis/tasks/archive/2026-11/11-25-jmcomic-advanced/research/final-validation.md`。

- 独立检查后统一构建 `.runtime/bin/jmcomic-advanced-final/`：高级应用／worker 协议 **144 项**、高级浏览器 **50 项**、原漫画协议 **66 项**、原漫画浏览器 **38 项**、UAV 五站协议 **102 项**全部通过；同批产物的核心媒体 **44 项**、资源收集 **27 项**、发布边界自检 **83 项**通过。协议和浏览器使用实际应用、worker、媒体发布／扫描／阅读与离线上游协议 fixture，不代表真实站点传输。高级协议另覆盖总页数不变但分章从 2+2 变为 1+3 的拒绝场景。
- 固定真实 JMComic 依赖离线桥接 **22 个检查点**通过，执行真实客户端、下载器、图片解码及筛选／选章钩子，禁止真实网络。实际验证三页可信复用、仅一页新传输，以及损坏页重新获取、元信息／请求绑定／页面来源漂移、硬链接／额外文件和总预算拒绝。证据 `.runtime/verify/jmcomic-real-bridge-b2944294a242457a83df76bbfb410107/report.json`，与协议 fixture 分开记账。
- 浏览器覆盖 375／768／1024／1440 四种宽度、明暗主题、焦点／Escape、慢响应隔离、超预算后选章入库阅读、真实获取中的原生进度条，以及批量部分失败、未知结果过期后原 body／UUID 重试和成功项不重发。最终高级及原浏览器证据分别为 `.runtime/verify/jmadvanced-final-browser-20261125-1/advanced-browser-153252/` 与 `.runtime/verify/jmadvanced-final-oldbrowser-20261125-1/browser-153252/`；已人工回读手机目录、长标题、部分失败和进度截图。
- 最终 Go vet、清理临时测试后的包编译、gofmt、Python AST、Vue 严格类型检查及生产构建通过。Windows 与 Linux amd64／arm64 主服务和 worker 共六个产物构建成功；Linux 仅交叉编译。工程证据 `.runtime/verify/jmadvanced-final-checks-20261125-2/result.json` 为 passed，记录源码／产物摘要；临时测试和源码漂移均为空。

最终高级协议证据为 `.runtime/verify/jmcomic-advanced-20261125T073227515799Z-1ec0d7/`；原漫画、UAV 与 baseline 分别为 `.runtime/verify/jmadvanced-final-{jmcomic,uav,baseline}-20261125-1/`。早期 fixture 格式、Windows 快照替换冲突及辅助工具路径失败均保留并说明修复，未混入最终通过数量。真实公网站点、账号、Docker、Linux 运行及物理 NAS 未实测；账号／Cookie／收藏夹、PDF／ZIP 与任意上游插件仍未开放。本轮自有服务和浏览器已关闭，临时单元测试源码已删除，任务进入 review；未自动提交、部署或归档。


## 2026-11-26 Windows 程序同级 .env 配置

Windows 桌面现在读取真实 `栖库.exe` 同级的可选 UTF-8 `.env`。明确 CLI > 进程环境变量（按存在性，包含空值）> `.env` > 保存配置 > 默认值。桌面配置、BT、共享应用与托管 worker 使用同一启动快照，不修改全局环境；程序内重检不重新读取文件。托管 worker 允许项与固定路径、Docker 空 env-file 合同保持不变。Windows 专用源码示例 `.env.windows.example` 在发行包中命名为 `.env.example`，不附带活动 `.env`。

- 临时 Go 行为测试 5 组（含 24 个解析子用例）通过，覆盖有界解析、空值/大小写优先、快照独立、app 与 v1 迁移、worker 允许项和路径边界。测试源码已精确删除；清理后全包 Go test/编译和 vet 通过。独立复核重复 vet/test、gofmt 和 Python AST，并独立重跑新 `.env` 集成 11 组全部通过。
- 真实 Windows `.env` 集成 11 组通过：EXE/CWD/profile 定位、BOM/CRLF/中文路径、CLI/环境/文件优先、变量不展开、格式/编码/大小/文件锁错误、不泄露值、实际 app 参数、真实视频 worker 开关与配额、固定路径保护、内部快照和坏文件 status/quit。`true` 的本地缺依赖状态与 `false`/空值被区别验证，不将缺依赖宣称为视频已就绪。
- 同批内嵌桌面 EXE 通过原桌面 20 类回归及 10 种图标，原托管 worker 11 类回归；发布边界 131 项及实际开发归档 24 份文件校验通过。原生慢流/空闲退出 0.112/0.028 秒。Windows 示例字节与源码一致、归档不含真实 `.env`；两脚本 AST 及 Linux amd64/arm64 的主服务、worker、桌面占位入口共 6 个交叉构建和桌面包编译通过。
- 证据目录 `.runtime/verify/windows-dotenv/`；设计、实现和独立检查报告在 `.trellis/tasks/archive/2026-11/11-26-windows-dotenv/research/`。仅验证离线 Windows 应用/worker 与配置，不包含完整私有 Python/FFmpeg 依赖、真实站点、Docker 部署、Linux 实际运行或干净 VM 验收。未自动提交、部署或归档。

## 2026-11-26 Windows 程序同级用户配置目录

Windows 桌面默认 profile 改为真实 `栖库.exe` 旁的 `qiku-data/profiles/native`，原生数据库默认位于其 `data`；Docker 本机 profile 独立，业务命名卷不变。显式目录与保存配置优先级不变；不自动迁移旧 C 盘数据，无权限时明确提示 `--profile`，不回退用户目录。升级保留完整 `qiku-data`，移动程序不改写已保存的绝对业务/媒体路径。

- 最终真实内嵌 GUI 产物完成 20 类桌面回归及 10 种图标检查，实际 worker 完成 11 类托管回归，包含不传 `--profile` 的实际默认布局。实际 Windows DACL 拒写、无回退、显式可写目录启动通过；稀疏慢流/空闲退出 0.090/0.048 秒，包含 EXE 原位更新与配置/账号重启保留。
- 临时 Go 行为 3 顶层组/5 子场景、gofmt、全包 vet、清源包编译、Python AST、Vue 严格类型/生产构建、发行边界 131 项和实际归档 23 文件校验通过。临时单元测试已删除。Linux amd64/arm64 CLI、worker、桌面占位入口共 6 个产物仅交叉编译，未运行 Linux。
- 最终 EXE SHA-256：`b34ae1803ba0b505717e37fe9fa178b5cd36945cc49711c28ded9dd3f3b258b1`；归档 `.runtime\releases\windows-portable-profile\qiku-0.1.0-windows-amd64-development.zip` 为未附 FFmpeg/可选 Python 的开发验证包。原始总报告 `.runtime/verify/windows-portable-profile/final-result.json`，完整说明 `.trellis/tasks/archive/2026-11/11-26-windows-portable-profile/research/final-validation.md`，独立审查同目录 `quality-review.md`。
- 初轮整根 LOCALAPPDATA 哨兵因默认浏览器的 Chrome Crashpad 缓存误报，已保存成员证据、修正为栖库专属目录断言后重跑通过。干净 Windows VM、完整离线工具/插件包、真实公网站点、Docker 部署及真实 Linux 未实测；未自动提交、部署或归档。

## 2026-12-01 UAV 视频搜索/预览诊断

UAV 桥接、worker 和应用 API 现在传递同一条经过筛选的中文诊断；worker 与应用结构化日志记录具体 `reason` 和站点/视频编号或页码，不记录搜索词。缺失或含路径、URL、凭据标记、控制/格式字符的诊断回退为通用中文提示。预览对话框现有错误框直接显示 API 的 `error` 文本。

- 最新专用构建位于 `.runtime/bin/uav-diagnostics-20261201/`。`scripts/verify_uav.py` 在该批真实应用、worker 和 FFmpeg 上通过 **109 项**隔离协议集成断言，覆盖具体搜索/预览原因、两端日志字段一致、关键词不入日志、不安全路径/凭据不进 API 或日志，以及原下载、发布、取消、重启和恢复回归。证据位于 `.runtime/verify/uav-diagnostic-recheck-20261201-1/result.json`；真实 UAV Python 上游桥接和站点网络由固定离线协议 fixture 代替。
- `scripts/verify_uav_browser.py` 使用同一批应用/worker 通过 **48 项**浏览器断言，覆盖受控 HTTP 422 的具体诊断文本展示，以及五站选择、四种宽度、两种主题、预览、入库和播放。证据位于 `.runtime/verify/uav-diagnostic-browser-20261201-1/browser-085612/result.json`。UI 错误用受控路由响应验证，不作为真实站点错误证据；本轮隔离服务已停止。
- Go `test ./...`、`vet ./...`、主服务/worker 构建，以及 Vue 严格类型检查和生产构建通过；桥接安全映射另由 `verify_uav.py` 直接调用 `safe_bridge_error` 覆盖安全中文原因、超时、路径/凭据和控制字符。

本机 Python 3.14.4 未安装 `curl_cffi`、`m3u8` 与锁定的 `uav-downloader`，因此未运行 `scripts/verify_uav_bridge.py` 的真实上游解析全套。没有真实站点访问、Docker 或目标 NAS 验收；离线集成/浏览器结果不代表这些环境。

## 2026-12-01 JMComic 下载错误诊断

参照 UAV 诊断链路，JMComic 桥接现在将已知异常映射为固定中文错误 JSON；worker 校验唯一错误字段及文案白名单，应用再次校验后保存同一原因到持久任务和事件，并在两端输出中文失败日志。任务对话框沿用现有消息展示。异常原文、路径、URL、凭据、未知字段、重复键、转义重复键和大小写别名均不能透传。

- 最终真实应用/worker 协议集成 **73 项**通过，覆盖 operation/task/event 原因一致、两端日志脱敏、安全回退、失败不发布和显式重试；证据 `.runtime/verify/jmcomic-diagnostic-review-integration/result.json`。该工具 fixture 不执行 Python 桥接。独立审查用实际 subprocess 复现并修复三种字段覆盖问题，13 个 worker 场景和 21 条 app 不安全消息样本通过；临时单元测试已删除，报告及构建摘要见任务研究目录和 `.runtime/verify/jmcomic-diagnostic-review/`。
- 仓库私有 Python 环境安装锁定哈希的 `jmcomic==2.7.12` 及依赖后，真实客户端、下载器、解码、缓存/预算和异常类型离线验证通过，网络调用为零；证据 `.runtime/verify/jmcomic-real-bridge-15be5c46cbe7486e909048ac1a68ea2a/report.json`。域名发现、元数据、搜索及图片传输均被明确替代，不能作为实时站点证据。
- 原高级漫画 **144 项**、原收集 **27 项**、核心基线 **44 项**和发布边界自检 **131 项**通过；Go 全包 test/vet、主服务/worker 构建、Vue 严格类型与生产构建、格式检查通过。最终严格信封源码已重建 worker 并重跑受影响的 73 项集成；其他回归在本轮前一批源码/产物上执行，精确路径和边界见任务 [verification.md](../.trellis/tasks/archive/2026-12/12-01-jmcomic-download-error-diagnostics/verification.md)。

本轮没有前端改动或新增浏览器验收，没有实时漫画站点、Docker、Linux 运行或目标 NAS 验收；所有隔离服务均随验证退出。任务记录见 `.trellis/tasks/archive/2026-12/12-01-jmcomic-download-error-diagnostics/`，未自动提交、部署或归档。

## 2026-12-08 NAS 内容回收站与页面保留期设置

管理员现在可从详情将普通媒体实体移入同卷回收目录，在回收站恢复或确认永久清空。设置页及回收站页提供 **1–3650 天**的保留期配置，默认 **30 天**，保存至 SQLite 后立即作用于新删除条目；旧条目到期时间不变。schema 头升为9，快照和离线维护同步兼容；使用与权限说明见 [回收站](recycle-bin.md)，完整来源与后续范围见 [任务交付记录](../.trellis/tasks/archive/2026-12/12-08-nas-content-recycle-bin/summary.md)。

- 最终主服务 `.runtime/bin/recycle-final/nas.exe` 配合真实 Edge 通过 **44 项**隔离接口/页面验证，覆盖实际保存/刷新/409读回、非法输入、普通成员拒绝、字节移动/恢复、读取扫描统计隔离、个人状态、清空失败重试及启动到期清理。375/768/1024/1440 与明暗主题均无水平溢出，已实际回读手机、平板和桌面截图。最终证据 `.runtime/verify/recycle-20261208T080747972617Z-50ae46/`；SHA256 `7c853052a9abba7284402c47125782ac986c99978e9cfedcda909a3820630b17`。
- Windows 文件安全 Go 专项 **16 个叶子场景**通过，包含真实 junction、同尺寸同mtime替换页、额外文件、bin身份变化、部分purging重试以及moving/restoring数据库重开。修复清理和中断对账必须核对完整持久manifest的问题；证据 `.runtime/verify/recycle-storage-review.txt`。设置与持久兼容专项覆盖 **25 组非法 JSON**、边界/CAS/重开、**15 种快照结构**（1有效、14损坏）、真实schema8→9/冲突回滚及offline改密保留非空回收数据，见 `.runtime/verify/recycle-backend-review.txt`。
- 本轮前一批产物 `.runtime/bin/recycle/nas.exe` 通过核心媒体 **52 项**（真实FFmpeg及5GiB稀疏Range）、备份存储迁移 **18 项**、家庭权限/离线维护 **329 项**、快照传输/停服 **38 项**、自动化 **55 项**。证据分别为 `.runtime/verify/baseline-20261208T075344843108Z-01a800/`、`backup-store-20261208T075346839791Z-4947ae/`、`family-20261208T075425974044Z-829179/`、`backup-20261208T075811976930Z-460c4d/`、`automation-20261208T075811249356Z-66c25d/`。这些回归早于最后的完整manifest启动对账修复，后者由最终专项及44项集成覆盖。
- 最终gofmt、全包Go test/vet、Windows主服务及Linux amd64/arm64交叉构建通过，见 `.runtime/verify/recycle-final-checks/`；Vue严格类型/生产构建通过，见 `.runtime/verify/recycle-frontend-review.txt`。本任务临时单元测试源已精确清理，保留 `scripts/verify_recycle.py`；清源后Go test仅是编译证据。

首轮夹具把异步扫描状态误期望为200、实际为202，失败根 `.runtime/verify/recycle-20261208T075308042083Z-0fc192/` 保留并排除通过计数。符号链接权限失败后以真实junction完成拒绝测试；最终审计首次工具PATH失败也已记录，均非产品通过证据。所有新建浏览器和临时命令继承项目`.runtime/`环境，自有进程已回收。

仅验证Windows隔离实例，未部署或操作真实NAS；Linux仅交叉编译。实际只读/rw挂载、应用账号ACL、目标文件系统、断电/拔盘/FULL与性能仍待实机验收。启动到期通过设置夹具到期时间触发，未等待真实30天；5GiB sparse仅证明HTTP偏移。快照专项3次Console正常停服、0强制回收，其他AccountHarness进程回收不作为优雅停服证据。任务保持review，未自动提交或归档。

## 2026-12-08 JMComic 入库漫画名称一致性

修复扫描将数字章节目录当作漫画名、重扫也不更新名称的问题。各章节条目现在使用已获取并保存的漫画主标题，保持数字路径和原条目身份；已完成任务在原有界发布复核或重扫时修复历史数字标题，收藏、标签和阅读进度保留。具体实现、构建摘要及证据见 [任务验证记录](../.trellis/tasks/archive/2026-12/12-08-jmcomic-import-title/verification.md)。

- 修复前真实主服务/worker 在首次入库的精确名称断言失败，34 项前置检查通过，失败证据保留于 `.runtime/verify/jmcomic-title-before/`。
- 修复后基础漫画最终 **97 项**、高级选章/进度 **148 项**通过，证据分别在 `.runtime/verify/jmcomic-title-final-recheck/`、`.runtime/verify/jmcomic-title-advanced/`。覆盖单章/多章/选章主标题、特殊字符与固定路径、真实重扫、实际入库重试、重启自动修复及个人状态保留；早期基础 95 项不重复累计。
- 实现阶段临时 Go 专项 **24 个叶子场景**、独立审查补验 **6 个叶子场景**通过，包含非法/缺失标题与其他来源隔离、发布/版本/回收/库和 revision 边界、全章覆盖与已识别目录别名边界；临时测试文件已删除。独立审查未发现需额外修复的问题，报告在任务 `research/check-report.md`。原核心媒体 **52 项**（真实 FFmpeg、5GiB sparse Range）、原收集 **27 项**、发布边界自检 **131 项**通过，证据 `.runtime/verify/jmcomic-title-baseline/run-manifest.json`。
- Go 全包 vet、主服务与 worker 构建、Vue 严格类型/生产构建、脚本 AST 和空白检查通过。清理后的 Go test 仅为包编译证据。

补充基础验证 `.runtime/verify/jmcomic-title-final/` 在 2 条前置断言后发生 Windows 连接重置，尚未执行标题行为，失败记录保留；未改业务代码的完整复验通过上述 97 项，中断不计入通过证据。以上为 Windows 隔离实例与固定上游协议样例验证；未运行真实漫画站点、Python 上游桥接、Docker、Linux 真实绑定挂载或真实 NAS 部署。5GiB sparse 只证明 HTTP 偏移。任务保持 review，未自动提交或归档。

## 2026-12-08 漫画连续阅读分组与页码位置

连续阅读默认每组300页，工具栏支持1–1000整数并记忆本设备偏好；切组、跳页、修改分组和恢复进度保持全书页码。页码置于实际图片右下角，适配单双页、连续模式、RTL及明暗主题。近屏图片以单活跃请求加载，避免大分组原生lazy请求扇出；横屏低高度错误态保留正文和重试。具体契约见`.trellis/spec/frontend/app-contract.md`，完整证据见[任务验证记录](../.trellis/tasks/archive/2026-12/12-08-comic-reader-groups/verification.md)。

- 最终前端严格类型检查及生产构建通过（212模块）。复用真实主服务并提供本次生产前端副本，Edge隔离605页漫画验收**80项通过**，覆盖300/300/5、改250、1/1000与非法输入、存储异常、进度恢复、四宽度双主题三模式及横屏错误态。证据`.runtime/verify/comic-reader-retry-final/result.json`，前端集合SHA256 `610c1cb6ca9441751083897d8ddb66386ff14176cb67774ceeab9393dfe5ac20`。
- 正常阅读页图HTTP错误0、全程503为0、脚本异常0；主动删除隔离末页仅产生一次预期422，恢复后实际重试成功且保持第605页。保存8张四宽度双主题截图及横屏错误态截图，已人工回读代表原图及同业务构建拼图；自有浏览器与隔离服务均已关闭。
- 中间数字输入、组尾定位、横屏布局及原生lazy并发缺陷的失败证据均保留；此前79项完整运行不与最终80项累计。脚本AST、空白和Trellis上下文检查通过，未留临时单元测试源，保留集成回归脚本`scripts/verify_comic_reader.py`。

本次未部署到真实NAS，未验收慢网络或多用户容量；单请求队列的吞吐及浏览器网络停滞边界见任务记录。任务保持review，未自动提交或归档。

## 2026-12-31 漫画默认连续阅读与图片并发

新开漫画阅读页默认连续阅读，章节续读显式携带的阅读模式继续生效。漫画图片并发默认1张，可在阅读工具栏即时调整为1至3张，并作为设备级偏好保存。降低上限时等待已启动的原生图片请求完成。长期行为已同步到[前端应用契约](../.trellis/spec/frontend/app-contract.md)，执行范围与环境边界见[任务验收记录](../.trellis/tasks/12-31-comic-image-concurrency/verification.md)。

- `python -B scripts/project_env.py -- npm --prefix web run build`通过，包含严格Vue类型检查和Vite生产构建，转换344个模块。
- Edge隔离真实服务与605页漫画验证93项通过。覆盖默认连续与默认单并发、1到3张即时调节、降低并发自然排空、显式当前页优先于近屏页、同一实际图片节点不重复启动、偏好恢复和存储异常、显式单页键盘、组导航、实际进度、四种宽度与双主题。证据`.runtime/verify/comic-image-concurrency-review-20261231-r13/result.json`，浏览器未处理异常0，清理失败false。新增的当前页优先断言在连续两轮完整回归中通过。唯一页图HTTP 422来自主动移除隔离夹具末页，恢复后实际重试成功，正常流程无页图错误或503。
- 漫集跨章浏览器验证82项通过，覆盖无续读上下文默认连续，以及章节交接保留显式单双页和连续模式。证据`.runtime/verify/comic-image-concurrency-series-20261231-r4/comic-browser-result.json`，浏览器未处理异常0。

未部署到真实NAS，也未测慢网络、真实磁盘吞吐或多用户容量。端到端验证覆盖失败和重试、快速升降并发及重复排队，未单独隔离验证已启动图片在组件卸载后的迟到事件。并发上限3是前端保守档位，真实设备收益仍待目标NAS验证。

## 2026-12-09 UAV 下载入库视频名称一致性

修复扫描将固定产物 `media.mp4` 命名为 `media` 的断点。视频条目使用已接受预览的持久任务标题，中文标点和合法长标题原样保留；重扫、独立入库重试和既有有界发布复核原地纠正历史名称，保留 ID、路径、媒体版本及收藏、标签、播放进度。规则已回写 `.trellis/spec/backend/uav-contract.md`，完整命令、产物摘要与边界见[任务验证记录](../.trellis/tasks/archive/2026-12/12-09-uav-import-title/verification.md)。

- 修复前真实隔离下载/发布/扫描后名称断言失败，68 项前置通过；证据 `.runtime/verify/uav-title-before/result.json`，保留为失败复现。
- 最终 UAV **132 项**、UAV 会话线路及链接 **101 项**、JMComic **97 项**通过；覆盖 600 字节中文标题实际入库、真实重扫/retry_import、重启历史纠正及个人状态保留。最终证据分别为 `.runtime/verify/uav-title-final-recheck/result.json`、`.runtime/verify/uav-title-full/result.json`、`.runtime/verify/uav-title-jmcomic-final/result.json`。
- 实施阶段临时 Go 行为专项 **40 个叶子场景**通过并清源；核心 **52 项**、原收集 **27 项**、发布自检 **131 项**通过。基线证据 `.runtime/verify/uav-title-baseline-final/run-manifest.json` 与 `uav-title-baseline/run-manifest.json`。
- 独立审查 **34 个边界场景**通过并清源，未发现需修复问题；覆盖 1200 字节边界、双目标全量覆盖、同修订绑定变化和精确文件/目录别名/挂载快照。见[独立审查报告](../.trellis/tasks/archive/2026-12/12-09-uav-import-title/research/check-report.md)，挂载快照不代表真实 NAS 验收。
- Go 全包 vet/test、主服务/worker 构建、Vue 严格类型及生产构建、Python AST 和 Trellis 上下文检查通过。清源后 Go test 仅为编译证据。

以上为 Windows 隔离真实应用/worker/FFmpeg 与固定上游协议样例；未验证真实站点、Python 上游、Docker、真实 Linux 挂载或 NAS 部署。5GiB sparse 仅证明 HTTP 偏移；未自动提交或归档。

## 2026-12-09 JMComic 搜索结果多选下载入库

搜索结果增加最多10本的跨页多选、全选本页、清空和逐本取消摘要；通过“预览已选 N 本”接入原全本批量预览，确认目标后逐本创建原持久任务。来源修订会清理未提交状态并隔离迟到预览，冻结UUID/body及已受理任务保留。规则回写`.trellis/spec/frontend/app-contract.md`，完整范围与命令见[任务验证记录](../.trellis/tasks/archive/2026-12/12-09-jmcomic-batch-download/verification.md)。

- 严格Vue类型与生产构建通过（212模块），真实Vue setup受控状态回归25项通过，未留临时测试源。最终资产浏览器**71项通过**，未处理页面异常0，清理成功；证据`.runtime/verify/jmcomic-search-batch-final-recheck/result.json`，前端集合SHA256为`fa21afde4de002c0d3f634f588c3394d9d060711131cdef08b0744c107f686cd`。
- 真实主服务及worker执行跨页选两本→逐本预览→一次确认→独立任务→图片发布扫描→准确标题入库→原阅读器翻页。正式服务已接受第二本后仅中断浏览器响应，过期后仍以相同UUID和完整body返回原任务，每本只下载一次；重复资源定位原任务。
- 正式来源PATCH/刷新与受控迟到预览成功/错误组合验证失效隔离；受控搜索列表验证10本上限、375/768/1024/1440双主题、44px、键盘和原生模态，代表截图已人工回读。原单本选章、进度及手工编号批次回归通过。受控UI证据与正式下载入库分开标注。
- 初轮布局联合断言及新增竞争测试100ms等待不足的失败记录均保留，按既有两帧布局规范和实际请求就绪条件修正验证后完整通过；旧65项与失败轮不累计。AST、空白、Trellis上下文及当前脚本/前端身份检查通过，保留集成入口`scripts/verify_jmcomic_search_batch.py`。

以上为Windows隔离真实应用/worker及固定上游协议样例，未执行真实Python桥接、真实站点、Docker、容量或目标NAS验收。业务只改前端组件，无新API或迁移，未重新运行Go全包测试；任务保持review，未自动提交、部署或归档。

## 2026-12-09 UAV 搜索结果多选下载入库

搜索结果支持最多10条跨页多选、本页全选、清空和摘要取消；“预览已选 N 条”逐条读取元数据，确认共同视频目标后创建独立任务。单条失败隔离，已受理不重发，未知结果保持完整body/UUID，明确409只读定位原任务；来源修订隔离旧预览并保留已发请求身份。规则回写前端契约，完整证据见[任务验证记录](../.trellis/tasks/archive/2026-12/12-09-uav-batch-download/verification.md)。

- Vue严格类型与生产构建通过（212模块），主服务和worker构建通过。最终Edge隔离验收 **86项浏览器断言及12项实际视频入库协议断言通过**，页面异常0、清理成功；证据 `.runtime/verify/uav-search-batch-recheck/result.json`，前端集合SHA256 `1e19bc45baca8368dc8f83d4f1b0fb00a9f0a270c29925cf700e1170ee8abe78`。
- 两页各选一条后一次确认，真实主服务/worker/FFmpeg完成独立任务、校验、发布、扫描入库及原播放器读取；每条名称等于服务端获取并保存的标题。服务接受第二条后仅中断浏览器响应，客户端预览过期后同UUID/body恢复，每条只下载一次；再次选择只读定位已有任务。
- 正式来源PATCH结合迟到预览成功/错误覆盖单条和批次竞争；受控搜索验证10条上限、部分预览失败、黄果单集身份、共享访问/镜像/线路/画质、375/768/1024/1440双主题、44px、键盘及模态行为。代表截图已回读；原单条、五站及兼容URL入库/播放回归通过。独立Vue setup状态探针47项通过，覆盖部分冻结、来源变化、409读取恢复和卸载；临时源已清理，与浏览器证据分开记账。
- 首轮验证器因来源列表排序假设失败，按创建后的实际来源ID选择后完整通过；失败记录保留，不累计通过数。AST、空白、Trellis上下文及当前产物/脚本身份核对通过；保留 `scripts/verify_uav_search_batch.py`，清理临时测试源。

以上为Windows隔离真实应用/worker/FFmpeg与固定离线上游协议样例；未执行真实Python桥接、yt-dlp、实时站点、Docker、Linux或目标NAS验收。业务仅改Vue组件，无新接口或迁移，未重跑Go全包测试；未自动提交、部署或归档。

## 2026-12-09 UAV 下载任务进度

视频任务详情现在显示真实已下载字节、精确总量/百分比或HLS分片进度，未知总量不估算；解析、下载、封装、校验与发布/入库分开显示。单条任务列表与多选批次“查看任务”共用入口，活动详情前台每3秒更新。worker断连降级、查询失败快照提示、重试/线路重置及重启恢复门禁保持明确，最终产物bytes和任务revision语义不变。契约回写后端UAV及前端规范，完整证据见[任务验证记录](../.trellis/tasks/archive/2026-12/12-09-uav-download-progress/verification.md)。

- 最终真实隔离app/worker/FFmpeg及Edge专项 **40项接口、15项浏览器断言通过**，覆盖部分传输持久化、超过64KiB进度流、精确名称/Range、已知/未知/分片、重开刷新、断连/重启/取消/线路回退/重试；四宽度双主题无溢出，代表截图已回读。证据 `.runtime/verify/uav-progress-20261209T080223705797Z-71a447/result.json`，清理成功、页面异常0。
- 固定官方yt-dlp `2026.10.26` 在本地HTTP已知总量、未知总量与HLS实际下载分别产生 **6/6/13条**合法stdout进度记录，验证真实tab、参数覆盖和分片字段；该证据与慢速上游协议样例明确区分，不声称公网站点已下载。
- 最终产物原UAV **132项**、多选 **86项页面+12项入库**通过，证据 `.runtime/verify/uav-20261209T074508565796Z-d3ce16/`、`.runtime/verify/uav-search-batch-20261209T075226806433Z-162b31/`。独立真实Vue setup **44项**、正式API绑定 **9场景**通过，报告见任务 `research/check-report.md`。前一批worker的核心44、原收集27及漫画148回归通过；发布边界131项通过。
- 全包Go vet、主服务/worker构建、Vue严格类型及生产构建（212模块）、gofmt、AST、空白与Trellis上下文检查通过。临时Go/CJS测试源已清理，清源后Go test仅为编译证据，保留 `scripts/verify_uav_progress.py`。最终审计 `.runtime/verify/uav-progress-final-checks/result.json` 核对当前产物/脚本身份、源码摘要与私密连接记录边界。

首个有效计数被一秒节流延迟落盘的缺陷已修复并完整复验；布局检查读取旧尺寸的失败按字体/两帧布局规则修正验证器，失败证据保留且不累计。上述是Windows隔离验收，未运行真实站点、UAV Python网络、Docker、Linux或目标NAS；任务保持review，未自动提交、部署或归档。
## 2026-12-09 Instabox Huangguo 分页与具体诊断

容器内原二进制隔离诊断确认：黄果整页展开超过100集后，上游限制异常被误报为资源格式不支持。已修复为有界逻辑单集分页，并为搜索、预览、进程及返回字段校验提供具体原因和固定编号。完整证据见[黄果验证记录](../.trellis/tasks/archive/2026-12/12-09-huangguo-response-fix/verification.md)与[独立审查](../.trellis/tasks/archive/2026-12/12-09-huangguo-response-fix/research/check.md)。

- 固定上游离线解析回归通过：分页11、拒绝续页9、预算7、搜索诊断27、预览实际故障18与阶段10；其他站点和会话隔离回归通过。Go临时包内专项验证66固定诊断、1002个HTTP实例及1127个应用实际过滤结果，执行后清源；全包vet/test通过，清源后的test仅是编译证据。
- Go真实嵌入程序23730字节，原24000限制保留，固定Python实际子进程probe通过；Linux/amd64执行端冻结编译并复用已核验依赖层发布。
- Instabox候选真实认证搜索两页100/89集、跨页重叠0；深页明确HG-S026。2026-12-09 19:06只更新执行端为`instabox-20261209-huangguo-r1`，生产原故障搜索100集成功、公网健康正常；账号会话、schema10数据库、原任务状态、54份私有配置和其他六个容器身份保留。

本轮没有新的浏览器已登录交互、真实视频下载或入库验收；不以搜索成功宣称下载成功。发布脚本两次健康探测误判已在记录中保留并修正，生产切换前候选最终验收通过；未自动提交或归档。

## 2026-12-10 浏览器大文件分片下载

原文件达到64MiB且安全上下文提供保存接口时，按8MiB顺序Range读取和本地写盘；显示已写进度，支持当前片有界重试与取消。关闭阅读器后继续，账号切换取消；小文件及不支持接口的浏览器使用原生附件下载。后端逐片检查文件观察版本，保留现有鉴权和弱ETag。契约见`.trellis/spec/frontend/browser-download-contract.md`，完整范围见[任务验证记录](../.trellis/tasks/archive/2026-12/12-10-browser-chunk-download/verification.md)。

- 后端隔离核心64项通过，包含逐片重建、同秒mtime变化冲突、原生账号绑定、鉴权和5GiB偏移。最终前端Edge38项通过，覆盖65MiB+137字节的9片准确写入与读回、重试/取消/故障、跨详情全局状态、四宽度双主题及原生小文件下载。独立传输13个受控边界场景通过，具体证据分别保存在任务`verification/`及`research/check-report.md`。
- Go vet/test/build、Vue严格类型与生产构建（233模块）、脚本AST、相关空白和Trellis上下文检查通过。Go包没有长期测试源，test仅为编译证据。临时传输测试和本次三个隔离验证目录已清理，保留精简证据与`scripts/verify_browser_download.py`，见任务`verification/cleanup.json`。

真实浏览器文件写入使用OPFS句柄，系统保存选择器被替代；协议/磁盘异常为明确受控注入，不声称系统picker、跨浏览器或真实NAS吞吐验收。元数据版本不能识别同时保留大小和纳秒mtime的改写。任务保持review，未自动提交、部署或归档。

## 2026-12-10 四类本地上传与大文件分片

视频、漫画CBZ/目录/散图、TXT/EPUB和图片共用持久分片协议，管理员显式启用专属可写根；前端默认两片并发、暂停及刷新重选逐片复核，后台独立记录整理、禁止覆盖发布和实际扫描入库。schema11新增五张STRICT表，快照和离线账号兼容同步。契约见`.trellis/spec/backend/upload-contract.md`，启用见[本地上传](uploads.md)，完整覆盖与边界见[验收记录](../.trellis/tasks/archive/2026-12/12-10-local-media-upload/acceptance.md)。

- 同一最终主服务SHA256 `1518327149cf02c2c685e639c68a70cec6f1ee2ece0c76a361653a4835c4d442`：真实上传集成72项、Edge页面27项、独立缺陷复核9项全部通过。覆盖四类原接口/阅读入口、10000清单、101图片分页、乱序/重复/竞争片、真实重启/缺片revision、严格JSON、坏正文/EPUB、目录替换与未知内容保护，以及非空上传表快照/离线保留。证据在任务`verification/`，最终前端重构建与浏览器记录的全部资源摘要一致。
- 5,386,535,035字节全部经HTTP上传、实际发布入库，并从原文件接口完整流式读回，SHA256一致；大文件6项通过。样本为短H264加合法容器填充，源夹具使用稀疏存储，不当成长影片或NAS性能。200ms采样的自有服务进程树RSS峰值约61.53MiB、上传卷逻辑大小约10.03GiB；传输93.470秒、整理发布入库39.771秒。见任务`verification/large-result.json`。
- 核心、下载、备份、备份存储、离线账号、家庭授权、回收站及合集8组626项通过，见`verification/regression-result.json`。Go vet/test/build、Vue严格类型/Vite、56个verify脚本AST、Compose解析、Trellis上下文及私有记录检查通过；Go test无保留测试源，仅为编译证据。自有进程及隔离媒体/SQLite/上传卷已清理，保留集成工具、精简JSON和日志，无新增临时单元测试源码。

以上是Windows10/AMD64回环HTTP验证。真实NAS/Linux/SMB/NFS、反向代理/HTTPS、Firefox/实际移动设备、全部掉电窗口、真实ENOSPC和生产吞吐仍未验收；队列模拟、故障注入与实际浏览器/应用结果分别记录。任务保持review，未自动提交、部署或归档。

## 视频剧集下载、入库与播放（2026-12-10）

首版基础流程已实现：下载磁力/种子/搜种保存剧名季号意图，实际文件选择、发布、扫描后按剧集和季查看，支持人工纠错/排除/改名，原播放器支持选集、上下集和自动下一集。schema12新增三张STRICT表，快照和离线账号维护同步。使用见[视频剧集](video-series.md)，完整记录见[验收](../.trellis/tasks/archive/2026-12/12-10-video-series/acceptance.md)与[交付复盘](../.trellis/tasks/archive/2026-12/12-10-video-series/summary.md)。

- 同一最终Go产物SHA256 `3db07f2d579734b2b2f4395c7b79e2be83646b68080c49150c211a83f522e4f9`：剧集接口32项、真实Edge剧集浏览器41项、原视频播放器40项、原功能10组733项通过。浏览器绑定实际隔离副本的最终生产前端集合摘要 `90530adddc3ef6855563fb773e97e7b869bf494c5caa08dbf7aa7e6babbc5d5d`；精简结果位于任务`evidence/`。
- 正式种子表单填写归组意图，受控qB协议选择两集并真实发布扫描入库；真实短H264/AAC自然播完后下一集实际解码和时间推进、保存旧进度并释放旧源。跨季/跨页/同坐标不同版本、101集分页、人工修改重扫持久、回收/缺失/授权、重启、严格元数据、快照与实际11→12升级/冲突回滚/未来13拒绝均有对应断言。375/768/1024/1440宽度与双主题、成员观看、空态及明确受控503恢复通过。
- 独立审查修复FLV能力确认前启动、冻结内容参与计数分页、旧ended在等待进度时被重新启用开关追溯触发的问题。最终发布投影定向12项、ended定向7项通过；永久浏览器回归包含三种开关边界，延迟的只是已真实持久化进度的响应，未伪造ended。早期适配媒体5项保留原产物身份，最终原播放器40项重新覆盖实际MP4/FLV/TS。
- Go格式/vet/test/build、Vue严格类型及生产构建、58份verify脚本AST、Trellis上下文与私有记录检查通过。临时生成单测已删除，清源后的Go test仅为编译证据。自有服务、隔离数据库/媒体及临时工具已回收，保留可复用专项脚本、精简JSON、日志和代表截图。

这是Windows10/AMD64本地回环验收；qB/Torznab为受控协议服务，发布SQL定向有明确隔离账本注入。真实公网BT、NAS/Linux/共享挂载、反代HTTPS、更多浏览器与实体设备、长片并发吞吐仍待目标验收。自动追更、外部影视元数据和转码不在本次范围。任务保持review，未自动提交、部署或归档。


## 2026-12-10 引擎管理媒体回收修复

已发布并通过实际门禁的下载/采集媒体可以进入原回收、恢复和永久清理流程。持久化精确文件处置事实并推进任务修订，防止后台把合法回收误判为整批文件损坏；清理后同名重建仍不会复活。规则见`.trellis/spec/backend/recycle-contract.md`，完整记录见[验收](../.trellis/tasks/archive/2026-12/12-10-managed-media-recycle/acceptance.md)和[复盘](../.trellis/tasks/archive/2026-12/12-10-managed-media-recycle/summary.md)。

- 最终主服务SHA256 `bec5cdc8eac292330ffcdf32c56ca25012b1fd6ebbd3100f7e45f396f6e96f1b`：回收接口77项和真实Edge页面29项、核心64项（真实FFmpeg及5GiB稀疏Range）、在线/离线账号169项、家庭共享329项、备份存储18项通过。最终回收包含单/多文件、漫画子目录/整成品目录、精确字节、扫描隐藏、恢复原ID、清理后重建拒绝和重启；证据`.runtime/verify/managed-recycle-final-20261210/result.json`及任务`verification.json`。
- 审查前构建另通过采集27项、下载42项；不混称最终产物结果。独立审查修复全回收根目录仍被授权和无依据空目标成功两处问题，临时真实SQLite测试通过并清源。Go格式/vet/test/build、Vue严格类型及生产构建、脚本AST、Compose默认ro/显式rw断言通过；清源后的Go test仅为全包编译证据。

本轮为Windows隔离真实应用和本机浏览器，受管回收使用历史发布夹具、下载回归为受控qB，不代表真实NAS/Linux挂载或活动BT重校验验收。原引擎checking/missing冻结保护保留，不向引擎发送停止/删除命令。容器需将对应`COLLECTION_ACCESS_MODE`或`DOWNLOAD_ACCESS_MODE`设为rw并具备宿主权限；默认仍ro。未提交、归档或部署。

## 2026-12-10 本地上传默认启用与前端开关

本地上传现在默认启用，管理员可从“能力设置 → 本地上传”保存开关，即时生效并重启保留。CLI/Docker/桌面共用应用设置接口，原宿主表单所有权保留；默认原生独立目录和Compose上传持久卷一并提供。关闭保留确认片与已有内容，启用后继续处理，schema12不变。完整范围见[本轮验收](../.trellis/tasks/archive/2026-12/12-10-upload-settings/acceptance.md)和[复盘](../.trellis/tasks/archive/2026-12/12-10-upload-settings/summary.md)。

- 统一最终主服务SHA256 `60ee1b89b95d0ab44bcc8af102df7a01023425cd79df2b8f82a805b607fb7962`：原上传接口72项、新设置6场景68项、真实Edge44项、核心五媒体及快照56项通过；最终桌面构建原能力设置19项通过。前端集合SHA256 `84402257cdd087f389f0b5eda4d2cbf6650f5b0d6cad56ee4d1251889e4700e8`，证据均在任务`verification/`。
- 覆盖默认根保护、严格JSON、权限/CAS/owner回执、在途片关闭503、保留与恢复、快速切换、损坏设置、重启优先级，以及真实保存后丢响应的原请求重试。四类原上传/阅读流程和四宽度双主题通过；代表截图已回读，页面异常0。独立复核修复长hash挡开关、旧ctx误写失败及禁用后撤销分片确认，两项确定性交错各20轮通过并清源。
- Go vet/test/build、Vue严格类型/生产构建、脚本AST、Compose基础与宿主目录overlay解析、Trellis上下文及私密连接记录检查通过。临时测试源码、自有进程和隔离数据库/媒体/上传根/桌面私密夹具已回收，精简证据保留；清源后的Go test为编译证据。早期关闭409和浏览器定位失败记录保留，最终全套通过，不累计旧轮。

以上为Windows回环HTTP、SQLite、实际Edge与受控桌面协议验收，未运行真实NAS/Linux/共享挂载、反代HTTPS、真实移动设备、多GiB吞吐或掉电窗口验收；CGO关闭环境未跑race detector。数据库快照不包含上传卷及开关JSON，完整备份须另存。未自动提交、归档或部署。
## 2026-12-19 漫集本地实现验收

下载任务驱动的漫画自动漫集已在本机实现：至少两个不同的已发布入库可读章节自动收拢为一张卡片，支持分批补章、章节/版本分页、继续或重新阅读及原阅读器上下章。schema13新增三张STRICT表，备份精确结构与离线维护同步。详见[使用说明](comic-series.md)和[完整交付记录](../.trellis/tasks/archive/2026-12/12-19-comic-series-plan/summary.md)。

最终主服务SHA256为`ca9f26af29f88e446860f170e6111e2b00901d815ebae3d2f4b273a065804f26`。漫集API/数据/迁移79项、浏览器52项（含25项准备、27项页面断言）、四宽双主题16截图与0未处理异常通过；原漫画阅读器80项、核心64项及5GiB稀疏Range、下载门禁42项、家庭权限329项、回收77项、私人合集34项、视频剧集32项、上传schema16项、备份存储18项、离线账号86项及JMComic高级148项通过。摘要及运行根见任务`evidence/`和`completion-check.json`。独立检查修复历史冻结目录与原identity不符可能错误回填的边界，临时真实SQLite用例通过后已清除测试源码。

未通过项单列：完整在线账号套件在异常大正文提前EOF/半关闭连接分支出现Windows `WinError10054`，最终复验保留失败；此前52项和100次413通过，账号改密/重验证另测28项通过，离线维护另测86项通过。未修改该HTTP逻辑或把连接重置计为成功。原JMComic高级首轮旧修订断言失败，核实既有执行预算首次采纳可合法增加一次修订后，验证改为同一持久预算阶段不随逐页进度改修订，最终148项通过，初轮记录保留。

本轮使用真实隔离主服务、worker和受控上游协议，不能替代真实站点、生产历史数据覆盖率、Docker或NAS验收。浏览器未单独注入跨账号迟到响应或连续快速切章，未运行真实触屏设备；账号代次及请求取消路径经过独立审查。未部署，本会话未提交或归档。

## 2026-12-22 剧集跨季选集与手机漫画折叠

本机隔离产物通过剧集接口 42 项、Edge 剧集浏览器 45 项、原视频播放器 40 项、漫画阅读 83 项、漫集浏览器 53 项、核心接口 56 项。实际解码验证了跨季选择具体文件版本、切集前保存旧进度；手机模拟验证了触控与键盘折叠、375×812 正文增高 190px、桌面常显和 844×390 缺页恢复。四组浏览器均无未处理异常。产物摘要、脚本与证据位置见[本轮验收](../.trellis/tasks/12-22-improve-episode-search-mobile-reader-toolbar/verification.md)。未做实体手机或目标 NAS 验收，未部署。

## 2026-12-22 NAS服务监控

管理员新增“服务监控”，手机位于“更多”。页面展示五项固定服务状态、CPU/内存/运行时长和各配置目录所在文件系统容量，默认15秒刷新，可暂停或手动刷新。失效目录显示未知，不回退父目录；同卷路径容量不相加。使用说明见[服务监控](monitor.md)，长期规则见`.trellis/spec/backend/monitor-contract.md`。

最终Windows主服务SHA256 `d8470b31f06fc56d071b220f9e590cce85bc499a0a268919d6cc32b7da4d1394`：监控 **62项通过**（25真实API、21真实浏览器、14展示夹具、2产物身份），核心五媒体/鉴权/扫描/用户状态/快照 **56项通过**。四宽度双主题、44px按钮、真实目录失效恢复、隐藏/会话清理、12秒超时和独立在途卸载隔离通过；页面异常0，进程清理成功。证据分别为`.runtime/verify/nas-monitor-final-integration-1/result.json`及`.runtime/verify/nas-monitor-final-core-1/run-manifest.json`，代表手机与桌面截图已回读。

Vue严格类型和生产构建、Go格式/vet/test及Windows/Linux amd64/arm64最终构建通过；临时Go测试实施31子场景与可取消gate审查40子场景通过后已清源，清源后Go test仅为编译证据。产物身份、命令、中间失败轮及验证边界见[任务验证记录](../.trellis/tasks/12-22-nas-service-monitor/verification.md)和[交付总结](../.trellis/tasks/12-22-nas-service-monitor/summary.md)。

本轮仅Windows回环实例与实际Edge运行；故障、未知/零值、隐藏事件与迟到响应有明确展示夹具。Linux仅交叉编译，未部署或验收目标NAS、真实外部下载器/站点、容器配额、物理盘或挂死网络挂载。任务保持review，未提交或归档。

## 2026-12-22 服务日志聚合与请求trace

管理员新增“服务日志”，支持主应用、已配置worker与helper固定来源聚合，按来源、级别、时间、关键词和Trace ID查询有限近期记录。每个应用处理请求在请求头/响应头`X-Trace-ID`及JSON对象顶层`traceId`保持一致，app→worker/helper透传；媒体、HTML、文件和遗留顶层数组保留正文，通过头提供trace。使用说明见[服务日志](service-logs.md)。

最终Windows主服务SHA256为`f1d33b9db9a7bce87400b4b6935e1e28f5292df08bbbb665d74264c5a521fcf3`。日志 **78项通过**（45真实API、19真实浏览器、12展示夹具、2资产身份）；同产物监控62项、核心五媒体56项、浏览器下载38项、播放器40项、漫画阅读83项通过。日志验证涵盖两服务真实trace关联、头/正文一致、401/403/404、实际重启恢复、worker离线局部结果、四宽双主题和会话/卸载隔离。结果根为`.runtime/verify/service-logs-final-20261222/`，其他最终运行根、命令和摘要见[任务验证记录](../.trellis/tasks/12-22-service-log-query/verification.md)。

Vue严格类型/生产构建、Go vet/test及三个服务Windows/Linux amd64/arm64共9份构建通过；共享10组和后端6组临时行为专项通过后清源。独立检查修复远端必填零值字段缺失未被发现、字段名/组名前缀泄密两项边界。清源后Go test仅为包编译证据；Windows符号链接运行子用例跳过，race因CGO/gcc不可用未执行。helper为定向handler/协议及交叉构建，未运行Linux真实私有socket。未做目标NAS、长期负载、多GiB、断电及外部服务原生日志验收，未部署、提交或归档。交付总结与下一步见[summary.md](../.trellis/tasks/12-22-service-log-query/summary.md)。

## 2026-12-25 能力设置影响说明

本地 Windows 主服务、执行端和 Edge 核对了 66 项下载及 18 项宿主说明，覆盖键盘展开、375／768／1024／1440 px 明暗主题、下载并发与上传开关的实际保存、执行端离线，以及执行端返回旧文案时的兼容读取和保存。前端生产构建、Go 构建和 vet 通过。临时 Go 验证确认字段定义变化仍被拒绝，已清除测试源。部署验收待完成。[验收总结与证据](../.trellis/tasks/archive/2026-12/12-25-settings-impact-help/summary.md)

## 2026-12-25 日志聚合动态配置与轮询降噪

Windows 回环日志验证通过 118 项，覆盖默认轮询屏蔽、逐条调整、主服务自定义模板、历史 Trace 查询、保存失败、重启恢复、移动端配置及版本冲突。监控通过 62 项，核心五媒体基线通过 64 项。前端生产构建、Go vet/test 和三项服务的 Windows、Linux amd64/arm64 构建通过。真实 NAS 与 Linux 助手运行验收待完成。[验收总结与证据](../.trellis/tasks/12-25-service-log-settings/summary.md)

## 2026-12-31 管理员后台任务轮询降频

管理员后台任务改为活动任务 10 秒、空闲 30 秒的单飞轮询。活动轮询只读取 `/jobs`，最后一个活动任务结束时一次性刷新媒体库、统计和当前可刷新的目录。隐藏页暂停请求，可见后立即检查。Vue 严格类型检查和生产构建通过。受控 API 的本地 Playwright 回归验证间隔、并发、显式操作、失败恢复、会话代次隔离、非管理员边界和隐藏页恢复，结果见`.runtime/verify/admin-job-polling/browser-result.json`及[任务验证记录](../.trellis/tasks/12-31-admin-job-polling/verification.md)。该回归不代表真实后端或目标 NAS 负载验收。

## 2026-12-31 封面缓存预算核算

在 Windows NTFS 的 10,000 文件夹具上，热预算检查 p95 从 46.73 ms 降至 0.86 ms，封面发布 p95 从 45.65 ms 降至 5.49 ms。最终主程序通过核心集成 56 项及缓存专项回归 7 项。悬空链接用例因 Windows 权限跳过，真实 NAS 待验收。[验证记录](../.trellis/tasks/archive/2026-12/12-31-cover-cache-budget/verification.md)

> `NET_` 网络端点与来源见[本地记录](../.trellis/local/markdown-network-endpoints.md)。
