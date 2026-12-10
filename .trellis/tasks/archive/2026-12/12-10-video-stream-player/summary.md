# 视频流式播放器交付回顾

2026-12-10。任务本地实现和验收完成，保留在`review`阶段供用户检查/提交，未归档、未提交或部署。此前Huangguo任务状态和记录保持原状。证据以本任务[验收记录](verification.md)为准，不以任务状态代替。

## 实际交付

- `web/src/components/VideoPlayer.vue`独立视频传输与交互：MP4原生Range，按需FLV/TS/M2TS解封装，倍速、前后10秒、可用时画中画/全屏、缓冲/错误/重连和播放指标。`ReaderDialog.vue`继续拥有唯一进度队列。
- `internal/app/jobs.go`支持FLV扫描和稳定MIME；`internal/app/cache.go`以共享格式白名单完成FLV元数据与封面探测。没有新增路由、DTO、数据库版本或任意URL代理。
- `web/build/mpegts-lifecycle.ts`修复固定上游1.8.2延迟seek销毁竞态，开发和生产共享校验转换，依赖版本或字节改变会拒绝构建。
- 保留可重复运行的真实应用验收工具`scripts/verify_video_player.py`，同步README/API/前后端spec及独立检查报告。未生成需清除的临时单元测试类。

## 可复用决策与踩坑

1. 以索引格式选择播放器，普通MP4保留浏览器Range；MSE只做必要封装转换。参考组件的模糊URL识别、TS误用MP4插件和无清理interval不适用。来源：[研究](research/player-design.md)、`VideoPlayer.vue`。
2. 进度能力必须来自实际媒体特性：FLV确认关键帧索引才启用；TS/无索引FLV顺播，不覆盖旧进度。重试前先关闭父级保存门禁并保留最近位置。来源：`ReaderDialog.vue`、[视频契约](../../../../spec/frontend/video-playback-contract.md)。
3. 扫描新增封装需联动扫描扩展名、MIME、ffprobe白名单、封面ffmpeg白名单。“能入库”不代表后续任务成功。来源：`internal/app/jobs.go`、`cache.go`及[后端契约](../../../../spec/backend/runtime-contract.md)。
4. DOM身份、请求代次、账号代次与失败门禁都要覆盖异步回调；画中画/全屏进入可能晚于关闭，须退出迟到展示。来源：[独立检查](research/check-report.md)。
5. 包的公开destroy不保证内部定时器正确释放。本轮真实FLV恢复后关闭暴露上游50ms poll读空节点；按固定版本/摘要/唯一片段做受限构建修复，不能吞全局异常或写运行时私有字段。来源：`video-player-browser-final4-20261210/browser-errors.json`（位于`.runtime/verify/`）、`web/build/mpegts-lifecycle.ts`。

以上长期规则已回写前端视频契约及后端runtime契约，前端index/app契约链接新规范，无需通过任务历史重建。

## 验证证据和边界

- 本地Edge真实应用专项40项通过、0页面异常，真实MP4/索引FLV/无索引FLV/TS、Range、进度、按需库、8种响应式组合以及明确标注的故障/异步注入。证据：`.runtime/verify/video-player-browser-final5-20261210/`。
- 核心集成52项通过，含五类媒体、鉴权、扫描、状态和大偏移Range。证据：`.runtime/verify/video-player-core-final2-20261210/`。
- 严格前端构建225模块、Go vet/test/build及格式检查通过；Go各包没有单元测试文件，不当作业务覆盖。固定补丁的开发预构建和失配校验通过。具体身份、命令与失败轮次见[验收记录](verification.md)和[检查报告](research/check-report.md)。
- 尚未执行目标NAS/Safari/真实移动设备/长片性能/所有编码组合或自然弱网，PiP/全屏竞态采用受控API；无远端发布声明。M2TS支持路径来自同一上游解封装器和静态核对，未制作专用样本。

## 未完成与下一步

本次授权范围无遗留已确认产品缺陷，待用户review与Git提交后按需要归档。上线和目标设备验收另行执行；若需本地HLS或远程直播，先设计受控清单/分片交付与鉴权，再扩展播放器。依赖升级必须重审当前兼容补丁。
