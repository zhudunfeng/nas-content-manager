import type { ContentType } from '../../types/media'

/** 下载受理时冻结的剧集归组意图。 */
export interface DownloadSeries {
  /** 下载后归入的剧名。 */ title: string
  /** 明确指定给该任务分集的入库季号。 */ seasonNumber: number
}

/** 下载器连接状态，不包含引擎凭据或原始下载来源。 */
export interface DownloadStatus {
  /** 是否已在部署配置中启用。 */ enabled: boolean
  /** 连接状态，与单个下载的状态相互独立。 */ state: string
  /** 实际下载引擎版本。 */ version: string
  /** 实际 WebAPI 版本。 */ webApiVersion: string
  /** 最近成功同步时间。 */ lastSyncedAt: string
  /** 已脱敏的连接错误。 */ error: string
  /** 当前引擎能否安全等待用户选择文件。 */ canSelectFiles: boolean
}

/** 一个由栖库管理的 BT 下载任务。 */
export interface Download {
  /** 本地任务编号，不是引擎哈希。 */ id: string
  /** 安全显示名称。 */ name: string
  /** 下载完成后的入库分类。 */ contentType: ContentType
  /** 已冻结的剧集意图，没有指定时为空。 */ series: DownloadSeries | null
  /** 目标媒体库编号，尚未创建时为空。 */ libraryId: number | null
  /** 归一化传输状态。 */ state: string
  /** 引擎原始状态，仅用于诊断。 */ engineState: string
  /** 独立的发布与入库状态。 */ importState: string
  /** 所选文件总字节数。 */ sizeBytes: number
  /** 已下载的字节数。 */ downloadedBytes: number
  /** 下载速度，单位字节每秒。 */ downloadSpeed: number
  /** 上传速度，单位字节每秒。 */ uploadSpeed: number
  /** 累计上传字节数。 */ uploadedBytes: number
  /** 无单位分享率。 */ ratio: number
  /** 当前连接的节点数。 */ peers: number
  /** 预计剩余秒数，无有效估计时为空。 */ etaSeconds: number | null
  /** 后端文件清单版本。 */ manifestVersion: number
  /** 正式开始后锁定选集。 */ selectionLocked: boolean
  /** 并发操作修订号。 */ revision: number
  /** 文件已经过安全发布验证。 */ ready: boolean
  /** 是否已移除下载管理，原文件保留。 */ archived: boolean
  /** 最近成功同步时间。 */ lastSyncedAt: string
  /** 已脱敏的业务错误。 */ lastError: string
  /** 本地任务创建时间。 */ createdAt: string
  /** 最近更新时间。 */ updatedAt: string
}

/** 分页下载列表。 */
export interface DownloadPage {
  /** 本页受管任务。 */ downloads: Download[]
  /** 任务总数。 */ total: number
  /** 当前页码。 */ page: number
  /** 每页数量。 */ pageSize: number
}

/** 受控文件清单的一项。 */
export interface DownloadFile {
  /** 引擎返回的稳定文件编号，不能用数组下标代替。 */ index: number
  /** 相对于任务目录的安全路径。 */ path: string
  /** 文件字节数。 */ sizeBytes: number
  /** 是否包含在当前选集中。 */ selected: boolean
  /** 完成比例，范围为零至一。 */ progress: number
}

/** 分页文件清单及并发选择凭据。 */
export interface DownloadFilePage {
  /** 本页文件。 */ files: DownloadFile[]
  /** 当前清单文件总数。 */ total: number
  /** 当前页码。 */ page: number
  /** 每页数量。 */ pageSize: number
  /** 所有分页必须保持相同的清单版本。 */ manifestVersion: number
  /** 确认下载后不可再次改变选集。 */ selectionLocked: boolean
}

/** 允许通过栖库提交的受管任务操作。 */
export type DownloadAction = 'start' | 'pause' | 'reconcile' | 'remove'

/** 打开下载详情时定位的业务区域。 */
export type DownloadDetailMode = 'details' | 'selection' | 'items'
