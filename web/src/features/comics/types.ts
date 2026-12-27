import type { Item } from '../../types/media'

/** 自动漫集的实时可见摘要，个人进度仍保存在原章节内容上。 */
export interface ComicSeriesSummary {
  /** 漫集编号。 */ id: number
  /** 所属媒体库编号。 */ libraryId: number
  /** 作品名称。 */ title: string
  /** 当前可访问章节的封面。 */ coverUrl: string
  /** 不同可读章节数量。 */ chapterCount: number
  /** 符合搜索条件的可读章节数量。 */ matchingChapterCount: number
  /** 最近内容更新时间。 */ updatedAt: string
  /** 当前账号最近阅读的可见章节版本。 */ resumeItemId: number | null
  /** 第一章的推荐内容编号。 */ firstItemId: number
  /** 当前账号是否已读完全部章节。 */ allRead: boolean
  /** 最近阅读章节已经不可见，继续时退回第一章。 */ resumeUnavailable: boolean
}
/** 漫画列表中的原内容或自动漫集。 */
export type ComicEntry = { /** 普通漫画条目。 */ kind: 'item'; /** 原内容。 */ item: Item } | { /** 自动漫集条目。 */ kind: 'series'; /** 作品摘要。 */ series: ComicSeriesSummary }
/** 已在服务端聚合后分页的漫画列表。 */
export interface ComicEntryPage {
  /** 本页漫画与漫集。 */ entries: ComicEntry[]
  /** 聚合条目总数。 */ total: number
  /** 当前页码。 */ page: number
  /** 当前页大小。 */ pageSize: number
}
/** 同一作品的一个章节及推荐的原内容版本。 */
export interface ComicChapter {
  /** 上游稳定章节编号。 */ chapterId: string
  /** 冻结目录中的原章节顺序。 */ chapterOrder: number
  /** 章节名称，空值显示顺序。 */ chapterTitle: string
  /** 章节页数。 */ pageCount: number
  /** 可见内容版本数。 */ versionCount: number
  /** 推荐阅读的原内容编号。 */ preferredItemId: number
  /** 包含当前账号进度的原内容。 */ item: Item
}
/** 漫集的有界章节目录。 */
export interface ComicSeriesDetail {
  /** 最新作品摘要。 */ series: ComicSeriesSummary
  /** 当前页章节。 */ chapters: ComicChapter[]
  /** 匹配的章节总数。 */ total: number
  /** 当前页码。 */ page: number
  /** 当前页大小。 */ pageSize: number
}
/** 原漫画内容的作品与章节归属。 */
export interface ComicChapterContext {
  /** 所属漫集编号。 */ seriesId: number
  /** 作品名称。 */ seriesTitle: string
  /** 上游章节编号。 */ chapterId: string
  /** 目录中的章节顺序。 */ chapterOrder: number
  /** 章节名称。 */ chapterTitle: string
  /** 章节页数。 */ pageCount: number
}
/** 服务端实时授权的跨页相邻章节。 */
export interface ComicChapterNavigation {
  /** 当前归属，普通漫画为空。 */ chapter: ComicChapterContext | null
  /** 上一章推荐内容编号。 */ previousItemId: number | null
  /** 下一章推荐内容编号。 */ nextItemId: number | null
}

/** 漫画图片页面。 */
export interface ComicPage {
  /** 零起始页序。 */ index: number
  /** 自然排序的页面名称。 */ name: string
  /** 鉴权后的页面 URL。 */ url: string
}
