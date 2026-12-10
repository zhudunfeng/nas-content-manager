# Huangguo 独立质量审查

审查日期：2026-12-09。范围为本任务 Python 逻辑单集分页、错误诊断、Go 私有协议及响应语义边界、规范同步，以及发布脚本的只读检查。审查者未连接生产、未创建下载、未修改发布脚本；线上发布与验收由主任务继续。

## Findings (fixed)

- File: `internal/collectionworker/uav_diagnostics.go`、`internal/collectionworker/uav.go`
  - Issue: `safeExecutionError` 只能排除长度、换行和斜杠，带中文的域名、凭据标记、ESC 或 Unicode format 内容仍可能进入日志；黄果错误对象也能绕过成功对象的未知字段检查。
  - Fix: 抽出实际解码入口 `decodeUAVBridgeOutput`；黄果错误对象同样严格拒绝未知字段。只接受 66 条审核过的完整固定诊断或三个严格 HTTP 状态模板；仅含正确 HG 编号不构成信任。拒绝其他文本时返回带阶段的 HG-P210，不复制原文。其他站点沿用原行为。

- File: `internal/collectionworker/uav_diagnostics.go`、`internal/collectionworker/uav.go`
  - Issue: 搜索响应语义校验把站点、关键词、页码、数量或编号/文本失败合并；预览响应也合并不同媒体字段失败，仍不能满足具体诊断要求。
  - Fix: 黄果搜索区分 HG-V001–HG-V011，预览区分 HG-V101–HG-V112；分别说明身份、页码、数量、重复集、文本、媒体地址、请求头、有限清单和 CDN 作用域失败。搜索语义拒绝输出脱敏中文业务日志。保留原独立校验和其他站点行为。

- File: `internal/collectionworker/uav.go`、`internal/collectionworker/uav_bridge.py`、`scripts/verify_uav_bridge.py`
  - Issue: 新增具体诊断后，Python level9 压缩通过不能证明 Go 的压缩程序符合 Windows 24000 字节命令预算；实际 Go 测试曾发现超过上限，会使插件依赖探测失败。
  - Fix: Go 使用 `zlib.BestCompression`；实施者精简重复诊断与新增说明，保留中文方法和配置注释。保留原 24000 上限。最终真正 Go 程序为 23730 字节，压缩 base64 为 23668 字节；用该真正程序启动固定 Python 隔离子进程，probe 成功。

- File: `internal/collectionworker/uav_bridge.py`、`scripts/verify_uav_bridge.py`
  - Issue: 预览原先把固定解析器保存的异常折为笼统失败；作品单集别名可能重复消耗系列预算；Requests 固定 12 秒会覆盖剩余共享时限。
  - Fix: 实施者在审查期间补齐 HG-R 阶段映射、作品根页去重、共享剩余时限及读块检查，并重新执行真实固定解析器回归。审查核对实际路径与证据，不把离线解析器证据当成真实站点验收。

- File: `.trellis/spec/backend/uav-contract.md`、`uav-access-contract.md`、`docs/uav.md`
  - Issue: 原规则将超过 100 个单集视为失败，且笼统回退说明与本次黄果专用策略不一致。
  - Fix: 同步逻辑分页、真实额外单集判断、共享工作预算、动态页面偏移限制、具体搜索/预览/协议/语义诊断、完整文本白名单及真正 Go 压缩检查。未放宽公共代理、精确域名会话、HLS 或发布边界。

## Findings (not fixed)

无待修复的明确代码问题。Instabox 候选搜索和生产切换不属于本审查的执行范围，由主任务继续；本报告不能替代目标 Docker/真实站点验收。

## Verification

- Lint: pass。最终 `python -B scripts/project_env.py -- go vet ./...` 退出 0；`git diff --check` 退出 0。gofmt 已执行。仅涉及 Go/Python 与规范，无前端源码变更。
- TypeCheck: pass。最终 `python -B scripts/project_env.py -- go test ./...` 退出 0，覆盖所有命令与内部包；全部报告 `[no test files]`，因此此项是全包类型/编译检查，不能算永久测试套件验收。
- Tests: pass。`python -B scripts/project_env.py -- python -B .runtime/deploy/huangguo-response-fix/quality_diagnostics.py` 生成真实 worker/app 包内临时回归并执行后清除。覆盖进程/JSON 分类、错误对象未知字段、危险或伪造诊断、搜索 11 类语义、预览 12 类语义、其他站点兼容、66 条固定文案与 1002 个 HTTP 模板实例。实际应用 `collectionWorkerMessageDiagnostic` 与 `collectionWorkerDiagnostic` 共核对 1127 个最终文案；均原样通过且不超过 240 UTF-8 字节。
- Actual Windows subprocess: pass。以 Go 生成的 23730 字节程序，通过现有固定 UAV Python 的 `-I -B -X utf8 -c` 启动，实际返回固定版本/提交/协议 probe。证据：`../quality-diagnostics.json`。
- Pinned parser evidence: pass（实施者执行，审查检查记录）。`../bridge-verification.json` 含逻辑分页 11、非法下一链接 9、预算 7、搜索诊断 27、预览真实解析故障 18、预览阶段/类型 10，以及既有其他站点/会话/作用域回归；真实站点套接字为 0，不含本轮 HLS 下载器重测。
- Release review: 只读复核 `.runtime/deploy/huangguo-response-fix/release.py`：独立数据且不发布端口的候选；四个依赖锁及基底镜像核验；收窄构建上下文；只切执行端；原账号/数据库/操作/私有配置与挂载核对；严格搜索页/去重/后续页/具体诊断验收；只保留搜索身份摘要。未运行远端脚本。

## Evidence and boundaries

- `../prd.md`：当前要求与交付边界。
- `../before-diagnostic.json`、`before-fix.json`：主任务保存的原二进制真实错误与研究目录中的离线复现。
- `../research/huangguo-diagnostics.json`：本次 66 条固定诊断及三个状态模板。
- `../quality-diagnostics.json`：本审查最终包内回归、实际程序长度与隔离 probe 证据。
- `../bridge-verification.json`：实施者最后执行的固定解析器回归。
- 本审查未提交 Git、未归档任务，保留前次部署的其他未提交内容。
