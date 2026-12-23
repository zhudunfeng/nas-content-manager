# ADUN003 本地上传入口上线

- 从已运行的 `nas-content-manager:image-preview-7cdc7957d0e0` 冻结源码，只合并 `App.vue` 与 `LocalUploadCenter.vue` 的上传反馈改动，未发布 `auto` 分支的其他待上线功能。`staging.json`、`build.json` 保存基线、变更摘要和 OCI ARM64 构建镜像身份。
- `candidate.json`：31 项隔离断言覆盖上传入库、HEIF 预览、原件下载、鉴权和无上传独立资源。`candidate-browser.json`：直接采用候选镜像资产，验证点击或键盘即时打开、十秒超时重试、关闭重开与四种宽度的双主题，共 12 项。没有向生产创建测试账号或写入媒体。
- `rollout.json`：通过 Compose 仅重建 NAS 主容器；14 个其他容器保留。数据盘直接绑定不变，SQLite 快照通过完整性检查，记录 4 条已存在的外键异常。`public.json`：三个 NAS 域名的 HTTPS、健康、匿名鉴权和每域 42 个静态文件与运行容器一致，VS Code 与 n8n 公网正常。
- `cleanup-plan.json` / `cleanup.json`：公网验收后，按用户要求无强制删除 7 个未引用旧 NAS 和构建镜像，从 22 个仅保留实际部署引用的 15 个。清理没有创建或重启容器，没有改动数据卷、网络或构建缓存。
- 可复用决策：以生产镜像对应的源码为底，只合并目标提交之外的明确工作区差异；将浏览器验收绑定到实际候选产物。发布公网页面和运行镜像核对完成前，保留上一个镜像用于快速回退。清理后如需重回旧版，须先用保留的源码重新构建，不再有直接切换的旧镜像标签。私有材料在 `ssh instabox` 的 `/opt/nas-content-manager/.runtime/deploy/upload-button-prod/`，参见 `.trellis/spec/backend/runtime-contract.md`。
