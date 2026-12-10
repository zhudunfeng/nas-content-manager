# 编写 Instabox Docker 本地镜像保留脚本

## 目标

在 Instabox 部署根 `/data/home/software/nas` 提供 Bash 维护脚本，按镜像仓库保留最新版本并清理其余无占用版本。此任务交付脚本、文档和预览验证，实际清理需操作方显式执行。

## 需求与验收

- [x] 同仓库按 Docker 镜像创建时间排序，完整 ID 去重；同一镜像的标签别名不算多个版本，支持仅有摘要的镜像。
- [x] 允许清理无名悬空镜像，但保护所有运行中及已停止容器使用的镜像、当前 Compose 声明的镜像，以及其他仓库仍需保留的共享镜像。
- [x] 默认只读预览；仅 `--apply` 执行计划。每次删除前复核引用、当前 Compose 和容器保护，禁用强制删除和父镜像递归删除。
- [x] 只访问 Instabox 本地 Docker，不清理容器、卷、网络、构建缓存或远程仓库；无法安全读取元数据时停止。
- [x] 在隔离 Docker 替身中验证预览、应用、引用变化和失败路径；在真实 Instabox 上验证预览，不执行真实删除。

## 实现

- `scripts/prune-instabox-images.sh`：盘点镜像和部署引用，输出中文保留与删除计划。
- `docs/instabox-deployment.md`：记录预览、应用用法及回滚镜像取舍。
- 相关约定：`.trellis/spec/backend/engine-bootstrap-contract.md`。
- [Docker 命令、标签与摘要调研](research/docker-image-retention.md)。
