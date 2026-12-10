# MoviePilot 目标部署只读验收器

脚本：`.runtime/deploy-instabox/verify_moviepilot.py`。上传目标部署根的 `.runtime/deploy/` 后，通过 `python3 -B scripts/project_env.py -- python3 -B .runtime/deploy/verify_moviepilot.py` 运行；依赖前序 `initialize_bt.py`、实际 `moviepilot-baseline.json` 和原任务 `moviepilot-task.json`。

验收读取实际 Docker、助手持久任务、匿名 HTTP 和只读 SQLite，不创建账号、NAS 来源、下载或整理任务。固定摘要、安装归属、全部旧容器ID、唯一新增组件、精确四挂载、两个独立命名卷及 NoCopy、固定回环端口、网络/安全/日志/环境/入口、主应用原只读映射和媒体根均需满足。卷授权 nonce 只通过助手授权普通文件的 Docker 归档在远端内存核对；证据省略 nonce、完整环境、用户名、密码和 API Key。

结果写远端 `.runtime/deploy/moviepilot-verification.json`。`moviepilotInitialized` 如实记录当次初始化状态；容器/匿名健康不等于认证接入，脚本固定保留 `authenticatedIntegration:"pending"`，需要主代理在后续正常鉴权接口验收中补充独立证据。用户可能同步保存来源，所以 `collection_sources` 只记录前后数量，不把变化当部署失败。首位管理员必须保留启用、账号数不能减少，NAS 下载/采集任务数量应与基线一致。

`prepareCollectionData` 当前实现会创建四产品的 `library/<component>` 空目录。本脚本只检查本组件 `/library/moviepilot` 的 UID/GID 和0755权限，不把其他空目录误称为组件安装或自行删除它们。来源：`internal/enginehelper/collection_volumes.go:177`。

本地只运行语法和静态来源核对，不将本地 AST 成功描述为真实目标验收；真实执行由主代理完成。失败信息仅包含脚本自有断言或异常类型，stderr和上游响应不外传。没有新建单元测试文件。
