# 双 NAS 域名维护

在既有 `ssh instabox` 会话中维护 `/opt/nas-content-manager/deploy/Caddyfile`。本任务 `deploy/aliases.caddy` 仅为两个新增站点的审阅片段；始终读取线上完整文件，保留原 NAS、MoviePilot、n8n 与私有探针。

两个入口使用 HTTPS NET_PORT_0010，由 Docker 网络连接 `nas:NET_PORT_0002`；无需在浏览器加 `:NET_PORT_0002`，无需新增 OCI 端口。证书由 Caddy 自动管理，命名卷不能删除。

各站点的 `route` 必须先拒绝不等于该站点完整 HTTPS Origin 的整个头集合，再条件转换合法值。不要删掉前置检查、改为任一头匹配或清空应用的唯一公网来源。更新 Caddy 版本时重新验证空头、重复头、错误协议与跨站 Fetch Metadata。

修改后先执行以下命令，成功才重建代理：

```sh
cd /opt/nas-content-manager
# 校验实时完整配置，不发布临时容器端口。
sudo docker compose run --rm --no-deps --pull never nas-https caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile
# 禁用运行时管理 API 的代理使用重建刷新只读绑定，保留证书卷。
sudo docker compose up -d --no-deps --no-build --pull never --force-recreate --wait --wait-timeout 60 nas-https
```

本轮精确回滚：先确认没有后续编辑。下列 `cmp` 不通过时停止并人工合并，不能覆盖用户后续修改。

```sh
cd /opt/nas-content-manager
# 此路径仅指向本轮服务器私有回滚材料。
alias_backup=.runtime/deploy/nas-alias-20261214
# 只恢复仍与本轮候选完全相同的配置。
if sudo cmp -s deploy/Caddyfile "$alias_backup/Caddyfile.candidate"; then
    # 保留本轮前完整站点，不触碰数据与认证环境。
    sudo install -m 644 "$alias_backup/Caddyfile.before" deploy/Caddyfile
    # 校验通过后才重新创建代理，命令失败则停止该分支。
    sudo docker compose run --rm --no-deps --pull never nas-https caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile &&
    sudo docker compose up -d --no-deps --no-build --pull never --force-recreate --wait --wait-timeout 60 nas-https
else
    # 后续变更需要人工合并，避免回滚覆盖。
    printf '%s\n' '配置已有后续修改，停止自动回滚。'
fi
```

回退后新增域名的代理入口失效，DNS 记录仍由用户管理。不要执行 `down -v` 或清理证书/媒体卷。验收边界见 `verification.json` 和 `summary.md`。

> `NET_` 网络端点与来源见[本地记录](../../../../local/markdown-network-endpoints.md)。
