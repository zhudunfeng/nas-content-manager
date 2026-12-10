# Huangguo 搜索与预览修复实现报告

日期：2026-12-09。范围：本地 Python 桥接、可复用离线解析回归及对应文档；本实现者未连接 Instabox、未执行生产下载、未修改主任务的 Go 文件。

## 实际交付

- `internal/collectionworker/uav_bridge.py`：黄果搜索从真实作品卡和实际分集重建每页100条的逻辑页，以额外一条实际单集证明 `hasNext`。保留单作品1000集上限；共享22秒截止，限制10列表/100不同作品/5000已解析分集，计入跳过前页；作品单集入口别名先归一作品根，单集独立去重。
- 续页仅跟随同关键词、同HTTPS来源、默认端口的真实连续锚点。搜索响应必须匹配成功列表路径及固定允许来源。受控代理、精确域名会话、播放匿名接口、单集身份、媒体与发布边界继续保留。
- Requests传输保留黄果更短的截止余量，并逐块检查响应读取；操作域结束恢复原截止，其他站点保持原传输语义。
- 搜索及预览采用固定阶段和原因诊断。预览保留 `_last_error` 异常类型，区分公开单集数据、播放接口、CDN和有限HLS校验；未知正文不返回，未知阶段仍有固定编号和处理建议。
- `scripts/verify_uav_bridge.py`：使用真正固定上游解析器，仅替代HTTP传输并禁止站点套接字。补齐分页、去重、续页、预算、短截止和预览实际失败分支；保留其余站点、会话和兼容适配器回归。压缩程序改level9，原24000字符门限保留；Go对应BestCompression及实际程序门禁由独立审查者负责。
- `docs/uav.md`、`.trellis/spec/backend/uav-contract.md`、`uav-access-contract.md`：同步逻辑页语义、动态结果约束、预算、诊断分层和压缩门禁。

## 验证证据

修复前：`research/before-fix.json` 使用固定上游解析器及禁网101集样例，确认原代码 ValueError落入通用中文错误。主任务另有真实生产整页超限证据 `before-diagnostic.json`，不能把本实现者当作生产采集方。

修复后运行：

```powershell
python -B scripts/project_env.py -- .runtime/tools/uav-private/runtimes/uav/python.exe -B .runtime/verify/run-huangguo-bridge.py
```

结果：`bridge-verification.json`，`passed:true`。黄果分页11项、无效续页9项、预算7项、搜索诊断27项；预览真实解析失败18项、阶段与异常类型诊断10项。五站搜索/解析/空页、SupJav provider/fallback、10次认证搜索/10次认证预览、20兼容站点及CookieJar隔离均通过，`realNetwork:0`。

固定诊断导出：`research/huangguo-diagnostics.json`，66个完整固定文案与3个受限HTTP模板；HTTP值只允许100..599，HG-R033仅401/403。该清单交独立Go审查者校验完整文本，不允许仅凭含编号就信任未知中文。

静态检查：两个Python文件AST解析通过；五个owned文件 `git diff --check` 通过（仅仓库换行提示）。最终Python level9压缩base64为23324字节；独立审查者确认Go BestCompression生成的base64为23668字节、实际程序为23730字符，低于原24000字符门限。没有保留新生成单元测试类；可复用集成脚本保留。

新增诊断首次触发原Windows程序压缩门限，未放大门限：改用最佳压缩并复用站点网络诊断后实际隔离Python probe及完整桥接验证通过。GAP负例最先被原有扩展allowlist拒绝，测试按实际HG-R023分类修正，未放宽媒体检查。

独立Go审查结果：`quality-diagnostics.json`，`passed:true`。66条固定桥接诊断、包含HTTP模板的1068条桥接文案、1127条主应用诊断和1002条HTTP状态用例通过；真实固定Python隔离probe及Go全包 `vet` / `test` 通过。生成的临时测试已删除。最终源码已经主任务冻结，后续仅补充实施记录。

## 限制与交接

- 当前是固定解析器离线证据，不是线上搜索、下载或Docker运行验收；生产验证及发布由主任务负责。
- 此轮未复测真实HLS下载器；变更涉及搜索和错误诊断，原完整清单、CDN转发、原生下载、离线解码及发布逻辑未放宽。
- 后续页重建当前站点结果，没有固定快照；站点更新可能改变跨页偏移。达到工作或时间预算时失败并建议细化关键词。
- Go实际压缩程序长度、真实隔离probe、严格诊断完整白名单及Go门禁已由独立审查者确认；证据见 `quality-diagnostics.json`，不能以本地离线结果替代生产验收。
- 主任务负责部署、回退材料、容器健康与真实动作检查，继续使用 `ssh instabox`，保留账号与持久数据。
