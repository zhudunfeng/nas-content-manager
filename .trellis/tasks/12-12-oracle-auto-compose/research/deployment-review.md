# Research: 部署材料只读质量审查

- Query: 按 trellis-check 审查机器覆盖、环境、构建/初始化/验收脚本与任务计划，重点检查 worker capability kind、SQLite/schema、私有 API、Python3.8 与 bind 权限。
- Scope: internal；只读审查主代理材料，只写本研究记录；未执行远端操作。
- Date: 2026-12-12
- Reviewed: `.runtime/deploy/oracle-20261212/{compose.host.yaml,host.env,bootstrap.sh,components.py,verify.py}` 与任务 `prd.md`、`deployment-plan.md`。

## Findings

### 当前具体问题与建议

1. **P2：验收容器集合使用全主机计数，缺少当前安装作用域。** `verify.py:67` 使用无过滤 `docker ps`，`:72` 断言全主机恰好9个容器。如果目标启动任何其他工作负载或并发诊断容器，实际部署正常也会验收失败；反过来9个本身不证明每个都是本安装。建议由 `docker compose ps -q --all` 得到三个自有容器，再从本 helper 安装身份按 `nas.engines.installation` 精确标签筛选六个动态产品，核对固定 component 集合和模板/镜像。当前首次检查无其他业务容器，因此这是作用域脆弱点，不代表当前远端已经失败。

2. **P2：验收只检查有效 Compose 文件和镜像内文件自洽，尚未断言实际自有容器使用该提交镜像、实际挂载或 Docker 健康。** `verify.py:48–53` 检查 `docker compose config`，`:70–71` 仅记录 inspect 摘要，没有校验实际 `Image` 等于本次构建标签对应不可变 ID、实际 bind/ro/network 与配置一致，也没有要求 nas Health=healthy。若文件正确但未 recreate 旧容器，网页文件与旧容器镜像会互相匹配且通过摘要检查，最终仍可 `passed:true`。建议对三个自有容器读取 inspect 并校验本次镜像 ID、实际挂载/网络/UID、nas 健康；六产品归属已有 helper status 检查，不必重复读取私密配置。

3. **P2：缓存环境的 sudo 继承需要显式落实。** `bootstrap.sh:26–27` export TMPDIR/XDG_CACHE_HOME，`:28` 起使用 `sudo -n docker ...`。常见 sudo env_reset 会丢弃这些变量，且创建 `.runtime/docker` 没有使 Docker CLI 使用它。建议将必要路径显式传给 `sudo -n env TMPDIR=... XDG_CACHE_HOME=... docker ...`，或在 root shell 内 export 后执行；如使用 DOCKER_CONFIG/BUILDX_CONFIG，先核对并保留已有必要认证/构建器配置。本次应用镜像层与 Docker daemon 存储仍由 Docker 管理，此建议限定可控 CLI 缓存和临时目录，不主张迁移 daemon 数据或改系统环境。

4. **执行前提：两个运维 Python 脚本必须有读取私有目录/访问 Docker 的权限。** `components.py:21` 连接 root:1000 0660 Unix socket；`verify.py:54` 读取1000:1000/0700目录内0600 token，且运行 Docker。主机 SSH 用户若不属于1000组且未配置Docker访问，会在入口立即 PermissionError。建议在计划明确使用 `sudo -n python3 -B .../components.py`、`sudo -n python3 -B .../verify.py`，不要为方便执行放宽 token/socket 权限。主代理已收到此执行前提，是否满足须看实际启动命令证据。

### 审查过程中已被主代理修正的问题

- 最初 `verify.py:73–77` 使用宿主 Python sqlite3 打开 schema12。计划已确认 Ubuntu20.04 系统 Python3.8，常见 SQLite3.31 不支持项目实际 STRICT DDL；该解释器无法正常解析主库，`quick_check` 会失败。主代理已将此处改为当前 worker 镜像的 `/usr/bin/python3`，通过只读 bind `/data`、`mode=ro`、无网络临时容器执行，并保留实时 WAL 读取（没有错误使用 immutable=1）。当前版本已静态确认修正；真实 SQLite版本与返回结果仍需远端执行证据。

