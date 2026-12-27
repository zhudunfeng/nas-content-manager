import { ApiError, responseTraceId, traceHeaders } from '../../utils/api'
import { assertCurrentSession } from '../../stores/session'

/** 大文件开始使用分片写盘的索引大小阈值，单位字节。 */
export const chunkDownloadThreshold: number = 64 * 1024 * 1024
/** 同时只读取一个八 MiB 分片，内存不随完整文件增长。 */
export const downloadChunkBytes: number = 8 * 1024 * 1024
/** 单个 HEAD 或分片请求（含正文读取）的超时毫秒数。 */
const requestTimeoutMs: number = 60000
/** 网络异常、短读或临时服务错误的单请求最大尝试次数。 */
const requestAttempts: number = 3
/** 首次重试等待毫秒数，后续按尝试序号递增。 */
const retryDelayMs: number = 500

/** 文件写盘只使用有界分片和原生临时文件提交。 */
export interface DownloadFileWriter {
  /** 将完整校验后的分片写到指定字节位置。 */
  write(data: { type: 'write'; position: number; data: Uint8Array<ArrayBuffer> }): Promise<void>
  /** 最终长度必须与实际 HEAD 基线一致。 */
  truncate(size: number): Promise<void>
  /** 成功后原生提交临时文件。 */
  close(): Promise<void>
  /** 取消或失败时放弃未提交的临时写入。 */
  abort(): Promise<void>
}

/** 由用户主动选择的本机目标，不保存到浏览器存储。 */
export interface DownloadFileHandle {
  /** 创建空白临时写入流，保留旧目标直到成功提交。 */
  createWritable(options: { keepExistingData: false }): Promise<DownloadFileWriter>
}

/** 下载请求始终绑定开始时的账号和统一取消信号。 */
export interface ChunkDownloadContext {
  /** 当前页面公开账号编号，绝非认证凭据。 */ userID: number
  /** 开始时的账号代次。 */ generation: number
  /** 用户取消、离页和账号切换共用的信号。 */ signal: AbortSignal
  /** 已完成写盘的字节、总长和有限重试提示。 */
  progress(downloaded: number, total: number, retry: number): void
  /** 进入提交阶段后暂停取消按钮，避免误报取消结果。 */ saving(): void
}

/** 一次 HEAD 返回的实际文件基线，不依赖过期索引大小。 */
interface FileBaseline {
  /** 实际总字节数，限制在 JavaScript 安全整数内。 */ size: number
  /** 服务端观察到的纳秒修改时间和大小标识，不冒充内容哈希。 */ version: string
}

/** 标记允许有界重试的临时读取失败。 */
class TemporaryDownloadError extends Error {}

/** 同时确认账号和取消边界，避免旧账号继续读取或写盘。 */
function assertDownload(context: ChunkDownloadContext): void {
  assertCurrentSession(context.generation)
  context.signal.throwIfAborted()
}

/** 严格读取十进制安全整数，拒绝空值、负数和精度溢出。 */
function byteLength(value: string | null): number {
  if (value === null || !/^(0|[1-9][0-9]*)$/.test(value)) throw new Error('下载响应缺少有效文件长度')
  const size: number = Number(value)
  if (!Number.isSafeInteger(size)) throw new Error('文件超过当前浏览器可安全处理的大小')
  return size
}

/** 清理不再使用的响应，防止错误响应继续传输正文。 */
async function discardResponse(response: Response): Promise<void> {
  await response.body?.cancel().catch((): void => {})
}

