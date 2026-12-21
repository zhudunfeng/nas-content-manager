# 漫集取消日志与慢查询独立审查

本审查只读取源码和脱敏证据，不操作SSH或生产服务，不修改产品及运维脚本；只负责本文件。其他会话的文件、任务指针和改动保持。

## 当前结论

最终审查通过，未发现未解决阻塞。取消错误分类、目录任务路径预筛及有界批量漫集摘要源码、候选、实际发布和三域名验收均已复核；实际生产配置副本证明查询由旧版45秒预算内未完成改善为约5.4秒完整响应。性能、发布谓词等价、生产访问与业务事实分别按证据范围陈述。

## 已审源码

- `internal/app/comic_series_api.go`：所有原 `comicSeriesError` 调用均传入原请求。仅原请求确为 `context.Canceled` 且错误树全部叶子均为该取消时，以中文Debug结束，不写响应。普通错误、活动请求中的内部取消、deadline和带真实故障的混合Join仍进入原500/ERROR路径；不存在语义仍404。
- `comicReadCancellation` 递归处理单包装和多错误包装，不因 `errors.Is` 命中取消就丢掉Join里的真实关闭/数据库错误。nil、空多错误或未知叶子均不能被当作纯取消。
- `internal/app/comic_series_store.go` 首轮优化在展开任务页清单前增加 `final_path` 包含目录Item的必要条件。与原逐文件路径相同地使用 `videoSQLPath` 归一分隔符、Windows大小写及末尾分隔符，比较为相等或完整 `/` 边界，不能将同名前缀目录当作祖先。
- 在原“只统计Item目录直接图片”的条件下，任何可计入的图片，其任务 `final_path` 必为该Item目录本身或其祖先；新增条件不会替代完整文件路径匹配。原ready、kind、content type、collection library、removed、正modTime、图片后缀、当前下载manifest、selected和按任务GROUP BY size/mtime条件仍保留。
- 现有单文件漫画路径仍使用原单文件发布门禁；无数据库迁移或跨请求资格缓存。
- 页内漫集摘要通过 `comicSeriesSelect` 和 `scanComicSeriesSummary` 与单本详情复用同一授权SQL及字段映射，最多96个内部ID使用编号参数绑定；空集合直接返回，原分页keys顺序不变，缺失映射仍走原不存在语义。批量rows读取并关闭后才返回并继续读取单章Item，不引入单连接嵌套游标死锁。没有跨请求缓存或弱化ready/ACL/回收校验。
- 独立在本地现代SQLite上对路径必要条件做了无文件夹具枚举：21种任务路径×21种Item路径×11种页面路径，Linux式SQL和Windows式lower SQL各4851组合；旧直接子页匹配分别76/84个，新增预筛的假阴性均0。包含空路径、根目录、重复/末尾斜杠、同名前缀、深层、点段、反斜杠、大小写和中文；这是SQL路径逻辑枚举，不代表生产完整数据等价或文件系统验收。

## 已审测试与诊断边界

