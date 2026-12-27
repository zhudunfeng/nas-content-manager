import { computed, ref, watch } from 'vue'
import type { ComputedRef, Ref } from 'vue'
import { api, isAbort } from '../../../utils/api'
import type { CollectionJMComicItem, CollectionJMComicOrder, CollectionJMComicPage, CollectionJMComicTime } from './types'
import { useCollectionSearchSelection } from '../useCollectionSearchSelection'
import type { CollectionSearchSelection } from '../useCollectionSearchSelection'

/** 搜索读取依赖当前来源、限制和弹窗可操作状态。 */
interface SearchContext {
  /** 当前漫画来源。 */ sourceId: () => string
  /** 弹窗是否正在处理或已锁定提交。 */ busyOrLocked: () => boolean
  /** 当前来源是否不可用。 */ unavailable: () => boolean
  /** 批量勾选预算。 */ batchLimit: () => number
  /** 关键词字符预算。 */ keywordLimit: () => number
  /** 可查询的最大页码。 */ searchPageLimit: () => number
  /** 清理旧结果对应的封面。 */ clearResultCover: () => void
  /** 格式化安全的搜索错误。 */ errorMessage: (failure: unknown) => string
}

/** 搜索表单、翻页和有界的跨页选择。 */
export interface JMComicSearch extends Pick<CollectionSearchSelection<CollectionJMComicItem>,
  'searchSelection' | 'selectedSearchIds' | 'unselectedPageItems' | 'pageSelectionOverLimit' | 'clearSearchSelection' | 'selectSearchPage'> {
  /** 输入的搜索关键词。 */ query: Ref<string>
  /** 搜索结果排序方式。 */ orderBy: Ref<CollectionJMComicOrder>
  /** 搜索时间范围。 */ time: Ref<CollectionJMComicTime>
  /** 最近一次成功结果。 */ result: Ref<CollectionJMComicPage | null>
  /** 当前查询反馈。 */ searchError: Ref<string>
  /** 当前是否在读取搜索结果。 */ searching: Ref<boolean>
  /** 正在读取的翻页目标。 */ pendingPage: Ref<number | null>
  /** 跳转输入草稿。 */ pageDraft: Ref<string>
  /** 跳转或读取失败反馈。 */ pageError: Ref<string>
  /** 跳转草稿格式是否无效。 */ invalidPageDraft: Ref<boolean>
  /** 来源明确公布的总页数。 */ knownPageCount: ComputedRef<number | undefined>
  /** 可跳转的最大页码。 */ pageJumpLimit: ComputedRef<number>
  /** 当前是否禁止翻页。 */ paginationBlocked: ComputedRef<boolean>
  /** 能否读上一页。 */ canGoPrevious: ComputedRef<boolean>
  /** 能否读下一页。 */ canGoNext: ComputedRef<boolean>
  /** 勾选或取消单本漫画。 */ toggleSearchAlbum: (item: CollectionJMComicItem, event: Event) => void
  /** 取消单本漫画。 */ removeSearchAlbum: (id: string) => void
  /** 取消正在进行的读取。 */ stopSearch: () => void
  /** 取消查询并清除当前结果，保留跨页选择。 */ clearSearch: () => void
  /** 清除分页反馈。 */ clearPageFeedback: () => void
  /** 搜索来源或条件失效时清空结果和选择。 */ invalidateSearch: () => void
  /** 再读相邻结果页。 */ turnSearchPage: (offset: -1 | 1) => void
  /** 校验草稿并读取指定结果页。 */ jumpSearchPage: () => void
  /** 发起查询或读取新页。 */ search: (page?: number, paged?: boolean) => Promise<void>
}

