# 漫画1498282预览失败修复

## 根因与交付范围

生产执行端与同镜像隔离副本均复现：1498282专辑标注185页，唯一章节的当前图片目录列出182页。旧桥接要求两种计数严格相等，因而拒绝目录；应用又将JMComic预览422替换成通用执行端提示，隐藏了安全的具体分类。证据见 [reproduction.json](reproduction.json)。

当前修复将本次预览/采集绑定到全部已补全并核验的当前章节目录，同时保留可选 `reportedPageCount`，由应用用已校验数字生成明确中文提示。两种计数相同时省略新字段，保留正常旧身份和请求兼容；来源统计与全目录比较，不与选章总数比较。JMComic预览422经过原安全边界后保留具体中文原因。

单本和批量原本都渲染 `preview.warnings`，无需改Vue。运行修改为7个文件，另有3个回归脚本和2份API/使用说明，共12个批准文件。目录中的实际每一页仍须通过原执行重验、逐页清单、检查点、栅格验证和发布检查；缺少冻结页面、损坏、重复、别名、预算超限或目录漂移不能发布。

## 有意识的语义取舍与限制

无法根据185/182差异证明185是估计、广告或删除页，也没有成功完成独立HTML核对。本轮明确修订“完整”的含义为完整获取用户确认的当前冻结目录，提示未列出页面无法确认，不能声称182页证明原作品185页完整。研究阶段的独立HTML方案未采用为本轮门禁，其失败实验与最终设计区别保留在 [研究](research/page-count-contract.md)、[独立目录诊断](independent-catalogue.json) 和 [PRD](prd.md)。

长期可执行规则已回写 [JMComic合同](../../../../spec/backend/jmcomic-contract.md) 对应场景；相关用户/API说明是 `docs/jmcomic.md` 与 `docs/api.md`。预览和后续下载必须采用相同的当前目录规则，不能只让预览成功后在下载中重新使用旧总数等式；既有已接受任务的请求/hash不能被静默重写。

## 本地与构建验证

- [local-verification.json](local-verification.json)：Go三包编译/vet、两个实际二进制构建与TypeScript检查通过；真实固定 `jmcomic==2.7.12` 离线桥接回归通过。无真实站点图片下载。
- 应用+worker协议夹具：core107项、目录差异专项27项；浏览器专项25项，375/768/1024/1440宽度与明暗主题共16张单本/批量截图，实际提示可见，无路由拦截。
- 首次把新任务插入core改变了原夹具编号与异步时机；已拆独立专项并重跑core通过。浏览器原报告模板误标拦截状态，汇总说明实情并修正脚本报告，未覆盖原证据。没有为通过测试而改变产品逻辑。
- [source-manifest.json](source-manifest.json)：基线HEAD为 `9bd87caabd00f6b623bcf5d61ccf6f97ab7f7b12`（与之前c9637ee的产品源码相同），加明确批准的工作树修复，445个构建文件逐字节冻结。源摘要为 `c4cb8d5d110a19a9cff7750f5165fdfc01e6edd8c85b2fc5e509ebcedc2c2d8c`，不能把候选称为纯HEAD构建。
- [staging.json](staging.json)、[build-progress.json](build-progress.json)：全部OCI ARM64原机构建完成，前端构建、Go vet/test、NAS与worker运行镜像阶段退出码均0，实际镜像与二进制摘要绑定。
- 初次隔离runner构建把image ID误用为Dockerfile FROM仓库引用，尚未执行回归或切换线上即失败。已改为先后核验ID的本地镜像引用；原材料仅在本轮隔离根内重命名保留后重试。证据为 [初始失败](candidate-initial-failure.json) 和 [重试准备](candidate-retry-preparation.json)，没有重复构建产品镜像。

## 目标验证和发布状态

- [candidate-result.json](candidate-result.json)：新镜像提取的实际ARM64二进制分别通过真实锁定依赖桥接、目录差异27项和core107项；另以无生产挂载的新worker和原来源/受控代理真实查询1498282，返回200、1章182页、来源标注185页、空媒体文件列表，自有容器清理成功。
- [rollout-result.json](rollout-result.json)：一致性备份后仅重建NAS与worker，两个镜像均为 `comic-preview-1498282-c4cb8d5d` 标签，实际ID和二进制SHA与候选一致；其余12容器的身份、镜像、环境、挂载、端口与网络保持。最终Compose仅两个image变化，先前complete子树RW与父状态根RO保留。SQLite备份SHA256为 `ec45ef1b32a2644e8f23f632878ecd008f017e21335150471bbbdc60dc9c5301`。未触发回退。
- [verification.json](verification.json)：线上真实1498282元数据预览200、182/185差异仍保留；三个NAS入口均通过源站/Cloudflare公网CA/SNI、健康、页面/资源字节、匿名采集/回收/上传401及142项Origin检查。MoviePilot首页、n8n readiness及四种原注册保护路径正常。
- schema12、完整性ok、外键违反0；1用户、5库、191媒体、3来源、142采集任务、13上传、7上传文件、9分片、0回收记录的切换事实保持；静态来源配置摘要、账号/媒体/任务不可变事实、上传设置、worker设置与实例身份保持。本轮未操作真实媒体，不声称逐文件或全文件字节验收。
- 原始发布/验收JSON保留 `businessStateStable=false`、`workerFacts=false` 和只读复核标记，没有篡改结果。[business-review.json](business-review.json) 已将142个改变文件逐字段与停机备份比较：唯一变化是既有启动流程刷新 `operation.updatedAt`，138个published、4个failed状态及全部请求、预览、预算、attempt/resume、清单等其他字段保持，0新增，复核通过且无未决差异。原因是 `collectionworker.New` 每次载入都调用 `saveLocked`，后者更新时间；长期规则回写collection合同。没有回写旧数据库或重放任务。

## 维护与未完成事项

通过 `ssh instabox` 运维；真实连接值始终只在忽略的本地连接记录中。服务器本轮私有材料位于 `/opt/nas-content-manager/.runtime/deploy/comic-preview-1498282/`，具体冻结、构建、候选、空闲切换、一致备份、回退与验收命令见 [runbook](deploy/runbook.md)。回退仅恢复本轮配置/源码/镜像，不回写旧数据库或操作用户媒体。

请求的修复、原机构建、线上切换及目标验收均已完成；独立审查见 [review.md](review.md)。用户可刷新页面重新预览1498282，决定是否按提示采集当前目录。未创建生产账号/会话或真实采集任务，也未下载该作品图片；无法确认来源未列出页面及统计差异原因。尚未实际演练故障回退。隐私检查见 [privacy-check.json](privacy-check.json)。

本任务不提交Git、不归档，保留并行漫画分集规划的当前任务指针。修复代码、回归、规范和运维记录供用户审阅后自行提交；任务completed状态不替代以上实际证据。
