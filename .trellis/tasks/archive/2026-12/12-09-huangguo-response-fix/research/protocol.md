# Research: Huangguo 搜索格式错误与分集展开边界

- Query: 当前 Huangguo 搜索的“返回格式不正确”是否由 Go 严格 JSON 解码引起；哪些固定上游 ValueError 会变成通用错误；最小修复与回归应覆盖什么？
- Scope: internal；仅读取当前桥接、Go 执行端、固定上游源码和既有诊断；本研究未连接 Instabox、未访问站点、未运行生产搜索或下载。
- Date: 2026-12-09

## Findings

### 已有证据与当前根因判断边界

主任务从当前 Instabox 最近90分钟日志观察到26次 `视频搜索未完成`，`site=huangguo`、`page=1`、`reason=视频资源无效或当前格式不受支持`；应用对应记录 `UAV视频搜索被执行端拒绝`。这是 Python `safe_bridge_error` 对非安全中文 ValueError 的固定回退，并非 Go 严格解码直接给出的 `视频插件响应格式无效`。本报告只引用主任务的脱敏观察，不把研究者当作日志采集方。

仓库已经保留一次同类真实故障：`.trellis/tasks/archive/2026-11/11-27-windows-uav-fake-ip-repair/huangguo-diagnostic.json`。该次全部观察到的12个站点响应为 HTTP200，异常落在固定上游整页展开限制位置，标明“整页分集展开超过现有100集上限”；同任务 `research/quality-review.md:17` 与 `info.md:25` 明确该关键词仍失败，另一个具体关键词返回40条。它能证明当前实现确有这一缺陷触发路径，但不能替代本次 Instabox 同请求的根因证据。主任务正在进行受控真实诊断。

### Files found

| 文件 | 用途 |
| --- | --- |
| `internal/collectionworker/uav.go:212` | 私有桥接进程调用、固定错误 JSON 与严格成功 DTO 解码。 |
| `internal/collectionworker/uav.go:250` | 搜索共享并发槽、30秒预算、日志与响应验证。 |
| `internal/collectionworker/uav_bridge.py:367` | 五站搜索适配，Huangguo 将作品页全部展开为实际单集。 |
| `internal/collectionworker/uav_bridge.py:600` | 错误安全筛选，英文 ValueError 目前变成通用格式不支持。 |
| `.trellis/tasks/archive/2026-12/12-01-uav-full-integration/research/upstream-source/src/uav_downloader/sites/huangguo.py` | 固定上游3.8.4实际搜索与元数据解析逻辑。 |
| `internal/collectioncontract/uav.go:145` | 公开搜索返回上限与字段约束。 |
| `scripts/verify_uav_bridge.py:182` | 现有 Huangguo 页面夹具。 |
| `scripts/verify_uav_bridge.py:348` | 目前只断言超限抛出 ValueError，不断言公开错误类别。 |
| `.trellis/tasks/archive/2026-11/11-27-windows-uav-fake-ip-repair/huangguo-diagnostic.json` | 历史真实整页展开超过100集的脱敏定位。 |

### 返回协议没有发现确定的成功路径类型失配

`uav.go:233` 先解析 `{error:string}`，非空错误直接安全返回；随后成功 DTO 才 `DisallowUnknownFields`，若解析失败返回不同固定文案。桥接 `search` 最终总是构造明确的 `site/query/page/hasNext/items` 对象；每条只含字符串 `videoId/title/duration`，数量先被限制；未发现 Huangguo 独有的额外 JSON 字段在这一分支漏入 Go。

桥接 `main` 将上游 stdout/stderr 重定向到空设备，再只输出最终一个有界 JSON。真实上游的打印不应构成当前日志所示通用 ValueError 的根因。不要以去掉 `DisallowUnknownFields`、忽略解码异常或宽松接受未知结果作为修复。

### 真实存在的高概率分集上限触发路径

