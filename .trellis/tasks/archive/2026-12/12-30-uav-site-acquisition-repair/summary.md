# UAV 站点获取与 3.8.8 升级复盘

2026-12-31 归档前状态为 `in_progress`。本任务没有父任务或子任务，是当时的当前任务。生产 worker 发布与本地回归已通过，公网真实站点验收仍待完成。

## 交付

- 生产采集 worker 已由 3.8.4 升级至 3.8.8，固定上游提交 `cf41621c10555786632c2d95eb97d7059677ce47`。Linux 构建、Go/Python 探测、Windows 私有清单和自动初始化资产使用同一上游版本与源码来源。实现入口为 [worker Dockerfile](../../../../../Dockerfile.collection-worker)、[Python 桥接](../../../../../internal/collectionworker/uav_bridge.py)、[Go 标识校验](../../../../../internal/collectioncontract/uav.go)和 [Windows 运行时契约](../../../../../internal/uavruntime/contract.json)。
- MissAV 保留可识别静态结果和明确空结果。仅 JavaScript 占位时返回安全解析错误。Go 和 Python 拒绝分类标识 `fc2`、`1pondo` 与 `dm` 后接纯数字，接受 `fc2-123` 这样的具体视频编号。
- 通过 `ssh instabox` 在目标 OCI ARM64 构建和切换采集 worker。保留回退镜像，发布后认证能力和容器离线探测均通过。

## 可复用决策与约束

- 固定上游提交和源码归档摘要时，同时验证桥接的安装来源元数据、Windows 完整包清单和自动初始化资产。固定版本的实际 parser 应通过受控传输覆盖空页和纯占位页。
- Windows IPC 生命周期用例应从已保存的模式启动，或由新 profile 根据插件开关推导托管模式。`--collection-mode` 和 `NAS_DESKTOP_COLLECTION_MODE` 会在重启时按配置优先级重新应用。验收下载中取消时等待实际下载阶段。
- OCI 发布使用同一 Compose 项目的文件顺序及可持久读取的 worker 镜像覆盖。上一轮临时覆盖已清理时，可从运行镜像还原最后一个 image 覆盖并核对容器的 Compose 配置摘要。切换前用持久状态补齐认证操作列表的 100 条上限。
- 本地回归使用项目环境和隔离 profile。收到限制前曾启动本机 Docker Desktop，候选镜像构建和容器验证均在目标 OCI 执行。源码包和验收记录排除私有连接、会话及凭据。

## 验证证据

- 2026-12-30 的 3.8.4 生产基线及站点访问诊断保留在 [历史验收](verification.md)和[站点研究](research/non-huangguo-site-paths.md)。
- 2026-12-31 的 3.8.8 本地回归覆盖五个搜索站、20 个仅链接适配器、应用和浏览器流程、下载媒体、Windows 在线初始化和离线复用。OCI 验收核对认证能力、运行镜像、挂载、NAS 健康和回退镜像，并用隔离容器跑通 H.264 媒体流程。断言数、运行证据路径及环境边界见 [3.8.8 验收](verification-3.8.8.md)。
- 长期契约见 [UAV](../../../../spec/backend/uav-contract.md)、[站点访问](../../../../spec/backend/uav-access-contract.md)和 [Windows UAV](../../../../spec/backend/uav-windows-contract.md)。

## 未完成事项与下一步

- 生产浏览器搜索、预览和获取由用户单独验收。站点要求浏览器验证时，按已授权会话和站点许可边界处理。正式 Windows 发行包及干净系统验收留给发行流程。
- 升级及归档改动留在工作区供用户审阅和提交。
