# Research: 账号、备份恢复与运维成熟度

- Query: 当前 NAS 内容管理系统在账号权限、备份恢复、长期运维和目标设备验收上仍欠缺哪些能力？
- Scope: internal，静态代码与项目文档评估；不访问用户实例，不执行真实 NAS/媒体/下载操作。
- Date: 2026-11-30
- Task: `.trellis/tasks/archive/2026-12/11-30-nas-capability-gap-assessment/`。按父任务明确指令保留 `.current-task` 所指的 `11-27-jmcomic-enable-runtime`。

## 检索方法与可信度

先用 CodeGraph CLI 检索 `backup`、`health`、`settings`、`changeAccountPassword`、`revokeAccountSession`、`notification`、`audit`、`backupRoot`、`publishBackup`，再读实际源码、路由和契约。通过 `. ./scripts/project-env.ps1` 继承仓库环境。

CodeGraph 的调用关系只能用于定位，不能单独作为“未使用/缺失”证明：本轮 `callers createDatabaseSnapshot` 返回无调用者，但源码 `internal/app/media.go:78` 有明确调用。因此下面的缺口同时依赖实际路由、源码和当前文档边界。

主会话随后执行 `codegraph sync`，发现旧 `status` 虽显示最新，实际仍需同步 99 个文件（+55/~41/-3）。本研究结论均以直接读取源码与契约为准，不以旧索引的缺失结果断言功能不存在。

## 相对 2026-11-23 评估的增量

- 旧评估 `.trellis/tasks/archive/2026-11/11-23-nas-feature-gap-assessment/assessment.md:38` 的“账户生命周期不足”已由 S02 在线/离线能力补齐，不能继续列为整体未做。家庭多用户/库授权是不同的条件性扩展，不能把它混成 S02 未完成。
- 旧评估 `assessment.md:39` 的备份闭环仍未整体完成，但已增加安全快照、schema6持久存储、专属根和平台发布基础；下一步应接已有能力而非重建。
- `.trellis/tasks/archive/2026-11/11-23-nas-evolution-plan/roadmap.md:59` 已把 S02、S03.1/S03.2.1/S03.2.2 记为本机验收，并明确下一片为 **S03.2.3**、S03未整体完成。本次建议保持这个接续点，不另外建议平行新造备份方案。
- 旧评估 `assessment.md:40` 的异常通知与基础诊断缺口仍存在；目标 NAS 门禁也仍需真实设备证据。

## 已有能力基线

1. **已有管理员认证、改密、会话管理和离线重置，不能再列为未实现。**
   - `internal/app/auth.go:60`：原子创建唯一管理员，`auth.go:91` 固定插入 ID=1。
   - `internal/app/auth.go:106`：登录；`auth.go:138`：进程内有界登录限流。
   - `internal/app/auth.go:166`：随机 256-bit token，存 SHA-256 摘要；`auth.go:194`：HttpOnly、SameSite Strict、可配置 Secure Cookie。
   - `internal/app/account.go:87-91`：会话列表、改密、撤销指定会话和撤销其他会话路由。
   - `internal/app/account_store.go:81`、`:115`：事务化改密、会话撤销；CodeGraph callers 均可追溯到在线 handler。
   - `internal/app/account_maintenance.go:17`、`:62`：显式停机密码重置 CLI。
   - `docs/accounts.md:3-11`：当前单管理员和上述已实现功能；`docs/accounts.md:33` 明确真实 Linux/NAS 仍待验。

2. **已有安全边界与中文结构化业务日志。**
   - `internal/app/server.go:337-345`：媒体接口统一会话鉴权。
   - `internal/app/server.go:280-295`：安全响应头、API no-store、跨站写入拒绝。
   - `cmd/nas/main.go:26`：`slog.NewJSONHandler(os.Stdout, nil)`；不是“没有日志”。

3. **已有可下载的一致性数据库快照和较扎实的备份内部基础。**
   - `internal/app/media.go:77-95`：快照生成、校验后复用同一只读句柄下载。
   - `internal/app/backup.go:81-96`：独占快照租约；`:119-130` 检查空间预算。
   - `internal/app/backup_store.go:13-38`：schema6 的备份存储、默认关闭策略；`:34` 的 enabled=0、next_run=NULL。
   - `internal/app/backup_root.go:360`、`internal/app/backup_publish.go:322`：专属根租约与受控发布已存在，不能描述成“备份系统从零开始”。

4. **已有最小健康与资源保护。**
   - `internal/app/server.go:408-413`：数据库 Ping 就绪检查。
   - `internal/app/server.go:491-494`：设置暴露非敏感配置、FFmpeg/ffprobe 可用性。
   - `internal/app/cache.go:91-98`：缓存容量/剩余空间保护；不是“完全没有容量控制”。

## Findings

### S1：备份恢复还缺面向用户的完整闭环（P1；面向正式长期使用的优先项）

**成熟度：已有临时一致性下载 + 持久存储/根/发布内部能力，但执行与产品入口未完成。**

