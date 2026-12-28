import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useAccountSession } from '../../stores/useAccountSession'
import { useCatalog } from '../catalog/useCatalog'
import { useMediaActivity } from '../catalog/useMediaActivity'
import { useLibraryWorkspace } from '../library/useLibraryWorkspace'
import { descriptions, viewLabel } from '../../routers/navigation'
import { useWorkspaceRouter } from '../../routers/useWorkspaceRouter'
import { resetOriginalDownload } from '../original-download/original-download'
import { sessionGeneration } from '../../stores/session'
import type { Library } from '../library/types'
import type { UploadType } from '../uploads/uploads'
import { contentTaskNeedsSelection } from '../content-tasks/content-tasks'
import type { ContentTask, ContentTaskPhase } from '../content-tasks/content-tasks'

/** 连接各业务模块的页面状态、过滤条件和全局交互。 */
export function useWorkspace() {
  const libraries = ref<Library[]>([])
  const toast = ref<string>('')
  let toastTimer: ReturnType<typeof setTimeout> | undefined
  const theme = ref<'dark' | 'light'>(
    localStorage.getItem('theme') === 'light'
      ? 'light'
      : localStorage.getItem('theme') === 'dark'
        ? 'dark'
        : matchMedia('(prefers-color-scheme: dark)').matches
          ? 'dark'
          : 'light'
  )

  const {
    status, user, starting, startupError, username, password, passwordConfirm, authBusy, authError, boot,
    authenticate, logout, accountRequiresLogin,
  } = useAccountSession({ initialize: initializeLibrary, resetWorkspace, notify })
  const {
    view, isAdmin, isContentView, requestedDownloadId, requestedDownloadMode, requestedCollectionTaskId, requestedCollectionItems, requestedSourceId,
    requestedMappingId, showMoreNavigation, navigate, enforcePermissions, openCollectionDownload, openCollectionTask, openAttentionAction,
    resetNavigation,
  } = useWorkspaceRouter(user, resetPageFilters)
  const {
    search, debouncedSearch, sort, libraryFilter, page, items, comicEntries, activeComicSeriesId, comicRefreshKey,
    continuing, total, loading, contentError, videoMode, seriesRefreshKey, requestedSeriesId, filteredLibraries,
    homeShelves, loadItems, changePage, openVideoSeries, openComicSeries, backToComics, removeFromCatalog,
    resetFilters, resetCatalog,
  } = useCatalog({ user, view, isContentView, libraries, navigate })
  const {
    jobs, settings, stats, metadataError, showLibraryDialog, deleting, actionBusy, activeJobs, refreshMetadata,
    libraryCreated, scanLibrary, deleteLibrary, jobAction, loadSettings, startJobPolling, resetLibrary,
  } = useLibraryWorkspace({ user, libraries, isAdmin, notify, refreshCatalog, contentError })
  const {
    selected, reading, readingAutoplay, readingComicContinuation, imageItems, albumRefreshKey, tagsText, tagsBusy,
    detailError, conversionBusy, conversionMessage, conversionError, confirmingRecycle, recycleBusy, recycleError, recycleUncertain, toggleFavorite, openDetails,
    episodeUpdated, openAlbumItem, albumsChanged, comicMembershipChanged, showRecycleConfirmation,
    cancelRecycleConfirmation, refreshAfterRecycle, inspectRecycleBin, recycleItem, saveTags, convertAVI, startReading, startReadingById,
    navigateReading, stopReading, resetActivity,
  } = useMediaActivity({
    user,
    isAdmin,
    view,
    items,
    continuing,
    seriesRefreshKey,
    loadItems,
    refreshMetadata,
    removeFromCatalog,
    navigate,
    notify,
  })

  /** 管理员首次打开时挂载队列，之后关闭面板仍保留当前队列。 */
  const uploadLoaded = ref<boolean>(false)
  /** 本地上传原生面板显示状态。 */
  const showUploads = ref<boolean>(false)
  /** 从原任务详情返回时保留内容任务的分组选择。 */
  const contentTaskPhase = ref<ContentTaskPhase>('active')
  /** 当前四类页面作为上传类型提示，媒体库页默认视频。 */
  const uploadType = computed<UploadType>(
    (): UploadType => (['video', 'comic', 'novel', 'image'].includes(view.value) ? (view.value as UploadType) : 'video')
  )
  const pageTitle = computed<string>((): string =>
    view.value === 'home' ? (debouncedSearch.value ? '搜索你的内容' : '欢迎回到栖库') : viewLabel(view.value)
  )
  const pageDescription = computed<string>((): string => descriptions[view.value])

  /** 路由切换后清除上个分类的筛选。 */
  function resetPageFilters(): void {
    resetFilters()
  }

  /** 为页面反馈保留一个统一的消息计时器。 */
  function notify(message: string): void {
    toast.value = message
    clearTimeout(toastTimer)
    toastTimer = setTimeout((): void => {
      toast.value = ''
    }, 4500)
  }

  /** 登录后加载当前页面所需数据并开启索引轮询。 */
  async function initializeLibrary(): Promise<void> {
    const generation: number = sessionGeneration()
    enforcePermissions()
    await refreshMetadata()
    if (generation !== sessionGeneration() || !user.value) return
    if (view.value === 'settings') await loadSettings()
    else await loadItems()
    startJobPolling()
  }

  /** 增量轮询时保留正在阅读或编辑的页面投影。 */
  async function refreshCatalog(background: boolean): Promise<void> {
    if (background && (reading.value || selected.value)) return
    await loadItems(background)
  }

  /** 在退出或会话过期后清空各业务模块的私有状态。 */
  function resetWorkspace(): void {
    showUploads.value = false
    uploadLoaded.value = false
    contentTaskPhase.value = 'active'
    resetActivity()
    resetLibrary()
    resetCatalog()
    resetNavigation()
    clearTimeout(toastTimer)
    toast.value = ''
  }

  /** 打开剧集前关闭原媒体详情。 */
  function showVideoSeries(id: number): void {
    selected.value = null
    openVideoSeries(id)
  }

  /** 打开漫集前关闭原媒体详情。 */
  function showComicSeries(id: number): void {
    selected.value = null
    void openComicSeries(id)
  }

  /** 刷新管理页面的配置或索引摘要。 */
  function refreshView(): void {
    if (view.value === 'settings') void loadSettings()
    else void refreshMetadata()
  }

  /** 重试当前页面失败的请求。 */
  function retryView(): void {
    if (isContentView.value) void loadItems()
    else refreshView()
  }

  /** 清空搜索词和媒体库筛选。 */
  function clearFilters(): void {
    search.value = ''
    libraryFilter.value = ''
  }

  /** 收集页面成功定位目标后清空本次定位参数。 */
  function clearCollectionTarget(): void {
    requestedCollectionTaskId.value = ''
    requestedCollectionItems.value = false
    requestedSourceId.value = ''
  }

  /** 聚合只读取状态，打开结果及执行恢复仍使用原业务路径。 */
  function openContentTask(task: ContentTask, phase: ContentTaskPhase): void {
    if (!isAdmin.value) return
    if (phase === 'ready' && task.openItemId) {
      void startReadingById(task.openItemId, task.contentType === 'video' || task.contentType === 'music')
      return
    }
    if (task.kind === 'download') {
      openCollectionDownload(task.id, phase === 'ready' ? 'items' : contentTaskNeedsSelection(task) ? 'selection' : 'details')
      return
    }
    openCollectionTask(task.id, phase === 'ready')
  }

  /** 关闭上传面板并跳到可编辑上传能力的设置页。 */
  function openUploadSettings(): void {
    showUploads.value = false
    navigate('capabilities')
  }

  /** 打开统一队列，已有传输不因面板关闭或页面导航被重新创建。 */
  function openUploads(): void {
    uploadLoaded.value = true
    showUploads.value = true
  }

  /** 实际入库后刷新原有列表和媒体库统计。 */
  async function refreshAfterUpload(): Promise<void> {
    const generation: number = sessionGeneration()
    await refreshMetadata()
    seriesRefreshKey.value++
    if (generation === sessionGeneration() && user.value && isContentView.value) await loadItems(true)
  }

  /** 从上传结果返回原媒体库列表，继续使用已有详情与阅读流程。 */
  function openUploadedLibrary(kind: UploadType, libraryId: number): void {
    showUploads.value = false
    search.value = ''
    debouncedSearch.value = ''
    navigate(kind)
    libraryFilter.value = String(libraryId)
    void refreshAfterUpload()
  }

  /** 保存主题选择，明暗使用同一套语义颜色令牌。 */
  function toggleTheme(): void {
    theme.value = theme.value === 'dark' ? 'light' : 'dark'
    localStorage.setItem('theme', theme.value)
  }

  watch(
    theme,
    (value: string): void => {
      document.documentElement.dataset.theme = value
    },
    { immediate: true }
  )
  watch([view, debouncedSearch, sort, libraryFilter, page, videoMode], (): void => {
    // 恢复 URL 时会话可能仍在启动读取中，登录后统一由初始化入口加载私有数据。
    if (!user.value) return
    contentError.value = ''
    if (view.value === 'settings') void loadSettings()
    else if (isContentView.value) void loadItems()
    else void refreshMetadata()
  })
  onMounted((): void => {
    window.addEventListener('session-changing', resetOriginalDownload)
    window.addEventListener('pagehide', resetOriginalDownload)
    window.addEventListener('upload-imported', refreshAfterUpload)
  })
  onBeforeUnmount((): void => {
    resetOriginalDownload()
    clearTimeout(toastTimer)
    window.removeEventListener('session-changing', resetOriginalDownload)
    window.removeEventListener('pagehide', resetOriginalDownload)
    window.removeEventListener('upload-imported', refreshAfterUpload)
  })

  return {
    status, user, starting, startupError, username, password, passwordConfirm, authBusy, authError, boot,
    authenticate, logout, accountRequiresLogin, view, isAdmin, isContentView, requestedDownloadId, requestedDownloadMode, requestedCollectionTaskId, requestedCollectionItems,
    requestedSourceId, requestedMappingId, showMoreNavigation, navigate, openCollectionDownload, openAttentionAction,
    contentTaskPhase, openContentTask,
    search, debouncedSearch, sort, libraryFilter, page, items, comicEntries, activeComicSeriesId, comicRefreshKey, continuing,
    total, loading, contentError, videoMode, seriesRefreshKey, requestedSeriesId, filteredLibraries, homeShelves, changePage,
    backToComics, libraries, jobs, settings, stats, metadataError, showLibraryDialog, deleting, actionBusy, activeJobs,
    refreshMetadata, libraryCreated, scanLibrary, deleteLibrary, jobAction, selected, reading, readingAutoplay,
    readingComicContinuation, imageItems, albumRefreshKey, tagsText, tagsBusy, detailError, conversionBusy, conversionMessage,
    conversionError, confirmingRecycle, recycleBusy, recycleError, recycleUncertain, toggleFavorite, openDetails, episodeUpdated, openAlbumItem, albumsChanged,
    comicMembershipChanged, showRecycleConfirmation, cancelRecycleConfirmation, refreshAfterRecycle, inspectRecycleBin,
    recycleItem, saveTags, convertAVI, startReading, navigateReading, stopReading, uploadLoaded, showUploads, uploadType, pageTitle,
    pageDescription, toast, theme, showVideoSeries, showComicSeries, refreshView, retryView, openUploads, openUploadedLibrary,
    toggleTheme, clearFilters, clearCollectionTarget, openUploadSettings,
  }
}
