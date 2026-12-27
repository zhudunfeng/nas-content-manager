/** 固定外部服务；空值保留仅入口和成品目录模式。 */
export type CollectionExternalService = '' | 'moviepilot' | 'autobangumi' | 'sonarr' | 'radarr'

/** 外部服务连接与真实能力快照。 */
export interface CollectionExternalInfo {
  /** 固定服务标识。 */ service: CollectionExternalService
  /** 实际检测的产品版本。 */ version: string
  /** 是否为已确认支持的版本。 */ supported: boolean
  /** 服务端确认的固定能力。 */ capabilities: string[]
  /** 脱敏中文说明。 */ message: string
}
/** 外部订阅、任务或历史的公开白名单字段。 */
export interface CollectionExternalItem {
  /** 明确的上游目标编号。 */ id: string
  /** TVDB 或 TMDB 元数据编号。 */ externalId: string
  /** 安全标题。 */ title: string
  /** movie/series/rss/bangumi 类型。 */ mediaType: string
  /** 年份，零表示未知。 */ year: number
  /** 季号，零表示未指定。 */ season: number
  /** 启用状态，未知时为空。 */ enabled: boolean | null
  /** 上游状态，不等于本系统入库状态。 */ status: string
  /** 百分比进度，未知时为空。 */ progress: number | null
  /** 历史记录时间。 */ date: string
}
/** 单个外部业务分区的有界列表。 */
export interface CollectionExternalPage {
  /** 当前连接能力。 */ info: CollectionExternalInfo
  /** 公开条目。 */ items: CollectionExternalItem[]
  /** 已知总数。 */ total: number
  /** 页码。 */ page: number
  /** 每页上限。 */ pageSize: number
  /** 部分视图等限制说明。 */ message: string
}
/** 已有外部目录或画质选项。 */
export interface CollectionExternalOption {
  /** 外部选项编号。 */ id: string
  /** 安全显示名称。 */ name: string
}
/** 新增受监控资源时的只读选择，不构成本地目录授权。 */
export interface CollectionExternalOptions {
  /** 实例中已有的外部目录。 */ roots: CollectionExternalOption[]
  /** 实例中已有的画质配置。 */ profiles: CollectionExternalOption[]
}
/** 固定外部业务操作，不能传任意路径或原始 JSON。 */
export interface CollectionExternalMutation {
  /** 单目标动作。 */ kind: 'add' | 'monitor' | 'search' | 'download' | 'download_start' | 'download_stop' | 'organize' | 'scrape' | 'refresh_library'
  /** 绑定版本和有效期的私密工作流选择编号。 */ selectionId?: string
  /** 仅刮削时明确确认覆盖已有元数据。 */ confirmOverwrite?: boolean
  /** 上游目标编号。 */ targetId?: string
  /** 明确的元数据身份。 */ externalId?: string
  /** 用户确认的资源或 RSS 名称。 */ title?: string
  /** movie/series/rss。 */ mediaType?: string
  /** MP 电视剧季号。 */ season?: number
  /** 已有外部目录编号。 */ rootId?: string
  /** 已有外部画质编号。 */ profileId?: string
  /** 目标启用状态，不使用相对切换。 */ enabled?: boolean
  /** AB 仅写入的 RSS 地址。 */ rssUrl?: string
}
/** 持久动作的安全公开结果。 */
export interface CollectionExternalAction {
  /** 本地动作编号。 */ id: string
  /** 幂等请求编号。 */ requestId: string
  /** 来源编号。 */ sourceId: string
  /** 接受时的来源版本。 */ sourceRevision: number
  /** 动作种类。 */ kind: string
  /** 已确认的上游目标。 */ targetId: string
  /** 已持久化的执行事实；人工解除阻塞不等于成功。 */ state: 'dispatching' | 'succeeded' | 'failed' | 'uncertain' | 'unconfirmed'
  /** 脱敏中文结果。 */ message: string
  /** 创建时间。 */ createdAt: string
  /** 更新时间。 */ updatedAt: string
}
/** MoviePilot 受控选择，不包含原始资源、路径或凭据。 */
export interface CollectionMoviePilotChoice {
  /** 服务端不透明选择编号。 */ id: string
  /** 可安全展示的标题。 */ title: string
  /** 服务端确认的选择种类。 */ kind: 'media' | 'release' | 'download' | 'download_root' | 'library_root' | 'file' | 'dir' | 'organize_plan' | 'scrape_plan' | 'library_job'
  /** 实际外部状态，仅作说明。 */ status: string
  /** 已确认的 TMDB 身份。 */ externalId: string
  /** 电影或电视剧类型。 */ mediaType: string
  /** 年份，零表示未知。 */ year: number
  /** 季号，零表示未知。 */ season: number
  /** 仅已配置为不覆盖的媒体目录允许作为整理目标。 */ organizeAllowed?: boolean
}
/** MoviePilot 每一步的有界受控选项。 */
export interface CollectionMoviePilotChoices {
  /** 当前版本可执行的选择。 */ choices: CollectionMoviePilotChoice[]
  /** 中文状态、范围或限制说明。 */ message: string
}
