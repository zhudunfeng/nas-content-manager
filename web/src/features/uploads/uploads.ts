import { ApiError } from '../../utils/api'
import { assertCurrentSession, sessionGeneration, sessionUserID } from '../../stores/session'

/** 首期允许本地上传的内容类型。 */
export type UploadType = 'video' | 'comic' | 'novel' | 'image'
/** 后端实际入库状态；发布完成后仍须等待扫描覆盖。 */
export type UploadImportState = 'pending' | 'queued' | 'scanning' | 'imported' | 'failed'

/** 服务端冻结的上传事实，不包含本地或服务器绝对路径。 */
export interface UploadRecord {
  /** 会话编号。 */ id: string
  /** 内容类型。 */ contentType: UploadType
  /** 展示名称。 */ title: string
  /** 目标编号。 */ targetId: string
  /** 原目标媒体库。 */ libraryId: number
  /** 传输或发布状态。 */ state: string
  /** 后台处理阶段。 */ stage: string
  /** 实际入库状态。 */ importState: UploadImportState
  /** 控制版本。 */ revision: number
  /** 文件总数。 */ fileCount: number
  /** 文件总字节。 */ totalBytes: number
  /** 服务端持久确认字节。 */ confirmedBytes: number
  /** 冻结分片字节。 */ chunkBytes: number
  /** 未发布保留截止时间。 */ expiresAt: string
  /** 安全中文错误。 */ error: string
  /** 实际入库条目。 */ itemIds: number[]
  /** 创建时间。 */ createdAt: string
  /** 更新时间。 */ updatedAt: string
}

/** 上传能力及服务端实际预算。 */
export interface UploadCapabilities {
  /** 当前可写。 */ enabled: boolean
  /** 禁用原因。 */ reason: string
  /** 支持类型。 */ supportedTypes: UploadType[]
  /** 分片字节。 */ chunkBytes: number
  /** 通用单文件上限。 */ maxFileBytes: number
  /** 单批字节上限。 */ maxBatchBytes: number
  /** 单批文件上限。 */ maxFiles: number
}

/** 应用持久化的上传开关与实际目录状态。 */
export interface UploadSettings {
  /** 保存时用于并发校验的配置版本。 */ revision: string
  /** 管理员选择的启用状态。 */ enabled: boolean
  /** 当前目录经过验证且允许上传。 */ available: boolean
  /** 未启用或目录不可用的中文原因。 */ reason: string
  /** 生效开关的配置来源。 */ source: 'saved' | 'deployment' | 'default'
}

/** 浏览器冻结的单项文件清单。 */
export interface UploadManifestFile {
  /** 稳定客户端文件编号。 */ clientFileId: string
  /** 相对组织路径。 */ relativePath: string
  /** 精确文件长度。 */ sizeBytes: number
  /** 修改时间仅用于候选匹配。 */ lastModifiedMs: number
}

/** 服务端分配的文件及确认事实。 */
export interface UploadFileRecord extends UploadManifestFile {
  /** 服务端文件编号。 */ id: string
  /** 转码后实际发布的相对路径。 */ publishedPath?: string
  /** 转码后实际发布的字节数。 */ publishedSizeBytes?: number
  /** 分片总数。 */ partCount: number
  /** 已确认字节。 */ confirmedBytes: number
  /** 合并后完整摘要。 */ sha256: string
}

/** 已确认分片，用于重选文件后的完整复核。 */
export interface UploadPart {
  /** 零起始片号。 */ index: number
  /** 精确片长度。 */ sizeBytes: number
  /** 小写 SHA-256。 */ sha256: string
}

/** 有界分页响应。 */
export interface UploadPage {
  /** 当前页上传任务。 */ uploads?: UploadRecord[]
  /** 当前页文件。 */ files?: UploadFileRecord[]
  /** 当前页分片。 */ parts?: UploadPart[]
  /** 后续游标，空表示结束。 */ nextCursor: string
}

/** 按类型给文件选择器提供提示，正文仍由服务端验证。 */
export const uploadAccept: Record<UploadType, string> = {
  video: '.mp4,.m4v,.mkv,.webm,.mov,.avi,.flv,.ts,.m2ts,.mpg,.mpeg',
  image: '.jpg,.jpeg,.png,.gif,.webp',
  comic: '.cbz,.jpg,.jpeg,.png,.gif,.webp',
  novel: '.txt,.epub',
}

