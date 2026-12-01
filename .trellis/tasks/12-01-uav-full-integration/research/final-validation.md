# UAV 完整整合最终验证记录

验证日期：2026-12-01（Asia/Shanghai）；环境：本机 Windows。实现和本地质量门已完成，Trellis 任务保留 `review`。本记录区分真实应用、替代上游协议、实际固定解析器、真实下载工具、浏览器和目标环境验收，不将它们合并为公网通过结论。

## 实际交付与来源

- 五站关键词搜索及单视频链接：Jable、MissAV、Hanime1、黄果、SupJav；另外20个上游旧适配器提供固定单视频链接入口。
- 匿名、已保存浏览器会话、自动选择三种访问模式；精确域名 `cf_clearance` Cookie 与匹配 User-Agent 仅写入私密文件，公开只返回域名。
- 固定镜像、SupJav七条线路和画质选择；手动选择严格失败，自动选择保留有界回退。
- 原有预览、不可变任务意图、UUID重试、取消、媒体独立校验、发布、扫描入库和播放链路。
- 运行时保持 UAV3.8.4，提交 `d40f09457fbd38dd7dc94580637242afafaf3939`，源码归档 SHA256 `88934f8920f836b064212a6d997a0eedb9a8149e38d112569d8c766dae208b41`。已对照2026-12-01取得的官方3.8.7源码；本需求所需解析/会话/镜像/线路接口均已存在于固定版本，不迁移上游下载缓存实现。本项目使用独立原生下载器。

来源矩阵及版本决策见 [upstream-capabilities.md](upstream-capabilities.md)，架构见 [local-architecture.md](local-architecture.md)。上游认证范围是有效浏览器会话，不包含账号密码登录或会员接口。

## 最终行为证据

| 检查 | 实际结果与边界 | 证据 |
| --- | --- | --- |
| 共享契约/主服务临时Go行为测试 | 7个顶层测试、25适配器子例通过；实际SQLite事务/回滚、来源修订号、保留/替换/清空、公开秘密拒绝、Cookie2048/2049与UA512/513边界 | `.runtime/verify/uav-backend-20261201-tests.log` |
| Worker临时Go行为测试 | 压缩引导往返与预算、实际Windows私有Python子进程探针、冻结选择/请求摘要、旧JSON兼容通过 | [worker-validation.md](worker-validation.md) |
| 新增完整整合 | **95项通过**；真实主服务/worker/FFmpeg/发布/扫描/Range，替代解析桥接和下载器；20兼容站预览、兼容链接真实入库、来源编辑/重启后的冻结失败重试、手动线路失败不替换、秘密隔离 | `.runtime/verify/uav-full-final-integration/result.json` |
| 既有UAV | **109项通过**；真实应用/worker/FFmpeg，受控上游协议 | `.runtime/verify/uav-full-final-original/result.json` |
| 基础媒体/资源收集 | **44＋27项通过**；最终程序、真实本机媒体工具/worker、受控来源及SQLite快照 | `.runtime/verify/uav-full-final-baseline/run-manifest.json` |
| 既有JMComic | **73项通过**；在最后Python传输隔离修复前运行，此后未修改该漫画或共享后端路径；不宣称最后一次重跑 | `.runtime/verify/uav-full-20261201-jmcomic/result.json` |
| 浏览器 | **85项通过**、21张截图；来源会话编辑/保留/替换/清空、选择项、迟到响应、未知提交固定UUID、真实任务/入库/播放器，受控上游和专项UI响应 | `.runtime/verify/uav-ui-20261201-final/browser-114425/result.json` |
| 实际固定解析器及原生HLS | 完整固定包解析、两HTTP栈边界、真实锁定yt-dlp/FFmpeg普通TS和AES128下载/解码通过；站点传输被替代 | `.runtime/verify/uav-real-bridge-f19c1157b5544aa0a4e810b0f5d9d369/result.json` |

新增临时Go测试源码均已执行后删除；可复用的 `scripts/verify_uav_full.py`、`scripts/verify_uav_bridge.py`、`scripts/verify_uav_browser.py` 等集成验证器保留。最终 `go test ./...` 包均无保留测试文件，只记为编译检查，不替代上表行为证据。

浏览器覆盖375/768/1024/1440宽度、深浅主题、键盘与焦点；移动端截图已人工查看，未见横向溢出。浏览器主服务摘要与最终主服务一致。浏览器worker是单独构建的协议夹具候选，摘要见 `artifact-identities.json`；该轮不执行Python桥接或真实yt-dlp。最终worker由新增95项、既有109项、基础采集及真实私有探针分别覆盖，不能把浏览器worker称为同一二进制。两组自有浏览器服务已停止。

## 固定解析器与真实下载工具

实际运行的是固定官方包和生产桥接，只替换站点传输。最终报告包含：

- 原搜索5、解析5、空页5、坏页30、跳转2；SupJav provider7、回退10、分页3、编号边界16。
- 会话作用域5、匿名2、认证搜索10、认证解析10、认证拒绝10、镜像5、手动线路10、画质12、legacy20、legacy非法输入80、非法选项11。
- 保留实际Requests请求准备过程，PreparedRequest检查5；curl底层CookieJar检查5；来源Cookie恢复2、外域投毒拒绝2；真实公网请求0。
- 官方Windows yt-dlp执行普通TS/AES128：退出0并解码出正数视频帧；缺片和不支持清单退出1；FFmpeg没有联网回退。