当前桥接 `uav_bridge.py:402`、`:403` 同时将上游 `_MAX_EPISODES_PER_SERIES` 和 `_MAX_EPISODES_PER_PAGE` 降为100，然后调用 `HuangguoBrowser.fetch_page`，传入22秒截止时间。

固定上游原生限制是：每页100作品、每作品1000集、整页5000集，展开时间120秒（上游 `huangguo.py:42` 至 `:45`）。`fetch_page` 并非只返回作品卡片；`_fetch_page:686` 对每个作品调用 `fetch_episodes`，把所有实际集数去重并扁平展开。因此少量作品也容易累计超过100条，即使每部作品单独没有超过100集。

两个不同的确定分支：

- 单作品第101个有效分集触发 `huangguo.py:667`：`Huangguo episode list exceeds the safety limit`。
- 多作品累计第101个有效分集触发 `huangguo.py:696`：`Huangguo expanded page exceeds the episode safety limit`。

这些消息都是英文 ValueError，所以 `safe_bridge_error:628` 只返回 `视频资源无效或当前格式不受支持`。站点 HTTP200、有效 HTML、正常 JSON 也会展示为格式问题，用户无法得知应该缩小关键词。

### 其他英文 ValueError 分支必须与超限区别

当前日志仍不足以排除下列实际分支，需按本次异常位置确认：

- `huangguo.py:503`：缺少 `main .hg-list-page`，布局不识别。
- `huangguo.py:373`：`videoInitialData` 缺失、坏JSON或作品/集号不匹配。
- `huangguo.py:674`：作品没有实际公开的可播放分集链接。
- `huangguo.py:339`：页面非HTTP200；`:345`：单页元数据超4MiB。
- `huangguo.py:514`：作品数超100；`:244`、`:252`：目的地址核验失败。

搜索并不调用播放接口，所以 `_playback_data` 的格式检查和 CDN 字段检查不应被优先当作当前搜索错误的根因。预览若另有失败，应单独采样。

### 建议的最小修复与完整性约束

若本次真实定位确认上限分支，最小兼容修复是在 Huangguo 搜索边界把固定已审核的上游限制异常映射为明确中文，例如“黄果搜索展开超过100集，请缩小关键词后重试”，仍按失败返回，不伪造成功、不遗漏分集。可用严格的消息白名单或调用点限定的异常类别处理，禁止将任意远端正文/URL动态拼进日志与公开错误。

如果产品目标要求原有宽泛关键词也成功，单纯改提示不足以达到该目标；需要显式定义分集分页/作品选择语义。现行契约只允许最多100条，并且 `page` 与 `hasNext` 指向真实上游搜索分页，不能把第一页截前100条或把上游作品页误当本地分集页。可靠方案需要有界完整快照与明确本地游标，或先选作品再分页分集；这会涉及公共 DTO、UI、worker 与契约，不是“放大上限”即可安全完成。主任务应按真实失败与用户目标决定范围。

### 回归缺口与建议

现有 `MODE="oversized"` 在一个作品生成101个有效集链接，只验证捕获任意 ValueError；它没有复现历史“每作品合规、整页累计超100”的路径，也没有要求错误是正确中文而非通用格式错误。

最小有效新增覆盖：

1. 单作品100集成功、101集明确限制错误；保留原始单集身份与实际链接校验。
2. 两个作品各60集，累计120集触发整页限制，公开错误明确且不含查询/标题/URL/凭据。
3. 单作品/整页元数据无效仍显示其对应错误，不能误报容量上限。
4. 当前有效两集、明确空页、未知布局、单集详情、匿名播放及 CDN 跨域隔离既有行为继续通过。
5. 如修改分页，则必须新增跨页无丢集/无重复、真实更多页、上游页与本地页区别、快照变化/超时取消等验证；不得只验证第一页返回100条。

### 主任务提出的无游标逻辑分集分页方案评估

