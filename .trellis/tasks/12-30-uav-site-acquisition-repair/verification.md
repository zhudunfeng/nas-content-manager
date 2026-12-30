# Instabox 发布验收

验收日期：2026-12-30

## 发布范围

只更新 `nas-collection-worker`。远端 Compose 使用原文件顺序：`compose.yaml`、`compose.engines.yaml`、`compose.collection.yaml`、`compose.host.yaml`、`compose.admin.yaml`、`compose.https.yaml` 和 `compose.oci-storage.yaml`。发布命令叠加临时运行时 image override，验证完整 Compose 配置只改变 worker 镜像后，仅重建该服务。

## 结果

- 目标实例身份由 Instabox OCI 查询与实例 IMDS 相互核对，运行架构为 `aarch64`。
- 发布镜像为 `nas-collection-worker:uav-20261230T1030Z`，镜像摘要为 `sha256:e0ca527b10fcaec8573e602de93dee540695d62d209dc67d55f76c273571011c`，镜像架构为 `arm64`。
- 候选镜像在无网络、只读根文件系统的临时容器中通过 `--check-uav`。发布后运行 worker 通过同一检查，确认固定 UAV 3.8.4 可用。
- 新 worker 容器处于运行状态。采集数据和 secrets 挂载的源、目标及读写属性与切换前相同，原 worker 镜像仍保留。
- NAS 主服务容器 ID 和镜像摘要未改变，健康状态为 `healthy`。
- 未运行数据库写入、媒体获取或发布后的站点请求。

## 待用户浏览器验收

该记录证明 worker 镜像已部署，不证明公网视频网站当前可用。此前 MissAV、Hanime1、SupJav 返回站点浏览器验证响应，已停止对这些站点继续请求。用户将自行验证升级后的搜索、预览和获取。Huangguo 的主服务、镜像和采集挂载保持原样，发布后尚未执行浏览器回归。
