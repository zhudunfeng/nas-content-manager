# 融合 UAV 站点验证并保障 Huangguo

## 目标

基于 UAV 3.8.8 的站点验证流程定位和修复各来源的采集问题。优先验证 Huangguo 的可用性，以搜索、预览和下载为发布门槛。

## 要求

- 对比生产各站的搜索、预览解析、媒体获取以及可用的来源会话，记录脱敏证据。
- 沿用用户在正常浏览器完成的站点验证及精确域名会话，避免跨站复用和生产配置泄露。
- 使用项目运行环境执行验证，通过 `ssh instabox` 进行发布。本机不使用 Docker。
- 修复已保存会话覆盖同站引导 Cookie 的问题。普通站点预览保留可识别的浏览器验证与网络错误，黄果匿名播放拒绝继续按播放阶段诊断。
- 下载窗口在其他站点使用自动会话作为初始选择，黄果的初始访问方式保持匿名。显式模式仍可选择，现有接口默认匿名语义保留。会话说明覆盖手动浏览器验证、域名、浏览器标识及执行端出口。
- 修复 Huangguo 有限 HLS 在 `uavFragmentConcurrent=6` 时下载至 31/62 后连续数分钟无进展的问题。根因需要由受控复现定位，不以降低生产并发或把该现象归为站点访问失败代替修复。
- 修复需覆盖 yt-dlp 分片下载、作用域媒体中继、取消与响应流关闭之间的完整调用链；HLS单资源的总响应时限沿用冻结的 `uavSocketSeconds`，普通HTTP重试上限不得放大到配置值之上，避免缓慢滴流绕过空闲超时后长期占住有序片段队列。

## 验收

- [ ] Huangguo 改造前、候选和发布后的可用性都有证据。
- [ ] 其余可搜索站点各有分阶段结果，按实际入口核验仅链接来源。
- [x] 对可复现的集成缺陷完成修复和回归，区分受控回归与真实站点验收。
- [x] 使用锁定 yt-dlp 和生产 Go 中继的本地有限 HLS fixture，以 6 路分片并发覆盖 62 片；第 32 片每 0.5 秒滴流少量数据时，请求须在冻结的单资源时限内失败并清理后续任务，正常续传和完整解码仍通过。
- [x] 对分片响应中断、读端取消和并发请求清理做回归，确认没有泄漏的请求/协程或无法结束的工具进程；保留并发为 6 的真实 Huangguo 候选验收证据。

## 2026-12-31 验收状态

- 受控回归已完成。固定 yt-dlp、生产 Go 中继和真实 FFmpeg 的 6 路并发回归覆盖 62 片完整下载、续传、取消、永久失败、忽略 Range、31/62 滴流停滞以及边界检查，结果见 `.runtime/verify/uav-fragments-20261231T035952851336Z-4953cc`。
- 候选镜像通过 `ssh instabox` 在目标 ARM64 实例原生构建并发布为 `nas-collection-worker:uav-fragment-fix-20261231T041741Z`。发布后 UAV 3.8.8 检查通过，NAS 主容器保持 healthy，回退标签已保留，记录见 `.runtime/deploy/uav-fragment-fix-20261231T041741Z`。
- 真实 Huangguo 搜索和预览在发布后隔离 worker 中成功，搜索返回100条且 `hasNext=true`，预览返回元数据，记录见 `.runtime/deploy/live-huangguo-search-preview.log`。
- 真实 Huangguo 隔离下载进入62片清单并写入首片1 KiB，但随后 `ssh instabox` 连接被远端关闭，未取得完整下载或失败分类，记录见 `.runtime/deploy/live-huangguo-download.log`。该结果保留为未完成的目标站点下载验收，不以受控 fixture 结果替代。

## 参考

- [上次升级验收](../archive/2026-12/12-30-uav-site-acquisition-repair/verification-3.8.8.md)
- [站点访问契约](../../spec/backend/uav-access-contract.md)
- [上游会话与本地请求构造研究](research/upstream-contract.md)
