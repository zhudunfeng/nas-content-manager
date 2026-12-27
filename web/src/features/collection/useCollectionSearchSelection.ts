import { computed, shallowRef } from 'vue'
import type { ComputedRef, ShallowRef } from 'vue'

/** 跨页勾选只在当前搜索意图内保留，翻页时按资源编号去重。 */
export interface CollectionSearchSelection<T> {
  /** 当前已选条目，供批次预览和已选摘要读取。 */
  searchSelection: ShallowRef<T[]>
  /** 当前已选的规范编号。 */
  selectedSearchIds: ComputedRef<Set<string>>
  /** 当前页内尚未勾选的不同条目。 */
  unselectedPageItems: ComputedRef<T[]>
  /** 全选当前页是否超过批次预算。 */
  pageSelectionOverLimit: ComputedRef<boolean>
  /** 勾选或取消单个条目。 */
  toggleSearchItem: (item: T, event: Event) => void
  /** 从跨页摘要取消单个条目。 */
  removeSearchItem: (id: string) => void
  /** 用户主动清空已选。 */
  clearSearchSelection: () => void
  /** 将当前页的所有未选条目加入批次。 */
  selectSearchPage: () => void
  /** 搜索意图失效时，无条件清除选择。 */
  resetSearchSelection: () => void
}

/** 复用收集搜索的批次选中规则，条目的唯一标识和操作门槛由来源提供。 */
export function useCollectionSearchSelection<T>(
  pageItems: () => T[],
  itemID: (item: T) => string,
  batchLimit: () => number,
  blocked: () => boolean,
): CollectionSearchSelection<T> {
  const searchSelection = shallowRef<T[]>([])
  const selectedSearchIds = computed((): Set<string> => new Set(searchSelection.value.map(itemID)))
  const unselectedPageItems = computed((): T[] => {
    const available = new Map<string, T>()
    for (const item of pageItems()) {
      const id: string = itemID(item)
      if (!selectedSearchIds.value.has(id)) available.set(id, item)
    }
    return [...available.values()]
  })
  const pageSelectionOverLimit = computed((): boolean => searchSelection.value.length + unselectedPageItems.value.length > batchLimit())

  /** 勾选达到批次上限时恢复复选框；取消时仍可释放已有名额。 */
  function toggleSearchItem(item: T, event: Event): void {
    if (blocked()) return
    const checkbox: HTMLInputElement = event.target as HTMLInputElement
    const id: string = itemID(item)
    if (!checkbox.checked) { removeSearchItem(id); return }
    if (selectedSearchIds.value.has(id)) return
    if (searchSelection.value.length >= batchLimit()) { checkbox.checked = false; return }
    searchSelection.value = [...searchSelection.value, item]
  }

  /** 跨页取消后保留剩余资源及原有顺序。 */
  function removeSearchItem(id: string): void {
    if (blocked()) return
    searchSelection.value = searchSelection.value.filter((item: T): boolean => itemID(item) !== id)
  }

  /** 主动清空遵守当前处理状态。 */
  function clearSearchSelection(): void {
    if (!blocked()) resetSearchSelection()
  }

  /** 当前位置的选择必须能完整容纳，容量不足时保留原选择。 */
  function selectSearchPage(): void {
    if (blocked() || pageSelectionOverLimit.value) return
    searchSelection.value = [...searchSelection.value, ...unselectedPageItems.value]
  }

  /** 清除已经失效的搜索意图。 */
  function resetSearchSelection(): void {
    searchSelection.value = []
  }

  return {
    searchSelection, selectedSearchIds, unselectedPageItems, pageSelectionOverLimit,
    toggleSearchItem, removeSearchItem, clearSearchSelection, selectSearchPage, resetSearchSelection,
  }
}
