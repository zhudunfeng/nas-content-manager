# Markdown 网络端点迁移复盘

## 交付

- 按 Git 索引审查 891 份受跟踪 Markdown。归档前复核确认 201 份文档保留端点迁移记录，并更新项目记忆和指南索引。公开链接、示例地址、回环地址、容器端口、监听端口和默认端口均纳入迁移范围。
- 端点按来源路径和迁移前行号保存在受 Git 忽略的本地记录。实际 Instabox SSH 主机、端口和用户名继续集中在既有 SSH 私有记录。
- 版本化文档通过占位符与本地条目关联。外部链接改为本地引用，网络图片以描述或文本链接保留来源。执行文档里的示例前需从本地记录填入实际值。

## 可复用做法

- 先确认忽略规则，再将本地记录落盘并替换版本化文档。复扫时同时检查工作树、Git 索引和未忽略的新文本。
- CodeGraph CLI 可用，当前文件语言列表未收录 Markdown。以 Git 文件清单作为全文审查范围，覆盖隐藏目录与历次 Trellis 归档。
- 组合扫描协议地址、独立域名、IPv4、IPv6、CIDR、转发语法及数字端口。额外按语境复核日志、表格、代码注释和紧贴英文词的端口。将版本、状态码、权限组编号、源码行号和已有相对链接保留在原处。
- 后续文档的路径约定和提交前检查已写入[私有连接记录指南](../../../../spec/guides/private-connection-records-guide.md)。
- AI 会话通过 [AGENTS.md](../../../../../AGENTS.md) 发现目录说明。专项操作只查所需条目，普通开发可在缺少私有文件的检出中继续。相关文档统一保留标识和路径，避免将本地值复制到上下文、日志或版本化文件。

## 本地验收

- 使用工作区验证脚本对照 Git 索引和当前文件，检查端点候选、来源行、占位符、已有仓库内链接、私有值以及暂存区。验证命令如下。

~~~text
python -B scripts/project_env.py -- python -B .runtime/tmp/verify_markdown_network.py
python -B scripts/project_env.py -- python -B .runtime/tmp/verify_markdown_network_provenance.py
git -c core.safecrlf=false diff --check
git check-ignore -v -- .trellis/local/markdown-network-endpoints.md .trellis/local/instabox-connection.md
git ls-files -- .trellis/local
~~~

- 扫描规则的覆盖依据见[语法抽查](research/syntax-coverage.md)，任务范围见 [PRD](prd.md)。本地脚本位于仓库忽略的 .runtime/tmp 目录。
- 归档前原任务状态为 `review`，没有活动父子任务。当时的当前任务为 `12-30-uav-site-acquisition-repair`。本轮只归档 Markdown 端点任务。
- 归档前复扫覆盖 894 份工作树 Markdown（含本任务的三个文档）。修复四个紧贴正文的悬空占位符后，761 个本地条目全部可解析，1,335 条迁移前来源行记录齐全，299 处链接指向本地 URL 条目。端点候选、失去的仓库内链接、可提交文本中的已知私有值及暂存变更均为零。源码引用和行号按原语义保留，客户端及 NAS 本轮只有文档验收。

## 待评审事项

- 等待工作树差异评审。当前 Git 索引仍指向迁移前版本，提交前应复扫暂存内容。旧提交以及已存在的远端副本仍保留旧内容。
- 审查范围为 Markdown，并以可提交文本交叉确认已知私有值。源码与运行配置的完整端点盘点、历史清理和目标环境验收均未执行。
