import { computed, ref, watch } from 'vue'
import type { Ref } from 'vue'
import { api, isAbort } from '../../../utils/api'
import type { CollectionJMComicCover, CollectionJMComicItem } from './types'
import type { CollectionPreview } from '../types'

/** 弹窗只保留一张展开的封面，不写入预览和任务对象。 */
export interface OpenCover {
  /** 搜索结果行或下载预览的面板编号。 */ panelId: string
  /** 当前面板使用的同源封面接口。 */ endpoint: string
  /** 下载预览编号，仅预览封面依赖有效期。 */ previewId?: string
  /** 请求是否仍在读取。 */ loading: boolean
  /** 已验证的 JPEG 展示地址。 */ imageSrc: string
  /** 仅在封面面板内展示的错误。 */ error: string
}
/** JPEG 封面解码后的字节上限，与接口契约一致。 */
const coverMaxBytes: number = 192 * 1024
/** 读取、接口校验或浏览器图片解码失败时统一提供操作指引。 */
const coverFailureMessage: string = '封面加载失败，请重试。'

/** 封面读取由弹窗提供当前来源和仍可显示的预览。 */
interface CoverContext {
  /** 当前漫画来源。 */ sourceId: () => string
  /** 搜索请求是否仍在读取。 */ searching: () => boolean
  /** 当前来源是否无法读取。 */ unavailable: () => boolean
  /** 查找当前模式中仍有效的预览。 */ findPreview: (id: string) => CollectionPreview | null
  /** 判断预览是否过期。 */ previewExpired: (preview: CollectionPreview, clock: number) => boolean
  /** 封面过期时刷新弹窗的预览时钟。 */ advanceClock: () => void
}

/** 单张封面的显示状态和操作。 */
interface JMComicCover {
  /** 当前展开的封面面板。 */ cover: Ref<OpenCover | null>
  /** 收起当前封面并取消读取。 */ clearCover: () => void
  /** 仅收起搜索结果封面。 */ clearSearchCover: () => void
  /** 展开或收起搜索结果的封面。 */ toggleSearchCover: (item: CollectionJMComicItem, panelId: string) => void
  /** 展开或收起下载预览的封面。 */ togglePreviewCover: (preview: CollectionPreview) => void
  /** 读取当前展开的封面。 */ readCover: () => Promise<void>
  /** 标记图片无法解码。 */ coverImageFailed: (id: string) => void
}

/** 管理弹窗内互斥的封面请求、地址验证和预览过期清理。 */
export function useJMComicCover(context: CoverContext): JMComicCover {
  const cover = ref<OpenCover | null>(null)
  const coverPreview = computed((): CollectionPreview | null => {
    const id: string | undefined = cover.value?.previewId
    return id ? context.findPreview(id) : null
  })
  let coverController: AbortController | null = null
  let coverExpiryTimer: ReturnType<typeof setTimeout> | null = null

  /** 收起或失效时释放请求、图片状态和有效期计时器。 */
  function clearCover(): void {
    coverController?.abort()
    coverController = null
    if (coverExpiryTimer !== null) clearTimeout(coverExpiryTimer)
    coverExpiryTimer = null
    cover.value = null
  }
  /** 搜索条件或页码变化只释放结果封面，保留有效的下载预览封面。 */
  function clearSearchCover(): void {
    if (cover.value && !cover.value.previewId) clearCover()
  }
  /** 同一弹窗仅展开一张封面，再次点击当前封面会收起而不重新请求。 */
  function toggleCover(panelId: string, endpoint: string, candidate?: CollectionPreview): void {
    const wasOpen: boolean = cover.value?.panelId === panelId
    clearCover()
    if (wasOpen || (candidate && context.previewExpired(candidate, Date.now()))) return
    cover.value = { panelId, endpoint, previewId: candidate?.id, loading: false, imageSrc: '', error: '' }
    if (candidate) {
      if (coverPreview.value !== candidate) { clearCover(); return }
      coverExpiryTimer = setTimeout((): void => {
        clearCover()
        context.advanceClock()
      }, Date.parse(candidate.expiresAt) - Date.now())
    }
    void readCover()
  }
  /** 结果行凭当前来源和漫画编号直接读取封面，不生成下载预览。 */
  function toggleSearchCover(item: CollectionJMComicItem, panelId: string): void {
    if (context.searching() || context.unavailable()) return
    toggleCover(panelId, `/collection/sources/${encodeURIComponent(context.sourceId())}/jmcomic/covers/${encodeURIComponent(item.albumId)}`)
  }
  /** 手动编号与批次仍凭对应下载预览读取封面。 */
  function togglePreviewCover(candidate: CollectionPreview): void {
    toggleCover(candidate.id, `/collection/previews/${encodeURIComponent(candidate.id)}/jmcomic/cover`, candidate)
  }
  /** 只接受大小受限的 Base64 JPEG；绝不把响应中的任意内容绑定为图片地址。 */
  function coverImageSource(value: unknown): string {
    if (typeof value !== 'string' || value.length > Math.ceil(coverMaxBytes / 3) * 4 || value.length % 4 !== 0 || /[^A-Za-z0-9+/=]/.test(value)) throw new Error(coverFailureMessage)
    const decoded: string = atob(value)
    if (decoded.length < 4 || decoded.length > coverMaxBytes || !decoded.startsWith('\xff\xd8') || !decoded.endsWith('\xff\xd9')) throw new Error(coverFailureMessage)
    return `data:image/jpeg;base64,${value}`
  }
  /** 仅用户展开或点击重试时请求；已切换、已失效或被取消的响应不落到界面。 */
  async function readCover(): Promise<void> {
    const current: OpenCover | null = cover.value
    const candidate: CollectionPreview | null = coverPreview.value
    if (!current || coverController) return
    if (current.previewId && (!candidate || context.previewExpired(candidate, Date.now()))) return
    const request: AbortController = new AbortController()
    coverController = request
    current.loading = true
    current.error = ''
    try {
      const response = await api<CollectionJMComicCover>(current.endpoint, 'GET', undefined, request.signal)
      // 浏览器可能在取消后收到迟到响应；再核对身份及实际时间，避免显示旧图片。
      if (coverController !== request || (candidate && (coverPreview.value !== candidate || context.previewExpired(candidate, Date.now())))) return
      current.imageSrc = coverImageSource(response?.jpeg)
      console.info('漫画封面已读取')
    } catch (failure: unknown) {
      if (coverController !== request || (candidate && (coverPreview.value !== candidate || context.previewExpired(candidate, Date.now()))) || isAbort(failure)) return
      current.error = coverFailureMessage
      console.warn('漫画封面读取失败')
    } finally {
      if (coverController === request) { coverController = null; current.loading = false }
    }
  }
  /** 浏览器不能解码时只清理当前图片，仍可重试且不影响下载。 */
  function coverImageFailed(id: string): void {
    const current: OpenCover | null = cover.value
    if (current?.panelId !== id || !current.imageSrc) return
    current.imageSrc = ''
    current.error = coverFailureMessage
    console.warn('漫画封面图片无法显示')
  }

  watch(coverPreview, (current: CollectionPreview | null, previous: CollectionPreview | null): void => {
    if (cover.value && previous && current !== previous) clearCover()
  }, { flush: 'sync' })

  return { cover, clearCover, clearSearchCover, toggleSearchCover, togglePreviewCover, readCover, coverImageFailed }
}
