# Private Connection Records Guide

审查 Git 管理的 Markdown、部署说明、验收证据、日志、任务记录及提交说明时，按本指南处理网络端点和真实连接信息。

## Store local connection values

- Git 管理的 Markdown 使用 `.trellis/local/markdown-network-endpoints.md` 记录域名、IPv4、IPv6、网段和端口。公开 URL、回环及示例地址、容器端口映射、监听端口和默认端口同样引用本地记录。

- Keep the actual Instabox SSH host, port and username only in `.trellis/local/instabox-connection.md`. Explain every parameter in Chinese; do not copy private keys or passwords into the file.
- `.trellis/.gitignore` excludes `/local/`. Create private records only after the ignore rule exists, and never force-add them, attach their contents to a PR, or include them in deployment uploads.
- Versioned records may reference the local file path and the SSH alias `instabox`. Other checkouts will not contain the private file; obtain the connection configuration from the authorized operator without adding real values to versioned documents.

## AI 会话按需查阅

- 普通 AI 会话只需读取本指南。代码检索仍优先使用 CodeGraph，Markdown 审查使用 Git 文件清单。日常代码阅读、编辑、构建和本地测试可以在没有 `.trellis/local/` 的检出或 worktree 中继续。
- 只有当前操作确实需要端点时，才按文档的 `NET_` 标识读取本地记录的一条内容。Instabox 优先走 `ssh instabox`。需要补齐值时优先查询授权的本地配置，操作涉及缺失值时只记录该步骤的阻塞原因，并继续其余工作。
- 将 `.trellis/local/` 排除在 AI 启动上下文、全量索引和诊断归档之外。项目记忆只记录使用规则、路径和标识，运行日志和对话只输出脱敏结果。避免把占位符直接作为运行配置或请求目标。

## Write reusable instructions

- 保留参数名称、协议含义、部署路径、容器服务别名和验收结论。迁移已有值时，使用可搜索的 `NET_` 标识，本地条目记录原值、来源文件和迁移前行号。区分端口和源码行号、版本、时间或状态码。
- 外部 Markdown 链接可指向本地记录对应条目，已有仓库相对链接仍指向原文件。执行命令或应用配置前先填写网络占位符。

- Use `ssh instabox` for login and `ssh -N -L NET_PORT_0004:NET_IP_0001:NET_PORT_0004 instabox` for a tunnel. The local SSH configuration resolves the actual connection values.
- In examples of a manual connection schema, use anonymous values such as `<ssh-user>@<ssh-host>` and an illustrative port unrelated to the private record.
- Preserve deployment paths, acceptance evidence and unresolved work. Replace identifying connection values without turning historical checks into new remote acceptance claims.
- Keep real host/user values out of PRDs, summaries, research, evidence, journal entries, log excerpts, commit bodies and PR descriptions. Refer to the alias and private record instead.

## Verify before committing or uploading

- 使用 Git 文件清单扫描 Markdown 工作树及未被忽略的新文档。确认新占位符能查回本地条目，原有仓库内链接仍可解析。运行 `git check-ignore -v .trellis/local/markdown-network-endpoints.md`，并确认 `git ls-files -- .trellis/local` 输出为空。

- Scan tracked and unignored new text files for the private record's actual host and username; print only matching paths and counts. Scan staged content separately so an older staged copy cannot restore removed values.
- Run `git check-ignore -v .trellis/local/instabox-connection.md` and confirm `git ls-files -- .trellis/local/instabox-connection.md` is empty. Ignore rules do not remove an already tracked file from the index.
- Review commit and PR descriptions without pasting private connection values into verification output. A clean working tree does not remove old file contents from Git history; report historical exposure separately, and do not rewrite history or force-push as part of ordinary record cleanup.

See [Archive Retrospective Guide](./archive-retrospective-guide.md) for the evidence that must survive task archival.
