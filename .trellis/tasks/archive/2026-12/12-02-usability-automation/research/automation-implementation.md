# 后端交付与验证记录

本记录只覆盖 automation 实施代理负责的后端与专项脚本。整体能力设置、前端、桌面桥、最终产物和总验收由父任务汇总；未提交或归档任务。

## 实际交付

- 新增 `internal/app/automation_models.go`、`automation_schema.go`、`automation_targets.go`、`automation_attention.go`、`automation_import.go`、`automation_api.go`，提供管理员目标偏好、持久待处理和显式成品映射 API。
- `internal/app/store.go` 增量迁移至 schema8，四个 STRICT 持久表保存偏好、事项、映射和文件观察。`backup_verify.go` 验证真实表及必要列，`account_offline_store.go` 显式支持 schema5/6/7/8；历史迁移不改写。
- 修改 `collection_store.go`、`collection_preview.go`、`collection_import.go`、`collection_bt.go`、`collection_api.go`、`collection_rules.go`、`download_import.go`，使已接受计划、真实库绑定和订阅季集门禁沿用原任务/下载/扫描流程。
- 新增可复跑隔离集成脚本 `scripts/verify_automation.py`。使用受控回环 RSS/qB、真实应用 HTTP/SQLite/本地文件，保留 owned-process 与随机静态就绪挑战。

## 可复用决策

1. 偏好来源根签名与本次预览路径分开；具体子目录用来校验已有窄目录库，来源根用来识别授权变化。历史请求重放不改变后来默认值。
2. collection 建库与原请求偏好绑定同事务；接受后保存偏好也补读原任务真实库，覆盖任务先完成建库的相邻窗口。
3. 下载偏好按原 add 请求、collection 原请求和订阅修订请求关联；首次创建与复用已有受管库两条分支都在库确认事务内绑定真实 ID。仅更新仍属于原 `last_request_id` 且未绑定的偏好，不覆盖后来选择。
   对接受时已解析到非零真实库的偏好，统一归一化 `createLibrary=false`；前端下一次提交不能再次得到矛盾的首次建库授权。
4. 映射每次显式保存产生新的内部授权身份，冻结到 collection plan；只有同代任务能继承/反向绑定当前映射目标。历史任务不得把旧库覆盖到新建库授权上。映射配置 CAS 必须先确认确实更新一行，才能清理旧观察。
5. 已绑定目标删除后保留原编号并阻塞；重新建库必须由新显式授权发起。授权根和规范化目录一起固定，`media-N` 重排不能扩大原授权。
6. 待处理是底层事实的完整投影：稳定身份去重，知悉不等于解决，事实消失才解决，同因复发清除旧知悉。
7. 外部普通文件独立观察，漫画同目录直接图片聚合。至少两次完整成功观察并达到5–86400秒稳定窗口，最多64映射/每映射10000观察；不额外增加下载器或扫描器。
8. 自动订阅冻结题名季集，实际唯一媒体文件仍必须相同季集。季包、范围、多个发行、多规则和多媒体保留人工处理；停用/review 试运行也先解释具体歧义，再显示执行状态。

## 验证命令与证据

所有本地命令均通过 `python -B scripts/project_env.py -- ...`，缓存与临时文件限定在仓库 `.runtime/`。

```powershell
python -B scripts/project_env.py -- .tools/go/bin/gofmt.exe -w internal/app/download_import.go internal/app/automation_targets.go
python -B scripts/project_env.py -- go build -o .runtime/verify-automation-backend.exe ./cmd/nas
python -B scripts/project_env.py -- python -B scripts/verify_automation.py --binary .runtime/verify-automation-backend.exe
python -B scripts/project_env.py -- python -B scripts/verify_automation.py --binary .runtime/verify-automation-backend.exe --scenario direct-bt
python -B scripts/project_env.py -- go vet ./internal/app
python -B scripts/project_env.py -- go test ./internal/app
```

