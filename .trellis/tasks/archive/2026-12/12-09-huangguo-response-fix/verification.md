# Huangguo 修复验证记录

日期：2026-12-09。目标：既有 Instabox 部署，统一使用 `ssh instabox`。本文件随真实验收补全，不将计划视为通过证据。

## 原故障

- `worker-errors-before.jsonl`：原执行端搜索失败日志，站点为Huangguo、页码为1，原因被折叠为格式不支持。
- `before-diagnostic.json`：原二进制的独立临时实例通过原受控代理访问真实站点，HTTP502、14.03秒；栈定位 `_fetch_page` 整页分集展开超100。诊断位于既有容器内，但配置指向独立临时目录，未使用生产数据库、任务和凭据。
- `research/before-fix.json`：真实固定上游解析器、禁站点套接字的101集样例再次复现限制异常和通用文案。

## 本地行为验证

固定依赖命令：

```powershell
python -B scripts/project_env.py -- .runtime/tools/uav-private/runtimes/uav/python.exe -B .runtime/verify/run-huangguo-bridge.py
```

`bridge-verification.json` 保存最终实际计数。覆盖有界单集分页、实际下一列表、重复作品别名/单集、无效下一页、工作与时间预算、具体搜索诊断、真实预览失败分支；同时验证其他站点及精确来源会话隔离。属于真实固定解析器与替代HTTP传输的离线证据，不代表公网下载通过。

`quality-diagnostics.json` 与独立审查报告记录Go严格桥接解码、成功DTO语义校验、固定文案安全白名单、主应用实际过滤函数、Go实际压缩程序长度及固定Python启动探测。临时生成测试必须在执行后回收；清源后的 `go test ./...` 仅作包编译检查，不替代行为断言。

## 已遇到并保留的验证问题

- 使用系统Python直接运行桥接脚本时缺少 `curl_cffi`，失败发生在依赖导入；实际固定依赖验证使用上面项目私有解释器，不向系统环境补装包。
- 扩充诊断后原Windows24000字符门限触发。Python最佳压缩通过不能替代Go压缩结果；以Go实际 `uavBridgeProgram` 和隔离probe作为门禁，保留原门限。
- 2026-12-09 18:39（北京时间）SSH因平台冷却暂拒绝，18:44后已恢复；此前未切换生产。该平台事件不作为业务修复失败或通过的证据。
- 候选初验两次被发布脚本误判未就绪：先依赖镜像未安装的curl，继而误把主应用健康响应字段用于worker。实际worker已启动，最终按源码 `{"ok":true}` 和镜像自带Python检查通过；两次误判期间生产均未切换。原候选目录保留，最终使用独立 `candidate-r3`，没有把失败尝试覆盖为成功。

## 构建与目标验收

最终独立检查已通过，见 `research/check.md`。Go全包vet/test退出0；包内专项清源后不留下测试类。真实Go程序23730字节，原24000门限保留，固定Python子进程probe成功。应用实际诊断函数核对1127条文案通过，桥接固定66条及1002个HTTP状态实例通过，证据 `quality-diagnostics.json`。

`source-manifest.json` 冻结309个受控输入，Go1.27.4交叉编译Linux/amd64执行端。源码集合摘要 `1b1bc347e4feb54fe4ab08345bb58725fe7b7a792748ef1a6879c7c45cd05c69`，二进制SHA256 `3aea2e941777a5ee6cf009f070df18aeef6e258e4f6e73431d15a41068c5135b`。`build-verification.json` 证明四份依赖锁、完整原Dockerfile及基底镜像一致，构建网络关闭，仅替换执行端二进制；构建上下文不包含私有回退材料。

`preflight.json`：独立数据、无宿主端口的候选执行端通过正常认证API访问真实站点。第一页HTTP200、100集、1.98秒；第二页HTTP200、89集、4.30秒；两页各自无重复、跨页重叠0。深页HTTP502、0.33秒，明确返回 `HG-S026` 及细化关键词建议。候选容器已删除。

2026-12-09 19:06（北京时间）只切换生产执行端至 `nas-collection-worker:instabox-20261209-huangguo-r1`。`production.json`：原失败搜索HTTP200、100集、`hasNext:true`、2.31秒；公网 `/healthz` 返回正常，`setupRequired:false`。SQLite schema10、表计数、账号/会话/个人状态摘要、原操作状态及54份私有配置全部未变；主应用、助手、MoviePilot、Jackett、qBittorrent和nginx六个容器身份保持不变，执行端挂载和端口保持。

切换后原插件本地探测日志正常，执行端重启次数0。系统盘约1.8GiB、数据盘约13GiB可用，没有删除镜像或缓存。前一执行端镜像保留，原文件、SQLite一致性副本和执行端状态保存在远端 `.runtime/deploy/huangguo-response-fix/before/`。`release.py rollback` 为无活动任务时的文件/执行端回退入口，不恢复数据库；本次未执行回退。

公开网页未进行新的已登录交互验收；生产搜索通过实际worker认证接口完成。主应用诊断传递以现有真实过滤函数回归为证据，不把它描述为浏览器验收。前端未修改，未重复构建前端。

本轮不创建生产下载、不重试原任务、不更改数据库schema；不声明影片最终下载或入库已验收。
