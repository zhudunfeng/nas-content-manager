# 自动化四项修复的最终交叉复核

检查日期：2026-12-02。范围仅为主代理要求的四条生产调用链；本轮不修改生产代码，不重复执行整套集成验证，不提交或归档。以下状态基于当前未提交共享源码，不能替代主代理对最终产物的回归结果。

## 1. 自动入库授权代际隔离：已闭合

- `internal/app/automation_api.go:218`：每次明确保存映射生成新的 `AuthorizationID`；更新使用原 `revision` 条件并检查受影响行数，无法覆盖同时发生的首次库绑定。
- `internal/app/automation_models.go:91`：授权身份只放内部 `importMappingRecord`；公开接口返回 `m.ImportMapping`，不会将内部身份作为可写字段。
- `internal/app/automation_import.go:195`、`internal/app/collection_store.go:42`：接受任务时把当前授权身份冻结到 `plan.mappingAuthorization`。
- `internal/app/automation_import.go:88`、`:117`：首次库绑定和读取共享已绑定目标均要求任务授权身份非空且等于当前映射的身份，并核对目录与类型。旧已接受任务可继续自己的冻结建库意图，但无法读取或回写新授权映射的库。
- 旧 `restoreImportMappingLibrary` 历史恢复查询已移除；不会从旧观察任务反推当前新授权的目标。
- `internal/app/collection_import.go:99`、`:124`：现有任务建库与映射冻结仍在同一短事务内；后续发现状态保存保留修订CAS，不覆盖事务已推进的映射。

## 2. register按真实子目录记住目标：已闭合

- `internal/app/collection_preview.go:439`、`:455`、`:464`：只读登记取预览私有 `LocalPath` 为 `t.FinalPath`，入队前校验及接受后记忆均使用这个实际目录；已有窄目录库不会再被来源宽根误拒绝。
- `internal/app/automation_targets.go:148`：实际目录仅负责本次目标兼容校验；根身份另通过无预览的 `identityRoot` 保存。之后带 `previewId` 读取建议时仍能验证实际子目录，来源根变化也能使偏好失效。
- 原请求重放在 `collectionCreateTask` 的早返回路径结束，不重复保存偏好，不覆盖之后的选择。
- 现有可复用回归入口：`scripts/verify_automation.py:182` 的已有窄库接受场景。

## 3. BT、搜种别名与RSS目标绑定：已闭合

- `internal/app/automation_targets.go:248`：`bindDownloadTargetPreferences` 在下载库绑定或复用确认的同一事务内查询原下载add请求、搜种add别名、关联collection任务请求和冻结的订阅偏好请求。仅将仍为 `libraryId=0`、媒体类型相同的偏好绑定实际库并清除 `createLibrary`；UPDATE保留完整key、原 `last_request_id` 和原body比较，之后的新选择不会被旧任务覆盖。查询先关闭游标再更新，兼容单数据库连接。
- `internal/app/collection_bt.go:246`、`internal/app/collection_store.go:43`：自动RSS任务冻结 `subscription-ID-revision` 为 `targetPreferenceRequest`，与保存订阅时记忆偏好的原编号一致。
- `internal/app/download_import.go:223`：真正首次建库分支在提交事务前执行该绑定，失败会回滚。
- `internal/app/download_import.go:175`、`:186`：此前复用已有库的早返回漏点已由后端所有者修复。当前 `d.LibraryID!=nil` 分支在短事务内重新查询库的类型和实际目录，核验后调用同一条件绑定助手，再提交事务并返回。首次授权复用其他下载创建的现有库时，原RSS偏好也获得真实编号；删库后保留原编号并失效，不会继续携带首次建库授权。
- `scripts/verify_automation.py:369`、`:386`、`:389` 已新增真实HTTP回归：新RSS订阅明确首次建库，实际命中已有受管下载库，断言下载和偏好绑定相同真实编号、取消创建授权，再删除库并断言偏好失效。当前最近已完成运行尚未抵达该场景，不把新增断言存在视为执行通过。

## 4. 省略第二个E的多集简写：已闭合

- `internal/app/collection_rules.go:13`：多集检测已覆盖 `S01E01&02`、`S01E01,02`、`S01E01/02` 及带第二个E的对应形式。
- `internal/app/collection_rules.go:40`：季集提取先检查多集，再提取命名捕获，因此模板允许非数字终止也不会把这些题名当作一个确定单集；实际文件季集核对复用同一提取函数。
- 现有可复用回归入口：`scripts/verify_automation.py:325` 创建三种省略E发行，`:334` 校验试运行显示范围歧义。仍需由最终整套回归证明实际执行结果。

