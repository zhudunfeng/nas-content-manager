# Research: 持续回归与交付证据

- Query: 现有回归脚本是否已经形成每次变更的自动门禁，目标 NAS 验收与开发包有哪些边界？
- Scope: internal；仅静态阅读，不执行产品或历史测试。
- Date: 2026-11-30（Asia/Shanghai）。
- Source: `main / c9bced6`；开始时业务工作区 clean。

## 发现

### 1. 有验证资产，欠缺自动接线

- `.github/workflows/cross-platform.yml:3-5` 仅声明 `workflow_dispatch`，没有 push/pull_request 自动触发；本地是否另有仓库外 CI 未核验。
- 同文件 `:65-78` 执行 Go vet/test、开发发行构建和 `verify_release.py --self-test`；不是没有 CI，也不是没有前端类型检查。
- `web/package.json:7-11` 的 build 包含 typecheck，不能说前端完全没有静态门禁。
- `scripts/verify_baseline.py:37-47` 已提供 core、account、downloads、search、engines、external、components、collection、release 九个领域的复用编排；`:698-712` 可显式选择组合。
- 本次 `rg --files` 检查没有发现现存的 Go `_test.go` 或前端 `.test.*`。这与用户要求清理新增临时单测一致，**不应以保留测试类为改进目标**。应将稳定行为断言留在集成脚本，并将轻量且不依赖真实凭据的组合接入 PR 门禁。
- 建议：PR 上运行编译/类型检查及有限隔离回归；较重浏览器与领域矩阵按变更范围或手动运行，使用既有四态证据，不自动发布/部署。
- 验收标准：一个故意破坏鉴权/文件发布门禁的隔离改动能令门禁失败，且失败日志脱敏、隔离实例与资源回收成功；只检查命令存在不算完成。

### 2. 开发验证包与正式发行已作区分，交付闭环仍待补齐

- `README.md:5-7` 说明目前为 0.1.0 源码、无公共已发布镜像，并已有双平台入口。
- `.github/workflows/cross-platform.yml:72-87` 明确仅构建 development 包，保留人工验收用途附件，不自动发布。
- `docs/verification.md:3` 与 `:7-19` 区分本机最新验证及目标边界；2026-11-27 的 Windows 漫画/UAV 初始化、生命周期及发布校验已有较细证据，不能描述成完全没有运行验证。
- `docs/nas-acceptance.template.json` 的设备与测量值仍是模板中的 null，不是实测档案；`scripts/verify_baseline.py:662-695` 明确目标 v1 只校验档案结构，不能导入 passed 声明。
- 建议：选定首个明确支持的 NAS/部署/浏览器组合，记录真实解码、起播/拖动、并发扫描下载、CPU/RSS、大库查询、UID/ACL、挂载失联和隔离恢复。ARM 交叉编译与 5GiB 稀疏 Range 各自保持原证明范围。
- 正式包/镜像发布按既有 `docs/release.md` 材料与许可审核门禁推进；无需为了评估补编不存在的下载链接。

### 3. CodeGraph 可用但 freshness 标签不足以证明覆盖完整

- 首次 `codegraph status` 显示 up to date、244 文件/5285 节点/14444 边。
- 将索引文件清单与仓库脚本清单交叉检查后执行 `codegraph sync`，真实返回 99 个变化（新增55、修改41、移除3），随后状态为296文件/6588节点/18209边。
- 因此本轮关键缺失结论仍需读取源码、模型、路由或明确范围的文本检索，不以 CodeGraph 空结果直接认定功能不存在。
- 命令通过 `. ./scripts/project-env.ps1` 继承仓库环境后执行；`project_env.py` 不直接执行 Windows `.cmd/.bat`，未修改用户级变量。

## 现有路线的利用

- `.trellis/tasks/archive/2026-11/11-23-nas-evolution-plan/roadmap.md` 已有 S01–S12 规划，可作为后续实施入口，不需要重复新建所有功能任务。
- 2026-11-27 归档总结明确 S01/S02 已本机交付，S03 只有快照/存储/根发布切片，S04–S12 不能按 completed 元数据认定实现，见仓库根路径 `.trellis/tasks/archive/2026-11/11-27-trellis-archive-lessons/research/nas-roadmap-evidence.md`。

## 限制

- 本轮没有运行 Go/npm/浏览器/业务集成测试，没有访问真实 NAS、真实上游或 Docker daemon。
- 本地自动化不触发不代表远端分支规则一定没有人工要求；只确认仓库可见 workflow。
- 现有脚本、历史报告、归档状态均与本轮执行证据分开。
