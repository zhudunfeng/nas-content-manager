# Research: 验证入口的调用方与持续维护边界

- Query: 精简 scripts/ 验证脚本时，哪些入口被 CI、发布、有效文档与其他验证器持续依赖，哪些重复执行可以直接消除？
- Scope: internal
- Date: 2026-12-11
- Task: `.trellis/tasks/archive/2026-12/12-11-validation-scripts-slim`（父代理明确指定的新任务；研究开始时 `.trellis/.current-task` 仍指向旧任务，因此没有向旧任务写入）。

## Findings

### Files found

| File path | Description |
| --- | --- |
| `.github/workflows/cross-platform.yml` | 唯一发现的项目构建 CI，调用 Go 检查、发布构建、发布边界自检 |
| `web/package.json` | `build` 已包含 `typecheck`，是可直接消除重复检查的依据 |
| `scripts/verify_baseline.py` | 九个领域的选择性编排、进程所有权、结果可信性与目标档案检查 |
| `scripts/verify_baseline_selftest.py` | 编排自身的真实进程、超时、路径、日志与账号覆盖门禁自检 |
| `scripts/verify_release.py` | 实际归档校验器及独立材料边界自检；依赖 yt-dlp 验证夹具 |
| `scripts/verify_schema.py` | 多个领域导入的历史迁移夹具模块，没有独立 CLI |
| `README.md` | 日常质量命令与基本集成验证入口 |
| `docs/baseline.md` | 本机选择性基线、领域脚本参数、副作用与目标待验解释 |
| `docs/verification.md` | 历史执行记录，不能把既有历史断言和源摘要批量改成新入口执行结果 |
| `.trellis/spec/backend/baseline-contract.md` | 明确要求保留独立验证器、选择受影响领域、区别实测与夹具 |
| `.trellis/spec/frontend/index.md` | 当前重复要求单独 typecheck 与 build |

### 已确认的重复执行

1. `web/package.json:9` 的 `build` 为 `npm run typecheck && vite build`。以下活跃说明同时要求 `typecheck` 然后 `build`，会重复执行同一个 Vue/TypeScript 检查：
   - `README.md:226`–`227`；
   - `docs/baseline.md:11`–`12`；
   - `.trellis/spec/frontend/index.md:31`。
   可直接删去这些流程中独立的 `typecheck` 命令，并说明 `build` 包含严格检查。保留 `npm run typecheck` 这个独立命令以供仅类型检查时使用，不需要修改 `web/package.json`。
2. `.github/workflows/cross-platform.yml:71` 已注明类型检查由 build 内的 vue-tsc 执行，没有这项重复。`scripts/release.py:301` 执行一次 npm build；`scripts/dev.ps1:24` 同样只执行 build。
3. `verify_baseline.py:717` 明确拒绝重复的 cases 名称；`main` 遍历选定项时每个只调度一次。没有发现 baseline 本身无条件连跑所有领域或同一 case 两遍。日常同时执行领域脚本与包含该领域的 baseline 才会重复，应由入口说明统一选择一个。
4. Go `vet`、`test` 与产品 `build` 有不同输出和检查目的，不能只因存在编译工作交集就删去。没有保留单测时 `go test` 仅是包编译证据，原文档已多次如实披露；不应把其空套件当行为覆盖。

### CI 与发布所需入口

- `.github/workflows/cross-platform.yml:69`–`70`：Go vet/test。
- `.github/workflows/cross-platform.yml:75`：`release.py --development-without-tools`，内部自行构建网页及目标程序。
- `.github/workflows/cross-platform.yml:78`：唯一直接 CI verifier 为 `verify_release.py --self-test`。
- `verify_release.py:336` 导入 `verify_ytdlp_runtime` 检查导入不改变控制台编码；`:339` 逐个运行其 `--help`；`:524` 导入其 `fixture_materials` 供发布自检材料生成。
- `verify_jmcomic_runtime.py:25` 导入 `verify_release.verify`，运行时交叉检查和发布检查存在反向依赖。
- 因而 `verify_ytdlp_runtime.py`、`verify_release.py` 不能直接整文件删除；若合并 CLI，应先迁移 fixture 帮助函数及改写上述消费者。
- 发布归档核验对持久归档的流式摘要/结构检查，与运行时 manifest 探针、运行时启动真实性检查不能互相替代。

### Baseline 当前实际覆盖与边界

