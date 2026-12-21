# OCI 原机构建发布独立审查

## Findings (fixed)

- `candidate.py`：候选初稿仅按提交与源码标签识别镜像。经父代理/独立审查提醒，实施代理已增加实际 `imageId == build.imageId`、提取二进制摘要等于 `build.binarySha256`，并要求构建 `complete && passed`；避免标签相同而候选与构建终态不一致。审查代理未覆盖实施代理文件。
- `rollout.py`：原始文件复制到私有回滚目录后，实施代理按独立审查意见增加备份字节摘要与 `source_plan.beforeSHA256` 比较；与发布前逐笔复核组合，避免复制瞬间并发编辑使保存的旧字节偏离恢复计划。
- `verify.py`：停机副本的 SQLite 检查明确只允许本轮 OUT 内的隔离副本使用可写挂载，以便 SQLite 管理 WAL/SHM；生产数据库路径仍固定只读。该修正已由实施代理完成并复核，避免重复历史只读目录故障。

## Findings (not fixed)

无未修复阻塞。默认发布及最终目标验收已通过，下方引用独立复核过的实际证据；未执行完整回退演练。

## 已核对的具体路径

- 当前任务 PRD、check.jsonl 指向的规范、`research/release-scope.md`、`staging.json`，以及 `prepare.py`、`inventory.py`、`stage.py`、`build.py`、`progress.py`、`candidate.py`。
- 本机仅冻结源码，`git -c core.autocrlf=false archive` 后每个归档成员与 `git show` 原始对象字节核对。服务器独立 staging 核验 445 个文件；422 项仅换行表示差异不作为发布产品变更，13 个语义变更属于上传主应用/前端和文档/验证脚本。不会为此替换 worker/helper 或批量修改线上换行。
- 构建在 OCI 本机 ARM64 Docker 执行；Go 检查容器只使用构建镜像和临时缓存，不挂生产状态。结果分阶段记录真实退出码，失败写 `passed=false`，不能仅凭 PID 报成功。
- 候选提取容器未启动；运行测试的可信旧 worker 镜像无网络、无公开端口、无 Docker socket、无生产数据/凭据挂载。冻结源码和候选只读，只有本轮 `.runtime` scratch 可写；测试建立的账号仅属于夹具库。
- 已按实际 `verify_upload_settings.py`、`verify_uploads.py`、`verify_baseline.py` 核对 `--root`、`result.json` 路径、`artifact.sha256`、`assertions`、`cleanupFailed`、`payloadRetained`。`settings` 与 `lifecycle` 的读取约定正确；验证不需要在本机 Go/npm 构建。
- 已经 Codegraph 优先检索并核对 schema1/3/7/11/12：`verify.py` 数据库查询中的账号、媒体库、媒体、采集任务和上传字段均存在。父代理随后用相同 helper 做真实只读线上预检并通过 `preflight.json`；不以静态推断代替目标数据库证据。

## Verification

- Lint：通过项目环境包装运行 Python 3.8 AST 解析及不执行编译，覆盖上述六个初始构建/候选脚本；`git diff --check` 通过。既有 `.codegraph/daemon.pid` 换行提示未修改。
- TypeCheck：本轮临时 Python 运维脚本无独立 mypy/pyright 配置；已审阅方法参数/返回注解，不声称运行独立静态类型器。真正 Go 检查和 Vue/TypeScript 构建由父代理记录 OCI 执行证据。
- Tests：父代理已记录 OCI 候选共 134 项通过（上传设置 78、生命周期 56）。该证据属于实际候选镜像二进制的隔离 HTTP/SQLite/媒体验证；不等于真实用户生产上传或浏览器登录。

## 发布前剩余检查

已审阅 `rollout.py` 和 `verify.py` 最终稿：仅停止/切换 nas，旧镜像保留；先校验候选、有效配置和终态操作，再停止主应用，复制完整停止数据库及实际侧车到隔离目录，使用可信现代 SQLite backup 导出并核对 integrity/FK。状态包和源码原成员都只保存在服务器私有 OUT。

