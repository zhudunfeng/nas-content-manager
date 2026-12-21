# JMComic 页数预算交付总结

日期：2026-12-10（Asia/Shanghai）。

## 实际交付

- JMComic 来源新增 `jmcomicMaxPages`，默认 1500，允许 1–10000 的整数；新建、编辑、列表读取、启停和重启均保留设置。历史缺省来源自动使用 1500；旧客户端完整编辑省略字段时保留已存值。
- “资源收集 → 来源 → 编辑 JMComic 来源”提供“单次下载最大页数”，单本和批量预览显示服务端实际生效上限。每个任务按选中章节总页数计算，批量每本独立计数；超预算禁止下载且不截断章节。
- 新 worker 提供独立漫画页面能力。预算通过已有不可变请求贯通预览、下载、发布、入库和历史复核；已受理任务及其重试保留原预算与摘要。旧 worker 缺省能力时沿用其公开的通用文件数上限。
- 交付依据：`internal/app/collection_jmcomic.go`、`collection_preview.go`、`collection_worker.go`，`internal/collectionworker/tools.go`，`web/src/components/CollectionSourceDialog.vue`、`CollectionJMComicDialog.vue`、`CollectionCenter.vue`。

## 可复用决策

- 页面预算复用私有 `MaxFiles` 及原有来源 JSON，避免新增数据库迁移或改写已受理请求。可选展示字段不得改变旧漫画身份序列化。
- 来源设置与执行能力共同确定实际预算，前端展示实际值。漫画专用能力不扩大其他来源的通用预算；字节、磁盘和超时限制继续生效。
- 来源修改影响后续预览，任务接受后所有阶段读取冻结计划，避免后置发布与历史检查重新套用全局文件数限制。
- 长期规则已回写 `.trellis/spec/backend/jmcomic-contract.md`、`.trellis/spec/backend/collection-contract.md` 和 `.trellis/spec/frontend/app-contract.md`；使用/API 说明见 `docs/jmcomic.md`、`docs/api.md`。

## 踩坑与约束

- 原应用和 worker 的通用默认值均为 1000，且发布/入库再次校验。只改前端默认值不能支持 1500 页，必须核对完整链路。
- 数字输入的说明文字应通过 `aria-describedby` 关联，保持 label 简短、可精确定位。
- 多来源浏览器场景必须明确初始来源，不能依赖列表顺序推断“切换”发生。
- Windows npm 命令通过项目环境包装器运行 PowerShell；所有可控缓存、临时目录与自有服务保持在仓库 `.runtime/`。

## 验证证据

- 页数专项 34 项、既有 API 102 项、进阶 API 148 项、旧响应兼容 4 项、来源/阅读器浏览器 44 项、搜索多选浏览器 71 项均通过。
- 实际 1500 张 JPEG 经两服务完成发布、入库、末页读取，修改来源并重启后仍可读取。另有固定版本 Python bridge 离线真实下载器/解码验证通过。
- Go vet/test、双服务构建、Vue 类型检查/生产构建及差异空白检查通过。独立复核无未解决发现，临时测试源码已清除。
- 精确命令、报告位置和验证边界见 `verification.md`；独立复核见 `review.md`；原链路依据见 `research/jmcomic-page-budget.md`。

## 未完成事项与下一步

- 本次需求的本地实现及验收已完成；未提交、推送或部署。
- 实际站点和目标 NAS 下载表现未验收；部署时应同步更新主应用、前端和 worker，再按实际环境验收。
- 任务保留在当前目录待用户收尾归档；无本次范围内的待修复事项。另一个 `.trellis/tasks/archive/2026-12/12-10-local-media-upload/` 任务保持原状。
