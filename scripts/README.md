# 验证入口

日常按改动选择场景，不连跑整个目录。所有本地命令通过 `python -B scripts/project_env.py -- <命令>` 执行，复用同一轮构建产物，运行数据保存在 `.runtime/verify/` 的新目录。

## 基础与领域验证

`verify_baseline.py` 默认只运行 `core`。按需用 `--cases account,downloads,...` 选择受影响领域；同一领域选基线或独立脚本其中一个入口即可。具体构建命令、参数与证据边界见 [基线说明](../docs/baseline.md)。前端 `npm --prefix web run build` 已包含类型检查，无需另跑 `typecheck`。

| 入口 | 按需覆盖 |
| --- | --- |
| `verify_baseline.py` / `verify.py` | 基础五媒体、鉴权、扫描、个人状态及数据库快照 |
| `verify_account*.py`、`verify_family*.py` | 账号、离线维护、家庭角色/媒体授权及各自 UI；账号 `--offline` 已含离线检查 |
| `verify_backup*.py` | 临时快照与历史备份存储迁移 |
| `verify_downloads.py`、`verify_torrent_search.py`、`verify_engine_bootstrap.py` | 下载、搜种、引擎接入协议 |
| `verify_collection*.py`、`verify_external.py`、`verify_components.py` | 收集、受控执行端、外部协议、组件及相应 UI |
| `verify_comic_series.py`、`verify_comic_series_browser.py` | 漫集下载章节身份、聚合分页、版本、历史回填与schema13；真实服务章节阅读和四宽双主题界面 |
| `verify_jmcomic.py --case core\|advanced\|space\|page-budget\|address-settings` | 默认基础漫画；高级选章/进度；空间准入；页数预算；动态地址与更新回显，每次选一个 |
| `verify_jmcomic_browser.py --case core\|advanced\|address-settings` | 默认基础界面；高级筛选、选章和进度界面；动态地址配置与回显，每次选一个 |
| `verify_jmcomic_search_batch.py`、`verify_uav_search_batch.py` | 搜索多选专项；不重复执行对应基础/高级单本浏览器流程 |
| `verify_uav.py --case core\|access` | 默认五站基础协议；会话/线路/兼容链接专项，每次选一个 |
| `verify_uav_browser.py`、`verify_uav_progress.py`、`verify_uav_resume.py` | 单条视频界面、下载进度、分片续传及原意图重试 |
| `verify_jmcomic_bridge.py`、`verify_uav_bridge.py` | 固定真实依赖与离线传输样例，独立于应用协议夹具 |
| `verify_*_runtime.py`、`verify_*_bootstrap.py`、`verify_desktop*.py`、`verify_windows_bt.py` | 运行时材料、Windows 初始化、桌面生命周期及原生 BT |
| `verify_automation*.py`、`verify_capabilities.py` | 自动化、能力设置及桌面持久化 |
| `verify_monitor.py --binary <本轮主服务> [--api-only]` | 管理员监控、真实容量/目录失效、刷新与权限；默认含四宽双主题浏览器验证，受控失败/零值单独计数 |
| `verify_service_logs.py --binary <本轮主服务> --worker-binary <本轮执行端> [--api-only]` | 真实日志聚合、单接口轮询规则、动态配置与重启恢复、Trace、权限、筛选、执行端离线。默认含四宽双主题浏览器，长消息、失败和迟到响应夹具单列 |
| `verify_recycle.py`、`verify_media_albums*.py` | 回收、个人合集及 UI |
| `verify_uploads*.py`、`verify_upload_settings.py` | 上传协议、浏览器恢复、开关设置；`verify_uploads_large.py` 仅显式运行真实大于 4 GiB 往返 |
| `verify_video_series*.py`、`verify_video_player.py`、`verify_comic_reader.py`、`verify_browser_download.py` | 剧集、原播放器、漫画阅读及浏览器分片保存 |
| `verify_release.py` | `--self-test` 验证打包边界；传归档路径验证实际归档，两者证据独立 |
| `verify_origin.py` | 已部署反向代理来源检查，不能由本机基础协议替代 |

`verify_schema.py` 和 `verify_baseline_selftest.py` 是共享支持模块，无需作为日常独立命令执行；编排自检使用 `verify_baseline.py --self-test`。

## 已合并入口

旧文件已删除，独有断言保留在新入口。历史验收文档中的旧命令保留其原执行日期与证据；重跑时使用下表。

| 原脚本 | 新命令（其余参数不变） |
| --- | --- |
| `verify_jmcomic_advanced.py` | `verify_jmcomic.py --case advanced` |
| `verify_jmcomic_space.py` | `verify_jmcomic.py --case space` |
| `verify_jmcomic_page_budget.py` | `verify_jmcomic.py --case page-budget` |
| `verify_jmcomic_advanced_browser.py` | `verify_jmcomic_browser.py --case advanced` |
| `verify_uav_full.py` | `verify_uav.py --case access` |

浏览器的 `--info` 仍指向 `--serve` 生成的隔离 `browser.json`。每个场景保留独立目录与结果，结果只统计本次实际执行的断言。API、浏览器、真实依赖、协议样例与目标 NAS 的验收范围分别记录，不能互相充抵。
