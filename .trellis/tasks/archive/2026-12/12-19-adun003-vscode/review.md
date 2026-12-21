# Independent deployment review

## Findings (fixed)

- `deploy/vscode/vscode.caddy`：固定 code-server4.150.0 的登录 Cookie 实测没有 `Secure`。主代理已在本站的上游响应逐条追加该标志，并同步维护模板、文档和线上配置。`secure-cookie.json` 记录完整候选校验和其他14容器不变；`verification-attempt3.json` 证明公网登录 Cookie 同时具有 HttpOnly、Secure、SameSite=Lax。本审查未再次修改模板。
- 代理预检首次未接受 Compose2.35 外部网络的空 `ipam` 对象；其后一次发布又因运行字段断言失败而回退。主代理已将挂载按目标路径、环境按键值比较，拒绝非空 IPAM 或其他未知参数，并保留失败与回退证据。第二次失败的原始具体断言没有保留，不能根据后续成功倒推原因。`proxy.json` 是另外一次成功发布证据，未改写历史失败记录。
- 首轮公网验收严格拒绝缺少 Secure 的 Cookie；第二轮因实际约26MiB的 workbench.js 超过12MiB取样上限而失败。后续明确将有界预算提升到64MiB并实际读取三份资源，未通过跳过资源、关闭认证或关闭 TLS 校验规避失败。

## Findings (not fixed)

无未修复阻塞项。未发现维护模板、已执行操作和现有成功证据之间的冲突。

本审查不把HTTP、静态资源与WebSocket升级当作浏览器渲染或完整开发工具链验收；没有启动浏览器、执行真实项目构建、安装扩展或重启实例。最终退出清Cookie检查和收尾隐私扫描由主代理在完成报告中单独记录。

## Review scope and evidence

- 审查 PRD、`research/code-server.md`、维护 Compose/Caddy/文档、`.runtime/ops/vscode_{provision,proxy,verify,persistence}.py`。只读查看操作脚本，未执行远程命令或改动正在运行的脚本。
- `provision.json`：官方固定ARM64镜像及摘要、正确数据盘UUID、UID/GID1000、无宿主端口、单独代理网络、Argon2口令摘要和原14容器启动时间保持。
- 维护 Compose：`/home/coder` 与 `/workspace` 直接绑定真实数据盘目录，`create_host_path:false`，无NAS业务目录、Docker socket或宿主根目录挂载。只读根配独立可写HOME、工作区与有界tmpfs；内存/CPU/PID和日志都有上限。
- `proxy.json`：有效Compose只有预期专属网络变化，既有13个非代理容器保持；Caddy镜像、环境和证书挂载保持。`secure-cookie.json` 又独立记录Cookie修复时其他14容器保持。
- `verification-attempt3.json`：真实Cloudflare HTTPS健康200、匿名编辑器302登录、错误密码拒绝、正确密码登录302及编辑器200；三份实际JS/CSS资源200；同源已认证WebSocket101、匿名401、外部Origin403；HTTP308；源站正常CA/SNI验证；五个旧域名200。未发现Rocket Loader对返回页面的改写。
- `persistence.json`：仅重建code-server且镜像不变；工作区和用户数据探针、配置及扩展目录身份保留，14个其他容器ID/启动时间不变，本轮探针清理完成。
- `scripts/deploy_oci.py` 仅检查并更新现有NAS/worker，不覆盖远程Caddy或HTTPS Compose，因此不会因普通NAS更新删除本次持久网络声明。未来发布仍须以实时完整代理配置为准。

## Verification

- Lint / syntax：通过。最后复查时14个`vscode_*.py`脚本通过Python3.8 AST语法检查；维护YAML解析成功，存储、用户、能力、认证与网络边界断言通过；适用文件的`git diff --check`通过。
- TypeCheck：该部署模板任务没有独立配置的静态类型检查器；未宣称执行Go/Vue类型检查。所有新增运维方法签名有类型、中文方法说明，配置有中文解释。
- Tests：上述真实远程协议、运行身份和容器重建证据通过。未增加临时单元测试文件，也未把Go/Vue全量测试列为本次验证。
- Privacy：审查时18个本任务/部署/文档文本没有私有连接记录的实际主机或用户名；`.trellis/local/instabox-connection.md`、`.trellis/local/vscode-access.txt`与`.runtime/ops/`被忽略，两个私有文件没有受Git跟踪。最终全工作区和暂存内容扫描由主代理收尾。

未提交、归档、替换其他人的更改或读取实际口令。
