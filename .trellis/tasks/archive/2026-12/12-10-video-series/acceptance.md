# 视频剧集本地验收

验收日期：2026-12-10。按用户确认的“完整基础流程”实现，任务进入 review。本地基础流程已验收；自动追更不在本次范围，目标 NAS 和真实公网 BT 尚未验收。

## 交付与入口

- 下载中心磁力、种子及搜种添加支持可选剧名、默认季号；冻结意图、文件选择、发布核验、实际扫描和重复请求沿用原下载链路。
- “视频 → 剧集”按库、剧名、季浏览，分集分页；详情可人工纠错、取消归属，剧集可改名。人工结果跨重扫保留。
- 原播放器支持选集、上一集、下一集和可关闭的自动下一集；跨页跨季、跳过同坐标文件版本、保存旧集进度、释放旧媒体、恢复新集后真实播放。
- 同库归组、跨库隔离，成员仅能观看授权库，管理员维护公共元数据。冻结发布、未选文件、回收和缺失内容不参与对应的可播放剧集查询。
- schema11→12 原子增量迁移，新增三张 STRICT 表；当前快照33张核心表，离线账号维护显式支持5–12且保留剧集业务行，未来13拒绝。

使用方式见 [docs/video-series.md](../../../../../docs/video-series.md)，接口见 [docs/api.md](../../../../../docs/api.md)。实现及决策见 [summary.md](summary.md)、[check.md](check.md)。

## 最终产物

本轮接口、浏览器、原播放器和原功能回归使用相同 Go 产物：`.runtime/series-final/nas.exe`，23,315,456字节，SHA256 `3db07f2d579734b2b2f4395c7b79e2be83646b68080c49150c211a83f522e4f9`。

最终生产前端为 `index-BnAg9drE.js`、`ReaderDialog-B8rZRkXL.js`，完整集合 SHA256 `90530adddc3ef6855563fb773e97e7b869bf494c5caa08dbf7aa7e6babbc5d5d`。剧集浏览器和原播放器证据均绑定实际隔离副本的逐文件摘要；最终汇总为 [evidence/acceptance-result.json](evidence/acceptance-result.json)。

## 实际验证

| 验证 | 结果 | 证据 |
| --- | --- | --- |
| 剧集 HTTP/SQLite | 32项通过 | [结果](evidence/series-api-result.json)、[断言](evidence/series-api-assertions.json) |
| 剧集真实浏览器 | 41项通过、无未处理JS异常 | [结果](evidence/series-browser-result.json)、[断言](evidence/series-browser-assertions.json) |
| 原视频播放器 | 40项通过、无未处理JS异常 | [结果](evidence/original-player-result.json)、[断言](evidence/original-player-assertions.json) |
| 原功能回归 | 10组733项通过 | [汇总](evidence/regression-summary.json)、[核心/下载/搜索清单](evidence/regression-baseline-manifest.json) |
| 发布事实定向 | 12项通过；真实服务、隔离账本注入 | [结果](evidence/review-publication-result.json)、[断言](evidence/review-publication-assertions.json) |
| ended开关竞态定向 | 7项通过；真实自然结束、受控进度响应延迟 | [结果](evidence/review-ended-result.json)、[断言](evidence/review-ended-assertions.json) |

原功能分组为核心56、下载42、搜索43、备份38、备份存储18、离线账号86、家庭授权329、回收站15、合集34、上传72；均为实际子验证结果，未计入未选择的基线项目。原回归重点覆盖 schema12 兼容与未受损行为，不声称其全部入口都新增了剧集专项断言。

接口专项覆盖明确与歧义命名、101集完整分页、版本和跨季导航、手工修正/排除/改名、跨库隔离、回收/恢复/缺失/ACL；受控 qB 磁力两选三、真实发布和扫描、原文件精确 Range、实际重启、multipart和搜种重试、快照、离线维护，以及真正 schema11 升级、冲突回滚和未来头拒绝。

