# ADUN003 VS Code 网页服务交付

## 实际交付

通过 `ssh instabox` 在 `/opt/vscode` 部署独立 Compose 项目 `vscode`，官方 ARM64 code-server4.150.0，固定版本与不可变摘要见 `provision.json`。默认打开 `/workspace`；用户代码直接绑定 `/mnt/data/vscode_data/workspace`，完整 HOME、配置、扩展和缓存绑定 `/mnt/data/vscode_data/home`。真实挂载与数据盘 UUID、Dev/Ino 一致，两处目录均由UID1000实际写入并验证。

公网入口为 `NET_URL_0539`。DNS 已存在且由 Cloudflare 代理，无需变更记录、开启新浏览器或新增 OCI 端口。复用实时 Caddy 自动证书与NET_PORT_0006/NET_PORT_0010；新建外部 `vscode_proxy` 并持久声明在服务器 HTTPS Compose 中。网络仅包含 Caddy 与编辑器，无公开编辑器端口。

启用独立随机访问密码，内置认证没有用户名。运行配置只存 Argon2id 哈希；明文仅服务器root0600 `/opt/vscode/secrets/access.json` 和本机忽略文件 `.trellis/local/vscode-access.txt`，本机ACL仅当前用户。认证Cookie经本站代理补充 Secure，保留HttpOnly/SameSite。只读根、有限资源与轮转日志，HOME和工作区可写，不引入NAS数据或Docker socket。

现有14个容器中仅HTTPS代理因配置变更有限重建；其他13个原容器的ID和启动时间保持，应用数据与配置保留。重建编辑器进行持久化验证时，其余14个容器没有变化。最终15个容器运行，所有已配置健康探针正常。

## 验证证据

- `provision.json`：实际官方镜像、架构、私有认证、独立网络和14个旧容器未变。
- `proxy.json`：候选完整校验，生效Compose仅增加代理网络，其他13容器未变。
- `secure-cookie.json`：基于精确代理指纹的本站Cookie修复，其他14容器未变；最终Caddy指纹以此报告为准，早期proxy报告保留当时事实。
- `verification.json`：公网Cloudflare健康200，源站正常CA/域名证书验证通过，HTTP308保留路径查询；匿名编辑器302至登录，错误密码拒绝，正确密码302后编辑器200；三份引用CSS/JS真实200且记录摘要；无Rocket Loader改写。WebSocket同源认证101、匿名401、外来源403。登录及退出Cookie均Secure/HttpOnly，退出清空Cookie。
- `persistence.json`：仅重建编辑器后代码与HOME探针内容保留，配置不变，扩展目录身份不变；环境与挂载按映射比较，其他14容器未变，探针已清理。
- `runtime.json`：最终15容器运行与全部已配置健康检查正常，两个实际绑定Dev/Ino一致，专属网络只有两个预期容器，正确自动恢复策略与文件权限，证书SAN/有效期来自真实源站连接。
- `review.md`：独立审查；`local-check.json`、`privacy-check.json`及`completion-check.json`记录最终本地与完成条件。

原始服务器报告时间按实际远端UTC保留；任务目录名由已有Trellis工具生成，不据此改写客户端日期或历史证据。

## 失败与修复

1. 首次代理预检因Compose2.35规范化增加空 `ipam: {}` 而中止，生产未改；明确接受该空对象后复验。见 `proxy-preflight-failure.json`、`proxy-preflight-diagnostic.json`。
2. 第二次代理重建后严格字段断言失败并恢复两个代理文件。原脚本没有保存具体断言原因，不能确认为某个字段；独立回退诊断证明原13容器均未变化且两个文件已恢复，代理镜像/环境/挂载相等。改为环境按键、挂载按目标路径比较，并补充逐项异常后再次发布成功。见 `proxy-rollout-failure.json`、`proxy-rollback-diagnostic.json`；不将失败尝试改成通过。
3. `verification-attempt1.json` 发现上游登录Cookie无Secure。官方固定版本源码确认不根据转发协议补充；仅本站Caddy逐条补充，最终登录和退出实测通过。
4. `verification-attempt2.json` 同时保留当时Cookie问题和资源超过12MiB预算的失败。实际workbench.js约26MiB，将有界请求预算改为64MiB后验证所有引用资源，不跳过资源检查或TLS。`verification-attempt3.json` 是重建前首次完整成功，`verification.json` 是重建后最终成功，增加退出验证。
5. 首次全文隐私扫描在四个既有文件匹配到与登录用户名同名的公开发行版标记、系统包版本和官方文档域名。保留 `privacy-raw-matches.json`，逐处人工核实后仅对这些局部公开语境分类，不修改原始历史证据或豁免整个文件。最终扫描仍对真实主机与访问密码检查全文，暂存内容单独检查，结果见 `privacy-check.json`。

## 可复用决策与后续部署影响

独立开发环境不加入NAS固定产品模板，避免两者升级互相重建。`scripts/deploy_oci.py` 只更新NAS/worker，不覆写实时代理文件；新网络声明会保留。后续维护应继续使用新盘真实路径，保存完整HOME并保留Argon2配置，不再生成新的初始凭据。部署和长期约束已写入 `.trellis/spec/backend/oci-vscode-contract.md` 和 `docs/oci-vscode-deployment.md`。

固定官方镜像入口含fixuid，本部署显式启动code-server并启用Docker init，适配只读根和禁止提权。开发依赖放HOME/工作区，系统级工具通过派生镜像准备。健康端点不等于真实登录与编辑器可用，协议升级也不等于完整开发任务。

## 维护、回退与边界

维护命令和备份范围见 `docs/oci-vscode-deployment.md`；服务器同副本位于 `/opt/vscode/README.md`。原完整代理配置、候选、容器基线与日志均在root私有 `/opt/vscode/.ops`。停用只stop独立服务并保留数据；需要回退代理时检查当前仍为本轮最终指纹，按差异移除本站点和网络，不能恢复陈旧完整快照覆盖其他修改。无须回退NAS数据迁移，也不得清理先前迁移原目录。

本次未重启实例、未测试缺盘开机、未创建定时备份，未使用浏览器渲染编辑器或运行真实开发工具链，也未克隆用户仓库/安装扩展；这些不作为当前交付的已验证能力。所有当前部署验收已完成，无必需后续事项。未Git提交或归档。

## 来源路径

本任务PRD、研究、上述JSON证据和独立review；维护模板 `deploy/vscode/`；操作脚本在忽略的 `.runtime/ops/vscode_*.py`，SSH传输复用 `.runtime/deploy/oci-recycle-20261219/remote.py`，真实连接只在 `.trellis/local/instabox-connection.md`。

> `NET_` 网络端点与来源见[本地记录](../../../../local/markdown-network-endpoints.md)。
