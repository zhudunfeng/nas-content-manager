# 五项能力与自动化交付验证

日期：2026-12-02（Asia/Shanghai）。分支 `security`，基线提交 `e5247ec5a453a12bc8710840e651c0b6bf79b4a2`，本任务修改尚未提交。全部命令从仓库经 `python -B scripts/project_env.py -- ...` 运行，缓存、临时数据和浏览器进程继承项目 `.runtime/` 环境。

## 实际交付

| 用户选择 | 交付行为与主要来源 |
| --- | --- |
| 统一能力设置 | `CapabilitySettings.vue`、`internal/app/capability.go`、`internal/desktop/capability_config.go`：管理员统一查看实际配置、能力和检测；原生桌面支持私密保存及明确应用，CLI/部署所有权如实只读，已保存、已生效、被覆盖、待应用和运行时就绪分开。秘密不回显，未知写入保留原修订、UUID、参数和应用选择。 |
| 记住入库目标 | `CollectionTargetFields.vue`、`AddDownloadDialog.vue`、`automation_targets.go`：按账号/来源/模式/类型持久记忆；读取建议校验实际路径，手选不会被迟到建议覆盖，既有任务继续冻结目标。首次建库及复用已有下载库均绑定实际编号；删库不恢复旧建库授权。 |
| 统一“需要处理” | `AttentionCenter.vue`、`automation_attention.go`：持久去重、已知悉、原实体跳转、修复恢复和同因复发重开；完整权威事实读取失败时保留旧记录，不伪造解决。关联下载、收集和扫描任务避免重复报告。 |
| 订阅模板 | `CollectionSubscriptionDialog.vue`、`collection_rules.go`、`collection_bt.go`：SxxExx单集模板、可折叠高级规则、真实候选试运行和明确自动授权。首次基线、季包、多集、同集多发行、规则重叠和实际文件季集不符分别说明；唯一同季集文件才可自动选集。 |
| 外部成品自动入库 | `AutoImportCenter.vue`、`automation_import.go`：明确外部来源和授权完成目录后，至少两次成功且清单稳定的观察复用原只读登记任务和实际扫描覆盖。持久去重/恢复、根身份钉住、目标失效阻塞及授权代际隔离。默认60秒、默认不补抓历史成品，原文件不移动。 |

接线为 `internal/app/server.go` 的生命周期、接口和类型化桌面桥。schema8只增四张STRICT业务表，保留历史定义；当前快照检查21张核心表，离线账号维护显式支持5/6/7/8且拒绝9。用户说明见 `docs/automation.md`，接口见 `docs/api.md`，长期规则见 `.trellis/spec/backend/automation-contract.md`、`capability-settings-contract.md` 和 `.trellis/spec/frontend/app-contract.md`。

## 已执行的验证

| 验证 | 实际结果与证据 |
| --- | --- |
| 自动化完整专项 | 53项通过，`.runtime/verify/automation-20261202T012303778453Z-8d9555/result.json`；真实schema7→8、偏好/CAS/实际窄库、稳定观察/重启去重/重新授权、待处理恢复、模板歧义/实际选集、RSS复用库绑定及删库、快照与离线维护。该轮先于最后目标归一化，产物SHA为 `005e379e4c4ab6e78c502a8be4153fc9cf1dabf2b417c10fa10c6108d94b5239`。 |
| 最终受影响回归 | 6项通过，`.runtime/verify/automation-20261202T012647036409Z-49948e/result.json`，`scenario=direct-bt`：真实迁移、首次建库绑定、直接BT接受即归一化已有库、冻结同库实际入库与删库失效。该产物SHA与下列最终nas.exe完全一致；不将定向模式冒充完整专项。 |
| 原生能力设置 | 最终桌面程序19项通过，`.runtime/verify/capabilities 中文-20261202-091847-7a2db5/result.json`。真实Windows桌面进程、私密落盘、来源优先级、CAS/幂等、失败原子性、响应后真实重启、完整进程重启恢复；qB/Torznab为受控协议服务。 |
| 五项网页 | 最终程序51项通过＝真实应用/浏览器46＋受控界面3＋产物身份2，`.runtime/verify/automation-browser-acceptance/result.json`、`assertions.json`。真实CLI检测、保存模板与候选解释、网页授权映射→稳定观察→实际条目、目标建议、真实目录离线→知悉→跳转→修复恢复、viewer页面/API拒绝。还实际验证共享浏览器跨标签页退出关闭管理表单，切换为成员后旧页面不恢复私有状态。四宽度375/768/1024/1440、双主题、Tab和Escape；无未处理页面异常。 |
| 下载最终回归 | 最终程序42项通过，`.runtime/verify/automation-downloads-final/result.json`，Windows引擎路径、五媒体实际扫描/原字节、选文件/发布门禁、响应丢失对账、重启去重与移除保留原文件。受控qB协议，不证明真实Peer传输。 |
| 采集链 | 27项通过，`.runtime/verify/automation-collection-01/result.json`，真实应用+worker、只读登记/复制、RSS、受控qB、实际扫描覆盖、原文只读及重启。 |
| 家庭权限/历史迁移 | 329项通过，`.runtime/verify/automation-family-01/result.json`，真正schema6→8、成员ACL/个人状态隔离、快照及当前多用户离线找回。 |
| 备份存储 | 18项通过，`.runtime/verify/automation-backup-store-01/result.json`，真正schema5→8、原列/序列/外键、未来版本/冲突拒绝和进程身份。 |
| 快照HTTP | 38项通过，`.runtime/verify/automation-backup-01/result.json`，当前schema8结构核验、事务一致性、慢流租约、正常退出和重启。 |
| 基础媒体 | 52项通过，`.runtime/verify/automation-core-02/run-manifest.json`：本机真实FFmpeg/ffprobe、五媒体、鉴权、状态、快照和5GiB稀疏HTTP偏移；不将稀疏文件当大视频解码/吞吐证据。 |
| 静态和构建 | 最终生产源码 `go vet ./...`、`go test ./...` 和Windows `nas` / `nas-desktop` / `nas-collection-worker` 构建均退出0。Go最终无测试源，`go test`只计编译；执行过的临时行为测试见两个实现报告，完成后已删除源码。前端严格类型和Vite构建退出0；全部修改Go文件gofmt列表为空；41个验证脚本AST、`git diff --check` 及Trellis上下文13条implement/12条check通过。 |

