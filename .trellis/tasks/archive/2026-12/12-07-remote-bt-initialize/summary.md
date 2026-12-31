# Instabox BT 初始化交付记录（2026-12-07）

本任务已实际交付并进入review，未自动提交或归档；下列结果来自目标运行及持久证据。

## 实际交付

- 用户已明确接受首次使用告知。通过既有私有助手初始化固定摘要qBittorrent 5.2.4-1与Jackett v0.24.3065-ls36。原任务 `7309cf4ae06aa063c1320be98bc1c204` 最终completed、revision35；qB attempt1、Jackett attempt2。
- qB永久凭据真实登录返回HTTP204和有效会话；认证版本为v5.2.4。主应用生产适配器成功接入日志与无密钥实例绑定均验证通过。qB WebUI未发布宿主端口，peer TCP/UDP固定NET_PORT_0003。
- Jackett API Key认证Torznab发现正常，当前站点数0。搜索仍为configuration_required，需用户通过SSH隧道设置管理密码、添加自己的站点并回主应用同步来源。
- 配置与载荷映射在 `/data/home/software/nas/engines`；主应用只读downloads、仅complete可入库。凭据继续由远端私有文件管理，未下载或输出到证据。管理员由用户先前自行创建，本轮未创建、重置或登录管理员。

## 必要修复与可复用决策

1. 实际固定Jackett生成32位小写字母数字API Key，旧readJackettKey错误只接受hex，认证HTTP正常仍会卡到健康检查超时。`internal/enginehelper/files.go:239` 改为固定32位ASCII字母数字，保留既有大小写hex兼容与文件/路径/预算检查，不trim或重置配置。真实上游tag源码与目标观察见 `research/target-diagnostic.md`，行为及工程证据见 `research/key-validation.md`。长期合同已回写 `.trellis/spec/backend/engine-bootstrap-contract.md`。
2. 只更新助手；复用其原状态库、安装身份、持久任务与原revision重试失败步骤，qB成功步骤保持attempt1。主应用、采集执行端、nginx和两引擎容器均保留原身份。原助手镜像保留 `nas-engine-helper:instabox-20261207-before-key-fix`，但旧镜像本身仍存在该校验问题。
3. 鉴权验证必须按生产协议接受HTTP200/204并验证真实Cookie与后续版本读取，不能把200当唯一成功码。验收器首轮对此过严，修正后真实204通过。SSH用户无法遍历root状态目录是预期权限边界，凭据mode由Docker归档元信息验证，未降低权限。
4. 诊断按安装身份和组件双标签收敛，临时诊断容器复用助手网络后自动清理，再用docker ps -a确认无停止残留。实际发现0站点不等于搜索可用，也不执行关键词请求来替代配置。独立复核见 `research/quality-review.md`。

## 验证证据

| 检查 | 结果与来源 |
| --- | --- |
| 目标验收 | 54项全部通过，固定镜像/归属/网络/挂载/端口/安全策略/权限、永久认证、生产接入、健康与数据库；`bt-verification.json` |
| 原任务恢复 | 首次失败保留 `bt-first-attempt.json`；最终任务含于 `bt-verification.json`，只重试Jackett |
| 既有服务保留 | 安装前 `bt-baseline.json` 与最终证据对照；两引擎与首次失败后诊断ID对照，来源边界单独注明 |
| 实际数据库/公网 | schema8、users1、admins1、downloads0、quick_check=ok；公网healthz正常、setupRequired=false |
| helper构建 | 目标Docker实际构建并更新，新镜像 `sha256:7070b095153b32e6242c6fa3b62dafd511d2ec75e01e95ebfdc20b0cf89e5bd8`；`bt-helper-build.log` |
| 临时行为测试 | Windows28通过/2链接能力skip，相同测试在WSL Linux30全过；`research/key-unit-evidence.txt`、`research/key-unit-linux-evidence.txt`，新增测试源码已删除 |
| 工程与复核 | helper vet/build/gofmt/diff、清源包编译、脚本AST和Trellis上下文通过；没有前端/API媒体行为改动，未重跑前端/五媒体全套 |
| 最终来源 | 349个部署文件逐项摘要一致、活动.env与示例一致，`source-check.json`；归档SHA256 `b99cc4e610fb682509ae9a2f002d5b1c1ac16014bcc08e7f182be9b7df0ce854` |

最终helper生产源码SHA256为 `2da349fbbdda708801ada2a66b05af023b89fd84453b42dc923fbced6f31fac4`，与行为测试、复核和部署源一致。远端源码包已同步最终文档；文档同步不重建主应用。远端 `.runtime/deploy/*-pre-bt.*` 保留前次来源清单及包。

`evidence/` 保存不含秘密的原始运维脚本，用于复核请求、任务跟进、诊断与54项断言；脚本按当前特定部署根/安装实例设计，不能用于接管其他环境。远端原件在 `.runtime/deploy/`。

## 未完成事项和下一步

用户需配置自己的Jackett站点并同步来源，步骤见 `docs/instabox-deployment.md`。未执行关键词搜索、真实BT载荷、Peer公网可达性或大影片性能验收；54项不包含这些验证。四种外部资源组件与rclone来源继续保持用户按需部署/配置。

代码与文档已留在工作区待用户审阅提交；未自动commit或归档。原远端部署任务保留其历史证据与review状态，不把本轮users1或已安装引擎反写成前次部署时的结果。

> `NET_` 网络端点与来源见[本地记录](../../../../local/markdown-network-endpoints.md)。
