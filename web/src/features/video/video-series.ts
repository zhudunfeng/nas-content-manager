import { ApiError } from '../../utils/api'
import type { VideoEpisode } from '../../types/media'

/** 将季号显示为中文，零号季使用特别篇。 */
export function seasonLabel(seasonNumber: number): string {
  return seasonNumber === 0 ? '特别篇' : `第 ${seasonNumber} 季`
}

/** 展示稳定季集标识，避免把文件排列位置误当集号。 */
export function episodeLabel(episode: VideoEpisode): string {
  return `${seasonLabel(episode.seasonNumber)} · 第 ${episode.episodeNumber} 集`
}

/** 检查剧名或分集标题的字符预算和控制字符。 */
export function validVideoTitle(value: string, maximum: number, allowEmpty: boolean = false): boolean {
  const length: number = Array.from(value.trim()).length
  return length >= (allowEmpty ? 0 : 1) && length <= maximum && !/[\u0000-\u001f\u007f-\u009f]/.test(value)
}

/** 检查剧集整数坐标，不让空字符串或小数变成有效季集。 */
export function videoCoordinate(value: string, minimum: number, maximum: number): number | null {
  if (!/^\d+$/.test(value)) return null
  const number: number = Number(value)
  return Number.isSafeInteger(number) && number >= minimum && number <= maximum ? number : null
}

/** 无法确认的写入先通过读取核对，不自动重放用户意图。 */
export function uncertainSeriesWrite(error: unknown): boolean {
  return !(error instanceof ApiError) || error.status >= 500
}
