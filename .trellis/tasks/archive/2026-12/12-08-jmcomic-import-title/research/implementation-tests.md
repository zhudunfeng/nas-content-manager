# JMComic 名称修复实现与临时回归

## 实际实现

- `internal/app/collection_import.go:addCollectionGate` 将已持久化的 JMComic/comic 主标题附到扫描发布快照，展示信息不参与授权。
- `internal/app/download_gate.go:collectionComicTitle` 按实际发布目录取得标题；直接图片目录须仍在已发布清单中，可沿已识别真实目录别名查找，找不到则保守回退。
- `internal/app/jobs.go:indexItem` 仅在已发布 JMComic 目录显式提供主标题时更新旧标题；普通媒体保留现有 upsert 行为。
- `internal/app/collection_import.go:syncCollectionJMComicTitles` 在真实入库覆盖与历史周期复核成功后修正名称。精确匹配目标库、路径、size、mtime、activeRecycleItem 与当前任务 revision/ready/title，只改 title/updated_at。
- `internal/app/collection_runtime.go:verifyCollectionPublished` 的既有每轮 256 条轮转窗口在原文件版本验证通过后执行名称回填。
- `importCollectionTask` 的 covered 早返回也先同步名称，避免旧目录已覆盖便跳过修复。

## 验证证据

2026-12-08，本机 Windows，全部命令均经 `python -B scripts/project_env.py --`。

1. `.tools/go/bin/gofmt.exe -w` 四个修改的业务 Go 文件通过。
2. `go test ./internal/app` 首次编译通过（临时行为测试编写前，此次仅编译证据）。
3. `go test ./internal/app -run TestTemporaryJMComic -v -count=1` 通过，耗时 1.324s：4 个顶层测试，共 **24 个叶子场景**。
4. `go vet ./internal/app` 通过。
5. `git diff --check` 通过，仅提示仓库原 CRLF 策略，无空白错误。

临时行为测试使用真实 SQLite 当前 schema9、真实隔离文件及当前应用方法，没有上游网络请求。源文件 `internal/app/jmcomic_title_temporary_test.go` 在执行完成后按用户约定删除。

### 24 个叶子场景

- 标题验证 11 项：完整中文/斜线/冒号/方括号名称、480 字节长中文原样保留、空、Unicode 空白、换行、DEL、非法 UTF-8、超 512 字节、URL、其他来源、其他媒体类型。
- 发布门禁 1 项：已发布第 1/3 章映射正确，未选第 2 章、staging、库父目录、unpublished 均不提供标题。
- upsert 1 项：修复数字旧名称，之后普通无显式标题扫描不再覆盖名称；ID、路径、收藏、中文标签和阅读进度保留。
- 历史周期回填 11 项：有效清单修复且重复执行幂等；其他来源、空标题、未发布、真实文件版本变化、索引版本变化、missing、回收记录、目标库缺失、库类型变化、任务 revision 过期均不误更新。
- 有效历史修复另核对 duration/width/height/enrich_state 保持原值，不把改名变为媒体重处理。

## 工具限制与边界

- 系统 PATH 无 `gofmt`；已通过 `go env GOROOT` 定位仓库 `.tools/go/bin/gofmt.exe` 后完成格式化，不改用户环境。
- 本报告为本地实现专项，不代替主代理执行的真实 app/worker 端到端、全包检查、真实站点或目标 NAS 验收。
- 没有修改数据库 schema、图片清单、页序、真实文件路径、公开 API 或前端模型。