浏览器专项使用已安装 Edge、真实短 H264/AAC；通过正式种子表单添加并选择文件，验证自然 ended 后下一集解码和时间推进、旧源释放、单集进度、上下集/选集/开关/末集、跨季与同集版本、101集24条分页、人工操作重扫持久、真实成员观看和管理员入口限制。检查375/768/1024/1440宽度和双主题、空态与明确受控503及恢复。新增永久回归延迟已在服务端写入的最终进度响应，验证 off→on 不追溯授权、on→off 取消、on→on 正常续播；负向断言等 pause/ended 两次最终保存返回后执行，不伪造 ended 事件。

原播放器40项再次覆盖 MP4、索引FLV、无索引FLV和TS真实解码/进度规则、Range、账号绑定、释放、响应式、重连及明确标注的受控异常。独立审查早期另有5项适配媒体定向结果，绑定较早 Go/前端，保留于 `review-adapter-*.json` 及 `check.md`，不累计冒充最终产物复测。

## 构建与静态质量

所有本地命令通过 `python -B scripts/project_env.py -- ...`，缓存和临时文件位于仓库 `.runtime/`。

```text
go vet ./...
go test ./...
go build -o .runtime/bin/nas-series-reviewed.exe ./cmd/nas
node D:/adunsoftware/nodejs/node_modules/npm/bin/npm-cli.js --prefix web run typecheck
node D:/adunsoftware/nodejs/node_modules/npm/bin/npm-cli.js --prefix web run build
```

以上通过；Go使用项目包装器解析的工具链，格式化使用 `.tools/go/bin/gofmt.exe`。清理临时单测后 `go test` 仅证明编译，行为证据来自上述真实验证。实现阶段临时单测矩阵与清理见 `backend-implementation.md`。58份 verify 脚本 AST、Trellis上下文、diff空白及私有连接检查见 [delivery-static-result.json](evidence/delivery-static-result.json)；本次未新增第三方依赖或环境参数。

可复用专项命令：

```text
python -B scripts/project_env.py -- python -B scripts/verify_video_series.py --binary .runtime/series-final/nas.exe --evidence-dir .trellis/tasks/archive/2026-12/12-10-video-series/evidence
python -B scripts/project_env.py -- python -B scripts/verify_video_series_browser.py --binary .runtime/series-final/nas.exe --evidence-dir .trellis/tasks/archive/2026-12/12-10-video-series/evidence
python -B scripts/project_env.py -- python -B scripts/verify_video_player.py --binary .runtime/series-final/nas.exe
```

## 修复与失败记录

独立审查修复能力未确认便启动索引FLV、发布冻结成员仍参与剧集分页、保存进度期间重开连播追溯触发旧ended三个问题，长期规则已回写对应 spec。曾失败的运行不计入最终通过项：最终冻结前后有浏览器夹具文案/导航状态错误，扩展回归时也纠正了已在详情中须先“返回剧集”的测试前置状态。产品竞态失败保留于 `.runtime/verify/video-series-browser-20261210T070822043059Z-c732d7`，扩展夹具失败保留于 `.runtime/verify/video-series-browser-20261210T071658063121Z-b960c9`；当前最终41项记录为 `series-browser-result.json` 指向的独立运行。

## 验收边界与后续

- 这是 Windows10/AMD64 回环应用、HTTP、SQLite、真实浏览器/媒体的本地验证。qB和Torznab为受控协议服务，不代表真实公网peer传输、真实索引站、Docker或NAS吞吐。
- 发布SQL定向为明确的隔离账本注入；媒体503、waiting/playing、迟到展示接口和进度响应延迟均单独标注，不当作自然故障发生证据。
- 列表使用实时账本与索引快照；外部文件变化在扫描/协调器核对前可能保留索引资料，实际上下文、导航、封面和原文件仍通过原物理门禁。本次不新增实时文件监控、转码或编码兼容承诺。
- NAS/Linux/SMB/NFS、反代/HTTPS、Firefox/Safari/实体移动设备、长片并发和公网BT须在目标环境另验。部署时连接仅使用 `ssh instabox`，私有记录位于 `.trellis/local/instabox-connection.md`。
- 本轮测试服务已退出；自有临时媒体、数据库及工具清理，保留精简JSON、日志和代表截图。没有遗留新增临时单元测试；未自动提交、部署或归档，任务保留 review。
