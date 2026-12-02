# 家庭共享最终验证

日期：2026-11-30（Asia/Shanghai）。源码基线 `security@31c1b1e720df5aaa7fd7c4e7d361d5913ab2903c`，本轮修改未提交。当前任务进入review，未归档；前一JMComic任务不变。

## 产物身份

- Windows：`.runtime/bin/nas-family.exe`，21,748,736字节；SHA-256 `fb9b5bca7eb4fa0f9f830e25dbec3adf0cbbce07e7a5c6b5473c1b2df7a08eb8`。`.runtime/bin/family-final/nas.exe`逐字节相同。
- 最终网页：`web/dist`，资产清单由两个浏览器结果逐文件记录；集合摘要 `1d3aaabfcee68fcd6a0c4054b3d5d10766a4b57da21ee68e883846864d84eb2d`。入口 `assets/index-Bezlw5I3.js`，家庭共享 `assets/FamilySharing-2fYj4-PD.js`，阅读器 `assets/ReaderDialog-mc0Aw7CI.js`。
- Linux交叉构建：`.runtime/bin/family-final/nas-linux-amd64`（21,536,604字节）、`nas-linux-arm64`（20,232,495字节）。未在Linux或ARM运行。
- 所有本地命令及新浏览器经 `python -B scripts/project_env.py -- ...` 继承项目环境，缓存/临时目录在 `.runtime`。验证只启动本轮自有回环服务和临时账号，没有操作用户安装或既有服务。

## 最终真实后端回归

四组精确命令、行为范围及修复过程见[回归交付](regression.md)，均为同一最终程序：

| 结果文件（均位于 `.runtime/verify/`） | 结果 |
| --- | --- |
| `family-20261130T083517285372Z-214d5a/result.json` | passed，329项 |
| `account-20261130T083814787128Z-8108a1/result.json`，同根`offline/result.json` | passed，169项＝83＋86 |
| `backup-store-20261130T083731436063Z-2a765e/result.json` | passed，18项 |
| `backup-20261130T083519749568Z-7a698b/result.json` | passed，38项 |

共554项，全部结果已读回、产物摘要一致。覆盖真实schema6→7保留、默认无授权与多成员个人状态、直接资源/HEAD/Range/全部管理路由、严格JSON/CAS/旧会话撤销、共享Cookie冲突绑定的无副作用拒绝、本人改密会话、重启、快照、Windows真实Console/ACL与离线5/6/7。两组备份提供正常停止证据；家庭验证使用AccountHarness自有树回收，不将其称为优雅停服。

基础媒体命令：

```powershell
python -B scripts/project_env.py -- python -B scripts/verify_baseline.py --suite local --cases core --artifacts .runtime/bin/family-final --root .runtime/verify/family-core-final --ffmpeg D:/adunsoftware/ffmpeg/ffmpeg-master-latest-win64-gpl-shared/bin/ffmpeg.exe --ffprobe D:/adunsoftware/ffmpeg/ffmpeg-master-latest-win64-gpl-shared/bin/ffprobe.exe
```

`.runtime/verify/family-core-final/run-manifest.json` 为passed，44项，真实本机FFmpeg/ffprobe、五媒体/认证/状态/快照。未启用大稀疏文件选项，不能写成52项。core所复制网页早于最终构建，网页摘要与上表不同；只使用它的后端证据，不据此宣称最终网页换号通过。

## 最终浏览器

```powershell
python -B scripts/project_env.py -- python -B scripts/verify_account_browser.py --binary .runtime/bin/nas-family.exe --root .runtime/verify/family-account-browser-final
python -B scripts/project_env.py -- python -B scripts/verify_family_browser.py --binary .runtime/bin/nas-family.exe --root .runtime/verify/family-browser-v5
```

实际Edge `158.0.4370.45`。两个结果均passed、cleanupFailed=false，使用上面的Go摘要和最终前端摘要，复制后与验收结束再次核对资产不变。