第一笔源码写入前启用恢复，13 个语义变更逐文件比较并原子替换；只允许 Compose 的 nas 镜像字段改变，其他配置与代理文件原文保持。恢复按停止、配置、源码、旧镜像启动分别记录真实结果；源码恢复要求进程已停止且当前摘要仍为本轮预期，绝不自动恢复历史数据库覆盖新写入。发布返回 JSON 时必须检查 `passed`，不能仅看命令退出码。

`preserved` 按环境键值、挂载目标映射、端口与网络核对其余 13 个容器身份；HTTPS 验收复用已有正常 CA/SNI、重复 Origin 请求矩阵，保留 n8n 初始化保护。新增 `rollout.py`、`verify.py` 通过 Python 3.8 AST/不执行编译和差异检查。

构建期初始 stage 未记录旧源码的逐文件 raw 哈希，因此本次不宣称覆盖整个构建窗口的来源文件并发检测；可证明的边界为发布计划取样之后的原始备份一致、停止前后与每笔写入前的比较。父代理已明确该限制。实际上线应另有 `rollout-result.json` 与 `verification.json`，最终结论以实际检查为准。

## 发布后实际证据复核

- `build-evidence.json`：OCI 原机 ARM64 前端/后端构建、`go vet ./... && go test ./...`、最终运行镜像构建均真实退出 0，`complete=true, passed=true`；未在本机代构建。
- `candidate-result.json`：78 项设置和 56 项生命周期验证合计 134，可信 Python 3.11.2 / SQLite 3.40.1 的隔离容器运行，无生产挂载、无外部网络，实际产物身份相符。
- `rollout-result.json`：实际只更新 nas，切换阶段约 9 秒，13 个其他容器身份/镜像/环境/挂载/网络/端口保留；一致性备份完整并有实际 SHA256。未触发异常恢复，不把保留的材料描述成回退演练。
- `verification.json`：三个 NAS 域名正常 CA/SNI 证书、公网 Cloudflare 健康及首页通过，分别两个首屏资源字节/摘要一致，匿名上传设置 GET/PUT 和媒体库接口维持 401。独立程序复算来源矩阵为 **142 项**，即 canonical 23×2、两个 alias 各 24×2；本轮没有把旧任务 direct8090 的历史 23 项计入本次。
- `feature-asset.json`：额外核对实际懒加载 `CapabilitySettings-CrYEgIu_.js` 包含 `maxImagePixels`，三个域名均经 Cloudflare 200 且响应字节等于候选镜像资源，避免仅验首屏入口而漏检新设置分块。
- 新主应用镜像 `sha256:7634db73f63c1d4a085df59bd0bc37c81f3c277df2da9f8bea3f3cf53f478c97` 与构建、候选、切换、最终运行四方一致，实际二进制摘要 `24fc094e8a3e9317fa1580f44b27bb42f90dc5ea7776a3449323d9c7e96f8e78` 与构建/候选/运行三方一致。原 worker 实际二进制摘要亦重新核验为既有接受值。
- schema12、完整性、外键及不可变事实摘要保留；当前 1 用户、5 媒体库、181 媒体、3 来源、133 采集任务、12 上传、6 上传文件、8 分片保持。worker 设置修订和 133 项操作、上传持久设置均保持。MoviePilot 首页 200、n8n readiness 200，四种原初始化保护路径均 401。
- 首次最终验收曾在 SSH 的 Python stdin 解析阶段遇到 UTF-8 SyntaxError，未进入验收脚本；父代理仅在本轮 `remote.py` 将已审阅 UTF-8 脚本封装为 ASCII base64，再在远端精确解码编译。已独立审阅该传输变更、通过 Python 3.8 AST/不执行编译及逐字节 UTF-8 往返校验；不扩大执行目标或导出秘密。修正后的真实验证 `passed=true` 才作为成功证据。

结论：本轮指定的 OCI 原机构建、NAS 单服务上线及所列验收通过，无已知交付阻塞。保持真实用户登录、真实生产上传/下载、大图压力与掉电恢复等未执行边界。
