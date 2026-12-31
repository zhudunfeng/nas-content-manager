# 管理员后台任务轮询验证

## 已执行验证

- `python -B scripts/project_env.py -- npm --prefix web run build` 通过，包含 `vue-tsc --noEmit` 和 Vite 生产构建。
- `python -B scripts/project_env.py -- python -B .trellis/scripts/task.py validate 12-31-admin-job-polling` 通过，Trellis implement/check context 均有效。
- `git diff --check` 通过。
- 2026-12-31 使用本地 Vite 和 Playwright 运行组合式函数浏览器回归，API 由浏览器内受控响应提供。活动间隔 10 秒、空闲间隔 30 秒、最大同时在途任务请求数 1。活动轮询没有读取媒体库或统计，任务结束后媒体库、统计和目录各刷新一次。
- 同一回归覆盖显式取消后的即时刷新、轮询失败后恢复、会话代次变化与工作区重置后的迟到响应隔离、非管理员不启动轮询、隐藏页暂停、隐藏期间旧响应丢弃和恢复后即时检查。结果为 `.runtime/verify/admin-job-polling/browser-result.json`。
- 浏览器回归无页面错误；受控失败用例产生一条预期的后台任务状态读取警告，之后的恢复检查通过。

## 验证边界

浏览器回归使用受控 API 响应，验证前端调度和状态投影，不代表真实后端、目标 NAS、长期负载或生产吞吐验收。验证用 HTML 临时文件已清理。
