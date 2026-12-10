# 漫画阅读分组与页码验收

## 范围

- Windows 本机 Edge 无头浏览器，复用已构建真实 Go 主服务及本次前端生产构建副本。
- 隔离数据、账号和 605 张真实 PNG 漫画页，由正式媒体库创建、扫描、鉴权漫画接口提供。
- 样本包含竖图、横图和长图，不访问漫画网站、下载执行端或用户实例；不代表 NAS 实机或吞吐性能。
- 命令均经 `python -B scripts/project_env.py -- ...`，浏览器和服务继承仓库内缓存环境。

## 中间失败记录

- `.runtime/verify/comic-reader-initial/result.json`：3 条前置断言后，脚本对隐式 label 使用 `exact=True`，将下拉框内选项文字计入标签导致找不到“阅读模式”。已将阅读模式/方向/页码选择器改为匹配其标签文字；这是脚本定位问题，不记作产品缺陷或通过。
- `.runtime/verify/comic-reader-groups/result.json`：5 条断言后真实复现显式跳至零起始 299 页，却被观察器回退到 297 页（显示 300 → 298）。说明大分组、懒加载和组末滚动边界下旧观察器行为不足；作为修复前证据保留，不计入通过数。
- `.runtime/verify/comic-reader-final/result.json`：12 条断言后，自定义250页输入没有生效。Vue对原生number输入的`v-model`隐式转成number，运行时与声明的字符串草稿不符，字符串解析异常。修正为显式读取原生输入的字符串值；失败证据保留，不计入通过数。
- `.runtime/verify/comic-reader-final-v2/result.json`：67条断言通过后，在844×390横屏错误态中阅读区域被挤至近零。真实HTTP诊断复验`.runtime/verify/comic-reader-http/result.json`同样停于67条，并记录2406次页图503：原生lazy没有应用并发上限，大组切换和重排超出服务端4阅读槽位。两轮均未作为完整通过证据；据此增加近屏有界直img调度及小高度布局修复。

## 最终结果

2026-12-08 最终命令退出0，**80项断言通过**，未重复累计此前79项或中间失败运行的断言：

```powershell
python -B scripts/project_env.py -- python -B scripts/verify_comic_reader.py --binary .runtime/bin/jmcomic-title/nas.exe --root .runtime/verify/comic-reader-retry-final
```

- 最终证据：`.runtime/verify/comic-reader-retry-final/result.json`、`assertions.json`、验证脚本副本和9张截图。结果为`passed=true`、`assertions=80`、`cleanupFailed=false`、`unhandledErrors=0`、`realApplication=true`、`networkFixture=false`。
- 605页真实漫画覆盖300/300/5分组、组内滚动与组尾短横图、上一/下一组、跨组跳页、改250页保留当前第605页，以及1/1000边界和0/-1/1001/2.5/空值拒绝；非法草稿保留原分组和已保存配置。
- 覆盖损坏存储、存储读取/写入异常、关闭后的API进度604（零起始）、重开及刷新恢复、键盘、RTL、375/768/1024/1440宽度、明暗主题和单页/双页/连续模式。
- 正常阅读流程页图HTTP错误为0，全程503为0。主动删除隔离夹具末页产生一次预期422，恢复文件后点击实际重试入口，图片成功读取且保持第605页；最终`imageHttpFailures={"422":1}`仅记录这一故障注入。
- 四宽度与双主题8张截图及`reader-landscape-error.png`保存在最终目录；已人工回读最终375浅色、1440深色和横屏错误态原图，另回读同业务构建的bounded-final八图拼图及375深色、1440浅色原图。页码贴实际图片右下角，未见横向溢出；横屏错误态保留正文和重试入口。
- `.runtime/verify/comic-reader-bounded-final/`此前79项通过，后续同业务构建补充真实恢复重试成为本次80项，二者不重复累计。自有浏览器及隔离服务均已回收。

## 工程检查与资产身份

```powershell
python -B scripts/project_env.py -- node D:/adunsoftware/nodejs/node_modules/npm/bin/npm-cli.js --prefix web run build
```

- 最终严格`vue-tsc --noEmit`和Vite生产构建退出0，转换212模块。项目未定义独立lint脚本；差异空白检查不作为独立lint工具证据。
- `ReaderDialog-D-Yd39ip.js`：SHA256 `4eec433edf7a7a98c784dba5e2e65ea7e415af013c58ad5efba7aea0ac7b7db7`。
- `index-COYzeo3d.js`：SHA256 `1b6c78f7fe4aa27de7c434c357f700560fc0abd7dff933065d6b4ecb3ee0577a`。
- `index-CSQjpXO5.css`：SHA256 `b968e1947811d2cc1d71666a00e6b34547c1771bba82b2ec8b531cc94f4610ac`。
- 前端完整集合SHA256 `610c1cb6ca9441751083897d8ddb66386ff14176cb67774ceeab9393dfe5ac20`；最终验证脚本SHA256 `0767cfb8f7c3ee0a6aa22ddb36d8d47c81d1ec07d3cfed08fab42f02669bf23d`。验收后已回读当前构建及脚本，与最终结果身份一致。
- 复用真实服务`.runtime/bin/jmcomic-title/nas.exe`，SHA256 `b6cfd45b203dc7adb045c07aad19fa64fc9e2c0bbb5677b81314400d56f0918d`；通过独立`NAS_WEB_DIR`提供本次前端副本。本次无Go改动，旧内嵌前端不参与页面验收。
- Python AST、`git diff --check`和Trellis上下文校验通过。无新增临时单元测试源码或测试类；保留`scripts/verify_comic_reader.py`作为集成回归入口。独立定向检查及其边界见[审查记录](research/check-report.md)。

## 范围限制与状态

- 本机隔离真实应用验收不等于真实NAS、Docker、Linux运行、慢网络或多用户容量验收；未访问上游漫画站点。
- 单实例图片队列使用一个活跃原生请求；同组曾近屏入队的挂载页离屏后仍可能读取，网络停滞时等待浏览器真实结束。没有虚拟滚动或跨设备配置同步，不承诺全局多用户永不503。
- 当前任务进入review，未自动提交、部署或归档。长期交互及加载契约已写入`.trellis/spec/frontend/app-contract.md`。
