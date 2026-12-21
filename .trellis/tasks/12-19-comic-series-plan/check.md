# Trellis 独立实现检查

日期：2026-12-19。审查依据为本任务PRD、wire-contract、design及check.jsonl中的既有规范。HEAD在实现期间由外部推进，因此本次读取了完整新增模块及接入路径，不仅审查git diff。

## Findings (fixed)

- 文件：`internal/app/comic_series_import.go`。
- 问题：历史冻结目录仅核对来源、作品ID、选择集合与总页数，没有核对原执行端内容身份。同总页数的目录调序或章节编号变更仍可能将原`00001`目录绑定到错误的chapterId；显式选择的选中顺序也缺少完整校验。
- 修复：增加`frozenComicMetadataIdentity`，保持原worker的全本字段顺序与空展示标题；显式选择另绑定去标题的每章页数及规范顺序。恢复映射时与原`private.Identity`比对，并核对selected顺序，任何不一致均安全跳过，保留原章节条目。不改历史请求、哈希、目录或下载去重规则。
- 证据：临时Go用例`TestComicFrozenIdentityReview`执行通过。它独立固定原协议JSON验证合法全本/显式选章身份兼容，再实际调用SQLite+私密记录恢复流程，断言合法映射恢复、同总页数目录调序被跳过、同全本总页数的选章页数分布变动被跳过。按AGENTS要求，执行后已删除新增临时测试源码。

## Findings (not fixed)

无已知未修复的阻塞实现问题。以下属于验证边界，不作为已通过项：真实站点下载、生产历史数据覆盖率、Docker与目标NAS部署/吞吐未由本检查运行。

## 已审查路径

- 三张STRICT表、下一增量迁移、36表备份结构探测与离线账号维护显式版本13支持。
- 原任务接受事务冻结映射，实际发布/扫描覆盖后建立关系，既有有界历史发布轮转复核入口。
- 服务端章节去重与多版本、先资格后搜索计数分页、实时ACL/recycle/missing/精确目录聚合版本门禁。
- 新只读GET的viewer允许列表、作品详情/版本/上下章共用资格、首末不循环。
- 原Item身份、原图接口及个人进度保留；漫画联合列表与私人合集分离。
- 章节Panel的取消/账号代次、跨作品迟到打开隔离、Reader切章冻结/进度保存失败恢复与旧图片请求释放。

## Verification

- Lint：`python -B scripts/project_env.py -- go vet ./...`通过（修复后已重跑）。
- TypeCheck：`python -B scripts/project_env.py -- npm --prefix web run build`通过，包含vue-tsc与Vite生产构建，267个模块。
- Tests：`python -B scripts/project_env.py -- go test ./...`通过；仓库最终无保留Go测试，此结果仅证明编译。新增边界行为证据为上方已执行并清理的临时用例。
- Build：`go build -o .runtime/bin/comic-series/check-nas.exe ./cmd/nas`通过；未覆盖正在跑回归的官方验证二进制。
- `git diff --check`通过；LF/CRLF提示为Git工作区换行策略提示，没有空白错误。
- 主会话和验证实现者负责将本修复纳入最终统一二进制，再汇总真实协议夹具链路和浏览器验收证据。此文件不把他们尚在运行的结果提前计为通过。
