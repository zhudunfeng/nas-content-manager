import { computed, reactive, readonly } from 'vue'
import { isAbort } from '../../utils/api'
import { chunkDownloadThreshold, downloadFileInChunks, type DownloadFileHandle } from './browser-download'
import { assertCurrentSession, sessionGeneration, sessionUserID } from '../../stores/session'
import type { Item } from '../../types/media'

/** 本机原文件下载生命周期，与服务端BT任务独立。 */
type DownloadStage = 'idle' | 'preparing' | 'downloading' | 'retrying' | 'saving' | 'cancelling' | 'complete' | 'cancelled' | 'native' | 'error'
/** 页面内单个本机下载，不写入浏览器持久存储。 */
interface OriginalDownloadState {
  /** 当前下载的内容编号。 */ itemID: number | null
  /** 展示标题，账号切换时清空。 */ title: string
  /** 当前真实生命周期。 */ stage: DownloadStage
  /** 完整写入临时文件的字节数。 */ downloaded: number
  /** HEAD返回的实际文件长度，未知时为零。 */ total: number
  /** 可操作的中文状态，不包含源地址或凭据。 */ message: string
}
/** 安全上下文中可能提供原生文件选择器。 */
interface DownloadPickerWindow {
  /** 必须在原始点击手势内直接调用文件选择器。 */
  showSaveFilePicker?: (options: { suggestedName: string }) => Promise<DownloadFileHandle>
}
/** 真实可变状态仅在本模块内部维护。 */
const state = reactive<OriginalDownloadState>({ itemID: null, title: '', stage: 'idle', downloaded: 0, total: 0, message: '' })
/** 组件只读展示当前状态，统一复用同一下载。 */
export const originalDownload = readonly(state)
/** 全局只接纳一个有界分片下载。 */
export const originalDownloadBusy = computed<boolean>((): boolean => ['preparing', 'downloading', 'retrying', 'saving', 'cancelling'].includes(state.stage))
/** 尚未完成的取消控制器，关闭阅读器不影响其生命周期。 */
let controller: AbortController | null = null
/** 最近操作的内容只留在当前页面内，供明确的原生回退使用。 */
let currentItem: Item | null = null
/** 递增操作代次用于拒绝迟到的选择器与旧任务结果。 */
let revision: number = 0

/** 漫画图片目录没有可下载的原文件，单个CBZ继续使用原入口。 */
export function canDownloadOriginal(item: Item): boolean {
  return !item.missing && (item.type !== 'comic' || item.mime === 'application/vnd.comicbook+zip' || /\.cbz$/i.test(item.relativePath))
}

/** 仅在当前安全上下文实际提供选择器且索引达到阈值时分片。 */
export function usesChunkDownload(item: Item): boolean {
  return item.size >= chunkDownloadThreshold && window.isSecureContext && typeof (window as DownloadPickerWindow).showSaveFilePicker === 'function'
}

