# UAV 下载任务进度验收

日期：2026-12-09。任务保持 review；未提交、归档、部署或连接目标 NAS。

## 最终结果与证据

| 验证 | 结果 | 仓库内证据 |
| --- | --- | --- |
| 实际 app/worker/SQLite/FFmpeg 进度专项 | 40项接口、15项浏览器断言通过，cleanupFailed=false | `.runtime/verify/uav-progress-20261209T080223705797Z-71a447/result.json` |
| 固定官方 yt-dlp 2026.10.26 实际本地HTTP传输 | 已知总量6行、未知总量6行、HLS13行；均为合法stdout TSV并正常结束 | 上述结果的 `officialYtdlp` 与同目录 `official-*` |
| 原 UAV 完整入库回归 | 132项通过 | `.runtime/verify/uav-20261209T074508565796Z-d3ce16/result.json` |
| UAV 搜索多选浏览器及实际入库 | 86项页面、12项实际入库协议检查通过 | `.runtime/verify/uav-search-batch-20261209T075226806433Z-162b31/result.json` |
| 独立真实 Vue setup 状态 | 44项通过，当前组件源SHA一致 | `.runtime/uav-progress-review-state.json` |
| 独立正式API绑定入口 | 9个场景通过 | `.runtime/uav-progress-review-api.json` |
| 核心/通用收集基线 | 44项/27项通过 | `.runtime/verify/baseline-20261209T074128739897Z-323e85/run-manifest.json` |
| JMComic 高级章节/进度回归 | 148项通过 | `.runtime/verify/jmcomic-advanced-20261209T074129026153Z-7d4399/result.json` |
| 发布边界自检 | 131项通过，命令退出0 | `scripts/verify_release.py --self-test` |
| 最终身份/格式/AST/临时源/私密连接审计 | 通过 | `.runtime/verify/uav-progress-final-checks/result.json` |

进度专项分别验证两个并发任务独立的真实中间计数、首个有效计数持久化、累计超过64KiB的进度流、精确名称/Range播放/鉴权、已知字节/分片/未知总量、重开与刷新、worker断连降级、重启保留及恢复对账、取消不发布、候选切换清零和显式重试。浏览器使用375/768/1024/1440四宽度及明暗主题，页面异常为零；已回读手机已知总量、桌面未知总量、暗色及分片截图。

核心、通用收集和漫画回归使用本轮较早的 `.runtime/bin/uav-progress/` worker，早于最后的首个有效计数持久化修正；这些流程不消费UAV进度。最终进度、132项UAV及搜索多选均使用 `.runtime/bin/uav-progress-final/`。前后主服务摘要相同；不把较早worker证据改称最终worker证据。

## 产物身份

| 产物 | SHA-256 |
| --- | --- |
| `.runtime/bin/uav-progress-final/nas.exe` | `f5d2c2b93262b7c57cd2e1916e32c0224ee7e42001db5ff076b3ae18071bc01d` |
| `.runtime/bin/uav-progress-final/nas-collection-worker.exe` | `bbb5abdd276db8220edbcd7b88e3a9df2865ef52efdd7455e2c22239c6d5d5d8` |
| 固定官方下载器 | `f5389d3698ecde4ef06f4e6b1ce0294fe9ac1396228c8990b8d3416d6d177a7d` |
| 当前生产前端集合 | `ba2505823d9ab87d503be0ce48c8396532f9fc83a4706df6611b1d9dd04fb26d` |

最终进度结果同时记录验证脚本、前端每个资源的完整摘要。最终审计重新核对 app/worker/官方下载器/脚本与该证据一致，保存当前变更源码摘要。前端产物由同一轮源生产构建，之后未修改前端源。

## 工程检查与临时源清理

所有构建、测试、临时工具和浏览器启动均通过项目环境包装器，缓存及可控临时目录限定 `.runtime/`。Windows主服务和worker构建、Go全包vet、Vue严格类型检查与生产构建（212模块）、gofmt、Python AST和差异空白检查通过。

实施方4个临时Go测试方法包含18条TSV数值边界、13条app验证样本，以及任意分块、EOF、超长行恢复、普通输出上限、持久化/单调/固定分母/线路重置与取消冻结；首个有效计数修正后重新运行通过。独立审查的9个Go绑定场景覆盖ID/种类/摘要/预算/时间/离线/缺失/畸形及认证、两秒预算和无持久任务修改。临时Go/CJS源均已删除；清理后 `go test ./...` 退出0且均为 `[no test files]`，仅作为包编译证据。保留可复用 `scripts/verify_uav_progress.py`。