### 重点专项检查结果

| 检查 | 结果与来源 |
| --- | --- |
| Worker kind | `web`、`jmcomic`、`uav` 正确；`internal/collectionworker/service.go:312`、`jmcomic.go:154`、`uav.go:134`。 |
| Worker认证 | `/v1/capabilities` 用 Bearer token 正确；token 经 curl stdin配置传入，不出现在命令参数或输出；`service.go:265`。 |
| SQLite路径/schema | `/data/library.db` 与 user_version12正确；`internal/app/store.go:17`、`:32`。当前只读实时库检查不能当成备份/恢复完整验收。 |
| 状态接口 | `/api/status` 的 setupRequired/user 字段与脚本一致；`internal/app/auth.go:51–57`。要求待初始化只适用本次全新安装验收。 |
| 私有API | socket路径、POST JSON、notice/template、202 TaskResponse、task/state和专属任务轮询路由均与现有协议一致；`internal/enginehelper/service.go:215–226`、`:409–466` 与 `collection_api.go:129–169`、`:293–334`。 |
| 幂等与并发 | 固定 requestId、原结果未知时复用、引擎完成后顺序执行单产品符合单active任务约束；现有脚本失败会停止，不会自动覆盖。失败任务重试仍需操作者走原任务retry并带revision。 |
| Socket权限 | helper创建0660 root:1000 socket，nas组1000可连接；host运维需root或该组。helper无TCP管理端口。 |
| Bind权限 | bootstrap预建 data/uploads/collection 为1000:1000，secrets0700；helper root在空 engines下创建state0700与connections0750，能认领Compose预建空目录；未发现首次启动必然权限冲突。 |
| 完成子树 | host覆盖将实际 collection/data/complete映射到/collection/complete，修正基础overlay的卷根遮盖问题；四类NAS_MEDIA_ROOTS完整。 |
| Compose隔离 | Docker socket只给helper，nas/worker没有；管理产品固定回环端口由helper模板负责；HTTP Cookie=false适合当前直连。 |
| Python3.8 | components.py/verify.py均启用future annotations，内置泛型仅在延迟函数注解或局部变量注解中使用；removeprefix带回退。已用项目包装器执行Python AST feature_version=(3,8)检查，两文件语法通过；这不是目标Python3.8实际执行验收。 |
| 业务首次配置 | 任务/计划明确主应用管理员、Jackett站点、四产品账号/API连接由用户后续完成；脚本未猜测/提取这些凭据，readiness=configuration_required事实正确。 |

### 计划一致性与执行顺序

- bootstrap只构建，没有启动服务；实际应先 `docker compose up -d` 并等待 nas健康、worker令牌/socket生成，再执行components，最后verify。父任务正在编排这些步骤，不把bootstrap完成当成整个部署完成。
- `deployment-plan.md` 说明首次部署无旧数据可回退，停栈先helper stop-all后Compose stop，保留数据/镜像/卷，符合既有契约。
- 构建日志、有效Compose、源码摘要、helper任务与最终验收的证据层次清晰；最终是否交付由远端实际结果决定。

## Related specs

- `.agents/skills/trellis-check/SKILL.md`
- `.trellis/spec/backend/index.md`
- `.trellis/spec/backend/runtime-contract.md`
- `.trellis/spec/backend/engine-bootstrap-contract.md`
- `.trellis/spec/backend/collection-component-contract.md`
- `.trellis/spec/backend/collection-contract.md`
- `.trellis/spec/backend/backup-contract.md`
- `docs/project-build-environment.md`

## Caveats / Not Found

- 只读审查期间主代理正在修改部署材料；此记录描述当前读到的版本和已明确观察到的修正，不覆盖后续变更。
- 未运行本地业务测试、镜像构建、远端命令、真实账号/站点配置或下载；仅执行了Python3.8语法级检查。
- 未访问任何私有连接记录，也未在本研究写入真实SSH连接值。
