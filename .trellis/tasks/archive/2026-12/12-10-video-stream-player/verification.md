# 视频流式播放器验收

日期：2026-12-10。本机 Windows amd64、已安装 Microsoft Edge Chromium 无头模式，隔离回环 Go 服务、真实 SQLite、真实 FFmpeg H.264/AAC 样本。输入来自用户授权的本地视频优先范围。本任务未连接或部署目标 NAS。

## 最终结果

| 检查 | 结果 | 证据 |
| --- | --- | --- |
| 独立 Trellis 检查 | 通过，发现问题已修复 | `research/check-report.md` |
| Vue 严格类型检查及生产构建 | 通过，225 modules | 独立检查报告；`web/dist/assets/ReaderDialog-fgF5RUrL.js`、`mpegts-Ch31hpGy.js` |
| Go vet/test/build、gofmt | 通过；Go 各包无测试文件，不计作行为覆盖 | 独立检查报告；主线重复 vet/test/gofmt 通过 |
| 核心集成 | **52项通过** | `.runtime/verify/video-player-core-final2-20261210/run-manifest.json`、`evidence/core-assertions.json` |
| 播放器专项 | **40项通过，0页面未处理异常，进程回收通过** | `.runtime/verify/video-player-browser-final5-20261210/result.json`、`assertions.json`、`browser-errors.json` |
| 固定依赖补丁 | 正常源修复、摘要漂移拒绝、漏转换拒绝全部通过 | `.runtime/verify/video-player-patch-check/result.json` |
| 实际开发依赖预构建 | 通过，确实包含销毁门禁 | `.runtime/verify/video-player-dev-prebundle-check/deps/mpegts__js.js` |
| 差异及私有连接检查 | `git diff --check`通过；1305个受跟踪/未忽略文件与暂存区实际连接值匹配为0 | 本地检查输出，仅记录路径/数量；私有记录仍被忽略且未跟踪 |

最终专项主服务：`.runtime/bin/video-player/nas.exe`，22,303,744 bytes，SHA256 `52b07886bc9ad9ab4e96e2fc542086b14a60662c68c027c5736ee37761a0d149`，与最终核心回归一致。最终专项前端全部资产聚合 SHA256 `7ebcbc632edeff675655bf977cdac28973945e4c4534dc362c10f217acdccab3`，运行前后一致。完整逐文件身份在专项 `result.json` 中；最终核心回归先于上游 JS 补丁构建，证明同一后端接口行为，不替代最终专项对新前端资产的证明。

## 可复现命令

所有本地命令通过 `python -B scripts/project_env.py --` 使用仓库 `.runtime/` 缓存和临时目录。以下是命令负载，前面均加该包装器：

```text
node D:/adunsoftware/nodejs/node_modules/npm/bin/npm-cli.js --prefix web run build
go vet ./...
go test ./...
go build -o .runtime/bin/video-player/nas.exe ./cmd/nas
.tools/go/bin/gofmt.exe -l internal/app/cache.go internal/app/jobs.go
python -B scripts/verify_baseline.py --artifacts .runtime/bin/video-player --cases core --large-file --ffmpeg D:/adunsoftware/ffmpeg/ffmpeg-master-latest-win64-gpl-shared/bin/ffmpeg.exe --ffprobe D:/adunsoftware/ffmpeg/ffmpeg-master-latest-win64-gpl-shared/bin/ffprobe.exe --root .runtime/verify/video-player-core-final2-20261210
python -B scripts/verify_video_player.py --binary .runtime/bin/video-player/nas.exe --root .runtime/verify/video-player-browser-final5-20261210
```

重跑时必须选新的 `--root`；上述目录保留历史证据，脚本拒绝覆盖。复用的浏览器验收工具为 `scripts/verify_video_player.py`，不是任务结束需清除的临时单元测试类；本轮未生成此类测试文件。

## 实际覆盖与受控覆盖

