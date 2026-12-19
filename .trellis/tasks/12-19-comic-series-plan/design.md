# 漫集跨层技术设计

## 1. 范围与数据流

仅为固定 JMComic 任务建立自动漫画作品关系。公共元数据属于媒体库，私人阅读状态仍属于原账号与Item。以下设计已实现，实际契约以正式comic-series-contract.md及本任务验收记录为准。

```mermaid
flowchart LR
  A[冻结预览与选章] --> B[接受任务并保存章节目录映射]
  B --> C[原下载发布清单与文件核验]
  C --> D[原扫描器生成章节Item]
  D --> E[按精确路径绑定作品与章节]
  E --> F[权限和发布过滤后聚合分页]
  F --> G[单章卡片或漫集卡片]
  G --> H[原阅读器及每章进度]
```

关联只是元数据，不构成发布或读取授权；不改动原文件、不重编号Item、不扩大读取门禁。

## 2. 持久化结构与身份

已由schema12递增至13。新增STRICT表，显式更新备份精确结构与离线工具支持；迁移事务只做DDL，不访问网络、不扫描文件、不执行重打包。

| 拟新增表 | 关键字段与中文含义 | 约束 |
| --- | --- | --- |
| `comic_series` | `id`漫集编号、`library_id`媒体库、`provider`固定适配器、`source_id`冻结下载来源编号、`album_id`原作品ID、`title`展示名、`created_at/updated_at`时间 | 作品唯一键为库/适配器/来源/原作品ID；不按title判等；库永久删除级联。 |
| `comic_chapter_items` | `item_id`原章节Item、`series_id`作品、`chapter_id`原章节ID、`chapter_order`整本目录序号、`chapter_title`章名、`page_count`预期页数、`task_id`入库来源任务 | item_id唯一；同一series/chapter允许多个Item版本；Item永久删除级联，回收/恢复保留关系。 |
| `comic_task_chapters` | `task_id`任务、`chapter_id`章ID、`album_id`作品ID、`chapter_order`全本序号、`relative_prefix`相对章节目录、`chapter_title`章名、`page_count`页数、`mapping_version`路径规则版本 | task/chapter唯一，task/目录前缀唯一；只保存所选章节，接受后不可改写。作品名、来源和库从对应冻结任务及绑定事实读取。 |

`source_id`作为持久来源身份保存；删除来源不应级联删除已入库作品，来源名称和访问地址不是身份字段。新来源或不同配置之间的合并另行提供显式操作。

同章默认版本选择：优先当前账号最近阅读且仍可读的版本，否则取最早入库且仍可读的版本，以Item ID打破同时间并列。所有版本均可通过有界列表选择；切换版本不迁移页码。不同任务的同章顺序若冲突，目录绑定仍按各任务冻结路径，作品显示保留已建立顺序并记录诊断，不按最后写入覆盖。新增章序号若与已有不同章冲突且相对顺序无法可靠确定，先保留该新章为普通条目并记录原因，避免错误排序；上游插章后的自动重排另行设计。

章标题取冻结元数据；为空时显示“第N章”。已有Item.title保持原作品标题，新增章名不回写原Item.title。标题均按纯文本和项目现有长度规则校验，不进入文件路径。

## 3. 任务、扫描与历史回填

- 新任务创建前从已验证冻结预览提取所选章节映射，与任务接受在同一短事务中保存。不得往历史private request增加默认字段而改变请求哈希；相同UUID重放核对原任务并返回原结果。
- 当前worker的目录规则为“全本章节索引+1”的五位目录，即使只选部分章节仍保留原序号。以原chapterId为业务身份，以明确版本化目录规则绑定文件，不能用task.itemIds顺序或数字目录反推chapterId。
- 发布仍要求原完整性校验全部通过。扫描稳定Item upsert后，用目标库、任务发布根、准确章节前缀、页数、总大小及最新mtime建立关系，再确认实际入库覆盖。关系写入失败不能谎报漫集入库完成；保持可重试诊断。
- 历史回填复用已有有界发布复核：读取`collection_previews.body`中的冻结JMComic目录，以任务private引用与来源定位，并按原兼容序列化核对`private.Identity`及规范选章顺序，不能仅凭总页数匹配。历史快照TTL过期无须重新请求上游。先取一批并关闭游标，再查询/写入，避免SQLite单连接嵌套游标死锁。
- 缺少快照、映射不唯一或文件事实不匹配则跳过；只记录任务ID、原因和计数等安全信息。重跑按唯一键幂等，不改动既有个人状态。
- 原重复fingerprint可能阻止新UUID重复提交同一下载身份；本功能只聚合已经被原下载流程接受的任务，不修改该去重政策。

## 4. 新增只读API草案

