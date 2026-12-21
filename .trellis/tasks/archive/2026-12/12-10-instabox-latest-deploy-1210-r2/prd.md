# 最新修改部署到 Instabox

## 目标与授权

用户于 2026-12-10 要求将当前项目最新修改部署到 Instabox。发布来源为提交 `17f6084`，包含 UAV/JMComic 来源级私网授权、浏览器分片下载、JMComic 页数预算、本地上传代码和剧集管理。连接统一使用 `ssh instabox`；真实连接值仅从忽略的 `.trellis/local/instabox-connection.md` 解析，不进入发布包。

## 部署范围

- 新冻结源码、锁文件安装前端、严格类型检查与生产构建，重新编译 Linux/amd64 主应用、助手和采集执行端。
- 对比运行时 Dockerfile 和四份插件依赖锁；一致时复用已验证运行层，避免系统盘基础层解包不足。记录有效 Dockerfile、基础镜像身份及发布摘要。
- 保留 `/data/home/software/nas` 下账号、会话、媒体、源配置、任务、独立组件和环境参数。不替用户切换来源私网授权；本地上传遵循默认关闭的专属卷启用契约。
- 对生产数据库一致性副本先做 schema10→12 隔离迁移，验证旧表和受保护个人状态，再停自有服务、备份并更新三个服务。
- 使用当前公网入口核验健康、初始化状态、当前静态资源全量摘要和来源边界；核验插件能力、助手及原组件连接，记录有证据支持的目标环境范围。
- 不新增生产下载、不重试旧任务，不自动提交或归档。回退涉及 schema 降级时必须恢复切换前数据库，并说明上线后写入风险。

## 验收清单

- [x] 冻结源码和三个程序具有明确提交及 SHA256；Go vet/test 和 Vue 类型/生产构建通过。
- [x] Docker 配方及依赖锁对比通过，新镜像构建完成。
- [x] 生产副本迁移到 schema12，完整性、外键、原表数量及个人状态摘要通过。
- [x] 切换前一致性数据库、原数据/源码/私有配置及旧镜像身份已备份。
- [x] 三个服务运行且主应用健康；原组件身份、挂载、端口、私有配置和任务保留。
- [x] 公网健康、当前入口全部资产摘要及来源边界验证通过。
- [x] 保存验收、回退说明、边界及可复用部署要点，私有连接审计通过。

## 参考

- `docs/instabox-deployment.md`
- `.trellis/spec/backend/plugin-private-network-contract.md`
- `.trellis/spec/backend/upload-contract.md`
- `.trellis/spec/backend/video-series-contract.md`
- `.trellis/spec/backend/backup-contract.md`
- `.trellis/spec/guides/private-connection-records-guide.md`
- `.trellis/tasks/archive/2026-12/12-10-video-series/acceptance.md`
