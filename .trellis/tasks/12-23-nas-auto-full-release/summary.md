# ADUN003 NAS 最新 auto 发布结果

- 已在 OCI ARM64 原机构建并上线远程 `auto` 的 `472160301b8315fba886fe474e4643023af417ab`，仅叠加 `Dockerfile.engine-helper` 复制共享日志包的构建修复。NAS、采集执行端与引擎助手统一标签 `auto-b3770beb22e4`，候选镜像和 477 个冻结源码路径见 `source-manifest.json`、`build.json`。工作区构建修复未提交或推送。
- `candidate.json`：三镜像在无外网的独立数据目录验证 29 项上传和 HEIF 预览、10 项监控与跨服务日志断言。真实候选包含 NAS、采集执行端和引擎助手三个就绪日志来源，保留 FFmpeg 及 web/local/JMComic/UAV 能力。构建阶段完成前端类型检查、Go 构建和 `go vet` / `go test`。
- 初次前置检查发现正在运行的采集任务，等任务结束后切换。首次切换被逐字节操作历史校验回退：启动恢复调用 `saveLocked`，会重新写入 `operation.updatedAt`。`rollout.json`、`rollout-diagnosis.json` 保留失败和回退证据；`retry-preflight.json` 验证原配置、镜像和源码已恢复。独立重试严格比较除已知更新时间外的完整任务 JSON，282 条状态和其他字段均保持，上传与下载设置摘要不变。两个 SQLite 一致快照校验成功，主库 schema 13 与 4 条既有外键异常保持；助手无活动任务。
- `rollout-final.json`：只重建三个 NAS 自有容器，另外 12 个容器的启动时间、镜像、挂载与其他运行边界不变。保持数据盘直接绑定、完成目录与上传目录可写。`public.json`：三个域名 HTTPS、健康和每域 46 个静态文件均通过；上传、监控与日志的匿名访问保持 401，code-server 和 n8n 检查正常。
- `cleanup.json`：核对容器和 Compose 的实际引用后，删除三个旧镜像和一个构建镜像，服务器只保留各部署引用的 15 个镜像。旧镜像已不保留，回退前需重新取得或构建原版本；当前生产数据不应用历史快照覆盖。服务端私有快照与源码位于 `ssh instabox` 的 `/opt/nas-content-manager/.runtime/deploy/nas-auto-full-release/retry-1/`，完整首轮证据保留于父目录。未执行生产登录、媒体提交或上游下载。