- `family-account-browser-final/result.json`：138项＝真实应用/浏览器122＋presentation-fixture14＋artifact-identity2。两个实际上下文完成真实登录、分页、错误旧密码400保留登录、撤销指定/其他/当前会话与改密撤销旧Cookie。四宽度双主题、敏感字段清理/隐藏、键盘弹窗与Escape/焦点、控制台和存储检查通过。
- `family-browser-v5/result.json`：80项＝真实应用/浏览器71＋presentation-fixture7＋artifact-identity2。四上下文及同上下文新标签；网页实际创建成员、编辑库授权、重置密码、停用/恢复与重新登录，真实成员收藏操作及标签/进度请求相互隔离、零授权空态，成员不加载管理API，管理哈希返回home。真实跨标签退出清理旧内容；受控旧列表401、进度队列和logout503迟到不污染新账号。
- 家庭管理在375/768/1024/1440和深浅主题下验证表单边界与44px非复选框控件；成员内容页四宽度稳定绘制后严格检查无溢出。截图不含密码；已人工查看`family-browser-v5/family-375-light.png`、`family-1440-dark.png`和`family-account-browser-final/account-dialog-375-light.png`。家庭截图为整节截图，固定导航在长图中仍可见，不能将截图拼接覆盖当成表单永久遮挡。
- 原始console/DTO/storage和Cookie只在内存扫描，不保存带秘密的Playwright异常文本。服务日志由共享夹具脱敏，不据此冒称原始服务日志秘密扫描。SQLite/hash/夹具保留本机私有证据，不整体上传。

## 静态、构建和审阅

- 实现及独立检查均运行 `go vet ./...`、`go test ./...` 退出0。当前Go套件为`[no test files]`，只计编译/类型。身份实现的3项临时Go行为测试通过，见`.runtime/verify/family-identity-unit-20261130.log`，覆盖迁移保留/FK失败回滚与恢复、事务管理/CAS/迟到登录、多用户离线找回；源码已删除。
- 所有变更/新增Go文件`gofmt -l`无输出；最终Windows构建和两个Linux交叉构建通过。
- 最终 `npm --prefix web run build` 包含`vue-tsc --noEmit`，192模块构建通过；最终网页随后完成上面两组浏览器，未再改业务源码。
- 37个 `scripts/verify*.py` 经`ast.parse`通过；`git diff --check`退出0，只有LF/CRLF提示。Trellis上下文validate通过。
- 本任务文档与验证记录新增章节的相对链接已核对。检查整篇历史`docs/verification.md`时发现原有11-26任务路径已失效（如`../.trellis/tasks/archive/2026-11/11-26-bt-windows-native/research/backend-validation.md`）；该历史链接不属于本次新增，保留原文，未把全篇旧链接检查宣称通过。
- [独立质量记录](quality.md)核对backend与frontend并复查三项修复。CodeGraph优先检索，后续`codegraph sync .`成功更新38个变化文件、1263节点；最终事实仍由当前源码及真实结果确认。

## 保留失败与诊断

- `family-browser-initial`：8项后触控尺寸断言失败，取消按钮36px；明确补44px后新根重测。
- `family-browser-v2`：38项后成员管理哈希未规范失败；修复restoreHash和同view导航哈希，重新构建。
- `family-browser-v3`、`family-browser-v4`：均46项后小屏几何失败。v4精确几何显示scrollWidth512，紧接截图宽375且工具条完全在屏内，证明读到了视口更新前的布局。验证器只增加双requestAnimationFrame等待，不放宽边界；v5四宽度严格通过。恢复账号后的卡片检查限定最近添加`.media-grid`，避免把正常继续阅读架与最近添加的同一内容重复显示误判为授权泄露。
- 独立审阅另发现旧logout catch可能在新账号登录后清理其状态，成功/catch分支均补代次检查。最终v5受控旧退出503覆盖该调度；不把受控结果算真实后端退出。
- 后端两次验证夹具适配失败（新增users序列、Console旧白名单）及旧程序295项的精确路径见[regression.md](regression.md)；未混入最终554项。

## 未执行与后续

实体NAS、Linux/Docker/ARM执行、真实挂载/ACL、掉盘/断电、多人规模/吞吐、浏览器视频解码、干净Windows普通用户与正式升级发行仍未执行。交叉构建不替代运行；短字节Range只证明协议。已准入流允许完成，不承诺撤销已经下载的数据。公网注册/邀请/SSO、游客链接、按文件ACL和家长分级不在本次需求。

后续按目标设备环境执行现有基线与家庭集成脚本，补部署升级和权限实测。当前代码与本机验收可供review；未自动提交、归档或制作发行包。