/** 检查首期文件格式与现有阅读器预算。 */
export function uploadFileProblem(kind: UploadType, file: File, maxBytes: number): string {
  const extension: string = `.${file.name.split('.').pop()?.toLowerCase() || ''}`
  if (!uploadAccept[kind].split(',').includes(extension)) return '此类型暂不支持该格式'
  if (!Number.isSafeInteger(file.size) || file.size <= 0) return '文件为空或大小无效'
  let limit: number = maxBytes
  if (kind === 'image' || (kind === 'comic' && extension !== '.cbz')) limit = Math.min(limit, 32 * 1024 ** 2)
  if (extension === '.txt') limit = Math.min(limit, 16 * 1024 ** 2)
  if (extension === '.epub') limit = Math.min(limit, 64 * 1024 ** 2)
  if (extension === '.cbz') limit = Math.min(limit, 2 * 1024 ** 3)
  return file.size > limit ? '文件超过此格式的大小限制' : ''
}

/** 校验可移植相对路径，提前报告服务端同样会拒绝的名称。 */
export function uploadPathProblem(path: string): string {
  const encoder: TextEncoder = new TextEncoder()
  if (path !== path.normalize('NFC') || encoder.encode(path).length > 512 || /[\\:\u0000-\u001f\u007f<>"|?*]/.test(path)) return '文件路径包含不支持的字符或过长'
  const parts: string[] = path.split('/')
  if (parts.length > 16 || parts.some((part: string): boolean => !part || part === '.' || part === '..' || /[. ]$/.test(part) || encoder.encode(part).length > 200 || /^(CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|COM[1-9]|LPT[1-9])(?:\.|$)/i.test(part))) return '文件路径层级、名称或长度无效'
  return ''
}

/** 原始分片使用 XHR 提供发送进度，并保持 Cookie、账号代次与中止绑定。 */
export function sendUploadPart(uploadId: string, fileId: string, index: number, blob: Blob, sha256: string, signal: AbortSignal, progress: (bytes: number) => void): Promise<void> {
  const generation: number = sessionGeneration()
  const userID: number | null = sessionUserID()
  return new Promise<void>((resolve: () => void, reject: (reason: Error) => void): void => {
    const request: XMLHttpRequest = new XMLHttpRequest()
    let settled: boolean = false
    /** 统一关闭监听并阻止旧账号回调修改上传队列。 */
    function finish(error?: Error): void {
      if (settled) return
      settled = true
      signal.removeEventListener('abort', abort)
      try { assertCurrentSession(generation) } catch (stale: unknown) { reject(stale instanceof Error ? stale : new DOMException('账号已切换', 'AbortError')); return }
      if (error) reject(error)
      else resolve()
    }
    /** 暂停、退出或离开页面时中断当前原始请求。 */
    function abort(): void { request.abort(); finish(new DOMException('上传已暂停', 'AbortError')) }
    if (signal.aborted) { finish(new DOMException('上传已暂停', 'AbortError')); return }
    request.open('PUT', `/api/uploads/${encodeURIComponent(uploadId)}/files/${encodeURIComponent(fileId)}/parts/${index}`)
    request.withCredentials = true
    request.timeout = 200000
    request.setRequestHeader('Content-Type', 'application/octet-stream')
    request.setRequestHeader('X-Qiku-Part-SHA256', sha256)
    if (userID !== null) request.setRequestHeader('X-Qiku-User-ID', String(userID))
    request.upload.onprogress = (event: ProgressEvent): void => {
      if (generation === sessionGeneration() && !signal.aborted && !settled) progress(Math.min(blob.size, event.loaded))
    }
    request.onload = (): void => {
      if (generation !== sessionGeneration()) { finish(new DOMException('账号已切换', 'AbortError')); return }
      if (request.status >= 200 && request.status < 300) { finish(); return }
      let message: string = `分片上传失败（${request.status}）`
      try { const failure: { error?: unknown } = JSON.parse(request.responseText) as { error?: unknown }; if (typeof failure.error === 'string') message = failure.error } catch { /* 非 JSON 代理错误保留安全提示。 */ }
      if (request.status === 401) window.dispatchEvent(new Event('session-expired'))
      const retry: number = Number(request.getResponseHeader('Retry-After'))
      finish(new ApiError(message, request.status, Number.isInteger(retry) && retry > 0 && retry <= 300 ? retry : undefined))
    }
    request.onerror = (): void => { finish(new TypeError('网络中断，尚未确认此分片')) }
    request.ontimeout = (): void => { finish(new TypeError('分片响应超时，尚未确认')) }
    request.onabort = (): void => { finish(new DOMException('上传已暂停', 'AbortError')) }
    signal.addEventListener('abort', abort, { once: true })
    request.send(blob)
  })
}
