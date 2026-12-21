# 修复 OCI 漫画和视频移入回收站写入失败

## 目标与授权

用户报告线上漫画或视频点击“移入回收站”出现“无法写入媒体目录，请检查挂载是否可写及应用账号权限”。定位并修复实际部署挂载/账号权限或代码问题，保持现有媒体、账号、任务、设置与其他服务。延续已有 OCI 运维授权，通过 `ssh instabox` 执行，真实连接值仅在忽略的 `.trellis/local/instabox-connection.md`。

## 已知背景与约束

- 当前线上 NAS 镜像为 `nas-content-manager:oracle-20261219-c9637ee`，刚完成原机构建上线；其他 13 个容器保持原身份。
- 回收站需要在实体原父目录内创建同卷 `.qiku-recycle-bin` 并 rename；只读挂载会生成用户看到的固定错误。
- Compose 默认各媒体访问模式为只读。既有合同允许只对已发布采集完成子树显式设置 `COLLECTION_ACCESS_MODE=rw`，同时保持 `/collection` 状态根只读。
- 必须先读取线上实际库根、挂载、UID/GID及错误分类；不根据旧 Instabox 任务猜测 OCI 当前状态。
- 若为配置问题，仅调整必要子挂载并重建 `nas`，保留当前镜像与其余 13 个容器。不递归 chmod/chown，不开放整个采集根或引擎状态。
- 不代用户移动/清空真实媒体，不创建生产账户或会话；使用唯一可清理的自有权限探针验证创建/同卷移动/恢复/移除能力。
- 不提交 Git、不归档，保留上一任务尚未提交的记录与规范修改。

## 验收

- [x] 根因由线上真实挂载、权限和错误证据确认。
- [x] 最小范围修复应用，配置备份可回退；其他媒体根及采集状态/暂存仍受保护。
- [x] 实际应用 UID 在受影响漫画/视频媒体父目录通过临时探针，同卷 rename/还原成功；原媒体不变。
- [x] 镜像、业务数据和其余容器保持，数据库完整性、三个 NAS 域名与原产品健康通过。
- [x] 根因/修复/限制/精确回退与复用规则落盘，不包含秘密或真实 SSH 值。

## 来源

`.trellis/spec/backend/recycle-contract.md`、`.trellis/spec/backend/runtime-contract.md`、`../12-11-recycle-write-fix/summary.md`、`../12-19-oci-native-latest/summary.md`；实现入口 `internal/app/recycle.go`、`recycle_paths.go`，部署 `compose.collection.yaml` 及 OCI 机器覆盖。

## 实际诊断与方案

`before.json` 确认应用为 `1000:1000`；漫画162条、采集视频15条使用 `/collection/complete`，其129个不同父目录均为同一账号所有、0700。3条上传视频在独立可写 `/uploads`。实际日志两次回收失败均为 `read-only file system`，无账号权限不匹配证据。

根因为 OCI `deploy/compose.host.yaml` 在最后覆盖把实际 host `collection/data/complete` 子挂载硬编码 `:ro`；仅设置环境变量不会越过这个覆盖。修复该行使用 `${COLLECTION_ACCESS_MODE:-ro}`，并仅在 OCI 私有 `.env` 显式启用 `COLLECTION_ACCESS_MODE=rw`。基础默认继续为只读，真实 complete bind路径保持，父 `/collection` 及其他只读根不变。配置修复不涉及产品代码或镜像重建。

验收在真实应用UID执行，全部父目录先只读检查权限，代表漫画/视频父目录使用唯一自有隐藏子目录验证文件及平铺漫画目录的同卷移动/还原与精确清理。不会调用生产回收API移动真实条目；最终真实用户操作仍由用户重试。

## 已完成证据

`apply-result.json` 与 `verification.json` 均 `passed=true`，业务比较全部保持，129个父目录可写、两组同卷移动/还原探针及状态根拒写验证通过；独立结论见 `review.md`。实际交付、复用规则、验收限制与下一步见 `summary.md`，精确回退见 `maintenance.md`。不修改并行任务的 `.trellis/.current-task`，不提交或归档。
