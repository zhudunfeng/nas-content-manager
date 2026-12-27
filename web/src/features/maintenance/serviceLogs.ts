/** 日志来源限定为应用拥有的固定服务。 */
export type ServiceLogSourceID = 'nas' | 'collection-worker' | 'engine-helper'
/** 固定来源中文名称，用于来源筛选、配置和未返回来源元信息时的展示。 */
export const serviceLogSourceNames: Record<ServiceLogSourceID, string> = { nas: '栖库主服务', 'collection-worker': '资源采集执行端', 'engine-helper': '引擎部署助手' }
/** 来源筛选中的全部服务选项。 */
export type ServiceLogSourceFilter = 'all' | ServiceLogSourceID
/** 精确日志级别，不表示最低级别。 */
export type ServiceLogLevel = 'debug' | 'info' | 'warn' | 'error'
/** 级别筛选中的全部级别选项。 */
export type ServiceLogLevelFilter = 'all' | ServiceLogLevel
/** 固定日志来源的可用状态。 */
export type ServiceLogSourceState = 'ready' | 'memory-only' | 'disabled' | 'unavailable' | 'unsupported'
/** 前端可选的时间范围，全部仅指当前有限留存。 */
export type ServiceLogPeriod = '15m' | '1h' | '24h' | 'all' | 'custom'

/** 一条经过服务端清理和限长的日志。 */
export interface ServiceLogEntry {
  /** 来源内的稳定记录标识。 */ id: string
  /** 日志发生的 UTC 时间。 */ time: string
  /** 固定服务来源标识。 */ source: string
  /** 日志级别，未知值明确展示为未知。 */ level: string
  /** 安全文本消息，不作为 HTML 渲染。 */ message: string
  /** 可选的请求关联标识，后台事件可能为空。 */ traceId: string
  /** 经过白名单和脱敏处理的辅助字段。 */ fields: Record<string, string>
}

/** 一个固定来源的留存和采集说明。 */
export interface ServiceLogSource {
  /** 固定来源标识。 */ id: ServiceLogSourceID
  /** 来源显示名称。 */ name: string
  /** 此来源当前可查询状态。 */ state: ServiceLogSourceState
  /** 不含凭据和地址的来源说明。 */ message: string
  /** 此来源当前保留的条目数，不代表匹配总数。 */ retained: number
  /** 当前保留的最早日志时间；无记录时为空。 */ oldestAt: string
}

/** 最新优先且条数有界的日志查询结果。 */
export interface ServiceLogResult {
  /** 本次查询返回的最新匹配日志。 */ entries: ServiceLogEntry[]
  /** 固定来源状态与有限历史范围。 */ sources: ServiceLogSource[]
  /** 是否还有未返回的匹配条目。 */ truncated: boolean
  /** 聚合结果采集时间。 */ collectedAt: string
  /** 当前查询请求的响应关联标识。 */ traceId?: string
}

/** 管理员可在运行中修改的服务日志配置。 */
export interface ServiceLogSettings {
  /** 页面读取时的版本，保存时用于检测并发修改。 */ revision: string
  /** 是否跳过内置轮询路由的成功完成日志。 */ suppressPolling: boolean
  /** 是否将资源采集执行端纳入聚合查询。 */ includeCollectionWorker: boolean
  /** 是否将引擎部署助手纳入聚合查询。 */ includeEngineHelper: boolean
  /** 额外屏蔽的主服务成功查询路由模板。 */ excludedRoutes: string[]
  /** 恢复记录的内置轮询路由，使用“来源:路由模板”标识。 */ includedPollingRoutes: string[]
}

/** 一条可以单独恢复记录的内置轮询路由。 */
export interface ServiceLogPollingRoute {
  /** 负责该接口的固定服务。 */ source: ServiceLogSourceID
  /** 服务端匹配的路由模板。 */ path: string
}