- 最后生产代码在已有真实ID偏好归一化后构建成功，专项产物 SHA256：`48b84e6f6d0144002cfe6da51b2ab67b4f30a85602c97a245f23c807ee142eef`。
- 最后 `go vet ./internal/app` 成功；`go test ./internal/app` 编译成功，仓库无常驻单测源。
- 既有后端变更 `git diff --check` 成功，只有工作区 LF→CRLF 提示。
- 扩大专项完整通过53项：`.runtime/verify/automation-20261202T012303778453Z-8d9555/result.json`，产物 SHA256 为 `005e379e4c4ab6e78c502a8be4153fc9cf1dabf2b417c10fa10c6108d94b5239`。覆盖真实迁移、目标路径/类型/CAS/重放/删除、稳定观察/漫画聚合/重启/重授权/根编号变化、待处理修复与复发、viewer/匿名/跨站、自动订阅实际单集门禁和真实目标绑定、已有下载库复用及删库失效、直接BT首次绑定、真实快照表/列拒绝、schema8离线改密与四域逐行保留。该证据先于最后真实ID偏好归一化，不冒称与最新产物相同。
- 最后归一化只影响已知真实目标偏好，`--scenario direct-bt` 在全新隔离实例通过6项：`.runtime/verify/automation-20261202T012647036409Z-49948e/result.json`，artifact SHA256 与最新产物 `48b84e6f6d0144002cfe6da51b2ab67b4f30a85602c97a245f23c807ee142eef` 一致。覆盖真实7→8迁移、直接BT首次绑定、接受即归一化已有库、同库实际扫描入库与删除失效。该模式在 result 的 `scenario` 与 `controlledRSS=false` 明确范围，不能被当成完整专项。
- 临时 `internal/app/automation_boundary_generated_test.go` 曾验证旧授权不能继承/绑定新目标、同代绑定，以及 SxxExx 多集标记矩阵，执行成功后已按用户要求删除。
- 早期 `.runtime/verify/automation-20261202T011126495397Z-96b1ac/result.json` 的失败是夹具重新授权时未设置 `includeExisting=true`，正确产品行为建立了新基线。脚本现已明确选择补抓，保留旧失败证据，不修改旧结果。
- `.runtime/verify/automation-20261202T011742461421Z-bbfe00/result.json` 在36项后失败：夹具在原自动订阅入库前保存了另一个同来源、同模式、同类型的停用人工订阅，当前偏好的 `last_request_id` 已转到新订阅修订，原任务的冻结计划仍属于旧订阅。按原请求归属 CAS 保留新默认值才是正确行为，不能放宽绑定来满足错误断言。
- `.runtime/verify/automation-20261202T012057573770Z-a624bb/result.json` 已通过原自动订阅真实ID绑定，随后停用模板解释断言失败：独立来源仍会受已有同题名季集的跨来源获取历史抑制。最终夹具把独立review来源预览安排在全部获取之前，明确补抓历史，并保持所有原业务断言；失败证据均保留。

## 限制与下一步

- 稳定观察仅是明确成品目录的 size/mtime 启发式，不证明任意外部生产者已经关闭文件；也不改变其他人工媒体库独立扫描的可见范围。
- 假 qB 的媒体字节用于协议、实际扫描和 Range 读取证据，不代表可解码视频，也不代表真实 qB 版本的安全能力。
- 未连接真实 NAS、真实外部下载/媒体服务；真实设备吞吐、外部部署和生产者完成目录约定仍需环境验收。
- 父任务负责把本记录中的长期约束写回 `.trellis/spec/backend/automation-contract.md`、collection/download/backup/account 对应契约，并把最终专项产物与总验收产物区分记录。

## Bug Analysis: 订阅集成夹具共享状态

### 1. Root Cause Category

- E — 隐式假设；D — 组合场景覆盖缺口。夹具默认以为另一订阅不影响原目标偏好，另一来源不受全局季集历史影响，均与真实契约不同。

### 2. Why Fixes Failed

1. 先把停用模板移到入库后：消除了默认值覆盖，但新历史又合法抑制唯一媒体说明。
2. 再隔离来源：消除了来源偏好覆盖，仍需考虑 `collectionTakenEpisodes` 的全局题名季集历史。
3. 最终同时约束来源与时间：独立review来源在获取前预览；原自动订阅绑定随后独立检查。

### 3. Prevention Mechanisms

| 优先级 | 机制 | 实际动作 | 状态 |
| --- | --- | --- | --- |
| P0 | 测试覆盖 | 保留默认值归属、原请求绑定、停用说明和跨来源历史契约，调整夹具状态顺序 | 已完成 |
| P0 | 契约 | `.trellis/spec/guides/cross-layer-thinking-guide.md` 增加状态型夹具的配置归属与共享历史隔离规则 | 已完成 |
| P1 | 证据 | 不覆盖失败 result，记录每次失败事实与后续最终产物 | 已完成 |

### 4. Systematic Expansion

- 类似场景包括映射重新授权建立新基线、历史重试不能覆盖后来默认值，以及跨来源季集去重。
- 无需放宽生产CAS、关闭全局去重或新增专用生产开关；夹具必须准确表达不同场景的授权与历史先后。
- 模板同步目录 `src/templates/markdown/spec` 和 `packages/cli/src/templates` 在此业务仓库均不存在；本次没有修改 `.trellis/scripts/`。按用户要求不自动提交。

### 5. Knowledge Capture

- 已更新跨层指南，具体生产约束仍由现有 automation/collection spec 承载。

## 来源

- 需求与分工：`../prd.md`、`../info.md`。
- 初始路径/持久化分析：`persistence-and-import-design.md`。
- 可执行实现：上述 `internal/app` 文件和 `scripts/verify_automation.py`。
- 长期契约：`.trellis/spec/backend/runtime-contract.md`、`collection-contract.md`、`download-contract.md`、`backup-storage-contract.md`、`account-contract.md`、`family-sharing-contract.md`、`automation-contract.md`。
