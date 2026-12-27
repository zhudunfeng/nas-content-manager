import type { ComicChapter, ComicChapterContext, ComicSeriesSummary } from './types'

/** 自动跨章时把当前阅读设置和边界定位交给新阅读器。 */
export interface ComicReadingContinuation {
  /** 下一章从首页打开，上一章从末页打开。 */ startAt: 'first' | 'last'
  /** 当前阅读模式。 */ mode: 'single' | 'double' | 'continuous'
  /** 当前翻页方向。 */ direction: 'ltr' | 'rtl'
  /** 当前已应用的连续阅读分组页数。 */ groupSize: number
}

/** 在上游未提供章节名时使用冻结目录序号，不使用存储目录名。 */
export function comicChapterLabel(chapter: Pick<ComicChapter | ComicChapterContext, 'chapterOrder' | 'chapterTitle'>): string {
  return chapter.chapterTitle || `第 ${chapter.chapterOrder} 章`
}

/** 根据真实个人阅读状态显示开始、继续或重读入口。 */
export function comicReadLabel(series: ComicSeriesSummary): string {
  return series.allRead ? '重新阅读' : series.resumeItemId !== null && !series.resumeUnavailable ? '继续阅读' : '开始阅读'
}
