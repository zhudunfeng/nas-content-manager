<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, useId, watch } from 'vue'
import type Book from 'epubjs/types/book'
import type Rendition from 'epubjs/types/rendition'
import type { Location } from 'epubjs/types/rendition'
import type { NavItem } from 'epubjs/types/navigation'
import { api, errorMessage, isAbort, traceHeaders } from '../api'
import { assertCurrentSession, sessionGeneration, sessionUserID } from '../session'
import { fetchEpub, sanitizeEpubSection } from '../epub-safety'
import { extension, formatDuration, formatSize, isTimeMedia, typeLabels } from '../format'
import type { ComicChapterNavigation, ComicPage, Item, TextBook, VideoEpisode, VideoEpisodeContext } from '../types'
import { comicChapterLabel, type ComicReadingContinuation } from '../comic-series'
import { episodeLabel } from '../video-series'
import ComicPageImage from './ComicPageImage.vue'
import DialogShell from './DialogShell.vue'
import Icon from './Icon.vue'
import VideoPlayer from './VideoPlayer.vue'
import OriginalDownloadButton from './OriginalDownloadButton.vue'
import OriginalDownloadStatus from './OriginalDownloadStatus.vue'
import VideoEpisodeList from './VideoEpisodeList.vue'
import ComicSeriesPanel from './ComicSeriesPanel.vue'

/** 视频适配器暴露的有限生命周期接口，进度仍由阅读器统一保存。 */
interface VideoPlayerHandle {
  /** 获取当前实际视频节点。 */ getMedia(): HTMLVideoElement | null
  /** 立即释放解封装器、请求与媒体源。 */ release(): void
  /** 从最近有效位置手动重连。 */ retry(): void
}

/** 沉浸阅读所需内容与相邻图片。 */
interface Props {
  /** 当前内容。 */ item: Item
  /** 当前列表中的图片。 */ imageItems?: Item[]
  /** 从上一集交接时在恢复位置后发起播放。 */ autoplay?: boolean
  /** 自动跨章时保留的阅读设置与章内落点。 */ comicContinuation?: ComicReadingContinuation
}
const props = defineProps<Props>()
const emit = defineEmits<{ close: []; updated: []; navigate: [item: Item, autoplay?: boolean, comicContinuation?: ComicReadingContinuation] }>()
const busy = ref<boolean>(false)
const failure = ref<string>('')
const saveFailure = ref<string>('')
const closing = ref<boolean>(false)
const video = ref<HTMLVideoElement | null>(null)
/** 独立播放器只负责呈现与流式传输，不另建进度队列。 */
const videoPlayer = ref<VideoPlayerHandle | null>(null)
/** 顺序 TS 播放不支持可靠跳转，不能写成可恢复的点播进度。 */
const videoRestorable = ref<boolean>(true)
/** FLV关键帧索引尚未确认时，自动播放必须等待实际解封装信息。 */
const videoRestorationConfirmed = ref<boolean>(false)
/** 已由服务器校验实时权限的剧集相邻关系。 */
const episodeContext = ref<VideoEpisodeContext | null>(null)
/** 邻集查询完成后，空归属也必须覆盖打开时的旧元数据。 */
const episodeContextLoaded = ref<boolean>(false)
const episodeLoading = ref<boolean>(false)
const episodeFailure = ref<string>('')
const showEpisodes = ref<boolean>(false)
const switchingEpisode = ref<boolean>(false)
/** 章节归属与相邻目标由服务端按实时权限确定。 */
const chapterContext = ref<ComicChapterNavigation | null>(null)
const chapterLoading = ref<boolean>(false)
const chapterFailure = ref<string>('')
const showComicChapters = ref<boolean>(false)
/** 窄屏工具栏只在本次阅读器打开期间记住展开状态。 */
const comicToolbarExpanded = ref<boolean>(false)
const comicToolbarID: string = `comic-reader-controls-${useId()}`
/** 工具栏或切章提示可能改变视口高度，真实翻页或滚动才解除进度保护。 */
let preserveComicPosition: boolean = false
const switchingChapter = ref<boolean>(false)
/** 章节上下文独立于原漫画页请求，重试目录不影响已打开页面。 */
let chapterRequest: AbortController | null = null
/** 仅记住设备播放偏好，不保存账号或媒体身份。 */
const autoNext = ref<boolean>(readReaderPreference('reader-video-auto-next') !== 'false')
/** 新节点仅自动播放一次，避免暂停后被durationchange再次唤起。 */
let autoplayPending: boolean = props.autoplay === true
const autoplayMessage = ref<string>('')
let episodeRequest: AbortController | null = null
let switchRequest: AbortController | null = null
/** 重试保留最近有效位置，初次加载仍读取服务端保存位置。 */
let videoRetryPosition: number | null = null
const audio = ref<HTMLAudioElement | null>(null)
const mediaStatus = ref<string>(`正在准备${props.item.type === 'music' ? '音乐' : '视频'}…`)
const playbackDuration = ref<number>(props.item.duration)
const artworkFailed = ref<boolean>(false)
const pages = ref<ComicPage[]>([])
/** 页面目录首次成功加载后消费边界落点，重试页图时沿用实际页码。 */
let comicStartAt: ComicReadingContinuation['startAt'] | undefined = props.comicContinuation?.startAt
const pageIndex = ref<number>(comicStartAt ? 0 : Math.max(0, Math.floor(props.item.progress?.position || 0)))
const comicMode = ref<ComicReadingContinuation['mode']>(props.comicContinuation?.mode ?? 'single')
/** 连续阅读未设置时每组挂载的页数。 */
const defaultComicGroupSize: number = 300
/** 每组至少包含一页，避免产生空组。 */
const minComicGroupSize: number = 1
/** 限制单组挂载数量，避免自定义值无限扩大页面节点。 */
const maxComicGroupSize: number = 1000
/** 仅存储设备阅读偏好，不包含账号或漫画业务状态。 */
const comicGroupSizeKey: string = 'reader-comic-group-size'
/** 当前已校验并生效的连续阅读分组页数。 */
const comicGroupSize = ref<number>(props.comicContinuation?.groupSize ?? readComicGroupSize())
/** 与已生效配置分离的输入草稿，非法值不能改变当前分组。 */
const comicGroupSizeDraft = ref<string>(String(comicGroupSize.value))
/** 分组配置的就近校验提示。 */
const comicGroupSizeError = ref<string>('')
const direction = ref<ComicReadingContinuation['direction']>(props.comicContinuation?.direction ?? 'ltr')
const textBook = ref<TextBook | null>(null)
const paragraphIndex = ref<number>(Math.max(0, Math.floor(props.item.progress?.position || 0)))
const encoding = ref<string>('')
const fontSize = ref<number>(Number(readReaderPreference('reader-font-size')) || 20)
const lineHeight = ref<string>(readReaderPreference('reader-line-height') || '1.9')
const paper = ref<boolean>(readReaderPreference('reader-paper') === 'true')
const imageZoom = ref<number>(1)
/** 重试时重建当前图片节点，浏览器重新请求预览。 */
const imagePreviewAttempt = ref<number>(0)
const showInfo = ref<boolean>(false)
const showChapters = ref<boolean>(false)
const bookHost = ref<HTMLElement | null>(null)
const readerBody = ref<HTMLElement | null>(null)
const epubNavigation = ref<NavItem[]>([])
const epubPosition = ref<number>(props.item.progress?.position || 0)
const epubTotal = ref<number>(props.item.progress?.total || 1)
let epubBook: Book | null = null
let rendition: Rendition | null = null
let currentLocator: string = props.item.progress?.locator || ''
let controller: AbortController = new AbortController()
let observer: IntersectionObserver | null = null
/** 每次重绑观察器都递增，丢弃旧节点迟到的可见性回调。 */
let observationGeneration: number = 0
/** 每次漫画跳页都递增，快速连续跳页时仅最后一次安排滚动与保存。 */
let comicNavigation: number = 0
/** 显式跳页目标保持到用户滚动，避免懒加载和组尾裁切覆盖目标进度。 */
let comicAnchor: number | null = null
/** 同一帧合并图片重排后的对齐或可见页计算。 */
let comicViewportFrame: number | null = null
let savedAt: number = 0
let closed: boolean = false
let mediaRestored: boolean = false
let pendingProgress: Promise<void> | null = null
let queuedProgress: QueuedProgress | null = null
let readingLoad: number = 0
let textBase: number = Math.floor(paragraphIndex.value / 80) * 80
/** 阅读器打开时的账号代次，后续 Cookie 变化不得继承旧进度。 */
const openingGeneration: number = sessionGeneration()
/** 将最终 keepalive 请求固定到打开时的公开账号，不能随共享 Cookie 切换身份。 */
const openingUserID: number | null = sessionUserID()
/** 账号退出时立即取消在途进度，不影响正常关闭的最终保存。 */
const progressController: AbortController = new AbortController()
const textStart = ref<number>(textBase)
/** 当前展示的首页，双页末组和连续分组内的阅读位置可晚于此页。 */
const comicStart = ref<number>(pageIndex.value)
const isEpub = computed<boolean>((): boolean => extension(props.item.relativePath) === 'EPUB')
const isPlayback = computed<boolean>((): boolean => isTimeMedia(props.item))
const media = computed<HTMLMediaElement | null>((): HTMLMediaElement | null => props.item.type === 'music' ? audio.value : video.value)
const fileUrl = computed<string>((): string => `/api/items/${props.item.id}/file`)
/** 将预览请求固定到打开阅读器时的账号，避免切换账号后复用旧页面。 */
const imagePreviewUrl = computed<string>((): string => `${fileUrl.value}?preview=1&downloadUserId=${openingUserID ?? ''}`)
/** 各模式沿用当前展示的页数与翻页步长。 */
const comicPageStep = computed<number>((): number => comicMode.value === 'continuous' ? comicGroupSize.value : comicMode.value === 'double' ? 2 : 1)
const displayedPages = computed<ComicPage[]>((): ComicPage[] => pages.value.slice(comicStart.value, comicStart.value + comicPageStep.value))
/** 翻页边界使用展示区间，组内阅读位置仍按实际页保存。 */
const hasPreviousComicPage = computed<boolean>((): boolean => comicStart.value > 0)
const hasNextComicPage = computed<boolean>((): boolean => comicStart.value + comicPageStep.value < pages.value.length)
/** 只有当前已有页可读且已到章界时，页脚才显示对应跨章动作。 */
const previousComicChapter = computed<boolean>((): boolean => pages.value.length > 0 && !hasPreviousComicPage.value && !!chapterContext.value?.previousItemId)
const nextComicChapter = computed<boolean>((): boolean => pages.value.length > 0 && !hasNextComicPage.value && !!chapterContext.value?.nextItemId)
const displayedParagraphs = computed<string[]>((): string[] => textBook.value?.paragraphs.slice(textStart.value, textStart.value + 80) || [])
const currentPosition = computed<number>((): number => props.item.type === 'comic' ? pageIndex.value : isEpub.value ? epubPosition.value : paragraphIndex.value)
const totalPosition = computed<number>((): number => props.item.type === 'comic' ? pages.value.length : isEpub.value ? epubTotal.value : textBook.value?.paragraphs.length || 0)
const imageIndex = computed<number>((): number => props.imageItems?.findIndex((item: Item): boolean => item.id === props.item.id) ?? -1)
/** 以最新读取的归属为准，解绑后不使用打开时的过期资料。 */
const currentEpisode = computed<VideoEpisode | null>((): VideoEpisode | null => episodeContextLoaded.value ? episodeContext.value?.episode || null : props.item.episode)