/** 请求身份固定为开始时的账号，当前401才通知现有登录流程。 */
async function fetchFile(url: string, method: 'GET' | 'HEAD', headers: Record<string, string>, signal: AbortSignal, context: ChunkDownloadContext): Promise<Response> {
  assertDownload(context)
  const response: Response = await fetch(url, { method, credentials: 'same-origin', cache: 'no-store', redirect: 'error', headers: traceHeaders({ ...headers, 'X-Qiku-User-ID': String(context.userID) }), signal })
  try {
    assertDownload(context)
    if (!response.ok) {
      if (response.status === 401) window.dispatchEvent(new Event('session-expired'))
      if (response.status === 408 || response.status === 429 || response.status >= 500) throw new TemporaryDownloadError('下载连接暂时不可用')
      if (response.status === 409 || response.status === 412 || response.status === 416) throw new Error('源文件已经变化，请重新开始下载')
      throw new ApiError(response.status === 401 ? '登录已失效，请重新登录后下载' : response.status === 404 ? '文件不可访问或没有下载权限' : `下载请求失败（${response.status}）`, response.status, undefined, undefined, responseTraceId(response))
    }
    const encoding: string = response.headers.get('Content-Encoding') || 'identity'
    if (encoding.toLowerCase() !== 'identity') throw new Error('下载响应被压缩，无法安全进行分片下载')
    return response
  } catch (error: unknown) {
    await discardResponse(response)
    throw error
  }
}

/** 退避等待可立即取消，不留下定时器或事件监听。 */
async function waitRetry(milliseconds: number, context: ChunkDownloadContext): Promise<void> {
  assertDownload(context)
  await new Promise<void>((resolve: () => void, reject: (reason: unknown) => void): void => {
    /** 取消退避并将同一取消原因交回调用方。 */
    function cancel(): void { clearTimeout(timer); reject(context.signal.reason) }
    const timer: ReturnType<typeof setTimeout> = setTimeout((): void => { context.signal.removeEventListener('abort', cancel); resolve() }, milliseconds)
    context.signal.addEventListener('abort', cancel, { once: true })
  })
  assertDownload(context)
}

/** 每次请求独立限时；仅网络、短读和临时HTTP错误允许有限重试。 */
async function requestWithRetry<T>(operation: (signal: AbortSignal) => Promise<T>, downloaded: number, total: number, context: ChunkDownloadContext): Promise<T> {
  for (let attempt: number = 0; attempt < requestAttempts; attempt++) {
    assertDownload(context)
    const controller: AbortController = new AbortController()
    let timedOut: boolean = false
    /** 将用户取消转发到本次请求。 */
    const cancel = (): void => controller.abort(context.signal.reason)
    context.signal.addEventListener('abort', cancel, { once: true })
    const timer: ReturnType<typeof setTimeout> = setTimeout((): void => { timedOut = true; controller.abort() }, requestTimeoutMs)
    try {
      const result: T = await operation(controller.signal)
      assertDownload(context)
      return result
    } catch (error: unknown) {
      assertDownload(context)
      const retryable: boolean = timedOut || error instanceof TemporaryDownloadError || error instanceof TypeError
      if (!retryable || attempt + 1 >= requestAttempts) throw timedOut ? new Error('下载连接超时，请检查网络后重试') : error
      console.warn('原文件分片下载正在重试', { attempt: attempt + 2 })
      context.progress(downloaded, total, attempt + 2)
    } finally {
      clearTimeout(timer)
      context.signal.removeEventListener('abort', cancel)
      controller.abort()
    }
    await waitRetry(retryDelayMs * (attempt + 1), context)
  }
  throw new Error('下载重试次数已耗尽')
}

/** 确认服务端支持范围读取，并固定本次下载实际长度和版本。 */
async function readBaseline(url: string, context: ChunkDownloadContext, downloaded: number = 0, total: number = 0): Promise<FileBaseline> {
  return requestWithRetry(async (signal: AbortSignal): Promise<FileBaseline> => {
    const response: Response = await fetchFile(url, 'HEAD', {}, signal, context)
    try {
      if (response.status !== 200 || response.headers.get('Accept-Ranges')?.toLowerCase() !== 'bytes') throw new Error('服务器暂不支持分片下载，请改用浏览器直接下载')
      const version: string = response.headers.get('X-Qiku-File-Version') || ''
      // Unix纪元之前的合法修改时间可带负号，仍按完整不透明版本精确比较。
      if (!/^-?[0-9a-f]{1,32}-[0-9a-f]{1,32}$/.test(version)) throw new Error('服务器未提供文件版本，请更新服务后重试')
      return { size: byteLength(response.headers.get('Content-Length')), version }
    } finally { await discardResponse(response) }
  }, downloaded, total, context)
}

