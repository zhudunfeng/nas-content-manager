import { ref } from 'vue'
import type { Ref } from 'vue'
import { api, errorMessage, isAbort, traceHeaders } from '../../utils/api'
import { assertCurrentSession, sessionGeneration } from '../../stores/session'

/** 已完成恢复的播放或阅读进度快照。 */
export interface ProgressSnapshot {
  /** 当前秒数、页码或段落位置。 */ position: number
  /** 总时长、页数或段落数。 */ total: number
  /** 电子书定位信息。 */ locator: string
}

/** 合并后的下一次进度提交，最多保留一个待写快照。 */
interface QueuedProgress {
  /** 最新有效的播放或阅读位置。 */ snapshot: ProgressSnapshot
  /** 是否允许在页面退出后继续传输。 */ keepalive: boolean
}

interface ReaderProgressOptions {
  /** 当前媒体的标识，用于构造同源进度请求。 */
  itemId(): number
  /** 抓取当前可安全保存的位置。 */
  capture(): ProgressSnapshot | null
  /** 普通事件是否仍可写入旧阅读会话。 */
  canSave(): boolean
  /** 阅读器是否已关闭或交接。 */
  isClosed(): boolean
  /** 通知调用者进度已更新。 */
  onUpdated(): void
  /** 打开时捕获的会话代次。 */
  openingGeneration: number
  /** 打开时绑定的公开用户标识。 */
  openingUserID: number | null
}

interface ReaderProgress {
  /** 显示最近一次进度写入错误。 */
  saveFailure: Ref<string>
  /** 合并并保存当前有效位置。 */
  saveProgress(force?: boolean): Promise<void>
  /** 请求页面退出时立即保存。 */
  flushProgress(): void
  /** 写入最终位置，或者等待正在进行的保存。 */
  finishProgress(snapshot: ProgressSnapshot | null): Promise<void> | null
  /** 切换账号时废弃本次保存。 */
  discardProgress(): void
}

/** 每个阅读器维护独立、绑定账号的有界进度队列。 */
export function useReaderProgress(options: ReaderProgressOptions): ReaderProgress {
  const { openingGeneration, openingUserID } = options
  const saveFailure = ref<string>('')
  const progressController: AbortController = new AbortController()
  let savedAt: number = 0
  let pendingProgress: Promise<void> | null = null
  let queuedProgress: QueuedProgress | null = null

  /** 提交一个快照并限制等待时间，页面退出只做尽力同步。 */
  async function writeProgress(snapshot: ProgressSnapshot, keepalive: boolean): Promise<void> {
    if (openingGeneration !== sessionGeneration() || progressController.signal.aborted) return
    try {
      const signal: AbortSignal = AbortSignal.any([progressController.signal, AbortSignal.timeout(4000)])
      // 保存最多等待四秒，避免网络故障让播放器关闭长期阻塞。
      if (keepalive) {
        const headers: Record<string, string> = traceHeaders({ 'Content-Type': 'application/json' })
        if (openingUserID !== null) headers['X-Qiku-User-ID'] = String(openingUserID)
        const response: Response = await fetch(`/api/items/${options.itemId()}/progress`, { method: 'PUT', credentials: 'same-origin', headers, body: JSON.stringify(snapshot), keepalive: true, signal })
        assertCurrentSession(openingGeneration)
        if (response.status === 401) window.dispatchEvent(new Event('session-expired'))
        if (!response.ok) throw new Error('服务器暂时无法保存进度')
      } else {
        await api(`/items/${options.itemId()}/progress`, 'PUT', snapshot, signal)
      }
      saveFailure.value = ''
      options.onUpdated()
    } catch (error: unknown) {
      if (isAbort(error) || openingGeneration !== sessionGeneration()) return
      saveFailure.value = `进度暂未同步：${errorMessage(error)}`
      console.warn('播放或阅读进度同步失败，将保留最近一次已保存进度')
    }
  }

  /** 顺序消费最新快照，快速跳转时合并中间位置，保持有界队列。 */
  async function drainProgress(): Promise<void> {
    try {
      while (queuedProgress && openingGeneration === sessionGeneration() && !progressController.signal.aborted) {
        const next: QueuedProgress = queuedProgress
        queuedProgress = null
        await writeProgress(next.snapshot, next.keepalive)
      }
    } finally { pendingProgress = null }
  }

  /** 安排最新位置，正常关闭时等待在途写入及最终一次写入完成。 */
  function enqueueProgress(snapshot: ProgressSnapshot, keepalive: boolean = false): Promise<void> {
    if (openingGeneration !== sessionGeneration() || progressController.signal.aborted) return Promise.resolve()
    queuedProgress = { snapshot, keepalive }
    if (!pendingProgress) pendingProgress = drainProgress()
    return pendingProgress
  }

  /** 合并频繁事件并保存阅读状态，用户关闭时另行强制写入。 */
  async function saveProgress(force: boolean = false): Promise<void> {
    if (!options.canSave() || openingGeneration !== sessionGeneration() || (!force && Date.now() - savedAt < 8000)) return
    const snapshot: ProgressSnapshot | null = options.capture()
    if (!snapshot) return
    savedAt = Date.now()
    await enqueueProgress(snapshot)
  }

  /** 关闭页面时使用 keepalive 尽力提交有效的最终位置。 */
  function flushProgress(): void {
    if (options.isClosed() || openingGeneration !== sessionGeneration()) return
    const snapshot: ProgressSnapshot | null = options.capture()
    if (!snapshot) return
    // 卸载时必须立即发起 keepalive，不能等旧请求的 Promise 回调才开始发送。
    if (pendingProgress) queuedProgress = { snapshot, keepalive: true }
    void writeProgress(snapshot, true)
  }

  /** 正常关闭、切集和切章共享同一最终保存入口。 */
  function finishProgress(snapshot: ProgressSnapshot | null): Promise<void> | null {
    return snapshot ? enqueueProgress(snapshot, true) : pendingProgress
  }

  /** 账号失效时丢弃排队的快照并中止在途写入。 */
  function discardProgress(): void {
    queuedProgress = null
    progressController.abort()
  }

  return { saveFailure, saveProgress, flushProgress, finishProgress, discardProgress }
}
