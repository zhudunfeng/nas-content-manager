import { computed, nextTick, ref, useId, watch } from 'vue'
import type { ComputedRef, Ref } from 'vue'
import { api } from '../../utils/api'
import { defaultComicImageConcurrency, maxComicImageConcurrency, minComicImageConcurrency, setComicImageConcurrency } from './comic-image-queue'
import type { ComicReadingContinuation } from './comic-series'
import type { ComicPage } from './types'
import type { Item } from '../../types/media'
import { readReaderPreference } from '../reader/reader-preference'

interface ComicPagesOptions {
  /** 本次章内阅读的漫画。 */
  item: Item
  /** 跨章翻页时沿用的设备偏好和落点。 */
  continuation?: ComicReadingContinuation
  /** 挂载当前漫画页的阅读区。 */
  readerBody: Ref<HTMLElement | null>
  /** 当前是否读取页目录。 */
  busy: Ref<boolean>
  /** 是否正在交接本章和下一章。 */
  switchingChapter: Ref<boolean>
  /** 是否已关闭阅读器。 */
  isClosed(): boolean
  /** 当前账号是否仍有效。 */
  current(): boolean
  /** 解除旧漫画或文本节点的进度观察。 */
  disconnectProgressObserver(): void
  /** 观察当前组内真实的视口变化。 */
  observeProgress(): void
  /** 将全书页码的变化交给统一的进度队列。 */
  saveProgress(force?: boolean): Promise<void>
}

interface ComicPages {
  /** 当前读取到的全书页目录。 */
  pages: Ref<ComicPage[]>
  /** 当前全书页码，零基。 */
  pageIndex: Ref<number>
  /** 当前显示区间的零基首页。 */
  comicStart: Ref<number>
  /** 单页、双页或连续模式。 */
  comicMode: Ref<ComicReadingContinuation['mode']>
  /** 从左到右或从右到左的翻页方向。 */
  direction: Ref<ComicReadingContinuation['direction']>
  /** 设备配置的连续阅读组大小。 */
  comicGroupSize: Ref<number>
  /** 连续组大小输入草稿和相邻错误信息。 */
  comicGroupSizeDraft: Ref<string>
  /** 连续组大小输入的就近错误。 */
  comicGroupSizeError: Ref<string>
  /** 当前漫画图片读取并发，存储为设备级阅读偏好。 */
  comicImageConcurrency: Ref<number>
  /** 本次阅读中的工具栏显示状态与无障碍控件标识。 */
  comicToolbarExpanded: Ref<boolean>
  /** 与折叠按钮配对的控件标识。 */
  comicToolbarID: string
  /** 从显示区间起点计算的翻页步长。 */
  comicPageStep: ComputedRef<number>
  /** 当前组内已经选择展示的页。 */
  displayedPages: ComputedRef<ComicPage[]>
  /** 当前章是否还有上一页或上一组。 */
  hasPreviousComicPage: ComputedRef<boolean>
  /** 当前章是否还有下一页或下一组。 */
  hasNextComicPage: ComputedRef<boolean>
  /** 查询目录并应用当前章初始位置。 */
  loadComicPages(signal: AbortSignal): Promise<void>
  /** 保留原生数字输入内容。 */
  updateComicGroupSizeDraft(event: Event): void
  /** 校验后应用本次组大小。 */
  applyComicGroupSize(): void
  /** 校验并即时应用漫画图片读取并发。 */
  applyComicImageConcurrency(event: Event): void
  /** 打开或关闭漫画工具栏。 */
  toggleComicToolbar(): void
  /** 某一页图片完成加载时重新对齐。 */
  comicPageLoaded(): void
  /** 标记滚动带来的视口变化。 */
  onReaderScroll(): void
  /** 识别真实触摸、滚轮或键盘输入。 */
  onComicScrollIntent(event: Event): void
  /** 识别鼠标拖动滚动条的操作。 */
  onReaderPointerDown(event: PointerEvent): void
  /** 刷新几何位置并可选地提交进度。 */
  updateComicProgress(save?: boolean): void
  /** 保护页码免受工具栏或切章提示改变可见高度的影响。 */
  protectComicPosition(): void
  /** 清理旧跳页及浏览器帧状态。 */
  resetComicViewport(): void
  /** 跳转到指定的全书位置。 */
  jumpPage(target: number): Promise<void>
}