私密连接审计依据 `.trellis/spec/guides/private-connection-records-guide.md`：本地记录被忽略且未受跟踪，扫描受跟踪、未忽略新增及暂存内容无命中；仅保存路径和计数，不记录真实连接参数。

## 主要复验命令

以下命令均加前缀 `python -B scripts/project_env.py --`；FFmpeg使用本机已安装工具路径，不代表发行包附带工具。

```text
go build -o .runtime/bin/uav-progress-final/nas.exe ./cmd/nas
go build -o .runtime/bin/uav-progress-final/nas-collection-worker.exe ./cmd/nas-collection-worker
go vet ./...
go test ./...
npm.cmd --prefix web run typecheck
npm.cmd --prefix web run build
python -B scripts/verify_uav_progress.py --binary .runtime/bin/uav-progress-final/nas.exe --worker-binary .runtime/bin/uav-progress-final/nas-collection-worker.exe --ffmpeg D:/adunsoftware/ffmpeg/ffmpeg-master-latest-win64-gpl-shared/bin/ffmpeg.exe --ytdlp-official .runtime/tools/uav-windows/yt-dlp.exe
python -B scripts/verify_uav.py --binary .runtime/bin/uav-progress-final/nas.exe --worker-binary .runtime/bin/uav-progress-final/nas-collection-worker.exe --ffmpeg D:/adunsoftware/ffmpeg/ffmpeg-master-latest-win64-gpl-shared/bin/ffmpeg.exe
python -B scripts/verify_uav_search_batch.py --binary .runtime/bin/uav-progress-final/nas.exe --worker-binary .runtime/bin/uav-progress-final/nas-collection-worker.exe --ffmpeg D:/adunsoftware/ffmpeg/ffmpeg-master-latest-win64-gpl-shared/bin/ffmpeg.exe
python -B scripts/verify_release.py --self-test
python -B .trellis/scripts/task.py validate .trellis/tasks/archive/2026-12/12-09-uav-download-progress
```

## 失败记录与修正

- `.runtime/verify/uav-progress-20261209T074129774248Z-048d2e/result.json`：前三项检查后发现，短时间内到达的首个非零计数受一秒节流影响，若随后停滞，磁盘快照仍为零。产品已修正为首个有效字节或分片立即保存；后续计数仍节流。临时Go和完整专项重新通过。
- `.runtime/verify/uav-progress-20261209T074509213273Z-e4e217/result.json`：修正后首轮完整40+15通过；不与最终轮累计。
- `.runtime/verify/uav-progress-20261209T075226719015Z-5dedc6/result.json`：切换375px后立即读取布局尺寸，产生时序失败；失败截图布局正确。验证器按项目既有规则等待字体及两帧布局后，最终四宽度双主题全部通过，无产品源改动。
- `.runtime/verify/uav-progress-template-20261209T073418496036Z-2b6fa8/`：早期单独冒烟误选缺少TS的旧媒体目录，未构成通过证据；随后有效媒体目录和最终统一专项均通过。
- 一次误用 `scripts/release.py --self-test` 只触发参数解析失败；已改用实际入口 `scripts/verify_release.py --self-test`，131项通过。不把错误命令计作验收。

## 边界

Windows隔离实例使用真实应用、worker、SQLite、FFmpeg和Edge。慢速进度全链路使用明确标注的上游/下载器协议样例；另以固定官方yt-dlp在本地HTTP直链和HLS上实际验证模板，不把两类证据混为公网站点下载。

本次未运行真实站点搜索/下载、UAV Python上游网络、Docker、Linux运行、真实NAS挂载或目标设备性能验收。进度是当前线路传输观测；未知总量不估算，100%不替代校验/发布/入库。重启仍受既有对账门禁约束，不自动重下。所有本轮隔离浏览器与服务已回收。

来源：[PRD](prd.md)、[研究](research/progress.md)、[后端实现](research/backend-implementation.md)、[前端实现](research/frontend-implementation.md)、[独立审查](research/check-report.md)。