/** 配置响应附带服务端定义的内置路由，保存时仅提交可编辑字段。 */
export interface ServiceLogSettingsView extends ServiceLogSettings {
  /** 可逐项调整的内置路由。 */ pollingRoutes: ServiceLogPollingRoute[]
}

/** 表单草稿与已应用条件共用的显式筛选类型。 */
export interface ServiceLogFilters {
  /** 固定来源或全部。 */ source: ServiceLogSourceFilter
  /** 精确级别或全部。 */ level: ServiceLogLevelFilter
  /** 时间预设。 */ period: ServiceLogPeriod
  /** 字面关键词，在服务器清理后的消息和字段中检索。 */ keyword: string
  /** 可选的精确请求关联标识。 */ traceId: string
  /** 自定义起始本地时间。 */ since: string
  /** 自定义截止本地时间。 */ until: string
}

/** 每轮只读取最新二百条，避免无限列表和请求放大。 */
export const serviceLogLimit: number = 200
/** 仅对本次有界快照分页，每页展示二十条。 */
export const serviceLogPageSize: number = 20

/** 返回独立的初始查询条件，不保存在浏览器持久存储中。 */
export function defaultServiceLogFilters(): ServiceLogFilters {
  return { source: 'all', level: 'all', period: '1h', keyword: '', traceId: '', since: '', until: '' }
}

/** 将日志级别转换为中文；保留对未知级别的诚实显示。 */
export function serviceLogLevelLabel(level: string): string {
  const labels: Record<string, string> = { debug: '调试', info: '信息', warn: '警告', error: '错误' }
  return labels[level.toLowerCase()] ?? '未知'
}

/** 显示来源状态，不把未接入服务或仅内存留存说成完整持久历史。 */
export function serviceLogSourceStateLabel(state: ServiceLogSourceState): string {
  const labels: Record<ServiceLogSourceState, string> = { ready: '可查询', 'memory-only': '仅内存', disabled: '未启用', unavailable: '暂不可用', unsupported: '尚未接入' }
  return labels[state] ?? '未知'
}

/** 验证精确关联标识，不能把幂等 UUID 或全零值当请求 trace。 */
export function validServiceLogTraceId(value: string): boolean {
  return /^[0-9a-f]{32}$/.test(value) && value !== '0'.repeat(32)
}

/** 构造有界查询；时间预设在每次刷新时按当前时间重新计算。 */
export function serviceLogParameters(filters: ServiceLogFilters): URLSearchParams {
  const keyword: string = filters.keyword.trim()
  const traceId: string = filters.traceId.trim()
  if (new TextEncoder().encode(keyword).byteLength > 200) throw new Error('关键词最多 200 个 UTF-8 字节，请缩短后查询。')
  if (traceId && !validServiceLogTraceId(traceId)) throw new Error('Trace ID 须为 32 位小写十六进制且不能全为零。')
  const parameters: URLSearchParams = new URLSearchParams({ source: filters.source, level: filters.level, limit: String(serviceLogLimit) })
  if (keyword) parameters.set('q', keyword)
  if (traceId) parameters.set('traceId', traceId)
  if (filters.period === 'custom') {
    const since: Date | null = filters.since ? new Date(filters.since) : null
    const until: Date | null = filters.until ? new Date(filters.until) : null
    if (!since && !until) throw new Error('请选择至少一个自定义起止时间。')
    if ((since && Number.isNaN(since.getTime())) || (until && Number.isNaN(until.getTime()))) throw new Error('自定义时间格式无效，请重新选择。')
    if (since && until && since > until) throw new Error('开始时间不能晚于结束时间。')
    if (since) parameters.set('since', since.toISOString())
    if (until) parameters.set('until', until.toISOString())
  } else if (filters.period !== 'all') {
    const milliseconds: Record<'15m' | '1h' | '24h', number> = { '15m': 15 * 60 * 1000, '1h': 60 * 60 * 1000, '24h': 24 * 60 * 60 * 1000 }
    parameters.set('since', new Date(Date.now() - milliseconds[filters.period]).toISOString())
  }
  return parameters
}
