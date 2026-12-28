import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import type { Ref } from 'vue'
import { api, ApiError, errorMessage, isAbort } from '../../utils/api'
import { sessionGeneration } from '../../stores/session'
import type { ComicReadingContinuation } from '../comics/comic-series'
import type { User } from '../account/types'
import type { ViewName } from '../../routers/types'
import type { Item } from '../../types/media'

interface ActivityOptions {
  /** 当前登录账号。 */
  user: Readonly<Ref<User | null>>
  /** 是否允许管理媒体。 */
  isAdmin: Readonly<Ref<boolean>>
  /** 当前页面，用于图库与合集联动。 */
  view: Readonly<Ref<ViewName>>
  /** 当前媒体目录投影。 */
  items: Ref<Item[]>
  /** 首页的继续观看投影。 */
  continuing: Ref<Item[]>
  /** 剧集状态刷新版本。 */
  seriesRefreshKey: Ref<number>
  /** 重新读取当前目录。 */
  loadItems: (silent?: boolean) => Promise<void>
  /** 读取媒体库统计。 */
  refreshMetadata: () => Promise<void>
  /** 去掉已移入回收站的媒体。 */
  removeFromCatalog: (id: number) => void
  /** 打开目标页面。 */
  navigate: (target: ViewName) => void
  /** 展示用户可见的反馈。 */
  notify: (message: string) => void
}

