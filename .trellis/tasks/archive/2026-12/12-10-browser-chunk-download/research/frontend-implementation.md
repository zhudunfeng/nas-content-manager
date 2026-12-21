# 浏览器原文件下载前端实现

## 实际交付

- `web/src/browser-download.ts`：同源账号绑定的 HEAD、串行 8 MiB 分片读取、固定分片数组、严格 206/范围/长度/版本/编码校验、每请求 60 秒超时与最多 3 次网络重试、最终 HEAD 复核、位置写入、完整提交及异常中止。
- `web/src/original-download.ts`：64 MiB 阈值与实际安全上下文/选择器能力检测；点击首个 await 前打开选择器；全局单任务、只读 Vue 状态、用户取消、账号切换及离页清理、明确原生下载回退。
- `web/src/components/OriginalDownloadButton.vue`、`OriginalDownloadStatus.vue`：共享入口、实际写盘进度、取消及保存结果提示，中文无障碍标签与现有主题令牌。
- `web/src/App.vue`、`ReaderDialog.vue`、`VideoPlayer.vue`：详情、阅读器信息和错误、音乐、视频错误全部复用入口。关闭阅读器后由主页面固定状态条显示继续下载。

## 复用决策与限制

- 每片先有界读取并完整校验，成功后才写盘；磁盘错误位于网络重试函数之外，不自动重试写入。
- Item.size 仅决定是否选择分片路径，实际长度由 HEAD 给出。HEAD 与每片都绑定 Cookie 和 `X-Qiku-User-ID`；读取、文件选择、写盘和提交后均核对账号代次。
- 原生回退使用 `download=1&downloadUserId=<公开账号编号>` 的固定同源 URL，不构造整文件 Blob，不宣称能由页面控制原生下载进度或取消。
- 取消发生在原生 close 之前时放弃临时写入；保存阶段禁用用户取消。如 close 开始后失败，则显示结果未确认，要求检查目标文件，避免误报未保存或盲目重试。
- 最后 HEAD 复核缩小读取期间变化窗口，但元数据版本无法识别同大小且刻意保留 mtime 的改写，也不是不可变快照或内容哈希。
- 账号切换后清空 UI，但旧任务释放写入资源前保留单下载槽。页面关闭后的浏览器文件系统清理由浏览器尽力完成，不能承诺持久化断点或后台持续下载。
- 漫画图片目录不渲染原文件下载按钮；CBZ仍可下载。数据库快照不套用跨请求分片。

## 已执行验证

- `python -B scripts/project_env.py -- node D:/adunsoftware/nodejs/node_modules/npm/bin/npm-cli.js --prefix web run typecheck`：第一次通过；最终小改后再次执行。
- 相同环境 `--prefix web run build`：通过，233 模块，生产构建完成。
- 执行后未新增或遗留临时单元测试源；浏览器集成由独立验证代理执行，并区分 OPFS 真实写盘替身与原生文件选择器人工验收。

## 后续交接

- 独立 reviewer 继续审查传输取消、选择器竞态、提交边界和前端布局，并在修改后重新构建。
- 浏览器集成验证与后端协议验证由主任务汇总，不将当前编译通过当作分片字节正确性的验收证据。

## 来源

- 本任务 `prd.md` 与 `research/browser-download.md`。
- `.trellis/spec/frontend/app-contract.md`、`frontend/video-playback-contract.md`、`backend/runtime-contract.md`。
