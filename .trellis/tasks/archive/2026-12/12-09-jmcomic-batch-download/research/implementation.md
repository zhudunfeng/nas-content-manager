# JMComic 搜索多选实现记录

## 实际变更

- 业务变更仅在`web/src/components/CollectionJMComicDialog.vue`。新增`SearchSelection`，只保存当前搜索最多10本的规范编号和摘要标题；不保存完整查询结果页、不写浏览器存储。
- 搜索结果提供有中文名称和关联说明的原生复选框，`value`为漫画编号，结果行提供`data-search-album-id`。勾选按ID去重，满额后仅禁用新增，仍可取消已有选择。
- 在当前页结果之外保留“批量选择”区域：已选数量、“全选本页”“清空已选”“预览已选 N 本”、全本说明，以及可展开的跨页摘要和单本取消按钮。翻页加载或失败时仍能核对已有选择；加载中不允许修改或转换批次。
- “全选本页”加入本页全部未选漫画；超过剩余名额则完整禁用并解释，不静默截断。单本勾选、摘要和清空共用同一批次上限`collectionBatchLimit`。
- `clearSearch`仅清理当前页查询响应，分页及同条件重搜保留选择；新增`invalidateSearch`在关键词、排序、时间、来源或卸载时清空选择，并中止旧查询。条件watch使用同步失效，既有搜索请求对象/AbortController继续拒绝迟到响应。
- 当前所选来源需仍存在且启用；来源同ID修订号变化也清理未提交预览和批次。若已经冻结任务请求，只清理搜索选择，不丢弃任何已发出的未知任务body/UUID。
- “预览已选”把规范编号写入原`batchText`并切换既有批量面板，调用原`previewBatch`；只预览元数据，之后仍由用户确认目标库和下载。没有新增后端批量API、任务协议、下载权限或预算。
- 原单本“选择并预览”、章节选择、手工批量编号、逐本预览/失败、冻结UUID/完整body、已受理不重发和重复资源原任务读取保持原路径。
- 本地scoped样式沿用语义主题：复选标签和新操作至少44px高，键盘焦点描边，摘要有界滚动及长标题换行。新增中文业务日志只记录选中数量，不记录关键词、标题、链接或凭据。

## 已执行检查

```powershell
python -B scripts/project_env.py -- node D:/adunsoftware/nodejs/node_modules/npm/bin/npm-cli.js --prefix web run build
```

- 2026-12-09最终退出0，先执行严格`vue-tsc --noEmit`，再完成Vite生产构建，转换212模块。
- `git diff --check -- web/src/components/CollectionJMComicDialog.vue`退出0。
- 未新增或保留任何临时单元测试源/测试类。本实现阶段没有执行浏览器产品验收；由根任务新的真实隔离应用回归记录覆盖，不将构建成功当作业务入库成功。

## 本轮前端资产身份

- `web/dist/assets/CollectionCenter-PMO_wKUY.js`：SHA256 `cbcda8f9dbc45ecb2db2275b77d53d811b0ce89187b8fa0948d862303df99711`。
- `web/dist/assets/CollectionCenter-z9hQGqN6.css`：SHA256 `a82e493bbffc7a96742c39727aa28da1c59f630ecd4720532e2b2a8a6d7b8794`。
- `web/dist/assets/index-BvuG6eXt.js`：SHA256 `cd8aafdf3a9cab3d0cd1567ce8de640b74c36113b20f7b83fd85d139fbebbb70`。
- 若审查后再次修改，最终资产身份及浏览器结论以根任务`verification.md`为准。

## 边界与后续验收

- 选择仅在当前弹窗、同一搜索条件内保留，跨关键词或来源不累计；关闭和账号切换卸载会清理。未引入跨设备选择缓存或无限购物车。
- 批量只下载全本。超预算漫画仍需回到单本选择章节并获得新预览，不能在本地跳过服务端预算。
- 新选择入口复用现有逐本提交；部分预览失败、未知结果及原任务恢复仍需由真实隔离应用及单独标注的受控UI故障回归证明。
- 未访问真实漫画站点、NAS或用户实例，未提交、部署或归档。

## 来源

- 需求：`../prd.md`。
- 研究：`jmcomic-batch.md`。
- 规范：`.trellis/spec/frontend/app-contract.md`、`.trellis/spec/backend/jmcomic-contract.md`、`.trellis/spec/backend/collection-contract.md`、`docs/api.md`。
- 业务实现：`web/src/components/CollectionJMComicDialog.vue`。
