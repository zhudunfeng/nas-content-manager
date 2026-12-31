# ADUN003 code-server 开发工具链交付

## 实际交付

通过 `ssh instabox` 在 OCI 原生 ARM64 构建并部署独立 `/opt/vscode` 项目。用户确认 g 指 voidint/g。现有 `NET_URL_0539` 继续使用原密码；未修改 DNS、Caddy、OCI 端口、NAS 应用或其他容器。部署与数据位置延续原契约：`/mnt/data/vscode_data/home` 和 `/mnt/data/vscode_data/workspace` 直接绑定。

预装 SDKMAN!5.24.1/native0.8.1、Temurin JDK21.0.13+9；nvm0.40.3、Node24.24.0/npm11.21.3；uv0.14.0、Python3.13.18；voidint/g1.8.0、Go1.27.5。镜像也包含常规原生构建依赖。维护源码位于 `deploy/vscode/`，默认版本和公开校验值只在 `toolchains.env` 维护。

最终镜像标签 `nas-code-server-dev:toolchains-fd47bfc7ef3348a7`，镜像ID `sha256:6b8192181ac3b4f69335ff2faf1fd49e6be4762f5673b36abc736908ebe96533`，约2.28GB。最终容器 `470a31562b216dcad23de707c83930514dfc6e9a3313c52740b0f7a2452b559d`。代码、HOME、认证、扩展目录和版本选择在上线及再次重建后均保留。其他14个容器ID/启动时间不变；最终15个运行，所有已配置健康检查通过。

## 可复用决策

- HOME 挂载会遮蔽镜像 HOME。构建时在最终绝对路径安装工具，再移到 `/opt/vscode-devtools/seed`，普通用户首次启动补回缺失文件；uv Python 的路径修复及各管理器绝对链接得以保留。
- 保持 UID/GID1000、只读系统根、512MiB临时目录、2GiB/1.5CPU/512进程限制、无公开端口和现有私有网络。用户后续版本与缓存留在数据盘；uv本身随镜像更新。
- 缺失文件和完成标记通过同目录临时文件、完整复制/元数据/fsync、无覆盖硬链接发布。保留用户文件及符号链接选择，不沿目标符号链接写入；普通文件/目录类型冲突和不完整shell块明确失败。
- `.bashrc`、`.profile` 和已有 `.bash_profile` 追加带标记且可回退的加载块；编辑器启动时加载相同环境。SDKMAN!/nvm是Bash函数，语言可执行程序同时通过稳定PATH对扩展可见。
- 构建上下文默认拒绝全部，只允许六个明确构建文件，不发送`.env`、凭据、运维备份或用户代码。候选先构建并断网验收，之后才有限更新编辑器。启动器放在昂贵工具安装层之后，便于修复时复用缓存。

长期维护规则已回写 `.trellis/spec/backend/oci-vscode-contract.md` 和 `docs/oci-vscode-deployment.md`，服务器维护文档同步至 `/opt/vscode/README.md`。

## 踩坑与约束

独立审查重现并修复了直接复制中断留下半文件、完成标记截断、shell加载块部分追加、文件目录冲突、沙盒命令链误报成功、构建超时不发布结果以及旧维护命令问题。验证细节见 `review.md`、`review-local-check.json`，故障注入均在临时目录完成并清理。

首轮与第二轮镜像构建均成功，但在上线前补强启动器，作为候选证据保留 `build-attempt1-*`、`build-attempt2-*`；最终构建与源码身份以 `build-start.json`/`build-status.json` 为准。首轮沙盒因验收脚本启用 nounset，触发上游SDKMAN!函数读取可选位置参数的错误；启动种子本身已成功。保留 `sandbox-attempt1.json` 和诊断片段，修正测试脚本为普通Bash语义后，在同一最终镜像上从全新HOME重新离线验收通过。未将失败报告改为成功。

镜像升级只补缺失文件，不强制覆盖用户默认版本；更换默认版本后，已启动扩展可能需要重载。已完成标记不会自动修复用户手工删除的工具。镜像基础和第三方包固定版本/摘要，系统APT包来自构建时官方源，并非冻结整个Debian仓库快照。

任务目录与远端时间按工具实际记录保留。研究另行注明客户端日期上下文与实际观察到的上游构建日期，不据此声称这些版本在较早日期已存在。

## 验证证据

- `inventory.json`：实际磁盘、平台、原容器和用户配置指纹基线。
- `build-start.json`、`build-status.json`：完整源码摘要、原机构建、ARM64和不可变镜像ID。
- `sandbox.json`：完全断网、新HOME、UID1000/只读根/同资源限制，Java/Go编译执行、Node执行、uv离线虚拟环境和SSL/SQLite、交互Bash函数、无交互shell的可执行解析、重复初始化和用户配置保留，探针与沙盒已清理。
- `rollout.json`：现有生产HOME功能检查通过，代码/HOME探针、认证、Caddy、挂载和安全限制保留，其他14容器不变。
- `persistence.json`：再次只重建编辑器后工具目录Dev/Ino与版本选择、shell/认证和扩展目录保留，真实挂载Dev/Ino一致；两个探针已清理。
- `verification.json`：正常CA源站/公网HTTPS、HTTP308、匿名登录门槛、错误密码拒绝、正确登录、三份真实静态资源、无RocketLoader重写、Secure/HttpOnly登录与退出Cookie、已认证WebSocket101/匿名401/外来源403；五个原站点HTTP200。
- `runtime.json`：最终源码/镜像/运行容器绑定，预装二进制摘要和实际版本、限制、网络、全部容器健康与空间事实。
- `local-check.json`、`privacy-check.json`、`completion-check.json`：最终本地适用检查、来源字节一致性、私密值与完成条件。

## 维护、未完成事项及下一步

当前请求的工具链上线和验收已完成，无必须后续事项。用户刷新网页并新建Bash终端即可使用。实际业务项目、编辑器扩展、额外运行时版本的联网安装、浏览器真实渲染、实例重启和缺盘开机未作为本轮验收。未创建新定时任务或修改Docker守卫，未执行Git提交或任务归档。

回退材料和完整诊断保留在服务器root私有 `/opt/vscode/.ops/toolchains/`；恢复旧镜像须恢复配套Compose入口，保留整个HOME/工作区及认证。忽略的运维脚本位于 `.runtime/ops/vscode_toolchains_*`，复用现有SSH传输；真实连接仅在 `.trellis/local/instabox-connection.md`，不进入任务证据或远端构建上下文。

## 来源路径

本任务PRD、`research/toolchain-installation.md`、上述真实JSON和审查记录；`deploy/vscode/`、`docs/oci-vscode-deployment.md`、`.trellis/spec/backend/oci-vscode-contract.md`；前置部署 `.trellis/tasks/archive/2026-12/12-19-adun003-vscode/`。

> `NET_` 网络端点与来源见[本地记录](../../../../local/markdown-network-endpoints.md)。
