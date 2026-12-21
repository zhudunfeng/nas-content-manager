# 本地上传默认启用与前端开关复盘

2026-12-10；实现及本机验收完成，任务保留review。未提交、部署或归档。

## 实际交付

本地上传默认启用，原生提供数据根旁独立目录，Compose提供上传持久卷。管理员在“能力设置 → 本地上传”保存开关后立即生效且重启保留，覆盖CLI、Docker与桌面。关闭暂停上传写入和整理，保留确认片及原状态，重新启用可继续；已发布内容保持原权限读取。四类上传及大文件分片入口保留。详见[PRD](prd.md)、[验收](acceptance.md)和[用户说明](../../../../../docs/uploads.md)。

## 可复用决策

- 开关属于应用服务，独立于桌面宿主配置。CLI/Docker宿主表单的只读约束无需扩权。依据：[设计](research/design.md)、[能力设置契约](../../../../spec/backend/capability-settings-contract.md)。
- 前端保存优先于环境初始值；浏览器仅编辑布尔开关，根和容量仍由部署管理。偏好文件复用数据根租约，不增加schema迁移。默认独立根保留媒体/备份/获取目录的保护边界。依据：[上传契约](../../../../spec/backend/upload-contract.md)。
- 运行配置保持不可变，启用/就绪/原因独立发布；根成功打开后不更换并保持至请求和工作者退出。短提交锁同步最终事实，耗时正文与hash不持锁。依据：`internal/app/upload_{settings,runtime,store,process,receive}.go`及[复核](review-findings.md)。
- 保存结果未知时冻结完整意图，读取事实不当作写入回执。服务端回执绑定owner并有界32条，同请求重试只返回当前状态，避免恢复旧开关。依据：[前端契约](../../../../spec/frontend/app-contract.md)、`UploadSettingsCard.vue`与68项设置/44项页面验收。

长期规则已回写上述三个spec，未另建重复规范。

## 踩坑与约束

长hash即使不直接持设置锁，若持会话锁仍可能间接挡住关闭；现在耗时验证不持两者，最终按gate→session重取。旧worker的ctx必须在提交失败事实的同一gate内复核，否则off/on可能让被取消工作复活并误标失败。确认片撤销也须受开关保护。两项临时确定性测试各20轮通过并清源，见[复核报告](review-findings.md)。

关闭错误码须在状态/revision前统一判断为503。早期两处409失败证据保留，最终设置68项和原接口72项均通过。浏览器标题包含状态，可访问region需按标题前缀定位；全局label的列布局也需被开关行显式覆盖。见[验收修复记录](acceptance.md#发现与修复)。

设置文件Sync和Rename替换不代表所有文件系统掉电保证；数据库快照也不包含开关文件或上传媒体。关闭并不延长未完成任务保留期限，重新启用时仍按原策略对账。依据：[用户说明](../../../../../docs/uploads.md)、[上传契约](../../../../spec/backend/upload-contract.md)。

## 验证证据

统一最终CLI SHA256 `60ee1b89b95d0ab44bcc8af102df7a01023425cd79df2b8f82a805b607fb7962`：四类上传72项、设置6场景68项、Edge44项、核心56项通过。另最终桌面构建原宿主能力19项通过；Vue类型/生产构建、Go vet/test/build、Compose解析、脚本AST、Trellis上下文及私密记录检查通过。完整命令、实际产物身份、失败轮和边界见[验收](acceptance.md)，摘要及清理见[最终审计](verification/final-checks.json)。

本轮自有服务和浏览器已退出，数据库/媒体/自动上传根及桌面私密夹具已清理；保留精简证据、中文日志与布局截图。临时Go测试源已删除，永久保留集成验证入口`verify_upload_settings.py`和扩展后的浏览器验证器。

## 未完成与下一步

代码等待人工审阅和提交；随后按实际部署方式验证专属上传卷权限、升级后的保存优先级及备份策略。真实NAS/Linux/共享挂载、反代HTTPS、实体移动设备、实际磁盘不足、多GiB性能和掉电窗口尚未验收，race detector未运行。不以历史大视频性能或任务状态代替当前目标验收。

来源：当前任务[设计](research/design.md)、[独立复核](review-findings.md)、[验收与证据](acceptance.md)、`internal/app/upload_settings.go`、`web/src/components/UploadSettingsCard.vue`、`compose.yaml`、`compose.uploads.yaml`及上述spec。
