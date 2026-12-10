# NAS 内容回收站交付记录

2026-12-08，Windows 本机隔离验证；任务从 `in_progress` 进入 `review`。未提交、归档或部署，未操作真实 NAS 媒体。

## 实际交付

- 管理员详情确认后按内容 ID 将实体同卷移入回收目录，列表、搜索、统计、扫描和媒体读取隐藏该内容；保留编号、收藏、标签和阅读进度，到期前可恢复到原位置，冲突不覆盖。
- 管理员回收站支持分页、恢复、二次确认清空及逐项失败反馈；启动核对中断操作，每小时清理到期记录。
- **设置页和回收站页直接配置保留天数**，默认 30 天、范围 1–3650，SQLite 持久保存，无需环境变量或重启。新删除立即采用保存值，旧条目的到期时间保持不变；严格 JSON 与修订 CAS 防止旧页面覆盖，未知结果只读核对。
- schema8→9 新增两张 STRICT 回收表，同步 23 张核心表快照检查、离线维护兼容集合 5/6/7/8/9、历史迁移夹具及 future10 拒绝。
- 普通媒体 Compose 挂载默认 `MEDIA_ACCESS_MODE=ro`，显式 `rw` 才允许移动；该 OS 权限前提与页面保留期配置独立。桌面 Docker 固定模板仍只读，下载/采集引擎目录保持保护。

实现来源：`internal/app/recycle*.go`、`internal/app/{items,media,jobs,libraries,download_gate,download_import,collection_import,backup_verify,account_offline_store}.go`、`web/src/App.vue`、`web/src/components/{RecycleBin,RecycleSettings}.vue`、`web/src/types.ts`、`compose.yaml`、`deploy/compose.instabox.yaml`。使用说明在 `docs/recycle-bin.md`，接口在 `docs/api.md`。

## 可复用决策与踩坑

1. 原父目录 `.qiku-recycle-bin/<随机 token>` 避免复制大媒体与跨卷移动；SQLite 先记 `moving/restoring/purging` 意图，再按已记录身份核对。失联或凭据变化必须保留失败记录，不能根据路径缺失猜测成功。
2. 图片目录必须保存每页 name/identity/size/mtime manifest。只校验当前枚举到的图片会误删后来加入或替换的文件；清理只能处理完整登记清单。`purging` 后只允许原页已缺失，禁止恢复部分内容；启动核对 `moving/restoring` 同样校验完整清单，不能将变化后的内容重新显示。
3. 扫描和库变更与回收操作共用锁；关闭 SQLite 游标后再做嵌套读取或文件操作，避免单连接自阻塞。源路径由索引解析，禁止传入任意磁盘路径。
4. 当前头与历史 DDL 必须区分：升级当前断言为9、future为10，冻结的历史 schema 定义和真实旧库夹具保持原样；快照和离线维护也必须同步精确结构探测。
5. 配置卡片是页面保留期的唯一事实展示，去掉列表标题的重复天数，避免迟到的列表响应覆盖刚保存的显示值。会话切换取消读写，409/未知结果不自动重发写入。

长期契约已回写 `.trellis/spec/backend/recycle-contract.md`、相关 runtime/backup/account/automation/family spec，以及 `.trellis/spec/frontend/app-contract.md`。原设计依据见 `research/storage.md`。

## 实际验证证据

所有命令通过 `python -B scripts/project_env.py -- ...` 执行，缓存、临时目录与新启动浏览器均继承仓库 `.runtime/` 环境。