私有embeddable Python入口须显式加入可信脚本目录。已执行命令：

```powershell
python -B scripts/project_env.py -- .runtime/tools/uav-private/runtimes/uav/python.exe -B -c "import runpy,sys;sys.path.insert(0,'scripts');sys.argv=['scripts/verify_uav_bridge.py','--ytdlp','.runtime/tools/uav-windows/yt-dlp.exe','--ffmpeg','D:/adunsoftware/ffmpeg/ffmpeg-master-latest-win64-gpl-shared/bin/ffmpeg.exe'];runpy.run_path(sys.argv[0],run_name='__main__')"
```

独立审查及实际请求准备路径的缺陷复现/修复证据见 [quality-review.md](quality-review.md)。

## 静态检查、构建及产物身份

- 全仓Go vet、Go包编译、gofmt、Python桥接及四个UAV验证脚本AST、diff检查通过。
- Vue严格类型检查与Vite生产构建通过；最终前端196个模块。
- Windows主服务与worker构建通过，并用于上述最终应用回归；Linux amd64/arm64主服务与worker共四份交叉构建通过，未在Linux运行。
- 最终Windows worker实际执行 `--check-uav`，私有Python、固定下载器与FFmpeg能力探针通过；探针明确不访问站点。
- 汇总检查 `.runtime/verify/uav-full-final-checks/result.json` 为 `passed:true`，保存11类工程检查、22份产品/验证源码及六份二进制摘要；最终收尾再次比对这22份源码和六份产物，全部一致。

| 最终Windows产物 | SHA256 |
| --- | --- |
| `.runtime/bin/uav-full-final/nas.exe` | `f06497096bca301f7b71fca948fb2d06fc2698c0287248a15409cfbd18881a06` |
| `.runtime/bin/uav-full-final/nas-collection-worker.exe` | `2791e0e5febc9619d966a3e6806f3b9abcad825ed5ee5b2f69154da101718765` |

前端资产及浏览器候选身份见 `.runtime/verify/uav-ui-20261201-final/artifact-identities.json`；最后文档/任务状态修改不改变产品源码或二进制。所有构建、测试和临时工具命令使用项目环境入口，缓存与临时目录在 `.runtime/`。

最终收尾证据 `.runtime/verify/uav-full-final-reconcile/result.json` 再次确认22份源码、六份构建和16份浏览器候选/资产身份一致，临时Go测试源码为0。本次新增文档引用、Trellis上下文（implement7/check6）、新增Go文件格式与diff检查通过。全文件链接扫描另发现21条HEAD中已存在的历史归档旧路径，独立记录为 `preExistingBrokenDocumentationLinks`；最初扫描结果保留在 `result-initial.json`，没有把这些历史链接算成本次新增断链或改写成已修复。

## 失败、修复与可复用教训

1. 首轮实际进程启动暴露Go RE2不接受 `{1,2048}`，包级 `MustCompile` 导致panic。已分离字符白名单与2048长度校验，增加真实2048/2049边界测试。失败证据 `.runtime/verify/uav-full-20261201-integration-1/worker.log`；无测试包的编译无法发现初始化panic。
2. 第二轮FST夹具按HLS协议却返回MP4，被生产TS门禁正确拒绝。已用真实FFmpeg生成TS并按 `m3u8_native` 选择；没有削弱生产校验。失败证据 `.runtime/verify/uav-full-20261201-integration-2/`，最终95项通过。
3. 嵌入Python增大后超过Windows32767字符命令行限制，复现 `WinError206`。已对可信嵌入源码生成zlib/Base64固定引导，用户JSON仍走stdin，设24000字符预算；最终约42.7KB源码压为18.3KB引导，实际Windows子进程通过，见worker记录。
4. Vue `defineModel`数组赋值后立即push会遗失首条会话。改为原子整体赋值；浏览器真实新增两域名会话通过。
5. 独立审查发现普通父域Cookie（如PHPSESSID）仍可能由CookieJar自动泄露到媒体子域，替换整个 `Session.request` 的旧fixture不能覆盖。已临时隔离并恢复所有来源域Cookie，拒绝外域响应投毒；新增实际PreparedRequest/curl jar回归通过，见质量记录。
6. 固定SupJav provider曾先解析其他provider，现仅调用选定resolver；来源跳转HTTP或非标准HTTPS端口在下一跳前拒绝。

工程汇总助手曾因默认PATH找不到Go而失败，后使用项目环境的 `resolve_command`；实际probe只输出中文成功文本，助手原先错误期待JSON，后修正报告解释并从已完成检查恢复。原始日志保留，没有重写产品失败或将未执行检查计为通过。

## 未覆盖事项与下一步

未执行真实视频站点搜索/下载、真实有效用户会话、Docker、Linux运行、干净机器部署或目标NAS验收。站点登记与离线解析不证明线上可用，协议夹具不证明真实认证成功，交叉编译不证明目标执行。

下一步在目标worker环境配置有效会话与网络出口，逐站验证匿名/认证、镜像/线路/画质及入库；按Docker/NAS权限、挂载与取消恢复要求验收。部署需同时更新主服务、前端及worker，使用方式见 `docs/uav.md`。本次没有自动提交、归档或替换用户安装目录。
