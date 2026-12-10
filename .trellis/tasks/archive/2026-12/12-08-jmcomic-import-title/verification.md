# JMComic 名称一致性验证

## 失败复现

- 修复前主服务和 worker：`.runtime/bin/jmcomic-title-before/`。
- 命令：`python -B scripts/project_env.py -- python -B scripts/verify_jmcomic.py --binary .runtime/bin/jmcomic-title-before/nas.exe --worker-binary .runtime/bin/jmcomic-title-before/nas-collection-worker.exe --root .runtime/verify/jmcomic-title-before`。
- 结果：34 条前置断言通过，在首次实际入库后的 `item['title'] == task['title']` 断言失败，确认名称错误来自真实扫描链路，而非页面猜测。
- 证据：`.runtime/verify/jmcomic-title-before/result.json`、`application.log`、`data/library.db`。仅本地固定协议样例，无真实站点网络或生产数据。

## 修复后

2026-12-08，Windows 本机，以下命令全部通过项目环境包装器运行。上游使用固定 Go 协议样例，主服务、worker、SQLite、图片与扫描均为真实隔离实例。

| 验证 | 结果 | 证据 |
| --- | --- | --- |
| 实现阶段临时 Go 行为回归 | 24 个叶子场景通过；源文件已清理 | `research/implementation-tests.md` |
| 独立审查临时 Go 行为回归 | 6 个叶子场景通过；源文件已清理 | `research/check-report.md`、`.runtime/verify/jmcomic-title-review-unit.log` |
| JMComic 基础集成最终复验 | 97 项通过，含实际入库重试接口 | `.runtime/verify/jmcomic-title-final-recheck/result.json`、相邻 `.log` |
| JMComic 选章/进度集成 | 148 项通过 | `.runtime/verify/jmcomic-title-advanced/result.json`、相邻 `.log` |
| 核心五媒体、真实 FFmpeg、5GiB sparse Range | 52 项通过 | `.runtime/verify/jmcomic-title-baseline/evidence/core-assertions.json` |
| 原资源收集集成 | 27 项通过 | `.runtime/verify/jmcomic-title-baseline/run-manifest.json` |
| 发布边界自检 | 131 项通过 | 同上 |
| Go 全包 vet、主服务/worker 构建 | 通过 | 本轮命令退出码 0 |
| Go 全包 test | 通过；临时行为测试清理后仅为包编译证据 | 本轮命令退出码 0，全部 `[no test files]` |
| Vue 严格类型检查与生产构建 | `npm --prefix web run build` 通过 | 本轮 vue-tsc / Vite 命令退出码 0 |
| Python 脚本 AST、Trellis context validate、diff whitespace | 通过 | 本轮命令与任务 JSONL |

基础集成早期记录 `.runtime/verify/jmcomic-title-after/` 为 95 项通过；加入两条实际入库重试断言后，最终完整复验为上述 97 项，不重复累计。

## 补充验证中断与复验

- `.runtime/verify/jmcomic-title-final/result.json` 为失败，只有 2 条认证/来源前置断言通过。相邻 `.log` 记录在无认证直连 worker 请求处出现 Windows `[WinError 10054]` 连接重置，尚未执行标题行为；worker 日志只观察到正常启动，不据此推断产品根因。
- 未改业务代码，使用同批构建与请求重新启动完整隔离验证，`.runtime/verify/jmcomic-title-final-recheck/` 最终 97 项通过，启动命令退出码 0。中断记录保留，不计入通过证据。

## 名称回归覆盖

- 搜索、预览、任务主标题一致；实际入库各章 `Item.Title == task.title`。
- 单章与多章、明确选择非连续章节（1/3章）及仅下载一章时，保留获取主标题。
- 单章展示名含中文、空格、`/`、`:`、方括号等字符，磁盘仍为 `<task UUID>/00001`。
- 直接模拟历史 `00001` 标题后，真实媒体库扫描纠正名称；item ID、relativePath、size、addedAt、favorite、tags、progress 不变，下载计数不变。
- 通过实际 `retry_import` 接口覆盖已完成目录的入库重试早返回分支，直接纠正旧标题并保留原条目和用户状态。
- 已完成任务重启后由原周期发布复核自动纠正旧名称，不需要手动扫描、重新下载或保留预览。
- Go 专项另核验无效/超长/空白标题、其他来源、未发布、文件或索引版本变化、missing、回收记录、库删除或类型变化、过期任务 revision 不误更新。
- 独立补验覆盖缺章或另一章 mtime 不符时全体不提前改名、完整覆盖后的精确标题与幂等、已识别目录别名下选中/未选/未发布章节边界。
- 中文日志记录同步任务及条目数，不记录漫画标题；隔离应用日志已实际出现 `漫画入库名称已按获取标题同步`。

## 构建产物

- `.runtime/bin/jmcomic-title/nas.exe`：SHA256 `b6cfd45b203dc7adb045c07aad19fa64fc9e2c0bbb5677b81314400d56f0918d`。
- `.runtime/bin/jmcomic-title/nas-collection-worker.exe`：SHA256 `513e1c6074f02d05decfa20c41844ae7d28c8c16bef76cf919d101ab63769458`。

## 验证边界

- 未执行真实 JMComic Python 上游桥接、实时站点搜索/下载、Docker 或真实 NAS 部署。
- 5GiB 稀疏文件仅验证 HTTP 偏移；没有真实大文件性能声明。
- 所有隔离验证进程随脚本退出回收；未操作既有用户实例。
- 独立质量审查已完成，未发现需额外修复的问题，见 `research/check-report.md`；未改业务代码。目录别名使用已识别映射快照验证，未执行真实 Linux bind mount 验收。
