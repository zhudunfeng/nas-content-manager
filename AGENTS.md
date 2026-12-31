<!-- TRELLIS:START -->

# Trellis Instructions

These instructions are for AI assistants working in this project.

Use the `/trellis:start` command when starting a new session to:

- Initialize your developer identity
- Understand current project context
- Read relevant guidelines

Use `@/.trellis/` to learn:

- Development workflow (`workflow.md`)
- Project structure guidelines (`spec/`)
- Developer workspace (`workspace/`)

If you're using Codex, project-scoped helpers may also live in:

- `.agents/skills/` for reusable Trellis skills
- `.codex/agents/` for optional custom subagents

Keep this managed block so 'trellis update' can refresh the instructions.

<!-- TRELLIS:END -->

<!-- USER:START -->

- `.trellis/local/` 是当前工作区的私有资料目录，按任务需要查阅。遇到文档中的 `NET_` 占位符，只查 `.trellis/local/markdown-network-endpoints.md` 的对应条目。目录缺失时继续普通开发和验证，仅将确实依赖该连接的操作标为待补。使用规范见[私有连接记录指南](.trellis/spec/guides/private-connection-records-guide.md)。
- Instabox 真实 SSH 主机、端口和用户名仅保存在 `.trellis/local/instabox-connection.md`，由 `.trellis/.gitignore` 忽略；PRD、研究、验收、日志摘录、任务总结、Git 提交说明和 PR 描述统一使用 `ssh instabox` 或该本地文件路径，不写入真实连接值，不强制加入 Git 或上传远程仓库。提交前按 `.trellis/spec/guides/private-connection-records-guide.md` 检查受跟踪、暂存和未忽略的新增文件。
- 所有方法都需要有中文方法注释
- 实体字段需要有中文字段注释
- 业务逻辑关键方法需要有中文行注释
- 业务关键之处自动输出中文日志记录
- 方法入参出参需要有类型
- 每一个配置参数上必须存在中文解释
- 如果系统存在codegraph,代码检索尽量使用codegraph cli或codegraph mcp
- 当存在trellis时，使用trellis推进，计划自动创建任务并生成prd
- Trellis 任务归档前必须总结对当前项目有用的要点：实际交付、可复用决策、踩坑与约束、验证证据、未完成事项和下一步，并提供来源路径；长期规则回写相关 spec，批量归档须有覆盖全部任务的汇总，不能用归档后的 completed 状态代替实现或验收证据。执行清单见 `.trellis/spec/guides/archive-retrospective-guide.md`。
- 每次代码生成的单元测试类在完成任务后自动清除
- 本项目的本地构建、测试和临时工具命令优先通过 `python -B scripts/project_env.py -- <命令与参数>` 运行；PowerShell 当前终端也可先执行 `. ./scripts/project-env.ps1`，将可控缓存和临时目录限定在仓库 `.runtime/` 中。不得用用户级环境变量或 `go env -w` 代替；外部浏览器/MCP服务必须在启动前继承同样环境。
- 修改 `web/src` 前先读[前端目录结构规范](.trellis/spec/frontend/directory-structure.md)，按业务归属定位文件。页面进入 `views/<业务>`，组件进入 `components/<业务>`，业务逻辑与专属类型进入 `features/<业务>`。应用入口负责装配，大文件按能独立维护的职责拆分。

<!-- USER:END -->