/** 逐块填充一个固定大小的分片，短读重试，超量读取立即拒绝。 */
async function readChunk(url: string, start: number, end: number, baseline: FileBaseline, context: ChunkDownloadContext): Promise<Uint8Array<ArrayBuffer>> {
  return requestWithRetry(async (signal: AbortSignal): Promise<Uint8Array<ArrayBuffer>> => {
    const response: Response = await fetchFile(url, 'GET', { Range: `bytes=${start}-${end}`, 'X-Qiku-File-Version': baseline.version }, signal, context)
    try {
      const expected: number = end - start + 1
      if (response.status !== 206 || response.headers.get('Content-Range') !== `bytes ${start}-${end}/${baseline.size}` || byteLength(response.headers.get('Content-Length')) !== expected) throw new Error('服务器返回的分片范围或长度不正确，下载已停止')
      if (response.headers.get('X-Qiku-File-Version') !== baseline.version) throw new Error('源文件已经变化，请重新开始下载')
      if (!response.body) throw new TemporaryDownloadError('下载分片没有正文')
      const buffer: Uint8Array<ArrayBuffer> = new Uint8Array(expected)
      const reader: ReadableStreamDefaultReader<Uint8Array> = response.body.getReader()
      let offset: number = 0
      try {
        while (true) {
          const chunk: ReadableStreamReadResult<Uint8Array> = await reader.read()
          assertDownload(context)
          signal.throwIfAborted()
          if (chunk.done) break
          if (chunk.value.length > expected - offset) throw new Error('服务器返回过量分片数据，下载已停止')
          buffer.set(chunk.value, offset)
          offset += chunk.value.length
        }
      } finally {
        await reader.cancel().catch((): void => {})
        reader.releaseLock()
      }
      if (offset !== expected) throw new TemporaryDownloadError('下载分片不完整')
      return buffer
    } finally { await discardResponse(response) }
  }, start, baseline.size, context)
}

/** 只在全片校验写入后更新进度，成功关闭原生临时文件后才算完成。 */
export async function downloadFileInChunks(url: string, handle: DownloadFileHandle, context: ChunkDownloadContext): Promise<void> {
  let writer: DownloadFileWriter | null = null
  let closeStarted: boolean = false
  let aborting: Promise<void> | null = null
  /** 账号变更或取消时尽早放弃本机流，挂起写入结束后仍由catch再次清理。 */
  function abortWriter(): void { void discardWriter() }
  /** 合并并发取消；浏览器尚在写盘导致的失败允许在catch中再次尝试。 */
  async function discardWriter(): Promise<void> {
    if (!writer) return
    if (!aborting) aborting = writer.abort().catch((): void => { aborting = null })
    await aborting
  }
  try {
    const baseline: FileBaseline = await readBaseline(url, context)
    assertDownload(context)
    writer = await handle.createWritable({ keepExistingData: false })
    context.signal.addEventListener('abort', abortWriter, { once: true })
    assertDownload(context)
    context.progress(0, baseline.size, 0)
    for (let start: number = 0; start < baseline.size; start += downloadChunkBytes) {
      const end: number = Math.min(start + downloadChunkBytes, baseline.size) - 1
      const buffer: Uint8Array<ArrayBuffer> = await readChunk(url, start, end, baseline, context)
      assertDownload(context)
      await writer.write({ type: 'write', position: start, data: buffer })
      assertDownload(context)
      context.progress(end + 1, baseline.size, 0)
    }
    // 最后一片结束后再次确认文件基线，减少下载期间原地改写导致的混合版本。
    const finalBaseline: FileBaseline = await readBaseline(url, context, baseline.size, baseline.size)
    assertDownload(context)
    if (finalBaseline.size !== baseline.size || finalBaseline.version !== baseline.version) throw new Error('源文件已经变化，请重新开始下载')
    await writer.truncate(baseline.size)
    assertDownload(context)
    context.saving()
    closeStarted = true
    await writer.close()
    writer = null
    assertDownload(context)
  } catch (error: unknown) {
    await discardWriter()
    if (closeStarted) throw new Error('本机保存结果未确认，请检查目标文件后再决定是否重试')
    throw error
  } finally { context.signal.removeEventListener('abort', abortWriter) }
}
