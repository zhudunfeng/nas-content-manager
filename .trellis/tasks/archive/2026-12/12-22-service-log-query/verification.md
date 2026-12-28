# 服务日志与trace本地验证

验证日期：2026-12-22。任务保持review，本轮未提交、归档或部署。所有运行均使用项目环境包装器，将缓存、临时文件及隔离数据限定在仓库`.runtime/`。

## 最终产物及质量门

最终构建目录：`.runtime/verify/service-logs-build-final-20261222/`。

| 产物 | SHA256 |
| --- | --- |
| Windows `nas.exe` | `f1d33b9db9a7bce87400b4b6935e1e28f5292df08bbbb665d74264c5a521fcf3` |
| Windows `nas-collection-worker.exe` | `7fb721d01a3f55a9294e7bf8bbda92066ef75a1f5fac498f720637a2b0d83d61` |
| Windows `nas-engine-helper.exe` | `6c33ca44848c65d531c7d0518b296a0db402ff7a7a5b18b570099bd0a91d931f` |
| Linux amd64 `nas-linux-amd64` | `e65e2b969a8e1e07cace3031b199e8fadaa848f41a5756ac2c931c602f652011` |
| Linux arm64 `nas-linux-arm64` | `55a5b60e81bd47ff67389063a445c7a54d4a314bbaed6fd6438c5322ab32c57d` |

三个服务的Windows amd64、Linux amd64/arm64共9份构建通过；全部摘要及源码逐文件绑定在构建目录`source-artifact.json`，源码集合SHA256为`f522d8bf401990106f709ac1963a1956b0a598c496f6cbf2da4ad754d736b8ca`。全仓`go vet ./...`、清除临时测试后的`go test ./...`通过，后者为包编译证据，不能替代已清源的专项行为测试。各命令退出状态在`checks.json`。

前端执行`python -B scripts/project_env.py -- npm --prefix web run build`通过Vue严格类型与Vite生产构建，278个模块；此后前端源码未变。最终实际运行资产集合SHA256为`9619f1eef505c1738d57c0a79d219d504e80d41cef56bb16222aad0cf37a03e7`，集成结果保存逐文件摘要。实施代理以实际api/session/serviceLogs源码完成14项直接断言，未生成测试文件。

本轮50个Go修改/新增文件格式检查通过；全仓另有21个既有未格式化文件，本轮没有改动。9个修改/新增Python验证入口语法通过，`business_json`5项直接断言通过。相关记录`.runtime/verify/service-logs/supplemental-checks.json`。

## 最终真实接口与浏览器

```powershell
python -B scripts/project_env.py -- python -B scripts/verify_service_logs.py --binary .runtime/verify/service-logs-build-final-20261222/nas.exe --worker-binary .runtime/verify/service-logs-build-final-20261222/nas-collection-worker.exe --root .runtime/verify/service-logs-final-20261222
```

**78项通过**：45真实API、19真实浏览器、12展示夹具、2资产身份。结果及断言分别在运行根的`result.json`、`assertions.json`。

- 使用实际Windows主服务、SQLite、采集执行端和Edge。监控请求向执行端能力接口透传同一trace，后续按trace查询取得两服务完成记录，状态为200且保留各自匹配路由模板。
- 初始化、健康、日志、401/403/404、跨站拒绝均验证响应头与JSON正文trace一致；规范来信保留，无效、重复头重生；实际浏览器请求头/响应头/正文三者一致。
- 来源、精确级别、中文关键词/字面正则字符、时间、数量截断、未知/重复/非法参数拒绝有效。匿名、只读成员和账号绑定不匹配均拒绝；成员无导航，手工哈希不能挂载日志页。
- 主服务和执行端真实重启恢复此前有限记录；执行端实际离线仍保留主服务结果并说明局部来源不可用。原静态字节、HEAD空正文、Range206与精确片段均保持。
- 原始DTO及journal中已知令牌、密码、未知路径/查询/头的canary零命中；浏览器控制台和存储不含已知凭据，页面未处理异常0。进程和浏览器清理成功。
- 375/768/1024/1440两主题无水平溢出，按钮至少44px，手机更多入口可达。8张实际数据截图已保存，已回读375浅色和1440深色原图。
- 自动刷新默认关闭；虚拟时钟验证15秒启用、受控可见事件验证暂停/恢复。注入长消息/503/迟到响应、12秒超时、在途卸载及会话变更同步清空分别验证，以上按展示夹具单列，不当作生产故障或真实跨标签切换证据。

