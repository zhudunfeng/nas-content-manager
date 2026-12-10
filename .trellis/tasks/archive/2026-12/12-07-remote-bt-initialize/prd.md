# Instabox BT 能力初始化

## 目标与已知状态

用户要求初始化当前已部署远端的 BT 能力。使用现有私有引擎助手安装固定摘要版本 qBittorrent 和 Jackett，持久目录仍集中在 `/data/home/software/nas/engines`。当前助手ready、两个组件missing，主应用已经由用户创建管理员。

## 要求

- [x] 使用持久幂等请求，通过现有助手固定模板初始化 Jackett 和 qBittorrent；qB首次启动已取得用户主动告知确认。
- [x] 保持固定摘要、权限、只读媒体边界、私有凭据和受限网络，不接管外部资源。
- [x] 跟进镜像拉取、任务步骤、组件版本认证、主应用自动接入和目录映射，保存脱敏证据。
- [x] 保留并核对管理员、应用/采集执行端/nginx；仅因下述兼容性修复更新助手，保留其状态和安装身份，不初始化或重置用户账号。
- [x] 说明搜索仍需使用者自己的 Jackett 来源配置，提供安全管理入口。

## 验收

- [x] 助手初始化任务completed，两引擎运行且固定身份/镜像/挂载/端口符合模板。
- [x] qB实际版本/永久凭据认证通过，应用生产适配器接入得到实际验证。
- [x] Jackett认证发现通过；没有配置索引器时如实保留configuration_required。
- [x] 媒体根和下载完成区授权保持完整，主应用healthz正常；仅更新助手，其余原容器未被替换。

## 实际部署发现与必要修复

用户已明确接受首次使用告知并允许启动 qBittorrent。原任务 `7309cf4ae06aa063c1320be98bc1c204` 的 qB 已完成、生产适配器日志确认 v5.2.4 接入；Jackett 首次健康检查失败。远端认证发现接口从宿主、主应用及助手网络均实际返回 HTTP200 和空 indexers。助手读取相同配置，32位密钥未满足错误的 hex-only 假设。

- [x] 修复 `readJackettKey`：接受固定32位 ASCII 字母数字（保留既有大小写hex兼容），拒绝空白、分隔符、Unicode及错误长度，不重置现有密钥。
- [x] 执行临时行为回归并删除新增单测源码，保存脱敏日志；检查固定上游源码与本项目合同。
- [x] 仅重建并更新助手，保留其状态库/安装身份/任务和两个引擎；主应用、执行端和nginx不替换。按最新revision重试原任务，仅Jackett步骤递增attempt。

上游固定版本来源：`Jackett/Jackett` tag `v0.24.3065` 的 `src/Jackett.Common/Services/ConfigurationService.cs:288` 调用 `GenerateRandom(32)`；`src/Jackett.Common/Utils/StringUtil.cs:190` 使用 `abcdefghijklmnopqrstuvwxyz0123456789`。脱敏诊断只记录长度/类别与HTTP结果，不记录密钥。

## 范围与边界

不添加真实下载任务、不选择或配置未提供的站点/账号，不发布引擎WebUI到公网，不改变固定镜像/安全策略。不以容器running代替业务认证和搜索可用。qB告知确认来自 `internal/enginecontract/models.go` 与 `enginehelper.Service.handleInitialize`；尚未主动接受时可独立部署Jackett并做无启动副作用的检查。

## 来源

`docs/engines.md`、`.trellis/spec/backend/engine-bootstrap-contract.md`、`internal/enginehelper/templates.go`、原部署任务 `../12-07-remote-docker-deploy/summary.md`。
