# 视频剧集独立审查

审查日期：2026-12-10。已读取当前 PRD、`check.jsonl`、Trellis 检查/收尾规范及实际涉及的前后端、下载、播放器、schema/快照和离线维护契约。修改已直接修复，Go/web 源码已交还父任务冻结。

## Findings (fixed)

- File: `web/src/components/ReaderDialog.vue`
  - Issue: 最终主浏览器回归捕获到真实竞态：自然 ended 时关闭连播，若在保存进度的 await 期间重新勾选开关，旧事件会读取新值并追溯触发下一集，与紧接着的手动下一集竞争。
  - Fix: 在 ended 入口固定当时的开启意图；保存后同时核对该意图与当前开关，后续读取上下文后继续核对当前开关，保留等待期间关闭即可取消。已同步 `.trellis/spec/frontend/video-playback-contract.md`。
  - Evidence: `evidence/review-ended-result.json`、`evidence/review-ended-assertions.json`，最终冻结 Go 与新生产前端7项真实浏览器边界通过：off→on不追溯连播且手动下一集正常；on→off取消；on→on真实自然续集并解码推进。只控制已实际写入服务端的进度响应交付时间，不注入 ended、不改播放位置；负向判断明确等待 pause/ended 两次最终进度响应均交付且微任务完成后，验证未产生新的 episode 查询与媒体切换。主轮原失败证据保留于 `.runtime/verify/video-series-browser-20261210T070822043059Z-c732d7`，没有通过加等待绕开。

- File: `web/src/components/VideoPlayer.vue`、`web/src/components/ReaderDialog.vue`
  - Issue: 适配 FLV 初始 `restorable=false` 只表示尚未得到 `MEDIA_INFO`，旧逻辑却可能在关键帧索引确认、已有进度恢复前消费自动播放意图。顺播 TS 总时长未知时也可能被有限时长检查挡住自动启动。
  - Fix: 使用 `restorable(enabled, confirmed)` 区分能力未知与确认顺播；索引 FLV 等实际恢复且结束 seeking 后才启动，确认的无索引 FLV/TS 允许从头顺播并继续禁止恢复/覆盖旧进度。重连清除能力确认。已同步 `.trellis/spec/frontend/video-playback-contract.md`。
  - Evidence: `evidence/review-adapter-result.json`、`evidence/review-adapter-assertions.json`，真实浏览器与真实 H264/AAC 的索引 FLV、无索引 FLV、TS 共5项通过。观察真实 `play()` 首次调用的位置与 seeking 状态，未注入 ended 或改变恢复位置；只静音以隔离自动播放策略。索引 FLV 首次从已保存3秒开始；顺播从0开始且关闭后仍保留原3秒进度。

- File: `internal/app/video_series_store.go`、`internal/app/video_series_api.go`
  - Issue: 分集上下文与导航已使用原发布门禁，但剧集摘要、封面、季统计与详情分页仍能显示冻结的旧索引；若在分页后过滤会产生短页、虚假 total 和不一致封面。
  - Fix: 所有上述列表投影在 `LIMIT/OFFSET` 前共用持久发布事实 SQL。当前/历史受管根下必须精确匹配当前已选下载清单、ready 收集文件或 published 上传清单，并匹配索引 size/mtime；历史上传目标、同根多任务和未知文件一并处理。保留原物理门禁负责真实文件、符号链接、挂载别名与版本检查，避免单连接游标/事务内嵌套查库。已同步 `.trellis/spec/backend/video-series-contract.md` 与 `backend-implementation.md`。
  - Evidence: `evidence/review-publication-result.json`、`evidence/review-publication-assertions.json`，真实隔离 HTTP 服务与明确注入的独立账本共12项通过，覆盖3种来源冻结/未知、未选、旧manifest、size/mtime差异、同根多个任务、历史上传根、分页完整性、总数/季/封面、纯冻结剧集404、运行中ready撤销及事务内改名无死锁。这是发布查询定向验证，实际下载与入库由父任务专项验收提供。

