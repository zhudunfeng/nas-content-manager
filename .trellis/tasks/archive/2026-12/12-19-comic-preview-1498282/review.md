# 漫画1498282预览修复独立检查

## Findings (fixed)

- `.trellis/tasks/archive/2026-12/12-19-comic-preview-1498282/check.jsonl` 的默认检查引用指向不存在的 `.claude/commands/trellis/check.md`；已改为实际可用的 `.agents/skills/trellis-check/SKILL.md`，未改并行任务指针。
- `docs/api.md`、`docs/jmcomic.md` 未同步新增可选来源标注页数字段及当前目录完整性含义；已补响应字段、全本/选章区别、单本/批量警告与185/182限制，避免把目录内成功采集写成原作品185页完整性证明。
- 独立检查要求部署实现补充候选容器清理保护：日志读取异常不能跳过stop/rm，未确认清理禁止进入发布；部署实现已修复并复核。
- 独立检查要求用来源静态配置摘要支撑“来源配置保持”，不能只比较来源数量；部署实现已在数据库事实中加入按ID排序、排除动态`jmcomicAddressStatus`的来源配置摘要。

## Findings (not fixed)

无未解决的产品或目标验收阻断。实际OCI构建、候选、双服务切换、公网验收和业务差异复核均已通过，最终证据与明确限制见本文末节；静态检查本身仍不是已上线证据。

## 产品合同与代码路径

- 复现证明专辑标注185、当前唯一章节列出182，不能证明差值原因。最终PRD有意识地采用“完整获取冻结的当前目录”语义，并在确认前显示两数及未列出页面无法确认的提示；这与研究阶段更保守的独立HTML核对建议有区别。独立HTML核对未成功，没有把失败实验写成成功。
- 桥接补全全部章节，核对原章节ID、非空有界目录、有效且不重复的图片名；全目录累计和来源标注分别受全本预算约束。当前目录总和成为执行计数，仅差异时输出`reportedPageCount`；匹配值省略，原正常响应/旧全本身份字节保持。
- worker和应用分别复核完整目录总和、选择顺序、预算与可选来源标注；应用以经过验证的数字生成固定中文警告，来源标注始终与全部章节总和比较，不能将选章页数当作全本统计。
- 原预览/任务/执行重验、逐页expected清单、检查点摘要、实际文件数量/格式和最终发布门禁保留。缺少冻结目录页面、损坏页、目录漂移、别名或超预算仍不能发布。没有修改图片解码算法或引入新依赖。
- JMComic预览422经过现有安全中文诊断边界后转发并记录中文原因；其他来源维持原fallback。新警告不是任意桥接文本透传。
- 前端原有单本与批量预览均显示`preview.warnings`，无需改Vue组件；共享TypeScript类型新增字段有中文注释。浏览器专项已验证长提示可见和换行。

## 运维流程检查

- 本地冻结取动态HEAD的Git原始字节，只覆盖批准的工作树文件；拒绝其他产品脏改动，逐文件摘要绑定实际补丁，未将含工作树修复的镜像称为纯HEAD构建。
- stage仅写独立发布目录并保存私有基线，构建在OCI ARM64后台执行。Go vet/test在同容器复用缓存；真实镜像ID、源摘要和二进制SHA绑定后才允许候选。
- 候选先无网络、无生产卷执行真实固定依赖桥接与真实新NAS/worker API协议回归，再以全新worker状态和随机令牌做1498282只读元数据预览；不调用真实operations或下载真实图片。
- 发布独立渲染原Compose顺序，完整配置只允许两个image变化。活动、acquired/publishing及未知worker状态均阻止重启；先停NAS、复核空闲，再停worker并核对正常退出，完成一致DB/私有状态备份后才修改原源码和机器镜像引用。
- 配置和批准源码逐笔比较原文/本轮候选，拒绝覆盖后续编辑；保留回收完成子挂载RW、状态根RO以及其他12个容器。失败恢复和显式rollback都不恢复历史DB或移动真实媒体。配置/就绪失败与恢复后的合法并发业务差异分开，后者只读调查。
- 最终verify只读核对两个实际二进制、现存业务摘要、worker实例/能力、1498282响应、三域名资源/TLS/Origin边界和原产品。`passed`不替代`businessStateStable`检查；媒体结论仅为本轮未操作真实媒体，未做全媒体逐字节/逐文件身份验证。

## Verification

- Lint：独立执行gofmt检查无输出，4份更改Python源与9份运维脚本AST/非执行compile/空白检查通过；运维脚本采用Python3.8语法，26个方法均有中文文档与入参/出参注解；`git diff --check`通过。
- TypeCheck：复核`local-verification.json`中Go vet/三包编译、两个二进制build及Vue typecheck退出码均0，逐文件SHA与当前冻结产品字节一致；未为相同产物重复编译。
- Tests：独立核对实际落盘core107项、catalogue-count27项与真实锁定依赖bridge报告一致。bridge无真实网络调用，保留缺页/损坏/检查点漂移回归。浏览器专项25项、4宽度双主题、16截图通过，单本和批量提示可见；该专项没有路由拦截，历史报告模板的`controlledUIResponses=true`误标已在汇总记录明确说明并修正源码，未覆盖原始证据。
- 以上本地验证是实际应用/worker加协议夹具及真实依赖离线验证；不是1498282真实图片下载或生产账号操作证明。最终目标证据待父代理追加。

