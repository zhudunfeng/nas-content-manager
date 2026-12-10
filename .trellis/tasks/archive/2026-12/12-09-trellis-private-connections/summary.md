# Trellis 私有连接记录整理交付

## 实际交付

- 2026-12-09 将用户提供的 Instabox SSH 主机、端口和用户名保存到 `.trellis/local/instabox-connection.md`，逐项提供中文解释；只记录既有别名与连接值，不保存密码、密钥或令牌。
- 在 `.trellis/.gitignore` 新增 `/local/` 忽略规则，本地记录未受 Git 跟踪，不作为可提交文档或部署上传材料。
- 清理 5 份既有受版本控制文档：两份 PRD、SSH 配置总结、SSH 存储格式研究、Instabox 部署文档。统一用 `ssh instabox` 和本地文件路径；两条隧道保留原转发参数，手动 schema 改用匿名示例。
- 在 `AGENTS.md`、`.trellis/workflow.md` 与指南索引增加入口，明确 PRD、研究、验收、日志摘录、任务总结、Git 提交和 PR 描述的记录规则。
- 为本次文档维护建立独立任务，未改变此前部署任务的交付事实、验收边界或生命周期状态。

## 可复用决策

- 真实连接值集中存于被忽略的本地目录，版本控制内保留 SSH 别名与私有记录路径，避免在每份 PRD 和维护命令中重复同一套连接值。
- 操作命令使用既有 SSH 别名；本地参考文件不自动修改系统 SSH 或 Codex 配置。新工作副本须由授权操作者准备连接配置。
- 长期规则写入 [Private Connection Records Guide](../../../../spec/guides/private-connection-records-guide.md)，并由项目入口和工作流指向该规则；应用 backend/frontend 可执行行为未变化，无需复制为业务接口合同。

## 踩坑与约束

- `.gitignore` 只能排除未受跟踪文件；不能从索引或历史提交中清除已经提交的旧文档内容。
- 当前 `HEAD` 的上述 5 份旧文档仍包含原连接值。本次仅完成工作区文档脱敏，未重写 Git 历史，也未据此声称远程仓库历史已经清除。
- 暂存检查覆盖已暂存的新增/修改文本；本次暂存变更为 0，没有自动暂存文档。提交前应按指南重新扫描暂存内容。
- 验证脚本从本地记录读取待检值，仅输出命中文件路径和数量。验证证据不保存真实连接值，也不展示历史差异中的原始删除行。

## 验证证据

环境：2026-12-09，本地 Windows 工作副本；结构化结果见 [verification.json](verification.json)。

- `git check-ignore -v .trellis/local/instabox-connection.md`：命中 `.trellis/.gitignore` 的 `/local/`。
- `git ls-files -- .trellis/local/instabox-connection.md`：输出为空，确认未受跟踪。
- `git ls-files --cached --others --exclude-standard` 对应文件的当前文本：真实主机和 SSH 用户名命中数为 0。
- 已暂存的新增/修改文本和所有可达提交说明：命中数为 0；没有将未暂存的历史基线索引副本冒充已清除。
- `git diff --check`：通过；任务 `implement.jsonl`、`check.jsonl` 的路径校验通过。
- CodeGraph CLI 可用，`status` 显示索引为最新；本次只涉及 Markdown、忽略规则和任务元数据，全文脱敏通过文件扫描核验。
- 纯文档变更未运行应用构建、Go/前端测试或真实 SSH 探测，未生成单元测试类。

## 未完成事项和下一步

- 本次记录整理已完成，保留待审阅；未执行 Git 提交、推送或任务归档。用户提交前按指南检查可提交与暂存内容。
- 旧文件版本仍可从已有提交中读取。若要清理远程历史，需要另行确定仓库范围及协作方式；普通文档更新不能替代历史清理。
- 当前 SSH/Codex 配置和远端部署保持既有状态，本次未重新验收远端连通性。

## 来源

- 本任务要求与范围：[prd.md](prd.md)。
- 长期记录规范：[Private Connection Records Guide](../../../../spec/guides/private-connection-records-guide.md)、`AGENTS.md`、`.trellis/workflow.md`。
- Git 排除规则：`.trellis/.gitignore`。
- 既有连接任务：`.trellis/tasks/archive/2026-12/12-07-codex-instabox-ssh/prd.md`、`summary.md`、`research/codex-ssh-storage.md`。
- 既有部署任务：`.trellis/tasks/archive/2026-12/12-07-remote-docker-deploy/prd.md`。
- 维护操作说明：`docs/instabox-deployment.md`。
