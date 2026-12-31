# OCI 实例 Caddy 维护

当前部署根为`/opt/nas-content-manager`，宿主配置`deploy/Caddyfile`只读挂载到容器`/etc/caddy/Caddyfile`，Compose服务名为`nas-https`。在已有SSH终端执行以下Linux命令；本机连接别名为`ssh instabox`，本机私有SSH配置见忽略文件`.trellis/local/instabox-connection.md`。

后续已增加MoviePilot独立域名，当前完整配置审阅副本见`../12-12-moviepilot-https/deploy/Caddyfile`；下方NAS示例仅展示原站点，编辑时需保留其他已有站点。

## 修改、校验与应用

```bash
cd /opt/nas-content-manager
# 保存当前文件，变量仅属于当前终端。
caddy_backup="deploy/Caddyfile.bak.$(date +%Y%m%d-%H%M%S)"
sudo cp -a deploy/Caddyfile "$caddy_backup"
# 编辑宿主文件；nano 中 Ctrl+O 保存、Enter 确认，Ctrl+X 退出。
sudo nano deploy/Caddyfile
# 使用新容器读取宿主最新文件校验，通过后仅重建代理。
sudo docker compose run --rm --no-deps --pull never nas-https caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile &&
sudo docker compose up -d --no-deps --no-build --pull never --force-recreate --wait --wait-timeout 60 nas-https
# 查看代理状态和最近日志。
sudo docker compose ps nas-https
sudo docker compose logs --tail=100 nas-https
# 从实例检验实际域名入口，保留完整TLS校验及正常浏览器UA。
curl --fail --show-error --silent --max-time 30 --user-agent 'Mozilla/5.0' NET_URL_0484
```

当前配置的关键部分：

```caddyfile
{
    # 管理API关闭，通过只读配置与容器重建更新。
    admin off
}

NET_HOST_0052 {
    # 压缩适用响应，媒体仍由应用负责Range。
    encode zstd gzip
    # Docker内部网络访问主应用。
    reverse_proxy nas:NET_PORT_0002
}

:8081 {
    # Compose存活探针使用，不能删除或发布到公网。
    respond /healthz "ok" 200
}
```

`admin off`意味着当前不能使用`caddy reload`热更新。仅`docker compose restart`也可能保留编辑器原子替换前的单文件挂载，所以使用`--force-recreate`。生效时HTTPS连接会有短暂中断。主应用和其他服务不随该命令重建。

## 单次配置回退

在同一终端中，`$caddy_backup`仍指向修改前备份；新终端先从`deploy/Caddyfile.bak.*`选择确切文件并赋值，避免选错历史备份。

```bash
sudo cp -a "$caddy_backup" deploy/Caddyfile
sudo docker compose run --rm --no-deps --pull never nas-https caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile &&
sudo docker compose up -d --no-deps --no-build --pull never --force-recreate --wait --wait-timeout 60 nas-https
```

证书保存在命名卷`nas_nas_https_data`，不要执行`docker compose down -v`。修改端口、挂载或资源约束时编辑`deploy/compose.https.yaml`并先执行`sudo docker compose config --quiet`；该文件内还显式设置NAS公网来源与Secure Cookie。当前域名、橙云及Cloudflare Full (strict)已工作，普通反代规则调整无需修改DNS或OCI规则。若更换域名，必须同步检查应用来源、DNS和证书验证。

> `NET_` 网络端点与来源见[本地记录](../../../../local/markdown-network-endpoints.md)。
