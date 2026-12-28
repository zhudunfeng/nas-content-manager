# 独立部署审查

## 审查范围

依据本任务 `prd.md`、`research/deployment-path.md`、`.trellis/spec/backend/runtime-contract.md` 的 OCI 更新契约，以及 `oci-storage-contract.md` 的直接绑定契约，审阅忽略目录 `.runtime/deploy/nas-latest-8606076/` 的八个部署脚本。未执行任何远端变更，未修改产品源码或他人负责的运维脚本。

## 发现与处理

- `rollout.py` 的首次版本把恢复停止、停机确认、数据库版本检查和源码/配置恢复放在同一 `try`。停止失败会跳过配置恢复。实施代理已拆开停止、停机确认、版本诊断、各源码成员、overlay 和最终可用性恢复并分别记录错误；仅确认停机后复制 DB/WAL/SHM。已复核修改：同 schema 恢复依据上线前13与实际候选副本13且无迁移，若明确观测到其他 schema 则拒绝旧镜像恢复；不会因停止命令失败而略过本轮哈希限定配置恢复。
- `ops.py` 的 `OUT` 缺中文配置说明、`emit` 注释仍称 ASCII 封装，实际输出普通 JSON。实施代理已修正并经审查确认。
- `ops.storage()` 核实 UUID 和三项 NAS 运行挂载，但未覆盖维护中的存储检查器所有七项 effective Compose 绑定、禁止创建源目录、overlay 顺序、ext4/rw 与数字账号权限。主代理另行运行维护中的只读检查器，`storage-preflight.json` 证明七项绑定、最后 overlay、ext4/rw、UUID和数字账号权限通过，无存储配置变更。

## 已确认的边界

- 冻结源文件来自 `git -c core.autocrlf=false archive`，逐文件与 Git blob 比较，过滤私密/运行数据；本轮只有一个 NAS 镜像，worker/helper 闭包和实际运行二进制单独核实。
- 构建先完成原 Dockerfile 的前端 `npm ci`、TypeScript/build 与 Go build，再执行 `go vet ./...` 和 `go test ./...`；通过核实的当前镜像引用复用工具层，运行时 Dockerfile 先移除旧静态目录再复制精确新集合。
- 候选必须绑定 `build.complete && build.passed`、源码摘要和提取二进制摘要。上传行为验收容器无网络，不挂生产状态、媒体或令牌；数据库兼容步骤单独用只读生产连接的 SQLite `backup()` 制作隔离副本。
- 上传设置验证器原版仍硬编码 schema12。脚本先保留原版结果，仅在失败断言精确对应已知 schema12 预期时，挂载独立副本把预期改为13，记录两个摘要，不改冻结源；不能把原版称为通过。
- 切换只 `stop nas` 和 `up ... --no-deps ... nas`；停机后复制现存 DB/WAL/SHM 再用现代 SQLite 生成一致快照，不自动恢复历史数据库。
- 原镜像、原配置和源文件成员保留；发布标志在首次源文件写入前设置，新增源文件在回退计划中可删除；原根兼容软链接不作为备份源。
- 容器保留检查使用环境映射、按目标键化挂载和完整 HostConfig；非目标同时保持容器 ID、镜像及 StartedAt。前端运行文件必须与候选完整集合相同。

## 当前验证状态

- 本轮八个部署脚本 Python 3.8 AST 语法检查通过；`git diff --check` 通过（仅既有 codegraph 文件换行提示）。
- `build-progress-3.json` 的真实构建终态 `complete=true && passed=true`；前端 TypeScript/build、Go build、`go vet ./...`、`go test ./...`、运行镜像阶段均 exit0。当前 Go 包无单元测试，`go test` 是编译检查，不等同上传行为验收。
- ARM64 镜像 `sha256:3caccc05e8bbbfa2cfed55afe1b43eea43822fc561e701024d02e5a6482ca005`；候选二进制 `942d31fb444eae426e78e700df9293bf88b39b33fa7760648f760312565c60a5`；提交 `8606076330341f8df0aea01e6212432caa205538`、源码 `6876bbbd51f442a5a1b3c560530414decf2152ff77e64c94633d817d532f8d36` 均在同一构建报告内绑定。
- 隔离候选、正式切换和公网最终验收尚待完成；本文件后续应追加实际结果，不把审查或 planning 状态当作部署证据。
- 未生成临时单元测试类。

## 隔离验收发现的既有数据库异常

