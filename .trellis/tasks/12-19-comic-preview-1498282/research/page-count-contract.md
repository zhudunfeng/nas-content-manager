# Research: JMComic 2.7.12 页数与目录完整性

- Query: 编号1498282的专辑统计185页、章节目录182页，应如何兼容且保留非空截断拒绝？
- Scope: mixed；固定依赖元数据实现、现有完整性合同与最小修复建议。不涉及图片加密或解密算法。
- Date: 2026-12-14（客户端日期；目标机实际UTC观测时间由父任务JSON另存）

## Findings

### 官方依赖证据

已通过官方PyPI的2.7.12版本JSON取得wheel，并在内存中验证完整SHA256与仓库锁一致：`127af57c476b22dead1c706ff897ce64b46de71295f7a43680f7c294f1a77bae`。仅AST读取元数据相关类/方法，未执行上游代码或写入其他目录。

- 官方版本元数据：`https://pypi.org/pypi/jmcomic/2.7.12/json`。
- 已实际下载且校验的官方wheel：`https://files.pythonhosted.org/packages/3a/c0/835dc8137eda3875c9388ad8d827cc7a47519420fe0135cad9598ddf59f9/jmcomic-2.7.12-py3-none-any.whl`。
- 官方仓库由该版本发布元数据及本仓库`docs/third-party-notices.md:5`共同指向：`https://github.com/hect0x7/JMComic-Crawler-Python`。版本化依据是上述wheel，不把当前主分支当作2.7.12。

wheel内实际定位：

| 文件与位置 | 元数据语义 |
| --- | --- |
| `jmcomic/jm_entity.py:471`，`JmAlbumDetail.__init__` | `page_count`保存为整数，源码注释称总页数；没有估算标记。空章节表会构造专辑自身为一章。 |
| `jmcomic/jm_toolkit.py:1084`，`post_adapt_album` | 专辑页数来自API的`total_photos`；`series`仅映射章节ID、排序、名称，没有各章独立计数。 |
| `jmcomic/jm_entity.py:309`、`:458`，`JmPhotoDetail` | `page_arr`表示章节图片文件名数组，`len(photo)`直接取该数组长度。 |
| `jmcomic/jm_toolkit.py:1027`、`:1101`，字段适配及`post_adapt_photo` | 章节`images`映射到`page_arr`；没有另一项已映射的独立图片数量。 |
| `jmcomic/jm_client_interface.py:209`，`check_photo` | 对未补全的章节获取真实章节详情并更新字段，不比较专辑统计与各章图片数之和。 |
| `jmcomic/jm_option.py:502`，`new_jm_client` | 支持固定`impl='html'`及显式域名列表；深拷贝原postman配置，可继续使用受控代理、超时与重试。 |
| `jmcomic/jm_client_impl.py:348`，HTML `get_photo_detail` | HTML客户端能独立获取同一章节详情，可禁用额外专辑查询。 |

结论：上游实现没有强制统计相等，但**没有找到官方文档保证`total_photos`仅为估算，也没有发现能仅凭这两个数区分统计滞后与API目录截断的可靠标志**。不能直接把185声明为错误或把182声明为完整事实；它们目前是互相矛盾的上游观察。

### 当前项目相关文件与合同

- `internal/collectionworker/jmcomic_bridge.py:87`：`album_data`获取每个章节完整目录后核对专辑统计；`:101`抛出`inconsistent chapter pages`。这是父代理已复现失败的位置。
- `scripts/verify_jmcomic_bridge.py:55`、`:85`、`:326`：已有`wrong-nonempty-count`场景。专辑4页、两章应各2页，其中一章仅返回1页；当前依靠总数差异拒绝且不重试。简单删除等式将破坏此回归。
- `internal/collectionworker/jmcomic_bridge.py:161`、`:183`：已支持来源`htmlDomains`；不需要自由URL、新依赖或配置扩面。
- `internal/collectionworker/jmcomic_bridge.py:434`、`:458`、`:490`、`:576`：下载前目录与页身份绑定、检查点摘要、逐章预算和下载后完整计数需保留。
- `internal/collectionworker/jmcomic.go:334`、`:381`、`:429`、`:488`：Go侧继续独立验证专辑ID、全本/选章总数、预览目录和下载结果，不应因本兼容分支改变协议字段或解除检查。
- 相关规范：`.trellis/spec/backend/jmcomic-contract.md`、`collection-contract.md`、`plugin-private-network-contract.md`。现规范要求全本目录有界、旧身份兼容、新任务逐章冻结、非空count不匹配拒绝，实施后应精确说明只有被独立证明的统计偏差例外。

