# OCI 回收站写入权限独立检查

## Findings (fixed)

- File：`.runtime/deploy/oci-recycle-20261219/probe.py`
- Issue：代表父目录可能同时是另一个已索引漫画的实体目录，临时探针会改变该真实实体目录时间。
- Fix：实施代理按审查建议加入 `representative_parents()`，排除所有已索引目录实体，分别选择安全漫画/视频父目录；审查代理只维护本记录，没有覆盖实施文件。

`probe.py`、`apply.py`、`verify.py` 最终稿已完成发布前审查，未发现剩余执行阻断。最新 `apply.py` 已显式导入 `Callable`。

## Findings (not fixed)

无尚未修复的阻断问题。父代理已完成配置切换、发布后的写探针及公网验证；审查代理独立核对任务内 `apply-result.json` 和 `verification.json`，结果均通过。没有发生需要进一步调查的业务快照差异。真实用户的登录界面回收操作仍由用户重试，未代用户移动实际媒体。

## 已核对事实

- 已读取本任务 `prd.md`、`check.jsonl` 及所列回收、OCI 运行、检查和收尾规范，并对照历史 Instabox 权限修复；历史目标事实没有替代本轮 OCI 验收。
- 独立汇总 `before.json`：129 个采集漫画/视频父目录均由 UID/GID1000 所有、权限0700，实际 `/collection/complete` 挂载却为只读；另3个上传视频父目录所在 `/uploads` 已可写。应用实际身份为1000:1000。
- OCI 机器覆盖在正确的 `collection/data/complete` bind 源上硬编码 `:ro`，未引用 `COLLECTION_ACCESS_MODE`；仅在 `.env` 增加该变量不足以改变最后覆盖。错误日志两次均归类为 `read-only file system`，没有账号不匹配证据。
- 预期最小修复是该子挂载采用 `${COLLECTION_ACCESS_MODE:-ro}`，仅本实例 `.env` 显式启用 `rw`；父 `/collection` 状态根和其他只读根必须保持原权限，真实 complete bind 源不能被删除或替换成整个 named volume 根。
- 不需要产品代码/镜像重建，不递归改变权限，不代用户移动真实媒体或清理真实回收站。
- `probe.py` 默认模式在实际应用UID下检查129个采集父目录的 `test -w/-x`；挂载仍只读时，另外对漫画/视频代表父目录执行预期失败的独占创建尝试，意外创建成功会精确删除自身文件后失败。发布后的写探针只使用漫画/视频各一个安全父目录中新建的高熵隐藏 `mktemp` 目录，在该目录内部移动 `.bin` 文件和含 `.bin` 页的平铺目录，核对身份/大小/字节后逐成员 `rm/rmdir`，不调用真实删除API、不碰真实 `.qiku-recycle-bin`。前后父目录成员集合还会核对，避免把清理失败记作通过。
- 状态根 `/collection`、`/collection/private-state` 的拒写探针采用独占临时文件名；意外创建成功时只删除自身文件并失败，不把写成功当作正常。路径按最长真实挂载映射并拒绝链接/逃逸。
- `apply.py` 候选渲染始终固定 `--project-directory` 为实际部署根，独立候选环境只替换 `COMPOSE_FILE` 中的机器覆盖位置；完整有效配置比较只忽略主应用完成子挂载的 `read_only`，显式确认真实源路径保持、父状态挂载仍只读。`preflight.json` 已证明这套候选在实际服务器通过，生产配置当时未改变。
- 应用前保留私有 `.env`/机器覆盖原文及在线 SQLite 一致性备份，捕获业务不可变事实、媒体身份/大小/时间、worker及上传设置摘要。第一笔配置写入前再次比较原文件；只重建同一镜像 `nas`，不构建或重建其他13个容器。
- 异常恢复逐文件接受原文或本轮候选，拒绝覆盖后续编辑；两个恢复步骤独立执行，保留明确失败列表，再校验原有效配置并重建同镜像主应用。不自动恢复旧数据库或移动/清理用户媒体。脚本捕获失败后可能正常退出，必须检查返回JSON `passed` 及恢复事实，不能只看命令退出码。
- 应用后权限/容器/正式配置不满足要求时回滚；业务快照和受保护文件的差异或观察异常则记录 `businessComparisons`、`requiresReadOnlyReview` 和私有错误类型，交由只读复核，不因正常并发下载/回收而把已通过的RW权限恢复成只读。`passed=true` 仅证明配置应用成功，不能单独证明业务数据稳定。
- `verify.py` 只读核对正式文件、候选完整配置、唯一子挂载差异、原Caddy/HTTPS配置、同镜像nas和其他13个容器。它严格比较切换快照，再复查129个父目录可写，复用两组已完成的移动/恢复/清理探针与两个状态根拒写结果，不重复移动探针。业务差异会阻止验收通过，但该脚本没有回滚/修改业务的行为。
- 公网验收要求三个NAS域名分别通过正常CA/SNI的源站/公网健康、页面200、Cloudflare身份及匿名回收列表/设置读写401，并保持MoviePilot页面、n8n就绪和四种既有注册保护路径。没有创建生产账户/会话或调用真实媒体回收API；通过后仍需用户重试真实界面操作。

