# JMComic 搜索多选代码复核

## Scope

- 复核日期：2026-12-09。
- 复核`web/src/components/CollectionJMComicDialog.vue`的搜索多选入口、现有单本选章及手工批次调用路径；只修改该组件和本报告。
- 依据本任务`prd.md`、`check.jsonl`、`research/jmcomic-batch.md`、`research/implementation.md`及前端、JMComic、收集任务协议；查看`CollectionCenter.vue`的实际轮询/来源刷新与`CollectionTargetFields.vue`的目标偏好路径。
- 未访问真实漫画站点、SSH主机、目标NAS或用户媒体；未提交、部署、归档任务。

## Findings (fixed)

- File: `web/src/components/CollectionJMComicDialog.vue:154`
- Issue: 来源选择器虽然在预览中禁用，父组件仍会轮询刷新来源。同ID来源修订或停用导致旧状态清空后，单本预览的晚到成功/错误只检查卸载信号，可能恢复旧预览或旧错误；旧批次循环也会继续读取剩余条目。
- Fix: 新增独立的预览代数。来源身份/修订改变时推进代数；单本、批次成功及错误仅允许当前代数修改界面，批次循环在每本前复核代数并停止旧读取。任务提交仍使用原有独立生命周期，不取消或替换已发出请求。

- File: `web/src/components/CollectionJMComicDialog.vue:351`
- Issue: 任意一行冻结请求后，来源刷新直接保留整个批次，连尚未发出的其他行也保留旧来源预览，界面仍可能尝试确认已知失效的元数据。
- Fix: 来源改变时保留每一行已冻结的完整请求、UUID、已受理任务和重复任务事实；仅清除尚无`input`的行预览，并显示需要重新预览的中文提示。已过期且结果未知的原请求仍可原体核对，已受理条目永不重发。

## Findings (not fixed)

- 无遗留的已确认代码问题。
- 最终浏览器集成由根任务统一运行并记录，不能用本报告的受控状态检查替代真实应用、worker、入库或阅读验收。根任务最终资产71项通过，证据`.runtime/verify/jmcomic-search-batch-final-recheck/result.json`；完整范围与中间失败见任务`verification.md`。旧资产65项不与最终结果累计。

## Verification

- Lint: 项目`web/package.json`未配置独立lint脚本，不能声称运行了ESLint；`git diff --check -- web/src/components/CollectionJMComicDialog.vue`退出0。
- TypeCheck: pass。执行`python -B scripts/project_env.py -- node D:/adunsoftware/nodejs/node_modules/npm/bin/npm-cli.js --prefix web run build`，其先运行`vue-tsc --noEmit`，退出0。
- Production build: pass。同一命令完成Vite生产构建，转换212模块。
- Tests: pass。通过stdin编译当前真实Vue SFC并执行其实际setup，使用真实Vue响应式状态，仅替换API传输和未挂载的子组件；25项断言通过，未新增临时测试源/测试类。
- 探针记录：`.runtime/jmcomic-search-batch-review-state.json`保存本次成功工具输出的转录、25项断言摘要和组件SHA256；这是执行记录，不是另一次测试或持久测试源。原始结果为`{"realVueSetupChecks":25,"result":"pass","temporaryTestFiles":0}`，组件SHA256为`856aef351b8e05aab5201347a82a5316010fb2e2f05bbb911f6162fae21345f1`。
- 状态覆盖：跨页保留与ID去重、最多10本、超限整页不截断、摘要移除、忙碌保护、关键词/排序/时间同步清空、手工编号重复拒绝、搜索多选顺序全本预览、预览标题权威性、预览不创建任务、来源修订下单本晚到成功/错误隔离、旧批次停止、冻结UUID/body保留、未发送条目重新预览、过期未知请求原体重试和已受理永不重发。
- 静态复核：原生复选框关联中文标签和说明；新增操作/摘要至少44px；语义主题色和可见键盘焦点；不把搜索标题传给下载请求；不新增后端API、浏览器持久业务缓存或第三方依赖。布局、焦点与媒体实际效果以根任务浏览器证据为准。
- Spec sync: 根任务已在`.trellis/spec/frontend/app-contract.md:104`同步“来源修订隔离预览响应、未发送条目失效、未知提交保留原体”，并补充对应检查项；协议仍复用原有独立全本任务。契约和PRD归根任务维护，本次复核未越权编辑。

## Final asset identity

- `web/dist/assets/CollectionCenter-BOaKmTd3.js`：SHA256 `8a19e989f83d160408717d69767d86850afae56d0a103445ddd9498d94313164`。
- `web/dist/assets/CollectionCenter-B6P7KZ0b.css`：SHA256 `dd703aa1e452534e48aa6a710833611f5442d91c3c4f756a723b46844a75644e`。
- `web/dist/assets/index-CjID1m3Q.js`：SHA256 `86b33e8baa9112bc05cb095660d593ff73e02a7bc217e5069dbe831be6b6d83e`。
- 最终集成结果与这些资产关联，来源路径由根任务`verification.md`记录；任何后续代码改动都需重新确认资产与适用检查。
