import type { Item, VideoEpisode } from '../../types/media'

/** 同一媒体库内共享的剧集摘要，数量与封面遵守实时授权。 */
export interface VideoSeries {
  /** 剧集编号。 */ id: number
  /** 所属视频库编号。 */ libraryId: number
  /** 剧集名称。 */ title: string
  /** 改名所需的当前修订。 */ revision: number
  /** 当前可见分集文件数量。 */ episodeCount: number
  /** 当前可见季数量。 */ seasonCount: number
  /** 已鉴权的分集封面。 */ coverUrl: string
  /** 最近变更时间。 */ updatedAt: string
}
/** 有界剧集列表。 */
export interface VideoSeriesPage {
  /** 当前页剧集。 */ series: VideoSeries[]
  /** 匹配的剧集总数。 */ total: number
  /** 当前页码。 */ page: number
  /** 当前分页大小。 */ pageSize: number
}
/** 剧集详情按季筛选后的分集分页。 */
export interface VideoSeriesDetail {
  /** 当前剧集摘要。 */ series: VideoSeries
  /** 全部可见季及分集文件数。 */ seasons: { /** 季号。 */ seasonNumber: number; /** 当前可见文件数量。 */ episodeCount: number }[]
  /** 当前页原视频内容，包含个人进度。 */ items: Item[]
  /** 当前筛选的分集总数。 */ total: number
  /** 当前页码。 */ page: number
  /** 当前分页大小。 */ pageSize: number
}
/** 服务端按实时权限确定的相邻集，跨季与跨页查找。 */
export interface VideoEpisodeContext {
  /** 当前分集归属，没有归属时为空。 */ episode: VideoEpisode | null
  /** 上一集的原内容编号，首集为空。 */ previousItemId: number | null
  /** 下一集的原内容编号，末集为空。 */ nextItemId: number | null
}