/** 连续阅读未设置时每组挂载的页数。 */
export const defaultComicGroupSize: number = 300
/** 每组至少包含一页，避免产生空组。 */
export const minComicGroupSize: number = 1
/** 限制单组挂载数量，避免自定义值无限扩大页面节点。 */
export const maxComicGroupSize: number = 1000
/** 仅存储设备阅读偏好，不包含账号或漫画业务状态。 */
const comicGroupSizeKey: string = 'reader-comic-group-size'
/** 漫画图片并发只保存在当前设备，不绑定账号或具体漫画。 */
const comicImageConcurrencyKey: string = 'reader-comic-image-concurrency'

/** 管理漫画分页、滚动锚定和只影响本设备的分组偏好。 */
export function useComicPages(options: ComicPagesOptions): ComicPages {
  const { item, continuation, readerBody, busy, switchingChapter, isClosed, current, disconnectProgressObserver, observeProgress, saveProgress } = options
  /** 窄屏工具栏只在本次阅读器打开期间记住展开状态。 */
  const comicToolbarExpanded = ref<boolean>(false)
  const comicToolbarID: string = `comic-reader-controls-${useId()}`
  /** 工具栏或切章提示可能改变视口高度，真实翻页或滚动才解除进度保护。 */
  let preserveComicPosition: boolean = false
  const pages = ref<ComicPage[]>([])
  /** 页面目录首次成功加载后消费边界落点，重试页图时沿用实际页码。 */
  let comicStartAt: ComicReadingContinuation['startAt'] | undefined = continuation?.startAt
  const pageIndex = ref<number>(comicStartAt ? 0 : Math.max(0, Math.floor(item.progress?.position || 0)))
  const comicMode = ref<ComicReadingContinuation['mode']>(continuation?.mode ?? 'continuous')
  /** 当前已校验并生效的连续阅读分组页数。 */
  const comicGroupSize = ref<number>(continuation?.groupSize ?? readComicGroupSize())
  /** 与已生效配置分离的输入草稿，非法值不能改变当前分组。 */
  const comicGroupSizeDraft = ref<string>(String(comicGroupSize.value))
  /** 分组配置的就近校验提示。 */
  const comicGroupSizeError = ref<string>('')
  /** 当前设备已校验的图片读取并发设置。 */
  const comicImageConcurrency = ref<number>(readComicImageConcurrency())
  setComicImageConcurrency(comicImageConcurrency.value)
  const direction = ref<ComicReadingContinuation['direction']>(continuation?.direction ?? 'ltr')
  /** 每次漫画跳页都递增，快速连续跳页时仅最后一次安排滚动与保存。 */
  let comicNavigation: number = 0
  /** 显式跳页目标保持到用户滚动，避免懒加载和组尾裁切覆盖目标进度。 */
  let comicAnchor: number | null = null
  /** 同一帧合并图片重排后的对齐或可见页计算。 */
  let comicViewportFrame: number | null = null
  /** 当前展示的首页，双页末组和连续分组内的阅读位置可晚于此页。 */
  const comicStart = ref<number>(pageIndex.value)
  /** 各模式沿用当前展示的页数与翻页步长。 */
  const comicPageStep = computed<number>((): number => comicMode.value === 'continuous' ? comicGroupSize.value : comicMode.value === 'double' ? 2 : 1)
  const displayedPages = computed<ComicPage[]>((): ComicPage[] => pages.value.slice(comicStart.value, comicStart.value + comicPageStep.value))
  /** 翻页边界使用展示区间，组内阅读位置仍按实际页保存。 */
  const hasPreviousComicPage = computed<boolean>((): boolean => comicStart.value > 0)
  const hasNextComicPage = computed<boolean>((): boolean => comicStart.value + comicPageStep.value < pages.value.length)

  /** 读取漫画页目录，成功时应用跨章落点或既有阅读页码。 */
  async function loadComicPages(signal: AbortSignal): Promise<void> {
    const result = await api<{ pages: ComicPage[] }>(`/items/${item.id}/comic`, 'GET', undefined, signal)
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
  }

  /** 解析有界整数页数，空值、小数与越界值均不能成为分组配置。 */
  function parseComicGroupSize(value: string | null): number | null {
    if (value === null || value.trim() === '') return null
    const size: number = Number(value)
    return Number.isInteger(size) && size >= minComicGroupSize && size <= maxComicGroupSize ? size : null
  }

  /** 读取设备分组偏好，损坏配置或存储不可用时仍可正常阅读。 */
  function readComicGroupSize(): number {
    return parseComicGroupSize(readReaderPreference(comicGroupSizeKey)) ?? defaultComicGroupSize
  }

  /** 读取设备图片并发偏好，无效值或存储不可用时使用默认值。 */
  function readComicImageConcurrency(): number {
    const preference: string | null = readReaderPreference(comicImageConcurrencyKey)
    const concurrency: number = Number(preference)
    return preference !== null && Number.isInteger(concurrency) && concurrency >= minComicImageConcurrency && concurrency <= maxComicImageConcurrency
      ? concurrency
      : defaultComicImageConcurrency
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

  /** 即时调整队列并发并安全记住本设备的漫画阅读偏好。 */
  function applyComicImageConcurrency(event: Event): void {
    if (!(event.target instanceof HTMLSelectElement)) return
    const concurrency: number = Number(event.target.value)
    if (!Number.isInteger(concurrency) || concurrency < minComicImageConcurrency || concurrency > maxComicImageConcurrency) {
      event.target.value = String(comicImageConcurrency.value)
      return
    }
    if (concurrency === comicImageConcurrency.value) return
    comicImageConcurrency.value = concurrency
    setComicImageConcurrency(concurrency)
    try { localStorage.setItem(comicImageConcurrencyKey, String(concurrency)) }
    catch (error: unknown) { console.warn('漫画图片并发偏好暂未保存，本次阅读设置已生效') }
    console.info('漫画图片读取并发已更新', { concurrentImages: concurrency })
  }

  /** 标记真实图片已到达，让横图页码紧贴实际图像而非占位留白。 */
  function comicPageLoaded(): void {
    scheduleComicViewportUpdate()
  }

  /** 展开或折叠控件，不重建阅读正文或把视口高度变化写入进度。 */
  function toggleComicToolbar(): void {
    protectComicPosition()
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
      if (isClosed() || switchingChapter.value || navigation !== comicNavigation || !current() || item.type !== 'comic' || comicMode.value !== 'continuous' || comicViewportFrame !== null) return
      comicViewportFrame = requestAnimationFrame((): void => {
        comicViewportFrame = null
        if (isClosed() || switchingChapter.value || navigation !== comicNavigation || !current() || comicMode.value !== 'continuous') return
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
    if (switchingChapter.value || !event.isTrusted || item.type !== 'comic' || comicMode.value !== 'continuous') return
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

  /** 漫画跳转到指定全书页码；连续模式仅挂载当前配置分组。 */
  async function jumpPage(target: number): Promise<void> {
    if (!Number.isFinite(target) || !pages.value.length || isClosed() || switchingChapter.value) return
    const navigation: number = ++comicNavigation
    clearComicAnchor()
    disconnectProgressObserver()
    pageIndex.value = Math.max(0, Math.min(pages.value.length - 1, Math.floor(target)))
    comicStart.value = comicMode.value === 'continuous' ? Math.floor(pageIndex.value / comicGroupSize.value) * comicGroupSize.value : pageIndex.value
    // 显式目标优先于组尾裁切或图片加载触发的可见性变化，直到用户主动滚动。
    if (comicMode.value === 'continuous') comicAnchor = pageIndex.value
    await nextTick()
    if (isClosed() || switchingChapter.value || navigation !== comicNavigation || !current()) return
    if (comicMode.value === 'continuous') {
      readerBody.value?.querySelector(`[data-index="${pageIndex.value}"]`)?.scrollIntoView({ block: 'start' })
      observeProgress()
    } else readerBody.value?.scrollTo({ top: 0 })
    void saveProgress(true)
  }

  /** 仅在连续模式等待真实用户滚动来解除保护。 */
  function protectComicPosition(): void {
    preserveComicPosition = comicMode.value === 'continuous'
  }

  /** 让释放或重试之前已经排队的布局操作全部失效。 */
  function resetComicViewport(): void {
    comicNavigation++
    clearComicAnchor()
  }

  watch(comicMode, (): void => { void jumpPage(pageIndex.value) })

  return {
    pages, pageIndex, comicStart, comicMode, direction, comicGroupSize, comicGroupSizeDraft, comicGroupSizeError, comicImageConcurrency,
    comicToolbarExpanded, comicToolbarID, comicPageStep, displayedPages, hasPreviousComicPage, hasNextComicPage,
    loadComicPages, updateComicGroupSizeDraft, applyComicGroupSize, applyComicImageConcurrency, toggleComicToolbar, comicPageLoaded, onReaderScroll,
    onComicScrollIntent, onReaderPointerDown, updateComicProgress, protectComicPosition, resetComicViewport, jumpPage,
  }
}