/** 保留搜索与翻页的请求身份，失败或取消时保留已展示的结果页。 */
export function useJMComicSearch(context: SearchContext): JMComicSearch {
  const query = ref<string>('')
  const orderBy = ref<CollectionJMComicOrder>('mr')
  const time = ref<CollectionJMComicTime>('a')
  const result = ref<CollectionJMComicPage | null>(null)
  const searchError = ref<string>('')
  const searching = ref<boolean>(false)
  const pendingPage = ref<number | null>(null)
  const pageDraft = ref<string>('')
  const pageError = ref<string>('')
  const invalidPageDraft = ref<boolean>(false)

  const {
    searchSelection, selectedSearchIds, unselectedPageItems, pageSelectionOverLimit,
    toggleSearchItem: toggleSearchAlbum, removeSearchItem: removeSearchAlbum,
    clearSearchSelection, selectSearchPage, resetSearchSelection,
  } = useCollectionSearchSelection(
    (): CollectionJMComicItem[] => result.value?.items ?? [],
    (item: CollectionJMComicItem): string => item.albumId,
    context.batchLimit,
    (): boolean => context.busyOrLocked() || searching.value || context.unavailable(),
  )

  let searchController: AbortController | null = null
  /** 只使用服务端明确提供的总页数；不得根据结果数或最后一页条目反推。 */
  const knownPageCount = computed<number | undefined>((): number | undefined => {
    const count: number | undefined = result.value?.totalPages
    return count !== undefined && Number.isSafeInteger(count) && count > 0 ? count : undefined
  })
  const pageJumpLimit = computed<number>((): number => Math.min(context.searchPageLimit(), knownPageCount.value ?? context.searchPageLimit()))
  const paginationBlocked = computed<boolean>((): boolean => context.busyOrLocked() || searching.value || !!context.unavailable())
  const canGoPrevious = computed<boolean>((): boolean => !!result.value && !paginationBlocked.value && result.value.page > 1 && result.value.page - 1 <= pageJumpLimit.value)
  const canGoNext = computed<boolean>((): boolean => !!result.value?.hasNext && !paginationBlocked.value && result.value.page < pageJumpLimit.value)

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
    context.clearResultCover()
    stopSearch()
    result.value = null
    searchError.value = ''
    pageDraft.value = ''
    clearPageFeedback()
  }
  /** 关键词、筛选或来源改变时同时清空跨页选择，隔离旧查询意图。 */
  function invalidateSearch(): void {
    clearSearch()
    resetSearchSelection()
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
    if (context.busyOrLocked() || context.unavailable() || (paged && searching.value)) return
    const value: string = query.value.trim()
    if (!value || Array.from(value).length > context.keywordLimit() || /[\u0000-\u001f\u007f-\u009f]/.test(value)) { searchError.value = `请输入 1–${context.keywordLimit()} 个字符的关键词或漫画编号。`; return }
    const limit: number = paged ? pageJumpLimit.value : context.searchPageLimit()
    if (!Number.isSafeInteger(page) || page < 1 || page > limit) { searchError.value = `搜索页码必须为1–${limit}的整数。`; return }
    // 先取消旧结果的封面请求，避免翻页和封面同时占用查询资源。
    context.clearResultCover()
    stopSearch()
    clearPageFeedback()
    searchError.value = ''
    const request: AbortController = new AbortController()
    searchController = request
    searching.value = true
    pendingPage.value = paged ? page : null
    try {
      const response = await api<CollectionJMComicPage>(`/collection/sources/${encodeURIComponent(context.sourceId())}/jmcomic/search`, 'POST', { query: value, page, orderBy: orderBy.value, time: time.value }, request.signal)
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
          pageError.value = `无法读取第 ${page} 页。${context.errorMessage(failure)}`
          console.warn('漫画搜索翻页失败，保留当前结果')
        } else searchError.value = context.errorMessage(failure)
      }
    } finally {
      if (searchController === request) { searchController = null; searching.value = false; pendingPage.value = null }
    }
  }

  watch([query, orderBy, time], invalidateSearch, { flush: 'sync' })

  return {
    query, orderBy, time, result, searchSelection, searchError, searching, pendingPage, pageDraft, pageError, invalidPageDraft,
    selectedSearchIds, unselectedPageItems, pageSelectionOverLimit, knownPageCount, pageJumpLimit, paginationBlocked,
    canGoPrevious, canGoNext, stopSearch, clearSearch, clearPageFeedback, invalidateSearch, toggleSearchAlbum, removeSearchAlbum,
    clearSearchSelection, selectSearchPage, turnSearchPage, jumpSearchPage, search,
  }
}