主任务进一步要求评估：Huangguo 的公开 `page` 改为应用逻辑分集页，每页100条；每次从站点搜索第一页按实际作品和集链接顺序懒展开，跳过 `(page-1)*100`，观察当前页100条及额外1条判断更多；不持久化游标，后续请求有界重建。

此方案可以实际解决宽泛关键词只因累计超100就完全不可用的问题，且无需改变公开 DTO、持久状态、预览或下载身份，是比新增作品选择流程更小的完整路径。前提是明确更新 Huangguo 的分页契约：其 `page` 不再等于上游作品列表页；其他站点保持原语义。按请求重建与普通动态站点分页一样不提供跨请求固定快照，结果变化可能导致偏移漂移，不应宣称静态快照一致性。

推荐代码边界：

- 独立 Huangguo 搜索辅助方法，使用固定上游 `module._page_soup` 与 `module._parse_videos` 读取真实列表，不调用一次性全页扁平展开的 `browser.fetch_page`。
- 外层 `module._operation(deadline=deadline)` 覆盖所有列表网络和上游重试；仅给 `fetch_episodes` 传 deadline 不足以约束列表读取。对每作品 `browser.fetch_episodes(...,deadline=deadline,revision=...)`，沿用严格实际分集解析。
- 恢复单作品1000集上限，保留独立的总工作上限：站点列表页数、唯一作品数、已观察分集数均计入，即便属于被跳过的前页。不能以“只返回100条”替代扫描工作限制。深页超过预算明确失败并提示缩小关键词。
- `seen_series` 以规范作品根页去重；`seen_episodes` 用规范单集ID去重。顺序按实际列表顺序、上游验证的集号顺序，不能用标题合并或推测缺号。
- 当前页额外观察到的第101个真实单集可证明 `hasNext=true`；若依据真实下一站点页锚点判断更多，必须保留严格同源、同查询和连续页路径检查，不能仅由计数推断。跨列表边界填充未满100条时应继续读取真实下一页。
- 不持久化媒体URL或播放数据，不调用播放接口，不建立新下载意图；辅助函数只返回原公开元信息类型。
- 原 `scripts/verify_uav_bridge.py` 的 Huangguo `page=2` 夹具断言上游 `/2/` 需要改为逻辑分页专属验证；其余四站断言保持不变。至少覆盖单作品150集、跨两个作品60+60集、跨真实上游列表页、重复作品/集、空列表、无下一页、越过预算和非法下一页链接。

建议优先此有界重建方案；单纯增加全页上限仍会与 Go100条协议冲突，单纯截断仍会丢失可选分集。

## External References

本轮未进行外网查询，结论基于项目已归档的固定一手源码。固定来源为 UAV-Downloader3.8.4，提交 `d40f09457fbd38dd7dc94580637242afafaf3939`，归档 SHA256 `88934f8920f836b064212a6d997a0eedb9a8149e38d112569d8c766dae208b41`，见 `.trellis/spec/backend/uav-contract.md:7`。不推断任意最新上游或今日真实站点布局。

## Related Specs

- `.trellis/spec/backend/uav-contract.md:9`、`:51`、`:55`、`:164`：分集展开超时/超100明确失败；不静默截断；分页来源为真实锚点。
- `.trellis/spec/backend/uav-contract.md:87`：安全中文诊断，不记录查询、标题、上游正文和凭据。
- `.trellis/spec/backend/uav-access-contract.md:40`：精确来源会话与受控公共网络代理保持不变。
- `.trellis/spec/backend/collection-contract.md`：沿用原预览/持久操作/取消/发布契约。

## Caveats / Not Found

- 本次 Instabox 精确异常类型/栈由主任务继续采集，历史上限故障不能自动等同于本次已确证根因。
- CodeGraph 已先使用原生 Node CLI 查询 `Huangguo`，成功定位类及搜索方法，但索引路径还指向归档前目录；已用 `rg` 和实际当前文件读取确认行号，未修改索引。
- 未运行测试、未修改业务源码、未读取真实连接值或账号凭据、未连接生产。
