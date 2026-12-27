import { nextTick, ref, useTemplateRef } from 'vue'
import type { Ref } from 'vue'
import type Book from 'epubjs/types/book'
import type { NavItem } from 'epubjs/types/navigation'
import type Rendition from 'epubjs/types/rendition'
import type { Location } from 'epubjs/types/rendition'
import { errorMessage } from '../../utils/api'
import { fetchEpub, sanitizeEpubSection } from './epub-safety'
import type { Progress } from '../../types/media'

interface EpubReaderOptions {
  /** 已鉴权的电子书源。 */
  fileUrl: Readonly<Ref<string>>
  /** 打开时的已保存位置。 */
  progress: Progress | null
  /** 显示给用户的正文加载错误。 */
  failure: Ref<string>
  /** 设备首选的字体大小。 */
  fontSize: Ref<number>
  /** 设备首选的行距。 */
  lineHeight: Ref<string>
  /** 是否启用纸张背景。 */
  paper: Ref<boolean>
  /** 当前阅读器和打开时的会话是否仍有效。 */
  current(): boolean
  /** 将位置变化交给阅读器的统一保存队列。 */
  saveProgress(force?: boolean): Promise<void>
  /** 当旧定位符失效时通知阅读器显示提示。 */
  onInvalidLocator(): void
}

interface EpubReader {
  /** 展开后的章节目录。 */
  epubNavigation: Ref<NavItem[]>
  /** 章节内进度折算后的当前位置。 */
  epubPosition: Ref<number>
  /** 可阅读的章节总数。 */
  epubTotal: Ref<number>
  /** 由渲染器返回的 CFI 定位符。 */
  locator: Ref<string>
  /** 下载并打开 EPUB。 */
  openEpub(signal: AbortSignal): Promise<void>
  /** 根据目录跳转到章节。 */
  jumpEpub(href: string): Promise<void>
  /** 翻到相邻页。 */
  turnEpub(delta: -1 | 1): Promise<void>
  /** 将阅读偏好写入章节沙箱。 */
  applyEpubTheme(): void
  /** 释放渲染实例和电子书。 */
  releaseEpub(): void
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

/** 将嵌套目录转换为可选择的章节列表。 */
function flattenNavigation(items: NavItem[], depth: number = 0): NavItem[] {
  return items.flatMap((item: NavItem): NavItem[] => [{ ...item, label: `${'　'.repeat(Math.min(depth, 4))}${item.label}` }, ...flattenNavigation(item.subitems || [], depth + 1)])
}

/** 管理单本受限 EPUB 的读取、沙箱渲染与书内定位。 */
export function useEpubReader(options: EpubReaderOptions): EpubReader {
  const { fileUrl, progress, failure, fontSize, lineHeight, paper, saveProgress } = options
  const bookHost = useTemplateRef<HTMLElement>('bookHost')
  const epubNavigation = ref<NavItem[]>([])
  const epubPosition = ref<number>(progress?.position || 0)
  const epubTotal = ref<number>(progress?.total || 1)
  const locator = ref<string>(progress?.locator || '')
  let epubBook: Book | null = null
  let rendition: Rendition | null = null

  /** 加载安全受限 EPUB，脚本始终禁用且不请求外部资源。 */
  async function openEpub(signal: AbortSignal): Promise<void> {
    const data: ArrayBuffer = await fetchEpub(fileUrl.value, signal)
    const { default: ePub } = await import('epubjs')
    if (!options.current() || signal.aborted) return
    const book: Book = ePub({ replacements: 'blobUrl', openAs: 'binary' })
    epubBook = book
    try { await withReadTimeout(book.open(data, 'binary'), signal) }
    catch (error: unknown) {
      if (epubBook === book) releaseEpub()
      throw error
    }
    if (!options.current() || signal.aborted || epubBook !== book) return
    // 在章节进入 iframe 前清理；沙箱禁用脚本，CSP 禁止外部连接。
    book.spine.hooks.serialize.register(sanitizeEpubSection)
    const navigation = await withReadTimeout(book.loaded.navigation, signal)
    if (!options.current() || signal.aborted || epubBook !== book) return
    epubNavigation.value = flattenNavigation(navigation.toc)
    epubTotal.value = Math.max(1, book.packaging.spine.length)
    await nextTick()
    if (!options.current() || signal.aborted || epubBook !== book) return
    if (!bookHost.value) throw new Error('电子书容器尚未就绪')
    rendition = book.renderTo(bookHost.value, { width: '100%', height: '100%', flow: 'paginated', spread: 'none', allowScriptedContent: false })
    const currentRendition: Rendition = rendition
    rendition.on('relocated', (location: Location): void => {
      if (rendition !== currentRendition || signal.aborted || !options.current()) return
      locator.value = location.start.cfi
      epubPosition.value = location.atEnd ? epubTotal.value : location.start.index + ((location.start.displayed.page - 1) / Math.max(1, location.start.displayed.total))
      void saveProgress(location.atEnd)
    })
    rendition.on('displayError', (error: unknown): void => {
      if (rendition === currentRendition && !signal.aborted && options.current()) failure.value = `章节加载失败：${errorMessage(error)}`
    })
    applyEpubTheme()
    try { await currentRendition.display(locator.value || undefined) }
    catch (error: unknown) {
      if (!options.current() || signal.aborted || rendition !== currentRendition) return
      if (!locator.value) throw error
      locator.value = ''
      await currentRendition.display()
      if (options.current() && !signal.aborted && rendition === currentRendition) options.onInvalidLocator()
    }
    console.info('电子书已在禁用脚本的沙箱中打开')
  }

  /** 为电子书内容应用可读主题，不继承书籍中的外层样式。 */
  function applyEpubTheme(): void {
    const dark: boolean = document.documentElement.dataset.theme === 'dark'
    rendition?.themes.default({ body: { color: paper.value ? '#3f3528 !important' : dark ? '#e2e5e9 !important' : '#29313b !important', background: 'transparent !important', 'font-family': 'Georgia, "Noto Serif SC", "Songti SC", serif !important', 'line-height': `${lineHeight.value} !important` }, a: { color: dark && !paper.value ? '#5eead4 !important' : '#0f766e !important' }, p: { 'line-height': `${lineHeight.value} !important` } })
    rendition?.themes.fontSize(`${fontSize.value}px`)
  }

  /** 在 EPUB 目录中定位到章节。 */
  async function jumpEpub(href: string): Promise<void> {
    const active: Rendition | null = rendition
    try {
      await active?.display(href)
      if (options.current() && rendition === active) void saveProgress(true)
    } catch (error: unknown) {
      if (options.current() && rendition === active) failure.value = errorMessage(error)
    }
  }

  /** 通过电子书引擎移动一页，再把位置交回同一个保存入口。 */
  async function turnEpub(delta: -1 | 1): Promise<void> {
    const active: Rendition | null = rendition
    try {
      if (delta > 0) await active?.next()
      else await active?.prev()
      if (options.current() && rendition === active) void saveProgress(true)
    } catch (error: unknown) {
      if (options.current() && rendition === active) failure.value = errorMessage(error)
    }
  }

  /** 释放沙箱和对象 URL，避免下次读取仍绑定旧章节。 */
  function releaseEpub(): void {
    const previousRendition: Rendition | null = rendition
    const previousBook: Book | null = epubBook
    rendition = null
    epubBook = null
    previousRendition?.destroy()
    previousBook?.destroy()
  }

  return { epubNavigation, epubPosition, epubTotal, locator, openEpub, jumpEpub, turnEpub, applyEpubTheme, releaseEpub }
}
