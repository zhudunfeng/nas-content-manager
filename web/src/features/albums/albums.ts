import { ApiError } from '../../utils/api'
import type { AlbumType } from './types'
import type { ContentType } from '../../types/media'

/** 合集类型按漫画、视频、图片顺序展示。 */
export const albumTypes: AlbumType[] = ['comic', 'video', 'image']

/** 判断当前内容是否支持合集，同时缩窄媒体类型。 */
export function isAlbumType(type: ContentType): type is AlbumType {
  return type === 'comic' || type === 'video' || type === 'image'
}

/** 名称按字符计数，保留中文和表情并与服务端一致拒绝空白及控制字符。 */
export function validAlbumName(name: string): boolean {
  const trimmed: string = name.trim()
  const length: number = Array.from(trimmed).length
  return length >= 1 && length <= 80 && !/[\u0000-\u001f\u007f-\u009f]/.test(trimmed)
}

/** 未知传输和服务错误需要先读取事实，避免重发创建或改名。 */
export function uncertainAlbumWrite(error: unknown): boolean {
  return !(error instanceof ApiError) || error.status >= 500
}
