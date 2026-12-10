# JMComic 入库漫画名称修复交付记录

## 实际交付

- 插件获取预览和任务中的漫画主标题原本正确；修复目录漫画扫描用 `00001` 等磁盘章节名命名、冲突更新也不纠正标题的问题。
- 已发布 JMComic 的单章、多章、选章漫画条目均使用已保存的获取主标题，保持数字章节路径，不拼接章节名。
- 重扫、已覆盖目录的入库及历史有界发布复核可以原地纠正旧数字标题；保留条目 ID、路径、媒体版本、收藏、标签和阅读进度。
- 来源：`internal/app/collection_import.go`、`download_gate.go`、`jobs.go`、`collection_runtime.go`；用户说明 `docs/jmcomic.md`、API 行为说明 `docs/api.md`。

## 可复用决策与约束

- 展示标题与存储路径身份分离，受控数字路径不应作为已获取作品的展示名；也不能通过重命名远端标题目录修复显示问题。
- 复用持久任务标题和发布门禁快照，不依赖短期预览、外部网络或重新下载。
- 仅匹配 JMComic/comic、合法非空主标题及实际已发布覆盖条目，普通来源保持既有扫描语义。
- 历史修复复用每轮最多 256 条的成品验证窗口，先核对文件，再按库/路径/size/mtime/activeRecycle 与任务 revision 精确更新；不恢复回收项或绕过发布检查。
- 长期规则已回写 `.trellis/spec/backend/jmcomic-contract.md`；根因和路径来源见 `research/title-flow.md`。

## 验证证据

- 修复前真实隔离应用/worker 的名称断言失败保留在 `.runtime/verify/jmcomic-title-before/`。
- 实现阶段临时 Go 专项 24 个叶子场景、独立补验 6 个叶子场景通过并删除测试源，分别见 `research/implementation-tests.md`、`research/check-report.md`。独立审查无额外业务缺陷或修改。
- 基础最终 97 项、高级选章与进度 148 项、核心 52 项、资源收集 27 项、发布自检 131 项通过；基础最终证据 `.runtime/verify/jmcomic-title-final-recheck/result.json`，包含实际入库重试。
- 补充基础验证一次在前置请求处发生 Windows 连接重置，失败记录 `.runtime/verify/jmcomic-title-final/` 保留；未改业务代码重新完整验证后 97 项通过，不将中断计入通过证据。
- Go 全包 vet/test、主服务/worker 构建、前端类型/构建、AST 和空白检查通过。清理后 Go test 为编译证据。
- 完整命令、产物摘要、失败记录、最终审查与证据路径见 `verification.md`、`research/check-report.md`、`docs/verification.md`。

## 未完成事项和下一步

- 本机 Windows 隔离验证不代表真实站点、Python 上游桥接、Docker 或目标 NAS 验收；未操作或部署生产实例。
- 发布此修复需用户正常审阅提交并更新主应用；历史标题在部署后的轮转复核或手动重扫时修正。
- 本任务独立审查已完成，保持 review 供用户验收；未自动提交或归档。