/** 建议文件名来自原文件叶子名称，移除不可用于本机保存的字符。 */
function suggestedName(item: Item): string {
  const leaf: string = item.relativePath.split(/[\\/]/).pop() || `content-${item.id}`
  let name: string = leaf.replace(/[\u0000-\u001f\u007f<>:"/\\|?*]/g, '_').replace(/[. ]+$/g, '').slice(-180)
  if (!name || name === '.' || name === '..') name = `content-${item.id}`
  if (/^(con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\.|$)/i.test(name)) name = `_${name}`
  return name
}

/** 使用带公开账号绑定的附件URL交给浏览器，不创建整文件Blob。 */
function sendToBrowser(item: Item, userID: number): void {
  const anchor: HTMLAnchorElement = document.createElement('a')
  anchor.href = `/api/items/${item.id}/file?download=1&downloadUserId=${userID}`
  anchor.download = suggestedName(item)
  document.body.append(anchor)
  anchor.click()
  anchor.remove()
  state.stage = 'native'
  state.message = '已交给浏览器下载，请在浏览器下载列表查看进度和取消。'
  console.info('原文件已交给浏览器下载')
}

/** 发起下载时同步打开选择器，保留浏览器对用户手势的要求。 */
export async function startOriginalDownload(item: Item): Promise<void> {
  if (controller || !canDownloadOriginal(item)) return
  const userID: number | null = sessionUserID()
  if (userID === null) return
  const generation: number = sessionGeneration()
  const expected: number = ++revision
  currentItem = item
  Object.assign(state, { itemID: item.id, title: item.title, stage: 'preparing', downloaded: 0, total: 0, message: '请选择保存位置…' })
  if (!usesChunkDownload(item)) { sendToBrowser(item, userID); return }
  const active: AbortController = new AbortController()
  controller = active
  try {
    const picker: (options: { suggestedName: string }) => Promise<DownloadFileHandle> = (window as DownloadPickerWindow).showSaveFilePicker!
    // 此调用必须发生在第一个await之前，HEAD请求在文件选择之后执行。
    const selection: Promise<DownloadFileHandle> = picker.call(window, { suggestedName: suggestedName(item) })
    const handle: DownloadFileHandle = await selection
    assertCurrentSession(generation)
    active.signal.throwIfAborted()
    if (revision !== expected) return
    state.message = '正在确认文件信息…'
    console.info('原文件分片下载开始')
    await downloadFileInChunks(`/api/items/${item.id}/file`, handle, {
      userID,
      generation,
      signal: active.signal,
      /** 仅当前任务展示已经成功写盘的完整分片。 */
      progress(downloaded: number, total: number, retry: number): void {
        if (revision !== expected) return
        state.downloaded = downloaded
        state.total = total
        state.stage = retry ? 'retrying' : 'downloading'
        state.message = retry ? `连接暂时中断，正在第 ${retry} 次尝试…` : '正在分片下载，关闭阅读器后仍会继续。'
      },
      /** 保存阶段展示实际提交状态，不提前宣告完成。 */
      saving(): void { if (revision === expected) { state.stage = 'saving'; state.message = '正在保存到本机，请稍候…' } },
    })
    assertCurrentSession(generation)
    if (revision !== expected) return
    state.stage = 'complete'
    state.message = '原文件已保存到本机。'
    console.info('原文件分片下载完成')
  } catch (error: unknown) {
    if (revision !== expected || generation !== sessionGeneration()) return
    if (isAbort(error)) {
      state.stage = 'cancelled'
      state.message = '下载已取消，未提交的临时写入已放弃。'
      console.info('原文件分片下载已取消')
    } else {
      state.stage = 'error'
      // 本机文件系统可能在原始异常中包含私有路径，UI只展示受控提示。
      state.message = error instanceof Error && /^(下载|源文件|文件超过|服务器|登录|文件不可|本机保存)/.test(error.message) ? error.message : '下载未完成，请检查网络、本机可用空间和保存权限后重试。'
      console.warn('原文件分片下载未完成')
    }
  } finally {
    if (controller === active) controller = null
  }
}

/** 保存提交前可取消网络请求与当前临时写入。 */
export function cancelOriginalDownload(): void {
  if (!controller || state.stage === 'saving' || state.stage === 'cancelling') return
  state.stage = 'cancelling'
  state.message = '正在取消下载…'
  controller.abort(new DOMException('用户取消下载', 'AbortError'))
}

/** 分片不可用或失败后，仅由明确的用户点击发起原生回退。 */
export function fallbackOriginalDownload(): void {
  if (controller || !currentItem) return
  const userID: number | null = sessionUserID()
  if (userID !== null) sendToBrowser(currentItem, userID)
}

/** 隐藏已结束的提示，运行中的任务必须先明确取消。 */
export function dismissOriginalDownload(): void {
  if (controller) return
  currentItem = null
  state.itemID = null
  state.title = ''
  state.stage = 'idle'
  state.message = ''
}

/** 账号切换、离页和应用卸载时立即停止旧下载并清空私有状态。 */
export function resetOriginalDownload(): void {
  revision++
  controller?.abort(new DOMException('账号切换或页面关闭', 'AbortError'))
  // 旧任务完成finally清理前仍占用下载槽，不能与新账号的写盘同时运行。
  currentItem = null
  Object.assign(state, { itemID: null, title: '', stage: 'idle', downloaded: 0, total: 0, message: '' })
}
