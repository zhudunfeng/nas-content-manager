# OCI 原机构建与 NAS 最新版本上线

2026-12-19 01:32（Asia/Shanghai）完成主应用切换；01:34 后完成公网验收。来源为当前 `auto` 分支 `c9637eebc346abcca529984cb1942825a14bda47`，用户明确要求在 OCI 实例原机构建，实际未在本机构建镜像。

## 实际交付

- 在既有 OCI 实例原生 ARM64 Docker 构建并仅更新 `/opt/nas-content-manager` 的 `nas` 服务。
- 运行镜像 `nas-content-manager:oracle-20261219-c9637ee`，实际 image ID `sha256:7634db73f63c1d4a085df59bd0bc37c81f3c277df2da9f8bea3f3cf53f478c97`。
- 实际运行二进制 SHA256 `24fc094e8a3e9317fa1580f44b27bb42f90dc5ea7776a3449323d9c7e96f8e78`，与构建镜像和隔离验证使用的二进制一致。
- 最新上传图片像素上限功能已上线：能力设置 → 本地上传，默认 8000 万像素，最高 4 亿，保留旧设置/旧客户端兼容和严格图片正文校验；未修改用户当前设置。
- 冻结 445 个精确 Git blob 构建文件，清单摘要 `d8019ee27820effc11291cbbe368bd002ab7b56bf6b6309a91eba6724b6e4ee2`。仅发布 13 个存在语义变化的源码/文档/脚本文件，其中产品为 5 个 app 文件和 2 个 web 文件。
- worker 已含相同 Huangguo 修复，保留原 image ID 和实际二进制摘要 `f372e8fd7a72365c649d4b2b5126da7f360109d8977e2dea6952e0e398b373f8`。Caddy、helper、六个产品及 n8n 相关容器均未重建；其余 13 个容器身份、镜像、环境、挂载、端口、网络保持。

## 真实验证与来源

- `oci-target.json`：OCI API 确认 ADUN003 / ap-osaka-1，RUNNING，VNIC 与私有 SSH 目标匹配。本任务未改变云资源、配额或网络。
- `source-manifest.json`、`staging.json`、`build-evidence.json`：每个归档成员与 `git show` 原始字节一致，远端再次校验，OCI 原机完成前端类型/Vite 构建、Go vet/test 和运行镜像构建，阶段退出码均 0。
- `candidate-result.json`：在 OCI 无网络、无生产卷的可信现代 Python/SQLite 容器内，真实新镜像二进制通过 78 项上传设置及 56 项生命周期断言，共 134 项，测试载荷清理成功。覆盖最高值、旧设置/请求兼容、权限/幂等/重启和实际图片/漫画动态拒绝与放行。
- `preflight.json`：停机前以相同 SQL 对真实 WAL 数据库进行只读查询，确认 schema、完整性、外键、不可变业务事实和备份规模。
- `rollout-result.json`：01:32:44 开始、01:32:53 就绪，完成一致性备份后仅切换 nas，其他服务继续运行；未触发回退。有效 Compose 只改变 `nas.image`。
- `verification.json`：三个 NAS 域名均正常 CA/SNI 校验、真实 Cloudflare 健康 200、新首页及资源字节匹配，142 项源站/公网 Origin 检查通过，匿名上传设置 GET/PUT 401。原 MoviePilot 首页、n8n readiness 200，四种 n8n 初始化路径仍有 Basic 认证保护。
- `feature-asset.json`：真正懒加载的 `CapabilitySettings-CrYEgIu_.js` 含 `maxImagePixels`，三个公网入口均返回与候选相同的 SHA256，不只校验入口 JS。
- 数据库 schema12，integrity 为 ok、外键违反 0；保留 1 用户、5 库、181 媒体、3 来源、133 采集任务、12 上传、6 上传文件、8 分片。账号、库、媒体、采集任务和上传不可变字段摘要保持；worker 66 项设置、修订、133 操作文件及上传设置文件保持。
- `review.md`：独立检查脚本、SQL、恢复顺序、候选/运行镜像绑定与最终证据。`privacy-check.json`：私有连接和 bootstrap 明文扫描。

## 可复用决策、踩坑与约束

1. Windows 的 `git archive` 也会受 `core.autocrlf` 影响。首次盘点遇到换行误差，尚未构建或改服务；改为 `git -c core.autocrlf=false archive`，逐成员对 Git blob，并用新 `-v2` 目录保留正确基线。422 个线上旧文件仅有换行差异，不为此改写无关源码或重建 worker/helper。`source-diff.json`、`build-evidence.json`、`research/release-scope.md` 保留诊断和判据。
2. 构建完成不等于候选验证成功：实际镜像 ID、提交/内容标签、提取二进制和运行二进制分别绑定。脚本要求真实 `complete && passed`，不把 PID 或标签当作成功。
3. 宿主 Python3.8/SQLite3.31 不能直接跑全部现有验证器；复用可信 worker 的 Python3.11.2 / SQLite3.40.1，网络禁用、无生产挂载，原始验收脚本和限制文本保持不变。
4. WAL 静止备份只在 NAS 正常退出后复制主库及侧车；仅隔离副本可写并通过 SQLite backup 导出，生产库挂载保持只读检查。发布前先执行真实 SQL，避免停机后才发现查询不兼容。
5. 对原始源码副本写后再校验原哈希，停机后和逐笔替换前重新比较，恢复时拒绝覆盖后续编辑。此次原哈希从切换前开始记录，不声称覆盖此前整个构建窗口。
6. 首次发布后验收因 SSH stdin 的非 UTF-8 解析错误未执行；仅将本轮脚本传输改为 ASCII base64 封装后重试，完整验收通过。没有为此再次部署或重跑候选套件。

长期规则已更新 `.trellis/spec/backend/runtime-contract.md` 的自有 OCI 镜像更新场景。临时脚本保留在忽略的 `.runtime/deploy/oci-native-20261219/`。

## 备份、恢复与边界

服务器材料仅在 `/opt/nas-content-manager/.runtime/deploy/native-20261219-c9637ee-v2/`，私密目录/备份由本轮 umask077 保护：`state.before.private.tar.gz`（9,000,686 字节）、`library.before.db`、`database-stopped-copy/`、`source.before.private.tar.gz`、`source-originals/`、`source-plan.private.json`、原/候选 `compose.host.yaml`、完整基线与切换事实。数据库备份 SHA256 为 `279a9bb492d8c0c545f21ee71b8c6557d3f2db86ba610fe1468ce3409a62e8f8`。这些私密材料未导出本机或纳入仓库。

同 schema 回退只恢复旧镜像引用和本轮原源码，保留发布后的数据库写入；历史状态恢复需单独决定，不能自动覆盖。精确操作约束见 `maintenance.md`。备份不包含完整媒体和其他产品卷，不作为整机灾备。未实际演练故障回退。

未使用真实生产凭据登录、未改变生产像素预算、未做真实用户大文件上传/外站下载/浏览器交互/多 GiB 性能或断电测试。没有新增业务功能代码、生成单元测试类、Git 提交或任务归档。请求的构建与上线已完成。