## 本轮验证状态

- 四条指定生产调用链均已按当前源码复核闭合；本轮仅更新本审查文档，没有修改生产代码。
- 当前源码重跑 `python -B scripts/project_env.py -- go vet ./internal/app ./internal/desktop` 通过；`python -B scripts/project_env.py -- go test ./internal/app ./internal/desktop` 编译检查通过，两包均显示 `[no test files]`，不将其描述为新增行为用例通过。
- 实际读取 `.runtime/verify/automation-browser-06/result.json`：48项通过，其中44项真实浏览器断言、3项界面受控响应、1项产物身份。二进制SHA256为 `d18abf6cfafe3d559c0ef7eab825f55c73817336658cf8da461906b53fe3d8c5`，前端汇总SHA256为 `05b83056b7c2a0989596cfbfa4b80abee3908f719667f90cd6274b142eb4e644`。该浏览器产物早于最后一处后端修复，不代替最新后端产物回归。
- 实际读取 `.runtime/verify/automation-20261202T011742461421Z-bbfe00/result.json`：`passed=false`、已记录36项断言，最后一项为“订阅：范围与同季多发行没有派发BT获取”；后续自动订阅实际入库及RSS复用已有库断言没有完成记录。二进制SHA256为 `005e379e4c4ab6e78c502a8be4153fc9cf1dabf2b417c10fa10c6108d94b5239`。本文件不据此推断具体失败原因；最终回归由主代理与后端所有者继续核实。
- 浏览器第05轮的最后失败来自验证器向创建用户接口传入不支持的 `disabled` 字段；第06轮按实际创建及修改接口验证并通过，不能把第05轮记录误读成产品权限边界失效。

## 能力设置源码冻结及证据

- 本轮未修改 `internal/app/capability.go`、`internal/desktop/**` 或 `scripts/verify_capabilities.py`；后续生产修复由对应所有者和主代理处理。
- 当前 `internal/app/capability.go` SHA256：`2e08209015f7bdb4bb143aa0a8c3c203cbc4406f58b950e5aded18729430b8be`。
- 当前 `internal/desktop/capability_config.go` SHA256：`7ce6b7ccb120a59d58467244b69b2a046c287e9ecfe059163ae57ec59953b10b`。
- `internal/desktop/capability_temporary_test.go` 确认不存在；`rg --files internal scripts -g '*temporary*' -g '*_test.go'` 未找到遗留临时测试源。
- 能力设置既有行为证据为 `.runtime/verify/capabilities 中文-20261202-090117-0df8ea/result.json` 的19项通过；此前 `go vet ./internal/app ./internal/desktop` 与编译检查通过。详见 [能力设置后端交付与验证](capability-settings-backend.md)。本轮仅作源码复核，不把此前结果冒充最终全仓产物的检查结果。

## 主代理补充的最终执行证据

以下为交叉复核之后的实际报告，不改写上文当时未通过的记录：

- 自动化完整专项53项通过：`.runtime/verify/automation-20261202T012303778453Z-8d9555/result.json`；已实际执行RSS已有库绑定/删除、多集简写等末尾场景。此前失败来自验证夹具影响同key偏好和跨来源季集历史，修复见 `automation-implementation.md`。
- 最后接受目标归一化后，6项direct-bt定向回归通过：`.runtime/verify/automation-20261202T012647036409Z-49948e/result.json`。已读真实库统一 `createLibrary=false`，首次/复用实际入库及删库失效执行通过；主程序SHA `48b84e6f6d0144002cfe6da51b2ab67b4f30a85602c97a245f23c807ee142eef` 与最终重建一致。
- 网页51项通过：`.runtime/verify/automation-browser-acceptance/result.json`，46项真实应用/浏览器、3项受控界面、2项身份断言；原生桌面19项：`.runtime/verify/capabilities 中文-20261202-091847-7a2db5/result.json`；下载42项：`.runtime/verify/automation-downloads-final/result.json`。这三轮先于最后目标归一化，未冒称完整重跑。
- 最终源码全仓Go vet/包编译、Windows三入口及Linux amd64/arm64主服务/worker构建通过；Linux仅为交叉编译。最终产物及范围统一见 `final-validation.md`。
