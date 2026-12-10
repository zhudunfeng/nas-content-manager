# UAV 名称一致性实现与专项验证

2026-12-09，Windows 本机；来源为本次 `trellis-implement` 代理实际执行记录，未访问站点或生产实例。

## 实际代码

- `internal/app/collection_import.go`：复用 `collectionAcquiredTitle` / `syncCollectionTitles`，分别保留 UAV/video 1200 字节、JMComic/comic 512 字节标题预算；精确覆盖、版本、类型、回收状态和任务修订约束。
- `internal/app/download_gate.go`：固定插件展示标题与路径分离；视频精确命中清单文件，普通文件按父目录解析身份别名，并复用物理挂载映射。
- `internal/app/jobs.go`：视频扫描与冲突更新使用获取标题，保留身份、用户状态及未变更媒体属性。
- `internal/app/collection_runtime.go`：在既有每轮最多 256 条的发布复核中纠正历史标题。

## 行为专项

临时源 `internal/app/uav_title_temp_test.go` 已在执行后清除，保留本记录；不把删除后的空测试包编译算作行为测试。

命令（项目环境包装器）：

```text
python -B scripts/project_env.py -- .tools/go/bin/go.exe test ./internal/app -run 'Test(AcquiredTitle|Title)' -v -count=1
```

结果：退出码 0，40 个叶子场景通过：

- 标题合法性 14 项：600/1200 字节中文原文保留、超界、非法 UTF-8、控制字符、URL、普通来源及漫画预算。
- 历史同步 16 项：ready、missing、size/mtime、类型/目录、任务 revision/标题变化、撤销、回收、库与路径边界；实际文件变化经发布复核冻结；保留 ID、收藏、标签、进度及媒体属性。
- 门禁标题 9 项：已选/未选文件与目录、未发布、跨类型、父目录别名缓存及物理挂载映射。
- 重复索引 1 项：原地更新标题与状态保留。

专项前两次失败属于新增测试 fixture 与当前 schema 不符：主账号未显式设置 admin；回收条目误用文字主键和不存在的 stored 状态。已按 schema7/9 修正 fixture 后重跑通过，未为满足 fixture 修改业务规则。

## 实施阶段检查

- 使用随仓库 `.tools/go/bin/gofmt.exe` 格式化四个修改文件；最初裸 `gofmt` 不在 PATH，没有据此修改环境或降级检查。
- 清理临时测试后，项目包装器内 `go vet ./internal/app`、`go test ./internal/app` 退出码均为 0；后者仅为包编译证据。
- `git diff --check` 退出码 0。

## 边界

身份别名与挂载映射在受控快照专项中验证；未执行真实 Linux bind mount、Docker 或 NAS 验收。最终集成验证和独立审查另见任务 `verification.md` 与 `research/check-report.md`。
