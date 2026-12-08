# Instabox 本地镜像维护脚本摘要

## 实际交付

仓库新增 `scripts/prune-instabox-images.sh`，使用文档在 `docs/instabox-deployment.md`；已安装到 Instabox 的 `/data/home/software/nas/scripts/prune-instabox-images.sh`。默认预览，显式 `--apply` 才调用 `docker image rm --no-prune`。未重启服务、未执行生产删除。当前 Trellis 状态是 `review`。

## 可复用决策与约束

- 用 `.Created` 比较镜像构建时间而非标签顺序或拉取时间，同一镜像 ID 的多个标签不当作多个版本。保留容器（含停止）、明确的当前 Compose 引用以及其他仓库仍需保留的共享 ID，不能用 `docker image prune -a` 代替。
- containerd 删除一个摘要可能连带移除同仓库的摘要，必须通过新鲜清单确认。悬空镜像删除前同时确认 Docker 的悬空筛选结果和实际标签/摘要数量。Docker 的引用检查与删除并非原子操作，应在没有其他 Docker 写操作的维护时段应用。
- 任何未受保护的旧镜像都可能是回滚副本；所需版本先导出。共享层决定最终可回收空间，清单的镜像大小不能直接当作回收量。

来源：`scripts/prune-instabox-images.sh`，`.trellis/spec/backend/engine-bootstrap-contract.md` 的 Instabox 节，[Docker 调研](research/docker-image-retention.md)。

## 验证证据与剩余事项

- 2026-12-08：本地 Bash 4.4.23 语法通过。WSL 上用 Docker CLI 替身验证 18 个场景，覆盖两种执行模式、创建时间排序和并列、标签与摘要、共享 ID、停止的容器、Compose 保护、悬空镜像、引用变化、清单错误和删除失败；另独立验证经典 Docker/容器存储的摘要处理差异。临时测试脚本在验证后删除。
- Instabox Docker 29.8.2：运行已安装脚本的只读预览，7 个仓库中仅 `nas-collection-worker:instabox-20261208-jmcomic-space` 被列为候选，当前 UAV 修复版及其余仓库保留。预览前后完整镜像清单摘要一致：`eaa57db8d2a90ee55c8e3cc8868c07325c45f846b4ed3735138a0f868dc6bc5a`。远端脚本 SHA-256：`ca792cdd84e4570c56b2a0664b1516907ad58124c488069923cde6d77be34b6e`。
- 真实删除和磁盘回收量不在本次验收内；操作方核对当时的预览后可显式应用。
