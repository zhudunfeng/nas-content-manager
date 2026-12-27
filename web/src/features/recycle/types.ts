/** 管理员保存的回收站保留规则，仅影响新删除的内容。 */
export interface RecycleSettings {
  /** 新删除内容的保留天数，默认 30，允许 1 至 3650 天。 */ retentionDays: number
  /** 保存依据的配置修订，避免覆盖其他页面的更新。 */ revision: number
}
/** 管理员可见的回收站条目。 */
export interface RecycleEntry {
  /** 回收站记录编号。 */ id: number
  /** 原内容标题。 */ title: string
  /** 删除时的媒体库名称。 */ libraryName: string
  /** 原库内相对路径。 */ relativePath: string
  /** 已登记的原始文件字节数。 */ size: number
  /** 移入回收站的时间。 */ deletedAt: string
  /** 后台可永久清理的最早时间。 */ expiresAt: string
  /** 文件操作的持久状态。 */ state: 'moving' | 'ready' | 'restoring' | 'purging'
  /** 未完成操作的可显示说明。 */ error?: string
}
/** 回收站的单页结果及系统保留时长。 */
export interface RecyclePage {
  /** 当前页记录。 */ entries: RecycleEntry[]
  /** 回收站中的记录总数。 */ total: number
  /** 当前页码。 */ page: number
  /** 每页最大记录数。 */ pageSize: number
  /** 新删除内容的保留天数。 */ retentionDays: number
}
/** 一键清空后已清除与待处理的数量。 */
export interface RecycleClearResult {
  /** 已永久删除的记录数。 */ removed: number
  /** 本次未能永久删除的记录数。 */ failed: number
}
