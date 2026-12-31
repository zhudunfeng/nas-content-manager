# UAV 3.8.8 验收

日期：2026-12-31。

## 上游及本地验证

- 固定上游标签 `v3.8.8`，提交 `cf41621c10555786632c2d95eb97d7059677ce47`，源码归档 SHA-256 `5ced962b77af987c859cbe671a235d24a51451c2d9448e9664faa76bb09f13bd`。Windows 已重新装配 Python 3.14.4 私有运行时，离线探测、70 项 Python/Go 交叉检查、20 份自动初始化物料和三份嵌入资产的逐字节再生成校验通过。运行时报告为 `.runtime/verify/uav-runtime-result-0fe45abb56004d15b4d0f1e8b4bfd782/result.json`。
- 真实 3.8.8 桥接使用受控站点传输，覆盖五个搜索站和 20 个仅链接适配器、MissAV 空结果与动态页面、黄果分页和单集、SupJav 多线路。固定 yt-dlp、FFmpeg 和本地 HLS 媒体测试通过。最终复跑证据为 `.runtime/verify/uav-real-bridge-a56042c49406465faaf0b94a57996d41/result.json`。
- 应用基础 141 项、站点访问 270 项、浏览器主流程 85 项、批量浏览器 52 项通过。证据为 `.runtime/verify/uav-388-core-final/result.json`、`.runtime/verify/uav-388-access/result.json`、`.runtime/verify/uav-388-browser/browser-090221/result.json` 和 `.runtime/verify/uav-388-batch-final/result.json`。
- 进度 40 项 API 与 15 项浏览器、下载设置 56 项通过。续传、分片和基础媒体基线通过。证据为 `.runtime/verify/uav-388-progress/result.json`、`.runtime/verify/uav-download-settings-20261231T010218057704Z-b14b66/result.json`、`.runtime/verify/uav-388-resume/summary.json`、`.runtime/verify/uav-388-fragments-full/result.json` 和 `.runtime/verify/uav-388-baseline-full/run-manifest.json`。
- Windows 在线初始化覆盖真实 20 份物料下载和还原、下载中停用和退出清理、离线失败和重试、原样复用已准备依赖、H.264 编码和解码。证据为 `.runtime/verify/uav-388-control/bootstrap-final.json`。
- Windows 桌面组合包专项 25 项通过，覆盖真实 IPC 启用、重检和停用，独立依赖降级，原生扩展加载，进程树清理和同一 profile 恢复。证据为 `.runtime/verify/uav-388-control/desktop-final.json`。两项 Windows 专项早期超时均来自用例把待由 IPC 改变的模式固定到了更高优先级的启动参数或环境变量。
- JMComic 与 UAV 联合初始化 7 项通过，覆盖从空 profile 联网装配、各自独立探测、一次激活和离线复用。证据为 `.runtime/verify/uav-388-control/jmcomic-uav-bootstrap-final.json`。
- `go vet ./...`、`go test ./...`、三个 Go 程序构建、变更 Python AST 检查及前端类型检查和构建通过。已移除本轮临时 Go 单元测试文件，保留仓库集成验证脚本的回归断言。
- `scripts/verify_release.py --self-test` 通过 131 项，包含 PowerShell 5.1 和 7 的发布参数透传以及归档内容与元数据校验。

## OCI 发布

- 通过 `ssh instabox` 核对 OCI 主 VNIC、既有 SSH 主机密钥、实例 IMDSv2 和 `aarch64` 架构。冻结包以提交 `7fd8766fee6d06df406e1d6c3d523bddd6afc233` 为基线，叠加本轮 9 个经核对的构建文件，共 283 个普通文件。传输包 SHA-256 为 `681a26a34137c2bc161275e9c3a22346e62dd38c421e9492bc59da8f599046b5`，文件清单 SHA-256 为 `f96c0a7240891d546daa1733d56cc430c11b79616b20bbed94717392181a513c`。构建与候选运行均使用目标 OCI 的 Docker。
- 旧容器最后一个临时 Compose 覆盖已清理。按实际运行镜像恢复仅含 worker image 的覆盖，与运行容器的 Compose 配置摘要一致。切换前同时检查认证操作列表和全部持久状态，仅有 625 条 `published` 和 1 条 `failed`。实际 Compose 差异仅为采集 worker 的 image。
- ARM64 候选 `nas-collection-worker:uav-3.8.8-20261231`，镜像 ID `sha256:7a792115da25280aab91dcee5964ad89e2dc0a3ceb65a91ac2a482f9a26efbe8`，在断网、只读候选环境通过 `--check-uav`。上线后运行容器再次通过该命令，认证能力接口报告 UAV 3.8.8 可用。两个 worker 挂载的源、目标和读写属性经比较一致，其他 Compose 容器身份一致，`nas` 健康状态为 `healthy`。
- 旧镜像 ID `sha256:e0ca527b10fcaec8573e602de93dee540695d62d209dc67d55f76c273571011c` 已保留，回退标签为 `nas-collection-worker:uav-388-rollback-20261231`。切换后再次核对运行配置的 Compose 摘要、认证版本和全部持久状态。脱敏证据见 `.runtime/deploy/uav-388-{preflight,build,switch}-stdout.log`。
- 使用与生产 worker 相同的镜像启动无网络、只读根文件系统的临时容器。在 UID 1000 下完成 H.264 样例编码、重封装、ffprobe 编码识别和 FFmpeg 完整解码。证据为 `.runtime/deploy/uav-388-production-media.json`。

## 验收边界

本地站点功能通过受控站点传输完成。上线后已验证生产容器和认证能力，公网搜索、预览、实际获取由用户在浏览器中单独验收。上一轮访问挑战涉及 MissAV、Hanime1 和 SupJav。Windows 验收环境为本机隔离配置，正式发行包和干净 Windows 环境另行验证。
