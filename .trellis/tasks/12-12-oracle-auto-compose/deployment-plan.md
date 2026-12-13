# 部署和恢复操作记录

## 已确认环境

- `ssh instabox` 指代当前用户授权的新目标，实际解析配置见本地忽略文件 `.trellis/local/instabox-connection.md`。本任务不连接历史同名 Instabox 目标。
- Ubuntu 20.04.6、ARM64、单核、约 6 GiB RAM，首次检查根盘剩余约 46 GiB，无运行中的业务容器。
- Docker Engine 28.1.1、Compose v2.35.1、Buildx v0.23.0 已安装，无需升级系统或 Docker。
- 系统 Python 3.8.10 低于当前 `scripts/project_env.py` 使用的部分标准库 API；本地调用始终用项目包装器，远端构建缓存与临时目录显式使用部署根 `.runtime/`。不修改用户级环境变量。

## 冻结输入

- 分支 `auto`，提交 `da80933e9e6ef37a2b55761c9bf813646aea72e6`。
- `git archive` 仅选取构建与维护所需的受跟踪目录、Dockerfile、Compose、依赖锁、README；不上传 `.git`、`.trellis`、私有连接、密钥、缓存或本机数据。
- 431 个普通文件；源归档 SHA-256：`04a551aee4875dce7d761ed4bed44c9c53b2cff0626104ec875b0312f5e0b17f`。远端解压前验证归档摘要，解压后验证全部文件摘要。

## 部署结构

- 根目录 `/opt/nas-content-manager`；本次材料在 `.runtime/deploy/oracle-20261212/`。
- `.env` 组合 `compose.yaml:compose.engines.yaml:compose.collection.yaml:deploy/compose.host.yaml`，项目名 `nas`。
- 标签 `oracle-20261212-da80933`，三个自有镜像均按原 Dockerfile 在 ARM64 原生构建。
- 新主机专用 `compose.host.yaml` 覆盖持久目录、四类媒体根、真实采集完成子树和 HTTP Cookie；不沿用历史主机的公网来源或路径。
- 三个 Compose 服务启动后，通过固定助手 Unix socket 逐项部署六个动态产品，保留身份与私密卷协议；不创建主应用管理员。

## 恢复边界

首次部署没有旧业务镜像/数据库可回退。如新服务异常，先等待/处理助手任务，成功执行 `sudo docker compose exec -T nas-engine-helper /nas-engine-helper stop-all`，再 `sudo docker compose stop`；保留所有 bind 数据、私密配置卷、镜像及源码证据。修复后从同一 `.env`/项目根恢复；动态组件按应用原启动动作恢复，不能用新初始化代替原实例启动。

禁止执行 `down -v`、清空 data/engines/collection、全局 prune 或修改固定镜像模板绕过架构检查。后续源码升级须先保存一致性业务快照、helper 身份与所有组件配置卷；网页数据库备份不涵盖整个部署。

## 证据约定

`build.log` 为原生生产构建；`source-manifest.json` 为冻结输入；`compose-effective.json` 为权限/目录核对；`task-*.json` 为真实助手任务；`verification.json` 为健康、前端、数据库、worker 和容器检查。只把脱敏结果取回任务目录。服务部署成功与首次账号/站点配置、真实下载验收分别记录。
