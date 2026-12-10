# 浏览器分片下载独立质量审查

## Findings (fixed)

1. `web/src/browser-download.ts`：文件版本的修改时间来自 Go `UnixNano()`，合法的1970年前时间带负号。原正则只接受正十六进制，错误拒绝这类文件。允许时间段的可选负号，仍对全部分片精确匹配完整版本；临时回归实际执行带负时间的成功下载。
2. `web/src/components/OriginalDownloadStatus.vue`：下载A后打开B详情/阅读器，紧凑状态原先省略标题，会使用户误把全局A任务的进度/取消按钮理解为B。紧凑状态保留真实下载标题，继续使用紧凑间距。
3. `web/src/browser-download.ts`：最终HEAD的调用方在返回后补显式取消与会话检查，保证调用方await边界和普通分片一致。

## Findings (not fixed)

无遗留代码问题。操作系统真实文件选择器、HTTP局域网/非Chromium能力及目标NAS吞吐属于单独验收边界，不能由受控选择器测试推断。

## Review scope

- 后端 `internal/app/media.go`：可选版本在真实文件句柄Stat之后、正文之前检查；重复/空/不匹配值返回409；保留弱ETag、64位Range、ACL/发布与回收门禁；原生query账号绑定在HEAD/GET均验证。错误响应由现有安全中间件禁缓存。
- 前端 `browser-download.ts`、`original-download.ts`：单片有界reader读取、严格206/range/length/version、最多三次临时错误尝试、写盘失败不进入网络重试；picker先于任何await，write/createWritable/close会话隔离、用户取消及signal立即尝试abort，只有全部写入+最终HEAD复核后close；close失败保守提示保存结果未确认。
- 状态与三个入口：详情、阅读器/音乐、视频错误入口共享单任务；reader关闭不取消，账号切换/离页清空并取消；清理完成前保留下载槽；原生回退不fetch全文件；目录漫画不给单文件下载。
- CSS `--border` 在现有主题中存在（`web/src/style.css`），不属于未定义变量。
- 元数据版本并非内容哈希：同大小且保留纳秒mtime的原地修改仍不能检测，已在API、spec与研究记录明确。

## Verification

- `python -B scripts/project_env.py -- npm --prefix web run build`：通过（包含 `vue-tsc --noEmit`，Vite233模块），最终入口 `web/dist/assets/index-DDf_6Sfl.js`。
- `git diff --check`：当前业务修改通过；仅Git既有CRLF转换提示。
- `scripts/verify.py` AST语法检查：通过。
- 主线程已有Go vet/test/build通过；Go没有长期单元测试类，不能把空测试包当行为证据。本审查没有修改Go，未重复构建或大回归。
- 主线程真实隔离核心回归：64断言通过，覆盖真实版本冲突、逐片拼接、原生绑定和5GiB偏移；保留证据 `../verification/core-manifest.json` 和 `../verification/core-assertions.json`。原始运行目录按用户要求清理，具体清单见 `../verification/cleanup.json`。

临时传输回归通过13场景：将实际 `browser-download.ts` 通过项目TypeScript编译，在受控fetch/原生流接口替身中运行正式函数；这些是明确的故障注入，不是系统选择器或NAS验收。

| 场景 | 断言 |
| --- | --- |
| 负UnixNano版本、8MiB片、短尾片 | 每字节模式一致、精确offset、单次close、两次HEAD |
| 503 | 只重试当前片，进度不重复累加 |
| 忽略Range200 | 首次拒绝，不write、不close |
| 错Content-Range | 首次拒绝，不write、不close |
| 错version | 首次拒绝，不write、不close |
| 超长片 | 有界读取拒绝，不write、不close |
| 短片 | 最多三次尝试后拒绝，不write、不close |
| 最终HEAD变化 | 已写临时文件abort，不close |
| write抛TypeError | 不触发网络重试，abort目标 |
| createWritable返回前取消 | 清理迟到流，不write、不close |
| close失败 | 提示保存结果未确认，尝试abort |
| write期间取消 | 立即abort，不close |
| 旧会话迟到401 | 丢弃结果，不派发新会话过期事件 |

临时执行文件 `.runtime/verify/browser-download-review.cjs` 及结果JSON已经在保存本报告后删除；未留新增长期单元测试源。真实浏览器结果另见 `research/browser-verification.md`，不可由上述13场景替代。
