# Codex Instabox SSH 配置交付

## 实际交付

- 2026-12-07 在 `C:/Users/Administrator/.ssh/config` 追加 `instabox`，保留原有 `NET_IP_0008` 条目；新增参数逐项提供中文注释。
- 目标通过 SSH 别名 `instabox` 引用；真实主机、端口和用户名仅保存在 Git 忽略的 `.trellis/local/instabox-connection.md`。复用本机已存在且可用的密钥，无需新建或上传密钥。
- 在 `C:/Users/Administrator/.codex/.codex-global-state.sqlite` 的 `settings` 表，更新 `scope=global`、`key=codex-managed-remote-connections`，追加 Instabox 连接。
- SSH 配置备份：`C:/Users/Administrator/.ssh/config.before-codex-instabox-20261207.bak`。
- Codex 单项配置备份：`C:/Users/Administrator/.codex/instabox-ssh-before-20261207.json`。

## 可复用决策与参数说明

经当前安装版本 bundle 的原生注册路径核对，采用 SSH 别名连接的原生格式：

| 字段 | 值 | 中文说明 |
| --- | --- | --- |
| hostId | remote-ssh-discovered:instabox | 按应用原生算法生成的连接标识 |
| displayName | Instabox | 远程主机显示名称 |
| source | discovered | 通过本机 SSH 配置别名解析目标 |
| alias | instabox | SSH 配置中的快捷主机名 |
| hostname | null | 主机地址由 SSH 别名配置解析 |
| sshPort | null | 端口由 SSH 别名配置解析 |
| identity | null | 身份与密钥由系统 SSH 配置和默认密钥解析 |

## 踩坑与约束

- 当前版本连接存储在 SQLite；不能把连接字段猜测写入 `config.toml` 或旧全局 JSON。
- 应用持有内存快照。直接写库只证明持久保存，不能据此宣称当前应用进程已加载或连接；需本轮结束后重启 Codex。
- 更新单项配置时使用 SQLite 事务，并先保存原值，避免替换其他全局状态。
- 单次额外远端能力探测遭 SSH 网关关闭连接；不作为成功证据，未据此推断远端软件能力。

## 验证证据

- 原始 SSH 地址：`BatchMode=yes`、`StrictHostKeyChecking=yes`、`ConnectTimeout=15`，退出码 0，返回 `CODEX_SSH_OK`、`Linux x86_64`、`/data/home`。
- `ssh -G instabox`：历史核验确认主机、用户名和端口符合用户指定值，保活 30 秒、失败阈值 3 次；真实连接值按本地私有记录保存。
- `ssh instabox` 使用相同非交互与严格主机校验，退出码 0，返回 `CODEX_ALIAS_OK`、`Linux x86_64`、`/data/home`。
- 写入后通过独立只读 SQLite 连接核对所保存条目一致。
- 本任务只修改本机连接配置与 Trellis 记录，无业务代码、数据库业务迁移或生成的单元测试类，项目 lint/typecheck 不适用于本次修改。

## 未完成事项和下一步

持久配置与 SSH 登录验证已完成。应用内实际加载、远程运行时安装/连接尚未执行，用户需在本轮结束后重启 Codex，再选择 Instabox。未重启正在执行本次任务的应用。

## 来源与 spec 判断

- 原始需求：本聊天用户提供的 SSH 命令。
- 精确存储格式、加载边界和安装版本证据：`research/codex-ssh-storage.md`。
- 既有远端项目根与操作说明：`docs/instabox-deployment.md`；真实连接参数仅见本地 `.trellis/local/instabox-connection.md`。
- 本次属于个人桌面客户端配置，不改变本项目可执行合同，因此不将特定客户端版本的内部存储结构写入项目 backend/frontend spec。若后续开发项目级远程运维能力，再建立对应合同。

本任务未归档、未提交，不以生命周期状态替代验收证据。

> `NET_` 网络端点与来源见[本地记录](../../../../local/markdown-network-endpoints.md)。
