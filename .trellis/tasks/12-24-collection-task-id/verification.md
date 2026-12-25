# 采集任务 ID 展示验证

验证日期：2026-12-24。本地实现验收，未部署。

- `python -B scripts/project_env.py -- npm --prefix web run build`：Vue 严格类型检查和 Vite 生产构建通过。
- 独立审查未发现需修复问题，见 [research/check-report.md](research/check-report.md)。
- `python -B scripts/project_env.py -- go build -o .runtime/verify/collection-task-id-build/nas.exe ./cmd/nas`：构建本次浏览器使用的真实主应用，通过。
- `python -B scripts/project_env.py -- python -B .runtime/verify/collection-task-id-browser.py`：24 项检查通过，使用隔离 SQLite、真实任务 API、本地 TXT 登记入库和 Edge。结果位于 `.runtime/verify/collection-task-id-20261224T224459/result.json`。
- 375、768、1024、1440px × 明暗两主题：完整任务 ID 与真实详情数据一致，文本可选择，页面、弹窗与表单均无横向溢出。
- 详情读取失败时保留 ID、恢复真实读取后 ID 一致，Escape 关闭后焦点恢复任务入口；浏览器未处理异常为 0。
- 截图：同一运行根的 `task-id-375-light.png` 与 `task-id-1440-dark.png`；已回读手机浅色原图。
- `task.py validate` 和 `git diff --check` 通过。无新增单元测试文件，未修改后端代码或 API。

详情 503 是明确的浏览器受控响应；不代表生产发生过故障。实际任务为本地只读文本登记，未执行真实站点下载或目标 NAS 验收。任务操作与轮询逻辑未改动，其任务身份不变由代码审查核对，本轮未重新执行所有适配器的重试与取消流程。自有浏览器、应用与测试下载器均随脚本退出关闭。
