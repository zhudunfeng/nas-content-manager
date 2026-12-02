# 五项能力与自动化交付总结

归档补记（2026-12-02）：用户已明确要求全部归档；原状态与父子关系见[本批快照](../12-02-all-tasks-archive/research/pre-archive-inventory.json)，更新后的待办见[全项目总结](../../ARCHIVE-SUMMARY.md)。以下为原实施时点记录，其中“未提交/未归档”不表示本次操作结果；归档不扩大历史验收范围。

日期：2026-12-02。本任务保留在工作目录供review，没有执行归档或提交。以下以源码和实际运行证据区分交付与环境待验，任务状态本身不作为验收证据。

## 实际交付

完成用户选定的统一能力设置、入库目标记忆、需要处理中心、SxxExx订阅模板和外部成品自动入库。覆盖管理员网页、类型化API、原生桌面配置桥、后台协调和schema8持久化；复用既有下载、发布、只读登记、扫描与权限机制。用法见 `docs/automation.md`，逐项执行证据和平台限制见 `research/final-validation.md`。

五个实施子任务分别为 `../12-02-capability-settings`、`../12-02-target-preferences`、`../12-02-attention-center`、`../12-02-subscription-templates`、`../12-02-external-auto-import`；每项来源与验收映射统一写在本任务报告，不能用子任务状态代替结果。

## 可复用决策

- 配置保存、当前生效、上层覆盖、待重启和真正就绪分开；私密配置采用不可变修订文件加原子指针，明确应用先返回HTTP再进入原桌面串行生命周期。来源：`internal/app/capability.go`、`internal/desktop/capability_config.go`、`research/capability-settings-backend.md`；长期规则：`.trellis/spec/backend/capability-settings-contract.md`。
- 默认目标只建议新意图。按原请求归属绑定实际库编号，覆盖首次创建和已有库复用，后来的默认选择受CAS保护；`libraryId>0` 统一清除创建授权，删库不能恢复历史建库授权。来源：`internal/app/automation_targets.go`、`internal/app/collection_preview.go`、`internal/app/collection_import.go`、`internal/app/download_import.go`、`research/automation-implementation.md`；长期规则：`.trellis/spec/backend/automation-contract.md`。
- 当前映射每次明确保存产生新授权身份，已接受计划冻结该身份。旧任务可完成自己原计划，但不能借新映射读写新目标；配置CAS需确认更新行数后才清理旧观察。来源：`internal/app/automation_api.go`、`internal/app/automation_import.go`、`research/final-backend-review.md`。
- “需要处理”只投影底层事实，知悉不代表解决；完整读取失败保留旧事实。自动入库接受任务不代表完成，必须读取原任务的实际扫描覆盖。来源：`internal/app/automation_attention.go`、`internal/app/automation_import.go`；长期规则同上。
- 模板生成规则不能替代真实文件验证。题名和实际文件必须唯一且同季集，范围/简写、季包、多发行、多规则都保留人工处理。来源：`internal/app/collection_rules.go`、`internal/app/collection_bt.go`、`web/src/components/CollectionSubscriptionDialog.vue`。

## 踩坑与约束

- Vue可选Boolean缺省会成为false；“默认启用，显式关闭”的组件参数必须给true默认。真实网页未发出偏好GET才暴露此问题，仅检查存储/API不能覆盖。来源：`research/frontend-implementation.md`；已回写 `.trellis/spec/frontend/app-contract.md`。
- 验证夹具也会改变业务共享状态：新增订阅会合法更新同key的目标偏好，已入库集数会进入跨来源历史去重。应隔离场景或安排时序，不能为满足断言放宽原请求归属/去重。来源：`research/automation-implementation.md`、`scripts/verify_automation.py`；长期提示已回写 `.trellis/spec/guides/cross-layer-thinking-guide.md`。
- 浏览器、桌面验收需要复制独立静态资产，避免并发Vite重建删除共享目录；绑定产物摘要并检查执行前后不变。来源：`scripts/verify_capabilities.py`、`scripts/verify_automation_browser.py`。
- size/mtime稳定窗口只能用于外部约定的完成目录。默认不补抓已有内容，失败读取不能确立历史基线，也不改变独立媒体库的原扫描范围。真实生产者写入协议和NAS挂载行为需目标环境确认。

## 验证证据

可重复脚本为 `scripts/verify_automation.py`、`scripts/verify_automation_browser.py`、`scripts/verify_capabilities.py`，并执行原采集、下载、家庭权限、备份与基础媒体回归。完整自动化53项、网页51项、原生19项、下载42项通过；最后目标归一化以最终同SHA程序的6项定向回归验证，不能把各轮不同产物或重复断言累加。具体身份、失败记录和命令见 `research/final-validation.md`。最终七份构建及源码摘要见 `.runtime/verify/automation-normalized-artifacts/artifact-identity.json`。Go vet/包编译、前端严格类型/构建、Python AST、格式/差异和Trellis上下文检查有独立记录。临时生成的Go行为测试执行后清除，长期集成脚本保留；空Go测试套件不计为行为通过。

## 未完成事项和下一步

本地交付不替代真实NAS、Linux/Docker/ARM运行、实际qB/Torznab/RSS/外部服务、普通用户干净Windows安装、长期负载或磁盘故障验收。Linux amd64/arm64主服务与worker仅已交叉构建。下一步按 `docs/automation.md` 在目标环境配置实际能力与专用完成目录，先试运行订阅，再明确启用自动化，观察真实条目和恢复状态。既有UAV review任务保持原证据和状态；本任务不扩展通知或备份调度。维护者可查看当前差异和证据后再决定提交与部署。