## 最终既有功能回归

各项均使用相同最终主服务和前端资产，未将先前监控版本的通过结果移用于本轮。

| 入口 | 实际结果 | 运行根（`.runtime/verify/`下） |
| --- | --- | --- |
| `verify_monitor.py` | 62项：25真实API、21真实浏览器、14展示夹具、2资产身份 | `service-logs-monitor-final-20261222/result.json` |
| `verify_baseline.py --cases core` | 56项，真实FFmpeg、五媒体、鉴权、扫描、个人状态与SQLite快照 | `service-logs-core-final-20261222/run-manifest.json` |
| `verify_browser_download.py` | 38项，真实Range/OPFS逐字节、账号绑定和受控下载故障 | `service-logs-download-final-20261222/result.json` |
| `verify_video_player.py` | 40项，MP4/FLV/TS实际解码、Range、进度和账号释放 | `service-logs-player-final-20261222/result.json` |
| `verify_comic_reader.py` | 83项，605页实际接口、分组/跳页/进度/手机工具栏与缺页恢复 | `service-logs-reader-final-20261222/result.json` |

以上独立脚本命令均为`python -B scripts/project_env.py -- python -B scripts/<入口> --binary .runtime/verify/service-logs-build-final-20261222/nas.exe --root .runtime/verify/<运行根>`。core改用`--artifacts .runtime/verify/service-logs-build-final-20261222 --cases core`，显式传入本机FFmpeg/ffprobe，路径与前次监控验收一致。本轮未启用5GiB稀疏夹具，浏览器分片往返不能充抵多GiB验收。

## 实施专项与独立检查

- 共享包10组临时行为回归通过：trace/context/JSON、int64与数组、strict strip、writer能力/1xx/控制器、真实拒绝/异常/Range、slog分组/级别/字段名/值脱敏、查询/远端完整DTO、4MiB轮转和重启2000条恢复、并发读写及Close等待完成日志。证据`.runtime/verify/service-logs/shared-checks.json`。
- 后端6组临时专项通过：SQLite权限、固定来源聚合和helper404、实际2秒超时/1MiB/缺必填拒绝、strict helper保留大整数、upload添加trace后的64KiB预算、worker认证/数组、helper私有handler和关闭准入。证据`.runtime/verify/service-logs/backend-checks.json`。
- 独立检查修复远端typed解码无法区分缺失零值字段、日志字段名/组名可夹带秘密，复核后无剩余确定代码问题。见[检查报告](research/check-report.md)。临时Go测试源码全部清除，保留长期集成脚本。
- `git diff --check`及Trellis implement/check上下文验证通过。私有连接检查覆盖2313个受跟踪/未忽略文件及暂存内容，真实HostName/User零命中，私有文件被忽略且未跟踪；仅输出路径/数量。证据`.runtime/verify/service-logs/private-scan.json`。

## 中间轮次与边界

首轮`service-logs-precheck-20261222`在公共readiness精确比较健康对象时超时：新增顶层trace导致旧对象不相等。已将验证器限定为校验并去除可选顶层HTTP trace，再执行原业务精确比较；raw请求、嵌套实体、控制管道和持久化JSON不改变。预检第二轮62项通过，最终扩展为78项；不累加预检计数。首次全仓格式扫描发现21个既有文件，后续仅对本轮改动核验，无无关格式写入。

Windows无法创建临时软链接，journal符号链接运行子用例跳过，仅代码检查拒绝路径；CGO关闭且无gcc，race检测不可执行，均不算通过。helper仅定向HTTP handler、协议和交叉构建覆盖，未在Linux真实Unix socket/容器上运行。本轮没有目标NAS、真实外部下载器/网站、长期负载、断电持久化或实体移动设备验收。旧stdout、qBittorrent/Jackett原生日志、Docker daemon日志不属于聚合范围。目标部署与验收留待后续授权，连接统一用`ssh instabox`或本地私有记录。

交付：[summary.md](summary.md)；长期规则：[日志与trace契约](../../../../spec/backend/logging-guidelines.md)；用户说明：[服务日志](../../../../../docs/service-logs.md)。
