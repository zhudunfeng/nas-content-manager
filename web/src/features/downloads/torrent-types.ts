/** 搜种时可选择的标准内容范围，与下载后的五类媒体类型相互独立。 */
export type TorrentSearchCategory = 'all' | 'video' | 'music' | 'book'

/** 可公开展示的索引来源，永不包含服务地址或 API 密钥。 */
export interface TorrentSearchSource {
  /** 服务端配置的稳定来源编号。 */ id: string
  /** 管理员设置的来源显示名。 */ name: string
}

/** 搜种模块的公开能力和受控来源列表。 */
export interface TorrentSearchStatus {
  /** 是否已在服务端启用搜种。 */ enabled: boolean
  /** 当前配置的可搜索来源。 */ sources: TorrentSearchSource[]
  /** 单次返回的结果上限。 */ maxResults: number
  /** 结果令牌在服务端保留的秒数。 */ resultTtlSeconds: number
}

/** 一条安全的搜索结果，不承载磁力、私密下载地址或来源凭据。 */
export interface TorrentSearchResult {
  /** 由服务端随机生成的短期结果编号。 */ id: string
  /** 只作为文本显示的资源标题。 */ title: string
  /** 选中结果所属的来源编号。 */ sourceId: string
  /** 来源的中文或站点显示名。 */ sourceName: string
  /** 资源字节数，未知时为空。 */ sizeBytes: number | null
  /** 来源报告的做种数，未知时为空。 */ seeders: number | null
  /** 来源报告的下载数，未知时为空。 */ leechers: number | null
  /** 来源报告的发布时间，未知时为空字符串。 */ publishedAt: string
  /** 来源是否提供可由后端安全解析的下载输入。 */ downloadable: boolean
}

/** 本次查询中单个来源的可用性，错误已由后端脱敏。 */
export interface TorrentSearchSourceStatus extends TorrentSearchSource {
  /** 当前来源是否返回了有效结果。 */ state: 'ready' | 'error'
  /** 不包含 URL 或凭据的来源错误。 */ error: string
}

/** 单次有界搜索快照，由前端在本地排序和分页。 */
export interface TorrentSearchResponse {
  /** 已去重且限制数量的安全结果。 */ results: TorrentSearchResult[]
  /** 本次实际搜索的来源状态。 */ sources: TorrentSearchSourceStatus[]
  /** 服务端结果令牌的 UTC 到期时间。 */ expiresAt: string
  /** 是否受到单源或聚合结果上限限制。 */ truncated: boolean
}
