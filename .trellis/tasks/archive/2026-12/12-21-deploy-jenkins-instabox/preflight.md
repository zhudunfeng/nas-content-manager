# 预检历史

以下 Windows OpenSSH 失败属于历史证据；后续已用 Git Bash 成功直连，最新状态见 [远端验收](verification.md)。

| 检查项 | 实测结果 |
| --- | --- |
| SSH 别名一致性 | `ssh -G instabox` 解析出的主机、端口、用户与私有记录一致；未输出实际参数。 |
| SSH 服务 | 严格主机密钥校验下能连接到 SSH 网关。服务端仅声明 `publickey`，本机客户端提供的公钥未获接受，登录退出 255。 |
| SSH Agent | 当前 Windows OpenSSH 会话未能连接到 SSH Agent；未修改服务、SSH 配置或密钥。 |
| 本机 OCI CLI | 当前 Windows 执行环境 PATH 未解析到 `oci`，历史 Windows 安装记录的入口在当前执行环境不存在；未读取任何云认证文件内容。 |
| 私有记录 | `git check-ignore` 确认由 `.trellis/.gitignore` 的 `/local/` 忽略，`git ls-files` 无记录。 |
| 远端状态 | 未登陆，无 Docker、Compose、端口、目录和云身份的远端证据；未上传、修改或启动任何远端资源。 |

下一步：授权用户恢复 `ssh instabox` 的公钥登录；已确认 OCI 指 Instabox SSH 宿主机；当前 Windows 检查只保留为历史调查。任务继续 planning，不归档；未改应用代码或生成单元测试。

补充复测：从私有记录校验出的参数直接连接（不经过别名设置），以及使用 `ssh instabox` 各复测一次，均返回 `Permission denied (publickey)`；没有远端变更。

## 继续执行与本地静态验收

- 按用户指定的 SSH 实际参数直接连接（未使用别名），交互登录和只读预检尝试均退出 255，`Permission denied (publickey)`；远端脚本未执行。无远端写入、镜像拉取或容器启动证据。
- 本地 Docker Compose 2.6.1 使用占位镜像引用渲染为 JSON；断言通过：单服务、镜像参数强制提供、回环端口、唯一的持久化绑定、禁止提权和日志轮转。`create_host_path: false` 在 2.6.1 渲染时为 `bind: {}`，验收分别检查声明值和渲染未启用自动创建；实际 bind 行为需在 Instabox 验证。占位镜像未拉取，不是部署选型。
- 本地 Docker daemon 不可用，未运行容器冒烟测试。已准备独立 Compose 和部署手册；SSH 恢复后仍需完成 Controller、宿主机 OCI Agent 和真实只读认证验收。
