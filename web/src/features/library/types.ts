import type { ContentType } from '../../types/media'

/** 媒体库的挂载与索引状态。 */
export interface Library {
  /** 媒体库编号。 */ id: number
  /** 显示名称。 */ name: string
  /** 内容分类。 */ type: ContentType
  /** 受控媒体根目录中的路径。 */ path: string
  /** 索引状态。 */ status: string
  /** 已索引的内容数量。 */ itemCount: number
  /** 最后扫描时间。 */ lastScannedAt: string
}

/** 持久化后台任务。 */
export interface Job {
  /** 任务编号。 */ id: number
  /** 所属媒体库编号。 */ libraryId: number
  /** 扫描、衍生处理或视频转码类型。 */ kind: string
  /** 任务生命周期。 */ status: 'queued' | 'running' | 'completed' | 'failed' | 'cancelled'
  /** 已处理内容数量。 */ processed: number
  /** 中文任务说明。 */ message: string
  /** 创建时间。 */ createdAt: string
  /** 最后更新时间。 */ updatedAt: string
}
/** 目录选择结果。 */
export interface BrowseResult {
  /** 当前规范化目录。 */ path: string
  /** 父目录，根节点为空。 */ parent: string
  /** 可进入的目录条目。 */ entries: { /** 文件名。 */ name: string; /** 完整目录。 */ path: string; /** 是否目录。 */ isDir: boolean }[]
  /** 允许访问的根目录。 */ roots: string[]
}

/** 全库统计，不代表宿主机磁盘容量。 */
export interface Stats {
  /** 内容总数。 */ total: number
  /** 视频数。 */ video: number
  /** 图片数。 */ image: number
  /** 漫画数。 */ comic: number
  /** 小说数。 */ novel: number
  /** 音乐数。 */ music: number
  /** 已索引内容的字节总量。 */ totalSize: number
}
/** 服务端只读配置。 */
export interface Settings {
  /** 应用版本。 */ version: string
  /** 业务数据目录。 */ dataDir: string
  /** 媒体挂载目录。 */ mediaRoots: string[]
  /** 定期扫描间隔，单位分钟。 */ scanIntervalMinutes: number
  /** 衍生缓存容量上限。 */ cacheMaxBytes: number
  /** FFmpeg 是否可用。 */ ffmpegAvailable: boolean
  /** ffprobe 是否可用。 */ ffprobeAvailable: boolean
}