## Recommended Minimal Fix

正常统计相等路径保留原行为；只有检测到专辑总数与完整API章节目录总数不等时，才进入固定、只读的独立目录核对：

1. 继续对上游统计、章节ID唯一性、每章非空与全本章节/页数预算严格检查，不以显式小选章绕过全本限制。
2. 使用现有锁定依赖的HTML客户端，以已配置/已允许的HTML域名和同一受控代理读取同章目录；不访问用户任意地址、不引入账号、不禁用TLS或DNS策略。
3. 核对章节ID/所属专辑符合原身份边界，比较API和HTML的规范**有序图片文件名列表**，而非只比较数量。拒绝空项、重复/未知/格式异常名字；两个非空目录不一致仍拒绝。
4. 只有所有受影响章节的独立目录都吻合，才把已核验目录总和作为本次有效`pageCount`；不能简单根据较小值、固定差值、重复API结果或多数投票判定完整。
5. 若HTML不可用、目录无法解析或存在冲突，返回固定安全诊断并保留失败；不静默放行。日志仅记录编号、统计值、目录总数及固定类别，不回显地址/正文。
6. 预览、下载前和下载后必须采用同一规则。已有合法任务保持原请求/hash；新预览基于实际有效页数建立身份，章节身份漂移、图片目录变化、检查点变化和实际下载缺页继续失败。旧错误预览不能直接成为新成功任务。

该路径比直接信任章节更有证据，但API与HTML可能共享后端，**双通道一致也不等于证明站点原始作品绝无缺页**。它证明固定预览时两个支持入口给出同一完整目录；本项目仍只承诺对冻结目录逐页完整获取。若只支持单章自成专辑的保守例外，应明确此范围，不声称解决所有多章统计偏差。

## Required Verification

- 1498282：保留修复前的185/182证据，实际核对HTML目录；仅成功匹配时允许预览返回182页，记录两目录是否同序一致，而非仅HTTP200。
- 新离线fixture：统计偏差但两目录完全一致可以预览；API少页/HTML仍完整、同数换名或重排、错误章节ID、HTML空/错误/超预算均不能成功。
- 保留`wrong-nonempty-count`失败语义，修改fixture使独立目录能证明该章截断，不能仅改为“现在成功”来使测试通过。
- 多章节全本、显式选章、全本上限、旧正常身份不变、预览到下载漂移、检查点复用与实际缺页拒绝仍需覆盖。
- 应用422消息应传递已有安全分类并记录固定中文原因；这与真正兼容目录差异是两个独立修复点。

## Caveats / Not Found

- 父代理后续证据`independent-catalogue.json`：同镜像隔离worker通过原代理尝试HTML独立章节，得到`ResponseUnexpectedException`，因此本研究建议的双目录对照**尚未在1498282成功**。若全部受支持入口仍不能核对，最低风险可交付是修复安全诊断，或新增明确“目录完整性未确认”的只读预览状态展示两种计数并阻止任务提交；不能把它伪装成`overBudget`，也不能声称完成了完整采集修复。若选择允许下载当前冻结目录，必须明确这是产品完整性语义变化，增加对应契约与用户可见说明，不能继续声称对原185页完整性的证明。
- 未找到上游文档/issue明确解释本编号为何相差3页；不能据此宣称是广告页、删除页、合并页或统计延迟。
- 本研究没有访问真实漫画媒体、没有下载图片、没有操作远程服务；父代理负责目标元数据复现和实际验收。
- 已调用web工具核对官方来源；本会话web返回未提供可用正文，因此上述逐行版本证据以成功读取并校验的官方PyPI wheel为准。未将不确定GitHub tag或最新分支当作锁定版本。
- `.trellis/.current-task`属于并行`12-19-comic-series-plan`；按父代理明确指定仅写本任务research目录，未修改任务指针或其他会话文件。

## 最终设计取舍（父任务决定）

以上独立HTML对照是研究建议，不是本轮已经交付或验收的能力。父任务在PRD明确选择将本次采集绑定到完整的当前章节目录，同时把来源统计差异和未列出页面无法确认的限制展示给用户。该决定修订了原先根据总数等式推断截断的产品语义，不声称185只是估算，也不声称双通道独立目录核对成功。实际目录的每一页仍须通过冻结、传输、检查点与发布完整性校验。最终可执行合同以 `.trellis/spec/backend/jmcomic-contract.md` 的对应场景和本任务验证证据为准。
