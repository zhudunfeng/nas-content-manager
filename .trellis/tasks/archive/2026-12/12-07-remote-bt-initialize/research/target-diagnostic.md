# 目标诊断、修复和验收器边界

## 首次失败与真实原因

原双引擎任务 `7309cf4ae06aa063c1320be98bc1c204` 在revision27失败；qB步骤已completed，Jackett步骤healthcheck超时。首次结果保留于 `../bt-first-attempt.json`。

只读诊断实际观察到 qB短ID `fa160370eba6`、Jackett短ID `14665e893b12`。Jackett没有异常重启，启动日志版本为v0.24.3065；宿主回环、主应用DNS和IP、复用助手网络命名空间的临时诊断容器均得到认证HTTP200、XML根indexers且0站点。临时容器 `nas-bt-diag-helper-7309cf4a` 已 `--rm` 自动清理，最终验收另查 `docker ps -a` 确认无残留。没有放宽seccomp/特权或改固定镜像。

助手容器读取的ServerConfig与宿主同一文件（Docker归档在远端内存比较），716字节、APIKey长度32、hex格式检查false，父目录无符号链接。密钥值没有打印、下载或写入本地证据。失败发生在readJackettKey，而非Torznab认证或网络。

固定上游源码经只读HTTPS实际获取：

- https://raw.githubusercontent.com/Jackett/Jackett/v0.24.3065/src/Jackett.Common/Services/ConfigurationService.cs 第288行以GenerateRandom(32)生成APIKey。
- https://raw.githubusercontent.com/Jackett/Jackett/v0.24.3065/src/Jackett.Common/Utils/StringUtil.cs 第188行方法、第190行字符集为小写ASCII字母和数字。

因此修复校验，不改上游配置；保留旧大小写hex兼容。代码证据、行为测试和独立复核分别见 `key-validation.md`、`quality-review.md`。

## 目标更新与恢复

只重建并更新 `nas-nas-engine-helper-1`，新镜像身份为 `sha256:7070b095153b32e6242c6fa3b62dafd511d2ec75e01e95ebfdc20b0cf89e5bd8`，新容器 `251d76d3bf69498872a5f86882a4517644641225c106044afc8a8e669219f65e`。旧助手镜像保留 `nas-engine-helper:instabox-20261207-before-key-fix`。构建日志见 `../bt-helper-build.log`。

用持久retry请求和最新revision27重试原task。最终completed/revision35；qB attempt1、Jackett attempt2。两个引擎均保留首次失败诊断时原容器，安装身份与qB主应用绑定一致。主应用/采集执行端/nginx均和安装前baseline同容器。

## 验收器修正与保留边界

第一轮验收器只接受qB登录HTTP200而断言失败；现有生产probeQB本来兼容200/204。按生产合同修正后记录真实HTTP204、有效QBT会话、v5.2.4后续认证读取；这是验证器问题，未修改qB认证。第二轮因SSH用户不能遍历root私有state目录，读取凭据文件mode遇PermissionError；改为只检查Docker归档的root/0600元信息，未提取或降低凭据权限。原始运维输出留在当前会话，不把两次失败计通过。

最终真实目标54项通过，见 `../bt-verification.json`；新增断言确认序列化证据不含已知引擎密码/API Key。没有管理员会话造假、账号创建/重置、关键词查询或载荷添加。Jackett0站点的configuration_required由认证发现和应用未配置来源共同确定，未声称通过管理员会话调用了主应用来源同步API。真实Peer可达性、搜索站点和大影片性能仍待用户提供合法内容/来源后单独验证。
