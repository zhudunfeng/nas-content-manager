# 漫集后端实现记录

## 实际变更

- `internal/app/comic_series_schema.go`：schema13，新增3张STRICT表；`comic_series`按library/provider/source/album唯一，`comic_task_chapters`冻结原任务的原章节ID、全本序号、目录前缀与页数，`comic_chapter_items`保留原Item的多版本关系。
- `comic_series_import.go`：新任务在接受事务中保存映射；实际发布清单与扫描目录Item的页数、size及mtime匹配后建立关系；历史已发布任务复用原预览本地回填；缺失快照或异常历史标题跳过，目录顺序冲突保留普通Item。
- `comic_series_store.go`：当前账号ACL、missing、回收和准确发布事实共用SQL集合；目录漫画只聚合直接图片，普通单文件复用原发布谓词；先不同chapterId聚合再搜索、计数、排序、分页。
- `comic_series_api.go`：漫画混合列表、章目录、版本列表、原Item章上下文；跨页上一/下一章重新打开原来源，跳过已失效文件；任务详情仅在唯一可读多章作品时附加comicSeriesId。
- `store.go`、`backup_verify.go`、`account_offline_store.go`：运行头13、36张必需核心表，精确STRICT及隐藏字段检查，离线支持显式5–13并拒绝14，不启动回填。
- `collection_store.go`、`collection_import.go`、`collection_runtime.go`、`collection_api.go`、`collection_models.go`、`server.go`、`sharing_access.go`：任务接受、入库、轮转历史验证、详情与viewer只读路由接入。
- `video_series_store.go`：复用的单文件发布谓词同时排除collection的removed和download的media_remove事实，防止单文件漫画投影忽略管理员处置。

所有业务文件在已有工作区修改上增量编辑；未执行Git提交、回滚或部署。

## 临时边界检查（已执行并清理源码）

临时`comic_series_temporary_test.go`运行3个用例并通过，随后按项目要求删除：

1. 新schema精确结构、生成隐藏字段拒绝、schema12冲突迁移完整回滚且无部分表，离线13允许/14拒绝。
2. 基于明确标记的数据库夹具验证不同章去重、最近进度版本选择、零基末页完成、搜索零命中、missing导致resumeUnavailable及未授权账号无记录。
3. 基于明确标记的发布账本夹具验证目录仅合计直接图片，说明文件不参与；ready撤销、Item大小变化和原页面removed立即移除投影。

这些夹具验证SQL/迁移边界，不宣称真实下载；实际下载→发布→扫描→读取链由独立`verify_comic_series.py`执行并记录。

## 编译和静态检查

通过项目环境运行并通过：gofmt、`go vet ./...`、`go test ./...`、`go build -o .runtime/comic-nas.exe ./cmd/nas`。最终常规go test显示仓库无保留Go测试，仅证明包编译；上述临时用例为独立的已运行行为证据。

## 兼容与后续检查

- 脚本旧头假设需从12改为13，核心表数33改为36；真正旧schema12升级夹具要移除新3表，不应只改user_version。
- API严格使用wire-contract.md；sort为recent/title/progress，默认recent；分页默认48且最大96，超限400。
- 历史映射需要原collection_previews.body以及原private引用；不存在时保留单章并中文记录，不访问网络。
- 全部读完按当前账号各章首选版本`total>0 && position>=total-1`计算，未使用UI百分比阈值。
- 无生产/NAS部署、无真实站点可用性和吞吐验证；独立集成/浏览器与Trellis检查结果由主会话汇总。

## 原JMComic高级回归的修订采样诊断

2026-12-19对`.runtime/bin/comic-series/jmcomic-final.log`的原高级回归失败作只读诊断；本次诊断未修改业务代码，也未改变已构建产物。

- 失败在`scripts/verify_jmcomic.py`的`watch_selected_task`：把全部`state=acquiring`进度样本的revision强制限定为单个值。此前真实获取、完整性、发布、扫描入库及多个单调页面快照均已通过。
- 原执行预算机制可在相同acquiring状态内产生一次合法revision递增：`internal/collectionworker/service.go`的`startHTTP`只保存queued操作并立即返回，尚无ExecutionBudget；300ms轮询的`scheduler`调用`setExecutionBudgetLocked`后才保存实际预算并启动running。
- 应用`internal/app/collection_runtime.go`第一次收到queued即切换acquiring，之后协调轮收到已经冻结的预算；`collection_settings.go:127`的`collectionAdoptExecutionBudget`会将预算持久化进原plan，并通过`persistCollectionTask`加一次revision。相同阶段和message不产生额外阶段事件，因此只看应用阶段日志无法发现这一次合法预算采纳。
- 失败隔离库中该任务最终revision为9，有7条正常阶段事件；加上首次建库绑定和一次执行预算采纳，与持久化路径一致。新增`collectionAttachComicSeries`仅查询，新映射和关系写入不修改任务revision。
- 主会话将加强验证采样：独立读取本地持久state/revision与`plan.executionBudget`，只对acquiring阶段分组；预算未冻结与已冻结各自revision必须稳定，只允许一次nil到冻结预算且revision恰好加1。安全采样证据与原失败保留，不将合法预算写入误称为逐页进度写入，也不放宽逐页进度不修改业务修订的要求。