/** 管理媒体详情、收藏、回收站确认和阅读器交接。 */
export function useMediaActivity({ user, isAdmin, view, items, continuing, seriesRefreshKey, loadItems, refreshMetadata, removeFromCatalog, navigate, notify }: ActivityOptions) {
  const selected = ref<Item | null>(null)
  const reading = ref<Item | null>(null)
  /** 连续切集需要在新播放器恢复位置后真正发起播放。 */
  const readingAutoplay = ref<boolean>(false)
  /** 自动跨章时保留当前阅读设置，并由新章节的页面目录决定落点。 */
  const readingComicContinuation = ref<ComicReadingContinuation | undefined>()
  /** 当前合集成员页，供图片阅读器维持原合集上下文。 */
  const albumImageItems = ref<Item[]>([])
  /** 当前账号内内容变更后刷新合集页面，不重置已打开的合集。 */
  const albumRefreshKey = ref<number>(0)
  const tagsText = ref<string>('')
  const tagsBusy = ref<boolean>(false)
  const detailError = ref<string>('')
  /** AVI转码任务提交请求状态。 */
  const conversionBusy = ref<boolean>(false)
  /** AVI转码任务提交反馈。 */
  const conversionMessage = ref<string>('')
  /** AVI转码请求错误。 */
  const conversionError = ref<string>('')
  const confirmingRecycle = ref<boolean>(false)
  const recycleBusy = ref<boolean>(false)
  const recycleError = ref<string>('')
  const recycleUncertain = ref<boolean>(false)

  /** 内容打开只接受最近一次请求，快速点击不会被旧响应覆盖。 */
  let readingController: AbortController | null = null
  let readingRequest: number = 0
  let savedListScroll: number = 0
  const imageItems = computed<Item[]>((): Item[] => (view.value === 'albums' ? albumImageItems.value : items.value).filter((item: Item): boolean => item.type === 'image'))

  /** 收藏状态由服务端确认后更新所有相关卡片。 */
  async function toggleFavorite(item: Item): Promise<void> {
    try {
      const next: boolean = !item.favorite
      await api(`/items/${item.id}/favorite`, 'POST', { favorite: next })
      for (const record of [...items.value, ...continuing.value]) if (record.id === item.id) record.favorite = next
      if (selected.value?.id === item.id) selected.value.favorite = next
      notify(next ? '已加入收藏' : '已取消收藏')
      if (view.value === 'favorites') void loadItems(true)
      if (view.value === 'albums') albumRefreshKey.value++
    } catch (error: unknown) { if (!isAbort(error)) notify(errorMessage(error)) }
  }

  /** 显示内容详情与标签，不预先下载媒体原文件。 */
  function openDetails(item: Item): void {
    readingRequest++
    readingController?.abort()
    selected.value = { ...item, tags: [...item.tags] }
    tagsText.value = item.tags.join('，')
    detailError.value = ''
    conversionBusy.value = false
    conversionMessage.value = ''
    conversionError.value = ''
    confirmingRecycle.value = false
    recycleError.value = ''
    recycleUncertain.value = false
  }

  /** 为已有AVI创建管理员专属的MP4后台转换任务。 */
  async function convertAVI(): Promise<void> {
    const target: Item | null = selected.value
    if (!isAdmin.value || !target || target.type !== 'video' || !/\.avi$/i.test(target.relativePath) || conversionBusy.value) return
    const generation: number = sessionGeneration()
    conversionBusy.value = true
    conversionError.value = ''
    conversionMessage.value = ''
    try {
      const result = await api<{ job: { id: number } }>(`/items/${target.id}/convert-mp4`, 'POST')
      if (generation !== sessionGeneration() || selected.value?.id !== target.id) return
      conversionMessage.value = `转码任务 #${result.job.id} 已加入后台队列，可在“后台任务”查看进度。完成后 AVI 将替换为 MP4。`
      notify('AVI 已加入 MP4 转码队列')
    } catch (error: unknown) {
      if (!isAbort(error) && generation === sessionGeneration() && selected.value?.id === target.id) conversionError.value = errorMessage(error)
    } finally {
      if (generation === sessionGeneration()) conversionBusy.value = false
    }
  }

  /** 季集写入确认后更新同一视频的所有当前投影。 */
  function episodeUpdated(item: Item): void {
    if (selected.value?.id === item.id) selected.value = item
    for (const entry of [...items.value, ...continuing.value]) if (entry.id === item.id) entry.episode = item.episode
    seriesRefreshKey.value++
  }

  /** 合集成员沿用内容详情，并把该成员页作为图片翻阅范围。 */
  function openAlbumItem(item: Item, context: Item[]): void {
    albumImageItems.value = context.filter((entry: Item): boolean => entry.type === 'image')
    openDetails(item)
  }

  /** 内容详情变更合集关系后刷新合集统计和当前成员页。 */
  function albumsChanged(): void {
    albumRefreshKey.value++
  }

  /** 漫集归属确认后刷新漫画卡片和正在浏览的章节目录。 */
  function comicMembershipChanged(): void {
    if (view.value === 'comic') void loadItems(true)
  }

  /** 在同一个原生弹窗内确认移动文件，焦点优先落在安全操作上。 */
  function showRecycleConfirmation(): void {
    if (!isAdmin.value || !selected.value || selected.value.missing || recycleBusy.value) return
    confirmingRecycle.value = true
    recycleError.value = ''
    recycleUncertain.value = false
  }

  /** 确认步骤取消时回到详情，并恢复到删除入口。 */
  function cancelRecycleConfirmation(): void {
    if (recycleBusy.value) return
    confirmingRecycle.value = false
    recycleError.value = ''
    recycleUncertain.value = false
  }

  /** 内容变更后重新读取索引、各分类统计及库内数量。 */
  async function refreshAfterRecycle(): Promise<void> {
    albumRefreshKey.value++
    seriesRefreshKey.value++
    await Promise.all([refreshMetadata(), loadItems(true)])
  }

  /** 无法确认结果时，通过回收站读取实际记录，不直接重发删除写入。 */
  function inspectRecycleBin(): void {
    if (!isAdmin.value || recycleBusy.value) return
    selected.value = null
    confirmingRecycle.value = false
    navigate('recycle-bin')
  }

  /** 只按已选内容编号移入回收站，成功后立即移除本页旧记录。 */
  async function recycleItem(): Promise<void> {
    if (!isAdmin.value || !selected.value || !confirmingRecycle.value || recycleBusy.value || recycleUncertain.value) return
    const generation: number = sessionGeneration()
    const target: Item = selected.value
    recycleBusy.value = true
    recycleError.value = ''
    try {
      await api<{ ok: true }>(`/items/${target.id}`, 'DELETE')
      if (generation !== sessionGeneration()) return
      // 原路径移动后立即清理列表和继续阅读卡片。
      removeFromCatalog(target.id)
      selected.value = null
      confirmingRecycle.value = false
      notify('文件已移入回收站')
      await nextTick()
      if (generation !== sessionGeneration()) return
      document.getElementById('main-content')?.focus({ preventScroll: true })
      await refreshAfterRecycle()
    } catch (error: unknown) {
      if (!isAbort(error) && generation === sessionGeneration()) {
        recycleUncertain.value = !(error instanceof ApiError) || error.status >= 500 || error.status === 404 ||
          (error.status === 409 && error.message === '操作结果待核对，请刷新系统回收站')
        recycleError.value = recycleUncertain.value ? '移入结果尚未确认，请先在回收站核对。' : errorMessage(error)
      }
    } finally {
      if (generation === sessionGeneration()) recycleBusy.value = false
    }
  }

  /** 将用户标签按中英文逗号分隔后保存。 */
  async function saveTags(): Promise<void> {
    if (!selected.value) return
    const generation: number = sessionGeneration()
    const target: Item = selected.value
    tagsBusy.value = true
    detailError.value = ''
    const tags: string[] = [...new Set(tagsText.value.split(/[,，]/).map((tag: string): string => tag.trim()).filter(Boolean))]
    try {
      await api(`/items/${target.id}/tags`, 'PUT', { tags })
      if (selected.value?.id === target.id) selected.value.tags = tags
      for (const item of [...items.value, ...continuing.value]) if (item.id === target.id) item.tags = tags
      if (view.value === 'albums') albumRefreshKey.value++
      notify('标签已保存')
    } catch (error: unknown) { if (!isAbort(error)) detailError.value = errorMessage(error) }
    finally { if (generation === sessionGeneration()) tagsBusy.value = false }
  }

  /** 从手中条目打开内容，已知失联时及时提示。 */
  async function startReading(item: Item, autoplay: boolean = false, restart: boolean = false): Promise<void> {
    if (item.missing) { notify('源文件暂不可用，请检查媒体挂载并重新扫描'); return }
    await startReadingById(item.id, autoplay, restart)
  }

  /** 重新核对媒体访问权限并进入播放器或阅读器，关闭后恢复原浏览位置。 */
  async function startReadingById(id: number, autoplay: boolean = false, restart: boolean = false): Promise<void> {
    const generation: number = sessionGeneration()
    const origin: ViewName = view.value
    readingController?.abort()
    const request: AbortController = new AbortController()
    const sequence: number = ++readingRequest
    readingController = request
    try {
      const result = await api<{ item: Item }>(`/items/${id}`, 'GET', undefined, request.signal)
      if (request.signal.aborted || sequence !== readingRequest || generation !== sessionGeneration() || origin !== view.value) return
      if (result.item.missing) { notify('源文件暂不可用，请检查媒体挂载并重新扫描'); return }
      if (!reading.value) savedListScroll = window.scrollY
      selected.value = null
      await nextTick()
      if (request.signal.aborted || sequence !== readingRequest || generation !== sessionGeneration() || origin !== view.value || !user.value) return
      readingAutoplay.value = autoplay
      readingComicContinuation.value = undefined
      reading.value = restart && result.item.type === 'comic' ? { ...result.item, progress: null } : result.item
    } catch (error: unknown) {
      if (!request.signal.aborted && sequence === readingRequest && generation === sessionGeneration() && origin === view.value && !isAbort(error)) notify(errorMessage(error))
    }
  }

  /** 阅读器已重新授权目标并保存旧进度，直接交接新章节或分集。 */
  function navigateReading(item: Item, autoplay: boolean = false, comicContinuation?: ComicReadingContinuation): void {
    if (!user.value) return
    if ((reading.value?.type === 'video' && item.type === 'video') || (reading.value?.type === 'comic' && item.type === 'comic')) {
      readingRequest++
      readingController?.abort()
      readingAutoplay.value = autoplay
      readingComicContinuation.value = comicContinuation
      reading.value = item
      seriesRefreshKey.value++
    } else void startReading(item)
  }

  /** 关闭阅读器后更新进度，并恢复原来的浏览位置。 */
  async function stopReading(): Promise<void> {
    const generation: number = sessionGeneration()
    readingRequest++
    readingController?.abort()
    reading.value = null
    readingAutoplay.value = false
    readingComicContinuation.value = undefined
    seriesRefreshKey.value++
    await nextTick()
    if (generation !== sessionGeneration() || !user.value) return
    window.scrollTo({ top: savedListScroll })
    if (view.value === 'albums') albumRefreshKey.value++
    await loadItems(true)
  }

  /** 当前会话结束时取消旧阅读请求并清理详情投影。 */
  function resetActivity(): void {
    selected.value = null
    reading.value = null
    readingRequest++
    readingController?.abort()
    readingAutoplay.value = false
    readingComicContinuation.value = undefined
    albumImageItems.value = []
    albumRefreshKey.value = 0
    tagsText.value = ''
    tagsBusy.value = false
    detailError.value = ''
    conversionBusy.value = false
    conversionMessage.value = ''
    conversionError.value = ''
    confirmingRecycle.value = false
    recycleBusy.value = false
    recycleError.value = ''
    recycleUncertain.value = false
    savedListScroll = 0
  }

  watch(selected, (item: Item | null): void => { if (!item) detailError.value = '' })

  onBeforeUnmount((): void => readingController?.abort())

  return {
    selected, reading, readingAutoplay, readingComicContinuation, imageItems, albumRefreshKey, tagsText,
    tagsBusy, detailError, conversionBusy, conversionMessage, conversionError, confirmingRecycle, recycleBusy, recycleError, recycleUncertain, toggleFavorite,
    openDetails, episodeUpdated, openAlbumItem, albumsChanged, comicMembershipChanged, showRecycleConfirmation,
    cancelRecycleConfirmation, refreshAfterRecycle, inspectRecycleBin, recycleItem, saveTags, convertAVI, startReading,
    startReadingById, navigateReading, stopReading, resetActivity,
  }
}