证据：

- `.trellis/spec/backend/backup-publish-contract.md:7` 明确这仍是 package-internal 能力，无公开 API、执行器、启用策略、定时、持久下载租约、完成事务或轮转。
- `README.md:125` 明确尚未开放手动持久备份、定时、历史下载和轮转；当前设置下载每次生成临时快照。
- `internal/app/server.go:255` 只有旧 `GET /api/backup`；`web/src/App.vue:438` 的备份入口仍为下载数据库和手工恢复说明。
- `README.md:127-132` 的恢复要求停机并手工保留旧主库/WAL/SHM后替换。
- `README.md:138` 备份不包含媒体、下载数据、qB配置/恢复数据、私密源文件和密码文件。
- `docs/accounts.md:76` 明确恢复数据库可能恢复旧凭据和旧会话。

用户影响：用户容易把下载一份数据库当作可恢复的整套应用；忘记定时备份、缺少秘密/组件材料、恢复旧会话等问题只有在故障时暴露。当前代码的安全快照与发布原语并没有消除这一产品闭环缺口。

建议最小交付：先完成受控持久备份执行、历史与失败状态，再接定时/保留策略；提供明确停机的恢复预检/CLI（版本、完整性、空间、现有实例锁、旧数据保留及凭据/会话处理），给出整栈材料清单。异地复制/加密可作为独立后续能力，原媒体备份仍由 NAS/用户策略承担，不把整个媒体库复制纳入应用备份执行器。

可验证完成标准：

- 手动与定时备份落盘可复核，有历史/最近成功/失败原因与数量/容量轮转；重启不会重复或误删。
- 在隔离数据副本实际恢复账号、库、标签、收藏、进度与任务意图，拒绝不匹配 schema、坏文件和运行中恢复。
- 恢复成功后旧会话失效或明确执行受控会话撤销流程；真实用户材料缺项必须可见。
- 空间不足、备份盘失联、任务中断的状态与清理结果有真实证据。

### S2：缺少无需盯页面的事件/告警闭环（P1）

**成熟度：已有任务页、错误状态和中文 JSON 日志；在检查范围内未发现持久事件/通知中心及通知投递能力。**

证据：

- `cmd/nas/main.go:26` 输出结构化日志；`internal/app/server.go:250` 有作业读取/取消/重试。
- `web/src/App.vue:87` 的 `notify` 是页面反馈，不等于用户离线期间可收到的通知。
- CodeGraph `notification` 无结果、`audit` 未返回审计模块；补充检索 `internal/`、`cmd/`、`web/src/`、`docs/` 与后端 spec 中 `notifications|notification|webhook|smtp|告警|通知中心|审计|audit|prometheus|OpenTelemetry`，未定位产品级持久通知、外部投递或审计 API。

用户影响：NAS 长期无人值守时，下载/采集/备份失败、挂载失联、空间不足可能只能用户主动进任务页或查日志才知道。

建议最小交付：持久事件中心 + 一种通用 Webhook 通道，覆盖任务最终失败、媒体根失联、磁盘低余量和备份失败；支持去重、已读、严重度、投递重试和“已恢复”。无需一开始建设 Prometheus/Grafana 等独立平台。

可验证完成标准：关闭网页后仍落事件；同一持续故障不刷屏；恢复产生关联事件；投递失败不会阻塞原业务；凭据与私密 URL 不落事件、日志和前端。

限制：这是所述源码范围内的未发现，不等于已经对所有字符串及可选外部组件完成形式化不存在证明；宿主 NAS 的通知能力也不属于本仓库产品实现。

### S3：家庭共享缺少独立账号、库授权与只读角色（家庭使用 P1；纯个人使用 P2）

**成熟度：明确的单管理员首版边界，不是已发现越权漏洞。**

证据：

- `docs/accounts.md:3` 明确单管理员。
- `internal/app/auth.go:91` 固定管理员 ID=1，重复 setup 409；`internal/app/models.go:4-6` 的 User 仅 ID/管理员名。
- `internal/app/server.go:337-345` 的通用 auth 负责有无有效会话，没有角色/库范围授权。
- `README.md:26` 明确用户权限细分不在首版范围。

用户影响：家庭成员只能共用管理员和收藏/进度空间，无法仅开放指定库或只读消费；家庭共享场景下，对管理、下载来源和私密内容的边界不足。

建议最小交付：管理员/普通成员两种角色 + 按媒体库授权 + 各自收藏/进度；管理、来源凭据、组件部署、备份下载仅管理员。避免一开始做复杂企业 RBAC/SSO。

可验证完成标准：两个账号访问同一库时进度和收藏隔离；成员不能通过直接文件、封面、漫画页、搜素结果或任务/备份接口越过授权；撤权后新请求立即失效；旧管理员迁移保留。

补充：MFA/SSO 对公网远程访问有价值，但当前局域网个人定位下不是必须先做的核心缺口。`README.md:210` 已要求公网使用 HTTPS 与网络访问控制，不能把当前说明误报成“没有任何远程安全建议”。

