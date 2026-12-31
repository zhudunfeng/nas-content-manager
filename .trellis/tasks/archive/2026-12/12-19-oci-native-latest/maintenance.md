# 本轮 NAS 发布维护与回退

通过 `ssh instabox` 进入既有部署，真实连接配置只在忽略文件 `.trellis/local/instabox-connection.md`。部署根为 `/opt/nas-content-manager`，服务 `nas`，发布镜像 `nas-content-manager:oracle-20261219-c9637ee`。其余 13 个容器及 Caddy 完整配置保持原样。

新增设置入口为“能力设置 → 本地上传”。原账号和各域名继续使用；如果旧页面仍加载缓存，可刷新页面获取新静态入口。新功能未改变生产已保存开关或预算。

## 正常检查

```sh
cd /opt/nas-content-manager
# 只读检查主应用和依赖容器状态。
sudo docker compose ps
# 正常TLS检查，域名不需要NET_PORT_0002端口后缀。
curl --fail --show-error --silent --max-time 30 --user-agent 'Mozilla/5.0' NET_URL_0484
```

不要对常规更新执行全栈 down、删除卷或全局 prune；证书、账号、产品凭据和媒体不属于可重建缓存。

## 精确回退原则

本轮服务器私有材料根：`.runtime/deploy/native-20261219-c9637ee-v2/`。旧镜像 `nas-content-manager:oracle-20261213-a546716` 和其 image ID 在基线中保留。

1. 先核对没有后续发布/人工配置更改，并保存当前新状态。当前有效配置、机器镜像覆盖与源码应仍对应本轮候选；如果不同，停止自动覆盖并人工合并。
2. 停止且只停止 `nas`。确认进程确已停止再恢复源码，worker、代理和产品继续运行。
3. 以 `source-plan.private.json` 为清单：只有当前文件仍等于本轮 after 哈希时，才从 `source-originals/` 恢复经过 before 哈希核对的原文件；本轮新建文件仅可在仍为 after 哈希时移除。不要批量解压覆盖其他文件。
4. 只有 `deploy/compose.host.yaml` 仍等于 `compose.host.yaml.candidate` 时才恢复 `compose.host.yaml.before`。不改 `.env`、Caddy、HTTPS 覆盖或持久卷。
5. 同 schema12 回退默认保留当前数据库及上传/worker 状态，不自动解压历史 state 包或回写旧数据库；保留发布后的新写入。
6. 执行 `sudo docker compose config --quiet`，对照原有效配置确认只恢复镜像引用，再执行下方仅主应用启动命令。验证原 image ID、正常健康、worker 认证就绪与既有域名/数据。每一步失败独立记录，不能把尝试恢复写成恢复成功。

```sh
# 确认已完成上面的精确配置/源码核对后，才启动旧镜像对应主应用。
sudo docker compose up -d --no-deps --no-build --pull never --wait --wait-timeout 120 nas
```

`state.before.private.tar.gz`、`library.before.db` 含账号哈希和私密状态，不下载或提交到仓库。它们不包含完整媒体与其他产品卷；历史状态恢复超出本轮同 schema 镜像回退范围。实际恢复未经演练，发布过程也未触发自动回退。

构建、候选与公网验收的精确证据见 `summary.md` 链接的 JSON。后续发布仍须重新盘点实时状态，不能将本轮 181 媒体/133 任务数量当作永久不变的断言。

> `NET_` 网络端点与来源见[本地记录](../../../../local/markdown-network-endpoints.md)。
