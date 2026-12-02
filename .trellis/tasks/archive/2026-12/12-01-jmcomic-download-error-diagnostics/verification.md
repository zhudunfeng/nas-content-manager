# JMComic 下载错误诊断验证

验证日期：2026-12-01，Windows 本地隔离环境。所有构建和验证命令通过 `python -B scripts/project_env.py --` 执行，缓存、依赖和临时产物限定在仓库 `.runtime/`。

## 已通过的验证

| 验证 | 结果 | 证据 |
| --- | --- | --- |
| 真实固定 Python 依赖离线桥接 | 通过；`jmcomic==2.7.12`，真实客户端、下载器、图片解码和异常类型；网络由离线传输替代，真实网络调用为零 | `.runtime/verify/jmcomic-real-bridge-15be5c46cbe7486e909048ac1a68ea2a/report.json` |
| JMComic 最终协议集成 | 73 项通过；真实 app/worker，固定上游协议工具；错误原因在 operation/task/event 一致，两端中文日志保留安全原因，恶意错误、重复键、转义重复键和大小写别名均安全回退，失败隔离和显式重试有效 | `.runtime/verify/jmcomic-diagnostic-review-integration/result.json` 及同目录应用/worker 日志 |
| JMComic 高级选章与下载 | 144 项通过；选章、预算、冻结身份、进度、发布、阅读和重启回归 | `.runtime/verify/jmcomic-advanced-20261201T013308726854Z-b90112/result.json`、`advanced-evidence.json` |
| 原收集兼容流程 | 27 项通过；本地登记/复制、RSS、BT 发布与重启，BT 使用可控假引擎 | `.runtime/verify/collection-20261201-093328/result.json` |
| 核心基线 | 44 项通过；真实应用、FFmpeg、五类媒体、鉴权、扫描及数据库快照 | `.runtime/verify/baseline-20261201T013402756371Z-0a0e82/run-manifest.json` |
| 发布脚本边界自检 | 131 项通过，退出码 0；包括 Windows 参数透传和多架构包校验 | `scripts/verify_release.py --self-test` 的本轮工具输出；仅自检，不是实际发布或 Linux 运行证据 |
| 工程检查 | Go 格式化、`go test ./...`、`go vet ./...`、主服务/worker 构建、Vue 严格类型检查和生产构建通过 | 本轮工具输出；最终独立审查与收尾检查另见下节 |

初轮同批验证二进制位于 `.runtime/bin/jmcomic-diagnostics-20261201/`，核心基线 manifest 记录应用 SHA-256。独立审查仅进一步修改 worker 信封解析与协议 fixture，因此最终 73 项使用重新构建的 worker；精确源码、产物摘要与路径见 `.runtime/verify/jmcomic-diagnostic-review/build-manifest.json`。前一轮 70 项结果仍保留在 `.runtime/verify/jmcomic-20261201T013308659482Z-b2dfdf/result.json`，不与最终断言数重复累计。

收尾已把最终 worker 同步到上述公共验证目录，`final-artifact-aliases.json` 记录该目录应用/worker 摘要，worker 为 `0877b03d6a5d16a27ff510989f35aac3c47b2aff6833a63045319365736e416a`，与最终集成产物一致；下列复现命令使用该最终别名。

## 可复现命令

以下命令均在仓库根目录执行，前缀为 `python -B scripts/project_env.py --`：

```text
go fmt ./internal/collectionworker ./internal/app
go test ./...
go vet ./...
go build ./cmd/nas ./cmd/nas-collection-worker
npm --prefix web run build
.runtime/python/jmcomic-verify/Scripts/python.exe -B scripts/verify_jmcomic_bridge.py
python -B scripts/verify_jmcomic.py --binary .runtime/bin/jmcomic-diagnostics-20261201/nas.exe --worker-binary .runtime/bin/jmcomic-diagnostics-20261201/nas-collection-worker.exe
python -B scripts/verify_jmcomic_advanced.py --binary .runtime/bin/jmcomic-diagnostics-20261201/nas.exe --worker-binary .runtime/bin/jmcomic-diagnostics-20261201/nas-collection-worker.exe
python -B scripts/verify_collection.py --binary .runtime/bin/jmcomic-diagnostics-20261201/nas.exe --worker-binary .runtime/bin/jmcomic-diagnostics-20261201/nas-collection-worker.exe
python -B scripts/verify_release.py --self-test
python -B scripts/verify_baseline.py --suite local --artifacts .runtime/bin/jmcomic-diagnostics-20261201 --cases core --ffmpeg D:/adunsoftware/ffmpeg/ffmpeg-master-latest-win64-gpl-shared/bin/ffmpeg.exe --ffprobe D:/adunsoftware/ffmpeg/ffmpeg-master-latest-win64-gpl-shared/bin/ffprobe.exe
```

## 独立审查与最终状态

- 临时行为测试通过真实 subprocess 路径覆盖 `callJMComic` 的 13 个场景，并验证应用边界的 21 条不安全消息；修复前已复现重复键、转义重复和大小写别名三例失败，修复后全部通过。日志保留于 `.runtime/verify/jmcomic-diagnostic-review/before-fix.log`、`after-fix.log`。
- 收紧后重建 worker 并运行最终 73 项集成，`result.json` 为 passed；新增永久回归保留在 `scripts/verify_jmcomic.py`。
- 两份临时 Go 行为测试已精确删除；清理后两包 Go 编译通过，证据 `.runtime/verify/jmcomic-diagnostic-review/after-cleanup-go-test.log`。主代理另对最新源码执行全包 `go test ./...`、`go vet ./...`，均退出 0。
- Python AST、Go 格式化检查与 `git diff --check` 通过。独立审查报告位于 `research/quality-review.md`。

## 验证边界与早期失败

- 通用 Python 缺少可选依赖时的初次执行未通过；之后已在 `.runtime/python/jmcomic-verify/` 安装仓库锁定哈希的依赖，`pip check` 和真实依赖离线桥接通过，以最终报告为准。
- 扩展桥接脚本曾因第二次调用 `main` 未重置 stdin 而走 EOF，已修正并重新通过；不把该失败归因于上游。
- 没有修改前端，现有任务对话框已经显示持久任务消息和事件。本轮未新增浏览器验收证据。
- 未访问实时漫画站点，未执行 Docker、Linux 运行或目标 NAS 验收；协议 fixture 与真实依赖离线验证分别记账。