`verify_baseline.py:37`–`46` 定义：

| Case | Script | 额外入口行为 |
| --- | --- | --- |
| core | verify.py | 自有服务就绪后传 base-url/root；要求 FFmpeg/ffprobe |
| account | verify_account.py | 固定 `--offline`，完整账号覆盖门禁 |
| downloads | verify_downloads.py | 真实隔离应用与 qB 受控协议 |
| search | verify_torrent_search.py | 真实隔离应用与 Torznab/qB 受控协议 |
| engines | verify_engine_bootstrap.py | 隔离接入协议 |
| external | verify_external.py | 固定 `--workflow` |
| components | verify_components.py | 会编译临时私密协议桥；路径长度有限 |
| collection | verify_collection.py | 还要求 worker |
| release | verify_release.py | 固定 `--self-test`；不要求主程序 |

`verify_baseline.py:580`–`625` 统一分派并核对退出、结果存在、`passed`、正数断言；`:627`–`638` 对账号进一步验证在线/离线真实覆盖。`:662`–`695` 的目标档案校验只证明模板结构，M1/M2/M3 始终待验。

`verify_baseline_selftest.py:194` 会调用 baseline 公共 CLI 反例（不是重复正常业务验证）；`:224` 故意验证缺构建；`:282`、`:293` 使用真实后代进程测试超时及正常完成的整树回收。这些是编排安全与证据完整性回归，不能当作普通业务检查的冗余。

### 共享模块与依赖不能按 verify 前缀删除

- `verify_schema.py:15` 为当前 schema 常量，`:18` 起是历史数据库工厂；无 main。`verify.py`、account、offline、backup、automation、collection、JMComic、UAV 等十余入口导入，属于必要夹具支持。
- `verify_baseline` 的 `OwnedProcess`、`WindowsJob`、`new_run_root`、脱敏、原子 JSON 等也被大量领域脚本导入。若只想删除编排 CLI，仍需迁移其公共能力，改名本身不会减少执行次数。
- account 与 offline 互相通过惰性导入复用 Harness 和维护能力；backup/store、automation、family、uploads、albums 也直接依赖它们。
- JMComic 基础 Harness 被 advanced、space、page_budget、browser、search_batch 等复用；UAV 基础 Harness 被 full、progress、resume、browser、search_batch 复用。
- `verify_collection_delete_ui.py` 没有导入其他 verify 模块，但 CLI 明确要求 `verify_collection --serve` 创建的 `.runtime/verify` 根（`:193`），其任务响应为注入样例；删除它会丢失确认/CAS/错误/响应式这类独立 UI 覆盖，除非把对应场景迁入 `verify_collection_browser.py`。

### 现行消费者同步表

| 内容领域 | 有效消费者与来源位置 | 精简注意事项 |
| --- | --- | --- |
| 最小基线与领域调用矩阵 | `docs/baseline.md:3,13,23,26,29,32,36,49-60,82` | 独立领域入口与 baseline 选其一；更新参数和目录后同步表格 |
| 基础媒体 | `README.md:108,235,241,253` | verify.py 包含媒体生成、真实服务验证，不能只保留 prepare |
| 项目环境 | `docs/project-build-environment.md:7,26,90` | 通配 verify*.py 说明及发布/重建夹具入口 |
| 下载与收集 | `docs/downloads.md:160`、`docs/collection.md:148` | 保留真实应用和协议样例的证据区别 |
| 账号与家庭 | `docs/accounts.md:98-100`、`.trellis/spec/backend/account-contract.md:104,112,114` | offline 并入 account 后不得再连跑两次；browser 是额外 UI 覆盖 |
| 发布 | `docs/release.md:146,148`、`.trellis/spec/backend/cross-platform-contract.md:89,169,173,174` | 发布真实归档、自检、桌面实跑的边界不同 |
| 公网同源 | `docs/instabox-deployment.md:105`、`.trellis/spec/backend/runtime-contract.md:86` | verify_origin.py 针对已部署代理；真实空请求不创建账号，独立于 core 本机 origin |
| JMComic | `docs/jmcomic.md:84`、`.trellis/spec/backend/jmcomic-contract.md:264,276,284,295,300` | advanced/bridge/browser 各有独立覆盖，删除必须迁移 |
| 运行时/桌面 | `.trellis/spec/backend/jmcomic-windows-contract.md:250,253,261`、`uav-windows-contract.md:170` | Windows 运行时引导/生命周期不同于纯 metadata 校验 |
| UAV | `.trellis/spec/backend/uav-contract.md:225,228-233`、`uav-access-contract.md:115-117`、`.trellis/spec/frontend/app-contract.md:238-239` | full 验证会话/线路，progress 验证真实下载进度，不能因同 Harness 认为重复全套 |
| 备份 | `.trellis/spec/backend/backup-contract.md:67`、`backup-storage-contract.md:63` | 快照与 schema 迁移存储独立 |
| 上传 | `.trellis/spec/backend/upload-contract.md:71-74` | 大于4GiB实际逐字节上传/下载有高成本，仅显式选择；不并入日常回归 |
| 剧集 | `.trellis/spec/backend/video-series-contract.md:58-59` | API 与真实浏览器结束自动播放的证明不同 |
| 回收/相册/播放器 | `docs/recycle-bin.md:38`、`recycle-contract.md:52`、`media-album-contract.md:56-57`、frontend `video-playback-contract.md:57` | UI 与 API 独立，必要场景迁移后方可删入口 |

