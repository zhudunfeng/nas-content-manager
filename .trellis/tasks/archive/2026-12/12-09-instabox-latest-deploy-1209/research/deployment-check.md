# 发布脚本独立质量审查

日期：2026-12-09。依据本任务 PRD、`check.jsonl`、Trellis 质量/收尾技能、受限系统盘升级契约和 schema10 合集契约进行审查。审查只读本地发布输入，未连接远端、修改业务代码或执行切换；仅写入本报告。

## Findings (fixed)

未发现需要修复的确定问题，未修改发布或业务源码。

## Findings (not fixed)

无未解决的审查发现。以下为验收边界，不作为失败项：

- `deploy.py rollback` 恢复切换前数据库及旧源码，不能保留切换后的新数据库写入。真实回退执行前仍须评估新写入；本次独立审查未执行或演练回退。
- 只有主任务记录的远端构建、生产副本迁移、容器/挂载/连接核对和公网来源/资产验证可以作为目标实例证据。以往合集/批量/进度的 Windows 隔离行为验收不能重复记为生产浏览器交互或实时站点下载通过。
- `go test ./...` 当前全部包输出 `[no test files]`，本次只计 Go 包编译成功；没有新增临时测试源。

## 审查要点与来源

- `.runtime/deploy/latest-20261209-b7864e8/build.py` 在构建前校验归档 SHA256、每文件长度/摘要、四份插件锁与当前运行 worker 的字节、完整运行时配方，并记录生产基底镜像 ID 与旧 revision。主应用、助手和 worker 的受控程序全部从冻结源码构建，前端构建包含严格类型检查。运行时复用属于增量发布。
- `.runtime/deploy/latest-20261209-b7864e8/deploy.py` 使用 SQLite backup API 处理活动 WAL；隔离候选使用独有名称/标签、`--network none` 且无发布端口。候选和生产明确检查 schema10、`quick_check`、外键错误与两张 STRICT 合集表。
- 切换只停止三个自有服务；在更换源码前保留最新数据库、完整 data、采集私有状态、连接与 worker secrets，原 `.env` 保持原位。源码目录整体替换，避免旧 Go 文件污染后续构建。镜像采用预构建候选、禁止切换时自动拉取或重建。
- 生产验证检查原账号/会话/个人状态摘要、主要业务数量、非活动 worker 操作身份/状态、外部容器身份、只读媒体边界、原私有配置摘要及公网静态字节。不因未知验证失败自动恢复旧数据库，保留现场供核对同期用户写入。
- `require_idle` 检查的 `queued/running/canceling/publishing` 与当前 `internal/collectionworker/service.go`、发布路径使用的活动状态一致。
- `deploy/compose.instabox.yaml` 的工作区差异仅为三个镜像标签更新为 `instabox-20261209-b7864e8`，未扩大媒体写权限、增加宿主端口或重设凭据。

规范来源：`.trellis/spec/backend/runtime-contract.md` 的 “Instabox upgrades on a constrained system disk”；`.trellis/spec/backend/media-album-contract.md`；`.trellis/spec/backend/backup-contract.md`。已完成业务本机验收来源见 `.trellis/tasks/archive/2026-12/12-09-media-albums/verification.md`，独立审查没有将其作为本次目标 NAS 验收。

## Verification

- Lint：`python -B scripts/project_env.py -- go vet ./...` 退出0；`git diff --check` 退出0（仅存在 Git 的 LF/CRLF 提示，无空白错误）。
- TypeCheck：`python -B scripts/project_env.py -- node web/node_modules/vue-tsc/bin/vue-tsc.js --noEmit -p web/tsconfig.json` 退出0。
- Tests / compilation：`python -B scripts/project_env.py -- go test ./...` 退出0，全部包无保留测试文件，仅计包编译。
- Python：通过内存 AST 解析校验 `deploy.py`、`build.py`，没有创建字节码或测试源。
- 冻结输入：归档 `source.tar.gz` SHA256 与清单一致；374个成员无重复，所有归档文件摘要与清单一致；没有 `.env`、`.trellis/local` 或 `.runtime` 私有记录。冻结 revision 为 `b7864e87ce4dfd40adb62c8b0f42e7efbdbfda94`。
- Trellis：`python -B scripts/project_env.py -- python -B .trellis/scripts/task.py validate .trellis/tasks/archive/2026-12/12-09-instabox-latest-deploy-1209` 通过。
- 代码检索先尝试 CodeGraph 查询 `OperationState`，当前索引无结果，再使用当前源码定位实际状态。

本报告为切换前静态审查和本地工程门禁证据；实际部署结果由主任务的 `preflight.json`、`verification.json`、`public-origin.json` 与最终总结独立记录。

## 上线后记录一致性复核

另按主任务要求只读复核最终 `summary.md`、`docs/instabox-deployment.md`、`docs/verification.md` 与已下载JSON。本轮仍未连接远端。

- `preflight.json` 的真实副本schema9→10、两张STRICT表、外键0和个人状态摘要保留，与记录一致。副本启动时 `collection_task_events` 从281到312，生产验证仍为281；总结明确使用“主要业务数量”，没有宣称所有事件计数绝对不变。
- `verification.json` 与正文的2账号、5会话、57条媒体、54份原私有配置、四个外部容器身份、qB v5.2.4与Jackett认证一致；三个新容器运行、主应用healthy与零重启一致。
- `public-origin.json` 的32项、`runtime-reuse.json` 的两个上一版生产基底与四份一致锁、`cache-cleanup.json` 的空选择/skip/未显式清理，与记录一致。系统盘最终约1.7GiB及数据盘约12GiB与 `final-audit.json` 一致。
- 原 `verification.json` 中15个静态字节包含旧镜像保留资产，最终记录已明确此限制。追加 `current-assets.json` 只读入口依赖图为26个资源，唯一最新模块分别为 `MediaAlbums-jB0ORipA.js`、`CollectionCenter-CbTntuMv.js`、`ReaderDialog-DrYfMCqv.js`；正文没有将静态标记、Go空测试或历史本机浏览器断言记作生产交互。
- `audit_assets.py` / `audit_titles.py` 的Python AST通过，均只读取生产业务内容并写本次证据文件，不修改媒体、账号或下载意图。
- `title-audit.json` 确认57个item编号保留、5条video只变化title/updated_at。初版审计仅进行UAV任务标题集合成员核对，独立复核发现后，主任务已补强并重新运行：要求唯一ready UAV/video任务，同时匹配library_id、持久title、规范 `local_root/complete/taskID` final_path、发布文件精确路径、size与mod_time。已只读核对更新后的 `audit_titles.py` 与本机新JSON，5条均有 `matchedTaskId` 和 `exactLibraryPublishedFileSizeAndModTimeMatch=true`。标题与对应持久任务的证据边界问题已解决，无剩余审查发现；此追加证据不表示重新下载或生产交互验收。

本轮JSON交叉检查与 `git diff --check` 退出0；未重复执行已通过的Go/Vue工程门禁。