- 临时 `comic_cancel_task_test.go` 覆盖四个真实handler的预先取消及已进入真实单连接等待后的取消，检查及时停止、没有ERROR和没有响应写入，另检查正常空列表200、关闭数据库500/ERROR。
- 错误分类覆盖纯取消、包装取消、纯取消Join、原请求未取消、独立真实错误、混合Join、deadline和不存在。该临时源码须在执行证据保留后按项目要求删除。
- 生产日志摘要中的16条错误均为context canceled，服务健康、无重启/OOM；这证明日志分类问题，不能单独证明每次取消的用户动作或排除慢查询影响。
- 旧源码同一副本首个请求在45秒预算内未完成。首轮优化探针的三个root配置不同，且第一个额外重叠root得到total0；不能把该1840ms结果宣称为真实线上root或与另外两个total124的结果混为同一语义测速。仍需实际配置与相同参数/结果的最终对比。
- [optimized-query-probe-v2.json](optimized-query-probe-v2.json)已独立读取：同一副本、真实生产路径配置、相同48条列表参数连续三次返回200，耗时5436/5401/5472ms，total124，完整响应SHA256均为 `6358c6f65b9e40d85e58df6cf7f131665cfc8398fc33df86d87d9439f7611d80`；旧/新发布谓词允许的172个漫画Item排序集合完全一致，集合SHA256 `66e96fb9976e94cd630e2c2cc0f322d80840f6c2b4b99975e82c986b7d5fc142`。该专项只比较发布谓词，未在该查询重新加入ACL/missing/回收过滤，不能把它表述为所有账号最终可读集合或真实媒体读取。完整列表调用仍经过原过滤。优化响应三次一致证明此副本下稳定，不能替代所有API字段/全部数据规模的性能证明。
- [actual-baseline-query-probe.json](actual-baseline-query-probe.json)已补相同副本、真实配置、2CPU/3GiB限制下旧版基线：45016ms截止后500，非完整成功响应。优化5.4秒相对该预算内未完成的基线有明确改善，但旧请求真实完整耗时未知，只能报告下限比较，不能宣称旧版完整响应为45秒或两版完整正文哈希相同。
- [local-verification.json](local-verification.json)记录修复前8个取消场景均写2次响应并记ERROR，修复后8个取消场景、8个错误分类和9个任务路径边界均通过；正常空列表和关闭数据库故障亦保留。最初夹具误传User值而非指针的准备失败已明确区分于有效基线。
- [build-progress.json](build-progress.json)显示OCI ARM64构建 `complete=true && passed=true`，三个阶段退出0；产物 `nas-content-manager:comic-cancel-6029b98d`、image ID `sha256:389c026aa0266cd9cc2fba0faef7ec7b8f5df7b86f0e23b31840d68ed32e2cf8`，NAS二进制 `d7c7e61e574abd9aaaa36e7d586f53e88aa4676b205254cf590c9e7db2d5aad7`。两份批准补丁冻结到源摘要 `6029b98db39058ad1960f253d0338d381910200f6e437545cb41a8aaad68d081`，与纯提交HEAD身份区分。

## 部署脚本静态复核

- 本轮候选只构建NAS；冻结源码明确记录工作树两份产品补丁，不能描述成纯HEAD镜像。临时单元测试通过只读挂载复制到一次性构建容器，测试容器退出后不改变已验证运行镜像。
- `rollout.py` 仅停止/重建NAS，schema13保持；正常退出后保留DB/WAL/SHM完整静止副本并生成校验备份，worker操作必须终态且切换前后保持。当前schema13允许在守护当前文件仍为本轮原值/候选值时恢复原schema13镜像和源码，绝不回写旧数据库。
- 恢复仍先停止并确认PID0再检查实际schema，版本未知时不自动降级；可用性恢复有单独受限尝试。未执行故障恢复演练，不能把源码分支视为已演练证据。
- `rebaseline.py` 只从暂存基线中移出已结束的本轮工具容器：其bind必须全部位于本轮probe隔离根，当前容器集合须恰为既有14个生产名称，再逐项核对这14个暂存生产记录的身份和配置。原含工具的基线另存，不静默丢弃未知生产容器。
- 实际 [rebaseline.json](rebaseline.json)为14个生产容器、extras0，身份与配置保持；初始inventory中的15个容器属于更早含本轮诊断时点，不能把库存观察、实际staging和再基线三个时点混为一个。
- 完成前应删除本轮生成的临时测试源及其明确复制件，保留已执行结果、二进制及诊断事实；不能递归清理媒体、卷或其他任务目录。

## 候选回归的时序准备

首轮及第二轮原漫集套件均在59项后因回收DELETE409中止；原报告分别保留于 `candidate-initial-failure.json`、`candidate-retry-failure.json`。已读取的安全分类为既有“媒体库正在扫描或回收站正在处理，请稍后重试”，对应 `recycleMu.TryLock` 忙碌，不能将这两次算作79项通过。

独立审阅 `run-regression.py` 和 `candidate-retry.py`：新隔离根执行前，每次DELETE或restore先通过原始HTTP GET `/api/jobs` 等实际queued/running扫描完成，预算30秒；之后仅发送一次原始写请求，响应原样返回、断言不变。不将409转换为成功、不重试写入、不修改产品锁。汇总显式标注 `jobsIdlePrecondition=true`、`httpResponsesOrAssertionsModified=false`、`writesRetried=false`，且原失败材料保留。该时序前置适合更快查询不再偶然拖过后台扫描的场景；jobs空与锁取得之间仍可能竞争，若发生再次409仍须如实失败，不能放宽门禁。

