import type { ComicChapter, ComicChapterContext, ComicSeriesSummary } from './types'

/** 在上游未提供章节名时使用冻结目录序号，不使用存储目录名。 */
export function comicChapterLabel(chapter: Pick<ComicChapter | ComicChapterContext, 'chapterOrder' | 'chapterTitle'>): string {
  return chapter.chapterTitle || `第 ${chapter.chapterOrder} 章`
}

/** 根据真实个人阅读状态显示开始、继续或重读入口。 */
export function comicReadLabel(series: ComicSeriesSummary): string {
  return series.allRead ? '重新阅读' : series.resumeItemId !== null && !series.resumeUnavailable ? '继续阅读' : '开始阅读'
}