## 来源

`prd.md`、`reproduction.json`、`independent-catalogue.json`、`research/page-count-contract.md`、`local-verification.json`、`source-manifest.json`和`deploy/runbook.md`；产品/spec差异以及本轮忽略目录中的9份运维脚本。`.trellis/.current-task`维持并行`12-19-comic-series-plan`。

## OCI构建与候选初次失败复核

`build-progress.json` 的终态为 `complete=true`、`passed=true`、`builtOnOCI=true`、ARM64，源摘要为 `c4cb8d5d110a19a9cff7750f5165fdfc01e6edd8c85b2fc5e509ebcedc2c2d8c`。前端类型/Go构建、Go vet/test、NAS和worker镜像四阶段退出码均0；两镜像和提取二进制SHA已记录。该构建包含批准的工作树修复，不是单纯HEAD镜像。

首次候选在组装验证runner时失败：Docker将Dockerfile的 `FROM sha256:<imageID>` 解析为 `NET_HOST_0072/library/sha256` 仓库名。`candidate-initial-failure.json`保留真实错误，不能将此轮记作回归成功或生产故障。根因修正为使用已inspect核对实际image ID的唯一候选本地reference，并在构建runner后再次核对该reference仍指向预期image ID；没有因此重建产品镜像或改变冻结产品源码。

独立复核 `retain-candidate-failure.py`：要求没有候选/发布终态、两个自有二进制摘要与成功build一致、scratch仅含空tmp/verify并确认原FROM形式，解析原/目标绝对路径都在本轮release内后，仅将两个自有目录rename保留为 `*-runner-failure-v1`。`candidate-retry-preparation.json`证明已保留失败材料并且没有运行回归、没有改变生产服务；脚本不递归删除、不动生产卷。

发布脚本又增加停机前的真实来源预览输入比较，拒绝在构建后来源配置变化时沿用旧候选证据。上述三个更改通过Python3.8 AST、非执行compile、中文文档/类型和空白检查，独立复核无阻断；新的候选回归及实际切换/公网结果仍待父代理提供，未将正在运行的进程当成成功。

## 最终OCI目标验收与业务差异闭环

独立读取并交叉断言 `source-manifest.json`、`build-progress.json`、`candidate-result.json`、`rollout-result.json`、`verification.json` 和 `business-review.json`，最终结论通过。全部成功终态绑定同一源摘要 `c4cb8d5d110a19a9cff7750f5165fdfc01e6edd8c85b2fc5e509ebcedc2c2d8c`、两个实际ARM64镜像ID及对应二进制SHA。首次runner失败与本次成功候选分别保留，没有覆盖或混称。

- `candidate-result.json`：实际候选二进制的无网络API专项27项与core107项通过，真实锁定依赖bridge离线通过；新空worker沿原受控代理只读查询1498282返回200、当前目录182页、来源标注185页、1章、空媒体文件清单，自有隔离容器已清理。没有真实图片下载、生产卷或生产会话。
- `rollout-result.json`：一致备份完成，数据库备份SHA256 `ec45ef1b32a2644e8f23f632878ecd008f017e21335150471bbbdc60dc9c5301`；12个批准文件发布，仅NAS和worker换成已验收镜像。其他12个容器身份、镜像、环境、挂载、端口与网络保持，complete仍RW、状态根仍RO；未发生回退。
- `verification.json`：实际两个运行二进制SHA和批准文件与候选一致；worker实例/工具能力保持。schema12、完整性ok、外键违反0；1用户、5库、191媒体、3来源、142采集任务等数据库事实及静态来源配置摘要保持；worker设置和受保护配置保持。三个域名源站/公网CA、Cloudflare、健康、候选资源字节和匿名门禁通过，Origin矩阵合计142项；MoviePilot与n8n及原初始化门禁正常。生产worker真实1498282预览200/182+185通过。

原始发布及验收JSON的 `businessStateStable=false`、`workerFacts=false`、`requiresReadOnlyReview=true` **保持原文**：142份操作文件字节在worker启动后变化，不能将该差异静默忽略或修改原始结果。父代理新增的 `review-business.py` 只读取停机备份和当前操作文件，逐层比对全部字段，仅向本轮私有证据目录写报告；没有回写操作文件、数据库或重试任务。其递归比较函数已独立执行验证，能够识别时间戳、状态、列表长度及列表元素变化。

`business-review.json` 的实际逐字段复核通过：142份均且仅 `operation.updatedAt` 改变，无新增文件；138 published与4 failed状态不变，操作ID和全部request、preview、executionBudget、manifest及其余字段保持。既有 `Service.New` 加载每个操作后调用 `saveLocked`（`internal/collectionworker/service.go:225`），该方法于626行刷新UpdatedAt，源码与观察吻合。没有恢复DB、重写用户状态或再次发布。原始字节稳定性检查失败仍是历史事实，经过独立只读调查后该项已闭环，`remainingUnresolvedChanges=false`。

最终限制保持：已验证真实编号元数据预览恢复与离线逐页完整性门禁，未采集真实1498282图片，不证明来源未列出的3页已取得，也未做生产账号浏览器会话操作或全媒体逐文件/逐字节校验。真实界面可由用户刷新后重试，预览应显示当前目录与来源标注的差异说明。

> `NET_` 网络端点与来源见[本地记录](../../../../local/markdown-network-endpoints.md)。
