/** 内容的五种分类。 */
export type ContentType = 'video' | 'image' | 'comic' | 'novel' | 'music'

/** 按用户保存的播放或阅读进度。 */
export interface Progress {
  /** 秒数、页码或文本段落位置。 */ position: number
  /** 总时长、总页数或总段落数。 */ total: number
  /** EPUB 定位信息或阅读器辅助状态。 */ locator: string
  /** 进度更新时间。 */ updatedAt: string
}

/** 原视频内容的季集归属，个人播放进度仍以内容编号保存。 */
export interface VideoEpisode {
  /** 所属剧集编号。 */ seriesId: number
  /** 所属剧集名称。 */ seriesTitle: string
  /** 季号，零表示特别篇。 */ seasonNumber: number
  /** 正整数集号。 */ episodeNumber: number
  /** 可选分集标题。 */ episodeTitle: string
  /** 自动识别或人工修正来源。 */ metadataSource: 'auto' | 'manual'
}

/** 五类内容共享的索引模型。 */
export interface Item {
  /** 内容编号。 */ id: number
  /** 所属媒体库编号。 */ libraryId: number
  /** 内容标题。 */ title: string
  /** 内容分类。 */ type: ContentType
  /** 库内相对路径。 */ relativePath: string
  /** 原始文件字节数。 */ size: number
  /** 媒体类型。 */ mime: string
  /** 已鉴权的封面地址。 */ coverUrl: string
  /** 添加时间。 */ addedAt: string
  /** 更新时间。 */ updatedAt: string
  /** 源文件是否缺失。 */ missing: boolean
  /** 是否收藏。 */ favorite: boolean
  /** 用户标签。 */ tags: string[]
  /** 当前用户进度。 */ progress: Progress | null
  /** 视频或音乐时长，单位秒。 */ duration: number
  /** 图像或视频宽度。 */ width: number
  /** 图像或视频高度。 */ height: number
  /** 视频季集归属，独立视频为空。 */ episode: VideoEpisode | null
}
