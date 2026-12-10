# 交付复盘：引擎管理媒体回收修复

## 实际交付

修正 `recycleLocation` 对所有下载/采集目录一律拦截的问题：只有实际通过发布门禁的精确媒体条目可以回收。复用原管理员权限、同卷移动、身份/清单校验、恢复和清理机制。集成回归保留在 `scripts/verify_recycle.py`，最终回收与Edge验收106项通过，详细产物身份与其他回归见 [acceptance.md](acceptance.md) 和 [verification.json](verification.json)。

## 可复用决策

- 单纯放开路径会使后台把合法回收误判为丢失并撤销整批发布。采用持久化文件处置事实：采集保留原清单并设置服务端 `removed`；下载保留冻结选集，以当前清单版本/文件编号的已完成 `media_remove`操作记账。来源：`internal/app/recycle_publication.go`、`internal/app/downloads.go`。
- 处置事实、任务revision和moving意图同事务提交；恢复或移动失败核对时同事务撤销，永久清理后保留。旧任务快照使用原有revision CAS拒绝覆盖。来源：`internal/app/recycle.go`、研究记录。
- 全回收是有依据的有效空投影，不能把任意空目标或普通丢文件视为成功；全回收后不再授权成品根，防同名目录/文件复活。来源：`internal/app/collection_import.go`、独立质量审查证据。
- SQLite仅一个连接时，事务内不能调用重新占连接的完整门禁加载；在同一事务读取任务归属并使用已有文件身份凭据。来源：`updateRecyclePublication`。

长期规则已回写 `.trellis/spec/backend/recycle-contract.md`、`download-contract.md`、`collection-contract.md`；使用说明更新 `docs/recycle-bin.md` 和 `docs/api.md`。

## 踩坑与约束

- 下载和采集会异步复核/入库；仅临时排除回收条目不足以覆盖永久清理和重启。
- 根目录授权必须与剩余实际发布文件一致；入库目标为空必须能追溯到所有原文件的管理员处置事实。
- 初轮集成夹具错误地要求已完成任务的提示变化；改为重启前置为真实待入库状态，以后台实际检查和状态完成证明执行，不修改生产业务去迁就提示。
- 容器原只读挂载不会因后端修复自动变为可写；模板增加显式卷权限选项且保留默认ro。
- 活动BT引擎主动重校验仍维持原冻结保护；不以本地归档夹具宣称真实BT/目标NAS验收。

## 验证证据与下一步

最终回收站106、核心64、账号169、家庭329、备份存储18项；采集27、下载42项属于审查前构建，Go及前端检查通过。来源见 [acceptance.md](acceptance.md)，没有用任务状态替代实现证据。临时生成的单元测试源已删除，集成工具保留。

任务保持review，未提交、未归档、未部署。下一步由用户审查后决定提交和目标部署；目标运行时需启用对应卷rw，并验收NAS/Linux实际挂载及活动引擎状态。真实SSH连接信息仅引用 `.trellis/local/instabox-connection.md` 或 `ssh instabox`。
