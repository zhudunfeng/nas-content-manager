# 本地验收：剧集搜索与手机漫画工具栏

## 环境与产物

- 本机 Windows 回环隔离应用、真实 SQLite、Edge 浏览器和本地构造媒体；手机端使用视口与触控模拟，不代表实体设备或目标 NAS 验收。
- 验收主服务：`.runtime/verify/ui-optimization-final/nas.exe`；SHA256 `c355e50b0fe047803f0d3a1a9993756e0a437a480055a5eebede17a9270961c0`。
- 四组浏览器使用同一份实际复制的生产前端，集合 SHA256 `627b538dbc644ff5be71ca4dc1224f874c07afd2261a18c52888c4b66e1fdc6e`，均无未处理浏览器错误。

## 已执行检查

| 检查 | 结果与来源 |
| --- | --- |
| 正式 Go 构建、Vue 严格类型检查及 Vite 生产构建 | 通过；隔离输出 `.runtime/verify/ui-optimization-final/`。 |
| `scripts/verify_video_series.py` | 42 项通过。包括跨季、条件在分页前生效、同集文件版本、中文和英文季集号、标题/文件名、授权与回收/缺失门禁。证据 `.runtime/verify/video-series-20261222T024308384072Z-54ff01/result.json`、`assertions.json`。 |
| `scripts/verify_video_series_browser.py` | 45 项通过。详情页搜索第 101 集、空结果、方向键聚焦、键盘分页与受控 503 重试后焦点保持、Escape 恢复原分页、回车实际打开；播放器按文件名跨季选择同集的指定版本，实际解码并核对旧集进度。证据 `.runtime/verify/video-series-browser-20261222T024339401238Z-0ea3cb/browser-result.json`、`browser-assertions.json`。 |
| `scripts/verify_comic_reader.py` | 83 项通过。375×812 展开/收起前后正文高度差 190px，键盘操作保留当前页和底部翻组，经实际 API 确认保存页码；768px 常显；真实缺页和恢复覆盖 844×390 横屏错误态。证据 `.runtime/verify/comic-reader-20261222T024339243167Z-396802/result.json`、`reader-375-tools-collapsed.png`。 |
| `scripts/verify_comic_series_browser.py` | 53 项通过。实际漫集目录、手机模拟触控、隐藏整组控件及目录后页码保持、既有切章保存与真实图片；375/768/1024/1440px 双主题。证据 `.runtime/verify/comic-series-browser-20261222T024339888212Z-ac1dc7/comic-browser-result.json`。 |
| `scripts/verify_video_player.py` | 40 项通过。原 MP4/FLV/TS 实际解码、Range、播放进度恢复与错误重试。证据 `.runtime/verify/video-player-20261222T024425175177Z-2b99f5/result.json`。 |
| `scripts/verify_baseline.py --cases core` | 56 项通过。同一 Go 主服务、显式本机 FFmpeg/ffprobe；核心接口与五媒体回归不作为本次浏览器资产的证据。证据 `.runtime/verify/baseline-20261222T024338881263Z-5470bf/run-manifest.json`。 |
| `go vet ./...`、`go test ./...` | 通过；各包无单元测试文件，行为由上列集成验收覆盖。 |
| Trellis 上下文、改动 Go 文件格式、五份验证脚本 AST | 通过；未新增独立单元测试文件，保留既有可复用验证脚本。 |

## 排查与边界

- 首轮 844×390 缺页错误使展开工具时正文只有 63px；将开关移入原有标题行后再次通过原用例。
- 一次并行回归中真实图片解码重排撑高组尾，旧脚本的一次性滚动停在第 603 页。现按需重发有界的真实滚轮操作，仍断言实际第 605 页；未更改产品滚动逻辑、未伪造滚动状态。
- qB 下载流程使用受控协议夹具；实体手机、真实公网 BT、远端部署与长片并发不在本次验证范围。
