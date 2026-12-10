# UAV 视频名称一致性验证

2026-12-09，Windows 本机；所有命令使用 `python -B scripts/project_env.py -- <命令>` 或先加载 `scripts/project-env.ps1`。上游站点与下载器使用明确标注的离线协议样例；主服务、worker、SQLite、FFmpeg 后处理、扫描和鉴权 Range 为真实隔离执行。

## 修复前复现

```text
python -B scripts/project_env.py -- python -B scripts/verify_uav.py --binary .runtime/bin/jmcomic-title/nas.exe --worker-binary .runtime/bin/jmcomic-title/nas-collection-worker.exe --ffmpeg <FFmpeg绝对路径> --root .runtime/verify/uav-title-before
```

退出码 1，68 项前置断言通过；首次视频实际下载、发布、扫描入库后，`item.title == task.title` 断言失败。失败证据保留于 `.runtime/verify/uav-title-before/result.json` 及同根 `application.log`、隔离 `data/library.db`，不得计入通过记录。

## 修复后结果

| 验证 | 结果 | 证据 |
| --- | --- | --- |
| 实施阶段临时 Go 专项 | 40 个叶子场景通过，源已清除 | `research/implementation-tests.md` |
| 独立审查临时 Go 专项 | 34 个叶子场景通过，源已清除，未修改业务源码 | `research/check-report.md`、`.runtime/verify/uav-title-review-unit.log` |
| UAV 基础最终复验 | 132 项通过 | `.runtime/verify/uav-title-final-recheck/result.json` |
| UAV 会话、线路及兼容链接 | 101 项通过 | `.runtime/verify/uav-title-full/result.json` |
| JMComic 共享标题机制最终复验 | 97 项通过 | `.runtime/verify/uav-title-jmcomic-final/result.json` |
| 核心五媒体及 5GiB sparse Range 最终复验 | 52 项通过 | `.runtime/verify/uav-title-baseline-final/evidence/core-assertions.json` |
| 原资源收集最终复验 | 27 项通过 | `.runtime/verify/uav-title-baseline-final/run-manifest.json` |
| 发布边界自检 | 131 项通过 | `.runtime/verify/uav-title-baseline/run-manifest.json` |
| Go 全包 vet、主服务/worker build | 退出码 0 | 本轮执行命令与下述产物摘要 |
| Go 全包 test（临时源清除后） | 退出码 0，仅包编译证据 | 全部 `[no test files]` |
| Vue 严格类型检查与生产构建 | 通过，212 模块 | `npm.cmd --prefix web run build` |
| Python AST、任务上下文 validate、diff 空白 | 通过 | 本轮执行记录 |

初轮 `.runtime/verify/uav-title-final/`、`uav-title-jmcomic/` 分别 132/97 项通过；不与最终复验重复累计。独立审查另验证 1200 字节边界、全量发布覆盖、同修订绑定变化和精确路径映射，34 个场景通过；审查阶段包级 vet、前端类型检查及清源后的包编译通过，详见 `research/check-report.md`。

## 可复用命令

命令中的 `<FFmpeg绝对路径>`、`<ffprobe绝对路径>` 使用本机已存在工具；均通过参数数组/项目环境启动，不修改用户环境。

```text
python -B scripts/project_env.py -- go build -o .runtime/bin/uav-title-final/nas.exe ./cmd/nas
python -B scripts/project_env.py -- go build -o .runtime/bin/uav-title-final/nas-collection-worker.exe ./cmd/nas-collection-worker
python -B scripts/project_env.py -- go vet ./...
python -B scripts/project_env.py -- go test ./...
python -B scripts/project_env.py -- python -B scripts/verify_uav.py --binary .runtime/bin/uav-title-final/nas.exe --worker-binary .runtime/bin/uav-title-final/nas-collection-worker.exe --ffmpeg <FFmpeg绝对路径> --root .runtime/verify/uav-title-final-recheck
python -B scripts/project_env.py -- python -B scripts/verify_jmcomic.py --binary .runtime/bin/uav-title-final/nas.exe --worker-binary .runtime/bin/uav-title-final/nas-collection-worker.exe --root .runtime/verify/uav-title-jmcomic-final
python -B scripts/project_env.py -- python -B scripts/verify_baseline.py --suite local --artifacts .runtime/bin/uav-title-final --cases core,collection --ffmpeg <FFmpeg绝对路径> --ffprobe <ffprobe绝对路径> --large-file --root .runtime/verify/uav-title-baseline-final
python -B scripts/project_env.py -- python -B scripts/verify_uav_full.py --binary .runtime/bin/uav-title/nas.exe --worker-binary .runtime/bin/uav-title/nas-collection-worker.exe --ffmpeg <FFmpeg绝对路径> --root .runtime/verify/uav-title-full
python -B scripts/project_env.py -- python -B scripts/verify_baseline.py --suite local --artifacts .runtime/bin/uav-title --cases core,collection,release --ffmpeg <FFmpeg绝对路径> --ffprobe <ffprobe绝对路径> --large-file --root .runtime/verify/uav-title-baseline
```

## 名称与状态覆盖

- 搜索和解析样例采用同一含中文、空格、`/`、`：`、方括号的标题；预览、任务和真实入库 `Item.title` 保持一致。
- 200 个中文字符（600 字节）的长标题真实下载入库后完整保留，固定磁盘产物仍为 `media.mp4`。
- 多站视频、黄果单集、SupJav 自动切线和显式线路、兼容链接入口均经原扫描门禁入库，原鉴权 Range 继续正常读取。
- 在隔离数据库中模拟旧 `media` 标题，通过真实重扫和 `retry_import` 原地修复，保留 ID、库、相对路径、大小、addedAt、收藏、标签及播放进度，下载计数不增加。
- 服务停止后再模拟旧普通/长中文标题，重启后的发布复核自动纠正；不要求重新预览、手动扫描或再次下载。
- 临时 Go 专项另覆盖普通来源、非法标题、未发布、索引/文件变更、回收/missing、任务修订冲突、库边界、目录身份别名及物理挂载映射。

## 产物身份

- `.runtime/bin/uav-title-final/nas.exe` SHA256：`124945af257a694259d886e8e46af38a9c8543b2071bafd9e95f87df2e1e704e`。
- `.runtime/bin/uav-title-final/nas-collection-worker.exe` SHA256：`71e648af88e186af3759ffc23bbfcce5cc9250fde6dabe165bea41764459784c`。
- 最终重建与 `.runtime/bin/uav-title/` 初轮产物摘要一致，故两批集成证据对应相同业务二进制；最终构建四个业务源摘要保存于 `.runtime/bin/uav-title-final/source-sha256.json`。

## 验证边界

未执行真实 UAV Python 上游、yt-dlp 网络下载、公网站点、Docker、真实 Linux bind mount 或目标 NAS 部署。目录别名/挂载映射为受控快照专项，5GiB sparse 仅证明 HTTP 偏移，不代表媒体解码性能。隔离服务随脚本退出回收；未操作既有用户实例。新增临时 Go 单元测试源清除，可复用 Python 集成脚本保留。
