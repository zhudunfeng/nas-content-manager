# Research: .runtime 本地清理边界

- Query: 识别 `.runtime/` 中可重建缓存、历史产物、现用依赖、业务资料及验收证据，确定本次瘦身的删除和保留边界。
- Scope: internal；只读检查项目脚本、规范、任务材料及目录名称，未执行删除、安装、构建或网络查询。
- Date: 2026-12-11（Asia/Shanghai）。
- Task: `.trellis/tasks/archive/2026-12/12-11-runtime-slim/`，由父代理明确指定；研究开始时 `.trellis/.current-task` 仍为 `12-11-huangguo-download-retry`，已向父代理报告，未修改其他任务。

## Findings

### 检索与来源

CodeGraph CLI 可用。通过继承项目环境的 `codegraph query runtime_directory` 确认运行环境入口及调用方，文档和具体路径检索使用 `rg` 补充。未重新建立索引。

| 文件 | 用途与依据 |
| --- | --- |
| `scripts/project_env.py:28` | 环境变量与仓库缓存目录映射；区分构建缓存、模块缓存、已安装浏览器及持久 profile。 |
| `scripts/project_env.py:91` | `check_directory` 逐级拒绝链接和 Windows 重解析点；删除操作应维持相同边界。 |
| `scripts/project_env.py:127` | `configure_environment` 会创建所需空目录；清空可重建缓存后仍可初始化。 |
| `docs/project-build-environment.md` | 环境作用范围、依赖首次下载、浏览器持久资料及禁止按目录名整体删除 `.runtime`。 |
| `scripts/jmcomic_runtime.py:127`、`scripts/uav_runtime.py:281` | 完整材料清单、运行文件、来源、许可证和真实解释器探测；不得对已装配运行时单独删看似可选的成员。 |
| `scripts/jmcomic_bootstrap.py:106`、`scripts/uav_bootstrap.py:134` | `tools/*-bootstrap-inputs` 是构建材料下载缓存，与 private 运行时用途不同。 |
| `scripts/ytdlp_runtime.py:148` | 固定下载器校验包含独立来源与许可材料；不能只留下 EXE。 |
| `scripts/release.py:318` | 发布暂存使用仓库 runtime 临时目录；归档输出可显式指定，目录名称本身不能证明无业务 profile。 |
| `scripts/verify_baseline.py:506`、`:549`、`:750` | 隔离运行根中的数据/媒体夹具、实际断言证据和日志用途不同。 |
| `scripts/verify_uav.py:221`、`:246`、`:527` | 验证根可同时含生成工具、媒体、私有凭据和供浏览器使用的运行信息。 |
| `.trellis/tasks/archive/2026-11/11-26-runtime-slim/info.md` | 上一轮瘦身的保留闭包、历史证据归档及唯一暂停检查点。 |
| `.trellis/tasks/archive/2026-12/12-10-jmcomic-page-budget/verification.md` | 现有 `python/jmcomic-verify` 解释器用于真实离线桥接验证，不是字节码缓存。 |
| `.trellis/tasks/archive/2026-12/12-10-video-series/acceptance.md:17` | 冻结最终程序 `.runtime/series-final/nas.exe` 的字节数与 SHA256，不能用 mtime 推断替代品。 |
| `.trellis/tasks/archive/2026-12/12-11-instabox-latest-deploy-1211/summary.md:44` | 本地部署目录保存发布助手冻结副本；部署目录须按文件用途精简。 |

### 建议直接保留的材料

| 范围 | 保留原因 |
| --- | --- |
| `tools/jmcomic-private/`、`tools/uav-private/` | 当前真实私有 Python 及插件依赖、完整清单与许可证。保留全部文件；删 `.dist-info`、CA、DLL 或清单成员会导致校验和功能失败。 |
| `tools/uav-windows/` | 既有固定下载器及配套来源/许可材料。上一轮明确保留，当前未证明有独立可替换副本。 |
| `python/jmcomic-verify/` | 已安装的专用真实桥接验证环境；2026-12-10 任务仍明确引用。 |
| `go/pkg/`、`go/bin/` | 已下载模块、校验资料、可能的自动下载 Go 工具链及安装工具。仅清理 `go/build-cache` 可避免重复下载；不能把整个 `go/` 当编译缓存删除。 |
| `playwright/browsers/`、`playwright/profile/` | 浏览器可执行依赖及持久资料；profile 可含会话且仅允许单实例使用。没有逐版本使用与替代证据时保留。 |
| `verify/evidence-20261126.zip`、`verify/runtime-slim-manifest.json.gz` | 上次瘦身保留下来的历史文本、日志、截图和保留文件摘要；不是普通可重建缓存。 |
| `verify/s0323-draft-pause/` | 未完成 S03.2.3 的唯一草稿检查点，必须按原路径完整保留。现存 6 文件：`backup_api.go.txt`、`backup_mutation.go.txt`、`backup_state.go.txt`、`draft-removal.json`、`quick-checks.json`、`source-readback.json`。 |
| 正在使用的程序、工作目录与数据根 | 父代理需结合实际进程路径和命令行完成核查；本研究未查询进程，不能据此宣称全部闲置。 |

### 优先清理的候选

下表是候选分类，不是已执行清单。删除前仍需父代理盘点、确认活动进程依赖、校验实际路径并冻结精确文件清单。

