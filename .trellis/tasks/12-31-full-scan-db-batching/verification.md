# 验证记录

## 已通过

- `python -B scripts/project_env.py -- go test ./...` 通过。Go 包目前没有独立测试文件，命令覆盖构建与编译检查。
- `python -B scripts/project_env.py -- go vet ./...` 通过。
- `python -B scripts/project_env.py -- go build ./cmd/nas` 和 `python -B scripts/project_env.py -- go build ./cmd/nas-collection-worker` 通过。
- `python -B scripts/project_env.py -- python scripts/verify_uploads.py --binary .\nas.exe --case media` 通过 45 项。四种上传媒体均完成发布和真实条目覆盖；每种媒体均确认上传只安排即时增量扫描，范围外探针没有入库。
- `python -B scripts/project_env.py -- python scripts/verify_collection.py --binary .\nas.exe --worker-binary .\nas-collection-worker.exe` 通过 47 项。普通目录与 CBZ 采集均确认只安排目标目录即时增量扫描并以实际条目覆盖作为入库条件。
- `python -B scripts/project_env.py -- python scripts/verify_downloads.py --binary .\nas.exe` 通过 52 项。覆盖 50,000 个范围外文件下的增量扫描、窗口外周期全量等待时先消费新增范围、运行中全量任务接收并消费新范围、重启恢复和全媒体类型下载入库。
- 临时东八区时间边界断言覆盖 01:59、02:00、04:59、05:00。临时测试文件执行后已移除。
- 最近修改的三个 Python 集成验证脚本均通过 `ast.parse` 语法校验，`git diff --check` 通过。

## 未完成与边界

- 优化前基线夹具创建了 50,000 个范围外文件，扫描阶段约 1.4 秒处理 1,003 个条目，随后因迁移验证遇到已存在的 `upload_file_outputs` 表而退出。优化后下载集成验证通过，但现有夹具未记录可比较的扫描耗时与 SQLite 提交次数，因此验收 PRD 的性能前后对照仍未完成。
- 另一次上传验证器 `--case all` 与 `--case manifest` 在超限 JSON 请求处发生客户端 `ConnectionResetError`。服务日志记录该请求返回 413，失败发生在导入扫描断言之前。`--case media` 本次单独通过，因此上传增量扫描有直接验收证据，较宽场景仍需修复客户端对 413 连接关闭的处理后再完整运行。
- 没有执行真实 NAS 性能测量，不能据此给出 NAS 端扫描吞吐提升数值。
