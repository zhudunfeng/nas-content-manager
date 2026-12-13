# 验证记录

## 执行结果

- `python -B scripts/project_env.py -- go vet ./...`：通过。
- `python -B scripts/project_env.py -- go test ./...`：通过。临时共享模型测试验证完整对象、null/重复/缺失/无效地址，完成后按项目要求移除；共享启动测试验证JMComic/UAV脚本压缩往返完全相同及24000字符预算，亦在执行后移除。
- `python -B scripts/project_env.py -- npm --prefix web run build`：通过，包含Vue类型检查与Vite构建。
- 主服务与worker均已构建到 `.runtime/jmcomic-address-settings-final-*.exe`。
- `verify_jmcomic.py --case address-settings`：最终72项通过，真实应用+worker+受控协议工具；地址配置持久/动态应用、实际更新回显、旧任务冻结、原四页漫画发布入库与阅读、重启、慢刷新来源CAS409，以及同秒相等/更早/更新微秒快照排序。
  - `.runtime/verify/jmcomic-address-settings-20261213T051728971189Z-a89039/result.json`
  - 同目录 `address-settings-evidence.json`。
- `verify_jmcomic.py --case core`：106项通过，基础搜索/预览、兼容幂等、取消恢复、诊断、发布/扫描/阅读/重启。
  - `.runtime/verify/jmcomic-20261213T045837522764Z-e54ce7/result.json`
- `verify_jmcomic_browser.py --case address-settings`：97项通过，pageErrors为空；实际表单保存、默认开启、恢复默认、实际API/图床/时间、失败保留、dirty阻止刷新、四尺寸双主题、键盘与Escape。
  - `.runtime/verify/jmcomic-address-settings-20261213T044807122901Z-b3b65c/browser-address-settings-130009/result.json`
  - 同目录八张 `addresses-{width}-{theme}.png`，已查看375浅色截图。
- `verify_jmcomic_bridge.py`：真实锁定2.7.12依赖离线通过。替换域名文件/setting传输响应，保留真实选项解析、客户端发现、图片域名选择；验证API/图床两个开关四种组合及实际回显对象。原下载/恢复/坏图/完整性断言一并通过。
  - `.runtime/verify/jmcomic-real-bridge-0d124d7237384a6db9c1068c713e8710/report.json`
  - 最终压缩bootstrap14794字符，低于24000；真实独立Python子进程probe通过，无真实目标站点网络请求；新增UTC微秒时间断言通过。
- 最新worker `--check-jmcomic` 指向仓库内安装锁定依赖的私有venv：实际Windows Go worker启动Python成功，显示2.7.12。`pip check`通过。
- `task.py validate` 与 `git diff --check`通过。
- 最终只读复核：同秒并发P3已解决，未发现其余阻断问题；前端弹窗持有独立编辑来源快照，列表轮询不会覆盖手动刷新结果。

## 失败证据与修复

- 最初共享模型测试因缺少新模型/校验失败，补实现后通过。
- 真实依赖离线专项最初明确失败“桥接尚未支持动态地址配置”，补入桥接覆盖逻辑后通过。
- 回显专项对旧应用返回404，证明旧版没有刷新路由；随后新版本68项通过。
- 新增脚本导致Windows原始 `-c <script>` 超出CreateProcess命令长度，worker未启动probe。复用UAV zlib/base64逻辑提取为 `fixedBridgeProgram`，真实worker和Python子进程均验证通过。
- 四组合验证初次因同进程上游APP_COOKIES缓存不再调用setting而失败；测试显式清除每组合的缓存，模拟实际每次独立Python子进程，未改变生产认证逻辑。
- 最终只读复核发现秒级时间和允许相等时间写回会造成同秒迟到观察覆盖。新增用例先对旧应用失败复现；桥接改为UTC微秒，服务端只接纳严格较新时间，最终72项通过。离线预览比较同步排除独立变化的观测时间，仅断言漫画内容与地址语义。

## 边界

本次没有访问真实漫画站点、部署Docker/NAS或更改真实来源数据。浏览器失败保留场景的502是单独UI拦截；执行端故障/坏观察由独立集成覆盖。能力与来源GET不会隐式联网。证据路径均为本机忽略目录，非发布资产。
