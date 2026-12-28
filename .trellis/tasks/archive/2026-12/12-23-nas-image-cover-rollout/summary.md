# ADUN003 NAS 图片封面修复上线

- OCI ARM64 原机构建 `nas-content-manager:image-cover-2b0a173df74d`，基于前次已上线的冻结源码，仅覆盖 `internal/app/cache.go`、`internal/app/image_preview.go`、`web/src/App.vue`。`stage.json` 记录范围，`candidate.json` 记录实际上线镜像及 83 项隔离断言，覆盖真实上传、HEIF、原件、鉴权和可用/不可用缓存。真实浏览器回归见 `../12-23-local-image-cover/browser.json`。
- `rollout.json`：只替换 NAS 主容器，其他 14 个容器未重建或重启。SQLite 在线快照通过完整性核验；仍为 schema 13，原有 4 条外键异常集合未变。数据卷 UUID、直接绑定和采集完成目录写权限均保持，采集执行端及引擎助手可用。回退程序与 Compose 时保留当前业务数据。
- `public.json`：三个 NAS 域名 HTTPS 源站及公网健康 200，匿名封面与设置返回 401，每域实际交付的 46 个静态资源与运行镜像一致；VS Code 和 n8n 检查正常。首次公网脚本比较 Docker 短/长容器 ID 时停止，改用 inspect 完整 ID 后重新通过。未登录生产账号或触碰用户图片；已登录账户可直接刷新查看已上传图片。
- `cleanup.json`：仅删除被替换且不再被任何容器或有效 Compose 引用的旧 NAS 主镜像，Docker 中现有 15 个镜像均有引用。旧镜像私有归档和摘要已核验，恢复时先执行 `docker load -i /mnt/data/nas_data/image-rollback/auto-b3770beb22e4.tar`（通过 `ssh instabox`）。主机 Python 没有 `hashlib.file_digest`，校验使用流式 SHA-256 后再执行删除。
