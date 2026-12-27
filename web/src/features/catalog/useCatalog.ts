import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import type { Ref } from 'vue'
import { api, errorMessage, isAbort } from '../../utils/api'
import { typeLabels } from '../../utils/format'
import { sessionGeneration } from '../../stores/session'
import type { User } from '../account/types'
import type { ItemPage } from './types'
import type { ComicEntry, ComicEntryPage } from '../comics/types'
import type { Library } from '../library/types'
import type { ViewName } from '../../routers/types'
import type { Item } from '../../types/media'

/** 列表接口与分页控件共同使用的页容量。 */
export const catalogPageSize = 48
/** 首页与阅读页对每个续读书架最多显示六项。 */
const continuingShelfLimit: number = 6

interface CatalogOptions {
  /** 当前登录账号。 */
  user: Readonly<Ref<User | null>>
  /** 当前页面。 */
  view: Readonly<Ref<ViewName>>
  /** 当前页面是否使用目录。 */
  isContentView: Readonly<Ref<boolean>>
  /** 当前账号可见的媒体库。 */
  libraries: Ref<Library[]>
  /** 导航到搜索可用的页面。 */
  navigate: (target: ViewName) => void
}

/** 管理媒体列表、筛选与漫集和剧集浏览状态。 */
export function useCatalog({ user, view, isContentView, libraries, navigate }: CatalogOptions) {
  const search = ref<string>('')
  const debouncedSearch = ref<string>('')
  const sort = ref<string>('recent')
  const libraryFilter = ref<string>('')
  const page = ref<number>(1)
  const items = ref<Item[]>([])
  /** 漫画分类由服务端聚合后返回，普通条目仍持有原Item。 */
  const comicEntries = ref<ComicEntry[]>([])
  /** 同页打开的漫集编号。 */
  const activeComicSeriesId = ref<number | null>(null)
  /** 个人进度和发布事实变化后刷新当前章目录。 */
  const comicRefreshKey = ref<number>(0)
  /** 从作品返回时恢复原漫画列表滚动位置。 */
  let comicListScroll: number = 0
  const continuing = ref<Item[]>([])
  const total = ref<number>(0)
  const loading = ref<boolean>(false)
  const contentError = ref<string>('')

  /** 视频页保留原全部视频视图，剧集浏览在同一导航内切换。 */
  const videoMode = ref<'all' | 'series'>('all')
  /** 原视频资料或观看进度变化时刷新共享剧集视图。 */
  const seriesRefreshKey = ref<number>(0)
  /** 内容详情跳转到剧集时的目标。 */
  const requestedSeriesId = ref<number | null>(null)

  let searchTimer: ReturnType<typeof setTimeout> | undefined
  let contentController: AbortController | null = null

  const filteredLibraries = computed<Library[]>((): Library[] => libraries.value.filter((library: Library): boolean => !(view.value in typeLabels) || library.type === view.value))
  const homeShelves = computed<boolean>((): boolean => view.value === 'home' && !debouncedSearch.value && !libraryFilter.value && page.value === 1 && sort.value === 'recent')

  /** 阅读页分别请求漫画与小说，让其他媒体的记录不会挤走续读内容。 */
  async function readContinuing(target: 'home' | 'reading', signal: AbortSignal): Promise<Item[]> {
    const path: string = `/items?sort=continue&page=1&pageSize=${continuingShelfLimit}`
    const types: readonly ('comic' | 'novel')[] = ['comic', 'novel']
    if (target === 'home') {
      const result: ItemPage = await api<ItemPage>(path, 'GET', undefined, signal)
      return result.items
    }
    const results: ItemPage[] = await Promise.all(types.map((type: 'comic' | 'novel'): Promise<ItemPage> =>
      api<ItemPage>(`${path}&type=${type}`, 'GET', undefined, signal)
    ))
    return results.flatMap((result: ItemPage): Item[] => result.items)
  }

  /** 分页读取索引；取消过期搜索，避免旧请求覆盖新筛选。 */
  async function loadItems(silent: boolean = false): Promise<void> {
    if (!user.value || !isContentView.value) return
    if (view.value === 'comic' && activeComicSeriesId.value !== null) {
      // 漫集目录打开时，只刷新当前目录，避免同时聚合整张漫画列表。
      comicRefreshKey.value++
      return
    }
    contentController?.abort()
    if (view.value === 'video' && videoMode.value === 'series') { loading.value = false; return }
    const controller: AbortController = new AbortController()
    const generation: number = sessionGeneration()
    const target: ViewName = view.value
    const showHomeShelves: boolean = homeShelves.value
    contentController = controller
    // 首次进入或切换页面时，避免短暂展示上个页面的继续记录。
    if (!silent) continuing.value = []
    if (!silent) loading.value = true
    contentError.value = ''
    const query: URLSearchParams = new URLSearchParams({ page: String(page.value), pageSize: String(catalogPageSize), sort: sort.value })
    if (view.value in typeLabels) query.set('type', view.value)
    if (view.value === 'favorites') query.set('favorite', 'true')
    if (debouncedSearch.value) query.set('q', debouncedSearch.value)
    if (libraryFilter.value) query.set('libraryId', libraryFilter.value)
    try {
      if (target === 'reading') {
        const progressItems: Item[] = await readContinuing(target, controller.signal)
        if (controller.signal.aborted || generation !== sessionGeneration() || contentController !== controller || view.value !== target) return
        continuing.value = progressItems
        items.value = []
        total.value = progressItems.length
        return
      }
      if (target === 'comic') {
        query.delete('type')
        const result: ComicEntryPage = await api<ComicEntryPage>(`/comic-entries?${query}`, 'GET', undefined, controller.signal)
        if (controller.signal.aborted || generation !== sessionGeneration() || contentController !== controller) return
        if (page.value > 1 && (page.value - 1) * catalogPageSize >= result.total) { page.value = Math.max(1, Math.ceil(result.total / catalogPageSize)); return }
        comicEntries.value = result.entries
        items.value = result.entries.flatMap((entry: ComicEntry): Item[] => entry.kind === 'item' ? [entry.item] : [])
        total.value = result.total
      } else {
        const result: ItemPage = await api<ItemPage>(`/items?${query}`, 'GET', undefined, controller.signal)
        if (controller.signal.aborted || generation !== sessionGeneration() || contentController !== controller) return
        items.value = result.items
        total.value = result.total
      }
      if (!showHomeShelves) return
      const progressItems: Item[] = await readContinuing('home', controller.signal)
      if (controller.signal.aborted || generation !== sessionGeneration() || contentController !== controller || !homeShelves.value) return
      continuing.value = progressItems
    } catch (error: unknown) { if (!isAbort(error) && generation === sessionGeneration() && contentController === controller) contentError.value = errorMessage(error) }
    finally { if (contentController === controller) loading.value = false }
  }

  /** 翻到内容列表相邻页，并把焦点所在区域恢复到列表顶部。 */
  function changePage(delta: number): void {
    page.value += delta
    window.scrollTo({ top: 0 })
  }

  /** 从原视频详情进入同一导航内的完整剧集，不叠加原生弹窗。 */
  function openVideoSeries(seriesId: number): void {
    navigate('video')
    videoMode.value = 'series'
    requestedSeriesId.value = seriesId
  }

  /** 从列表或下载任务进入同一漫画页面的作品目录。 */
  async function openComicSeries(id: number): Promise<void> {
    const generation: number = sessionGeneration()
    if (view.value !== 'comic') { navigate('comic'); await nextTick() }
    if (!user.value || generation !== sessionGeneration()) return
    comicListScroll = window.scrollY
    contentController?.abort()
    activeComicSeriesId.value = id
    window.scrollTo({ top: 0 })
  }

  /** 先恢复原列表和滚动位置，再后台刷新当前页。 */
  async function backToComics(): Promise<void> {
    const generation: number = sessionGeneration()
    activeComicSeriesId.value = null
    await nextTick()
    if (generation !== sessionGeneration() || !user.value || view.value !== 'comic' || activeComicSeriesId.value !== null) return
    window.scrollTo({ top: comicListScroll })
    void loadItems(comicEntries.value.length > 0)
  }

  /** 已确定内容离开原目录时立即清理页面投影。 */
  function removeFromCatalog(id: number): void {
    contentController?.abort()
    if (items.value.some((item: Item): boolean => item.id === id)) {
      items.value = items.value.filter((item: Item): boolean => item.id !== id)
      // 漫画页使用混合条目投影，普通漫画卡片也要立即移除。
      comicEntries.value = comicEntries.value.filter((entry: ComicEntry): boolean => entry.kind === 'series' || entry.item.id !== id)
      total.value = Math.max(0, total.value - 1)
      page.value = Math.min(page.value, Math.max(1, Math.ceil(total.value / catalogPageSize)))
    }
    continuing.value = continuing.value.filter((item: Item): boolean => item.id !== id)
  }

  /** 清理切换页面时不再适用的分类筛选。 */
  function resetFilters(): void {
    page.value = 1
    libraryFilter.value = ''
  }

  /** 清理全部会话私有的目录状态与待处理请求。 */
  function resetCatalog(): void {
    items.value = []
    comicEntries.value = []
    activeComicSeriesId.value = null
    comicRefreshKey.value = 0
    comicListScroll = 0
    continuing.value = []
    videoMode.value = 'all'
    requestedSeriesId.value = null
    seriesRefreshKey.value = 0
    total.value = 0
    contentError.value = ''
    loading.value = false
    search.value = ''
    debouncedSearch.value = ''
    sort.value = 'recent'
    resetFilters()
    clearTimeout(searchTimer)
    contentController?.abort()
    contentController = null
  }

  watch(search, (value: string): void => {
    clearTimeout(searchTimer)
    searchTimer = setTimeout((): void => {
      const term: string = value.trim()
      if (term && (!isContentView.value || view.value === 'reading')) navigate('home')
      debouncedSearch.value = term
      page.value = 1
    }, 300)
  })
  watch([view, debouncedSearch, sort, libraryFilter], (): void => { activeComicSeriesId.value = null })

  onBeforeUnmount((): void => {
    clearTimeout(searchTimer)
    contentController?.abort()
  })

  return {
    search, debouncedSearch, sort, libraryFilter, page, items, comicEntries, activeComicSeriesId, comicRefreshKey,
    continuing, total, loading, contentError, videoMode, seriesRefreshKey, requestedSeriesId, filteredLibraries,
    homeShelves, loadItems, changePage, openVideoSeries, openComicSeries, backToComics, removeFromCatalog,
    resetFilters, resetCatalog,
  }
}
