# Research: JMComic 下载入库名称传递

- Query: 插件已取得漫画标题，为什么入库漫画显示数字目录；如何在不修改路径和现有阅读结构的前提下保持标题严格一致。
- Scope: internal
- Date: 2026-12-08

## Findings

### 根因与数据流

- `internal/collectionworker/jmcomic_bridge.py:67` 将 `album.name` 作为漫画主标题；`:60` 另有章节标题。下载输出使用固定数字章节和图片编号（`:300`、`:311`），这是既定路径安全与页序合同。
- `internal/app/collection_preview.go:307` 将执行端标题保存为公开预览 `p.Title`；`:437` 创建任务时正确保存 `CollectionTask.Title=p.Title`。标题并未在获取阶段丢失。
- `internal/app/collection_models.go:137` 的持久任务字段 `Title` 已足够作为权威名称。扫描不需要再次访问上游，也不需要延长预览 TTL。
- `internal/app/jobs.go:263` 对漫画目录直接图片聚合，`:301` 调用 `indexItem`。`indexItem`（`:401`）以路径 basename 生成标题；目录 `00001` 因而入库为同名。INSERT 的冲突更新子句没有更新 `title`，导致后续重扫无法纠正旧错误标题。
- `internal/app/collection_import.go:123` 的 `collectionImportTargets` 正确把已发布图片按直接父目录形成漫画覆盖清单。它检查的是 path/size，不涉及 title。
- `internal/app/collection_store.go:269` 的 `collectionTaskList` 排除 completed；`internal/app/collection_runtime.go:316` 的周期 `verifyCollectionPublished` 继续按 rowid 游标、每轮最多 256 条验证历史发布任务，但当前并不修复标题。

### 推荐最小可靠方案

1. 复用 `addCollectionGate`（`internal/app/collection_import.go:34`）已经加载的任务持久记录，在查询中读取 `kind,title,content_type`，将仅 JMComic/comic 的安全非空任务主标题附到 publication。不要将上游标题放到真实文件路径或 manifest 中。
2. `runScan` 使用已有同一扫描门禁快照，在 `gate.allow` 与图片版本检查通过后，为该 publication 对应的章节目录提供显式展示标题。其他来源和一般漫画目录继续使用旧 basename 规则。
3. `indexItem` 仅在显式 JMComic 标题存在时更新冲突项 `title`。保持 `(library_id,relative_path)` 唯一键和 ID 不变，不覆盖标签、收藏、进度，不因仅改标题触发重新获取媒体或重建用户状态。
4. 按主代理已确认的严格一致语义，每个章节漫画条目的 `Item.Title` 都等于获取时的 `task.Title`；不要自行加 `第N章`、章节标题或编号，也不合并漫画聚合结构。
5. 如需自动修复此前 completed 任务，复用 `verifyCollectionPublished` 在文件验证成功后的周期窗口做 exact target 标题修复。仅针对已绑定的漫画库、已发布清单实际对应且仍活跃的目录索引；不要全表按 basename 匹配。无标题回退为原有目录标题，不把空值写入索引。

### 门禁与边界

- `internal/app/download_gate.go:67` 一次加载扫描门禁；`:237` 的 `allowLogical` 沿路径祖先查 `gate.finals`，可复用该索引避免每个页面遍历全部任务。
- `downloadPublication`（`:36`）可以携带仅供显示的来源标题；展示元数据不得影响 ready、清单、路径及版本校验。
- `gate.allow`（`:270`）还处理 Linux bind mount 的物理路径映射，以及 `resolveAlias`（`:336`）的同目录身份别名。标题查找应考虑已获准的别名路径，或明确保守回退，不能因有标题放宽门禁。
- `collectionPrivate`（`internal/app/collection_store.go:20`）没有保存完整漫画章节 metadata；它保存操作请求和身份。`collection_previews.body` 保存章节元数据，当前未找到删除预览的逻辑，但不应把修复依赖于继续存在的过期预览。
- 原始漫画名称在 worker 已经过 `safeTitle` 规范化。主应用不应再使用 `collectionSafeMessage` 的更短截断规则改变合法任务标题。
- 回收站逻辑使用 `activeRecycleItem`，标题更新必须遵守该过滤，不恢复回收项、不修改已冻结或变更版本的产物。

### 验证建议

- 使用 `scripts/verify_jmcomic.py` 的真实 app/worker 协议样例，断言搜索/预览/task 的主标题与所有 `itemIds` 对应的 Item.Title 相同，同时阅读页数和页面字节仍然正确。
- 单章、多章、显式选章（尤其选择第2章而非首章）都应使用相同 task.Title；修改样例标题可包含中文标点、路径分隔符等展示字符，确认磁盘仍为受控数字路径。
- 重复扫描与重启后扫描：ID、收藏、标签、进度保持；手动把样例 items.title 改为数字旧标题后，应通过重扫或周期回填恢复。
- 普通本地漫画、其他 collection 来源、空白/无效标题、未发布/版本改变/回收项目不得受误更新。

## Files Found

- `internal/app/jobs.go` — 漫画目录聚合、basename 命名与索引 upsert。
- `internal/app/collection_preview.go` — 预览标题到持久任务标题的正确传递。
- `internal/app/collection_models.go` — 标题、实际条目 ID 与任务持久字段。
- `internal/app/collection_import.go` — 发布门禁加载、漫画精确覆盖及入库状态。
- `internal/app/download_gate.go` — publication、成品祖先索引与别名验证。
- `internal/app/collection_runtime.go` — 周期历史产物验证窗口。
- `internal/app/collection_store.go` — 私密快照、任务计划、completed 任务排除规则。
- `scripts/verify_jmcomic.py` — 真实 app/worker 的离线协议回归样例。

## Related Specs

- `.trellis/spec/backend/jmcomic-contract.md` — 固定数字路径、完整选章与页面发布，不改变全局图片分类。
- `.trellis/spec/backend/collection-contract.md` — 精确 import coverage、版本门禁、独立获取/发布/入库状态。
- `.trellis/spec/backend/runtime-contract.md` — 扫描幂等、用户状态保留、数据库单连接与回收边界。

## External References / Versions

- 无外部研究需要。本修复不调整固定 `jmcomic==2.7.12` 版本或上游调用协议。

## Caveats / Not Found

- 可用 CodeGraph CLI 是 `D:/adunsoftware/nodejs/codegraph.cmd` / `codegraph.ps1`，`Get-Command codegraph` 未匹配不代表未安装。通过 `. ./scripts/project-env.ps1` 后运行 `codegraph.cmd query indexItem --limit 5`、`callers indexItem`、`query collectionPrivate`、`query collectionImportTargets` 等完成了符号检索；没有刷新或修改索引。
- `project_env.py -- codegraph.cmd ...` 会明确拒绝 .cmd/.bat，可先加载 PowerShell 项目环境；无需安装工具或更改用户级配置。
- CodeGraph 索引已有旧时间戳，符号边界以当前源码读取为准。
- 本研究仅形成修复建议，未运行功能回归，未验证真实站点或远端生产数据。