| 验证 | 已执行结果 | 来源路径 |
| --- | --- | --- |
| 最终 Windows 主服务 + 真实 Edge | 44 项通过；保存/刷新/边界/CAS/权限、真实字节移动、隐藏、恢复冲突、清空失败重试、启动到期、375/768/1024/1440×两主题 | `.runtime/verify/recycle-20261208T080747972617Z-50ae46/result.json`、`assertions.json`、截图 |
| 文件安全 Go 专项 | 16 叶子场景通过；真实 junction、同尺寸同mtime替换页、新增页、部分清理、bin替换、DB重开moving/restoring/purging | `.runtime/verify/recycle-storage-review.txt`、`recycle-storage-review-sha256.json` |
| 设置/schema/快照/离线专项 | 25 组非法 JSON 拒绝，1/3650/CAS/重开；15 种快照结构（1有效+14损坏）、真实schema8→9/冲突回滚、离线改密保留非空回收数据及77天revision9；vet通过 | `.runtime/verify/recycle-backend-review.txt` |
| 最终格式与工程门禁 | gofmt无输出，`go test ./...`、`go vet ./...`通过；Windows及Linux amd64/arm64主服务构建通过 | `.runtime/verify/recycle-final-checks/result.json`、`artifacts.json` |
| 前端最终门禁 | 严格类型与生产build通过，209模块；最终标题竞态修复已包含在浏览器验证中 | `.runtime/verify/recycle-frontend-review.txt` |
| 原核心媒体 | 52 项通过，真实FFmpeg、五媒体、快照、5GiB稀疏Range | `.runtime/verify/baseline-20261208T075344843108Z-01a800/run-manifest.json` |
| 备份存储迁移 | 18 项通过，真实V5→9、future10拒绝、碰撞原子回滚 | `.runtime/verify/backup-store-20261208T075346839791Z-4947ae/result.json` |
| 家庭权限/离线维护 | 329 项通过，真实V6→9、多成员ACL、状态隔离与offline保留 | `.runtime/verify/family-20261208T075425974044Z-829179/result.json` |
| 快照传输与停服 | 38 项通过，慢下载/lease409/取消/HEAD/完整性；3次真实Console停服，0强制应用回收 | `.runtime/verify/backup-20261208T075811976930Z-460c4d/result.json` |
| 自动化与离线维护 | 55 项通过，真实V7→9、四个自动化持久域及快照 | `.runtime/verify/automation-20261208T075811249356Z-66c25d/result.json` |

最终主服务 `.runtime/bin/recycle-final/nas.exe` SHA256：`7c853052a9abba7284402c47125782ac986c99978e9cfedcda909a3820630b17`。最终回收验证针对该产物；其余五组回归针对本轮前一批 `.runtime/bin/recycle/nas.exe`（SHA256 `ceb68b1089f3b134b363826756fdd9da400c8188c2385c71f16cd361ffc4ef7a`），早于最终完整 manifest 启动核对修复。该修复由最终16场景专项和44项集成覆盖，未将前一批回归冒充全部在最终产物上执行。

本任务生成的两份临时 Go 测试源已精确删除；清源后的 `go test` 是全包编译证据，不能替代已执行的行为专项。保留可复验的 `scripts/verify_recycle.py`。页面截图已实际回读手机深色回收站、桌面浅色回收站及平板深色设置页，内容和按钮正常布局；本轮浏览器与隔离应用随验证退出。

验证命令：

```powershell
python -B scripts/project_env.py -- python -B scripts/verify_recycle.py --binary .runtime/bin/recycle-final/nas.exe --browser "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe"
python -B scripts/project_env.py -- .tools/go/bin/go.exe test ./...
python -B scripts/project_env.py -- .tools/go/bin/go.exe vet ./...
python -B scripts/project_env.py -- npm --prefix web run build
```

失败轮如实保留：首轮 recycle 夹具误把异步扫描受理状态期望为200（实际202），修正后通过，失败根 `.runtime/verify/recycle-20261208T075308042083Z-0fc192/` 不计通过。符号链接创建因本机权限失败，后改真实 junction 完成拒绝测试，round2失败文本保留。最终审计辅助脚本首次因Python子进程PATH找不到go停止，改为仓库明确Go路径后门禁全部通过，见 `recycle-final-checks/bootstrap-note.txt`。截图首轮包含短暂动画，最终加入控件就绪等待和禁用截图动画后复验。

## 未完成事项与下一步

- 本地实现与验证完成，任务留 `review` 供审核；用户可检查并提交现有变更，未自动commit或归档。
- 没有部署到真实NAS，也没有运行Linux产物。目标NAS只读/rw挂载、应用账号ACL、实际文件系统、断电/拔盘/FULL及规模性能仍待隔离的目标环境验收，PRD相关安全验收项保持未完成；交叉构建仅证明可编译。
- 到期场景用持久夹具到期时间触发真实worker，不是等待30天；5GiB sparse仅证明HTTP偏移。AccountHarness进程回收不作为优雅停服证据。
- 数据库快照仅含索引/回收记录/设置，不含媒体载荷；移入本身不释放磁盘空间。上线前核对普通媒体可写权限、保护引擎目录、保留原媒体及独立备份；后续若授权实机部署，应先在自有小型隔离媒体库完成移动、恢复和清空验收。
