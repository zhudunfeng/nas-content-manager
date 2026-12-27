import type { CollectionExternalService } from './external/types'
import type { CollectionJMComicPreview, CollectionJMComicProgress, JMComicAddressStatus, JMComicAddresses } from './jmcomic/types'
import type { CollectionUAVAuth, CollectionUAVProgress } from './uav/types'
import type { ContentType } from '../../types/media'

/** 收集来源的固定类型，不增加媒体分类。 */
export type CollectionKind = 'rss' | 'web' | 'local' | 'remote' | 'external' | 'jmcomic' | 'uav'

/** 一个可检测的收集能力。 */
export interface CollectionCapability {
  /** 固定能力标识。 */ kind: string
  /** 当前是否实际可用。 */ available: boolean
  /** 中文能力诊断。 */ reason: string
  /** 实际工具版本。 */ version: string
}
/** 执行端预配置的受控目录或连接。 */
export interface CollectionWorkerSource {
  /** 受控来源编号。 */ id: string
  /** 本地目录或远程连接类型。 */ kind: string
  /** 安全显示名称。 */ name: string
}
/** 收集模块的平台与目录能力。 */
export interface CollectionCapabilities {
  /** 执行端当前下载预算；缺失表示旧版执行端未提供运行设置。 */ downloadLimits?: Record<string, number>
  /** 锁定依赖的漫画地址默认配置，由服务端统一提供。 */ jmcomicAddressDefaults?: JMComicAddresses
  /** 各固定适配器的实际能力。 */ capabilities: CollectionCapability[]
  /** 执行端已经配置的来源。 */ workerSources: CollectionWorkerSource[]
  /** 可只读登记的授权根目录。 */ roots: { /** 根目录编号。 */ id: string; /** 显示名称。 */ name: string; /** 已授权根路径。 */ path: string }[]
  /** 执行端是否已连接。 */ workerReady: boolean
  /** 执行端中文诊断。 */ workerReason: string
}

/** 不包含私密来源地址的收集来源。 */
export interface CollectionSource {
  /** 来源编号。 */ id: string
  /** 固定来源类型。 */ kind: CollectionKind
  /** 显示名称。 */ name: string
  /** 是否允许新收集。 */ enabled: boolean
  /** 并发修改版本。 */ revision: number
  /** 是否保存了私密配置。 */ hasSecret: boolean
  /** 预配置目录或连接编号。 */ rootId: string
  /** 根目录以内的相对路径。 */ path: string
  /** 是否明确允许此来源的私网访问。 */ allowPrivate: boolean
  /** 漫画单次任务所选章节总页数预算，旧来源默认1500。 */ jmcomicMaxPages?: number
  /** 此漫画来源保存的地址配置，缺省沿用锁定依赖默认值。 */ jmcomicAddresses?: JMComicAddresses
  /** 当前保存配置最近的地址观察结果，未检测时缺省。 */ jmcomicAddressStatus?: JMComicAddressStatus
  /** RSS 刷新间隔，单位分钟。 */ refreshMinutes: number
  /** 网页输出规格或本地导入模式。 */ outputProfile: string
  /** 最近成功时间。 */ lastSuccessAt: string
  /** 已脱敏的最近错误。 */ lastError: string
  /** 允许公开展示的外部应用入口。 */ externalUrl: string
  /** 已选择的固定外部服务。 */ externalService: CollectionExternalService
  /** 是否存在仅写入的 API 连接配置。 */ apiConfigured: boolean
  /** UAV 已配置会话的域名，仅显示配置状态。 */ uavAuthHosts?: string[]
  /** RSS 首次基线时间。 */ baselineAt: string
  /** 创建时间。 */ createdAt: string
  /** 更新时间。 */ updatedAt: string
}
/** 创建或完整修订来源的提交体。 */
export interface CollectionSourceInput {
  /** 固定来源类型。 */ kind: CollectionKind
  /** 显示名称。 */ name: string
  /** 是否启用来源。 */ enabled: boolean
  /** 仅写入的来源地址，编辑留空保留。 */ url?: string
  /** 预配置目录或连接编号。 */ rootId: string
  /** 根目录以内的相对路径。 */ path: string
  /** 此来源是否允许私网。 */ allowPrivate: boolean
  /** 漫画来源单次选章页数，范围以当前执行端目录预算为准。 */ jmcomicMaxPages?: number
  /** 仅漫画来源可配置的完整地址；省略保留原值。 */ jmcomicAddresses?: JMComicAddresses
  /** RSS 刷新间隔分钟数。 */ refreshMinutes: number
  /** 输出规格或本地导入模式。 */ outputProfile: string
  /** 无凭据、无查询参数的公开应用入口。 */ externalUrl: string
  /** 固定外部服务，普通来源不设置。 */ externalService?: CollectionExternalService
  /** 仅写入的服务地址和凭据；字段留空保留同一服务的已有值。 */ connection?: { /** 私密实例基址。 */ baseUrl: string; /** 已有 API 凭据。 */ apiKey: string }
  /** 明确断开连接，普通编辑不能隐式清除。 */ clearConnection?: boolean
  /** 仅写入的 UAV 完整会话列表；省略保留旧值。 */ uavAuth?: CollectionUAVAuth[]
  /** 明确清空已保存的 UAV 会话。 */ clearUAVAuth?: boolean
  /** 编辑所需的乐观修订号。 */ revision?: number
}

