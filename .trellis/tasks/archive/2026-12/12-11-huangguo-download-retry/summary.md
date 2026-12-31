# Huangguo 重试与失败任务删除总结

## 实际交付

- 已按用户要求将提交 `152e304` 部署到 Instabox 的主应用、引擎助手和采集执行端，统一镜像标签为 `instabox-20261211-152e304`。源码冻结清单含 441 个文件，前端构建包含 41 个静态资源；三个 Linux/amd64 程序由当前源码构建，Go vet/test、Vue typecheck 和 Vite build 通过。
- 远端候选使用与生产完全一致的 Dockerfile 和依赖锁复用原运行层；三个镜像候选构建成功。schema12 数据库副本通过 schema12→12 隔离预检后再切换，切换前已留存数据库、源码、环境、采集状态、引擎连接和 worker 私密状态备份。
- 发布验证通过：主应用健康、41 个公网静态资源与容器内摘要一致、两个账号保留、120 项私有配置摘要一致、四个独立组件容器身份不变；worker 的 UAV/JMComic/local/web 能力可用，部署二进制摘要与冻结产物一致。前一版 `baf0ba6` 的三个镜像继续保留用于回退，未清理镜像或构建缓存。
- 发布验收后将更新后的 `docs/instabox-deployment.md` 单独同步到远端，前后 SHA-256 记录于 `post-release-doc-sync.json`；冻结源码清单和已部署二进制未改动，未因此重建服务。
- 同一 Huangguo 视频任务显式重试时，执行端在清单摘要、yt-dlp 分片账本、非空 `.part`、视频身份和隔离暂存内容均有效时恢复下载；固定 yt-dlp HLS 样例的首轮分片请求为 `[1, 2]`，重试请求为 `[2, 3]`。
- 续传或离线完整性校验遇到普通内容/传输失败时，清理该任务已知下载文件并只从头重试一次。取消、存储/预算错误、执行清理失败、网络策略拒绝、视频身份变化和未知暂存内容会保留原安全边界，不触发完整重下或发布未验证文件。
- 增加失败/取消、未发布/入库、非 BT 且未关联候选任务的删除入口。应用与 worker 分别核对状态、修订号、原执行实例和请求摘要；执行操作和专属暂存清理后，应用在事务中删除任务及事件并释放请求号/资源指纹。来源文件和已发布媒体不在清理范围内。
- 详情页提供删除二次确认、乐观修订号和冲突保留行为；显示 Huangguo 专属续传说明。API、收集说明和 UAV/收集契约已同步。

## 可复用决策与边界

- 只对原 Huangguo 操作启用续传，使用原操作 UUID 和专属 `staging/<id>`；以已验证播放清单摘要阻止签名清单变化后拼接旧片段。其他 UAV 来源仍禁用继续下载。
- 仅普通下载/成品校验失败允许在同一次显式重试中回退一次；取消、空间不足、存储、代理网络策略和不安全暂存错误不得被“从头下载”掩盖。具体错误分类及验证矩阵见 [UAV 契约](../../../../spec/backend/uav-contract.md)。
- 删除允许条件、worker 身份校验、短期删除预留、事务/CAS 和候选绑定限制见 [收集契约](../../../../spec/backend/collection-contract.md)；浏览器行为见 [应用契约](../../../../spec/frontend/app-contract.md)。
- 失败任务删除仅解除应用去重约束并清除其专属 worker 状态；BT/RSS 候选继续由下载中心管理，已发布内容与来源文件始终保留。

## 验证证据

- 固定版本 yt-dlp + 本地受控 HLS + 当前源码构建的 app/worker/FFmpeg 协议验证：**85 项通过**，覆盖续传、损坏/缺失账本回退、失败后一次完整重下、取消、ENOSPC、异常暂存、非 Huangguo 行为及 NET_HOST_0002 网络策略拒绝后保留 `.part`/`.ytdl` 且不完整重下。报告：[uav-resume summary.json](../../../../../.runtime/verify/uav-resume-20261211T065824550088Z-ec4475/summary.json)。
- 失败任务删除后重新提交同资源：**17 项通过**；删除旧暂存与 worker 操作记录后，以新 requestId 重新预览、下载并入库。报告：[delete/recreate summary.json](../../../../../.runtime/verify/uav-resume-20261211T070100052101Z-4476a5/summary.json)。
- 固定 yt-dlp 原生下载器的独立三片 HLS 证据记录于上方协议报告：第一次实际请求 `[1, 2]`，恢复后请求 `[2, 3]`，输出完成。
- 隔离 API 基线由 `scripts/verify_baseline.py` 启动受控应用并调用 `scripts/verify.py`：64 项通过；清单：[run-manifest.json](../../../../../.runtime/verify/baseline-huangguo-final-20261211/run-manifest.json)。收集验证 `scripts/verify_collection.py`：38 项通过，结果：[result.json](../../../../../.runtime/verify/collection-final-quality-20261211/result.json)。删除详情浏览器验证 `scripts/verify_collection_delete_ui.py`：19 项通过，覆盖四种宽度、两种主题和拒绝/冲突流程；结果：[result.json](../../../../../.runtime/verify/collection-delete-ui-serve2/delete-ui-142807/result.json)。
- Go `vet`、`test`、`build` 与 Vue `typecheck`、`build` 均通过；`scripts/verify_uav_resume.py` 已执行 Python 编译检查，`git diff --check` 通过。临时 Go 测试类已清除。
- 验证日期：2026-12-11。本地受控 fixture 证明的是实现协议行为，不代表真实站点、公网或 Instabox 运行验收。

## 未完成事项与后续

- 本轮没有在生产执行真实 Huangguo 搜索/下载/重试，也没有删除用户收集任务；线上验收证明的是部署健康、冻结二进制与静态资源一致及状态保留，不替代真实来源行为验收。
- 部署证据保存在 `ssh instabox:/data/home/software/nas/.runtime/deploy/latest-20261211-152e304/`，包含 `inventory.json`、`build-verification.json`、`compose-preflight.json`、`preflight.json`、`baseline.json`、`switch.json`、`verification.json`、`post-release-doc-sync.json` 和回退所需切换前备份。冻结源码清单见本目录 `source-manifest.json`。
- Compose 镜像标签和部署记录的本地更新尚未提交；本任务未归档。提交前按 `.trellis/spec/guides/private-connection-records-guide.md` 检查连接记录，不提交或上传 `.trellis/local/instabox-connection.md`。

## 来源路径

- 实现：`internal/collectionworker/{uav.go,retry.go,tools.go}`、`internal/app/{collection_delete.go,collection_api.go,collection_models.go,collection_runtime.go,collection_worker.go}`、`web/src/components/CollectionTaskDialog.vue`。
- 可复用隔离验证：`scripts/verify_uav_resume.py`、`scripts/verify_collection.py`、`scripts/verify_collection_delete_ui.py`。
- 对外说明：`docs/api.md`、`docs/collection.md`、`docs/instabox-deployment.md`。
- 长期契约：[UAV](../../../../spec/backend/uav-contract.md)、[Collection](../../../../spec/backend/collection-contract.md)、[Frontend app](../../../../spec/frontend/app-contract.md)。

> `NET_` 网络端点与来源见[本地记录](../../../../local/markdown-network-endpoints.md)。