/** 根据媒体类型重试实际失败的预览或读取请求。 */
function retryReader(): void {
  if (switchingChapter.value) return
  if (isPlayback.value) retryMedia()
  else if (props.item.type === 'image') {
    failure.value = ''
    imagePreviewAttempt.value++
  } else void loadReadingData()
}

/** 解析有界整数页数，空值、小数与越界值均不能成为分组配置。 */
function parseComicGroupSize(value: string | null): number | null {
  if (value === null || value.trim() === '') return null
  const size: number = Number(value)
  return Number.isInteger(size) && size >= minComicGroupSize && size <= maxComicGroupSize ? size : null
}

/** 安全读取设备阅读偏好，存储整体不可用时也不得阻断阅读器初始化。 */
function readReaderPreference(key: string): string | null {
  try { return localStorage.getItem(key) }
  catch (error: unknown) {
    console.warn('阅读偏好暂不可读取，本次使用默认设置')
    return null
  }
}

/** 读取设备分组偏好，损坏配置或存储不可用时仍可正常阅读。 */
function readComicGroupSize(): number {
  return parseComicGroupSize(readReaderPreference(comicGroupSizeKey)) ?? defaultComicGroupSize
}

/** 显式保留原生数字输入的字符串草稿，避免 Vue 数字转换破坏校验契约。 */
function updateComicGroupSizeDraft(event: Event): void {
  if (event.target instanceof HTMLInputElement) comicGroupSizeDraft.value = event.target.value
}

/** 应用合法分组配置并保持当前全书页码，存储失败只影响下次记忆。 */
function applyComicGroupSize(): void {
  const size: number | null = parseComicGroupSize(comicGroupSizeDraft.value)
  if (size === null) {
    comicGroupSizeError.value = `请输入 ${minComicGroupSize}–${maxComicGroupSize} 的整数页数。`
    return
  }
  comicGroupSizeError.value = ''
  comicGroupSizeDraft.value = String(size)
  if (size === comicGroupSize.value) return
  const target: number = pageIndex.value
  // 重排之前停用旧节点观察，避免旧回调把保留的页码改回上一组。
  disconnectProgressObserver()
  comicGroupSize.value = size
  try { localStorage.setItem(comicGroupSizeKey, String(size)) }
  catch (error: unknown) { console.warn('漫画分组偏好暂未保存，本次阅读设置已生效') }
  console.info('漫画连续阅读每组页数已更新', { pagesPerGroup: size })
  void jumpPage(target)
}

/** 释放观察器并使已经排队的旧回调失效。 */
function disconnectProgressObserver(): void {
  observationGeneration++
  observer?.disconnect()
  observer = null
}

/** 标记真实图片已到达，让横图页码紧贴实际图像而非占位留白。 */
function comicPageLoaded(): void {
  scheduleComicViewportUpdate()
}

/** 展开或折叠控件，不重建阅读正文或把视口高度变化写入进度。 */
function toggleComicToolbar(): void {
  preserveComicPosition = comicMode.value === 'continuous'
  comicToolbarExpanded.value = !comicToolbarExpanded.value
  console.info(comicToolbarExpanded.value ? '漫画阅读工具栏已展开' : '漫画阅读工具栏已收起')
}

/** 清理当前跳页锚点及尚未执行的布局更新。 */
function clearComicAnchor(): void {
  preserveComicPosition = false
  comicAnchor = null
  if (comicViewportFrame !== null) cancelAnimationFrame(comicViewportFrame)
  comicViewportFrame = null
}

/** 图片布局更新后恢复显式目标，用户滚动后则更新实际可见进度。 */
function scheduleComicViewportUpdate(): void {
  const navigation: number = comicNavigation
  void nextTick((): void => {
    if (closed || switchingChapter.value || navigation !== comicNavigation || openingGeneration !== sessionGeneration() || props.item.type !== 'comic' || comicMode.value !== 'continuous' || comicViewportFrame !== null) return
    comicViewportFrame = requestAnimationFrame((): void => {
      comicViewportFrame = null
      if (closed || switchingChapter.value || navigation !== comicNavigation || openingGeneration !== sessionGeneration() || comicMode.value !== 'continuous') return
      if (comicAnchor !== null) readerBody.value?.querySelector(`[data-index="${comicAnchor}"]`)?.scrollIntoView({ block: 'start' })
      else updateComicProgress()
    })
  })
}

/** 按真实视口确定当前漫画页，切章可只读取位置并交给最终快照保存。 */
function updateComicProgress(save: boolean = true): void {
  const body: HTMLElement | null = readerBody.value
  if (!body || busy.value || switchingChapter.value || comicAnchor !== null || preserveComicPosition || comicMode.value !== 'continuous') return
  const figures: NodeListOf<HTMLElement> = body.querySelectorAll<HTMLElement>('[data-index]')
  if (!figures.length) return
  const bounds: DOMRect = body.getBoundingClientRect()
  const readingLine: number = bounds.top + body.clientTop + body.clientHeight * 0.08
  // 到达滚动末端时，最后一页可能因高度较短而永远无法进入顶部观察带。
  const atEnd: boolean = body.scrollTop + body.clientHeight >= body.scrollHeight - 2
  const visible: HTMLElement | undefined = atEnd ? figures[figures.length - 1] : Array.from(figures).find((figure: HTMLElement): boolean => figure.getBoundingClientRect().bottom > readingLine)
  if (!visible) return
  const index: number = Number(visible.dataset.index)
  if (!Number.isInteger(index) || index === pageIndex.value) return
  pageIndex.value = index
  if (save) void saveProgress()
}

