import { api } from '../../../utils/api'
import { assertCurrentSession, sessionGeneration } from '../../../stores/session'
import type { CollectionPreview } from '../types'

/** 漫画预览的单本或选章输入。 */
interface ComicPreviewInput {
  /** 已保存来源。 */ sourceId: string
  /** 漫画编号。 */ albumId: string
  /** 是否按目标库计算新增章节。 */ incremental: boolean
  /** 目标库，零表示新建默认库。 */ libraryId: number
  /** 用户显式选择的章节编号。 */ chapterIds?: string[]
}

/** 老服务直接回复，新服务可先返回待查询编号。 */
type ComicPreviewResponse = { preview: CollectionPreview } | { requestId: string }

/** 在两次短查询间等待，关闭对话框时立即取消。 */
function waitForComicPreview(signal: AbortSignal): Promise<void> {
  return new Promise<void>((resolve, reject): void => {
    signal.throwIfAborted()
    const stop = (): void => {
      window.clearTimeout(timer)
      reject(signal.reason)
    }
    const timer: number = window.setTimeout((): void => {
      signal.removeEventListener('abort', stop)
      resolve()
    }, 2000)
    signal.addEventListener('abort', stop, { once: true })
  })
}

/** 分次查询慢漫画预览；取消只清理原会话的临时请求。 */
export async function requestComicPreview(input: ComicPreviewInput, signal: AbortSignal): Promise<CollectionPreview> {
  const generation: number = sessionGeneration()
  const started: ComicPreviewResponse = await api<ComicPreviewResponse>('/collection/previews', 'POST', input, signal, 'respond-async')
  if ('preview' in started) return started.preview
  const path: string = `/collection/previews/pending/${encodeURIComponent(started.requestId)}`
  let finished: boolean = false
  try {
    while (true) {
      await waitForComicPreview(signal)
      assertCurrentSession(generation)
      const result: ComicPreviewResponse = await api<ComicPreviewResponse>(path, 'GET', undefined, signal)
      if ('preview' in result) {
        finished = true
        return result.preview
      }
    }
  } finally {
    if (!finished && sessionGeneration() === generation) {
      void api(path, 'DELETE', undefined, AbortSignal.timeout(5000)).catch((): void => { /* 服务端失联租约会回收。 */ })
    }
  }
}