## Findings (not fixed)

无需要产品决策或无法直接修复的审查发现。以下为验证和既有运行边界：

- SQL 列表使用实时账本与索引快照，不在每次请求遍历文件系统。外部改动的媒体可以在扫描/协调器核对前保留索引资料；实际上下文、导航、封面和源字节仍需通过原物理门禁。未声称新增实时文件监控。
- 定向证据为本地 Windows，未部署 NAS、未测公网 BT peers/吞吐。首轮 FLV 夹具未返回剧集列表造成后续按钮定位超时；首轮发布夹具未编码中文 URL 造成客户端 ASCII 错误。修正夹具后重跑通过，失败记录分别保留于 `.runtime/verify/series-flv-review-20261210T070010809330Z-29f577` 和 `.runtime/verify/series-publication-review-20261210T070702321390Z-324511`。
- 父任务负责同一最终产物的全流程 API/浏览器和原功能回归，以 `acceptance.md` 与最终 `evidence/` 为准；本报告不将早期产物结果冒充最终回归。

## Verification

- Lint: pass。明确 bundled `gofmt.exe` 格式化；`go vet ./...` 通过；`git diff --check` 通过（仅仓库 CRLF 提示）。前端未配置独立 ESLint 命令。
- TypeCheck: pass。`npm --prefix web run typecheck`（`vue-tsc --noEmit`）通过，生产 `build` 也已包含严格类型检查并通过。
- Tests: pass。上述12项发布 HTTP 定向、5项真实适配媒体浏览器定向及7项自然 ended 边界通过。`go test ./...` 通过编译，但当前没有保留的 Go 单测文件，不将其作为行为覆盖。实现代理已运行并清理的单测矩阵见 `backend-implementation.md`。
- Build: pass。`go build -o .runtime/bin/nas-series-reviewed.exe ./cmd/nas`；前端 `npm --prefix web run build` 通过。全部构建、测试与临时工具均经 `python -B scripts/project_env.py -- ...`，缓存位于 `.runtime/`。
- Final Go: `.runtime/bin/nas-series-reviewed.exe`，SHA256 `3db07f2d579734b2b2f4395c7b79e2be83646b68080c49150c211a83f522e4f9`，父任务冻结副本 `.runtime/series-final/nas.exe` 身份一致。12项发布验证使用此产物。
- Final frontend: `index-BnAg9drE.js`、`ReaderDialog-B8rZRkXL.js`，整体摘要 SHA256 `90530adddc3ef6855563fb773e97e7b869bf494c5caa08dbf7aa7e6babbc5d5d`，完整逐文件身份见 `review-ended-result.json`。7项 ended 边界使用最终 Go/前端。5项 FLV/TS 定向使用此前前端 `index-BqTa8cQ6.js` / `ReaderDialog-Be_iNFit.js`（整体 SHA256 `b5fbb8b7f8347881fa049a0446d3ecdf3e2c7a31be1011987dc22142bdae6021`）及发布 SQL 修复前的 Go（`.runtime/bin/nas-series-final.exe`，SHA256 `79ef54030c10ba8205b206499b789494253b7b57826e9b7360318f5222a28f89`）；父任务最终播放器回归使用新的最终前端与冻结 Go。
- Temporary cleanup: `.runtime/check_series_flv.py`、`.runtime/check_series_publication.py`、`.runtime/check_series_end_race.py` 已删除；本轮隔离服务、受控引擎、数据库与真实媒体均已清理，精简日志留在上述 `.runtime/verify/`。父任务已将自然 ended 的3种开关边界及7项断言提炼到可复用 `scripts/verify_video_series_browser.py`，不依赖已删除的临时脚本。未提交、未部署、未归档。

## Sources

`prd.md`、`research/backend-series.md`、`research/frontend-series.md`、`backend-implementation.md`、`.trellis/spec/backend/video-series-contract.md`、`.trellis/spec/frontend/video-playback-contract.md`；实现入口见上述 Findings 文件。
