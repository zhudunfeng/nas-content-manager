# 视频剧集交付复盘

2026-12-10完成用户确认的完整基础流程，本地验收通过，生命周期为 review，未提交、部署或归档。自动追更保持后续范围，目标环境验收单独保留。

## 实际交付

下载磁力/种子/搜种的可选剧集意图贯通任务持久化、所选文件发布、共享扫描识别与剧集查询。视频页增加剧集、季筛选、分集分页，管理员可纠错、取消归属和整剧改名。原播放器增加选集、上下集和自动下一集，保留原 item、文件接口、个人收藏和进度。schema12快照与离线维护同步支持新增三张表。

来源：[PRD](prd.md)、[后端实现](backend-implementation.md)、[前端实现](frontend-implementation.md)、[使用说明](../../../../../docs/video-series.md)、[验收](acceptance.md)。

## 可复用决策

- 剧集为同库公共索引，个人状态仍属原视频和账号。多文件版本保留，导航前进到不同季集坐标，不把版本当下一集，也不以当前分页限制导航。长期约束：[剧集契约](../../../../spec/backend/video-series-contract.md)。
- 人工排除保存为 manual 且 `series_id=NULL` 的明确记录，不能简单删除关联；整剧改名同样保留人工结果，防止重扫反复改回。识别只接受明确单集标记，不能按文件索引、年份或分辨率猜集号。来源：`video_series_parse.go`、`video_series_store.go` 和上述契约。
- 下载元数据是冻结意图，须与UUID/同内容重试一致；持久搜种重试在缓存丢失后仍按原意图幂等，不能借重试改变归属。来源：`downloads.go`、`torrent_search_download.go`、[后端研究](research/backend-series.md)。
- 可见性先统一投影再分页：持久发布事实、授权、回收、缺失必须同时作用于总数、季、封面和页数据；原物理门禁继续负责文件身份。来源：[审查](check.md)、`videoPublishedItemCondition`、`review-publication-*.json`。
- 切集先冻结/保存旧进度并释放旧节点，新集在能力确认、位置恢复和真实seeked后执行play。ended入口冻结是否连播，等待期间禁用仍可取消；不能让重新启用授权旧事件。来源：[播放器契约](../../../../spec/frontend/video-playback-contract.md)、[前端研究](research/frontend-series.md)、永久浏览器回归 `verify_ended_intent`。
- 当前服务头、快照结构和离线维护支持范围是独立契约：本轮为12/33表/显式5–12，未来13拒绝。不能仅改运行时常量或把历史DDL全部改成新头。来源：[脚本同步说明](schema-regression-updates.md)、[备份契约](../../../../spec/backend/backup-contract.md)、[账号契约](../../../../spec/backend/account-contract.md)。

## 踩坑与约束

- `loadedmetadata` 早于 FLV `MEDIA_INFO`，初始不可恢复不等于已确认无索引；需区分能力未知与顺播，避免自动播放从0启动再跳旧位置。最终原播放器40项验证保留顺播旧进度。
- `await saveProgress()` 让开关与旧ended交错。永久浏览器回归采用真实自然结束、只延迟已完成写入的响应交付，等待pause/ended最终响应均返回后才断言没有导航。
- 单连接SQLite不能持有游标再嵌套写/查；回填使用100条keyset并先关闭游标，改名事务也避免物理门禁重入。大剧集与历史回填必须有界。
- 浏览器测试要先回到剧集列表再定位另一剧集，不能依赖重新点击“剧集”重置详情；最终扩展夹具已修正。失败运行与最终通过运行分开保存，不能累计通过数。
- 连接私密信息只在忽略的本地记录中；项目工具由包装器限制临时目录；新增临时单测执行后删除，长期保留可复用集成脚本。来源：根AGENTS、项目环境契约、[私有记录指南](../../../../spec/guides/private-connection-records-guide.md)。

## 验证证据

同一冻结Go产物上接口32、剧集浏览器41、原播放器40、原10组回归733项通过；最终前端集合SHA256为 `90530adddc3ef6855563fb773e97e7b869bf494c5caa08dbf7aa7e6babbc5d5d`。另有最终发布定向12和ended定向7，早期适配媒体5项明确保留其原产物身份，不重复统计。

完整范围、命令、产物摘要、截图及失败边界见 [acceptance.md](acceptance.md)、[evidence/acceptance-result.json](evidence/acceptance-result.json)、[check.md](check.md)。Go vet/test/build与Vue严格类型/生产构建通过；Go清源后test仅编译。真实媒体和HTTP、受控引擎与故障注入均分别标注。

## 未完成与下一步

没有遗留首版授权范围内的实现阻塞。待人工复核并决定提交；如需部署，再在目标NAS验证真实qB/索引来源、授权、发布、重启续播与长片吞吐。NAS/Linux/共享挂载、反代HTTPS、更多浏览器/设备仍未验收。自动追更、外部元数据和转码作为独立后续需求，不能由本任务review状态推导已交付。

长期规则已写回后端剧集契约、前端播放契约和schema相关契约；索引标为“Implemented locally; target pending”。任务与原本地上传任务均保留review，不以归档completed代替实现或验收证据。