| 范围 | 可清条件与实际影响 |
| --- | --- |
| `go/build-cache/` | 无 Go 编译/测试进程占用时可重建；下一次编译较慢。保留 `go/pkg/` 避免重复下载模块和工具链。 |
| `node/compile-cache/`、`python/pycache/` | 仅为编译缓存；关闭相关构建进程后可清空，后续重新生成。 |
| `npm/cache/`、`npm/logs/`、`python/pip-cache/` | 下载缓存和调试日志；可清，但后续安装可能需要重新联网。先保存与未结问题直接相关的日志。 |
| `tools/jmcomic-bootstrap-inputs/`、`tools/uav-bootstrap-inputs/` | 可重新获取的固定构建输入，已生成 assets 与已安装 private 运行时不依赖这些缓存。若保留离线重新装配能力有价值可留；删除意味着后续准备需要网络。 |
| `tmp/` 中已结束构建/测试的工作目录 | 需证明对应进程已结束且没有唯一未完成代码或材料；新文件不能被旧计划误删。不能按名称一概清空。 |
| `deploy/*/source/`、重复部署归档和可重建二进制 | 先核对冻结源码清单、发布助手、验收记录和回退材料；仅删重复源码/构建产物，保留必要 `release.py`、JSON/日志、清单和真实备份。远端材料存在不自动证明本地可全部丢弃。 |
| `bin/`、`.runtime` 根、`jmcomic-space/`、`series-final/`、`upload-settings-bin/` 的旧构建 | 确认无进程使用、相应任务已完成且有最终程序身份/验证记录后可移除重复版本。当前根目录默认 EXE 可能比专项最终产物旧，不能直接按路径或 mtime 选择最新可用版本。 |
| `releases/windows-dotenv/`、`releases/windows-portable-profile/` 的旧 ZIP 与解压产物 | 历史开发验证包可精简；先保留 archive SHA256、最终验证结果和相关文档。解压包内部若有 `qiku-data`/profile，须证明为隔离测试资料后再删。 |
| `verify/` 内生成的大媒体、稀疏文件、重复 EXE、fixture 工具、隔离数据库 | 保留结果、日志、截图、文件身份和任务可追溯性后，可删除已结束测试的重建产物。不能整树删除 `verify/`。 |

### 需逐项核实或保留的目录

- `cache/` 是通用 XDG 缓存根，第三方内容用途未知，不能仅由变量名判定全部安全。
- `playwright/output/` 的截图或 trace 可能是唯一 UI 验收材料；确认相应任务证据后保留或归档再精简。
- `deploy-instabox/`、`trellis-archive-20261210/`、`trellis-private-connections/` 含一次性运维/审计脚本或结果，体积通常不是重点；先确认唯一脚本与必要审计用途。不得把真实 SSH 连接值搬入新研究、PRD、日志或总结。
- `verify/media/`、`verify/credentials.json` 是默认回归资料位置，但目录名不证明当前一定是废弃 fixture；活动浏览器/本地实例可能仍使用它们。
- `verify/windows-uav-local-repair/`、`verify/windows-uav-fake-ip-repair/`、`verify/jmcomic-enable-runtime/`、`verify/windows-uav-auto-init/` 可能同时保存真实运行材料的复制品和修复证据；可去重复，保留最终结论与必要独有材料。

### 推荐执行方法

1. 冻结扫描清单，分别统计逻辑字节、文件数和卷可用空间。历史回归含稀疏大文件，逻辑大小下降不能直接等同实际磁盘释放。
2. 优先删除可重建缓存与旧构建/部署副本。历史验收保留原报告，或采用上一轮方式将报告、日志、截图压缩并验证 CRC/逐项摘要；归档保存历史结果不代表本轮重测。
3. 逐级验证 `.runtime` 及候选实际绝对路径，拒绝跟随链接或 Windows 重解析点。不扩大到用户缓存、远端主机、源码、真实业务数据。
4. 删除前复核候选的元数据和活动进程；新文件、变更文件、未知路径或占用项跳过并记录。无需结束用户进程。
5. 记录实际删除、跳过及失败数和实际完成字节；初始化环境并复核保留文件摘要。避免为验证瘦身重新全量构建，导致缓存立即膨胀。

## Related specs

- `.trellis/spec/backend/cross-platform-contract.md:92`：项目环境及本地缓存边界；`:107`：旧 Windows 缓存维护边界。既有 `scripts/clean-session-temp.ps1` 面向旧用户缓存，**不覆盖本次仓库 `.runtime` 清理**，不能直接当成全树清理工具。
- `.trellis/spec/backend/jmcomic-windows-contract.md:131`：完整运行时清单、许可证及文件/父目录闭包。
- `.trellis/spec/backend/uav-windows-contract.md:41`、`:180`：两个插件运行时隔离与下载器来源/许可清单。
- `.trellis/spec/backend/baseline-contract.md:21`：新隔离验证根与原证据保留；本次用户明确要求瘦身，可清理生成夹具，但应先持久化验收证据。
- `.trellis/spec/guides/archive-retrospective-guide.md`：任务总结必须依据实际交付与验证，清理不能被计作业务重新验收。
- `.trellis/spec/guides/private-connection-records-guide.md`：真实 SSH 连接值只留在忽略的本地记录。

## External references

无。本题依据本地代码、契约和实际任务记录即可确定范围，未采用外部资料或推断新版本工具行为。

## Caveats / Not Found

- 本研究未执行全盘字节统计、进程占用检查或任何删除；这些结果由父代理的 inventory/cleanup 证据决定。
- 目录中的 `data`、`media`、`profile`、backup 或凭据文件不能仅凭扩展名判定可删；未证实为已停用隔离夹具则保留。
- 历史 November 26 保留清单是重要来源，但不是本轮最新程序或完整离线构建能力的证明。旧记录明确说明原模块缓存未包含完整离线模块图元数据。
- 当前任务指针尚未切换时不向 `huangguo-download-retry/research/` 写材料；本文件仅使用父代理指定的维护任务目录。
