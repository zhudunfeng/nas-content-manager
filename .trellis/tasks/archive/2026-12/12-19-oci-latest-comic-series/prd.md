# OCI 部署 NAS auto 最新漫集版本

## 目标与授权

按用户“上线最新nas版本”要求，将本地 auto 最新提交冻结后在 OCI 原机构建并发布。延续既有 ssh instabox 与 Docker Compose 运维方式。实际目标机时间写入证据，不据其推断客户端日期。

## 已确认范围

- 基线提交 0495ec61e4c6afa47849422a4df9c0c80dfa17ee；工作树产品源码干净。
- 本轮包含漫集和 schema13，原线上漫画预览修复必须保留。
- 仅更新 NAS，核实 worker 及依赖闭包未变化，保留其他服务、域名、私密配置、端口和挂载。
- 保留 /collection/complete 可写与 /collection 父目录只读。
- 保留用户、会话、媒体、进度、采集与上传原记录；不触发真实采集或媒体删除。
- 构建、迁移候选与生产分别隔离，部署前生成可验证的一致性数据库备份。
- schema13 不允许直接切回 schema12 程序；失败按数据库实际版本恢复可用镜像，绝不自动覆盖历史数据库或丢弃发布后写入。

## 计划

1. 冻结 Git 原始字节和全部构建文件摘要，检查线上版本及单服务范围。
2. OCI ARM64 构建、Go/Vue 检查，并用实际候选运行漫集回归及生产数据库副本迁移。
3. 停止 NAS、复核状态并一致备份，仅切换 NAS 镜像和必要源码。
4. 检查数据库完整性与不变业务事实、worker 身份、其余容器和三个公网域名，记录证据与回退限制。

## 验收

- [x] 候选源码、镜像、实际二进制摘要一致，OCI 构建终态通过。
- [x] 隔离 schema12→13 迁移和漫集回归通过，生产副本原有数据不变。
- [x] NAS 健康，实际镜像与候选一致，其余容器身份与配置保持。
- [x] 数据库 schema13、integrity ok、外键无违反，原业务记录/设置/worker 操作保留。
- [x] nas/nas1/nas2 HTTPS、资源和 Origin 安全检查通过。
- [x] 部署与备份/恢复材料记录完整，不提交 Git，不归档，不覆盖并行任务指针。

## 来源

- .trellis/spec/backend/runtime-contract.md
- .trellis/spec/backend/comic-series-contract.md
- .trellis/tasks/archive/2026-12/12-19-comic-series-plan/summary.md
- .trellis/tasks/archive/2026-12/12-19-comic-preview-1498282/deploy/runbook.md
- 真实连接信息仅使用 .trellis/local/instabox-connection.md（忽略文件）。
