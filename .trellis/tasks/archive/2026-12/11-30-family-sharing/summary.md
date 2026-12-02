# 家庭共享交付总结

归档补记（2026-12-02）：用户已明确要求全部归档；原状态与父子关系见[本批快照](../12-02-all-tasks-archive/research/pre-archive-inventory.json)，更新后的待办见[全项目总结](../../ARCHIVE-SUMMARY.md)。以下为原实施时点记录，其中“未提交/未归档”不表示本次操作结果；归档不扩大历史验收范围。

日期：2026-11-30（Asia/Shanghai）。任务由in_progress推进至review；没有提交、归档、替换用户安装或改变前一任务状态。此状态不替代实现和验收证据。

## 实际交付

- 多用户和`admin/viewer`：管理员在设置的家庭共享区创建/编辑/停用/恢复账号、重置密码；无公开注册。只读成员保留本人改密、会话管理和消费能力，不能管理库、任务、采集、下载器、系统或备份。来源：`internal/app/family.go`、`family_store.go`、`sharing_access.go`，`web/src/components/FamilySharing.vue`、`App.vue`。
- 按库显式授权：管理员隐含全库权限，成员默认零权限；列表、计数、搜索、统计、详情、原始/衍生资源及HEAD/Range均在服务端限制。成员DTO不暴露挂载路径。来源：`internal/app/items.go`、`libraries.go`、`server.go`、`cache.go`、`media.go`、`readers.go`。
- 收藏/标签/进度按实际用户隔离，撤权不能绕过原子写授权。旧阅读器、异步请求、跨标签页和迟到退出结果不污染新会话；公开绑定头与真实Cookie冲突拒绝且无副作用。来源：`items.go`、`sharing_access.go`、`web/src/session.ts`、`api.ts`、`ReaderDialog.vue`、`epub-safety.ts`。
- schema7保留原ID、hash、修订、Cookie会话和个人状态，移除历史单账号限制并增加授权表；快照17张核心表，离线显式支持5/6/7，当前只重置主管理员且保留其他用户。来源：`family_schema.go`、`store.go`、`backup_verify.go`、`account_offline_store.go`。
- 账号、API、Windows及验证文档同步，长期契约落盘；新增可复用家庭HTTP/浏览器回归，按要求删除临时单测源码。来源：`docs/accounts.md`、`docs/api.md`、`docs/verification.md`、`scripts/verify_family.py`、`verify_family_browser.py`。

## 可复用决策与原因

1. 角色准入默认拒绝，并与实时SQL库授权并用。隐藏按钮不足以保护管理GET和资源直链；个人写使用授权`INSERT SELECT ... ON CONFLICT`避免预检到写入之间撤权。长期规则：[家庭共享契约](../../../../spec/backend/family-sharing-contract.md)。
2. 管理写在短事务重新核对真实管理员会话，目标使用修订CAS；bcrypt不占事务。资料/权限/角色/启停/密码更新递增修订并撤销目标所有旧会话。409和结果未知只刷新事实，不自动重放。来源：`family_store.go`、`FamilySharing.vue`及家庭契约。
3. 共享Cookie之外增加公开页身份绑定，防止旧标签页/keepalive落到新登录账号；它不能授予身份。配合内存代次、Abort和随机跨标签事件，业务状态不写浏览器持久存储。长期规则：[前端契约](../../../../spec/frontend/app-contract.md)和家庭契约。
4. 主管理员ID1不可停用/降级，保持离线恢复确定性；成员默认空授权，未来新增库不自动分享。个人偏好与业务状态分开，主题/字号仍是设备偏好。来源：`info.md`、家庭/账号契约。
5. 版本支持显式列举，不随head常量自动扩展；真实历史夹具必须冻结DDL，不把当前库改user_version伪装迁移。来源：`scripts/verify_schema.py`、`verify_account_offline.py`，[账号](../../../../spec/backend/account-contract.md)和[备份](../../../../spec/backend/backup-contract.md)契约。

## 踩坑与约束

- SQLite须专用连接在BEGIN前关闭FK；先建新表复制、删旧表、再重命名，不能先重命名旧users使子表外键改指。提交前检查FK，每条失败路径恢复并确认FK。3项临时行为测试和329项真实回归覆盖。来源：`family_schema.go`、`research/identity.md`、`research/quality.md`。
- schema7引入users自增序列；迁移断言应逐原业务列/原序列保留并精确检查新增项，不能笼统忽略内部表。来源：`research/regression.md`、`verify_backup_store.py`。
- 请求代次须覆盖logout调用者catch，API层抛Abort还不够；旧失败结果也不能清新会话。来源：`research/quality.md`、`App.vue`、`verify_family_browser.py/late_logout`。
- 视口更新后首帧可能仍报告旧几何；浏览器验收先等实际绘制，不放松溢出阈值。首页同一内容可在继续阅读和最近添加同时显示，授权断言应限定目标内容区。来源：`research/final-validation.md`和保留的v3/v4失败。
- 已准入流可继续完成；撤权不能收回已下载字节。目标NAS执行/吞吐不由Windows协议样例或交叉构建推断。来源：家庭契约与最终验证记录。

## 验证证据

- 同一最终Windows程序后端四组554项通过：家庭329、账号在线/离线169、备份存储18、备份38；另core44。精确命令、产物摘要和结果路径见[回归报告](research/regression.md)及[最终验证](research/final-validation.md)。
- 最终同一前端与后端完成家庭浏览器80项、账号浏览器138项；区分真实业务71/122、受控界面7/14、资产各2。四宽度双主题、真实跨账号/跨标签、秘密及清理检查；截图已查看。受控迟到响应不冒充后端业务成功。
- Go vet/test/gofmt、Vue类型/构建、37个Python AST、Trellis上下文和diff检查通过；空Go套件仅计编译，另3项临时行为测试通过后清源码。Linux amd64/arm64仅交叉构建。独立复查见[质量记录](research/quality.md)。
- 历史失败与较早产物结果全部保留，不计入最终通过数；详细边界见最终验证。

## 未完成事项与下一步

已完成本次四项能力与本机验收。真实NAS/Linux/Docker/ARM运行、实际挂载ACL、规模/性能、磁盘故障、干净Windows普通用户及正式部署升级待相应环境补验。后续使用长期集成脚本和目标基线执行，不以review状态代替验收。邀请/公开注册/SSO、游客分享、文件级ACL、家长分级未纳入本次范围。