/** 程序滚动只维持跳页锚点，真实滚动后的可见页按帧合并计算。 */
function onReaderScroll(): void {
  if (comicAnchor === null) scheduleComicViewportUpdate()
}

/** 真实滚轮或触摸滚动解除显式定位，不把脚本产生的 scroll 事件当成用户操作。 */
function onComicScrollIntent(event: Event): void {
  if (switchingChapter.value || !event.isTrusted || props.item.type !== 'comic' || comicMode.value !== 'continuous') return
  if (event instanceof WheelEvent && (event.ctrlKey || event.deltaY === 0)) return
  clearComicAnchor()
  scheduleComicViewportUpdate()
}

/** 鼠标操作阅读区原生滚动条时解除定位，兼容覆盖式滚动条。 */
function onReaderPointerDown(event: PointerEvent): void {
  const body: HTMLElement | null = readerBody.value
  if (!body || event.target !== body || event.pointerType !== 'mouse' || event.button !== 0) return
  const bounds: DOMRect = body.getBoundingClientRect()
  const scrollbarWidth: number = Math.max(16, body.offsetWidth - body.clientWidth)
  if (event.clientX >= bounds.right - scrollbarWidth) onComicScrollIntent(event)
}

/** 已完成恢复的播放或阅读进度快照。 */
interface ProgressSnapshot {
  /** 当前秒数、页码或段落位置。 */ position: number
  /** 总时长、页数或段落数。 */ total: number
  /** 电子书定位信息。 */ locator: string
}

/** 合并后的下一次进度提交，最多保留一个待写快照。 */
interface QueuedProgress {
  /** 最新有效的播放或阅读位置。 */ snapshot: ProgressSnapshot
  /** 是否允许在页面退出后继续传输。 */ keepalive: boolean
}

/** 取得有效位置，媒体尚未恢复或正在跳转时保留服务端旧进度。 */
function progressSnapshot(): ProgressSnapshot | null {
  if (props.item.type === 'image') return null
  if (props.item.type === 'video' && !videoRestorable.value) return null
  const player: HTMLMediaElement | null = media.value
  if (isPlayback.value && (!player || !mediaRestored || player.readyState < 1 || player.seeking)) return null
  const position: number = isPlayback.value ? player?.currentTime ?? 0 : currentPosition.value
  const total: number = isPlayback.value ? player?.duration ?? 0 : totalPosition.value
  if (!Number.isFinite(position) || position < 0 || !Number.isFinite(total) || total <= 0) return null
  return { position, total, locator: isEpub.value ? currentLocator : '' }
}

