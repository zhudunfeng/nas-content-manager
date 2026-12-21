# ADUN003 NAS 数据迁移与后续部署兼容

## 目标与已授权范围

用户要求把 `/opt/nas-content-manager/{collection,data,uploads}` 迁移为 `/mnt/data/nas_data/{collection,data,uploads}`，原位置建立软链接；随后明确要求评估并修改后续部署，优先比较软链接与直接使用新宿主路径。决定以**容器直接绑定新数据位置，原路径软链接作为运维兼容入口**实施，容器内部路径、应用配置和业务身份保持。

## 已知事实

- 数据卷 UUID `d57e6611-b8e4-4ed7-afbf-cdb5e07195c5`，ext4 读写，约 98 GiB 可用；OCI 精确卷附加和实例身份已刷新核对。
- 源 collection 约 6.165 GB、data 约 14 MB、uploads 约 31 MB。三个源均为原系统盘真实目录，目标根已存在但为空。
- 当前受影响仅 `nas-nas-1` 和 `nas-nas-collection-worker-1`。其他 12 个容器的绑定不涉及目标子树，保留身份和启动时间。
- 主应用 collection 根只读、complete 子树可写、令牌只读；worker 状态和令牌可写。维持该边界，不递归 chown。
- SSH 使用 `ssh instabox` 和本地私有记录；不导出真实连接值或凭据正文。不切换当前其他任务指针，不提交、不归档。

## 方案与要求

1. 先保存原容器/挂载/文件系统、Compose 有效配置指纹和数据基线；预同步保留权限、属主、硬链接、ACL、xattr。
2. 检查真实任务/操作状态，停止 NAS 和 worker 并确认进程退出，再最终增量同步。停机前不把活动 WAL 拷贝当一致性备份。
3. 静止时校验整个三目录内容与元数据、SQLite 完整性/外键和业务摘要；仅匹配本轮精确源/目标允许切换。
4. 原源目录改名为本轮独立回退副本，原位置创建绝对软链接；验收前不删除旧数据，不移动其他目录。
5. 新增维护中的 OCI 存储 Compose 覆盖，显式绑定新 data/uploads/collection 子树，长语法禁止自动创建不存在的源目录；镜像和容器内部路径不因本轮改变。
6. 提供可重复的部署前存储检查和 OCI 部署入口，核对精确挂载点 UUID、源路径/软链、权限及有效 Compose 绑定，不打包运行数据或凭据；部署包不得覆盖运行数据目录。
7. 实际生产部署启用该覆盖和安全启动依赖；Docker 自动恢复会绕过手工 Compose，因此须为宿主启动配置真实数据盘依赖和身份检查，保留其他服务当前运行，不重启实例或 Docker。
8. 仅重建受影响服务以切换到显式新绑定；其余 12 个容器不重建、不重启。
9. 切换后验证实际宿主源、容器设备/路径、读写边界、账号/库/任务/进度/上传及worker身份、HTTPS与原服务；不开生产登录会话、不新增下载、不移动用户媒体作测试。

## 验收

- [x] 精确数据盘、充足空间和受影响服务范围确认（inventory、probe）。
- [x] 迁移前停止所有写入方，最终同步与完整校验通过（quiesce-final，28,906对象身份计划校验）。
- [x] 三个源软链接指向对应新目录，原回退副本保留（cutover、verify）。
- [x] 一致数据库和私密配置/worker身份保持，原权限保持（identity-dry/apply、verify、acceptance-retry3）。
- [x] 两服务直接绑定新数据位置，完整有效配置只变化预期宿主源；其他 12 容器保持（stage-final、verify）。
- [x] 部署前检查与启动挂载依赖已安装并实测当前路径，未挂载时拒绝部署有隔离验证（review、acceptance-retry3）。
- [x] 后续部署文档及源码打包排除规则更新，必要本地验证通过（stage-final、review；本地收尾见completion-check）。
- [x] HTTPS/健康和Origin等相关验收通过，未重启/未登录边界记录（最终acceptance-retry3，早期失败保留）。
- [x] 隐私扫描、独立复核、回退说明及实际完成总结保留（privacy-check、completion-check、review、summary）。

## 范围与风险

不迁移 engines、media、Docker daemon 数据、n8n 或其他命名卷；不格式化数据盘、不扩大卷容量、不自动恢复历史数据库。保留旧目录意味着暂时不释放原系统盘空间，后续清理需单独明确决定。数据盘不可用时，依赖它的启动应失败而非运行空库；宿主 Docker 全局启动依赖可能影响其他容器的下次启动，实施前明确记录并验证，当前不重启daemon。

## 追加授权：实例正常重启验收

用户在迁移完成后明确授权“可重启实例”。本追加阶段允许正常重启一次，不执行强制断电、重建容器、清空数据或模拟断盘。先记录同一实例的 boot ID、全部容器基线及当前终态任务，验证 iSCSI、fstab 与 Docker 数据盘依赖，再调度正常 reboot。重连后必须 boot ID 变化，数据盘由自动登录和挂载恢复，全部原容器身份/镜像/设置保持并自动运行，七处直接绑定和业务物理身份、HTTPS继续正确。若未自动恢复，先分析实际失败，不把手动恢复记为自动启动成功。当前任务指针保持其他任务不变。

- [x] 重启前实例、存储、无活动任务与全部容器基线检查通过（reboot-preflight-retry）。
- [x] 正常重启已执行一次且确认新 boot ID（reboot-reboot、reboot-verify-attempt3）。
- [x] iSCSI与数据盘自动恢复，Docker启动检查按依赖成功，全部原容器恢复（reboot-verify-attempt3）。
- [x] 重启后真实绑定、业务记录、上传回收身份及公网验收通过，保留原未重启阶段证据（reboot-acceptance、summary）。

## 资料

`inventory.json`、`research/deployment-impact.md`、`.trellis/spec/backend/oci-storage-contract.md`、`.trellis/spec/backend/backup-contract.md`。前轮数据盘验收来源 `.trellis/tasks/archive/2026-12/12-19-adun003-data-volume/`。