### 可行收敛方案

1. **最少代码变动**：删掉 README、baseline 文档、frontend spec 中重复 typecheck；为日常入口明确“最小 core + 受影响领域，领域独立脚本与 baseline 二选一”；保留当前独立覆盖脚本。优点是低风险，缺点是根目录脚本数量不减少。
2. **按领域合并 CLI 并保留独立场景**：将 JMComic space/page_budget 等专项 Harness 并入基础入口的显式 case 选择，UAV resume/progress/full 等同理；任务删除 UI 场景并入 collection browser。每次只初始化一个必要 Harness，显式选择场景，避免默认全跑；修改消费者、支持模块依赖和源身份记录。优点是入口减少且不丢回归，代价是较大改动和需要真实定向验证。
3. **删除覆盖而不迁移**：只保留 core/release 并删除所有专业验证器会丢账号、ACL、上传、任务恢复等不可替代证据，与当前基线与领域 spec 冲突；不符合“仅保留必要的”的证据要求。

这次需求更适合在方案1的直接去重之外，按 inventory 研究确认“已被其他场景覆盖”的少量专项入口实施方案2。仅仅移动到 tests/ 或增加一层总入口不能自动减少检查次数。

### Meaningful acceptance

- 对变动 Python 做 AST、import/依赖闭包检查，确保删文件后保留调用方可导入；不要运行所有重型浏览器/下载/大文件验证来证明目录清理。
- 检查活跃文档、spec、CI 的 `verify_*.py` 引用都指向现存文件或新的明确入口；历史 docs/verification 和归档任务引用只作为历史来源保留。
- 如果改 baseline 选择/执行逻辑，运行其保留的真实编排自检；重复 cases 必须被拒绝或规范化，不得重复调度。
- 如果改 release/import 帮助函数，运行 CI 所用 release self-test，确认真实归档入口的帮助参数有效。
- 如果合并专业场景，实际执行被迁移场景及未受影响基础入口的必要证明，记录各场景真实断言；不能只做 source string assertion。
- 前端源码没有变化时无需为删除文档中的重复 typecheck 再跑 typecheck+build；若要求工程质量 gate，执行一次 npm build 即已包含 typecheck。

### External references

- 无。研究完全依据当前仓库，不涉及外部最佳实践或工具版本选择。

### Related specs

- `.trellis/spec/backend/baseline-contract.md` — 选择性编排、独立入口、真实证据、进程所有权。
- `.trellis/spec/backend/index.md` — 基础质量检查与保留集成 harness。
- `.trellis/spec/frontend/index.md` — 需要同步去掉重复 typecheck 的长期要求。
- `.trellis/spec/backend/cross-platform-contract.md` — 发布、runtime 与桌面验证边界。

## Caveats / Not Found

- 未执行业务、浏览器、目标 NAS、发布构建；以上均为代码和调用关系研究，不是验收通过声明。
- 没有发现 package.json 中通过脚本连跑所有 verify 的配置；CI 只直接调用 release verifier。
- 低文档引用数量不等于脚本过时；如 uploads_large、page_budget、resume 具有独立实际运行场景。
- 本报告没有穷举所有断言等价性；脚本删除最终依据应结合另一个 inventory 研究的覆盖映射。
- 没有读取私有连接记录，没有写入真实 SSH 主机、端口或用户名。
