# 漫集前端实现记录

## 实际改动

- `web/src/types.ts`：新增漫画聚合条目、漫集摘要、章节/版本目录及相邻章节DTO，任务详情增加可选`comicSeriesId`。
- `web/src/comic-series.ts`：中文章节名回退和开始/继续/重新阅读按钮标签。
- `web/src/components/ComicSeriesCard.vue`：独立漫集卡片，显示作品标题、真实章数、搜索匹配章数，不代替章节执行收藏/删除。
- `web/src/components/ComicSeriesPanel.vue`：作品章节分页/搜索、版本分页/选择、原Item详情、开始/继续/重读和最近章节不可用提示；可复用到原阅读器内。
- `web/src/App.vue`：仅漫画分类改用服务端`comic-entries`聚合列表，保留其他分类Item API；原位打开/返回漫集并保留列表筛选、分页、滚动；重读仅以第一章位置0打开；清理账号私有漫集状态。
- `web/src/components/ReaderDialog.vue`：查询原Item的最新章节关系、上一章/目录/下一章，先快照并保存旧章进度，再释放旧请求/图片/观察器后交接新实例。保存失败保持原章，恢复观察器与当前页定位；切章期间冻结页码、滚动回调、图片布局、键盘和进度事件。
- `web/src/components/CollectionTaskDialog.vue`与`CollectionCenter.vue`：真实详情达到阈值时提供“查看漫集”，先关闭任务原生对话框再跳转，保持单弹窗。

## 账号和异步边界

- 新面板读取绑定打开时账号代次，取消过时详情/版本/Item请求；作品切换时废弃旧继续阅读请求及loading状态，并检查捕获的seriesId。
- App漫画列表读取检查账号代次、当前controller和取消状态；退出清空所有漫画条目与目标作品。
- 章节切换独立重新授权目标Item，原章异步回调不能保存到新章。首末章禁用，不提供末页自动切章。

## 已执行检查

- `python -B scripts/project_env.py -- npm --prefix web run build`执行两次，均通过Vue严格类型检查及Vite生产构建；第二次包含最终逻辑修改，267模块。
- `git diff --check -- web`通过。
- 没有生成单元测试源码，没有执行Git暂存或提交，没有部署。

## 待集成验证

- root负责真实后端/浏览器端到端验证、四种宽度与明暗主题、进度API证据及规范更新。
- 当前证据为构建和静态检查，不能代替真实下载、读图、权限或浏览器验收。
- 实现期间外部会话将HEAD推进至`8ea5731`，部分本任务新增前端文件已进入外部提交；本代理未执行提交，按实际磁盘继续实现且未重置任何文件。

## 浏览器定位

- 漫集卡片：`.comic-series-card`，打开按钮无障碍名称为`打开漫集：作品名，共 N 章`。
- 作品面板：`section[aria-label="漫集章节"]`；继续按钮为`开始阅读`/`继续阅读`/`重新阅读`。
- 章节：`button[aria-label="阅读章节：章节名"]`；目录分页`nav[aria-label="漫画章节分页"]`。
- 版本入口：`N 个版本`；版本分页`nav[aria-label="章节版本分页"]`。
- 原阅读器：`[aria-label="漫集章节控制"]`；按钮`上一章`、`章节目录`、`下一章`；`.reader-footer`仍控制章内翻页/翻组。
- 任务详情：按钮`查看漫集`。
