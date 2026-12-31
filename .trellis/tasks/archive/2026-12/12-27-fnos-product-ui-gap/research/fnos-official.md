# 飞牛 fnOS 官方资料对标

- 查询目标为核对飞牛影视、相册、远程访问、文件管理、下载生态和备份的用户路径，并映射栖库的产品差距。
- 范围为公开官方产品页和操作文档，以及栖库当前仓库源码和文档。
- 核对日期为 2026-12-27。

## 发现

| 场景 | 飞牛已公开的能力和交互 | 对栖库的启示 |
| --- | --- | --- |
| 影片入库与发现 | 飞牛影视建库向导引导选择媒体类型与授权目录，可配置优先读取本地 NFO／图片、元数据语言和自动字幕。建成即扫描，识别文件、获取元数据和字幕，产品页展示由海报、简介、演员组成的海报墙。来源见[建库操作](../../../../../local/markdown-network-endpoints.md#net_url_0615)和[官方产品页](../../../../../local/markdown-network-endpoints.md#net_url_0586)。 | 栖库有封面、剧集自动归组与手改，也可借 MoviePilot 刮削。可先将缺资料、匹配失败、人工纠错和刮削来源做成可见的每部作品状态，并考虑兼容本地 NFO／海报。 |
| 播放与换设备 | 官网列出高码率实时转码与多端统一进度。飞牛 TV 支持发现局域网影视服务器、手动添加和手机扫码登录。来源见[产品页](../../../../../local/markdown-network-endpoints.md#net_url_0586)、[飞牛 TV 操作](../../../../../local/markdown-network-endpoints.md#net_url_0617)和[客户端下载](../../../../../local/markdown-network-endpoints.md#net_url_0616)。 | 栖库有账号进度、浏览器直放、有限 MSE 解封装和原文件兜底。应验证目标设备的起播、拖动、音轨与字幕，再按实际失败样本补足兼容策略并评估电视端。 |
| 手机相册与远程接入 | 飞牛 App 能发现局域网设备，也能用 FN ID、IP 或域名连接。相册能在手机端自动备份，支持备份所有或从现在起备份新内容，显示进度与失败原因。官网列出时间轴、文件夹、实况和 RAW 预览，另有本地 AI 人物聚合和搜索。来源见[App 连接](../../../../../local/markdown-network-endpoints.md#net_url_0588)、[手机相册备份](../../../../../local/markdown-network-endpoints.md#net_url_0589)、[AI 相册](../../../../../local/markdown-network-endpoints.md#net_url_0595)和[官方产品页](../../../../../local/markdown-network-endpoints.md#net_url_0586)。 | 家庭图片场景先考虑拍摄日期时间轴和上传/失败回看。原生自动备份、设备对接和远程连接是独立能力，可依据目标用户需求排期。 |
| 分享、存储与数据恢复 | 文件级权限可按用户、用户组和应用等主体配置并继承。外链支持密码与有效期，公网分享依赖公网可达地址。系统可在网页或 App 配置存储空间与阵列，系统配置可导入导出，文件版本可查看、复制或恢复。来源见[权限](../../../../../local/markdown-network-endpoints.md#net_url_0591)、[外部分享](../../../../../local/markdown-network-endpoints.md#net_url_0592)、[创建存储空间](../../../../../local/markdown-network-endpoints.md#net_url_0593)、[配置备份还原](../../../../../local/markdown-network-endpoints.md#net_url_0619)和[文件版本](../../../../../local/markdown-network-endpoints.md#net_url_0618)。 | 栖库已有媒体库级家庭授权、内容回收站和数据库快照。使用目标为独立内容管理时，媒体范围、配置和数据库的备份与恢复反馈，比阵列管理、系统级 ACL 等更贴近现有体验。 |
| 下载与应用生态 | 官网展示下载模块，应用中心展示 qBittorrent、Transmission、Jellyfin 等。AI 相册文档给出将模型磁力链接粘贴到「下载」的操作。飞牛素材库 Seek 是另外安装且有分层授权的素材管理产品，官方公开多格式预览、AI 检索、版本和外部审阅。来源见[官方产品页](../../../../../local/markdown-network-endpoints.md#net_url_0586)、[AI 相册模型下载](../../../../../local/markdown-network-endpoints.md#net_url_0595)、[素材库 Seek](../../../../../local/markdown-network-endpoints.md#net_url_0620)和[Seek 套餐](../../../../../local/markdown-network-endpoints.md#net_url_0597)。 | 已查证的栖库强项是多来源获取、可追溯入库以及横跨视频、漫画、小说、图片、音乐。比较获取闭环时需明确范围，避免将应用生态覆盖能力简化为单一下载功能。 |

## 栖库代码和文档来源

- `README.md:9-39` 记录五类媒体、账号级进度、下载/采集、外部自动化以及播放服务与家庭权限边界。
- `web/src/routers/navigation.ts:12-42` 定义桌面内容导航、移动主导航，以及下载、采集、媒体库、问题与管理入口。
- `web/src/views/catalog/CatalogView.vue:124` 确认已有继续观看、收听与阅读模块，适合在现有首页上迭代。
- `docs/automation.md:15-41` 描述记住入库目标、全局待处理投影和外部成品自动入库，可复用作为结果回链和异常引导的基础。
- `.trellis/spec/frontend/video-playback-contract.md` 说明直接播放、有限解封装、进度与错误兜底约束，转码需要另立范围。

## 核验边界

- 以官方说明及其流程示意为依据。未实机登录飞牛系统、跑电视端或比较转码性能，未验证自动识别准确率。
- 已确认飞牛下载模块可接受磁力链接。未取得足以完整确认其逐项协议和下载关联的官方操作资料，未核实的能力不列为差距证据。
- Seek 作为特定素材协作产品单独参考。当前资料不足以确定其所有权益或建立与家庭媒体的逐项对比。

> `NET_` 网络端点与来源见[本地记录](../../../../../local/markdown-network-endpoints.md)。
