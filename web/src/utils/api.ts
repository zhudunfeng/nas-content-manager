import { assertCurrentSession, sessionGeneration, sessionUserID } from '../stores/session'

/** 保留中文服务端错误与状态码的异常。 */
export class ApiError extends Error {
  /** HTTP 状态码。 */ status: number
  /** 服务端建议至少等待的秒数；缺失或不合法时不提供。 */ retryAfterSeconds?: number
  /** 重复收集资源指向的原任务编号；不表示新请求已经受理。 */ existingTaskId?: string
  /** 服务端返回的请求关联标识，不具备认证或幂等语义。 */ traceId?: string

  /** 创建请求错误，保留可供会话过期处理的状态码。 */
  constructor(message: string, status: number, retryAfterSeconds?: number, existingTaskId?: string, traceId?: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.retryAfterSeconds = retryAfterSeconds
    this.existingTaskId = existingTaskId
    this.traceId = traceId
  }
}

/** 为每个 HTTP 请求生成独立的非零小写十六进制关联标识。 */
export function createTraceId(): string {
  const bytes: Uint8Array = new Uint8Array(16)
  crypto.getRandomValues(bytes)
  // 极低概率的全零随机结果仍须符合服务端关联标识约束。
  if (bytes.every((value: number): boolean => value === 0)) bytes[0] = 1
  return Array.from(bytes, (value: number): string => value.toString(16).padStart(2, '0')).join('')
}

/** 合并原有身份及 Range 等请求头，并为这次请求创建新关联标识。 */
export function traceHeaders(headers: Record<string, string> = {}): Record<string, string> {
  return { ...headers, 'X-Trace-ID': createTraceId() }
}

/** 流式播放器每次重连或 Range 跳转读取请求头时生成独立关联标识。 */
export function streamTraceHeaders(headers: Record<string, string> = {}): Record<string, string> {
  return Object.defineProperty({ ...headers }, 'X-Trace-ID', { enumerable: true, get: createTraceId })
}

/** 只接受服务端规范关联标识，优先使用响应头并兼容错误对象字段。 */
export function responseTraceId(response: Response, bodyTraceId?: unknown): string | undefined {
  const candidates: unknown[] = [response.headers.get('X-Trace-ID'), bodyTraceId]
  return candidates.find((value: unknown): value is string => typeof value === 'string' && /^[0-9a-f]{32}$/.test(value) && value !== '0'.repeat(32))
}

/** 发送同源 JSON 请求；媒体流始终交由浏览器直接请求。 */
export async function api<T>(path: string, method: string = 'GET', body?: unknown, signal?: AbortSignal, preference?: 'respond-async'): Promise<T> {
  const generation: number = sessionGeneration()
  try {
    const headers: Record<string, string> = traceHeaders()
    if (preference) headers.Prefer = preference
    if (body !== undefined) headers['Content-Type'] = 'application/json'
    const userID: number | null = sessionUserID()
    if (userID !== null && !['/status', '/login', '/setup'].includes(path)) headers['X-Qiku-User-ID'] = String(userID)
    const response = await fetch(`/api${path}`, {
      method,
      credentials: 'same-origin',
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
      signal,
    })
    assertCurrentSession(generation)
    if (!response.ok) {
      const failure = await response.json().catch((): { error: string } => ({ error: '服务暂时不可用，请稍后重试' })) as { error?: string; existingTaskId?: unknown; traceId?: unknown }
      assertCurrentSession(generation)
      if (response.status === 401 && path !== '/login' && path !== '/setup') window.dispatchEvent(new Event('session-expired'))
      const retry: number = Number(response.headers.get('Retry-After'))
      const existingTaskId: string | undefined = response.status === 409 && typeof failure.existingTaskId === 'string' && failure.existingTaskId.length === 36 && /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(failure.existingTaskId) ? failure.existingTaskId : undefined
      throw new ApiError(failure.error || `请求失败（${response.status}）`, response.status, Number.isInteger(retry) && retry > 0 && retry <= 300 ? retry : undefined, existingTaskId, responseTraceId(response, failure.traceId))
    }
    const result: T = await response.json() as T
    assertCurrentSession(generation)
    return result
  } catch (error: unknown) {
    // 网络断开或 JSON 解析失败也必须废弃，不能让旧账号错误覆盖新会话。
    assertCurrentSession(generation)
    throw error
  }
}

/** 上传有界表单，让浏览器自行生成 multipart 分隔符。 */
export async function apiMultipart<T>(path: string, body: FormData, signal?: AbortSignal): Promise<T> {
  const generation: number = sessionGeneration()
  try {
    const userID: number | null = sessionUserID()
    const headers: Record<string, string> = traceHeaders(userID === null ? {} : { 'X-Qiku-User-ID': String(userID) })
    const response: Response = await fetch(`/api${path}`, { method: 'POST', credentials: 'same-origin', headers, body, signal })
    assertCurrentSession(generation)
    if (!response.ok) {
      const failure = await response.json().catch((): { error: string } => ({ error: '上传暂时未能确认，请保留当前表单重试' })) as { error?: string; traceId?: unknown }
      assertCurrentSession(generation)
      if (response.status === 401) window.dispatchEvent(new Event('session-expired'))
      throw new ApiError(failure.error || `上传失败（${response.status}）`, response.status, undefined, undefined, responseTraceId(response, failure.traceId))
    }
    const result: T = await response.json() as T
    assertCurrentSession(generation)
    return result
  } catch (error: unknown) {
    // 旧账号上传的迟到网络错误与正常响应采用相同的会话隔离。
    assertCurrentSession(generation)
    throw error
  }
}

/** 在 HTTP 局域网与 HTTPS 环境均可生成随机幂等键。 */
export function createRequestId(): string {
  const bytes: Uint8Array = new Uint8Array(16)
  crypto.getRandomValues(bytes)
  bytes[6] = ((bytes[6] ?? 0) % 16) + 64
  bytes[8] = ((bytes[8] ?? 0) % 64) + 128
  const hex: string = Array.from(bytes, (value: number): string => value.toString(16).padStart(2, '0')).join('')
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`
}

/** 将未知异常转换为安全的用户提示。 */
export function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : '发生未知错误，请重试'
}

/** 判断请求是否被主动取消。 */
export function isAbort(error: unknown): boolean {
  return error instanceof DOMException && error.name === 'AbortError'
}
