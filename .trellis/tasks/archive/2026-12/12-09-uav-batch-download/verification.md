# UAV 搜索多选验证记录

2026-12-09，Windows 本机。构建、工具与自有浏览器均继承 `scripts/project_env.py` 环境，缓存、样例和隔离数据保存在 `.runtime/`。真实主服务、worker、SQLite、FFmpeg、视频发布扫描和播放器运行；上游由固定离线协议工具替代。

## 最终检查

| 检查 | 实际结果 | 来源 |
| --- | --- | --- |
| Vue 严格类型与生产构建 | 退出0，212模块；build包含 `vue-tsc --noEmit` | 本轮构建输出、`research/implementation.md` |
| 主服务、worker构建 | 两个命令退出0；本任务没有Go业务改动 | 下述命令及产物身份 |
| 最终浏览器完整集成 | 86项通过，页面异常0，清理失败false，退出0 | `.runtime/verify/uav-search-batch-recheck/result.json` |
| 实际视频入库协议 | 12项通过，包含两条视频的精确标题、固定路径、Range和鉴权 | 同一result的 `protocolAssertions` |
| 独立代码及状态复核 | 47项真实Vue setup受控状态断言通过，独立typecheck和空白检查通过，无业务修复 | `research/check-report.md`、`.runtime/uav-search-batch-review-state.json` |
| 脚本AST及最终身份 | AST通过；当前应用、worker、前端集合和脚本逐项匹配result | 本轮身份核对输出 |
| Trellis与空白 | implement/check各7/5条通过，`git diff --check`退出0 | 本轮工具输出 |

项目没有独立lint命令，不声称执行ESLint。业务仅改两个Vue组件，未新增API、迁移或worker协议；没有重新运行Go全包测试。

```powershell
python -B scripts/project_env.py -- go build -o .runtime/bin/uav-batch/nas.exe ./cmd/nas
python -B scripts/project_env.py -- go build -o .runtime/bin/uav-batch/nas-collection-worker.exe ./cmd/nas-collection-worker
python -B scripts/project_env.py -- npm.cmd --prefix web run build
python -B scripts/project_env.py -- python -B scripts/verify_uav_search_batch.py --binary .runtime/bin/uav-batch/nas.exe --worker-binary .runtime/bin/uav-batch/nas-collection-worker.exe --ffmpeg D:/adunsoftware/ffmpeg/ffmpeg-master-latest-win64-gpl-shared/bin/ffmpeg.exe --root .runtime/verify/uav-search-batch-recheck
python -B scripts/project_env.py -- python -B .trellis/scripts/task.py validate .trellis/tasks/archive/2026-12/12-09-uav-batch-download
git diff --check
```

## 覆盖与证据分类

- 正式搜索接口：键盘空格勾选、跨页保留与去重、同条件刷新、摘要取消另一页条目、清空/本页全选、关键词/来源/站点/画质失效、迟到搜索隔离、关闭重开清理。黄果同剧两个单集保持不同身份。
- 受控12条长标题搜索响应：最多10条、整页超额禁止且不截断、取消释放名额；375/768/1024/1440宽度和明暗主题均无横向溢出，原生标签至少44px，焦点留在模态内，Escape恢复入口焦点。视口变化后等待两帧再测量。已人工回读最终375浅/深色、1440深色原图。截图为 `uav-batch-<width>-<theme>.png`。
- 受控列表指向正式服务预览：中间一条失败后仍继续后续视频；勾选和预览不创建任务。正式来源PATCH配合页面刷新覆盖单条/批次迟到成功与错误，旧响应不恢复状态，旧循环不继续预览第二条。
- SupJav两条正式预览均冻结相同 `accessMode=auto`、`mirror=NET_HOST_0034`、`route=ST`、`resolution=720`；确认前变更线路使旧批次失效，不创建任务。
- 正式跨页选择1001和1003，一次确认实际生成两个独立UUID任务，首项受理不关闭弹窗。第二条已被服务接受后只中断浏览器响应；将客户端时间推进至2100年模拟预览过期后，重试仍使用原UUID和完整body，总任务数保持2，每条实际下载仅1次。
- 两条真实worker下载、FFmpeg校验、发布和扫描后入库；每条标题严格等于接受预览后保存的任务标题，磁盘仍为 `media.mp4`。实际鉴权Range返回MP4，原播放器读取真实画面与时长。再次选择同视频只读定位原任务，不重下。截图 `uav-batch-accepted.png`、`uav-batch-player.png` 已回读。
- 原单条搜索、五站、黄果与SupJav独立预览、20个仅链接兼容站、兼容URL下载入库/播放、访问选项、具体错误、迟到响应、页码边界、预览过期和稳定单条重试回归通过，计入最终86项。受控HTTP错误/时间/路由只作为界面和请求身份专项证据。

## 最终产物身份

- 主服务 `.runtime/bin/uav-batch/nas.exe`：`4521ff0ce99aacf902c40a162012beeb3c100d72babac89c4be00c619e7a7b7a`。
- worker `.runtime/bin/uav-batch/nas-collection-worker.exe`：`fd7d4f280d84a79a73830a9b7765c4635c355ee06ec2328532962ba760a07696`。
- 前端完整集合：`1e19bc45baca8368dc8f83d4f1b0fb00a9f0a270c29925cf700e1170ee8abe78`。
- `CollectionCenter-ClqJghhi.js`：`7185f85457368bb61f11c2f3887b6c2d7d886efbf421e212b9307f65a823d736`。
- 集成脚本 `scripts/verify_uav_search_batch.py`：`3f223e8dd6ce9357ee149a8e44eefeabbc6eb22c1cc7da030e6fb9d66d3bd358`。

隔离服务通过 `NAS_WEB_DIR` 使用本次生产前端逐字节副本，未误用二进制内嵌网页；result保留前端逐文件摘要，证据根保留脚本副本。最终已核对当前应用、worker、`web/dist`及脚本身份一致。

## 中间失败与边界

- 首轮 `.runtime/verify/uav-search-batch/result.json` 在9条前置断言后失败，原因是验证器假定来源列表首项为最早创建来源，而实际默认选中较新来源。验证器改为按创建后的实际ID明确选择，无业务代码改动；失败记录保留，最终86项不与失败轮累计。
- 独立状态探针首轮复用已冻结组件，并假定 `leaveBatch()` 可以退出；实际按契约拒绝退出，导致下一场景未发出请求。改为各场景独立真实setup实例后47项通过，未修改业务代码；探针误用不作为产品缺陷或通过计数。
- 本任务不保留临时单元测试源/测试类；可重跑的Python集成验证入口保留。自有浏览器、主服务和worker均随最终验收关闭。
- `.trellis/local/instabox-connection.md` 保持忽略且未被跟踪；未访问远程主机。
- 未执行真实UAV Python桥接、真实yt-dlp、实时站点搜索/下载、Docker、Linux运行、目标NAS或容量验收；隔离协议样例不能代表这些环境。未自动提交、部署或归档。

## 来源

- [需求](prd.md)、[研究](research/uav-batch.md)、[实现](research/implementation.md)、[独立检查](research/check-report.md)。
- `scripts/verify_uav_search_batch.py`，复用 `verify_uav.py`、`verify_uav_browser.py` 及现有产物身份工具。
- `.trellis/spec/frontend/app-contract.md`、`.trellis/spec/backend/uav-contract.md`、`.trellis/spec/backend/uav-access-contract.md`、`docs/uav.md`、`docs/api.md`。

> `NET_` 网络端点与来源见[本地记录](../../../../local/markdown-network-endpoints.md)。
