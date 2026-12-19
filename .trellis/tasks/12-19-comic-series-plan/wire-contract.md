# 实施共用响应契约

本文件锁定前后端并行实现的字段；所有新增API均为授权GET，分页默认48/最大96，page为1起始。

- `GET /api/comic-entries?libraryId&q&sort&page&pageSize` -> `{entries:ComicEntry[],total,page,pageSize}`。
- `ComicEntry`为`{kind:'item',item:Item}`或`{kind:'series',series:ComicSeriesSummary}`。
- `ComicSeriesSummary`：`id:number,libraryId:number,title:string,coverUrl:string,chapterCount:number,matchingChapterCount:number,updatedAt:string,resumeItemId:number|null,firstItemId:number,allRead:boolean,resumeUnavailable:boolean`。matchingChapterCount在无q时等于chapterCount；resumeUnavailable表示有历史进度但其最新章节版本已不可见，按钮降级第一章并给提示。
- `GET /api/comic-series/{id}?q&page&pageSize` -> `{series:ComicSeriesSummary,chapters:ComicChapter[],total,page,pageSize}`。
- `ComicChapter`：`chapterId:string,chapterOrder:number,chapterTitle:string,pageCount:number,versionCount:number,preferredItemId:number,item:Item`。item为所选原章节版本，包含原progress。
- `GET /api/comic-series/{id}/chapters/{chapterId}/versions?page&pageSize` -> 原`ItemPage`。
- `GET /api/items/{id}/chapter` -> `{chapter:ComicChapterContext|null,previousItemId:number|null,nextItemId:number|null}`。
- `ComicChapterContext`：`seriesId:number,seriesTitle:string,chapterId:string,chapterOrder:number,chapterTitle:string,pageCount:number`。
- `GET /api/collection/tasks/{id}`增加可选`comicSeriesId?:number`，仅达到漫集阈值时返回。

章节title可能为空；UI回退“第N章”。allRead沿用原漫画进度完成语义，不用页面展示百分比猜测。版本选择优先本账号最近阅读的可见版本，否则最早入库与最小Item ID。

根任务负责集成验证和规范文档，后端实现者拥有internal/**及必要schema兼容文件，前端实现者拥有web/**。不得覆盖原工作区已有JMComic预览修复。