- 真实服务扫描 MP4、大写索引 FLV、无索引 FLV、TS，全部探测/封面任务成功。每种文件用已鉴权 Range32–95返回精确64字节及 `private, no-store`，匿名 FLV401。
- 真实 MP4 解码推进、暂停、1.5倍速、7→17→7秒快捷跳转、3秒初次恢复、7秒重连及关窗保存。首次 MP4不请求解封装库，首次 FLV才按需加载。
- 真实索引 FLV 视频宽320、时间推进、12秒跳转及关窗重开恢复；MSE请求携带打开账号绑定头。真实无索引 FLV与TS均从头顺播，禁用快捷跳转、隐藏不适用的原生拖动条，保存的5秒/6秒保持不变；无索引FLV使用实际自定义播放/静音按钮。
- 375/768/1024/1440四种宽度、明暗主题共8种组合：视频可见、无横向溢出、自定义按钮和选择器至少44px。键盘Tab仍在阅读器模态。人工查看375暗色和1440亮色截图，确认画面、工具条和折叠信息布局。
- **受控故障**：本页媒体请求注入两次503，验证首次加载早关不清零、恢复读取后重连恢复旧7秒。运行中的媒体注入`waiting`和`playing`，验证状态及真实时间继续推进；这不是慢网吞吐或自然断流实验。
- **受控异步展示**：替换画中画/全屏进入Promise，使其在重连后才成功，验证旧展示退出；这不是物理系统画中画/全屏兼容验收。
- **受控上游回归**：真实FLV上把`buffered`暂设为空并派发原生`seeking`事件，立即关闭，等待200ms，确认上游延迟poll无未处理异常。补丁前已有真实FLV恢复/关闭自然触发的错误记录，最终同时覆盖自然流程和受控路径。
- **账号边界**：真实MSE请求账号绑定头、匿名访问拒绝；派发既有`session-changing`通知后同步暂停、清src。代次与过期回调另经静态独立审查。未执行双账号跨标签切换、迟到动态import或真实MSE401场景，不宣称完整账号生命周期重新验收。

## 失败历史与修复

保留所有失败证据，不将后续成功回写到旧结果：

1. `video-player-core-20261210`：首次核心编排缺少明确 FFmpeg路径，阻塞；随后显式提供路径的核心轮次通过。
2. `video-player-browser-20261210`：验收脚本错误期待setup200，实际契约201；修正脚本。
3. `video-player-browser-final-20261210`：FLV扫描后enrichment失败，根因为两个FFmpeg格式白名单缺少`flv`；生产代码改用共享`videoProbeFormats`。
4. `video-player-browser-final2-20261210`：25项通过后TS文案断言“顺序”与实际“顺播”不匹配；修正脚本，无产品行为问题。
5. `video-player-browser-final3-20261210`和`final4`：35项后页面异常门禁失败。`final4/browser-errors.json`定位上游`SeekingHandler._pollAndApplyUnbufferedSeek`销毁后读空节点。增加固定版本、完整摘要、唯一替换点校验的构建补丁，并覆盖开发预构建；不是屏蔽异常或延迟释放。
6. `video-player-browser-final5-20261210`：40项、0异常全部通过，为本任务最终浏览器证据。

## 限制与下一步

TS/M2TS与无索引FLV的MSE模式只承诺顺播。解封装保留原始编码，不提供转码；实际编码支持由浏览器决定。HLS本地清单/分片路由及远程直播源不在本任务范围。

目标NAS、Safari、真实移动设备、M2TS专用样本、HEVC等编码组合、真实长片吞吐/内存峰值、自然弱网、物理画中画/全屏均未验收。核心5GiB稀疏样本只证明大偏移HTTP语义。上述事项是环境/扩展验证边界，不应从本地小型H.264/AAC通过推断。

生产构建未发布、没有Git提交。用户review后可提交；固定`mpegts.js`升级须复审或删除兼容补丁，不能只改版本/hash绕过校验。下一步如需上线，按既有部署流程对目标环境验证。
