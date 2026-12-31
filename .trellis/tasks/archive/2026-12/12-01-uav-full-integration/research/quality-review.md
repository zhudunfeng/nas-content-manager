# UAV 完整整合独立质量复核

复核日期：2026-12-01。当前任务：`.trellis/tasks/12-01-uav-full-integration`。本记录覆盖实际代码路径审查及独立执行结果；主线应用协议回归、浏览器及其最终产物标识由 `final-validation.md` 汇总。

## Findings (fixed)

### 1. 来源父域名 Cookie 随媒体子域名请求泄露

- File：`internal/collectionworker/uav_bridge.py` 的 `install_transport`、`scoped_request` 及 Requests/curl 逐跳请求路径。
- Issue：原边界只删除 CookieJar 的 `cf_clearance` 和显式 Cookie 头。上游在同站引导过程中保存的 `PHPSESSID`、`XSRF-TOKEN` 等其他父域 Cookie 仍由 HTTP 栈自动加入媒体子域请求。替换整个 `Session.request` 的传输 fixture 会跳过 Requests 的真实请求准备过程，已有头部断言无法发现此路径。
- Reproduction：保留实际 Requests `Session.request`/`prepare_request`，只替换最终 `Session.send`，设置 `.jable.tv` 的假 `PHPSESSID`。修复前 `NET_URL_0350` 的 PreparedRequest 实际包含 `PHPSESSID=FIXTURE-SOURCE-ONLY`；这是本地替代传输，无公网请求、无真实凭据。
- Fix：新增 `scoped_cookie_jar`，在非来源域名或黄果匿名 API 请求前临时移除所有可覆盖来源域名的 jar Cookie；在 `finally` 中删除外域响应写入的来源域 Cookie、恢复原值。普通同站 Cookie 仍用于 Hanime1 XSRF/session 引导，媒体自身域名 Cookie 可继续使用。已保存的 clearance 仍只经 HTTPS 精确域名显式注入。
- Regression：`scripts/verify_uav_bridge.py` 新增 `cookie_scope_checks`，保留 Requests 实际 PreparedRequest 构造并观察 curl 生产过滤后的底层 CookieJar；使用来源→媒体子域→来源的302链、外域父域投毒及后续媒体重访断言。两栈各5次请求，来源恢复2、投毒拒绝2、真实公网0，全部通过。
- Spec：`.trellis/spec/backend/uav-access-contract.md` 补充所有来源 jar Cookie 的隔离/恢复、保留同站引导及媒体 Cookie、实际 PreparedRequest 验证要求。

## Review coverage

- 经 codegraph CLI 优先定位 UAV 契约、worker 解析/获取及共享模型，随后读取实际调用路径和工作树差异。
- 主服务：来源只写会话 DTO、精确域名/大小/字符校验、不可变 UUID 私密文件、来源修订号与私密引用同事务提交、新建失败清理、保留/替换/清空行为、公开响应无 Cookie/UA、匿名模式不读取已保存会话。
- API→worker：公开选项 DTO 不定义 `auth`，保持严格未知字段拒绝；按站点/手动镜像过滤私密会话；预览后重查来源修订号；预览及已接受任务完整冻结 `uavOptions`/`uavUrl`，可选字段维持 `omitempty` 兼容。
- Worker→Python：独立重新校验固定适配器、URL/身份与访问选择；手动 provider 返回槽位核验、下载阶段不改线路；自动线路继续遵循原候选清理/预算/离线校验门；压缩可信 Python 引导不包含用户输入。
- 前端：25适配器目录与五站搜索区别、访问/镜像/provider/画质输入、源/站点/选项/URL变化立即使未提交预览失效、请求代数和取消、未知提交保留同一 UUID/固定请求体；来源仅显示已配置域名，替换/移除/切换域名/切换类型/保存及卸载清理临时秘密，掩码组件重建恢复隐藏。
- 存储、公开任务/错误诊断、原生下载验证及既有 schema7/发布链路未发现其他可复现缺陷。没有新增第二套任务、数据库迁移或任意脚本入口。

## Findings (not fixed)

无未修复的代码问题。公网有效凭据、实时站点可用性、Docker/Linux 运行及目标 NAS 验收属于尚未执行的环境验证，不能从本地替代传输或源码注册目录推断通过。

## Verification

以下独立命令均通过 `python -B scripts/project_env.py -- …` 执行，缓存与临时文件位于仓库 `.runtime/`。

| 检查 | 实际结果与证据 |
| --- | --- |
| Lint | `go vet ./...` exit0；`git -c core.safecrlf=false diff --check` exit0。项目无单独前端 lint 脚本。 |
| TypeCheck | `npm --prefix web run typecheck` / `vue-tsc --noEmit` exit0。 |
| Go tests | `go test ./...` exit0；本次执行时包均为 `[no test files]`，不将其视为行为验收。此前临时行为测试由实施者执行后按用户要求清理，见主线验证记录。 |
| Builds | 主服务及 worker 独立 `go build` exit0，审查产物为 `.runtime/verify/uav-quality-20261201/{nas.exe,worker.exe}`。前端生产构建由主线记录。 |
| Python syntax | `ast.parse` 检查生产桥接与可复用回归脚本，exit0。未生成 `__pycache__`。 |
| 实际固定包解析/传输边界 | 私有固定 Python 执行完整 `scripts/verify_uav_bridge.py`，session17611最终 exit0；`.runtime/verify/uav-real-bridge-f19c1157b5544aa0a4e810b0f5d9d369/result.json`。 |
| 新会话边界 | 同一报告 `access`：认证搜索10、认证解析10、认证拒绝10、镜像5、手动线路10、画质12、legacy20、legacy无效输入80；`cookieScope`：PreparedRequest5、curl jar5、来源恢复2、投毒拒绝2。 |
| 原解析/下载回归 | 同一报告：搜索5、解析5、空页5、坏页30、SupJav provider7/候选回退10；真实锁定 Windows yt-dlp + FFmpeg 下载普通TS及AES128并解码成功，缺片/不支持清单拒绝、无联网FFmpeg回退。 |

实际完整桥接命令：

```powershell
python -B scripts/project_env.py -- .runtime/tools/uav-private/runtimes/uav/python.exe -B -c "import runpy,sys;sys.path.insert(0,'scripts');sys.argv=['scripts/verify_uav_bridge.py','--ytdlp','.runtime/tools/uav-windows/yt-dlp.exe','--ffmpeg','D:/adunsoftware/ffmpeg/ffmpeg-master-latest-win64-gpl-shared/bin/ffmpeg.exe'];runpy.run_path(sys.argv[0],run_name='__main__')"
```

私有 embeddable Python 的 `_pth` 不自动包含 `scripts`；直接文件调用曾因 `project_env` 不在路径而失败，随后使用上面的显式 `runpy` 入口通过。这是验证入口约束，不是产品运行时失败。临时 Cookie 复现源文件在保留结果后清理；持久回归保留在 `scripts/verify_uav_bridge.py`，未新增永久单元测试类。

> `NET_` 网络端点与来源见[本地记录](../../../../../local/markdown-network-endpoints.md)。
