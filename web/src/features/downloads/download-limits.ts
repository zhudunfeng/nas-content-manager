import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import type { ComputedRef } from 'vue'
import { api, isAbort } from '../../utils/api'
import type { CollectionCapabilities } from '../collection/types'

/** 服务端统一声明的下载参数；所有预算和开关均使用安全整数。 */
export interface DownloadLimitField {
  /** 固定字段名。 */ key: string
  /** 中文名称。 */ label: string
  /** 中文功能分组。 */ group: string
  /** 中文含义和生效范围。 */ description: string
  /** 数值单位，开关使用“开关”。 */ unit: string
  /** 初始默认值。 */ default: number
  /** 可配置最小值。 */ min: number
  /** 可配置最大值。 */ max: number
}

/** 执行端返回的持久设置及正在应用的真实状态。 */
export interface DownloadSettings {
  /** 保存版本。 */ revision: string
  /** 执行端身份。 */ instanceId: string
  /** 完整的当前参数。 */ values: Record<string, number>
  /** 完整字段目录。 */ fields: DownloadLimitField[]
  /** 等待安全切换的活动任务数量。 */ applying: number
  /** 设置来源。 */ source: string
}

/** 写入结果未知时保留完整原请求。 */
export interface PendingDownloadSettings {
  /** 编辑时所基于的版本。 */ revision: string
  /** 同次保存不变的幂等编号。 */ requestId: string
  /** 同次保存不变的完整数值集合。 */ values: Record<string, number>
}

/** 仅兼容尚未提供运行设置的旧执行端，不作为新执行端的上限。 */
const legacyLimits: Readonly<Record<string, number>> = Object.freeze({ batchItems: 10, keywordCharacters: 120, searchPages: 1000, searchItems: 100, jmDefaultPages: 1500, jmCataloguePages: 10000, hgPageSize: 100, hgEpisodes: 5000 })
/** 同页面配置成功后通知仍然打开的下载入口。 */
const limitsChangedEvent: string = 'download-settings-changed'

/** 判断值是否为普通键值对象。 */
function isRecord(value: unknown): value is Record<string, unknown> { return typeof value === 'object' && value !== null && !Array.isArray(value) }

/** 拒绝不完整或类型错误的服务端快照，避免错误地显示已经生效。 */
export function parseDownloadSettings(value: unknown): DownloadSettings {
  if (!isRecord(value) || typeof value.revision !== 'string' || !value.revision || typeof value.instanceId !== 'string' || !value.instanceId || typeof value.source !== 'string' || !Number.isSafeInteger(value.applying) || Number(value.applying) < 0 || !isRecord(value.values) || !Array.isArray(value.fields) || !value.fields.length) throw new Error('下载设置响应不完整，请重新读取。')
  const seen: Set<string> = new Set<string>()
  for (const field of value.fields) {
    if (!isRecord(field) || typeof field.key !== 'string' || !/^[a-z][a-zA-Z0-9]*$/.test(field.key) || seen.has(field.key) || !['label', 'group', 'description', 'unit'].every((key: string): boolean => typeof field[key] === 'string' && !!field[key]) || !Number.isSafeInteger(field.min) || !Number.isSafeInteger(field.max) || !Number.isSafeInteger(field.default) || Number(field.min) > Number(field.default) || Number(field.default) > Number(field.max)) throw new Error('下载参数目录不完整，请重新读取。')
    const current: unknown = value.values[field.key]
    if (!Number.isSafeInteger(current) || Number(current) < Number(field.min) || Number(current) > Number(field.max)) throw new Error('下载参数值超出服务端声明范围，请重新读取。')
    seen.add(field.key)
  }
  if (Object.keys(value.values).length !== seen.size) throw new Error('下载参数集合与目录不一致，请重新读取。')
  return value as unknown as DownloadSettings
}

/** 将草稿完整验证为整数集合；关联预算仍由服务端统一校验。 */
export function downloadDraftValues(fields: DownloadLimitField[], draft: Record<string, string>): Record<string, number> {
  const values: Record<string, number> = {}
  for (const field of fields) {
    const text: string = draft[field.key] ?? ''
    const value: number = Number(text)
    if (!/^\d+$/.test(text) || !Number.isSafeInteger(value) || value < field.min || value > field.max) throw new Error(`${field.label}必须为 ${field.min}–${field.max} 的整数（${field.unit}）。`)
    values[field.key] = value
  }
  return values
}

/** 发布服务端已经确认的预算，不广播请求草稿。 */
export function publishDownloadLimits(settings: DownloadSettings): void {
  window.dispatchEvent(new CustomEvent<Record<string, number>>(limitsChangedEvent, { detail: { ...settings.values } }))
}

/** 读取新能力中的有效整数；旧版值仅作兼容，不限制新预算。 */
export function downloadLimit(values: Record<string, number> | undefined, key: string): number {
  const value: number | undefined = values?.[key]
  return Number.isSafeInteger(value) && Number(value) >= 0 ? Number(value) : legacyLimits[key] ?? 0
}

/** 弹窗读取当前服务端预算并接收同页面保存通知，卸载和换账号时释放请求。 */
export function useDownloadLimits(capabilities: () => CollectionCapabilities | null): ComputedRef<Record<string, number>> {
  const current = ref<Record<string, number> | null>(null)
  let request: AbortController | null = null
  let stopped: boolean = false
  watch((): Record<string, number> | undefined => capabilities()?.downloadLimits, (): void => { request?.abort(); request = null; void refresh() })

  /** 仅在可见页面补读能力，迟到响应不能覆盖配置成功通知。 */
  async function refresh(): Promise<void> {
    if (stopped || document.hidden || request) return
    const controller: AbortController = new AbortController()
    request = controller
    try {
      const result: CollectionCapabilities = await api<CollectionCapabilities>('/collection/capabilities', 'GET', undefined, controller.signal)
      if (!stopped && !controller.signal.aborted && request === controller) current.value = result.downloadLimits ? { ...result.downloadLimits } : null
    } catch (failure: unknown) {
      if (!stopped && !isAbort(failure)) console.warn('下载预算读取失败，保留最近服务端能力快照')
    } finally { if (request === controller) request = null }
  }
  /** 先废弃旧读取，再使用保存响应中的新参数。 */
  function receive(event: Event): void { request?.abort(); request = null; current.value = { ...(event as CustomEvent<Record<string, number>>).detail } }
  /** 返回页面后重新读取运行预算。 */
  function onReturn(): void { if (!document.hidden) void refresh() }
  /** 会话结束后同步停止旧账号的请求和监听。 */
  function dispose(): void {
    stopped = true; request?.abort(); request = null; current.value = null
    document.removeEventListener('visibilitychange', onReturn)
    window.removeEventListener(limitsChangedEvent, receive)
    window.removeEventListener('session-changing', dispose)
  }
  onMounted((): void => { window.addEventListener(limitsChangedEvent, receive); window.addEventListener('session-changing', dispose); document.addEventListener('visibilitychange', onReturn); void refresh() })
  onBeforeUnmount(dispose)
  return computed<Record<string, number>>((): Record<string, number> => ({ ...legacyLimits, ...(capabilities()?.downloadLimits || {}), ...(current.value || {}) }))
}