## Verification

- Lint：最终6个脚本 `inventory.py`、`invoke.py`、`remote.py`、`probe.py`、`apply.py`、`verify.py` 均通过Python3.8 AST、只编译不执行和尾随空白检查；23个方法的中文文档及入参/出参注解完整。全部通过 `python -B scripts/project_env.py -- python -B -` 执行；`git diff --check` 通过。既有 `.codegraph/daemon.pid` 的换行提示与本任务无关。
- TypeCheck：无独立mypy/pyright配置，未运行专用类型检查器；显式类型静态检查通过。本次没有产品代码/前端修改，不以未运行的Go/Vue检查充当证据。
- Tests：独立执行本地JSON断言核对4份证据：`permissions-before.json`、`preflight.json`、`apply-result.json`、`verification.json`；前后权限、应用/最终验收中的容器、数据库和探针结果完全一致，所有断言通过。下列为父代理远程执行、审查代理只读复核的实际验收，审查代理未自行执行远程命令。

## 最终验收证据

- `apply-result.json` 为 `passed=true`、`operation=apply`、`rollbackErrors=[]`；在线数据库备份完成。完整有效配置仅完成子挂载只读标志变化，镜像保持，只重建nas，其他13个容器身份、镜像、环境、挂载保持且全部运行。
- `permissions-before.json` 与应用前权限结果相同：实际UID1000:1000下129个父目录不可写。应用后与最终验收结果相同：同样129个父目录均可写，漫画/视频两组自有文件与目录的移动、还原、字节/身份保持和精确清理均通过，两个状态根的写尝试全部被拒绝。
- `businessStateStable=true`、5项 `businessComparisons` 均为true、`requiresReadOnlyReview=false`。最终数据库事实与切换快照一致，schema12、完整性ok、外键违规0；媒体事实、worker私有状态及上传设置保持。
- `verification.json` 为 `passed=true`；三个NAS域名源站/公网证书、Cloudflare身份、健康及页面均通过，9项匿名回收接口门禁均401。MoviePilot页面和n8n就绪均200，4项既有注册门禁均401。
- `realMediaMoved=false`、`realMediaRecycleAPICalled=false`、`administratorOrSessionCreated=false`。本次证明的是实际应用账号的文件系统前提和线上服务保持，没有声称已替用户完成真实媒体回收。未生成需清理的临时单元测试类。

共享 `.trellis/.current-task` 在检查开始时已切换到另一个会话的 `12-19-comic-series-plan`；本检查按父代理明确指定的回收任务路径执行，不更改该指针或其他会话文件。
