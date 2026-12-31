# n8n 运维

服务入口：`NET_URL_0492`。通过 `ssh instabox` 维护；真实连接参数只在忽略的 `.trellis/local/instabox-connection.md`。

## 文件与数据

- 独立Compose项目：`/opt/n8n/compose.yaml`，项目名 `n8n`。
- 固定镜像摘要：`/opt/n8n/.env`；审阅副本为本任务 `deploy/images.env`。
- 密码、加密钥与broker令牌：`/opt/n8n/secrets/`，目录0700、文件0600，只在服务器保存。
- 数据卷：`n8n_postgres_data`、`n8n_n8n_data`。数据库与加密密钥、n8n文件卷必须配套备份；不要删除或替换已有 `N8N_ENCRYPTION_KEY`。
- Caddy实际配置：`/opt/nas-content-manager/deploy/Caddyfile`、`deploy/compose.https.yaml`。本任务 `deploy/` 保存实际配置审阅副本。
- Caddy证书卷仍为 `nas_nas_https_data`、`nas_nas_https_config`。n8n只在 `n8n_proxy` 网络接受代理访问，5678、5432、5679、5680未发布到宿主。

## 首次管理员

用户选择自行创建。首次访问保护用户名为 `setup`，访问口令只保存在本机忽略文件 `.trellis/local/n8n-bootstrap.txt`，Windows ACL只授予当前用户访问。它不是n8n管理员密码；服务器只持有bcrypt哈希。直接打开 `/setup` 时浏览器会请求这组访问凭据，之后由用户自行填写邮箱、姓名及管理员密码。

SPA从根路径进入时可能已渲染注册表单；该显示本身不表示注册API开放，提交仍经过 `/rest/owner/setup` 的访问保护。大小写、尾斜线及已测试编码路径均被保护。此限制只覆盖注册页面和owner接口，不拦截正常登录或Webhook。

管理员创建后可保留该限定路径保护；如需移除，先确认 `/rest/settings` 的 `userManagement.showSetupOnFirstLoad` 已为false，然后仅删除Caddy内的 `@initial_setup` 与 `basic_auth` 块，按下方校验并重建。未配置SMTP，邮件密码找回不可用。

## 查询及重启

```bash
sudo docker compose --project-directory /opt/n8n ps
sudo docker compose --project-directory /opt/n8n logs --tail 50 n8n task-runners
sudo docker compose --project-directory /opt/n8n restart n8n task-runners
```

修改普通配置后使用固定镜像重建，持久卷保留：

```bash
sudo docker compose --project-directory /opt/n8n config --quiet
sudo docker compose --project-directory /opt/n8n up -d --no-build --pull never --wait --wait-timeout 240
```

不要把完整 `docker inspect`、展开后的 `docker compose config` 或secret内容复制到日志/聊天。检查实际版本用 `sudo docker compose --project-directory /opt/n8n exec -T n8n n8n --version`；3.x匿名设置不会公开版本或完整回调配置。

## 修改Caddy

在 `/opt/nas-content-manager` 执行，先校验，再仅重建代理。`admin off` 不支持reload；原子替换单文件挂载后也需要重建。

```bash
sudo docker compose run --rm --no-deps --pull never nas-https caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile
sudo docker compose up -d --no-deps --no-build --pull never --force-recreate --wait --wait-timeout 60 nas-https
```

转发头由本站明确归一化，`N8N_PROXY_HOPS=1`。这会将Cloudflare对端作为客户端IP；不要只改成2或盲目信任外部 `X-Forwarded-For`。需要真实客户端归因时，应同时设计Cloudflare可信地址和完整转发链并验证源站直连伪造请求。

## 回退

本次代理备份位于 `/opt/nas-content-manager/.runtime/deploy/n8n-20261212/Caddyfile.before` 与 `compose.https.yaml.before`。确认没有后续修改时，可恢复这两个文件，校验后仅重建 `nas-https`；如果已有新站点，按差异仅移除n8n站点、bootstrap环境注入和 `n8n_proxy` 附加网络，不能覆盖之后的修改。

停用独立服务可执行 `sudo docker compose --project-directory /opt/n8n stop`，保留所有卷和secret。Cloudflare DNS记录需另行停用或删除。不要执行 `down -v`、全局prune或清理NAS媒体/证书卷。

未来升级前先备份数据库和密钥，核对官方版本与迁移说明；主应用与runners必须同步版本并固定新摘要。数据库迁移后的回退需要配套数据库备份，不可假设只换旧镜像安全。

> `NET_` 网络端点与来源见[本地记录](../../../../local/markdown-network-endpoints.md)。