### S4：健康检查还不足以表达长期 NAS 服务状态（P2；可与通知一起小步实施）

**成熟度：DB readiness 与静态工具/配置诊断已实现；动态容量、挂载、任务积压和最近备份状态尚未形成统一运维视图。**

证据：`internal/app/server.go:408-413` 的 `/healthz` 只 Ping DB，`:491-494` 的设置数据不含磁盘余量/缓存当前用量/媒体根可达性/最后扫描或备份成功/队列积压。

用户影响：HTTP 与数据库正常时，实际挂载、外部下载器、worker或备份可能不可用；用户需要分散排查。

建议最小交付：单页运行状态，汇总已有各子系统状态、最后成功/失败时间、磁盘与缓存、失联媒体库、任务积压；健康端点区分基本存活与就绪。外部指标导出是后续可选，而非必要前提。

可验证完成标准：主动制造隔离挂载/worker失联与低空间后有明确状态；不能因为可选插件关闭就把整个主服务判死；所有诊断有界，不阻塞视频流或扫描。

### S5：真实 NAS 证据仍是发布前门禁缺口（面向“已可稳定长期使用”的声明属于 P0 门禁，不能当作已确认代码缺陷）

证据：

- `docs/baseline.md:85`：当前 target v1 只检查档案结构，不连接设备，M1–M3 只能 blocked/not_run。
- `docs/baseline.md:89-93`：M1恢复、M2真实媒体性能、M3真实组件/UID/ACL/挂载/维护门禁与所需输入。
- `docs/nas-acceptance.template.json` 保留 null 环境与测量值，M1 blocked、M2/M3 not_run。
- `docs/accounts.md:33`：真实 Linux 终端、锁与权限待验；`backup-publish-contract.md:5`：local_complete_target_pending。
- `docs/verification.md:544`、`:555` 等历史记录明确本机完成与目标待验；不能因旧段落仍写“在线改密未交付”就忽略后面的交付记录和源码。

用户影响：交叉编译/本机夹具不能证明低配 NAS、目标文件系统/ACL、ARM64、真实大视频拖动、长时并发扫描下载、外部组件与恢复实际稳定。

建议：为至少一个实际支持的 NAS 组合建立匿名设备档案，固定二进制/镜像、合法真实媒体、浏览器、冷热缓存与预设阈值，先完成 M1，再验证 M2/M3；只对实测组合做支持声明。

可验证完成标准：实际设备上的库规模/查询 p95、起播/seek/吞吐、CPU/RSS峰值、只读/可写权限、掉线/重启/任务恢复及隔离恢复证据齐全。性能阈值由目标设备与场景事先确定，不从稀疏文件的 Range 断言推断。

## 建议顺序

1. 补完持久备份与受控恢复，并取得一个目标 NAS 组合的 M1 证据。
2. 接持久事件/告警，把下载、采集、挂载与备份异常连起来。
3. 家庭共享确定为近期目标时做多账号/库权限；个人单用户场景可后置。
4. 统一动态运维视图，补目标 M2/M3 的真实性能与整合稳定性证据。

## Files found / Related specs

- `internal/app/auth.go`、`account.go`、`account_store.go`、`account_maintenance.go`：管理员与会话生命周期。
- `internal/app/backup.go`、`backup_store.go`、`backup_root.go`、`backup_publish.go`、`media.go`：临时快照与持久备份内部基础。
- `internal/app/server.go`：路由、安全中间件、健康与设置。
- `web/src/App.vue`：账号安全/备份/静态运行配置界面。
- `.trellis/spec/backend/account-contract.md`：已实现在线/离线账号能力与目标待验边界。
- `.trellis/spec/backend/backup-contract.md`：快照租约与下载约束。
- `.trellis/spec/backend/backup-storage-contract.md`：schema6存储边界。
- `.trellis/spec/backend/backup-publish-contract.md`：内部根/发布边界，非执行器。
- `.trellis/spec/backend/runtime-contract.md`：单管理员、鉴权与资源约束。
- `docs/accounts.md`、`docs/baseline.md`、`docs/verification.md`：用户行为和已有验证证据范围。

## External references

无。此次评估以当前仓库事实和个人/家庭 NAS 目标作工程判断，未做外部市场/标准比对。

## Caveats / Not Found

- 本轮未构建、启动、运行测试或访问真实实例，未核验历史 `.runtime/` 中所有产物；“已实现”是源码/契约层面，历史验证结果按文档表述，不冒称本轮执行。
- 本报告不确认任一可利用安全漏洞；单管理员、无通知等属于产品边界/成熟度缺口。
- 本轮没有核查持久备份后续未合并分支，不以旧规划或任务 completed 状态当作实现证据。
- CI 接线与长期回归由主会话单独评估，本研究不重复展开。
- 未生成单元测试源文件，无需清理测试类；未修改业务源码、现有任务、当前任务指针或用户数据。
