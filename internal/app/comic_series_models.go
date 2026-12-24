package app

// ComicSeriesSummary 是实时授权后的作品与当前账号继续阅读投影。
type ComicSeriesSummary struct {
	ID                   int64  `json:"id"`                   // 漫集编号。
	LibraryID            int64  `json:"libraryId"`            // 媒体库编号。
	Title                string `json:"title"`                // 作品展示标题。
	CoverURL             string `json:"coverUrl"`             // 原章节的鉴权封面。
	ChapterCount         int    `json:"chapterCount"`         // 不同可读章节数。
	MatchingChapterCount int    `json:"matchingChapterCount"` // 当前搜索命中的不同章节数。
	UpdatedAt            string `json:"updatedAt"`            // 最新可见章节入库时间。
	ResumeItemID         *int64 `json:"resumeItemId"`         // 当前账号最近阅读的可读版本。
	FirstItemID          int64  `json:"firstItemId"`          // 第一章的代表版本。
	AllRead              bool   `json:"allRead"`              // 所有可读章节均已读完。
	ResumeUnavailable    bool   `json:"resumeUnavailable"`    // 最近读过的版本已不可用。
}

// ComicEntry 使用独立类型键混排原漫画条目和公共漫集，不伪造媒体编号。
type ComicEntry struct {
	Kind   string              `json:"kind"`             // item或series。
	Item   *Item               `json:"item,omitempty"`   // 原独立章节。
	Series *ComicSeriesSummary `json:"series,omitempty"` // 聚合后的作品。
}

// ComicChapter 保留所选原Item的个人状态及章节副本数量。
type ComicChapter struct {
	ChapterID       string `json:"chapterId"`       // 来源章节编号或手工章节的本地编号。
	ChapterOrder    int    `json:"chapterOrder"`    // 来源章节序号或其后的手工章序。
	ChapterTitle    string `json:"chapterTitle"`    // 原章节名，可为空。
	PageCount       int    `json:"pageCount"`       // 冻结页面数。
	VersionCount    int    `json:"versionCount"`    // 当前可读副本数。
	PreferredItemID int64  `json:"preferredItemId"` // 当前账号首选版本。
	Item            Item   `json:"item"`            // 首选版本的原条目。
}

// ComicChapterContext 提供与原阅读器独立页码兼容的作品章节上下文。
type ComicChapterContext struct {
	SeriesID     int64  `json:"seriesId"`     // 公共作品编号。
	SeriesTitle  string `json:"seriesTitle"`  // 作品名。
	ChapterID    string `json:"chapterId"`    // 来源章节编号或手工章节的本地编号。
	ChapterOrder int    `json:"chapterOrder"` // 全本章序。
	ChapterTitle string `json:"chapterTitle"` // 独立章节名。
	PageCount    int    `json:"pageCount"`    // 冻结页数。
}
