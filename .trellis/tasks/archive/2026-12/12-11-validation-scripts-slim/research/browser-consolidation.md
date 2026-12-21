# 浏览器验证入口合并与证据

日期：2026-12-11。范围仅为浏览器脚本整理；主任务总结及长期规范由主代理维护。

## 实际修改

- `scripts/verify_jmcomic_browser.py` 接收原高级脚本的完整 `AdvancedCheck`，新增显式 `--case core|advanced`，默认仍为 core；共用连接校验、登录、浏览器生命周期和报告输出。报告包含所选 case 及真实断言数，高级场景仍保存失败截图。
- 删除 `scripts/verify_jmcomic_advanced_browser.py`。高级入口改为 `verify_jmcomic_browser.py --case advanced`。
- `scripts/verify_jmcomic_search_batch.py` 删除对旧高级浏览器模块的依赖及末尾三组既有单本回归调用。
- `scripts/verify_uav_search_batch.py` 删除末尾三组既有基础浏览器回归调用，保留因继承而需要的 `BrowserCheck` 导入。两个多选报告均只统计本轮专项的 `check.assertions`。

## 已完成静态检查

- 三个保留脚本 `--help` 退出 0；合并入口未知 `--case invalid` 退出 2，未读取服务信息。
- 三个保留模块导入通过，删除的高级模块不再处于导入闭包。
- 与 Git HEAD 比较完整类 AST：原 `BrowserCheck`、迁入的 `AdvancedCheck`、两个 `SearchBatchCheck` 均一致，因此类内场景与断言未因合并删除。
- 本代理修改文件的 `git diff --check` 通过，仅有已有换行格式提示。未生成临时单元测试源码。
- 独立复核的相同静态结果见 `../check.md`；本记录不将静态迁移结论解释为全部场景实测通过。

## 已执行浏览器结果

证据根：`.runtime/verify/validation-browser-dispatch-20261211T090559445025Z-c8768d/`。协调进程已退出 1，`dispatch-summary.json` 的整体 passed 为 false；未设置超时杀停。按用户追加要求不再启动或重跑实测。

| 场景 | 结果 | 断言 | 结果文件 |
| --- | --- | --- | --- |
| JMComic advanced browser | passed，退出 0 | 50 | `advanced-service/browser-advanced-170620/result.json` |
| JMComic search batch | passed，退出 0 | 58 | `jmcomic-batch/result.json` |
| UAV search batch | failed，退出 1 | 浏览器已完成 48，协议已完成 12 | `uav-batch/result.json` |

UAV 的 `failure` 为 `TimeoutError`，阶段为“真实跨页批量入库”，`failureLocation` 为 `verify_uav_search_batch.py:397` 调用 `real_import()` 后落在 `:331` 的 `wait_for_function`。结果记录 `cleanupFailed=false`、`pageErrorCount=0`。其两个任务的实际下载、发布、扫描、入库及鉴权 Range 读取已完成，整场仍判失败，不能把 48 项局部成功写成整场通过。

静态核对发现等待条件查询 `.video-stage video`；当前 `web/src/components/VideoPlayer.vue:521` 使用 `.video-player` 容器并在 `:523` 渲染 video，`web/src` 无 `video-stage`。`scripts/verify_uav_browser.py:301` 也使用 `.video-player video`。既有失败截图 `uav-batch/failure.png` 显示彩条画面与 0:02 时长，支持等待定位器与当前 DOM 不一致的判断，不能据此断言解码失败。该等待条件未在本次合并中修改，完整 `SearchBatchCheck` 的 AST 与迁移前一致。

保留失败结果与原断言；未改业务实现、未修正等待条件或继续重跑。后续视频相关任务应先对齐定位器，再完整执行 UAV 多选回归，确认后续播放器和已有资源去重场景。JMComic browser core 本轮未另行实跑。

本轮为本地 Windows 实际应用、worker、Edge 与固定上游协议夹具/受控 UI 响应的证据，不包含真实站点、真实 Python 桥接/yt-dlp 或目标 NAS 验收。

## 来源

- `../prd.md`、`validation-inventory.md`、`validation-consumers.md`、`../check.md`。
- 上述四个修改文件及 Git HEAD 中的迁移前类。
- 证据根的 `dispatch-summary.json`、三个结果文件、`logs/uav-batch.log`、`uav-batch/failure.png`。
- `web/src/components/VideoPlayer.vue:521`、`scripts/verify_uav_browser.py:301`、`scripts/verify_uav_search_batch.py:331`。