最终 [candidate-result.json](candidate-result.json)已实际通过同一6029b98d候选的完整79项漫集回归，ARM64临时取消/错误/路径测试亦通过；候选NAS image及binary摘要与构建完全一致，原worker image/binary保持。`migration.schemaChange=false`明确本轮无迁移，不把该字段误称为本轮迁移验收。没有生产会话或真实采集。

[preflight.json](preflight.json)已实际通过schema13精确查询及16组摘要（含三张漫集表）、143个worker终态操作、原容器配置保持，磁盘余量27257204736字节。可在原授权范围执行NAS-only切换；没有进行生产操作或故障回退演练。

## 最终生产证据复核

- [rollout-result.json](rollout-result.json)实际通过，2026-12-19T06:05:47–06:05:56目标UTC窗口仅重建NAS并发布两份批准源码；schema保持13，完整性ok、外键违反0，一致性数据库备份SHA256 `90952f2b88ac7932d4c21ca1e8bcb63c00cd6061898416286769bd0c2a409e66`。无自动历史数据库恢复、无回退错误。
- 运行image ID `sha256:389c026aa0266cd9cc2fba0faef7ec7b8f5df7b86f0e23b31840d68ed32e2cf8`、二进制 `d7c7e61e574abd9aaaa36e7d586f53e88aa4676b205254cf590c9e7db2d5aad7` 与构建/候选精确一致，源摘要6029b98d绑定工作树补丁身份。
- 发布前后及 [verification.json](verification.json)的16组业务事实摘要完全相等，涵盖账号、会话、个人状态/进度、媒体/库/任务身份、上传账本、漫集三表及来源配置。1用户、5库、192媒体、3来源、143任务、13上传、7上传文件、9分片、0回收记录数量保持；143个worker操作、运行设置和实例保持。
- 其他13个容器ID/image/环境/挂载/端口/网络保持，原complete RW、父collection RO保持。原worker二进制摘要与初始/候选相同。
- 三域名源站/公网正常CA/SNI、健康200和Cloudflare身份通过，首页与候选匹配，每域名8份重点JS/CSS资源字节匹配；独立累加Origin为142项。匿名受保护接口401，MoviePilot200、n8n readiness200和4种setup保护401。该资源范围不代表全懒加载依赖图或生产账号浏览器交互。
- [final-observation.json](final-observation.json)观察发布完成后约188秒无ERROR类别，明确不是未来流量无错误保证；取消处理另有实际ARM64handler回归证明。无生产登录或会话创建、无真实采集或媒体移动。
- 本地 `internal/app/comic_cancel_task_test.go` 已确认不存在，服务器本轮4份临时测试源逐一核对SHA后删除，二进制、报告和私有副本保留；没有递归清理。故障回退未实际演练。
- 本审查独立本地JSON校验通过：source/build/candidate/rollout/verification身份链一致，before/after/verification数据库事实完全相等，16组摘要、13非目标容器、3域名×8资源、142 Origin与4份远程临时源删除计数一致。

`summary.md`、`deploy/runbook.md`、`research/root-cause.md` 和comic-series spec如实记录正常取消与慢查询双原因、严格基线、两次忙碌失败及jobs-idle前置、同schema恢复和未覆盖边界，未发现实质失真。剩余5.4秒仍可后续继续优化，不属于本轮已证明的毫秒级或并发吞吐承诺。

## 最终复核待办

- [x] 批量漫集摘要消除N+1后的源码和单连接游标关闭顺序。
- [x] SQL预筛边界与旧/新可读Item集合等价证据。
- [x] 实际配置根下严格旧版/优化耗时及发布谓词集合等价。
- [x] 完整API候选回归与实际二进制绑定。
- [x] 相关漫集/发布/取消回归与构建检查。
- [x] NAS-only上线、一致备份、业务数据和其他容器保持。
- [x] 三域名健康/资源/Origin、原产品和实际运行身份验证。

来源：本任务 `prd.md`、`.trellis/spec/backend/comic-series-contract.md`、`.trellis/spec/backend/runtime-contract.md` 与当前两份产品差异。未将待执行验证视为通过。