- `candidate-diagnosis.json` 证明原版设置验证器在3项后因既有 schema12 预期失败；仅修正隔离挂载副本的 schema13 预期后78项通过，原版生命周期66项通过。三份结果均绑定上述真实候选二进制，原始失败未覆盖。
- 候选兼容流程在**尚未启动候选应用**时，由生产库的只读 SQLite `backup()` 副本检查发现外键异常；`sqlite-diagnosis-4.json` 证明该副本 schema13、`integrity_check=ok`，但 `foreign_key_check` 有4行，涉及 `comic_chapter_items` 与 `jobs`。这不是候选应用启动引入的差异，亦不能称数据库外键验收通过。
- 主代理要求实现同 schema 的显式既有外键基线例外；已复核实施代理完成的 `ops.database(..., allow_existing_foreign_keys=False)` 与 `candidate-resume.py`：默认仍拒绝非零，显式模式绑定服务器私有完整4行与固定摘要 `52f39ea29bff8a3d4d68ab9284414ec3fd3e6a65e463c4d8729fa906104e18e6`；每次读事务都严格匹配这一完整集合。公开结果如实报告4项及表名/摘要，完整诊断行仅留服务器权限600文件。
- 续跑脚本核对原版和适配验证器摘要、三个原始报告的产物摘要/断言数/清理结果，复用144项已通过行为证据，保留3项后的原版 schema 断言失败。比较原副本==当前生产==新一致副本==候选启动后副本的全部被选择事实；`jobs` 全行摘要和数量已补入，原有 `comic_chapter_items` 全行摘要保留。schema、外键完整行、所有业务事实均在同一 SQLite 读事务收集，排序保留重复行。
- 切换脚本再要求上线前事实等于候选启动后事实、停机快照等于上线前事实；上线后及独立验证每次再核固定外键集合。异常集合增加或改变仍拒绝。没有生产业务行修复、异常记录删除或历史数据库覆盖。
- 9个部署脚本与独立兼容程序均通过 Python3.8 AST 检查，`git diff --check` 通过。
- 已复核 `candidate.json` 的真实续跑终态：`passed=true`，144项已通过行为证据仍绑定同一二进制，原失败保留；原副本与生产事实完全一致，新副本启动前后全部被选择事实完全一致，含 `jobs` 全行摘要。真实候选副本 schema13、health200、正常退出，4项既有外键集合摘要保持，未做数据修复。正式上线最终结果仍待核实；未来既有异常数据修复是独立任务。

## 首次切换及恢复

- `rollout.json` 为失败记录，不能作为上线成功证据。它证明一致快照已生成，schema仍13、既有4项外键集合不变，受限恢复完成、原镜像健康，未恢复旧数据库。
- `rollout-diagnosis.json` 证明14个非目标容器仍为原 ID/镜像；NAS已重建到原镜像，运行健康。NAS的完整 HostConfig 仅 `Dns`、`DnsSearch`、`DnsOptions` 三个字段不同，需明确区分 null/空数组的默认语义与真正非空配置变化，不能略过完整启动边界比较。
- 已提醒主代理：首次 `rollout.json` 的 `sourceFilesPublished=[]` 是异常分支未回填列表的默认值，不能单凭它声称没有进行过源码发布。诊断只证明最终无新源码残留。后续修复应记录实际逐次发布与恢复成员及阶段，保留原失败证据。
- 实施代理已修正 HostConfig 比较：只将 `Dns`、`DnsSearch`、`DnsOptions` 的 `None` 归一为空数组，非空数组原样比较，完整其余 HostConfig 继续严格保持。重试前独立恢复验证见 `recovery-verification.json`。
- 已审阅 `retry.py` 与 `verify-retry.py`：先要求原镜像健康、原 source/config 完全恢复、所有被选择数据库事实等于初次 cutover 与候选结果，worker持久事实和能力不变；再创建唯一全新 `retry-1` 私有目录，复制已验证 source/candidate/构建结果。只将NAS已回退的实际容器替入重试基线，14个非目标继续使用最初基线；初始基线和失败证据保留。快照、原源码备份、发布结果都使用新目录，不重建或重复行为验收。
- 新切换代码在逐文件写入前保存 `attempted` 与 phase，成功后保存 `published`，逐文件恢复后保存 `restored`，最终失败结果仍保留这些实际进度；不再把默认空列表当作未发布的证据。重试执行结果尚待独立复核。

## 最终独立复核结论

已读取并检查 `rollout-final.json`、`verification.json`、`public-final.json`、`storage-final.json` 的实际字段，当前部署无剩余阻断项。初次 `rollout.json` 失败及恢复证据保留，未改写为成功；最终成功属于独立 `retry-1` 尝试。

- `rollout-final.json`：`passed=true`、phase complete，15个预期源文件实际发布，新的数据库一致快照完成；停机前后数据库全部被选择事实相同，所有业务比较为true，schema13保持、没有历史数据库覆盖。
- `verification.json`：运行镜像/二进制绑定到本轮 ARM64 构建；44个静态文件的摘要及完整成员集合与候选相同；14个非目标容器保留ID、镜像、启动时间、环境、挂载和启动边界；数据库、worker持久操作、配置文件、设置均保持。worker的JMComic、UAV、web能力可用，FFmpeg修复二进制不变。
- 数据库完整性为ok，外键仍为明确基线的4项、同一完整集合摘要，涉及 `comic_chapter_items`/`jobs`；本任务没有修复或删除这些现存异常。不得将它写为外键0或无异常。
- `public-final.json`：三个NAS域名源站/公网正常证书校验及health200，匿名设置401；源站HTML摘要完全相等，公网43个其它资产字节相同。公网HTML仅剥离已观测的特定Cloudflare Analytics beacon标签后与候选相等，并同时保留原始/规范化摘要及精确删除数1，未更改应用或Cloudflare配置。两个别名对foreign Origin返回403、精确Origin返回200；code-server和n8n公开检查均200。本轮未重做全部历史重复Origin字段矩阵。
- `storage-final.json`：UUID、ext4/rw、数字账号访问、七项显式绑定和overlay顺序均再次通过；未进行实例重启。

验证结论：Python3.8语法检查与diff检查通过；OCI真实前端类型检查/构建、Go vet/编译检查通过；隔离设置78项与生命周期66项通过（设置使用明确记录的schema13验收器副本），真实数据库副本兼容与最终生产只读验收通过。没有生成单元测试类、没有Git提交或任务归档。现存4项外键异常是后续独立数据完整性任务，生产登录/真实媒体上传、大文件压力及浏览器交互不在本次验收范围。
