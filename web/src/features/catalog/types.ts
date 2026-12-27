import type { Item } from '../../types/media'

/** 分页内容结果。 */
export interface ItemPage {
  /** 本页内容。 */ items: Item[]
  /** 满足筛选条件的总数。 */ total: number
  /** 当前页码。 */ page: number
  /** 分页大小。 */ pageSize: number
}