| 接口 | 响应与边界 |
| --- | --- |
| `GET /api/comic-entries?libraryId&q&sort&page&pageSize` | `{entries,total,page,pageSize}`，默认48、最大96。entries用`kind:'item'|'series'`判别，分别携带原Item或ComicSeriesSummary；不伪造Item ID。 |
| `GET /api/comic-series/{id}?q&page&pageSize` | `{series,chapters,total,page,pageSize}`；total为不同可读章节数，q用于章节面板局部搜索。 |
| `GET /api/comic-series/{id}/chapters/{chapterId}/versions?page&pageSize` | `{items:Item[],total,page,pageSize}`；所有版本分页，保留每个Item原阅读入口。 |
| `GET /api/items/{id}/chapter` | `{chapter:null|ComicChapterContext,previousItemId:null|number,nextItemId:null|number}`；前后导航按全作品不同章ID顺序跨页查找，不受列表q影响，不循环。 |

`ComicSeriesSummary`拟含`id/libraryId/title/coverUrl/chapterCount/updatedAt/resumeItemId`，字段分别为作品身份、库、标题、授权封面、不同可读章数、最近内容更新时间和当前账号继续阅读Item。没有个人进度时resumeItemId为null；是否全部读过由原进度语义计算。

`ComicChapterContext`拟含`seriesId/chapterId/chapterOrder/chapterTitle/pageCount`。章节行增加`versionCount/preferredItemId/progress`；progress属于所选原Item。所有响应仅含展示元数据，不返回私密请求、代理、源地址或worker持久文件路径。

`GET /api/collection/tasks/{id}`可增加可选`comicSeriesId`用于“查看漫集”；只在实际关系唯一且当前可读章数达阈值时返回，不靠任务预计章数生成入口。

原`GET /api/items`、`/comic`、图片页、封面、`/progress`和文件接口保持原含义。新增GET需要加入viewer读取白名单，复用真实会话和媒体库ACL。

## 5. 聚合与授权契约

1. 建立可见章节Item集合：当前库授权、comic类型、非missing、未回收、满足该路径所属任务的准确ready发布清单/文件版本事实。
2. 对同作品按chapterId去重；多版本选一个代表，版本数另行呈现。作品至少2个不同可读章时产生series条目，其成员不再产生item条目；仅1章时产生该章代表item条目，版本仍能从章节上下文访问。
3. 未绑定普通漫画产生原item条目。对混合集合做搜索、排序、总数与LIMIT/OFFSET。搜索条件不能先裁掉组内章节从而把漫集变成单章。
4. 列表封面、作品详情、章数、版本数和相邻导航共用同一资格谓词；实际原图/源字节仍由已有物理路径、mtime、符号链接和挂载门禁决定。
5. 已存在的作品关系可以在只剩1章时供阅读器查询；0章返回404。不得以记录仍存在为由暴露隐藏库、已回收封面或空漫集。

## 6. 前端接入与进度

- 在`App.vue`的漫画视图接入`ComicEntryPage`联合类型；其他分类仍使用ItemPage。建议新增`ComicSeriesCard.vue`、`ComicSeriesPanel.vue`和`comic-series.ts`，按实际复用程度拆分。
- 漫集使用独立ID键`series:<id>`，单章使用`item:<id>`，收藏等操作必须取得真实Item后执行。章节面板不额外叠加原生dialog。
- ReaderDialog复用原页接口、图片队列和进度writer。切章先拍下旧章进度，触发有界保存，取消旧网络请求和观察回调，再重新授权目标Item后切换实例；保存失败明确提示，不能静默遗失进度。
- 所有新请求绑定账号代次与AbortController；快速选章、关闭、退出登录、切换账号时抑制迟到结果。上一章/下一章与图片翻页快捷键区分，输入控件不触发快捷导航。
- 不把多章页码拼成一个全书position；不新建一套漫集进度表。继续阅读和已读章数均从当前账号原Item进度派生，沿用零基页码。

## 7. 错误、验证与反例

| 条件 | 拟定行为 |
| --- | --- |
| 未登录/会话失效 | 401，中文提示。 |
| 无权、已回收、无可读章、作品或章节不存在 | 404，不泄露存在性。 |
| 非法ID、未知sort、超长q、错误分页 | 400，采用现有严格参数约定；数组为空时返回[]。 |
| 发布/来源离线 | 已发布且仍通过原读取门禁的章节继续可读；未发布章节不提前可见。 |
| 历史映射缺失/冲突 | 跳过回填并中文记录，保留原漫画条目；不能创建错误关系。 |
| 数据库迁移冲突或未来版本 | 回滚并拒绝启动，保持原数据。 |

好例：同作品先入库第2章，后入库第10章，生成一张漫集且按2、10阅读；回收其中一章后退回单章，恢复后重现漫集。

普通例：只有一章的本地CBZ继续按原Item读取；文件和进度不受影响。

错误例：按相同标题把两部作品合并、将选中数组下标当chapterId、对当前页48条做前端折叠、由漫集记录放行未发布图片。

实施验证应覆盖任务接受→发布→扫描→关联→聚合→原阅读端点的完整链，以及迁移、备份、离线维护、ACL/回收、单章/多版本与账号隔离。具体步骤见[实施计划](implementation-plan.md)。
