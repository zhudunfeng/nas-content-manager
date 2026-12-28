# 服务监控本地验证

验证日期：2026-12-22。任务保持 review；本轮没有提交、归档或部署。既有 JMComic 工作区改动保留，最终构建基于当前完整工作区。

## 最终产物与质量门

最终主服务：`.runtime/verify/nas-monitor-build/nas-final.exe`，SHA256 `d8470b31f06fc56d071b220f9e590cce85bc499a0a268919d6cc32b7da4d1394`。

Linux amd64：`.runtime/verify/nas-monitor-build/nas-final-linux-amd64`，SHA256 `ce338db44d850227be2a8130e6d0a8f3e10061621e3d5a1017fe4beef9a3b2c5`。

Linux arm64：`.runtime/verify/nas-monitor-build/nas-final-linux-arm64`，SHA256 `3cee502b6b6562b5a808ecc6ceed111e419f985b284732a4ebd27f6e89cd2963`。

前端资产集合 SHA256 `f05ed764c6b49875104c8c9b2b59958ed5d564cc62cba8572a91d017bd147968`，完整逐文件身份随最终集成结果保存。

- `python -B scripts/project_env.py -- npm --prefix web run build` 通过 Vue 严格类型与 Vite 生产构建，274个模块；此后前端源码未变。
- 最终 `gofmt -l` 无未格式化文件；经项目环境运行 Go 全仓 vet/test、Windows 构建和 Linux amd64/arm64 交叉构建全部通过。实际工具链 `go1.27.4 windows/amd64`，模块声明 Go1.26.0。
- 最终结构化质量门及源码身份：`.runtime/verify/nas-monitor-build/final-checks.json`。
- 全仓 Go test 在临时测试清源后报告 no test files，仅作包编译证据，行为证据见下文。

## 最终接口和浏览器

```powershell
python -B scripts/project_env.py -- python -B scripts/verify_monitor.py --binary .runtime/verify/nas-monitor-build/nas-final.exe --root .runtime/verify/nas-monitor-final-integration-1
```

**62项通过**：25项真实API、21项真实浏览器、14项展示夹具、2项构建身份。证据：`.runtime/verify/nas-monitor-final-integration-1/result.json`、同目录 `assertions.json`。

- 真实隔离 Windows 主服务、SQLite、文件系统容量、内存及两次CPU差分采样；创建媒体库、移走真实目录后局部未知、恢复真实目录后恢复指标。
- 匿名401、成员403、账号绑定401；普通成员无导航，手输哈希不会挂载监控页面；POST由既有API兜底返回404。
- 真实 Edge 登录及管理员入口，手动读取实际API；浏览器虚拟时钟验证15秒调度、单请求、关闭自动刷新、离开清理、真实退出清理。
- 375/768/1024/1440两主题无水平溢出，按钮至少44px，手机“更多内容与管理”进入页面。保存8张实际数据截图，已回读桌面深色和375px浅色原图。
- 受控503、空值、零值、六种服务状态、长路径、12秒超时、超时后迟到与仍在途卸载分别验证；受控visibility事件及session-changing通知验证暂停/恢复与同步清空。以上14项明确计入展示夹具，不能当作真实服务故障或实体标签页切换证据。
- 未处理页面异常为0，控制台/浏览器存储/DTO的已知凭据检查通过，隔离进程和浏览器已回收，`cleanupFailed=false`。

## 最终核心回归

将最终exe复制为 `.runtime/verify/nas-monitor-final-artifacts/nas.exe` 后执行：

```powershell
python -B scripts/project_env.py -- python -B scripts/verify_baseline.py --cases core --artifacts .runtime/verify/nas-monitor-final-artifacts --root .runtime/verify/nas-monitor-final-core-1 --ffmpeg D:/adunsoftware/ffmpeg/ffmpeg-master-latest-win64-gpl-shared/bin/ffmpeg.exe --ffprobe D:/adunsoftware/ffmpeg/ffmpeg-master-latest-win64-gpl-shared/bin/ffprobe.exe
```

五媒体、鉴权、扫描、用户状态和数据库快照 **56项通过**，实际使用FFmpeg；清单 `.runtime/verify/nas-monitor-final-core-1/run-manifest.json` 绑定相同最终exe SHA256。自有服务树已回收，本轮没有启用5GiB稀疏夹具，不能声称本次验证了大文件Range或优雅停服。

## 实施及审查专项

- 实施临时Go测试7组31子场景，以及16并发读者复用缓存；CPU计数差分/重置、容量语义、worker协议/64KiB边界、qB新鲜度、搜索configured、权限及只读路径、缺失目录均通过。证据 `.runtime/verify/nas-monitor-build/backend-checks.json`。这是审查前测试和产物记录，不与最终集成混称同一构建。
- 独立审查修复采集排队无法随context取消：mutex替换为可取消串行gate，不新增采样goroutine。取消和到期两类场景各20轮通过，取消后缓存与后续读取仍可用。证据 `.runtime/verify/nas-monitor-build/gate-review-checks.json`。
- `internal/app/monitor_temp_test.go`、`monitor_gate_temp_test.go` 均已清理；保留可复用集成脚本 `scripts/verify_monitor.py`。
- `git -c core.safecrlf=false diff --check` 和 Trellis implement/check上下文验证通过。
- 已按私有连接指南扫描全部2258个受跟踪文件、31个未忽略新增文件和暂存内容（0个文件），真实主机/用户名零命中；本地连接记录确认被忽略且未跟踪。证据 `.runtime/verify/nas-monitor-build/private-record-checks.json`，不输出实际连接值。

## 中间轮次与限制

初轮 `.runtime/verify/nas-monitor-integration-1` 把POST误期望为405，实际现有兜底为404；修正验证及契约，原失败保留。审查前完整53项及旧核心56项证据分别位于 `nas-monitor-integration-2`、`nas-monitor-core-1`，均不与最终62/56重复累计。

所有命令及浏览器继承项目 `.runtime/` 缓存与临时环境。未访问真实NAS、真实公网搜索来源或外部下载器；Linux仅交叉构建，未在Linux运行。未验证真实容器配额、物理盘/SMART、网络挂载卡死或长期多管理员性能。同步原生文件系统调用无法强制取消，已验证的gate取消只保证等待采集的请求可退出；页面超时不代表底层系统调用被终止。目标NAS验收仍待部署后完成，连接只使用 `ssh instabox` 或本地私有连接记录。

契约：[监控spec](../../../../spec/backend/monitor-contract.md)；交付结论：[summary.md](summary.md)；研究：[架构研究](research/monitor-architecture.md)。
