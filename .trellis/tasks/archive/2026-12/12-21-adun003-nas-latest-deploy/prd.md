# 部署 auto 分支最新 NAS 修改至 ADUN003

## 目标与授权

用户要求“上线最新nas修改”，沿用已授权 OCI 原机 Docker Compose 构建部署方式。冻结当前 auto 的完整 Git 提交和工作区业务修改（如有），仅更新变化的自有服务，保留现有数据和公网域名。

## 已知信息

- 当前 HEAD 为 `8606076`；最近业务修改 `edcc52b` 取消图片、漫画散图及 CBZ 上传阶段的正文解码和像素数量限制，保留签名、格式、大小与归档结构边界。
- 上轮清理仅保留当前部署镜像；历史任务中的旧回滚镜像可能已不存在。本轮只能使用重新核实存在的当前镜像作为回退基线。
- 连接入口统一为 `ssh instabox`，真实连接信息仅在忽略的 `.trellis/local/instabox-connection.md`。
- 数据直接绑定 `/mnt/data/nas_data/{collection,data,uploads}`；写入前核对 `/mnt/data` UUID `d57e6611-b8e4-4ed7-afbf-cdb5e07195c5`。

## 实施要求

1. OCI 查询和远端身份核实、检查磁盘及现有容器状态，私有配置只在服务器保存。
2. 通过精确 Git blob 冻结源码并保存摘要、逐文件清单；在 OCI 独立目录构建 ARM64 镜像，执行 Go 和前端检查。
3. 比较 worker/helper 依赖闭包与实际镜像/二进制；无变化时仅更新 NAS。
4. 使用无网络、无生产数据挂载的隔离环境运行最新上传设置与上传生命周期验证器，并验证候选数据库兼容。
5. 切换前保留当前镜像、私有配置与一致 SQLite 快照；保持源文件发布集合可追踪和可回退；同 schema 失败恢复源码/配置/镜像，不自动覆盖业务数据库。
6. 仅重建本次目标服务；保持其他服务身份、环境、挂载、网络与端口；保留 Caddy 域名规则。

## 验收标准

- [x] 构建终态成功，原机 ARM64 镜像、提交、源码摘要及二进制摘要一致。
- [x] 最新设置与生命周期验证通过，隔离数据库完整性与版本兼容通过；原设置验收器过期schema断言仅在隔离副本适配，既有外键异常按下述严格基线保持。
- [x] 生产健康、44个前端资产、公网 HTTPS 及匿名访问边界验证通过。
- [x] 用户/会话/阅读进度等持久状态保持，worker 实际能力可用，其余14个服务未重建或重启。
- [x] `summary.md` 记录实际结果、限制、首次失败和独立重试、回退方法及来源；无Git提交或自动归档。

## 范围外

本次不更新第三方产品、不清理镜像或构建缓存、不重启 Docker/实例、不重新迁移数据、不创建真实下载或生产媒体上传。

## 已验证的部署前诊断与处理决策

- 原版上传设置验收器存在 schema12 硬编码，而现有生产及候选均 schema13。保留原样失败，只在隔离挂载副本精确适配该预期；设置 78 项和原样生命周期 66 项已通过，冻结源码不变。
- 一致数据库副本及生产只读事务均证明，部署前已有 4 条外键违规，涉及 `comic_chapter_items`、`jobs`，数据库 integrity_check 为 ok。本次不修删业务记录；以完整既有违规行集合的固定摘要为基线，在候选副本、切换前、停机备份及切换后要求完全相等，拒绝新增或变化。不能报告外键零违规。来源：`foreign-keys-before.json`、`sqlite-diagnosis-4.json`；完整诊断仅留服务器私有目录。
- 公网首页会按浏览器 User-Agent 被 Cloudflare 注入 Analytics beacon，原始字节不能直接与镜像 HTML 比较。保存原始摘要，只剥离已观测的精确 beacon 格式后逐字比较；源站 HTML 和所有其它静态文件仍须原字节相同。原始失败与解释见 `public-before.json`、`public-before-html-diagnosis-2.json`；修正的检查基线 `public-before-normalized.json` 通过。

## 参考

- `.trellis/spec/backend/runtime-contract.md` OCI 更新契约。
- `.trellis/tasks/archive/2026-12/12-14-upload-image-pixel-limit/summary.md` 当前上传变更与既有本地验收。
- `.trellis/tasks/12-19-adun003-docker-image-cleanup/summary.md` 清理后基线。
- `research/deployment-path.md` 本轮部署脚本研究。
