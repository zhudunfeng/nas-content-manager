import { ref } from 'vue'
import type { Ref } from 'vue'
import { api, ApiError, isAbort } from '../../../utils/api'
import type { CollectionUAVItem, CollectionUAVOptions, CollectionUAVPage, CollectionUAVSite } from './types'
import { useCollectionSearchSelection } from '../useCollectionSearchSelection'
import type { CollectionSearchSelection } from '../useCollectionSearchSelection'

/** 视频查询只读取当前来源、站点与公开选项。 */
interface SearchContext {
  /** 当前已保存的视频来源。 */ sourceId: () => string
  /** 当前站点。 */ site: () => CollectionUAVSite
  /** 只包含公开选项的请求参数。 */ options: () => CollectionUAVOptions | undefined
  /** 当前是否允许关键词查询。 */ canSearch: () => boolean
  /** 当前正在提交或已有冻结任务。 */ busyOrLocked: () => boolean
  /** 当前视频来源不可用。 */ unavailable: () => boolean
  /** 批量选择预算。 */ batchLimit: () => number
  /** 关键词字符预算。 */ keywordLimit: () => number
  /** 结果页范围上限。 */ searchPageLimit: () => number
  /** 新搜索开始时清除旧的下载预览和未提交批次。 */ resetPreview: () => void
}

/** 视频搜索结果与批次选择。 */
export interface UAVSearch extends CollectionSearchSelection<CollectionUAVItem> {
  /** 待提交的搜索关键词。 */ query: Ref<string>
  /** 当前查询反馈。 */ searchError: Ref<string>
  /** 当前是否在读取结果。 */ searching: Ref<boolean>
  /** 当前搜索结果。 */ result: Ref<CollectionUAVPage | null>
  /** 取消查询并清除现有结果。 */ clearSearch: () => void
  /** 读取指定结果页。 */ search: (page?: number) => Promise<void>
}

/** 服务端错误沿用中文诊断，浏览器异常提供固定恢复提示。 */
export function videoErrorMessage(failure: unknown): string {
  return failure instanceof ApiError ? failure.message : '网络连接中断或响应未能读取，请检查连接后重试。'
}

/** 管理单页搜索、跨页选择与过期请求清理。 */
export function useUAVSearch(context: SearchContext): UAVSearch {
  const query = ref<string>('')
  const searchError = ref<string>('')
  const searching = ref<boolean>(false)
  const result = ref<CollectionUAVPage | null>(null)
  let searchController: AbortController | null = null
  const selection = useCollectionSearchSelection(
    (): CollectionUAVItem[] => result.value?.items ?? [],
    (item: CollectionUAVItem): string => item.videoId,
    context.batchLimit,
    (): boolean => context.busyOrLocked() || searching.value || context.unavailable(),
  )

  /** 取消旧搜索并隔离迟到响应，错误不作为空结果展示。 */
  function clearSearch(): void {
    searchController?.abort()
    searchController = null
    searching.value = false
    result.value = null
    searchError.value = ''
  }
  /** 查询固定站点的一页结果，不推测上游未知的总数量。 */
  async function search(page: number = 1): Promise<void> {
    if (context.busyOrLocked() || context.unavailable() || !context.canSearch()) return
    const value: string = query.value.trim()
    if (!value || Array.from(value).length > context.keywordLimit() || /[\u0000-\u001f\u007f]/.test(value)) { searchError.value = `请输入 1–${context.keywordLimit()} 个字符的视频关键词。`; return }
    if (!Number.isSafeInteger(page) || page < 1 || page > context.searchPageLimit()) { searchError.value = `搜索页码必须为1–${context.searchPageLimit()}的整数。`; return }
    clearSearch()
    context.resetPreview()
    const request: AbortController = new AbortController()
    searchController = request
    searching.value = true
    try {
      const response = await api<CollectionUAVPage>(`/collection/sources/${encodeURIComponent(context.sourceId())}/uav/search`, 'POST', { site: context.site(), query: value, page, uavOptions: context.options() }, request.signal)
      if (request.signal.aborted || searchController !== request) return
      result.value = response
    } catch (failure: unknown) {
      if (!request.signal.aborted && searchController === request && !isAbort(failure)) searchError.value = videoErrorMessage(failure)
    } finally {
      if (searchController === request) { searchController = null; searching.value = false }
    }
  }

  return { query, searchError, searching, result, clearSearch, search, ...selection }
}
