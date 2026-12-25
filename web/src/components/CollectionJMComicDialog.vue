<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { api, ApiError, createRequestId, isAbort } from '../api'
import { collectionTime } from '../collection'
import { downloadLimit, useDownloadLimits } from '../download-limits'
import type { CollectionCapabilities, CollectionJMComicChapter, CollectionJMComicCover, CollectionJMComicItem, CollectionJMComicOrder, CollectionJMComicPage, CollectionJMComicTime, CollectionPreview, CollectionSource, CollectionTask, Library } from '../types'
import CollectionJMComicCoverPanel from './CollectionJMComicCover.vue'
import CollectionTargetFields from './CollectionTargetFields.vue'
import DialogShell from './DialogShell.vue'
import Icon from './Icon.vue'

/** 漫画入口只使用已保存来源与现有媒体库。 */
interface Props {
  /** 来源快照。 */ sources: CollectionSource[]
  /** 现有媒体库。 */ libraries: Library[]
  /** 实际执行端能力。 */ capabilities: CollectionCapabilities | null
  /** 优先选择的来源。 */ initialSourceId?: string
  /** 从任务详情带入的漫画编号，仅预填，不自动开始获取。 */ initialAlbumId?: string
}
/** 结果不确定时保留原始提交体，避免重复下载。 */
interface TaskInput {
  /** 持久幂等编号。 */ requestId: string
  /** 已确认预览。 */ previewId: string
  /** 固定漫画分类。 */ contentType: 'comic'
  /** 是否创建独立媒体库。 */ createLibrary: boolean
  /** 现有目标库。 */ libraryId: number
}
/** 同一搜索条件下跨页保留的有界漫画选择，不保存账号业务缓存。 */
interface SearchSelection {
  /** 用于去重并生成全本预览的规范漫画编号。 */ albumId: string
  /** 仅用于已选摘要展示，最终下载标题以服务端预览为准。 */ title: string
}
/** 批量条目独立保存预览、提交身份和实际受理结果。 */
interface BatchRow {
  /** 规范漫画编号。 */ albumId: string
  /** 当前绑定的全本预览。 */ preview: CollectionPreview | null
  /** 全本预览读取时的来源代次，冻结任务保留旧预览也不能继续读取封面。 */ previewGeneration: number
  /** 当前条目的处理状态。 */ state: 'waiting' | 'previewing' | 'ready' | 'preview_failed' | 'submitting' | 'submitted' | 'submit_failed' | 'existing'
  /** 此条目的安全错误说明。 */ error: string
  /** 首次提交后冻结的完整请求体。 */ input: TaskInput | null
  /** 已经确认受理的持久任务。 */ task: CollectionTask | null
  /** 明确重复资源对应的原任务编号，读取失败仍保留。 */ existingTaskId: string
}
/** 弹窗只保留一张展开的封面，不写入预览和任务对象。 */
interface OpenCover {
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
const props = defineProps<Props>()
/** 搜索与批次数量读取当前执行端设置，模板不再固定旧上限。 */
const downloadLimits = useDownloadLimits((): CollectionCapabilities | null => props.capabilities)
const collectionBatchLimit = computed<number>((): number => downloadLimit(downloadLimits.value, 'batchItems'))
const keywordLimit = computed<number>((): number => downloadLimit(downloadLimits.value, 'keywordCharacters'))
const searchPageLimit = computed<number>((): number => downloadLimit(downloadLimits.value, 'searchPages'))
const emit = defineEmits<{ close: []; created: [task: CollectionTask]; 'open-task': [task: CollectionTask] }>()
const sources = computed<CollectionSource[]>((): CollectionSource[] => props.sources.filter((source: CollectionSource): boolean => source.kind === 'jmcomic'))
const sourceId = ref<string>(props.initialSourceId || sources.value.find((source: CollectionSource): boolean => source.enabled)?.id || '')
/** 来源刷新后仍需确认所选来源存在且启用，不能只信任旧编号。 */
const selectedSource = computed<CollectionSource | undefined>((): CollectionSource | undefined => sources.value.find((source: CollectionSource): boolean => source.id === sourceId.value))
const mode = ref<'single' | 'batch'>('single')
const query = ref<string>('')
const orderBy = ref<CollectionJMComicOrder>('mr')
const time = ref<CollectionJMComicTime>('a')
const result = ref<CollectionJMComicPage | null>(null)
/** 当前搜索跨页选择，最多沿用统一批次上限，不在设备存储中持久化。 */
const searchSelection = ref<SearchSelection[]>([])
const searchError = ref<string>('')
const searching = ref<boolean>(false)
const pendingPage = ref<number | null>(null)
const pageDraft = ref<string>('')
const pageError = ref<string>('')
const invalidPageDraft = ref<boolean>(false)
const albumId = ref<string>(props.initialAlbumId || '')
const preview = ref<CollectionPreview | null>(null)
const singlePreviewGeneration = ref<number>(-1)
const cover = ref<OpenCover | null>(null)
const chapterIds = ref<string[]>([])
/** 用户显式改动选章后，预览才绑定选章范围。普通刷新重新检查完整目录。 */
const manualChapterSelection = ref<boolean>(false)
const batchText = ref<string>('')
const rows = ref<BatchRow[]>([])
const busy = ref<boolean>(false)
const error = ref<string>('')
const preferenceLoading = ref<boolean>(false)
const createLibrary = ref<boolean>(true)
const libraryId = ref<number>(0)
const input = ref<TaskInput | null>(null)
const existingTaskId = ref<string>('')
const now = ref<number>(Date.now())
const controller: AbortController = new AbortController()
let searchController: AbortController | null = null
let coverController: AbortController | null = null
let coverExpiryTimer: ReturnType<typeof setTimeout> | null = null
/** 来源修订隔离预览响应，不改变已冻结任务的请求身份。 */
const previewGeneration = ref<number>(0)
const locked = computed<boolean>((): boolean => input.value !== null || rows.value.some((row: BatchRow): boolean => row.input !== null))
/** 每秒只更新预览失效判断，关闭弹窗时释放计时器。 */
const expiryTimer: ReturnType<typeof setInterval> = setInterval((): void => { now.value = Date.now() }, 1000)
const expired = computed<boolean>((): boolean => !!preview.value && previewExpired(preview.value))
const chapterSelectionChanged = computed<boolean>((): boolean => !!preview.value?.jmcomic && JSON.stringify(orderedChapterIds()) !== JSON.stringify(preview.value.jmcomic.selectedChapterIds))
const noChapters = computed<boolean>((): boolean => !!preview.value?.jmcomic && chapterIds.value.length === 0)
const noNewChapters = computed<boolean>((): boolean => !!preview.value?.jmcomicIncremental?.noNewChapters)
const targetMissing = computed<boolean>((): boolean => !createLibrary.value && !libraryId.value)
const targetID = computed<number>((): number => createLibrary.value ? 0 : libraryId.value)
const excludedChapters = computed<Set<string>>((): Set<string> => new Set(preview.value?.jmcomicIncremental?.excludedChapterIds))
const pendingChapters = computed<Set<string>>((): Set<string> => new Set(preview.value?.jmcomicIncremental?.pendingChapterIds))
const batchSubmittable = computed<BatchRow[]>((): BatchRow[] => rows.value.filter(canSubmitRow))
const batchSubmitted = computed<number>((): number => rows.value.filter((row: BatchRow): boolean => row.state === 'submitted').length)
const batchExisting = computed<number>((): number => rows.value.filter((row: BatchRow): boolean => row.state === 'existing').length)
/** 搜索选择按漫画编号去重，翻页后使用同一集合恢复复选状态。 */
const selectedSearchIds = computed<Set<string>>((): Set<string> => new Set<string>(searchSelection.value.map((item: SearchSelection): string => item.albumId)))
/** 当前页尚未勾选的不同漫画，不将重复搜索条目重复加入批次。 */
const unselectedPageItems = computed<CollectionJMComicItem[]>((): CollectionJMComicItem[] => [...new Map<string, CollectionJMComicItem>((result.value?.items || []).filter((item: CollectionJMComicItem): boolean => !selectedSearchIds.value.has(item.albumId)).map((item: CollectionJMComicItem): [string, CollectionJMComicItem] => [item.albumId, item])).values()])
/** 整页选择必须全部容纳，禁止静默只勾选前几本。 */
const pageSelectionOverLimit = computed<boolean>((): boolean => searchSelection.value.length + unselectedPageItems.value.length > collectionBatchLimit.value)
const unavailableReason = computed<string>((): string => {
  if (!sourceId.value) return '还没有启用的 JMComic 来源，请先添加或启用漫画来源。'
  if (!selectedSource.value) return '原 JMComic 来源已不存在，请选择一个可用来源后重新预览。'
  if (!selectedSource.value.enabled) return '原 JMComic 来源已停用，请先启用该来源后重新预览。'
  if (!props.capabilities) return '平台能力尚未读取成功，请关闭弹窗并刷新状态。'
  if (!props.capabilities.workerReady) return props.capabilities.workerReason || '获取执行端尚未连接。'
  const capability = props.capabilities.capabilities.find((entry): boolean => entry.kind === 'jmcomic')
  return capability?.available ? '' : capability?.reason || '执行端尚未启用或安装 JMComic 插件，请按部署文档配置后重启执行端。'
})

/** 只使用服务端明确提供的总页数；不得根据结果数或最后一页条目反推。 */
const knownPageCount = computed<number | undefined>((): number | undefined => {
  const count: number | undefined = result.value?.totalPages
  return count !== undefined && Number.isSafeInteger(count) && count > 0 ? count : undefined
})
const pageJumpLimit = computed<number>((): number => Math.min(searchPageLimit.value, knownPageCount.value ?? searchPageLimit.value))
const paginationBlocked = computed<boolean>((): boolean => busy.value || locked.value || searching.value || !!unavailableReason.value)
const canGoPrevious = computed<boolean>((): boolean => !!result.value && !paginationBlocked.value && result.value.page > 1 && result.value.page - 1 <= pageJumpLimit.value)
const canGoNext = computed<boolean>((): boolean => !!result.value?.hasNext && !paginationBlocked.value && result.value.page < pageJumpLimit.value)
/** 展开状态绑定当前模式、具体预览和来源代次。 */
const coverPreview = computed<CollectionPreview | null>((): CollectionPreview | null => {
  const id: string | undefined = cover.value?.previewId
  if (!id) return null
  if (mode.value === 'single') {
    return preview.value?.id === id && canViewCover(preview.value, singlePreviewGeneration.value) ? preview.value : null
  }
  const row: BatchRow | undefined = rows.value.find((entry: BatchRow): boolean => entry.preview?.id === id)
  return row && row.state !== 'previewing' && canViewCover(row.preview, row.previewGeneration) ? row.preview : null
})

/** 停止旧查询并隔离迟到响应，保留用户已经读取的结果。 */
function stopSearch(): void {
  searchController?.abort()
  searchController = null
  searching.value = false
  pendingPage.value = null
}
/** 编辑页码或发起新请求时清除旧的分页反馈。 */
function clearPageFeedback(): void {
  pageError.value = ''
  invalidPageDraft.value = false
}
/** 主动清除当前结果与分页草稿；跨页勾选由查询条件单独管理。 */
function clearSearch(): void {
  clearSearchCover()
  stopSearch()
  result.value = null
  searchError.value = ''
  pageDraft.value = ''
  clearPageFeedback()
}
/** 关键词、筛选或来源改变时同时清空跨页选择，隔离旧查询意图。 */
function invalidateSearch(): void {
  clearSearch()
  searchSelection.value = []
}
/** 勾选或取消一本搜索漫画，达到统一批次上限后仍允许取消。 */
function toggleSearchAlbum(item: CollectionJMComicItem, event: Event): void {
  if (busy.value || locked.value || searching.value || unavailableReason.value) return
  const checkbox: HTMLInputElement = event.target as HTMLInputElement
  if (!checkbox.checked) { removeSearchAlbum(item.albumId); return }
  if (selectedSearchIds.value.has(item.albumId)) return
  if (searchSelection.value.length >= collectionBatchLimit.value) { checkbox.checked = false; return }
  searchSelection.value = [...searchSelection.value, { albumId: item.albumId, title: item.title }]
}
/** 跨页摘要提供单本取消，不必返回该漫画所在页。 */
function removeSearchAlbum(id: string): void {
  if (busy.value || locked.value || searching.value || unavailableReason.value) return
  searchSelection.value = searchSelection.value.filter((item: SearchSelection): boolean => item.albumId !== id)
}
/** 清空当前搜索勾选，不改变关键词、当前页或单本预览。 */
function clearSearchSelection(): void {
  if (busy.value || locked.value || searching.value || unavailableReason.value) return
  searchSelection.value = []
}
/** 一次勾选当前页全部剩余条目，超出名额时保持原选择。 */
function selectSearchPage(): void {
  if (busy.value || locked.value || searching.value || unavailableReason.value || pageSelectionOverLimit.value) return
  searchSelection.value = [...searchSelection.value, ...unselectedPageItems.value.map((item: CollectionJMComicItem): SearchSelection => ({ albumId: item.albumId, title: item.title }))]
}
/** 将已选编号送入现有全本批次；这里只预览，仍需单独确认下载。 */
async function previewSearchSelection(): Promise<void> {
  if (busy.value || locked.value || searching.value || unavailableReason.value || !searchSelection.value.length) return
  if (searchSelection.value.length > collectionBatchLimit.value) { searchError.value = `当前批次上限为${collectionBatchLimit.value}本，请先取消部分选择。`; return }
  // 仅传递漫画编号，沿用批次预览、目标选择和逐本冻结提交协议。
  batchText.value = searchSelection.value.map((item: SearchSelection): string => item.albumId).join('\n')
  mode.value = 'batch'
  console.info('已将搜索选择带入漫画批量预览', { count: searchSelection.value.length })
  await previewBatch()
}
/** 保留服务端中文错误，为浏览器网络或解码异常提供本入口的中文恢复提示。 */
function comicErrorMessage(failure: unknown): string {
  return failure instanceof ApiError ? failure.message : '网络连接中断或响应未能读取，请检查连接后重试。'
}
/** 按本地时钟禁用已失效的新提交，不改变未知提交的重试身份。 */
function previewExpired(value: CollectionPreview, clock: number = now.value): boolean {
  const expiresAt: number = Date.parse(value.expiresAt)
  return !Number.isFinite(expiresAt) || expiresAt <= clock
}
/** 只有当前来源代次、仍有效的固定漫画预览可以查看封面。 */
function canViewCover(value: CollectionPreview | null, generation: number): boolean {
  return !!value?.jmcomic && value.sourceId === sourceId.value && generation === previewGeneration.value && !unavailableReason.value && !previewExpired(value)
}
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
  if (wasOpen || (candidate && previewExpired(candidate, Date.now()))) return
  cover.value = { panelId, endpoint, previewId: candidate?.id, loading: false, imageSrc: '', error: '' }
  if (candidate) {
    if (coverPreview.value !== candidate) { clearCover(); return }
    coverExpiryTimer = setTimeout((): void => {
      clearCover()
      now.value = Date.now()
    }, Date.parse(candidate.expiresAt) - Date.now())
  }
  void readCover()
}
/** 结果行凭当前来源和漫画编号直接读取封面，不生成下载预览。 */
function toggleSearchCover(item: CollectionJMComicItem, panelId: string): void {
  if (searching.value || unavailableReason.value) return
  toggleCover(panelId, `/collection/sources/${encodeURIComponent(sourceId.value)}/jmcomic/covers/${encodeURIComponent(item.albumId)}`)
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
  if (current.previewId && (!candidate || previewExpired(candidate, Date.now()))) return
  const request: AbortController = new AbortController()
  coverController = request
  current.loading = true
  current.error = ''
  try {
    const response = await api<CollectionJMComicCover>(current.endpoint, 'GET', undefined, request.signal)
    // 浏览器可能在取消后收到迟到响应；再核对身份及实际时间，避免显示旧图片。
    if (coverController !== request || (candidate && (coverPreview.value !== candidate || previewExpired(candidate, Date.now())))) return
    current.imageSrc = coverImageSource(response?.jpeg)
    console.info('漫画封面已读取')
  } catch (failure: unknown) {
    if (coverController !== request || (candidate && (coverPreview.value !== candidate || previewExpired(candidate, Date.now()))) || isAbort(failure)) return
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
/** 预览只允许当前来源修订的响应修改界面，关闭后同样丢弃结果。 */
function currentPreviewGeneration(generation: number): boolean { return !controller.signal.aborted && generation === previewGeneration.value }
/** 按服务端目录顺序规范选择，忽略用户点击先后。 */
function orderedChapterIds(): string[] {
  const selected: Set<string> = new Set<string>(chapterIds.value)
  return preview.value?.jmcomic?.chapters.filter((chapter: CollectionJMComicChapter): boolean => selected.has(chapter.id)).map((chapter: CollectionJMComicChapter): string => chapter.id) || []
}
/** 改变漫画编号时旧预览不能再被确认。 */
function invalidatePreview(): void { if (!locked.value) { preview.value = null; chapterIds.value = []; manualChapterSelection.value = false; error.value = '' } }
/** 模式切换只停止旧查询，已确认结果留在各自面板中。 */
function changeMode(value: 'single' | 'batch'): void { if (!busy.value && !locked.value) { mode.value = value; stopSearch(); error.value = '' } }
/** 全选与清空仅修改待确认选择，必须重新生成预览。 */
function chooseChapters(all: boolean): void {
  if (busy.value || locked.value) return
  manualChapterSelection.value = !all
  chapterIds.value = all ? preview.value?.jmcomic?.chapters.filter((chapter: CollectionJMComicChapter): boolean => !excludedChapters.value.has(chapter.id)).map((chapter: CollectionJMComicChapter): string => chapter.id) || [] : []
}
/** 上一页和下一页共用跳转边界，分页请求期间不重复提交。 */
function turnSearchPage(offset: -1 | 1): void {
  const current: CollectionJMComicPage | null = result.value
  if (!current || !(offset === -1 ? canGoPrevious.value : canGoNext.value)) return
  void search(current.page + offset, true)
}
/** 使用原始文本拒绝负数、小数、指数及其他非正整数格式。 */
function jumpSearchPage(): void {
  if (paginationBlocked.value || !result.value) return
  const text: string = pageDraft.value
  const page: number = Number(text)
  if (!text || /[^0-9]/.test(text) || !Number.isSafeInteger(page) || page < 1 || page > pageJumpLimit.value) {
    invalidPageDraft.value = true
    pageError.value = `请输入 1–${pageJumpLimit.value} 之间的正整数页码。`
    return
  }
  void search(page, true)
}
/** 查询一页，只在有效响应成功后替换现有结果与页码。 */
async function search(page: number = 1, paged: boolean = false): Promise<void> {
  if (busy.value || locked.value || unavailableReason.value || (paged && searching.value)) return
  const value: string = query.value.trim()
  if (!value || Array.from(value).length > keywordLimit.value || /[\u0000-\u001f\u007f-\u009f]/.test(value)) { searchError.value = `请输入 1–${keywordLimit.value} 个字符的关键词或漫画编号。`; return }
  const limit: number = paged ? pageJumpLimit.value : searchPageLimit.value
  if (!Number.isSafeInteger(page) || page < 1 || page > limit) { searchError.value = `搜索页码必须为1–${limit}的整数。`; return }
  // 先取消旧结果的封面请求，避免翻页和封面同时占用查询资源。
  clearSearchCover()
  stopSearch()
  clearPageFeedback()
  searchError.value = ''
  const request: AbortController = new AbortController()
  searchController = request
  searching.value = true
  pendingPage.value = paged ? page : null
  try {
    const response = await api<CollectionJMComicPage>(`/collection/sources/${encodeURIComponent(sourceId.value)}/jmcomic/search`, 'POST', { query: value, page, orderBy: orderBy.value, time: time.value }, request.signal)
    if (request.signal.aborted || searchController !== request) return
    // 旧版执行端可能不报告总页数；空页或被上游改写的页码不覆盖已有结果。
    if (paged && (response.page !== page || !response.items.length)) {
      pageError.value = `第 ${page} 页没有可用结果，已保留当前页。请换一个页码或重试。`
      return
    }
    result.value = response
    pageDraft.value = String(response.page)
    if (paged) console.info('漫画搜索已切换结果页', { page })
  } catch (failure: unknown) {
    if (!request.signal.aborted && searchController === request && !isAbort(failure)) {
      if (paged) {
        pageError.value = `无法读取第 ${page} 页。${comicErrorMessage(failure)}`
        console.warn('漫画搜索翻页失败，保留当前结果')
      } else searchError.value = comicErrorMessage(failure)
    }
  } finally {
    if (searchController === request) { searchController = null; searching.value = false; pendingPage.value = null }
  }
}
/** 点击结果仍先读取服务端预览，再由用户确认下载。 */
async function selectAlbum(item: CollectionJMComicItem): Promise<void> {
  if (busy.value || locked.value || targetMissing.value || preferenceLoading.value) return
  albumId.value = item.albumId
  invalidatePreview()
  await loadPreview()
}
/** 编号通过固定漫画适配器解析，不接受链接或任意命令参数。 */
async function loadPreview(): Promise<void> {
  if (busy.value || locked.value || unavailableReason.value || targetMissing.value || preferenceLoading.value) return
  if (!/^[1-9][0-9]{0,11}$/.test(albumId.value)) { error.value = '请输入有效的正整数漫画编号。'; return }
  if (noChapters.value && !noNewChapters.value) { error.value = '请至少选择一个章节后更新预览。'; return }
  const selected: string[] = orderedChapterIds()
  const chapterSelection: string[] | undefined = manualChapterSelection.value && selected.length ? selected : undefined
  const generation: number = previewGeneration.value
  clearCover()
  busy.value = true
  error.value = ''
  stopSearch()
  try {
    const response = await api<{ preview: CollectionPreview }>('/collection/previews', 'POST', { sourceId: sourceId.value, albumId: albumId.value, incremental: true, libraryId: targetID.value, ...(chapterSelection ? { chapterIds: chapterSelection } : {}) }, controller.signal)
    if (currentPreviewGeneration(generation)) {
      singlePreviewGeneration.value = generation
      preview.value = response.preview
      chapterIds.value = [...(response.preview.jmcomic?.selectedChapterIds || [])]
    }
  } catch (failure: unknown) { if (currentPreviewGeneration(generation) && !isAbort(failure)) error.value = comicErrorMessage(failure) }
  finally { busy.value = false }
}
/** 只读取冲突响应明确指定的原任务，保留现有鉴权和任务版本。 */
async function readOriginalTask(id: string): Promise<CollectionTask> {
  const response = await api<{ task: CollectionTask }>(`/collection/tasks/${encodeURIComponent(id)}`, 'GET', undefined, controller.signal)
  return response.task
}
/** 打开原任务详情，由详情中的正常任务操作恢复获取或入库。 */
async function openOriginalTask(): Promise<void> {
  const task: CollectionTask = await readOriginalTask(existingTaskId.value)
  if (!controller.signal.aborted) { console.info('已定位原有漫画收集任务'); emit('open-task', task) }
}
/** 下载与入库沿用原任务协议，明确去重冲突转入原任务，未知结果仍复用原请求。 */
async function submit(): Promise<void> {
  if (busy.value || preferenceLoading.value || !preview.value || (!input.value && (expired.value || unavailableReason.value || chapterSelectionChanged.value || noChapters.value || preview.value.jmcomic?.overBudget))) return
  if (!input.value && !createLibrary.value && !libraryId.value) { error.value = '请选择漫画库或创建独立媒体库。'; return }
  if (!input.value) input.value = { requestId: createRequestId(), previewId: preview.value.id, contentType: 'comic', createLibrary: createLibrary.value, libraryId: createLibrary.value ? 0 : libraryId.value }
  busy.value = true
  error.value = ''
  clearSearch()
  try {
    if (existingTaskId.value) { await openOriginalTask(); return }
    const response = await api<{ task: CollectionTask }>('/collection/tasks', 'POST', input.value, controller.signal)
    if (controller.signal.aborted) return
    console.info('漫画收集任务已受理')
    emit('created', response.task)
    emit('open-task', response.task)
  } catch (failure: unknown) {
    if (controller.signal.aborted || isAbort(failure)) return
    if (failure instanceof ApiError && failure.existingTaskId) {
      existingTaskId.value = failure.existingTaskId
      try { await openOriginalTask() } catch (readFailure: unknown) { if (!isAbort(readFailure)) error.value = comicErrorMessage(readFailure) }
    } else {
      if (failure instanceof ApiError && failure.status === 409 && preview.value?.jmcomicIncremental) {
        input.value = null
        invalidatePreview()
      }
      error.value = comicErrorMessage(failure)
    }
  }
  finally { busy.value = false }
}
/** 编号批次只接受有界的不同正整数，不静默丢弃重复输入。 */
function parseBatch(): string[] | null {
  const values: string[] = batchText.value.trim().split(/[\s,，;；]+/).filter((value: string): boolean => !!value)
  if (!values.length || values.length > collectionBatchLimit.value) { error.value = `每批请输入 1–${collectionBatchLimit.value} 个漫画编号。`; return null }
  if (values.some((value: string): boolean => !/^[1-9][0-9]{0,11}$/.test(value))) { error.value = '批量编号只能是最多 12 位的正整数，请使用空格、换行或逗号分隔。'; return null }
  if (new Set<string>(values).size !== values.length) { error.value = '批次中存在重复漫画编号，请删除重复项后再预览。'; return null }
  return values
}
/** 单本预览失败不影响其他结果，已开始提交的条目不能换预览。 */
async function readBatchPreview(row: BatchRow, generation: number = previewGeneration.value): Promise<void> {
  if (row.input || !currentPreviewGeneration(generation)) return
  row.state = 'previewing'
  row.error = ''
  try {
    const response = await api<{ preview: CollectionPreview }>('/collection/previews', 'POST', { sourceId: sourceId.value, albumId: row.albumId, incremental: true, libraryId: targetID.value }, controller.signal)
    if (!currentPreviewGeneration(generation)) return
    row.previewGeneration = generation
    row.preview = response.preview
    row.state = 'ready'
  } catch (failure: unknown) { if (currentPreviewGeneration(generation) && !isAbort(failure)) { row.state = 'preview_failed'; row.error = comicErrorMessage(failure) } }
}
/** 顺序读取新条目或失效条目，保留已成功的有效预览。 */
async function previewBatch(): Promise<void> {
  if (busy.value || locked.value || unavailableReason.value || targetMissing.value || preferenceLoading.value) return
  const values: string[] | null = parseBatch()
  if (!values) return
  const generation: number = previewGeneration.value
  rows.value = values.map((value: string): BatchRow => rows.value.find((row: BatchRow): boolean => row.albumId === value) || { albumId: value, preview: null, previewGeneration: -1, state: 'waiting', error: '', input: null, task: null, existingTaskId: '' })
  busy.value = true
  error.value = ''
  stopSearch()
  try {
    for (const row of rows.value) {
      if (!currentPreviewGeneration(generation)) break
      if (!row.preview || previewExpired(row.preview) || row.state === 'preview_failed') await readBatchPreview(row, generation)
    }
  } finally { busy.value = false }
}
/** 显式重读尚未提交的一本，不影响同批已受理任务。 */
async function retryBatchPreview(row: BatchRow): Promise<void> {
  if (busy.value || row.input || unavailableReason.value || targetMissing.value || preferenceLoading.value) return
  busy.value = true
  try { await readBatchPreview(row) } finally { busy.value = false }
}
/** 未知响应可以在原预览过期后核对原请求，已受理条目永不重发。 */
function canSubmitRow(row: BatchRow): boolean {
  return !!row.preview && ['ready', 'submit_failed'].includes(row.state) && (!!row.input || (!previewExpired(row.preview) && !row.preview.jmcomic?.overBudget && !row.preview.jmcomicIncremental?.noNewChapters && !unavailableReason.value))
}
/** 重复条目只读取原任务，读取失败也不再提交未受理的新计划。 */
async function readBatchOriginal(row: BatchRow): Promise<void> {
  row.state = 'existing'
  row.error = ''
  try {
    const task: CollectionTask = await readOriginalTask(row.existingTaskId)
    if (!controller.signal.aborted) row.task = task
  } catch (failure: unknown) { if (!isAbort(failure)) row.error = comicErrorMessage(failure) }
}
/** 单独重读已有批量任务，不重发其他条目。 */
async function retryBatchOriginal(row: BatchRow): Promise<void> {
  if (busy.value || !row.existingTaskId) return
  busy.value = true
  try { await readBatchOriginal(row) } finally { busy.value = false }
}
/** 逐本持久化提交身份，部分失败时只保留未受理条目的原请求重试。 */
async function submitBatch(): Promise<void> {
  if (busy.value || preferenceLoading.value || !batchSubmittable.value.length) return
  if (targetMissing.value && batchSubmittable.value.some((row: BatchRow): boolean => !row.input)) { error.value = '请选择漫画库或创建独立媒体库。'; return }
  busy.value = true
  error.value = ''
  clearSearch()
  try {
    for (const row of rows.value) {
      if (controller.signal.aborted) break
      const confirmedPreview: CollectionPreview | null = row.preview
      if (!confirmedPreview || !canSubmitRow(row)) continue
      // 一经发送立即冻结完整请求，网络断开也不能生成新的幂等编号。
      if (!row.input) row.input = { requestId: createRequestId(), previewId: confirmedPreview.id, contentType: 'comic', createLibrary: createLibrary.value, libraryId: createLibrary.value ? 0 : libraryId.value }
      row.state = 'submitting'
      row.error = ''
      try {
        const response = await api<{ task: CollectionTask }>('/collection/tasks', 'POST', row.input, controller.signal)
        if (controller.signal.aborted) return
        row.task = response.task
        row.state = 'submitted'
        emit('created', response.task)
        console.info('批量漫画收集条目已受理')
      } catch (failure: unknown) {
        if (controller.signal.aborted || isAbort(failure)) return
        if (failure instanceof ApiError && failure.existingTaskId) {
          row.existingTaskId = failure.existingTaskId
          await readBatchOriginal(row)
        } else {
          if (failure instanceof ApiError && failure.status === 409 && confirmedPreview.jmcomicIncremental) {
            row.input = null
            row.preview = null
            row.state = 'preview_failed'
          } else row.state = 'submit_failed'
          row.error = comicErrorMessage(failure)
        }
      }
    }
  } finally { busy.value = false }
}
/** 每一行都显示自己的预览与受理事实，不将部分受理表述为全部成功。 */
function batchStateLabel(row: BatchRow): string {
  if (row.state === 'ready' && row.preview?.jmcomicIncremental?.noNewChapters) return '没有待下载的章节'
  if (row.state === 'ready' && row.preview?.jmcomic?.overBudget) return '超出页数预算，请切换单本选章'
  if (row.state === 'ready' && row.preview && previewExpired(row.preview)) return '预览已过期，请重新预览此本'
  const labels: Record<BatchRow['state'], string> = { waiting: '等待预览', previewing: '正在预览…', ready: '预览就绪，待确认', preview_failed: '预览失败', submitting: '正在提交…', submitted: '任务已受理', submit_failed: '提交未确认，可重试原请求', existing: '已有收集任务，请查看原任务；获取失败时可在原任务中重试' }
  return labels[row.state]
}
watch([query, orderBy, time], invalidateSearch, { flush: 'sync' })
watch(albumId, invalidatePreview, { flush: 'sync' })
watch(batchText, (): void => { if (!locked.value) { rows.value = []; error.value = '' } }, { flush: 'sync' })
watch([targetID, targetMissing], (): void => {
  if (locked.value) return
  if (cover.value?.previewId) clearCover()
  previewGeneration.value += 1
  invalidatePreview()
  rows.value = []
}, { flush: 'sync' })
watch((): string => `${sourceId.value}:${selectedSource.value?.revision ?? 'missing'}:${selectedSource.value?.enabled ?? false}`, (): void => {
  clearCover()
  previewGeneration.value += 1
  invalidateSearch()
  // 来源刷新不能丢弃已发出的未知请求；未提交的预览和批次则必须重新确认。
  if (locked.value) {
    for (const row of rows.value) {
      if (row.input) continue
      row.preview = null; row.state = 'preview_failed'; row.error = '漫画来源已变更，请重新预览此本后再确认下载。'
    }
    return
  }
  albumId.value = ''; invalidatePreview(); rows.value = []
}, { flush: 'sync' })
watch(mode, clearCover, { flush: 'sync' })
watch(unavailableReason, (reason: string): void => { if (reason) clearSearchCover() }, { flush: 'sync' })
watch(coverPreview, (current: CollectionPreview | null, previous: CollectionPreview | null): void => {
  if (cover.value && previous && current !== previous) clearCover()
}, { flush: 'sync' })
/** 关闭按钮和 Esc 都先释放封面请求；父级任务切换直接卸载也会清理。 */
function closeDialog(): void { clearCover(); emit('close') }
onBeforeUnmount((): void => { clearCover(); invalidateSearch(); controller.abort(); clearInterval(expiryTimer) })
</script>

<template>
  <DialogShell title="JMComic 漫画搜索与下载" @close="closeDialog">
    <div class="collection-form">
      <p class="muted">选择入库目标后预览漫画。已入库或已有下载任务的章节会自动跳过。</p>
      <label for="jmcomic-source">漫画来源<select id="jmcomic-source" v-model="sourceId" :disabled="busy || locked"><option value="" disabled>选择已启用的漫画来源</option><option v-if="sourceId && !selectedSource" :value="sourceId" disabled>原漫画来源已删除</option><option v-for="source in sources" :key="source.id" :value="source.id" :disabled="!source.enabled">{{ source.name }}{{ source.enabled ? '' : '（已停用）' }}</option></select></label>
      <p v-if="unavailableReason" class="error-box" role="alert">{{ unavailableReason }}</p>
      <CollectionTargetFields content-type="comic" v-model:create-library="createLibrary" v-model:library-id="libraryId" :libraries="libraries" @preference-loading="preferenceLoading = $event" :preference-source-id="sourceId" preference-mode="acquire" :disabled="busy || locked" fixed-type fixed-type-hint="漫画插件固定导入漫画库，可在入库后使用现有漫画阅读器。" />
      <div class="collection-tabs" role="group" aria-label="漫画下载方式">
        <button type="button" :class="{ active: mode === 'single' }" :aria-pressed="mode === 'single'" :disabled="busy || locked" @click="changeMode('single')">搜索与选章</button>
        <button type="button" :class="{ active: mode === 'batch' }" :aria-pressed="mode === 'batch'" :disabled="busy || locked" @click="changeMode('batch')">批量编号</button>
      </div>
      <template v-if="mode === 'single'">
        <form class="jmcomic-search" @submit.prevent="search()">
          <label for="jmcomic-query">关键词或漫画编号<input id="jmcomic-query" v-model="query" autofocus :maxlength="keywordLimit * 2" :disabled="busy || locked" placeholder="输入关键词或编号" autocomplete="off" /><span class="field-hint">最多 {{ keywordLimit }} 个 Unicode 字符。</span></label>
          <button class="secondary-button" type="submit" :disabled="busy || locked || !query.trim() || !!unavailableReason"><Icon name="search" />{{ searching ? '重新搜索' : '搜索漫画' }}</button>
        </form>
        <details class="collection-advanced">
          <summary>高级搜索筛选</summary>
          <div class="collection-advanced-fields">
            <div class="collection-field-grid">
              <label for="jmcomic-order">排序方式<select id="jmcomic-order" v-model="orderBy" :disabled="busy || locked"><option value="mr">最新更新</option><option value="mv">浏览最多</option><option value="mp">图片最多</option><option value="tf">喜欢最多</option></select></label>
              <label for="jmcomic-time">时间范围<select id="jmcomic-time" v-model="time" :disabled="busy || locked"><option value="a">全部时间</option><option value="t">今天</option><option value="w">本周</option><option value="m">本月</option></select></label>
            </div>
            <p class="field-hint">筛选由漫画来源执行，修改后请重新搜索。</p>
          </div>
        </details>
        <p v-if="searching && pendingPage === null" role="status" class="field-hint">正在搜索漫画…</p>
        <p v-if="searchError" class="error-box" role="alert">{{ searchError }}</p>
        <section v-if="result || searchSelection.length" class="jmcomic-selection" aria-label="搜索多选下载">
          <div class="collection-section-heading"><h3>批量选择</h3><span class="field-hint" role="status">已选 {{ searchSelection.length }} / {{ collectionBatchLimit }} 本</span></div>
          <p id="jmcomic-selection-hint" class="field-hint">同一搜索翻页保留最多 {{ collectionBatchLimit }} 本。需要手动选章时，请使用“选择并预览”。</p>
          <div class="collection-actions">
            <button class="secondary-button" type="button" :disabled="busy || locked || searching || !!unavailableReason || !unselectedPageItems.length || pageSelectionOverLimit" aria-describedby="jmcomic-selection-hint jmcomic-page-selection-hint" @click="selectSearchPage">全选本页</button>
            <button class="text-button" type="button" :disabled="busy || locked || searching || !!unavailableReason || !searchSelection.length" @click="clearSearchSelection">清空已选</button>
            <button class="primary-button" type="button" :disabled="busy || locked || searching || targetMissing || preferenceLoading || !!unavailableReason || !searchSelection.length || searchSelection.length > collectionBatchLimit" @click="previewSearchSelection"><Icon name="download" />预览已选 {{ searchSelection.length }} 本</button>
          </div>
          <p id="jmcomic-page-selection-hint" class="field-hint" :role="pageSelectionOverLimit ? 'status' : undefined">{{ pageSelectionOverLimit ? `本页未选漫画超过剩余 ${Math.max(0, collectionBatchLimit - searchSelection.length)} 个名额，请逐本勾选或先取消已选。` : '勾选和预览不会开始下载，确认目标漫画库后才提交任务。' }}</p>
          <details v-if="searchSelection.length" class="jmcomic-selected-summary">
            <summary>查看已选漫画（{{ searchSelection.length }} 本）</summary>
            <ul>
              <li v-for="item in searchSelection" :key="item.albumId"><span><strong>{{ item.title }}</strong><span class="field-hint">编号 {{ item.albumId }}</span></span><button class="text-button" type="button" :disabled="busy || locked || searching || !!unavailableReason" :aria-label="`取消选择漫画 ${item.albumId}`" @click="removeSearchAlbum(item.albumId)">取消选择</button></li>
            </ul>
          </details>
        </section>
        <template v-if="result">
          <div class="collection-section-heading"><h3>搜索结果</h3><span class="field-hint">第 {{ result.page }} 页 · 共 {{ result.total }} 项</span></div>
          <p v-if="!result.items.length" class="section-note" role="status">没有找到匹配的漫画，请更换关键词。</p>
          <div v-else class="jmcomic-results">
            <article v-for="(item, index) in result.items" :key="`${item.albumId}-${index}`" class="collection-preview-row" :data-search-album-id="item.albumId">
              <label class="collection-check jmcomic-result-choice"><input type="checkbox" :value="item.albumId" :checked="selectedSearchIds.has(item.albumId)" :disabled="busy || locked || searching || !!unavailableReason || (!selectedSearchIds.has(item.albumId) && searchSelection.length >= collectionBatchLimit)" :aria-label="`选择漫画 ${item.title}（编号 ${item.albumId}）`" aria-describedby="jmcomic-selection-hint" @change="toggleSearchAlbum(item, $event)" /><span><strong>{{ item.title }}</strong><span class="field-hint">编号 {{ item.albumId }}<span v-if="item.tags.length"> · {{ item.tags.join('、') }}</span></span></span></label>
              <CollectionJMComicCoverPanel :panel-id="`result-${item.albumId}-${index}`" :title="item.title" :state="cover?.panelId === `result-${item.albumId}-${index}` ? cover : null" :disabled="searching || !!unavailableReason" @toggle="toggleSearchCover(item, `result-${item.albumId}-${index}`)" @retry="readCover" @image-error="coverImageFailed(`result-${item.albumId}-${index}`)">
                <button class="text-button" type="button" :disabled="busy || locked || targetMissing || preferenceLoading" @click="selectAlbum(item)">选择并预览<Icon name="arrow" :size="16" /></button>
              </CollectionJMComicCoverPanel>
            </article>
          </div>
          <nav class="jmcomic-pagination" aria-label="漫画搜索分页">
            <div class="collection-pagination">
              <button class="secondary-button" type="button" :aria-disabled="!canGoPrevious" @click="turnSearchPage(-1)">上一页</button>
              <span role="status">第 {{ result.page }} 页<span v-if="knownPageCount"> / 共 {{ knownPageCount }} 页</span></span>
              <button class="secondary-button" type="button" :aria-disabled="!canGoNext" @click="turnSearchPage(1)">下一页</button>
            </div>
            <form class="jmcomic-page-form" @submit.prevent="jumpSearchPage">
              <label for="jmcomic-page-jump">跳转页码
                <input id="jmcomic-page-jump" v-model="pageDraft" type="text" inputmode="numeric" autocomplete="off" :readonly="paginationBlocked" :aria-invalid="invalidPageDraft || undefined" :aria-describedby="pageError ? 'jmcomic-page-hint jmcomic-page-error' : 'jmcomic-page-hint'" @input="clearPageFeedback" />
              </label>
              <button class="secondary-button" type="submit" :aria-disabled="paginationBlocked">跳转</button>
              <span id="jmcomic-page-hint" class="field-hint">可跳转至 1–{{ pageJumpLimit }} 页。</span>
            </form>
            <p role="status" :class="pendingPage === null ? 'sr-only' : 'field-hint'">{{ pendingPage === null ? '' : `正在读取第 ${pendingPage} 页…` }}</p>
            <p v-if="pageError" id="jmcomic-page-error" class="error-box" role="alert">{{ pageError }}</p>
          </nav>
        </template>
        <form class="jmcomic-search" @submit.prevent="loadPreview">
          <label for="jmcomic-album">漫画编号<input id="jmcomic-album" v-model="albumId" inputmode="numeric" pattern="[1-9][0-9]{0,11}" maxlength="12" required :disabled="busy || locked" placeholder="仅填写编号" aria-describedby="jmcomic-album-hint" /><span id="jmcomic-album-hint" class="field-hint">下载前先确认标题、章节与目标漫画库。</span></label>
          <button class="secondary-button" type="submit" :disabled="busy || locked || !albumId || (noChapters && !noNewChapters) || targetMissing || preferenceLoading || !!unavailableReason">{{ busy && !input ? '正在预览…' : chapterSelectionChanged ? '更新章节预览' : '预览漫画' }}</button>
        </form>
        <template v-if="preview">
          <article class="collection-preview-row" aria-label="漫画下载预览">
            <strong>{{ preview.title }}</strong><p class="field-hint">漫画编号 {{ albumId }} · {{ expired && !input ? '预览已过期，请重新预览' : `有效至 ${collectionTime(preview.expiresAt)}` }}</p>
            <p v-if="preview.jmcomic" class="field-hint">本次绑定 {{ preview.jmcomic.selectedChapterIds.length }} 个章节 · {{ preview.jmcomic.pageCount }} 页<span v-if="preview.jmcomic.maxPages"> · 最大 {{ preview.jmcomic.maxPages }} 页</span></p>
            <p v-if="noNewChapters" class="field-hint" role="status">当前选择没有待下载的章节。</p>
            <p v-else-if="excludedChapters.size" class="field-hint" role="status">已跳过 {{ excludedChapters.size }} 个已入库或已有任务的章节。</p>
            <p class="field-hint">实际文件数量和大小在获取后校验，完成发布后才会扫描入库。</p>
            <p v-for="(warning, index) in preview.warnings" :key="index" class="collection-warning">{{ warning }}</p>
            <p v-if="preview.jmcomic?.overBudget" class="collection-warning" role="status">所选页数超过本次任务预算，请减少章节并更新章节预览。</p>
            <CollectionJMComicCoverPanel v-if="canViewCover(preview, singlePreviewGeneration)" :key="preview.id" :panel-id="preview.id" :title="preview.title" :state="cover?.panelId === preview.id ? cover : null" @toggle="togglePreviewCover(preview)" @retry="readCover" @image-error="coverImageFailed(preview.id)" />
          </article>
          <fieldset v-if="preview.jmcomic" class="jmcomic-chapters" :disabled="busy || locked">
            <legend>下载章节</legend>
            <div class="collection-actions"><button class="text-button" type="button" :disabled="excludedChapters.size === preview.jmcomic.chapters.length" @click="chooseChapters(true)">全选可下载章节</button><button class="text-button" type="button" :disabled="!chapterIds.length" @click="chooseChapters(false)">清空选择</button><span class="field-hint">已选 {{ chapterIds.length }} / {{ preview.jmcomic.chapters.length }} 个章节</span></div>
            <div class="jmcomic-chapter-list">
              <label v-for="chapter in preview.jmcomic.chapters" :key="chapter.id" class="collection-check"><input v-model="chapterIds" type="checkbox" :value="chapter.id" :disabled="excludedChapters.has(chapter.id)" @change="manualChapterSelection = true" /><span>{{ chapter.title || `章节 ${chapter.id}` }}<span class="field-hint">编号 {{ chapter.id }} · {{ chapter.pageCount }} 页<span v-if="excludedChapters.has(chapter.id)"> · {{ pendingChapters.has(chapter.id) ? '已有任务' : '已入库' }}</span></span></span></label>
            </div>
            <p v-if="noChapters && !noNewChapters" class="collection-warning" role="status">请至少选择一个章节。</p>
            <p v-else-if="chapterSelectionChanged" class="collection-warning" role="status">章节选择已变更，请点击“更新章节预览”后再确认下载。</p>
          </fieldset>
        </template>
      </template>
      <template v-else>
        <label for="jmcomic-batch">批量漫画编号<textarea id="jmcomic-batch" v-model="batchText" rows="4" :maxlength="Math.max(1500, collectionBatchLimit * 20)" :disabled="busy || locked" placeholder="每行一个漫画编号，也可用空格或逗号分隔" aria-describedby="jmcomic-batch-hint" /><span id="jmcomic-batch-hint" class="field-hint">每批 1–{{ collectionBatchLimit }} 本。每本自动选择待下载的章节。</span></label>
        <button class="secondary-button collection-self-start" type="button" :disabled="busy || locked || !batchText.trim() || targetMissing || preferenceLoading || !!unavailableReason" @click="previewBatch">{{ busy && !locked ? '正在预览批次…' : '预览批次' }}</button>
        <p v-if="rows.length" class="field-hint" role="status">本批 {{ rows.length }} 本 · 已受理 {{ batchSubmitted }} 本 · 已有任务 {{ batchExisting }} 本 · 当前可提交 {{ batchSubmittable.length }} 本</p>
        <div v-if="rows.length" class="jmcomic-batch-list">
          <article v-for="row in rows" :key="row.albumId" class="collection-preview-row" :data-album-id="row.albumId">
            <strong>{{ row.preview?.title || `漫画编号 ${row.albumId}` }}</strong><p class="field-hint">编号 {{ row.albumId }} · {{ batchStateLabel(row) }}</p>
            <p v-if="row.preview?.jmcomic && !row.preview.jmcomicIncremental?.noNewChapters" class="field-hint">待下载 {{ row.preview.jmcomic.selectedChapterIds.length }} 个章节 · {{ row.preview.jmcomic.pageCount }} 页<span v-if="row.preview.jmcomic.maxPages"> · 最大 {{ row.preview.jmcomic.maxPages }} 页</span></p>
            <p v-if="row.preview" class="field-hint">预览有效至 {{ collectionTime(row.preview.expiresAt) }}</p>
            <CollectionJMComicCoverPanel v-if="row.preview && row.state !== 'previewing' && canViewCover(row.preview, row.previewGeneration)" :key="row.preview.id" :panel-id="row.preview.id" :title="row.preview.title" :state="cover?.panelId === row.preview.id ? cover : null" @toggle="togglePreviewCover(row.preview)" @retry="readCover" @image-error="coverImageFailed(row.preview.id)" />
            <p v-for="(warning, index) in row.preview?.warnings || []" :key="index" class="collection-warning">{{ warning }}</p>
            <p v-if="row.preview?.jmcomic?.overBudget" class="collection-warning">此本超过页数预算，不能整本提交；请切换“搜索与选章”减少章节后下载。</p>
            <p v-if="row.error" class="error-box" role="alert">{{ row.error }}<span v-if="row.input && row.state !== 'existing'"> 重试只核对本条目的原请求，不会重发已受理条目。</span></p>
            <button v-if="row.task" class="text-button collection-self-start" type="button" :disabled="busy" @click="emit('open-task', row.task)">查看收集任务<Icon name="arrow" :size="16" /></button>
            <button v-else-if="row.existingTaskId" class="text-button collection-self-start" type="button" :disabled="busy" @click="retryBatchOriginal(row)">重新读取原任务</button>
            <button v-else-if="!row.input" class="text-button collection-self-start" type="button" :disabled="busy || targetMissing || preferenceLoading || !!unavailableReason" @click="retryBatchPreview(row)">重新预览此本</button>
          </article>
        </div>
        <p v-if="rows.length" class="field-hint">本批所有漫画使用同一入库目标。</p>
      </template>
      <p v-if="error" class="error-box" role="alert">{{ error }}<span v-if="existingTaskId"> 原任务暂未读取成功，请点击“查看原任务”重新读取。</span><span v-else-if="locked"> 重试会核对原请求；请保留此窗口，避免重复提交。</span></p>
      <p v-if="locked" class="field-hint">提交意图已锁定。关闭会停止本窗口后续提交，已受理任务仍会继续；关闭前请核对结果，也可在收集任务列表查看。</p>
      <div class="dialog-actions">
        <button class="secondary-button" type="button" @click="closeDialog">关闭</button>
        <button v-if="mode === 'single' && preview && !noNewChapters" class="primary-button" type="button" :disabled="busy || preferenceLoading || (!input && (expired || !!unavailableReason || targetMissing || chapterSelectionChanged || noChapters || preview.jmcomic?.overBudget))" @click="submit"><Icon name="download" />{{ existingTaskId ? busy ? '正在读取原任务…' : '查看原任务' : busy && input ? '正在提交…' : input ? '重试原请求' : '确认下载并入库' }}</button>
        <button v-if="mode === 'batch' && batchSubmittable.length" class="primary-button" type="button" :disabled="busy || preferenceLoading || targetMissing" @click="submitBatch"><Icon name="download" />{{ busy ? '正在逐本提交…' : locked ? `重试未受理条目 ${batchSubmittable.length} 本` : `确认下载 ${batchSubmittable.length} 本` }}</button>
      </div>
    </div>
  </DialogShell>
</template>

<style scoped>
/* 搜索与编号共用布局，沿用现有表单间距和语义主题。 */
.jmcomic-search { display: flex; align-items: flex-start; gap: 12px; min-width: 0; }
.jmcomic-search > label { flex: 1; min-width: 0; }
.jmcomic-search > button { margin-top: 24px; flex-shrink: 0; }
.jmcomic-pagination { display: flex; flex-direction: column; gap: 8px; min-width: 0; }
.jmcomic-pagination p { margin: 0; }
.jmcomic-pagination button, .jmcomic-page-form input { min-height: 44px; }
.jmcomic-pagination button[aria-disabled="true"] { opacity: .55; cursor: not-allowed; }
.jmcomic-page-form { display: flex; flex-wrap: wrap; justify-content: center; align-items: flex-end; gap: 8px; }
.jmcomic-page-form label { min-width: 0; width: 7rem; }
.jmcomic-page-form input { width: 100%; }
.jmcomic-page-form .field-hint { flex-basis: 100%; text-align: center; }
.jmcomic-results { display: flex; flex-direction: column; gap: 12px; max-height: 380px; overflow-y: auto; }
.jmcomic-selection { display: flex; flex-direction: column; gap: 12px; min-width: 0; padding: 15px; border: 1px solid var(--border); border-radius: 9px; }
.jmcomic-selection p { margin: 0; }
.jmcomic-selection .collection-actions > button { min-height: 44px; }
.jmcomic-result-choice { min-height: 44px; cursor: pointer; }
.jmcomic-result-choice:has(input:disabled) { cursor: default; }
.jmcomic-result-choice:has(input:focus-visible) { outline: 2px solid var(--accent); outline-offset: 4px; border-radius: 4px; }
.jmcomic-selected-summary { min-width: 0; }
.jmcomic-selected-summary summary { display: flex; align-items: center; min-height: 44px; cursor: pointer; font-size: 13px; }
.jmcomic-selected-summary ul { list-style: none; display: flex; flex-direction: column; gap: 8px; padding: 0; margin: 8px 0 0; max-height: 240px; overflow-y: auto; }
.jmcomic-selected-summary li { display: flex; align-items: center; gap: 12px; min-width: 0; }
.jmcomic-selected-summary li > span { flex: 1; min-width: 0; overflow-wrap: anywhere; }
.jmcomic-selected-summary .field-hint { display: block; }
.jmcomic-selected-summary button { flex-shrink: 0; min-height: 44px; }
.jmcomic-chapters { display: flex; flex-direction: column; gap: 12px; min-width: 0; padding: 14px; border: 1px solid var(--border); border-radius: 9px; }
.jmcomic-chapters legend { font-size: 13px; padding: 0 6px; }
.jmcomic-chapters .collection-actions { align-items: center; }
.jmcomic-chapter-list { display: flex; flex-direction: column; gap: 12px; max-height: 280px; overflow-y: auto; padding: 3px; }
.jmcomic-chapter-list label { overflow-wrap: anywhere; }
.jmcomic-batch-list { display: flex; flex-direction: column; gap: 12px; min-width: 0; }
@media (max-width: 600px) { .jmcomic-search { flex-direction: column; } .jmcomic-search > label { width: 100%; } .jmcomic-search > button { margin-top: 0; } }
</style>
