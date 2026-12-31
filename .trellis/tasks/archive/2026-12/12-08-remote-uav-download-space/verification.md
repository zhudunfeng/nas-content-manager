# 验收记录

## 实现验证

验证日期：2026-12-08，工作区 `E:\vscodeProjects\nas-content-manager`。

- `python -B scripts/project_env.py -- python -B .trellis/scripts/task.py validate .trellis/tasks/archive/2026-12/12-08-remote-uav-download-space`：`implement.jsonl` 和 `check.jsonl` 均有效。
- `python -B scripts/project_env.py -- go test ./...`：通过。
- `python -B scripts/project_env.py -- go vet ./...`：通过。
- 主应用与 worker Go 构建：通过。
- `verify_uav.py` 使用当前源码构建的 `.runtime/bin/uav-space-fix/` 主应用、worker 及真实 FFmpeg：110 项通过。隔离卷可用约 149 GiB，设定 1 TiB 上限后，小样例成功获取、发布、入库，SupJav 首线路失败后的换线路也成功。证据：`.runtime/verify/uav-space-fix-current/result.json`。桥接和下载器使用离线协议样例。
- 同一回归用旧 worker 二进制运行时，小样例在写入 0 字节时因“暂存卷空间不足或低于保留限制”失败。证据：`.runtime/verify/uav-space-fix-final/result.json`、`worker.log` 及该次隔离任务状态。
- `verify_collection.py` 和 `verify_jmcomic.py` 使用同一组新构建产物分别通过 27 项、75 项。隔离验证根目录：`.runtime/verify/uav-space-fix-collection-current`、`.runtime/verify/uav-space-fix-jmcomic-current`。
- `python -B scripts/project_env.py -- npm --prefix web run build`：前端类型检查和 Vite 构建通过。
- `git diff --check`：通过。
- Python 语法编译检查：通过。

## 远端目标验证

目标部署根目录：`/data/home/software/nas`。

- worker 镜像：`nas-collection-worker:instabox-20261208-uav-space-fix`。
- worker 容器：`nas-nas-collection-worker-1`，仅重建该容器。
- 远端镜像摘要：`sha256:b46c504df7a77d20dee408658854c5a5dbede8f8aa55644f663aafbcc127a662`。
- 认证请求 `GET NET_URL_0455` 返回：`uav.available=true`、UAV `3.8.4`、`jmcomic.available=true`、JMComic `2.7.12`、协议版本 `1`；worker 实例 ID 仍存在且未被重置。
- 远端 `/collection` 可用约 15.2 GiB，返回的单任务上限仍为 20 GiB。
- worker 启动日志显示漫画搜索下载插件、视频解析依赖和资源获取服务均已启动。
- 公网健康检查 `GET NET_URL_0454` 返回 `{"status":"ok"}`。
- 其他容器、collection 数据卷、worker token、JMComic 已发布内容均未重建或删除。

## 限制与未完成验收

- 最后一次只读检查中，线上原操作 `d6be1365-19f4-470d-9e92-6a820bd2009e` 仍是修复前的 `failed`，写入 0 字节。需要从网页原任务点击“重试”才能验证真实站点下载；本次未触发该操作。
- 本机 `verify_uav_bridge.py` 因缺少 `curl_cffi` 依赖未执行成功；远端专用镜像已安装并通过 worker 能力探测。该依赖缺失不影响本次 Go 空间逻辑回归结果。
- 远端构建日志和部署日志保存在 `/data/home/software/nas/.runtime/deploy/uav-space-fix/build.log` 与 `deploy.log`，不包含 token 内容。

> `NET_` 网络端点与来源见[本地记录](../../../../local/markdown-network-endpoints.md)。
