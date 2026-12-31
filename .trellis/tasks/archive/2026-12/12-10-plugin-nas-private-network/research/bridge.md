# UAV Python 桥接审查与私网回归

## 实际交付

2026-12-10 审查并修改 `internal/collectionworker/uav_bridge.py`、`scripts/verify_uav_bridge.py`。使用 `trellis-check` 完成桥接范围检查；未部署、提交、创建账号或执行生产媒体下载。

- 私有请求仅接受精确布尔 `allowPrivate`，缺省false。授权时允许合法自定义媒体端口，固定源站入口仍维持HTTPS、精确主机和默认端口。
- Huangguo固定依赖存在独立的默认公网DNS预检查；授权时只在该子进程替换其三个语法/目标检查器，实际地址批准继续由认证Go代理承担。关闭授权时恢复原函数引用，防止离线复用模块留下权限。
- 发现并修复IPv6 CDN origin缺少方括号；私网清单现在保留合法 `NET_URL_0475` origin，并按精确主机与端口隔离CDN访问头。
- 发现空userinfo媒体地址原先通过truthy判断；改为拒绝任意非None username/password，保持黄果原有无凭据约束。
- 新桥接导致Windows压缩启动程序超过24000字符。精简冗长说明，保留所有方法/配置中文注释与关键逻辑注释。最终源SHA256为 `17505b93bce60dad2e3f69ba3792409b7db69e6001cd5bf3d900a1ad25e7af89`。

## 验证证据

所有命令通过 `python -B scripts/project_env.py -- ...` 执行，缓存和临时目录位于仓库 `.runtime/`。

最终真实锁定运行时命令exit0：

```text
python -B scripts/project_env.py -- .runtime/tools/uav-private/runtimes/uav/python.exe -B -c "import runpy,sys; sys.path.insert(0,'scripts'); sys.argv=['scripts/verify_uav_bridge.py','--ytdlp','.runtime/tools/uav-windows/yt-dlp.exe','--ffmpeg','.runtime/verify/windows-uav-local-repair/stage/tools/ffmpeg.exe']; runpy.run_path(sys.argv[0],run_name='__main__')"
```

报告：`.runtime/verify/uav-real-bridge-18fa8588fc7249a48f3da1a3b0862475/result.json`。

- 真实Windows隔离子进程probe执行成功；Python level9 bootstrap为22222字符。
- 主代理独立运行实际Go `TestPluginBootstrapBudget`：`uavBridgeProgram`为22474字符，exit0；原始实现曾实测24234而失败。Go证据由主代理记录到同任务 `verification.json`，本报告不冒充独立执行。
- 新增私网矩阵：默认端口拒绝4、授权语法接受4、坏语法拒绝10、固定入口/两HTTP栈端口拒绝4、真实Huangguo解析私网IPv4/IPv6跨域清单2、原函数与私网DNS拒绝恢复5。授权检查期间DNS和socket直连均被断言禁止；底层传输逐次断言必须使用认证代理。
- 私有授权字段8种类型验证：只接受false/true；0/1/字符串/null/数组/对象拒绝。
- 原有5站搜索/详情/空页、25个坏页/清单、Huangguo预览18个实际失败与10个阶段诊断、分页11/续页拒绝9/工作预算7/诊断27全部通过。
- 原有两HTTP栈会话、20个兼容适配器、80个坏兼容入口、真实PreparedRequest与curl CookieJar隔离全部通过。
- 官方Windows yt-dlp与真实FFmpeg：普通HLS/AES128下载并解码成功；缺片与不支持加密按预期失败；无网络FFmpeg后备；未请求原始远端清单。
- Python AST语法检查、`git diff --check -- internal/collectionworker/uav_bridge.py scripts/verify_uav_bridge.py` 均通过。仓库没有独立Python类型检查配置；Go/Vue全仓库质量门由主代理执行并记录。

## 边界与下一步

解析器使用真实固定上游包，但站点HTTP传输为受控样例；本机HLS下载器与FFmpeg是真实执行。没有将其描述为真实公网站点、NAS路由、Docker DNS或目标运行验收。真实Go代理的地址分类、认证、DNS全部答案与CONNECT/中继验证由代理负责同伴完成。没有生成临时单元测试文件；保留可复用集成验证器。

长期规则见 `.trellis/spec/backend/plugin-private-network-contract.md`、`uav-contract.md` 与 `uav-access-contract.md`；主代理负责同步全链路文档与最终总结。

> `NET_` 网络端点与来源见[本地记录](../../../../../local/markdown-network-endpoints.md)。
