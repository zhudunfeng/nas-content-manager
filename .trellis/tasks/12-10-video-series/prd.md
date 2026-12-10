# 视频剧集下载、入库与播放全流程

## Goal

实现视频剧集功能，使用户能够下载剧集资源、自动入库并按季/集顺序播放，打通完整业务链路。

## 已知需求与上下文

- 用户明确要求规划并实现，下载、入库、播放全流程打通。
- 当前项目已有下载、媒体库、本地上传和视频播放能力，优先复用现有链路。
- 本任务独立于 `12-10-local-media-upload`，保留该任务的 review 状态。

## 已确认首版范围（2026-12-10）

用户选择“先打通完整基础流程”：包括剧集与季管理、下载后自动识别入库、手动纠错、选集及自动下一集；自动追更后续接入。

## 技术方案与实现计划

1. 后端：增量 schema12 保存同库剧集、视频分集、下载归组意图；共享扫描登记入口识别分集；添加有界分页查询与管理员修正接口；同步快照、离线维护。
2. 下载：现有种子/磁力新增可选剧名和季号；沿用真实文件选择、发布门禁及扫描覆盖判定，发布后展示剧集入口。搜种、资源收集、本地上传和普通扫描的明确文件命名均复用自动识别。
3. 前端：视频库增加“剧集 / 全部视频”切换、剧集详情与季筛选、人工修改归属；原阅读器增加选集、上一集、下一集和可关闭的自动下一集。
4. 验证：真实短H264媒体、隔离HTTP/SQLite、受控qB协议适配验证下载到入库；真实浏览器验证播放和切集；保留原功能回归与精简证据。

## 关键决策与边界

- 剧集属于媒体库，所有账号读取遵守实时库授权；管理员维护公共归属。个人收藏/标签/播放进度继续归属于原始视频item。
- 不复用个人合集表；同名剧集跨库隔离，同一坐标的不同文件版本保留，排序按季、集、item编号。
- 识别明确的 `S01E02`、`1x02`、`第1季第2集` 及有明确剧名上下文的分集命名；不按下载文件索引猜测分集号，日期/画质/作品编号不得误当集号。
- 人工修正优先于自动识别并持久保留；允许清除错误归属且后续扫描不自动加回。
- 剧集列表和集列表必须有界分页；相邻集由服务端实时查询，跨页面、跨季切集不能受当前页面限制。
- 每次切集先保存当前进度并释放旧媒体，迟到响应不得跨账号或跨视频生效；权限撤销、缺失和回收的内容不参与可播放导航。
- 不新增环境参数或第三方依赖，不新增转码服务；实际解码兼容性沿用现有播放器。

## 接口约定

- `GET /api/video-series?libraryId&q&page&pageSize` → `{series,total,page,pageSize}`。
- `GET /api/video-series/{id}?seasonNumber&page&pageSize` → `{series,seasons:[{seasonNumber,episodeCount}],items:Item[],total,page,pageSize}`。
- `PATCH /api/video-series/{id}`，正文 `{title,revision}` → `{series}`。
- `GET /api/items/{id}/episode` → `{episode:VideoEpisode|null,previousItemId:number|null,nextItemId:number|null}`。
- `PUT /api/items/{id}/episode`，正文 `{seriesTitle,seasonNumber,episodeNumber,episodeTitle}` → `{item}`。
- `DELETE /api/items/{id}/episode` → `{item}`，保留人工排除事实和源文件。
- `Item.episode` 为 `VideoEpisode|null`，字段 `seriesId,seriesTitle,seasonNumber,episodeNumber,episodeTitle,metadataSource`。
- `VideoSeries` 字段 `id,libraryId,title,revision,episodeCount,seasonCount,coverUrl,updatedAt`。
- 普通下载创建可选 `series:{title,seasonNumber}`；multipart同名字段为JSON字符串；Download DTO回显相同结构或null。省略字段保持历史兼容，幂等重试必须匹配原归组意图。

以上为首版已授权范围的实现细化；不需要新增产品决策即可执行。

## Requirements（研究后细化）

- 下载任务可携带剧集信息，下载完成后正确关联视频与剧集。
- 媒体库提供剧集展示和分集导航。
- 播放页支持选集、上一集/下一集，保留单视频播放行为。
- 重复扫描、失败重试不能制造重复分集或破坏关联。

## Acceptance Criteria（研究后细化）

- [x] 现有下载流程可以产生可播放的剧集条目；本地受控qB协议与真实服务/媒体完成验证，公网BT另验。
- [x] 文件入库后可按剧集、季、集查看。
- [x] 从剧集页面播放、选集与连续播放可用。
- [x] 既有上传、下载和独立视频播放保持兼容。
- [x] 完成相关构建、类型检查与端到端验证，保存精简证据；见 `acceptance.md`。

## Definition of Done

- 遵守中文方法/字段注释、关键日志、显式类型与配置解释规则。
- 本地命令经 `scripts/project_env.py` 运行，临时文件限制于 `.runtime/`。
- 临时生成测试文件完成验证后清除，保留验证记录。
- 更新相关长期规范及交付说明。

## 暂定范围边界

- 默认基于已有资源来源与下载引擎；不引入付费元数据服务。
- 不包含自动追更订阅、新增第三方影视站适配或按站点一次批量抓取全剧。
- 不包含远程部署或真实公网BT吞吐验收；受控引擎协议验收与本地真实媒体播放分开记录。

## Research References

- `research/backend-series.md`：后端下载、扫描、存储、权限与兼容接入点。
- `research/frontend-series.md`：现有播放器、下载表单、媒体导航与交互接入点。
