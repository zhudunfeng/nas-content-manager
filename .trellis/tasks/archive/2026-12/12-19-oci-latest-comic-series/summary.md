# NAS 最新漫集版本 OCI 发布交付

## 实际交付

- 按用户“上线最新nas版本”授权，将 `auto@0495ec61e4c6afa47849422a4df9c0c80dfa17ee` 的456个Git原始文件冻结，在OCI ARM64原机构建并发布。源摘要 `0409ce31e9dcadbcd482ef9ec18fc25a43dc8e5f4a019b11bfbbb790a6238480`，无工作树产品补丁。
- 已上线漫集、跨任务补章、章目录/版本、继续阅读及原阅读器上下章功能，并保留此前漫画预览与回收写权限修复。
- 仅重建NAS，其他13个容器ID、镜像、环境、挂载、端口与网络保持。父 `/collection` RO、子 `/collection/complete` RW保留。
- 生产数据库12→13成功、integrity ok、外键违反0。1用户、5库、192媒体条目、3来源、143采集任务、13上传、7上传文件、9分片和0回收记录的数量不变；账号/会话/个人状态/进度、媒体与任务身份、上传账本和来源配置等13组摘要保持。143个worker操作字节未变，worker镜像、二进制、实例与设置均保持。
- 本轮目标机观测UTC从 `2026-12-19T05:05:00` 到 `05:19:45`；证据保留实际目标机时间，不能据此改写会话提供的客户端日期上下文。

## 构建与候选证据

- [source-manifest.json](source-manifest.json)、[staging.json](staging.json)：456文件冻结，114个worker/helper闭包输入语义不变。唯一字节差异是历史桥接文件CRLF/LF；没有为此替换执行端。
- [build-progress.json](build-progress.json)：Vue类型/Vite、Go vet/test及NAS运行镜像三个阶段退出0，构建complete/passed均true。Go没有保留单元用例，go test主要证明编译；行为由实际服务回归证明。
- [candidate-result.json](candidate-result.json)：实际OCI镜像提取的NAS与原worker，在无网络容器通过漫集79、目录差异27、上传schema16项，共122项。隔离协议上游和生成图片不代表真实站点下载。
- 生产数据库的在线只读SQLite backup副本由实际候选程序迁移12→13；41张旧表完整行摘要均保持，仅新增comic_series/comic_task_chapters/comic_chapter_items三表，完整性与外键通过。副本未挂载真实媒体、令牌或访问网络。
- [preflight.json](preflight.json)：精确SQL、13组业务摘要、143终态操作及原容器保持通过，切换前磁盘余量约27.7GB。

## 生产验收与备份

- [rollout-result.json](rollout-result.json)：目标NAS正常退出、一致备份、42个必要源码发布及NAS-only切换通过，`requiresReadOnlyReview=false`，未触发恢复。
- NAS镜像 `nas-content-manager:oci-comic-series-0409ce31`，实际ID `sha256:e6e1041684efcb4d6fcbf9bdaf31ad7661ede76660e262e3c8c97c24724fd048`；二进制SHA256 `1ccbb5e309ceeaefa61d1908e3e96e348b0ea17b6476d1b932e580f0dce109b6`。
- [verification.json](verification.json)：nas/nas1/nas2三个入口均正常CA/SNI源站与公网HTTPS，Cloudflare身份、健康、源站首页与候选匹配；每域名8个首页和重点动态JS/CSS资源源站/公网字节匹配，Origin合计142项通过。匿名采集/回收/上传/漫集接口401，MoviePilot200、n8n readiness200及四种注册保护路径401。
- 数据库备份SHA256 `db29e7d73c9180a529d276637f9f186aac45e1ed64054d9fb34a22e22a1df870`；完整私有备份、原配置与源码仅留服务器 `/opt/nas-content-manager/.runtime/deploy/oci-comic-series/release/`。执行及恢复边界见[runbook](deploy/runbook.md)。

## 可复用决策与踩坑

- schema升级后不能直接使用旧程序回退。失败先确认NAS停止/PID0，再从静止副本确认schema；仅schema12可恢复旧镜像，schema13保留已验收兼容候选。诊断失败不允许降级，另行尝试当前受限配置恢复可用性，绝不自动回写旧数据库。上线前独立审查发现并关闭了原先先读schema再停进程的竞态，见[review.md](review.md)。长期规则已回写runtime合同新增场景。
- 初始暂存把CRLF差异误判闭包变化，发生在构建/生产变更前；按旧冻结源实际SHA及规范化字节核对后继续，不覆盖原暂存材料。
- 候选收集器最初读取通用result.json，但漫集报告名实际为comic-series-result.json；下一步又发现目录差异报告没有artifact字段。已保留原始成功套件报告，用已核对只读二进制、执行命令及前后摘要绑定继续，没有重写产品或重复跑已通过套件。其他两套件含artifact摘要并逐项匹配。
- 本地最初远程库存脚本命名inspect.py，遮蔽Python标准库导致启动前报错；已改名inventory.py。运维临时脚本同样应避免标准库名称。
- 旧双服务验收模板不能直接复用于单服务：worker不在新构建images映射，必须从已核对的现有容器获取。问题在上线前独立检查中修复。

## 限制与下一步

- 本轮未登录生产账号、创建生产会话、发起真实漫画采集、移动媒体或清理Docker卷。没有验证实际站点新下载、历史漫画可回填比例、实际硬件浏览器切章或全部懒加载依赖图；候选API和生产重点资源验收范围分别记录。
- 未演练故障回退，不声称备份包含所有媒体文件。备份用于受控恢复，不能自动丢弃发布后写入。
- 该提交此前本地完整账号早期EOF/半关闭分支有Windows WinError10054限制，见漫画分集实现任务summary；本轮未改相关HTTP代码，也未把原限制宣称修复。
- 本次请求完成，无待部署步骤。用户刷新原三个NAS域名即可使用；代码提交、归档及新的真实采集验收不在本轮范围。保持 `.trellis/.current-task` 指向并行漫画实现任务，没有提交Git或归档。

来源：本任务各JSON、[独立检查](review.md)、`.trellis/tasks/archive/2026-12/12-19-comic-series-plan/summary.md`、`.trellis/spec/backend/runtime-contract.md` 与 `.trellis/spec/backend/comic-series-contract.md`。