/** RSS 的确定性匹配规则。 */
export interface CollectionRule {
  /** 必须包含的关键词。 */ include: string
  /** 排除关键词。 */ exclude: string
  /** 质量关键词。 */ quality: string
  /** 最小字节数，零表示不限制。 */ minBytes: number
  /** 最大字节数，零表示不限制。 */ maxBytes: number
  /** 明确的剧集匹配表达式。 */ episodePattern: string
}
/** 已保存的订阅与授权规则。 */
export interface CollectionSubscription {
  /** 订阅编号。 */ id: string
  /** 所属 RSS 来源。 */ sourceId: string
  /** 显示名称。 */ name: string
  /** 是否运行此规则。 */ enabled: boolean
  /** 并发修改版本。 */ revision: number
  /** 目标媒体分类。 */ contentType: ContentType
  /** 待确认或明确授权的自动模式。 */ mode: 'review' | 'automatic'
  /** 匹配与排除规则。 */ rule: CollectionRule
  /** 是否独立创建目标库。 */ createLibrary: boolean
  /** 现有目标库编号。 */ libraryId: number
  /** 明确的文件选择表达式。 */ selectionPattern: string
  /** 下次计划运行时间。 */ nextRunAt: string
  /** 创建时间。 */ createdAt: string
  /** 更新时间。 */ updatedAt: string
}
/** 保存订阅的完整提交体。 */
export type CollectionSubscriptionInput = Omit<CollectionSubscription, 'id' | 'revision' | 'nextRunAt' | 'createdAt' | 'updatedAt'> & { /** 编辑所需的乐观修订号。 */ revision?: number }
/** 持久保存的脱敏候选资源。 */
export interface CollectionCandidate {
  /** 候选编号。 */ id: string
  /** 所属来源。 */ sourceId: string
  /** 来源标题，仅按文本展示。 */ title: string
  /** 已知字节数，零表示未知。 */ sizeBytes: number
  /** 发布时间。 */ publishedAt: string
  /** 匹配和人工决策状态。 */ decision: string
  /** 脱敏中文决策说明。 */ reason: string
  /** 并发决策版本。 */ revision: number
  /** 发现时间。 */ createdAt: string
  /** 已关联的任务编号。 */ taskId: string
}
/** 经过受控预览的文件。 */
export interface CollectionFile {
  /** 安全相对路径。 */ path: string
  /** 字节数。 */ size: number
  /** 源文件修改时间。 */ modTime: number
  /** 文件完整性摘要。 */ sha256: string
}
/** 网页预览的格式说明。 */
export interface CollectionFormat {
  /** 固定适配器格式编号。 */ id: string
  /** 可显示的格式说明。 */ label: string
  /** 输出扩展名。 */ extension: string
}
/** 有时效且绑定来源计划的预览。 */
export interface CollectionPreview {
  /** 服务端预览编号。 */ id: string
  /** 受控来源编号。 */ sourceId: string
  /** 预览标题。 */ title: string
  /** 获取方式。 */ kind: string
  /** 输出规格或导入模式。 */ profile: string
  /** 预览文件清单。 */ files: CollectionFile[]
  /** 可展示的格式信息。 */ formats: CollectionFormat[]
  /** 已知总字节数。 */ totalBytes: number
  /** 预览失效时间。 */ expiresAt: string
  /** 有界中文预览说明。 */ warnings: string[]
  /** 固定漫画插件的章节目录与不可变选择；其他来源不提供。 */ jmcomic?: CollectionJMComicPreview
  /** 漫画预览按目标库统计的增量范围。 */ jmcomicIncremental?: {
    /** 已有目标库编号，零表示默认收集漫画库。 */ libraryId: number
    /** 已入库或已有任务的章节编号。 */ excludedChapterIds: string[]
    /** 已有任务但尚未完整入库的章节编号。 */ pendingChapterIds?: string[]
    /** 本次选择中没有待下载章节。 */ noNewChapters: boolean
  }
}
/** 获取与入库分别保存状态的统一任务。 */
export interface CollectionTask {
  /** 任务编号。 */ id: string
  /** 首次提交时的幂等键。 */ requestId: string
  /** 关联来源编号。 */ sourceId: string
  /** 关联候选编号。 */ candidateId: string
  /** 获取方式。 */ kind: string
  /** 仅 JMComic 任务详情提供的漫画编号。 */ albumId?: string
  /** 已入库且达到可读章数阈值的漫集编号。 */ comicSeriesId?: number
  /** 仅 UAV 任务详情提供的固定站点代码，不包含来源地址或会话。 */ uavSite?: string
  /** 安全显示标题。 */ title: string
  /** 目标媒体分类。 */ contentType: ContentType
  /** 获取阶段状态。 */ state: string
  /** 独立入库状态。 */ importState: string
  /** 已脱敏的业务说明。 */ message: string
  /** 操作修订号。 */ revision: number
  /** 原 BT 下载编号。 */ downloadId: string
  /** 目标媒体库编号。 */ libraryId: number
  /** 当前扫描任务编号。 */ jobId: number
  /** 实际入库媒体编号。 */ itemIds: number[]
  /** 已知总字节数。 */ bytes: number
  /** 创建时间。 */ createdAt: string
  /** 最近更新时间。 */ updatedAt: string
  /** 任务详情读取的漫画获取进度快照，独立于持久产物字节数。 */ jmcomicProgress?: CollectionJMComicProgress
  /** 任务详情读取的UAV获取进度快照，独立于持久产物字节数。 */ uavProgress?: CollectionUAVProgress
  /** 仅任务详情提供的删除资格；实际删除仍核对修订号与执行端状态。 */ canDelete?: boolean
}
/** 脱敏的中文任务事件。 */
export interface CollectionEvent {
  /** 事件编号。 */ id: number
  /** 所属任务编号。 */ taskId: string
  /** 实际执行阶段。 */ stage: string
  /** 中文事件内容。 */ message: string
  /** 发生时间。 */ createdAt: string
}
/** 统一任务列表的分页结果。 */
export interface CollectionTaskPage {
  /** 当前页任务。 */ tasks: CollectionTask[]
  /** 满足筛选的总数。 */ total: number
  /** 当前页码。 */ page: number
  /** 每页大小。 */ pageSize: number
}
/** 候选列表的分页结果。 */
export interface CollectionCandidatePage {
  /** 当前页候选。 */ candidates: CollectionCandidate[]
  /** 满足筛选的总数。 */ total: number
  /** 当前页码。 */ page: number
  /** 每页大小。 */ pageSize: number
}
