# JMComic 名称修复独立审查

2026-12-08，审查范围：`internal/app/collection_import.go`、`collection_runtime.go`、`download_gate.go`、`jobs.go`。按当前 PRD、JMComic/Collection/Runtime/Download 合约和 Trellis check 流程核对实际调用路径。

## Findings (fixed)

未发现需额外修复的具体问题。独立审查未修改四个业务文件。

## Findings (not fixed)

无。

## 审查结论

- 标题来自已接受并持久化的 JMComic/comic 任务，验证后原样用于显示；固定编号路径、发布清单和读取授权不受标题影响。普通来源、空白/无效标题不触发覆盖。
- `runScan` 在原目录和逐页门禁通过后取得标题，只有目录漫画 upsert 收到显式标题才更新原名称；未替换条目，用户状态仍保存在原 ID 关联表中。
- 历史修复调用点分别覆盖实际入库已覆盖的早返回和既有有界发布复核。先校验全体预期条目路径、聚合 size 和最新页 mtime，再用短事务限制 comic/is_dir/missing/回收状态与当前 task revision/ready/library/title。
- 新增修复逻辑没有在持有 SQLite 查询结果或事务时扫描文件；`libraryByID`、覆盖核对和事务按顺序完成，符合单连接约束。回收共享锁覆盖标题同步，库绑定独占锁已在调用前释放。
- 中文方法/字段注释与业务日志齐全；日志仅带任务/库 ID 和数量。现有 `.trellis/spec/backend/jmcomic-contract.md` 已同步名称来源、历史回填、安全边界和回归要求，无额外配置、模板、迁移或公开 API 触点。

## Verification

- Lint：通过。独立执行 `python -B scripts/project_env.py -- go vet ./internal/app`，退出码 0；四个业务 Go 文件 `gofmt -l` 无输出。父代理另完成全包 vet 和 diff whitespace。
- TypeCheck：通过。独立执行 `python -B scripts/project_env.py -- go test ./internal/app`，退出码 0，临时测试清理后输出 `[no test files]`，仅作为当前包类型/编译证据。父代理另完成全包编译、正式 app/worker 构建与 Vue 严格类型检查/生产构建。
- Tests：通过。独立补充 2 个顶层测试、6 个叶子场景，命令 `python -B scripts/project_env.py -- go test ./internal/app -run TestTemporaryReviewJMComic -count=1 -v`，日志 `.runtime/verify/jmcomic-title-review-unit.log`，执行耗时 3.247s。

### 独立补充的 6 个场景

1. 双章清单缺少第三章索引时，不提前修改第一章旧名称。
2. 第三章索引 mtime 与清单不符时，所有旧名称保持不变。
3. 补齐全章覆盖后两章使用精确主标题；再次执行不更新 `updated_at`。
4. 已识别目录别名中的选中章节使用精确主标题。
5. 已识别目录别名中的未选章节不取得标题。
6. 未发布目录别名不取得标题。

测试使用真实初始化/迁移至 schema9 的 SQLite；别名场景使用已识别映射快照，不宣称真实 Linux bind mount 验收。临时源 `internal/app/jmcomic_title_review_temporary_test.go` 执行后已删除，未删除他人文件。

## 其他验证证据与边界

- 实现代理 24 个叶子回归与清理记录：`research/implementation-tests.md`，包括旧任务 revision、真实文件/索引版本变化、回收/缺失/库删除与用户状态保留。
- 父代理实际 app/worker、基础/高级、core/collection/release 证据集中在任务 `verification.md`；独立审查不重复执行这些完整套件。
- 未执行真实站点、JMComic Python 上游桥接、Docker、Linux 真实绑定挂载或目标 NAS 验收。上述限制不作为未经证实的缺陷。
