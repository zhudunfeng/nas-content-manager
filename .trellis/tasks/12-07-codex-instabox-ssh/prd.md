# 配置 Codex Instabox SSH 连接

## 目标

将用户提供的 SSH 地址保存到本机 Codex，使用既有 SSH 密钥连接远端。

## 要求

- 使用已有 SSH 别名 `instabox`；真实主机、端口和用户名仅保存在 Git 忽略的 `.trellis/local/instabox-connection.md`，不写入 PRD 或提交说明。
- 保留已有 SSH 主机配置，新增易用别名 `instabox`，每个新增参数带中文解释。
- 保存 Codex 远程主机配置，核对实际持久格式，不凭猜测添加字段。
- 验证 SSH 身份认证与远端基本信息；如应用必须重新加载，明确说明验证边界。
- 保留当前其他任务与业务代码；不重启正在执行的 Codex 进程。

## 验收

- [x] `ssh instabox` 的配置解析正确且非交互认证成功。
- [x] Codex 远程主机持久配置通过 `instabox` 别名引用指定地址与端口。
- [x] 记录本机配置路径、修改前备份和验证结果。

## 加载边界

已保存至本机 Codex 持久配置，应用当前使用内存快照，需用户在本轮结束后重启 Codex 加载。未声称当前进程已连接远端，未触发远端运行时安装。

## 已有证据

2026-12-07 使用系统 SSH、BatchMode=yes、StrictHostKeyChecking=yes 访问用户原始地址成功，返回 `CODEX_SSH_OK`、`Linux x86_64` 和 `/data/home`。

## 范围

仅配置本机 SSH 与 Codex 远程连接，不更改远端项目部署或账号密钥。