/** 提交一个快照并限制等待时间，页面退出只做尽力同步。 */
async function writeProgress(snapshot: ProgressSnapshot, keepalive: boolean): Promise<void> {
  if (openingGeneration !== sessionGeneration() || progressController.signal.aborted) return
  try {
    const signal: AbortSignal = AbortSignal.any([progressController.signal, AbortSignal.timeout(4000)])
    // 保存最多等待四秒，避免网络故障让播放器关闭长期阻塞。
    if (keepalive) {
      const headers: Record<string, string> = traceHeaders({ 'Content-Type': 'application/json' })
      if (openingUserID !== null) headers['X-Qiku-User-ID'] = String(openingUserID)
      const response: Response = await fetch(`/api/items/${props.item.id}/progress`, { method: 'PUT', credentials: 'same-origin', headers, body: JSON.stringify(snapshot), keepalive: true, signal })
      assertCurrentSession(openingGeneration)
      if (response.status === 401) window.dispatchEvent(new Event('session-expired'))
      if (!response.ok) throw new Error('服务器暂时无法保存进度')
    } else {
      await api(`/items/${props.item.id}/progress`, 'PUT', snapshot, signal)
    }
    saveFailure.value = ''
    emit('updated')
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
  if (closed || switchingChapter.value || openingGeneration !== sessionGeneration() || (!force && Date.now() - savedAt < 8000)) return
  const snapshot: ProgressSnapshot | null = progressSnapshot()
  if (!snapshot) return
  savedAt = Date.now()
  await enqueueProgress(snapshot)
}

/** 关闭页面时使用 keepalive 尽力提交有效的最终位置。 */
function flushProgress(): void {
  if (closed || openingGeneration !== sessionGeneration()) return
  const snapshot: ProgressSnapshot | null = progressSnapshot()
  if (!snapshot) return
  // 卸载时必须立即发起 keepalive，不能等旧请求的 Promise 回调才开始发送。
  if (pendingProgress) queuedProgress = { snapshot, keepalive: true }
  void writeProgress(snapshot, true)
}

/** 关闭阅读器时先释放连接，再同步最终位置并恢复原列表。 */
async function closeReader(): Promise<void> {
  if (closed) return
  const snapshot: ProgressSnapshot | null = progressSnapshot()
  closed = true
  closing.value = true
  releaseMedia()
  if (snapshot) await enqueueProgress(snapshot, true)
  else if (pendingProgress) await pendingProgress
  if (openingGeneration !== sessionGeneration()) return
  emit('close')
}

/** 账号切换时丢弃所有旧进度并释放媒体，卸载阶段不能再向新账号提交。 */
function stopForSessionChange(): void {
  closed = true
  queuedProgress = null
  progressController.abort()
  readingLoad++
  releaseMedia()
}

/** 释放播放器、电子书和读取中的网络请求。 */
function releaseMedia(): void {
  controller.abort()
  episodeRequest?.abort()
  chapterRequest?.abort()
  switchRequest?.abort()
  comicNavigation++
  clearComicAnchor()
  disconnectProgressObserver()
  videoPlayer.value?.release()
  if (audio.value) { audio.value.pause(); audio.value.removeAttribute('src'); audio.value.load() }
  rendition?.destroy()
  epubBook?.destroy()
  rendition = null
  epubBook = null
}

/** 读入漫画目录或有限大小的 TXT 文本。 */
async function loadReadingData(): Promise<void> {
  const loadId: number = ++readingLoad
  controller.abort()
  controller = new AbortController()
  const signal: AbortSignal = controller.signal
  comicNavigation++
  clearComicAnchor()
  disconnectProgressObserver()
  rendition?.destroy()
  epubBook?.destroy()
  rendition = null
  epubBook = null
  busy.value = true
  failure.value = ''
  try {
    if (props.item.type === 'comic') {
      const result = await api<{ pages: ComicPage[] }>(`/items/${props.item.id}/comic`, 'GET', undefined, signal)
      if (signal.aborted) return
      pages.value = result.pages
      if (!pages.value.length) throw new Error('此漫画还没有可读取的图片页面')
      const lastPage: number = pages.value.length - 1
      // 双页回退保留末页作为阅读进度，同时展示末页所在的完整双页组。
      if (comicStartAt === 'last') {
        pageIndex.value = lastPage
        comicStart.value = comicMode.value === 'double' ? lastPage - lastPage % 2 : lastPage
      } else {
        pageIndex.value = Math.min(pageIndex.value, lastPage)
        comicStart.value = Math.min(comicStart.value, pageIndex.value)
      }
      comicStartAt = undefined
      if (comicMode.value === 'continuous') comicStart.value = Math.floor(pageIndex.value / comicGroupSize.value) * comicGroupSize.value
    } else if (props.item.type === 'novel' && !isEpub.value) {
      const result: TextBook = await api<TextBook>(`/items/${props.item.id}/text?encoding=${encodeURIComponent(encoding.value)}`, 'GET', undefined, signal)
      if (signal.aborted) return
      textBook.value = result
      paragraphIndex.value = Math.min(paragraphIndex.value, Math.max(0, textBook.value.paragraphs.length - 1))
      textStart.value = Math.floor(paragraphIndex.value / 80) * 80
    } else if (isEpub.value) { await openEpub(signal) }
    if (signal.aborted) return
    await nextTick()
    if (closed || signal.aborted || loadId !== readingLoad || openingGeneration !== sessionGeneration()) return
    if (props.item.type === 'comic' && comicMode.value === 'continuous') await jumpPage(pageIndex.value)
    else observeProgress()
    if (props.item.type === 'novel' && !isEpub.value) scrollToParagraph(paragraphIndex.value)
  } catch (error: unknown) { if (!isAbort(error) && loadId === readingLoad) failure.value = errorMessage(error) }
  finally { if (loadId === readingLoad) busy.value = false }
}

/** 为第三方电子书解析增加超时和取消边界，避免损坏文件永久停留在加载中。 */
function withReadTimeout<T>(promise: Promise<T>, signal: AbortSignal): Promise<T> {
  return new Promise<T>((resolve: (value: T | PromiseLike<T>) => void, reject: (reason: Error) => void): void => {
    const timer: ReturnType<typeof setTimeout> = setTimeout((): void => { cleanup(); reject(new Error('电子书解析超时，请检查文件是否完整')) }, 20000)
    /** 清理本轮超时与退出监听。 */
    function cleanup(): void { clearTimeout(timer); signal.removeEventListener('abort', abort) }
    /** 用户退出时结束等待，第三方实例会在清理阶段销毁。 */
    function abort(): void { cleanup(); reject(new DOMException('读取已取消', 'AbortError')) }
    signal.addEventListener('abort', abort, { once: true })
    if (signal.aborted) { abort(); return }
    promise.then((value: T): void => { cleanup(); resolve(value) }, (error: unknown): void => { cleanup(); reject(error instanceof Error ? error : new Error('电子书解析失败')) })
  })
}

/** 加载安全受限 EPUB，脚本始终禁用且不请求外部资源。 */
async function openEpub(signal: AbortSignal): Promise<void> {
  const data: ArrayBuffer = await fetchEpub(fileUrl.value, signal)
  const { default: ePub } = await import('epubjs')
  if (closed || signal.aborted) return
  const book: Book = ePub({ replacements: 'blobUrl', openAs: 'binary' })
  epubBook = book
  try { await withReadTimeout(book.open(data, 'binary'), signal) }
  catch (error: unknown) { book.destroy(); if (epubBook === book) epubBook = null; throw error }
  if (closed || signal.aborted) { book.destroy(); return }
  // 在章节进入 iframe 前清理；沙箱禁用脚本，CSP 禁止外部连接。
  book.spine.hooks.serialize.register(sanitizeEpubSection)
  const navigation = await withReadTimeout(book.loaded.navigation, signal)
  epubNavigation.value = flattenNavigation(navigation.toc)
  epubTotal.value = Math.max(1, book.packaging.spine.length)
  await nextTick()
  if (closed || signal.aborted || openingGeneration !== sessionGeneration()) return
  if (!bookHost.value) throw new Error('电子书容器尚未就绪')
  rendition = book.renderTo(bookHost.value, { width: '100%', height: '100%', flow: 'paginated', spread: 'none', allowScriptedContent: false })
  rendition.on('relocated', (location: Location): void => {
    currentLocator = location.start.cfi
    epubPosition.value = location.atEnd ? epubTotal.value : location.start.index + ((location.start.displayed.page - 1) / Math.max(1, location.start.displayed.total))
    void saveProgress(location.atEnd)
  })
  rendition.on('displayError', (error: unknown): void => { failure.value = `章节加载失败：${errorMessage(error)}` })
  applyEpubTheme()
  try { await rendition.display(currentLocator || undefined) }
  catch (error: unknown) {
    if (closed || signal.aborted || openingGeneration !== sessionGeneration()) return
    if (!currentLocator) throw error
    currentLocator = ''
    await rendition.display()
    saveFailure.value = '原阅读位置已失效，已打开书籍开头。'
  }
  console.info('电子书已在禁用脚本的沙箱中打开')
}

/** 将嵌套目录转换为可选择的章节列表。 */
function flattenNavigation(items: NavItem[], depth: number = 0): NavItem[] {
  return items.flatMap((item: NavItem): NavItem[] => [{ ...item, label: `${'　'.repeat(Math.min(depth, 4))}${item.label}` }, ...flattenNavigation(item.subitems || [], depth + 1)])
}

/** 为电子书内容应用可读主题，不继承书籍中的外层样式。 */
function applyEpubTheme(): void {
  const dark: boolean = document.documentElement.dataset.theme === 'dark'
  rendition?.themes.default({ body: { color: paper.value ? '#3f3528 !important' : dark ? '#e2e5e9 !important' : '#29313b !important', background: 'transparent !important', 'font-family': 'Georgia, "Noto Serif SC", "Songti SC", serif !important', 'line-height': `${lineHeight.value} !important` }, a: { color: dark && !paper.value ? '#5eead4 !important' : '#0f766e !important' }, p: { 'line-height': `${lineHeight.value} !important` } })
  rendition?.themes.fontSize(`${fontSize.value}px`)
}

/** 监听当前可见文本段落或漫画页，保存稳定位置。 */
function observeProgress(): void {
  disconnectProgressObserver()
  if (!readerBody.value) return
  const generation: number = observationGeneration
  observer = new IntersectionObserver((entries: IntersectionObserverEntry[]): void => {
    if (closed || generation !== observationGeneration || openingGeneration !== sessionGeneration()) return
    if (props.item.type === 'comic') {
      if (comicAnchor === null) scheduleComicViewportUpdate()
      return
    }
    const visible: IntersectionObserverEntry | undefined = entries.filter((entry: IntersectionObserverEntry): boolean => entry.isIntersecting).sort((a: IntersectionObserverEntry, b: IntersectionObserverEntry): number => a.boundingClientRect.top - b.boundingClientRect.top)[0]
    if (!visible) return
    const index: number = Number((visible.target as HTMLElement).dataset.index)
    paragraphIndex.value = index
    void saveProgress()
  }, { root: readerBody.value, rootMargin: '-8% 0px -65% 0px', threshold: 0 })
  readerBody.value.querySelectorAll('[data-index]').forEach((element: Element): void => observer?.observe(element))
}

/** 漫画跳转到指定全书页码；连续模式仅挂载当前配置分组。 */
async function jumpPage(target: number): Promise<void> {
  if (!Number.isFinite(target) || !pages.value.length || closed || switchingChapter.value) return
  const navigation: number = ++comicNavigation
  clearComicAnchor()
  disconnectProgressObserver()
  pageIndex.value = Math.max(0, Math.min(pages.value.length - 1, Math.floor(target)))
  comicStart.value = comicMode.value === 'continuous' ? Math.floor(pageIndex.value / comicGroupSize.value) * comicGroupSize.value : pageIndex.value
  // 显式目标优先于组尾裁切或图片加载触发的可见性变化，直到用户主动滚动。
  if (comicMode.value === 'continuous') comicAnchor = pageIndex.value
  await nextTick()
  if (closed || switchingChapter.value || navigation !== comicNavigation || openingGeneration !== sessionGeneration()) return
  if (comicMode.value === 'continuous') {
    readerBody.value?.querySelector(`[data-index="${pageIndex.value}"]`)?.scrollIntoView({ block: 'start' })
    observeProgress()
  } else readerBody.value?.scrollTo({ top: 0 })
  void saveProgress(true)
}

/** 跳转到 TXT 段落并恢复内容视口。 */
async function jumpParagraph(target: number): Promise<void> {
  paragraphIndex.value = Math.max(0, Math.min((textBook.value?.paragraphs.length || 1) - 1, target))
  textBase = Math.floor(paragraphIndex.value / 80) * 80
  textStart.value = textBase
  await nextTick()
  if (closed || openingGeneration !== sessionGeneration()) return
  observeProgress()
  scrollToParagraph(paragraphIndex.value)
  showChapters.value = false
  void saveProgress(true)
}

/** 将指定文本段落滚动到阅读器视口。 */
function scrollToParagraph(index: number): void {
  readerBody.value?.querySelector(`[data-index="${index}"]`)?.scrollIntoView({ block: 'start' })
}

/** 在 EPUB 目录中定位到章节。 */
async function jumpEpub(href: string): Promise<void> {
  showChapters.value = false
  try { await rendition?.display(href); void saveProgress(true) }
  catch (error: unknown) { failure.value = errorMessage(error) }
}

/** 前后翻页，漫画越过可读章界时转为同方向切章。 */
async function turnPage(delta: -1 | 1, repeated: boolean = false): Promise<void> {
  if (isEpub.value) {
    try { if (delta > 0) await rendition?.next(); else await rendition?.prev(); void saveProgress(true) }
    catch (error: unknown) { failure.value = errorMessage(error) }
  } else if (props.item.type === 'comic') {
    if (busy.value || switchingChapter.value) return
    if (delta < 0 ? !hasPreviousComicPage.value : !hasNextComicPage.value) {
      // 按住方向键可以继续章内翻页，越过章界需要新的翻页动作。
      if (!repeated && (delta < 0 ? previousComicChapter.value : nextComicChapter.value)) await adjacentChapter(delta, true)
      return
    }
    // 从当前展示区间翻页，避免双页或连续模式的组内位置偏移翻页步长。
    const target: number = comicStart.value + delta * comicPageStep.value
    await jumpPage(target)
  }
  else await jumpParagraph(textStart.value + delta * 80)
}

/** 音视频元信息到达后只恢复一次进度，避免拖动时重复回跳。 */
function restoreMedia(): void {
  const player: HTMLMediaElement | null = media.value
  if (closed || !player) return
  if (props.item.type === 'video' && !videoRestorationConfirmed.value) return
  // 已确认的顺播可以在未知总时长下播放，但仍不得恢复或覆盖既有进度。
  if (props.item.type === 'video' && !videoRestorable.value) { void playVideoAfterRestore(); return }
  if (!Number.isFinite(player.duration) || player.duration <= 0) return
  playbackDuration.value = player.duration
  if (mediaRestored) return
  const previous: number = props.item.type === 'video' ? videoRetryPosition ?? props.item.progress?.position ?? 0 : props.item.progress?.position || 0
  if (previous > 0 && previous < player.duration - 0.25) player.currentTime = previous
  // 跳转完成前 progressSnapshot 会拒绝写入，避免网络较慢时把旧进度覆盖为零。
  mediaRestored = true
  if (props.item.type === 'video' && !player.seeking) void playVideoAfterRestore()
  if (props.item.type === 'music') mediaStatus.value = '原音直放 · 按需读取'
}

/** 切集交接完成后真正启动新节点，浏览器拒绝时保留可操作提示。 */
async function playVideoAfterRestore(): Promise<void> {
  const player: HTMLVideoElement | null = video.value
  if (!autoplayPending || closed || !player || player.readyState < 1 || !videoRestorationConfirmed.value || (videoRestorable.value && !mediaRestored) || player.seeking || openingGeneration !== sessionGeneration()) return
  autoplayPending = false
  autoplayMessage.value = ''
  try {
    await player.play()
    if (!closed && openingGeneration === sessionGeneration()) console.info('剧集连续播放已开始', { itemId: props.item.id })
  } catch (error: unknown) {
    if (!closed && openingGeneration === sessionGeneration()) autoplayMessage.value = '浏览器暂停了自动播放，请点击视频播放按钮继续。'
  }
}

/** 恢复旧位置的实际跳转结束后再开始续集，仍复用原进度队列。 */
function videoSeeked(): void {
  void saveProgress(true)
  if (mediaRestored) void playVideoAfterRestore()
}

/** 读取最新可播放相邻集，缺失、回收和权限变化由服务器统一过滤。 */
async function loadEpisodeContext(): Promise<VideoEpisodeContext | null> {
  if (closed || props.item.type !== 'video' || openingGeneration !== sessionGeneration()) return null
  episodeRequest?.abort()
  const request: AbortController = new AbortController()
  episodeRequest = request
  episodeLoading.value = true
  episodeFailure.value = ''
  try {
    const result: VideoEpisodeContext = await api<VideoEpisodeContext>(`/items/${props.item.id}/episode`, 'GET', undefined, request.signal)
    if (closed || request.signal.aborted || episodeRequest !== request || openingGeneration !== sessionGeneration()) return null
    episodeContext.value = result
    episodeContextLoaded.value = true
    return result
  } catch (error: unknown) {
    if (!closed && episodeRequest === request && openingGeneration === sessionGeneration() && !isAbort(error)) episodeFailure.value = `选集暂不可用：${errorMessage(error)}`
    return null
  } finally { if (episodeRequest === request && !closed) episodeLoading.value = false }
}

/** 获取真实目标后保存旧集并释放旧连接，再把播放意图交给新阅读器。 */
async function switchEpisode(target: Item | number): Promise<void> {
  const id: number = typeof target === 'number' ? target : target.id
  if (closed || switchingEpisode.value || id === props.item.id || openingGeneration !== sessionGeneration()) return
  const request: AbortController = new AbortController()
  switchRequest = request
  switchingEpisode.value = true
  episodeFailure.value = ''
  try {
    const result = await api<{ item: Item }>(`/items/${id}`, 'GET', undefined, request.signal)
    if (closed || request.signal.aborted || switchRequest !== request || openingGeneration !== sessionGeneration()) return
    if (result.item.type !== 'video' || result.item.missing) throw new Error('目标分集暂不可播放，请刷新选集列表。')
    const snapshot: ProgressSnapshot | null = progressSnapshot()
    // 在清空旧节点前关闭事件写入口，旧pause/ended不再改变新集的状态。
    closed = true
    closing.value = true
    releaseMedia()
    if (snapshot) await enqueueProgress(snapshot, true)
    else if (pendingProgress) await pendingProgress
    if (openingGeneration !== sessionGeneration()) return
    console.info('视频分集已交接，旧媒体连接已释放', { previousItemId: props.item.id, itemId: id })
    emit('navigate', result.item, true)
  } catch (error: unknown) {
    if (!closed && !isAbort(error) && openingGeneration === sessionGeneration()) episodeFailure.value = errorMessage(error)
  } finally { if (!closed && switchRequest === request) switchingEpisode.value = false }
}

/** 读取跨页章节关系，普通漫画返回空归属并保持原阅读能力。 */
async function loadChapterContext(): Promise<ComicChapterNavigation | null> {
  if (closed || props.item.type !== 'comic' || openingGeneration !== sessionGeneration()) return null
  chapterRequest?.abort()
  const request: AbortController = new AbortController()
  chapterRequest = request
  chapterLoading.value = true
  chapterFailure.value = ''
  try {
    const result: ComicChapterNavigation = await api<ComicChapterNavigation>(`/items/${props.item.id}/chapter`, 'GET', undefined, request.signal)
    if (closed || request.signal.aborted || chapterRequest !== request || openingGeneration !== sessionGeneration()) return null
    chapterContext.value = result
    return result
  } catch (error: unknown) {
    if (!closed && chapterRequest === request && openingGeneration === sessionGeneration() && !isAbort(error)) chapterFailure.value = `章节目录暂不可用：${errorMessage(error)}`
    return null
  } finally { if (chapterRequest === request && !closed) chapterLoading.value = false }
}

/** 由实时相邻关系选择目标，页脚跨章需要按边界定位。 */
interface AdjacentComicChapter {
  /** 前后章节方向。 */ delta: -1 | 1
  /** 是否由章内翻页到达章节边界。 */ throughPage: boolean
}

/** 串行查询邻章、授权目标和保存旧章进度，成功后交接原阅读器。 */
async function switchChapter(target: Item | AdjacentComicChapter): Promise<void> {
  if (closed || switchingChapter.value || chapterLoading.value || busy.value || openingGeneration !== sessionGeneration()) return
  // 捕获最后一帧真实滚动，随后锁定进度，防止切章提示的布局重排被记为翻页。
  updateComicProgress(false)
  preserveComicPosition = comicMode.value === 'continuous'
  const request: AbortController = new AbortController()
  switchRequest = request
  switchingChapter.value = true
  chapterFailure.value = ''
  try {
    let id: number | null
    let continuation: ComicReadingContinuation | undefined
    if ('delta' in target) {
      const context: ComicChapterNavigation | null = await loadChapterContext()
      if (!context?.chapter || closed || request.signal.aborted || openingGeneration !== sessionGeneration()) return
      id = target.delta === -1 ? context.previousItemId : context.nextItemId
      if (target.throughPage) {
        continuation = { startAt: target.delta === -1 ? 'last' : 'first', mode: comicMode.value, direction: direction.value, groupSize: comicGroupSize.value }
      }
    } else id = target.id
    if (id === null || id === props.item.id) return
    const result = await api<{ item: Item }>(`/items/${id}`, 'GET', undefined, request.signal)
    if (closed || request.signal.aborted || switchRequest !== request || openingGeneration !== sessionGeneration()) return
    if (result.item.type !== 'comic' || result.item.missing) throw new Error('目标章节暂不可读，请刷新目录。')
    const snapshot: ProgressSnapshot | null = progressSnapshot()
    // 双页末组可能显示两页，往前跨章时保存已翻过的实际末页。
    if (snapshot && continuation?.startAt === 'first' && comicMode.value === 'double') snapshot.position = pages.value.length - 1
    if (snapshot) await enqueueProgress(snapshot, true)
    else if (pendingProgress) await pendingProgress
    if (closed || request.signal.aborted || openingGeneration !== sessionGeneration()) return
    if (saveFailure.value) throw new Error('当前章节进度未保存，请重试切章。')
    closed = true
    releaseMedia()
    pages.value = []
    console.info('漫画章节已交接，旧章节请求和观察器已释放', { previousItemId: props.item.id, itemId: id, startAt: continuation?.startAt ?? 'saved' })
    emit('navigate', result.item, false, continuation)
  } catch (error: unknown) {
    if (!closed && !isAbort(error) && openingGeneration === sessionGeneration()) chapterFailure.value = errorMessage(error)
  } finally { if (!closed && switchRequest === request) switchingChapter.value = false }
}

/** 工具栏上下章恢复原进度，页脚或键盘越界时按翻页方向定位。 */
async function adjacentChapter(delta: -1 | 1, throughPage: boolean = false): Promise<void> {
  await switchChapter({ delta, throughPage })
}

/** 用户切换上下集前重新查询关系，不把当前列表分页当导航边界。 */
async function adjacentEpisode(direction: -1 | 1): Promise<void> {
  if (closed || switchingEpisode.value || episodeLoading.value) return
  const context: VideoEpisodeContext | null = await loadEpisodeContext()
  if (!context || closed || switchingEpisode.value) return
  const id: number | null = direction === -1 ? context.previousItemId : context.nextItemId
  if (id !== null) await switchEpisode(id)
}

/** 自然播完才尝试自动下一集，末集停留且不循环回第一集。 */
async function videoEnded(): Promise<void> {
  if (closed || switchingEpisode.value) return
  // 结束当时未开启连播，后续勾选不能追溯激活仍在等待进度保存的旧事件。
  const continueToNext: boolean = autoNext.value
  await saveProgress(true)
  if (closed || switchingEpisode.value || !continueToNext || !autoNext.value || openingGeneration !== sessionGeneration()) return
  const context: VideoEpisodeContext | null = await loadEpisodeContext()
  if (context?.nextItemId !== null && context?.nextItemId !== undefined && !closed && autoNext.value) await switchEpisode(context.nextItemId)
}

/** 将实际视频节点交给原有秒数快照流程，避免额外持久化实现。 */
function onVideoReady(player: HTMLVideoElement): void {
  if (!closed) video.value = player
}

/** 能力确认与可恢复性分别处理，索引FLV须先完成原位置恢复才自动开始。 */
function onVideoRestorable(enabled: boolean, confirmed: boolean): void {
  if (closed) return
  videoRestorable.value = enabled
  videoRestorationConfirmed.value = confirmed
  if (confirmed) restoreMedia()
}

/** 清理源之前先关闭进度门禁，防止暂停或清空事件覆盖旧位置。 */
function onVideoReset(position: number | null): void {
  mediaRestored = false
  videoRestorationConfirmed.value = false
  if (position !== null && Number.isFinite(position) && position >= 0) videoRetryPosition = position
}

/** 显示真实浏览器播放错误，不承诺不存在的转码能力。 */
function mediaError(): void {
  if (closed) return
  failure.value = props.item.type === 'music' ? '当前浏览器无法播放此音频，或文件暂不可读。音乐使用原音直放，暂不含转码。可下载后用兼容播放器打开，或将副本转为 MP3 / AAC。' : '当前浏览器无法播放此视频，或文件暂不可读。首版使用原画直放，不含转码。可下载后用兼容播放器打开，或将副本转为 H.264/AAC MP4。'
  mediaStatus.value = '播放失败'
}

/** 重新读取音视频源，保留正常的鉴权与浏览器按需请求流程。 */
function retryMedia(): void {
  if (closed) return
  if (props.item.type === 'video') { videoPlayer.value?.retry(); return }
  failure.value = ''
  mediaRestored = false
  mediaStatus.value = '正在重新连接…'
  media.value?.load()
}

/** 同一图片列表内切换，保持原列表上下文。 */
function adjacentImage(delta: number): void {
  const next: Item | undefined = props.imageItems?.[imageIndex.value + delta]
  if (next) emit('navigate', next)
}

/** 提供翻页键盘操作，输入字段不拦截默认行为。 */
function onKey(event: KeyboardEvent): void {
  if (event.target instanceof HTMLInputElement || event.target instanceof HTMLSelectElement || event.target instanceof HTMLTextAreaElement || event.altKey || event.ctrlKey || event.metaKey) return
  if (isPlayback.value || switchingChapter.value) return
  // 标题栏、章节目录或底部按钮的按键不是漫画正文滚动，不解除阅读位置保护。
  if (event.target instanceof Node && readerBody.value?.contains(event.target) && ['ArrowUp', 'ArrowDown', 'PageUp', 'PageDown', 'Home', 'End', ' '].includes(event.key)) onComicScrollIntent(event)
  if (event.key === 'ArrowRight' || event.key === 'ArrowLeft') {
    event.preventDefault()
    const delta: -1 | 1 = event.key === 'ArrowRight' ? 1 : -1
    if (props.item.type === 'image') adjacentImage(delta)
    else void turnPage(direction.value === 'rtl' ? (delta === 1 ? -1 : 1) : delta, event.repeat)
  }
}

watch([fontSize, lineHeight, paper], (): void => {
  try {
    localStorage.setItem('reader-font-size', String(fontSize.value))
    localStorage.setItem('reader-line-height', lineHeight.value)
    localStorage.setItem('reader-paper', String(paper.value))
  } catch (error: unknown) { console.warn('阅读偏好暂未保存，本次阅读设置已生效') }
  applyEpubTheme()
})
watch(comicMode, (): void => { void jumpPage(pageIndex.value) })
watch(autoNext, (enabled: boolean): void => {
  try { localStorage.setItem('reader-video-auto-next', String(enabled)) }
  catch (error: unknown) { console.warn('连续播放偏好暂未保存，本次设置已生效') }
})
onMounted((): void => {
  window.addEventListener('session-changing', stopForSessionChange)
  document.addEventListener('keydown', onKey)
  window.addEventListener('pagehide', flushProgress)
  if (props.item.type === 'music') console.info('音乐播放器已打开，使用鉴权按需读取')
  if (props.item.type === 'comic' || props.item.type === 'novel') void loadReadingData()
  if (props.item.type === 'video') void loadEpisodeContext()
  if (props.item.type === 'comic') void loadChapterContext()
})
onBeforeUnmount((): void => {
  if (!closed) flushProgress()
  closed = true
  releaseMedia()
  document.removeEventListener('keydown', onKey)
  window.removeEventListener('pagehide', flushProgress)
  window.removeEventListener('session-changing', stopForSessionChange)
})
</script>

<template>
  <DialogShell :title="`${typeLabels[item.type]}：${item.title}`" fullscreen hide-header @close="closeReader">
    <div class="reader-shell" :class="[{ 'reader-paper': paper && item.type === 'novel' }, `reader-${item.type}`]">
      <header class="reader-header">
        <button class="icon-button" aria-label="关闭阅读器，返回内容库" @click="closeReader"><Icon name="back" /></button>
        <div class="reader-title"><span>{{ typeLabels[item.type] }}</span><h2>{{ item.title }}</h2></div>
        <span v-if="isPlayback" class="reader-status">{{ mediaStatus }}</span>
        <!-- 与标题共用一行，横屏展开设置时也不额外挤占正文。 -->
        <button v-if="item.type === 'comic'" type="button" class="secondary-button comic-toolbar-toggle" :aria-label="comicToolbarExpanded ? '收起阅读工具栏' : '展开阅读工具栏'" :aria-expanded="comicToolbarExpanded" :aria-controls="comicToolbarID" @click="toggleComicToolbar"><Icon name="list" :size="16" />{{ comicToolbarExpanded ? '收起' : '工具栏' }}</button>
        <button class="icon-button" :aria-pressed="showInfo" aria-label="查看文件信息" @click="showInfo = !showInfo"><Icon name="info" /></button>
        <button class="icon-button" aria-label="关闭阅读器" @click="closeReader"><Icon name="close" /></button>
      </header>
      <div v-if="showInfo" class="reader-info"><span>{{ extension(item.relativePath) }} · {{ formatSize(item.size) }}</span><span>{{ item.relativePath }}</span><span v-if="item.type === 'video'">MP4 等按需读取原文件，FLV/TS 可由浏览器流式解封装；TS 解封装仅顺播，实际编码兼容性取决于浏览器。</span><OriginalDownloadButton :item="item" /></div>
      <div v-if="failure" class="reader-error error-box" role="alert"><Icon name="warning" /><span>{{ failure }}</span><button class="text-button" :disabled="switchingChapter" @click="retryReader">重试</button><OriginalDownloadButton v-if="isPlayback || item.type === 'image'" :item="item" /></div>
      <OriginalDownloadStatus compact />
      <p v-if="saveFailure" class="reader-save-error" role="status">{{ saveFailure }}</p><p v-if="closing" class="reader-save-error" role="status">正在保存进度…</p>
      <div v-if="item.type === 'video' && currentEpisode" class="video-episode-toolbar" aria-label="剧集播放控制"><div class="video-current-episode"><strong>{{ currentEpisode.seriesTitle }}</strong><span>{{ episodeLabel(currentEpisode) }}<span v-if="currentEpisode.episodeTitle"> · {{ currentEpisode.episodeTitle }}</span></span></div><div class="video-episode-controls"><button type="button" class="secondary-button" :disabled="switchingEpisode || episodeLoading || !episodeContext?.previousItemId" @click="adjacentEpisode(-1)"><Icon name="back" :size="16" />上一集</button><button type="button" class="secondary-button" :aria-expanded="showEpisodes" :disabled="switchingEpisode" @click="showEpisodes = !showEpisodes"><Icon name="list" :size="16" />选集</button><button type="button" class="secondary-button" :disabled="switchingEpisode || episodeLoading || !episodeContext?.nextItemId" @click="adjacentEpisode(1)">下一集<Icon name="chevron" :size="16" /></button><label class="video-auto-next"><input v-model="autoNext" type="checkbox" :disabled="switchingEpisode" />自动下一集</label></div></div>
      <p v-if="item.type === 'video' && (episodeFailure || autoplayMessage)" class="reader-save-error" role="status">{{ episodeFailure || autoplayMessage }}<button v-if="episodeFailure" type="button" class="text-button" :disabled="switchingEpisode || episodeLoading" @click="loadEpisodeContext">刷新选集</button></p>
      <div v-if="item.type === 'video' && currentEpisode && showEpisodes" class="video-episode-panel" aria-label="播放器选集"><VideoEpisodeList :series-id="currentEpisode.seriesId" :initial-season="currentEpisode.seasonNumber" :current-item-id="item.id" :show-details="false" :disabled="switchingEpisode" @play="switchEpisode" /></div>
      <p v-if="item.type === 'comic' && chapterFailure" class="reader-save-error" role="status">{{ chapterFailure }}<button type="button" class="text-button" :disabled="switchingChapter || chapterLoading" @click="loadChapterContext">刷新章节</button></p>
      <p v-if="switchingChapter" class="reader-save-error" role="status">正在保存当前章节并切换…</p>
      <!-- 正文与底部翻页独立挂载，折叠不重建已加载的漫画页或目录。 -->
      <div v-if="item.type === 'comic'" :id="comicToolbarID" class="comic-reader-controls" :class="{ 'is-collapsed': !comicToolbarExpanded }">
        <div v-if="chapterContext?.chapter" class="video-episode-toolbar" aria-label="漫集章节控制"><div class="video-current-episode"><strong>{{ chapterContext.chapter.seriesTitle }}</strong><span>{{ comicChapterLabel(chapterContext.chapter) }}</span></div><div class="video-episode-controls"><button type="button" class="secondary-button" :disabled="switchingChapter || chapterLoading || busy || chapterContext.previousItemId === null" @click="adjacentChapter(-1)"><Icon name="back" :size="16" />上一章</button><button type="button" class="secondary-button" :aria-expanded="showComicChapters" :disabled="switchingChapter || busy" @click="showComicChapters = !showComicChapters"><Icon name="list" :size="16" />章节目录</button><button type="button" class="secondary-button" :disabled="switchingChapter || chapterLoading || busy || chapterContext.nextItemId === null" @click="adjacentChapter(1)">下一章<Icon name="chevron" :size="16" /></button></div></div>
        <div v-if="chapterContext?.chapter && showComicChapters" class="video-episode-panel" aria-label="漫画选章"><ComicSeriesPanel :series-id="chapterContext.chapter.seriesId" :current-item-id="item.id" :show-heading="false" :show-details="false" :disabled="switchingChapter || chapterLoading || busy" @read="switchChapter" /></div>
        <div class="reader-toolbar" :inert="switchingChapter || undefined">
          <label>阅读模式<select v-model="comicMode"><option value="single">单页</option><option value="double">双页</option><option value="continuous">连续滚动（每组 {{ comicGroupSize }} 页）</option></select></label>
          <div v-if="comicMode === 'continuous'" class="comic-group-setting">
            <label for="comic-group-size">每组页数<input id="comic-group-size" :value="comicGroupSizeDraft" type="number" :min="minComicGroupSize" :max="maxComicGroupSize" step="1" inputmode="numeric" :aria-invalid="comicGroupSizeError ? 'true' : undefined" :aria-describedby="comicGroupSizeError ? 'comic-group-hint comic-group-error' : 'comic-group-hint'" @input="updateComicGroupSizeDraft" @change="applyComicGroupSize" @blur="applyComicGroupSize" /></label>
            <p id="comic-group-hint" class="comic-group-hint">默认 {{ defaultComicGroupSize }} 页，支持 {{ minComicGroupSize }}–{{ maxComicGroupSize }} 页；在此设备记住。</p>
            <p v-if="comicGroupSizeError" id="comic-group-error" class="comic-group-error" role="alert">{{ comicGroupSizeError }}</p>
          </div>
          <label>方向<select v-model="direction"><option value="ltr">从左到右</option><option value="rtl">从右到左</option></select></label>
          <label>页码<select :value="pageIndex" @change="jumpPage(Number(($event.target as HTMLSelectElement).value))"><option v-for="page in pages" :key="page.index" :value="page.index">{{ page.index + 1 }} / {{ pages.length }} · {{ page.name }}</option></select></label>
        </div>
      </div>
      <VideoPlayer v-if="item.type === 'video'" :key="item.id" ref="videoPlayer" :item="item" @ready="onVideoReady" @resetting="onVideoReset" @restorable="onVideoRestorable" @status="mediaStatus = $event" @loadedmetadata="restoreMedia" @durationchange="restoreMedia" @timeupdate="saveProgress()" @pause="saveProgress(true)" @seeked="videoSeeked" @ended="videoEnded" />
      <section v-else-if="item.type === 'music'" class="music-stage" aria-label="音乐播放器">
        <div class="music-player"><div class="music-artwork"><img v-if="!artworkFailed" :src="item.coverUrl" :alt="`${item.title} 的封面`" @error="artworkFailed = true" /><div v-else class="music-artwork-fallback" aria-hidden="true"><Icon name="music" :size="72" /></div></div><div class="music-player-copy"><span class="eyebrow">YOUR PRIVATE SOUNDTRACK</span><h3>{{ item.title }}</h3><p class="music-meta">{{ extension(item.relativePath) }}<span>·</span>{{ formatDuration(playbackDuration) }}<span>·</span>{{ formatSize(item.size) }}</p><audio ref="audio" :src="fileUrl" :aria-label="`播放音乐：${item.title}`" controls preload="metadata" @loadedmetadata="restoreMedia" @durationchange="restoreMedia" @waiting="mediaStatus = '缓冲中…'" @playing="mediaStatus = '原音直放 · 按需读取'" @canplay="mediaStatus = '原音直放 · 按需读取'" @error="mediaError" @timeupdate="saveProgress()" @pause="saveProgress(true)" @seeked="saveProgress(true)" @ended="saveProgress(true)" /><p class="music-playback-note" role="status"><Icon name="music" :size="16" />{{ mediaStatus }}</p><p class="field-hint">音乐保存在你的 NAS，按需读取原文件。退出播放器后停止播放，并保存当前进度。</p><OriginalDownloadButton :item="item" /></div></div>
      </section>
      <template v-else-if="item.type === 'image'">
        <div class="image-controls"><button class="secondary-button" :disabled="imageIndex <= 0" @click="adjacentImage(-1)"><Icon name="back" />上一张</button><label>缩放<select v-model.number="imageZoom"><option :value="1">适应窗口</option><option :value="1.5">150%</option><option :value="2">200%</option><option :value="3">300%</option></select></label><button class="secondary-button" :disabled="imageIndex < 0 || imageIndex >= (imageItems?.length || 0) - 1" @click="adjacentImage(1)">下一张<Icon name="chevron" /></button></div>
        <div class="image-stage"><img :key="imagePreviewAttempt" :src="imagePreviewUrl" :alt="item.title" :style="{ maxWidth: imageZoom === 1 ? '100%' : 'none', maxHeight: imageZoom === 1 ? '100%' : 'none', width: imageZoom === 1 ? 'auto' : `${imageZoom * 100}%` }" @error="failure = '无法显示图片预览。可重试或尝试下载原图。'" /></div>
      </template>
      <template v-else>
        <div v-if="item.type === 'novel'" class="reader-toolbar">
          <button class="secondary-button" :aria-expanded="showChapters" @click="showChapters = !showChapters"><Icon name="list" />目录</button><label>字号<select v-model.number="fontSize"><option v-for="size in [16, 18, 20, 22, 24, 28, 32]" :key="size" :value="size">{{ size }}</option></select></label><label>行距<select v-model="lineHeight"><option value="1.6">紧凑</option><option value="1.9">舒适</option><option value="2.2">宽松</option></select></label><button class="secondary-button" :aria-pressed="paper" @click="paper = !paper">{{ paper ? '应用主题' : '纸色阅读' }}</button><label v-if="!isEpub">编码<select v-model="encoding" @change="loadReadingData"><option value="">自动</option><option value="utf-8">UTF-8</option><option value="gb18030">GB18030</option></select></label>
        </div>
        <div v-if="showChapters && item.type === 'novel'" class="chapter-panel"><h3>目录</h3><template v-if="isEpub"><button v-for="chapter in epubNavigation" :key="chapter.id + chapter.href" @click="jumpEpub(chapter.href)">{{ chapter.label }}</button><p v-if="!epubNavigation.length" class="muted">书籍未提供目录，可以使用翻页按钮。</p></template><template v-else><button v-for="chapter in textBook?.chapters || []" :key="chapter.index" @click="jumpParagraph(chapter.index)">{{ chapter.title }}</button><button v-if="!textBook?.chapters.length" @click="jumpParagraph(0)">全文开始</button></template></div>
        <div ref="readerBody" class="reader-body" :tabindex="item.type === 'comic' ? 0 : undefined" :inert="switchingChapter || undefined" :style="{ '--reader-font-size': `${fontSize}px`, '--reader-line-height': lineHeight }" :aria-busy="busy" @scroll.passive="onReaderScroll" @wheel.passive="onComicScrollIntent" @touchmove.passive="onComicScrollIntent" @pointerdown="onReaderPointerDown">
          <p v-if="busy" class="reader-loading" role="status">正在准备{{ isEpub ? '电子书' : typeLabels[item.type] }}…</p>
          <!-- 电子书宿主独立挂载，加载提示绝不影响 renderTo 的 DOM 与尺寸。 -->
          <div v-if="item.type === 'novel' && isEpub" ref="bookHost" class="epub-host" />
          <div v-if="item.type === 'comic'" class="comic-pages" :class="[`comic-${comicMode}`, { 'comic-rtl': direction === 'rtl' }]">
            <figure v-for="page in displayedPages" :key="page.index" :data-index="comicMode === 'continuous' ? page.index : undefined"><ComicPageImage :page="page" :total="pages.length" :eager="page.index === pageIndex" @loaded="comicPageLoaded" @failed="failure = '部分页面无法读取，请检查漫画文件是否完整。'" /></figure>
          </div>
          <article v-else-if="textBook && !isEpub" class="text-page"><p v-if="textBook.truncated" class="error-box">文本超过读取限额，仅展示部分内容，请拆分为较小文件。</p><p v-for="(paragraph, index) in displayedParagraphs" :key="textStart + index" :data-index="textStart + index">{{ paragraph }}</p><p v-if="!textBook.paragraphs.length" class="muted">此文件没有可读取的正文。</p></article>
        </div>
        <footer class="reader-footer">
          <button type="button" class="secondary-button" :disabled="busy || switchingChapter || (!isEpub && (item.type === 'comic' ? !hasPreviousComicPage && (!previousComicChapter || chapterLoading) : textStart <= 0))" @click="turnPage(-1)"><Icon name="back" />上一{{ previousComicChapter ? '章' : item.type === 'comic' && comicMode === 'continuous' ? '组' : '页' }}</button>
          <span>{{ item.type === 'comic' ? `${Math.min(pageIndex + 1, pages.length)} / ${pages.length} 页` : isEpub ? `第 ${Math.min(Math.floor(epubPosition) + 1, epubTotal)} / ${epubTotal} 节` : `${Math.min(paragraphIndex + 1, totalPosition)} / ${totalPosition} 段` }}</span>
          <button type="button" class="secondary-button" :disabled="busy || switchingChapter || (!isEpub && (item.type === 'comic' ? !hasNextComicPage && (!nextComicChapter || chapterLoading) : textStart + 80 >= totalPosition))" @click="turnPage(1)">下一{{ nextComicChapter ? '章' : item.type === 'comic' && comicMode === 'continuous' ? '组' : '页' }}<Icon name="chevron" /></button>
        </footer>
      </template>
    </div>
  </DialogShell>
</template>

<style scoped>
.comic-toolbar-toggle { display: none; }
.comic-reader-controls { display: contents; }
@media (max-width: 700px), (max-height: 540px) and (orientation: landscape) {
  .comic-toolbar-toggle { display: inline-flex; flex: 0 0 auto; min-width: 44px; min-height: 44px; gap: 5px; padding: 6px 8px; white-space: nowrap; font-size: 12px; }
  .comic-toolbar-toggle[aria-expanded="true"] { border-color: var(--accent); }
  .comic-reader-controls { display: block; flex: 0 0 auto; max-height: 45%; overflow: auto; }
  .comic-reader-controls.is-collapsed { display: none; }
  .comic-reader-controls .video-episode-panel { max-height: none; overflow: visible; }
}
.video-episode-toolbar { flex: 0 0 auto; display: flex; align-items: center; flex-wrap: wrap; gap: 12px 24px; padding: 12px 24px; border-bottom: 1px solid var(--line); background: var(--surface); min-width: 0; }
.video-current-episode { flex: 1 1 180px; min-width: 0; display: flex; flex-direction: column; gap: 5px; }
.video-current-episode strong { font-size: 14px; overflow-wrap: anywhere; }
.video-current-episode > span { font-size: 12px; color: var(--muted); overflow-wrap: anywhere; }
.video-episode-controls { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; }
.video-episode-controls > button { min-height: 44px; font-size: 12px; padding: 8px 12px; }
.video-auto-next { display: inline-flex; align-items: center; min-height: 44px; gap: 8px; font-size: 12px; white-space: nowrap; cursor: pointer; }
.video-auto-next input { accent-color: var(--accent); width: 18px; height: 18px; margin: 0; }
.video-episode-panel { flex: 0 1 40%; min-height: 0; max-height: 40vh; overflow: auto; padding: 12px 24px; border-bottom: 1px solid var(--line); background: var(--surface); }
@media (max-width: 640px) {
  .video-episode-toolbar { gap: 8px; padding: 10px 12px; }
  .video-current-episode { flex-basis: 100%; }
  .video-episode-controls { gap: 6px; width: 100%; }
  .video-episode-controls > button { padding: 8px 10px; }
  .video-auto-next { margin-left: auto; }
  .video-episode-panel { padding: 8px 12px; }
}
@media (max-height: 540px) and (orientation: landscape) {
  .video-episode-toolbar { padding: 6px 12px; gap: 8px; }
  .video-current-episode { flex-basis: 150px; }
  .video-current-episode > span { display: none; }
}
</style>
