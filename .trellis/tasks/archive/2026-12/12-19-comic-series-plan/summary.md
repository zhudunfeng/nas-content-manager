# 漫集功能实现交付记录

- 日期：2026-12-19（Asia/Shanghai）。
- 用户后续要求“按计划实现”，沿用本地至少2个不同可读章节才显示漫集；本地实现交付后状态为review，未归档。
- 最终主服务：`.runtime/bin/comic-series/nas-final.exe`，SHA256 `ca9f26af29f88e446860f170e6111e2b00901d815ebae3d2f4b273a065804f26`。

## 实际交付

- 漫画列表默认混排漫集与单章。作品跨任务补章、同章多版本、作品/章名/标签搜索、库筛选及三种排序由服务端先授权聚合再分页。
- 同页章目录和版本选择，开始/继续/重新阅读、任务“查看漫集”、原阅读器上一章/目录/下一章，保留原Item与章内页码、收藏和标签。
- 接受任务原事务冻结章节映射，精确发布/扫描覆盖后建立关系；历史有界回填使用本地原目录与内容身份，无法恢复则保留单章。
- schema13增加三张STRICT表，同步36表快照精确检查与离线维护明确支持13，未来14拒绝。
- 规范、API及[使用说明](../../../../../docs/comic-series.md)同步；源码交付见[后端](backend-implementation.md)、[前端](frontend-implementation.md)、[独立检查](check.md)和[专项验证](verification-implementation.md)。

## 可复用决策

- 自动漫集属于库内作品关系；私人“我的合集”和原每章Item/进度独立。公共身份为library/provider/source/album，标题不作键。
- 精确发布事实、ACL、回收和missing先于聚合计数；章数按不同chapterId，副本保留且不合并个人页码。
- 任务映射接受后不可变，不能修改历史private请求或下载重复fingerprint。目录使用冻结全本序号而非所选数组下标。
- 原阅读器切章先保存旧章快照，失败停留并恢复交互；迟到请求按账号代次取消，末页不自动跳章。

## 踩坑与约束

- `task.itemIds`来自map遍历，没有章节顺序；00002也不是chapterId。历史目录必须按原兼容identity序列化校验，引用相同/总页数相同不足以证明章节一致。
- 独立检查发现并修复历史目录调序可能误回填的问题；真实SQLite恢复边界用例通过后已删除临时测试源码。
- 上游插章改变目录序号时不自动重排；无法确定的新章保留普通条目。缺少原目录的旧任务不联网猜测。
- 来源离线不拆散仍可读的已发布作品；回收、missing、ready或授权失效即时收缩投影。
- 既有获取流程首次采纳执行预算可能在acquiring阶段合法增加一次revision；高级验证改为按同一持久预算阶段严格核对修订不随逐页进度增加，并保存安全采样，不改业务。
- 实现期间外部会话推进HEAD并提交部分在写文件。本会话及代理未执行Git提交、暂存或回滚，按实际共享文件继续完成；最终不能只按当前HEAD差异识别全部交付文件。

## 最终验证证据

全部下列最终业务运行使用同一主服务摘要；运行根在被忽略的`.runtime/verify`，任务仅保留安全结果摘要。完整凭据/数据库不应整体上传。

| 验证 | 结果与来源 |
| --- | --- |
| 漫集API/数据/迁移 | 79项通过，[结果](evidence/comic-series-result.json)、[断言](evidence/comic-series-assertions.json) |
| 漫集浏览器 | 52项通过（含25项真实准备断言与27项页面断言），0未处理异常，[结果](evidence/comic-browser-result.json)；四宽双主题16图已审阅 |
| 原漫画阅读器 | 80项通过，`.runtime/verify/comic-reader-final-20261219/result.json` |
| 核心五媒体/大文件与下载 | 64/42项通过，`.runtime/verify/comic-regression-final-20261219/run-manifest.json`；5GiB稀疏仅证明HTTP偏移 |
| 家庭权限/回收/私人合集 | 329/77/34项通过，对应`comic-family-final`、`comic-recycle-final`、`comic-albums-final`的20261219运行根 |
| 视频剧集/上传schema | 32/16项通过，`comic-video-final-20261219`与`comic-uploads-final-20261219` |
| 备份存储/离线维护 | 18/86项通过，`comic-store-final-20261219`与`comic-offline-final-20261219` |
| 原JMComic高级选章/进度 | 148项通过，`.runtime/verify/comic-jmcomic-final-20261219-r2/result.json`；首轮旧断言失败记录保留 |
| 账号改密及重验证 | 单独28项通过，`.runtime/verify/comic-account-mutations-final-20261219/result.json` |
| 静态与构建 | Go格式/vet/test编译/build及Vue严格类型/生产build通过；独立检查中的临时边界用例执行后清除 |

最终汇总见[completion-check.json](completion-check.json)。Go仓库最终没有保留单元用例，常规go test结果仅证明编译，行为证据来自上述真实链路与已执行的临时用例。

## 未通过与未覆盖

- 完整在线账号套件未通过：异常大正文提前EOF/半关闭连接分支出现Windows `WinError10054`，首次和最终产物复验均保留失败；此前52项及100次413已通过。本功能未改该HTTP处理逻辑，没有将重置算成413成功。见`.runtime/verify/comic-account-final-20261219/result.json`及`oversized/oversized-result.json`。账号变更与86项离线维护另行实际通过。
- 浏览器未额外注入跨账号迟到响应与连续快速切章专项；现有代次取消路径经独立源码审查，账号隔离与进度失败恢复已有真实服务证据。
- 控制协议夹具不代表真实JMComic站点；生产历史可回填比例、Docker、真实NAS和吞吐未验证，未部署。

## 规范回写与下一步

- 长期契约已写回`.trellis/spec/backend/comic-series-contract.md`，并更新两端索引、JMComic、运行时、视频剧集、上传、备份及离线维护规范；API与使用说明同步。
- 可先审阅本地改动。生产升级前需要可验证备份和独立部署验收；旧schema12程序不能直接打开schema13。
- 不自动提交或归档。现有Trellis任务保留review，后续可用`/finish-work`整理提交与归档。
