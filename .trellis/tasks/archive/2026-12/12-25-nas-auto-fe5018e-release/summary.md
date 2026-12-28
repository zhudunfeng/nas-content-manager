# ADUN003：NAS auto 5e9bfd1 生产发布

- OCI 原生 ARM64 构建并部署本地 `auto` 的 `5e9bfd13da1ac976210250f9b0b9d26038e47873`。核对远端 `auto` 为该提交的祖先 `dd456ed48e974ff7f846678d22b915e2bf4361df`。490 个构建文件与冻结归档一致；提交中的三个 AAC 文件经逐字节比对与上一轮线上热修一致。未提交或推送额外产品改动。来源：[源码冻结](source-manifest.json)、[镜像构建](build.json)。
- 三个实际镜像均通过 Go 构建及 `go vet` / `go test`，主服务前端类型检查和构建通过。实际服务二进制在无外网候选中通过三路服务日志配置 11 项断言，生产库快照在新旧 NAS 上均可启动，schema 14、四条既有外键异常和受保护行保持。UAV 离线集成 137 项通过；失败 TS 只读回放验证 AAC 恢复、其他站点拒绝、缺尾拒绝及正常视频四个场景。没有发起生产采集任务。来源：[候选验收](candidate.json)。
- 首次预检发现一个仍在运行的采集任务，未停机。用户取消后确认执行端闲置，才执行切换。只重建 NAS、采集执行端和引擎助手；另外 12 个容器的镜像、启动时间和运行边界保持。数据盘继续直接绑定，保持 487 条采集操作、助手状态库、上传/下载/日志设置；新下载说明与源码 66 项文案一致。来源：[首次闸门](rollout-first-preflight.json)、[生产切换](rollout.json)。
- 首次公网验收发现 `favicon.svg` 不可被容器非 root 账号读取：冻结暂存目录的私有掩码改变了 Vite 直接复制的文件权限。恢复正确模式后重建主镜像 `nas-content-manager:auto-5e9bfd13da1a-assets`，二进制和全部 49 个静态文件字节与先前镜像相同；隔离和生产的 favicon 均验证 200，只替换 NAS 主容器。来源：[资源权限修复](asset-fix.json)。
- 主域及两个别名的源站/公网健康均为 HTTP 200；每域 49 个前端文件均匹配，匿名日志配置、日志记录、上传设置及媒体封面均为 401。code-server 和 n8n 检查正常。未对生产认证账号执行业务任务。来源：[公网验收](public.json)。
- 盘上归档核验上一生产镜像后移除 6 个无引用的历史、初次构建及中间镜像；余下 15 个 Docker 镜像均被当前部署引用。回退归档 `/mnt/data/nas_data/image-rollback/before-auto-5e9bfd13da1a.tar` 保留原镜像标签，须先 `docker image load` 后再使用原配置回退。来源：[镜像清理](cleanup.json)。
- 实际恢复证据位于经 `ssh instabox` 访问的 `/opt/nas-content-manager/.runtime/deploy/nas-auto-fe5018e/`。回退用原镜像和原 Compose、保持生产当前数据库写入；停机库快照不自动覆盖后续数据。复用约束见 [OCI 发布](../../../../spec/backend/runtime-contract.md) 与 [存储守护](../../../../spec/backend/oci-storage-contract.md)。
