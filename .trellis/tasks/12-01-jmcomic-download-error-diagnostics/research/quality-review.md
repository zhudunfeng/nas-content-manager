# JMComic 错误诊断审查记录

日期：2026-12-01。审查范围为当前任务 PRD、check.jsonl 所列契约及七个实现/验证文件。

## Findings (fixed)

- File: `internal/collectionworker/jmcomic.go`
- Issue: `encoding/json` 的结构体解码会接受重复 `error` 成员、Unicode 转义后的重复成员以及 `error`/`Error` 大小写别名。后一个白名单文案可覆盖前一个不可信值，不满足唯一错误信封的严格解析契约。通过真实 `callJMComic` 子进程调用确认这三个样例在修复前错误地接受了具体诊断。
- Fix: 按 token 验证对象起始、唯一精确 `error` 成员、字符串值、紧随其后的对象结束及 EOF；额外成员、重复成员、大小写别名、不正确值类型及非白名单诊断均回退固定安全提示。成功响应继续走原有严格模式。

- File: `scripts/verify_jmcomic.py`
- Issue: 原有不安全样例同时携带未知字段，不能覆盖重复成员或大小写别名被覆盖的问题。
- Fix: 新增三个确定性协议样例及端到端断言，验证 worker 操作消息、应用任务消息、持久事件均回退固定提示，产物未发布或入库；原有日志断言同时确保不泄露样例原始敏感值。

## Findings (not fixed)

无阻塞问题。实时站点、Docker 和物理 NAS 验收仍属于已有验证边界，本次不宣称覆盖。

## Verification

- Lint: pass。运行 `python -B scripts/project_env.py -- go vet ./internal/collectionworker ./internal/app`，退出码 0；`git diff --check -- internal/collectionworker/jmcomic.go scripts/verify_jmcomic.py` 通过。
- TypeCheck: pass。临时测试编译/执行与清理后的 Go 包检查通过；最终 worker 构建通过。三份受影响 Python 文件的 AST 解析通过。前端未修改，其完整 typecheck/build 证据由主代理任务验证记录统一保存。
- Tests: pass。实际 `callJMComic` 子进程协议路径 13 个场景全部通过，包括安全错误、三种覆盖冲突、未知字段/值、空/null/非字符串/超长值、成功字段兼容、成功模式未知字段及尾随 JSON。修复前只有三种覆盖冲突场景失败，修复后全部通过。
- 应用消息边界：合法中文诊断保留；21 条空白、纯英文、超长、控制符、路径、URL、凭据、查询/地址样例分别通过状态消息与 `{error}` 响应入口校验；畸形 JSON 回退。
- 真实应用/worker 协议集成：最终 **73 项断言通过**，退出码 0。结果为离线协议 fixture，未执行 Python 桥接或实时站点流量；真实固定依赖 Python 桥接由主代理单独验证。
- 临时 `internal/collectionworker/jmcomic_diagnostic_review_test.go` 与 `internal/app/jmcomic_diagnostic_review_test.go` 已删除。清理后两包 `go test` 退出码 0，均报告 `[no test files]`；该空套件结果只代表编译兼容，不替代上面的行为证据。
- 集成结束时 `harness.close()` 已成功完成；随后按验证应用、worker 和 fixture 的进程名查询无残留进程，临时测试文件查询亦为空。

### 命令和证据

所有构建/运行命令均使用项目 `scripts/project_env.py`，缓存及临时目录限制于 `.runtime/`。

```text
python -B scripts/project_env.py -- go fmt ./internal/collectionworker ./internal/app
python -B scripts/project_env.py -- go test ./internal/collectionworker ./internal/app -run TestJMComic.*Review -count=1 -v
python -B scripts/project_env.py -- go vet ./internal/collectionworker ./internal/app
python -B scripts/project_env.py -- go build -o .runtime/bin/nas-collection-worker-jmcomic-verify.exe ./cmd/nas-collection-worker
python -B scripts/project_env.py -- python -B scripts/verify_jmcomic.py --binary .runtime/bin/nas-jmcomic-verify.exe --worker-binary .runtime/bin/nas-collection-worker-jmcomic-verify.exe --root .runtime/verify/jmcomic-diagnostic-review-integration
python -B scripts/project_env.py -- go test ./internal/collectionworker ./internal/app
```

- `.runtime/verify/jmcomic-diagnostic-review/before-fix.log` — 修复前 3 个明确失败场景。
- `.runtime/verify/jmcomic-diagnostic-review/after-fix.log` — 修复后真实解析与应用边界测试通过。
- `.runtime/verify/jmcomic-diagnostic-review/vet.log` — vet 执行记录，退出码 0。
- `.runtime/verify/jmcomic-diagnostic-review/after-cleanup-go-test.log` — 临时测试清理后的包检查。
- `.runtime/verify/jmcomic-diagnostic-review/integration.log` — 最终 73 项集成断言。
- `.runtime/verify/jmcomic-diagnostic-review-integration/result.json` — `passed:true`、`assertions:73` 及准确的 fixture/线上验证标记。
- `.runtime/verify/jmcomic-diagnostic-review-integration/worker.log` 和 `application.log` — 安全失败原因与日志脱敏证据。
- `.runtime/verify/jmcomic-diagnostic-review/build-manifest.json` — 七个源文件和两个验证二进制的 SHA256 与 UTC 修改时间。

### 构建同步

本次修改的最终 `jmcomic.go` 于 `2026-12-01T01:36:32Z` 保存，worker 于 `2026-12-01T01:37:47Z` 成功重建，并用于最终 73 项集成。桥接脚本亦早于该构建保存，嵌入内容已包含当前错误分类。应用文件无审查阶段修改，沿用主代理此前构建的当前应用验证产物。

- `internal/collectionworker/jmcomic.go` SHA256：`CC49F392BB05953AEDE5DF57C1CF11BFBD0186C3CE9D818F00895A2667E12078`
- `internal/collectionworker/jmcomic_bridge.py` SHA256：`3D8F753D353AE59D6B872F089598050281983A87A6DAF61630B4AD0ADAE88B6B`
- `.runtime/bin/nas-collection-worker-jmcomic-verify.exe` SHA256：`0877B03D6A5D16A27FF510989F35AAC3C47B2AFF6833A63045319365736E416A`

长期严格信封规则由主代理同步至 `.trellis/spec/backend/jmcomic-contract.md`；本报告仅保存具体发现、修复及证据。