最终稳定Windows构建位于 `.runtime/verify/automation-normalized-artifacts/`；最终网页资产集合SHA-256为 `05b83056b7c2a0989596cfbfa4b80abee3908f719667f90cd6274b142eb4e644`。浏览器启动前复制独立网页目录，验证结束再次核对程序及网页身份不变。截图 `automation-browser-final/auto-import-375-dark.png` 与 `auto-import-1440-light.png` 已实际查看，表单留白、长路径换行与焦点呈现正常；补充账号切换的acceptance轮沿用相同网页并再次保存相应截图。精确生产源码、验证器和七份构建摘要见该目录的 `artifact-identity.json`。旧 `.runtime/verify/automation-delivery-artifacts/` 原样保留，避免覆盖既有证据。

| 最终入口 | SHA-256 |
| --- | --- |
| nas.exe | `48b84e6f6d0144002cfe6da51b2ab67b4f30a85602c97a245f23c807ee142eef` |
| nas-desktop.exe | `8b21db84a20969a35e28790174bd70140339580531ec1a7a37df18ef9b6596a1` |
| nas-collection-worker.exe | `92b32fdeae608719596a06cbb179dbc8265b16ef9cf9cfd91a7c77f00c826dc8` |

采集、家庭、备份和基础媒体回归在最后几项目标绑定/单集歧义修复前执行；其结果保持各自记录的产物身份。能力19项、网页51项、下载42项及自动化53项均在最后一处 `libraryId>0 => createLibrary=false` 归一化之前通过，后续前端与能力源码未变；最后修正以同SHA主程序的6项受影响回归验收，不冒充整套相同产物重跑。重复运行不累加成更大的测试总数。

最终源码另通过Linux amd64/arm64主服务和worker共四份交叉构建，采用包装器内子进程环境副本设置 `GOOS/GOARCH/CGO_ENABLED`，不修改全局环境；仅证明编译，不证明Linux运行。首次辅助Python子进程未找到仅在PowerShell配置中的Go命令，改为仓库 `.tools/go/bin/go.exe` 绝对路径后四项构建退出0。

## 修复与失败记录

- 真实浏览器03/04轮发现普通获取入口不读取偏好：Vue可选Boolean属性在缺省时转为false。显式 `withDefaults(...,{preferenceEnabled:true})` 修复；最终网页从真实API带入已验证库。长期规则已写前端spec。
- 代码交叉复核修复四条边界：映射授权代际、register实际子目录校验、原下载请求/搜种别名/RSS真实目标绑定（含复用已有库）、省略第二个E的多集简写。来源见 `research/final-backend-review.md` 和后端实施记录。
- 最后修正接受时已解析到真实库的偏好：验证目标后统一清除创建授权，避免“已有编号＋新建选中”的矛盾状态。直接BT接受、实际入库及删库失效已在独立6项回归中执行；未扩大或放宽原请求归属CAS。
- 浏览器01轮误把 `matched` 当自动可获取数量，验证器已按原DTO的关键词命中数量核验，安全原因继续逐候选严格检查。02轮发现停用/人工规则未解释单集门禁，已补服务端原因。05轮最后成员场景给严格创建用户接口误传仅编辑支持的 `disabled`，修正夹具后06轮48项、最终49项和增加账号切换的acceptance轮51项通过；保持API拒绝未知字段的原契约。
- 自动化专项一次在36项后失败：验证器在首个自动订阅完成前保存另一条停用订阅，同一目标偏好合法变成后来请求。旧任务的CAS正确保留后来的选择。后续又验证了跨来源已接受季集的历史去重；最终将停用模板试运行放在独立来源且位于获取之前，并明确历史补抓授权，消除两个场景依赖。保留原失败报告，不改生产规则或降低断言。详情见 `research/automation-implementation.md`。
- 原生能力中间一次重启受并发重建共享 `web/dist` 影响，验证器已为实例复制网页；最终19项通过。core01缺少显式FFmpeg参数而blocked，core02指定本机工具后通过52项。所有失败/blocked记录保留，不计入通过。

## 边界与下一步

本次使用真实Windows回环HTTP、Edge、本机文件系统和独立应用/桌面进程。RSS、qB和Torznab为自有协议夹具，三项未知响应/字段补丁为网页呈现夹具；均不能证明真实公网站点、Peer传输或外部生产服务可用。稳定大小/mtime是明确成品目录的启发式校验，不能证明任意生产者关闭了文件；需由外部服务约定完成后入目录，且不替代媒体库本身的扫描范围。

Linux/Docker/ARM执行、实体NAS挂载/权限/升级、实际外部服务、普通用户干净Windows安装、网络/磁盘故障和长期负载仍需相应目标环境验收。本任务不新增通知渠道或备份调度，没有更改用户安装目录。父子任务生命周期保留review供查看源码和证据，不自动提交或归档。
