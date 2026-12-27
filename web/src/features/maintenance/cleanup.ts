/** 服务端允许调度的固定记录类型。 */
export type CleanupPolicyID = 'jobs' | 'nas-logs' | 'collection'

/** 每种历史记录当前保存的清理策略。 */
export interface CleanupPolicy {
  /** 固定的记录类型标识。 */ id: CleanupPolicyID
  /** 是否执行此类型的定时清理。 */ enabled: boolean
  /** 执行日，-1 表示每天，0 至 6 依次表示周日至周六。 */ weekday: number
  /** NAS 服务当地的执行时间，格式为 HH:mm。 */ time: string
  /** 保留天数，范围为 1 至 3650。 */ retentionDays: number
}

/** 单个策略最近一次已记录的实际清理结果。 */
export interface CleanupRun {
  /** 清理实际开始的时间。 */ startedAt: string
  /** 清理结束的时间。 */ finishedAt: string
  /** 本次实际移除的记录数。 */ removed: number
  /** 未能清理的项目数。 */ failed: number
  /** 服务端返回的安全故障说明，成功时为空。 */ error: string
}

/** 策略及服务端计算的执行状态。 */
export interface CleanupPolicyView extends CleanupPolicy {
  /** 下次执行的时间，未排程时为空。 */ nextRun: string | null
  /** 上一次实际执行的汇总，从未执行时为空。 */ lastRun: CleanupRun | null
}

/** 管理员设置接口的只读快照。 */
export interface CleanupSettings {
  /** 当前持久设置的并发版本。 */ revision: string
  /** 服务采用的排程时区。 */ timezone: string
  /** 策略及各自的实际执行状态。 */ policies: CleanupPolicyView[]
}

/** 管理员可写字段，排程及执行结果由服务端确定。 */
export interface CleanupSettingsUpdate {
  /** 当前页面读取的设置版本。 */ revision: string
  /** 三种记录类型的完整配置。 */ policies: CleanupPolicy[]
}

/** 编辑中的数字控件在清空时保留空白。 */
export interface CleanupPolicyDraft extends Omit<CleanupPolicy, 'retentionDays'> {
  /** 用户输入的保留天数，可暂时为空。 */ retentionDays: number | string
}

/** 各种清理任务的可见名称与数据范围。 */
export const cleanupPolicyLabels: Record<CleanupPolicyID, { title: string; description: string }> = {
  jobs: {
    title: '后台任务执行记录',
    description: '清理已结束且没有下载、收集或上传流程引用的过期记录。',
  },
  'nas-logs': {
    title: 'NAS 执行日志',
    description: '清理 NAS 主服务日志页可查询的过期脱敏日志。原始输出、容器和远端日志均独立保留。',
  },
  collection: {
    title: '资源收集任务记录',
    description: '清理符合安全条件的失败或取消任务及其专用暂存，也会清理已入库任务的过期过程事件。已入库任务和媒体仍可访问。',
  },
}

/** 频率选项索引减一后对应服务端约定的执行日。 */
export const cleanupWeekdays: readonly string[] = ['每天', '每周日', '每周一', '每周二', '每周三', '每周四', '每周五', '每周六']

/** 保留天数的最小值。 */
export const cleanupRetentionMin: number = 1
/** 保留天数的最大值。 */
export const cleanupRetentionMax: number = 3650

/** 仅选择可编辑字段，避免将执行状态带入全量写入。 */
export function cleanupPolicyDraft(policy: CleanupPolicyView): CleanupPolicyDraft {
  const { id, enabled, weekday, time, retentionDays } = policy
  return { id, enabled, weekday, time, retentionDays }
}

/** 区分合法的保留天数与清空或不完整的编辑状态。 */
export function validCleanupPolicy(policy: CleanupPolicyDraft): policy is CleanupPolicy {
  return Number.isInteger(policy.weekday) && policy.weekday >= -1 && policy.weekday <= 6 &&
    policy.time.length === 5 && /^(?:[01][0-9]|2[0-3]):[0-5][0-9]$/.test(policy.time) &&
    typeof policy.retentionDays === 'number' && Number.isInteger(policy.retentionDays) &&
    policy.retentionDays >= cleanupRetentionMin && policy.retentionDays <= cleanupRetentionMax
}

/** 使用浏览器能识别的 NAS 服务时区；本机缩写交由响应中的实际偏移量显示。 */
export function cleanupDateFormatter(timezone: string): Intl.DateTimeFormat | null {
  const options: Intl.DateTimeFormatOptions = {
    year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit',
    hourCycle: 'h23', timeZoneName: 'shortOffset', timeZone: timezone,
  }
  try {
    return new Intl.DateTimeFormat('zh-CN', options)
  } catch (error: unknown) {
    if (!(error instanceof RangeError)) throw error
    return null
  }
}

/** 保留服务端提供的时间偏移，未知时区也能按实际墙上时钟显示排程。 */
export function formatCleanupTime(timestamp: string, formatter: Intl.DateTimeFormat | null): string {
  const date: Date = new Date(timestamp)
  if (!Number.isFinite(date.getTime())) return '未知时间'
  if (formatter) return formatter.format(date)
  const datePart: string = timestamp.slice(0, 10).replaceAll('-', '/')
  const timePart: string = timestamp.slice(11, 16)
  const offset: string = timestamp.endsWith('Z') ? '' : timestamp.slice(-6)
  return `${datePart} ${timePart} UTC${offset}`
}
