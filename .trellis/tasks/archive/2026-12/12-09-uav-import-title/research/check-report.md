# UAV 入库标题独立审查

2026-12-09，Windows 本机。审查对象为当前工作区的四个 Go 实现文件、`scripts/verify_uav.py`、UAV 规范及 API/用户文档；未修改业务源码。

## Findings (fixed)

- 未发现需修复的实现或回归脚本问题。
- 获取标题在扫描通过原发布门禁后按清单精确传入 `indexItem`；文件标题查询与授权独立，未扩大允许访问的文件范围。
- 历史同步在发布文件验证后进行，先验证清单全部覆盖，再按条目版本/类型/回收状态与任务 revision、ready、标题、来源、媒体类型和发布绑定进行条件更新；只更新标题及更新时间。
- 普通来源无显式标题覆盖；JMComic 保持目录标题及 512 字节预算；UAV 使用 1200 字节预算原文保留，固定磁盘文件仍为 `media.mp4`。
- 规范和用户文档描述与实际代码路径一致；永久回归脚本直接读取入库条目核对标题，并通过正式扫描、入库重试和重启发布复核验证历史修正及个人状态保留。

## Findings (not fixed)

无。

## Verification

- Lint：pass。项目环境内 `go vet ./internal/app` 退出码 0；`git diff --check` 退出码 0。
- TypeCheck：pass。`npm.cmd --prefix web run typecheck` 退出码 0；删除临时测试后 `go test ./internal/app` 编译通过（`[no test files]`，仅计为编译证据）。
- Tests：pass。独立临时 Go 测试 34 个叶子场景全部通过，日志 `.runtime/verify/uav-title-review-unit.log`。执行后已删除 `internal/app/uav_title_review_temp_test.go`。

独立行为测试命令：

```text
python -B scripts/project_env.py -- .tools/go/bin/go.exe test ./internal/app -run '^TestReview' -v -count=1
```

34 项覆盖：

- 标题边界 11 项：UAV 1200 字节、1201 字节拒绝、中文标点与首尾空格原文保留、漫画 512/513 字节、跨媒体/普通来源隔离、非法 UTF-8、控制字符、URL、空白。
- 历史同步 15 项：双目标全部匹配时全量更新；任一目标 missing、size/mtime 改变、回收、删除时不更新；任务 revision、ready、标题、kind、content_type、final_path、local_root、library_id 改变及库删除时拒绝旧快照。同步同时断言原 ID、size/mtime、收藏、标签和进度保留。
- 标题映射 8 项：精确已选文件、未选文件、错误目录标志、视频目录、错误媒体类型、未发布、父目录别名缓存和同设备挂载映射快照（含跨设备拒绝）。

边界：别名和挂载为受控元数据快照测试，不代表真实 Linux bind mount、Docker、NAS 或上游站点验收。完整集成回归由主任务负责，真实运行证据见 `../verification.md`，不把主任务的测试计为本审查代理独立执行。
