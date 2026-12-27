import { reactive, ref } from 'vue'
import { api, ApiError, createRequestId, errorMessage, isAbort } from '../../utils/api'
import { assertCurrentSession, sessionGeneration } from '../../stores/session'
import { hashUploadBlob } from './upload-hash'
import { sendUploadPart, type UploadFileRecord, type UploadManifestFile, type UploadPage, type UploadPart, type UploadRecord, type UploadType } from './uploads'

/** 一次明确选择的文件与冻结组织路径。 */
export interface UploadSource {
  /** 浏览器本页持有的源文件。 */ file: File
  /** 用户确认的相对路径。 */ relativePath: string
}

/** 展示队列条目，源文件只保存在本页私有 Map 中。 */
export interface UploadQueueEntry {
  /** 本页稳定编号。 */ key: string
  /** 服务端上传事实。 */ upload: UploadRecord | null
  /** 尚未建会话时的名称。 */ title: string
  /** 冻结类型。 */ contentType: UploadType
  /** 本地文件总数。 */ fileCount: number
  /** 本地总字节。 */ totalBytes: number
  /** 本页执行状态。 */ running: boolean
  /** 本地阶段提示。 */ activity: string
  /** 是否仍持有源文件。 */ hasSources: boolean
  /** 当前未确认的发送字节。 */ sendingBytes: number
  /** 本次执行的传输速度。 */ bytesPerSecond: number
  /** 可恢复的本地或网络错误。 */ error: string
}

/** 每个条目私有的源文件、冻结请求和可中止生命周期。 */
interface LocalUploadState {
  /** 所属账号代次。 */ generation: number
  /** 本次执行中止器。 */ controller: AbortController | null
  /** 客户端编号对应的源文件。 */ sources: Map<string, File>
  /** 未创建会话时冻结的清单。 */ manifest: UploadManifestFile[]
  /** 准备目标的固定幂等键。 */ targetRequestId: string
  /** 创建会话的固定幂等键。 */ createRequestId: string
  /** 已确认的目标编号。 */ targetId: string
  /** 可直接重放的清单页。 */ pages: UploadManifestFile[][]
}

/** 当前账号本页队列，不把文件正文放进浏览器持久存储。 */
export const uploadQueue = ref<UploadQueueEntry[]>([])
/** 读取或恢复列表失败时独立展示，不伪装为空队列。 */
export const uploadQueueError = ref<string>('')
/** 服务端列表下一页。 */
export const uploadQueueCursor = ref<string>('')
/** 队列列表读取状态。 */
export const uploadQueueLoading = ref<boolean>(false)
/** 浏览器队列全局最多两个哈希及发送许可。 */
const transferLimit: number = 2
/** 源文件引用按本页稳定编号隔离。 */
const localStates: Map<string, LocalUploadState> = new Map()
/** 正在使用的传输许可。 */
let activeTransfers: number = 0
/** FIFO 等待器保证任务之间轮转。 */
const transferWaiters: Array<() => void> = []
/** 列表请求由独立中止器管理。 */
let listController: AbortController | null = null

/** 每个异步边界同时核对账号、执行代次与暂停信号。 */
function checkRun(state: LocalUploadState, signal: AbortSignal): void {
  assertCurrentSession(state.generation)
  if (signal.aborted) throw new DOMException('上传已暂停', 'AbortError')
}

/** 获取全队列共享许可；中止的等待者也会按序释放位置。 */
async function transferSlot(state: LocalUploadState, signal: AbortSignal): Promise<() => void> {
  checkRun(state, signal)
  if (activeTransfers >= transferLimit) await new Promise<void>((resolve: () => void): void => { transferWaiters.push(resolve) })
  else activeTransfers++
  if (signal.aborted || state.generation !== sessionGeneration()) { releaseTransfer(); checkRun(state, signal) }
  return releaseTransfer
}

/** 把许可交给等待队列头部，避免每个任务各自增加并发。 */
function releaseTransfer(): void {
  const next: (() => void) | undefined = transferWaiters.shift()
  if (next) next()
  else activeTransfers = Math.max(0, activeTransfers - 1)
}

/** 有界退避可以被暂停或账号切换立即中断。 */
function retryDelay(milliseconds: number, signal: AbortSignal): Promise<void> {
  return new Promise<void>((resolve: () => void, reject: (reason: Error) => void): void => {
    /** 释放定时器监听并继续。 */
    function done(): void { signal.removeEventListener('abort', abort); resolve() }
    /** 中止等待，不再发送下一次尝试。 */
    function abort(): void { clearTimeout(timer); reject(new DOMException('上传已暂停', 'AbortError')) }
    const timer: ReturnType<typeof setTimeout> = setTimeout(done, milliseconds)
    signal.addEventListener('abort', abort, { once: true })
    if (signal.aborted) abort()
  })
}

/** 只有网络、限流与暂时服务错误才允许有限自动重试。 */
function transient(error: unknown): boolean { return error instanceof TypeError || (error instanceof ApiError && (error.status === 429 || error.status >= 500 && error.status !== 507)) }

/** 服务端 Retry-After 与指数抖动取较大值，最多自动重试三次。 */
function retryMilliseconds(error: unknown, attempt: number): number {
  return Math.max(error instanceof ApiError ? (error.retryAfterSeconds || 0) * 1000 : 0, Math.min(12000, 700 * 2 ** attempt) * (0.8 + Math.random() * 0.4))
}

/** 控制请求始终重用同一不可变正文，未知响应先读取事实，旧版本冲突由调用方对账。 */
async function requestRetry<T>(entry: UploadQueueEntry, state: LocalUploadState, path: string, method: string, body: unknown, signal: AbortSignal): Promise<T> {
  for (let attempt: number = 0; ; attempt++) {
    checkRun(state, signal)
    try { const result: T = await api<T>(path, method, body, signal); checkRun(state, signal); return result } catch (error: unknown) {
      checkRun(state, signal)
      if (!transient(error) || attempt >= 3) throw error
      if (entry.upload) await readUpload(entry, state, signal)
      checkRun(state, signal)
      entry.activity = `网络暂未确认，等待第 ${attempt + 1}/3 次重试`
      await retryDelay(retryMilliseconds(error, attempt), signal)
      checkRun(state, signal)
    }
  }
}

/** 合并服务端新事实，迟到分页不能回退控制状态或持久确认字节。 */
function applyUpload(entry: UploadQueueEntry, upload: UploadRecord): void {
  if (entry.upload && entry.upload.revision > upload.revision) return
  if (entry.upload?.revision === upload.revision) upload.confirmedBytes = Math.max(entry.upload.confirmedBytes, upload.confirmedBytes)
  const wasImported: boolean = entry.upload?.importState === 'imported'
  entry.upload = upload
  const duplicate: UploadQueueEntry | undefined = uploadQueue.value.find((other: UploadQueueEntry): boolean => other.key !== entry.key && other.upload?.id === upload.id && !other.running && !other.hasSources)
  if (duplicate) { localStates.get(duplicate.key)?.controller?.abort(); localStates.delete(duplicate.key); uploadQueue.value = uploadQueue.value.filter((other: UploadQueueEntry): boolean => other !== duplicate) }
  if (!wasImported && upload.importState === 'imported') window.dispatchEvent(new Event('upload-imported'))
}

/** 读取会话轻量事实，处理过程不下载媒体正文。 */
async function readUpload(entry: UploadQueueEntry, state: LocalUploadState, signal: AbortSignal): Promise<UploadRecord> {
  if (!entry.upload) throw new Error('上传会话尚未建立')
  const result: { upload: UploadRecord } = await api(`/uploads/${entry.upload.id}`, 'GET', undefined, signal)
  checkRun(state, signal)
  applyUpload(entry, result.upload)
  return result.upload
}

/** 有界分页读取冻结清单，严格停在服务端声明的文件总数。 */
async function readFiles(entry: UploadQueueEntry, state: LocalUploadState, signal: AbortSignal): Promise<UploadFileRecord[]> {
  if (!entry.upload) throw new Error('上传会话尚未建立')
  const files: UploadFileRecord[] = []
  let cursor: string = ''
  do {
    const result: UploadPage = await api(`/uploads/${entry.upload.id}/files?pageSize=100&cursor=${encodeURIComponent(cursor)}`, 'GET', undefined, signal)
    checkRun(state, signal)
    files.push(...result.files || [])
    if (files.length > entry.upload.fileCount || result.nextCursor && result.nextCursor === cursor) throw new Error('服务器文件清单不一致，请刷新确认')
    cursor = result.nextCursor
  } while (cursor)
  return files
}

/** 按客户端编号的字节升序编码协议清单，与服务端 NUL 分隔协议一致。 */
async function manifestHash(files: UploadFileRecord[], signal: AbortSignal): Promise<string> {
  const ordered: UploadFileRecord[] = [...files].sort((left: UploadFileRecord, right: UploadFileRecord): number => left.clientFileId < right.clientFileId ? -1 : left.clientFileId > right.clientFileId ? 1 : 0)
  return hashUploadBlob(new Blob(ordered.map((file: UploadFileRecord): string => `${file.clientFileId}\0${file.relativePath}\0${file.sizeBytes}\0${file.lastModifiedMs}\n`)), signal)
}

/** 把冻结清单分成同时满足 64 项和 64 KiB 的控制页。 */
function manifestPages(files: UploadManifestFile[]): UploadManifestFile[][] {
  const pages: UploadManifestFile[][] = []
  let page: UploadManifestFile[] = []
  const encoder: TextEncoder = new TextEncoder()
  for (const file of files) {
    if (page.length === 64 || encoder.encode(JSON.stringify({ files: [...page, file] })).length > 64000) { pages.push(page); page = [] }
    page.push(file)
  }
  if (page.length) pages.push(page)
  return pages
}

/** 显式确认后冻结文件与创建意图，并立即加入本页队列。 */
export function enqueueUpload(kind: UploadType, title: string, sources: UploadSource[]): void {
  const key: string = createRequestId()
  const manifest: UploadManifestFile[] = sources.map((source: UploadSource, index: number): UploadManifestFile => ({ clientFileId: `file-${index}`, relativePath: source.relativePath, sizeBytes: source.file.size, lastModifiedMs: source.file.lastModified }))
  const state: LocalUploadState = { generation: sessionGeneration(), controller: null, sources: new Map(sources.map((source: UploadSource, index: number): [string, File] => [`file-${index}`, source.file])), manifest, targetRequestId: createRequestId(), createRequestId: key, targetId: '', pages: manifestPages(manifest) }
  const entry: UploadQueueEntry = reactive({ key, upload: null, title, contentType: kind, fileCount: sources.length, totalBytes: sources.reduce((sum: number, source: UploadSource): number => sum + source.file.size, 0), running: false, activity: '准备上传', hasSources: true, sendingBytes: 0, bytesPerSecond: 0, error: '' })
  localStates.set(key, state)
  uploadQueue.value.unshift(entry)
  console.info('本地上传已加入队列', { type: kind, files: sources.length, bytes: entry.totalBytes })
  void resumeUpload(entry)
}

/** 冻结清单登记完成后，只使用服务端文件编号发送正文。 */
async function prepareUpload(entry: UploadQueueEntry, state: LocalUploadState, signal: AbortSignal): Promise<UploadFileRecord[]> {
  if (!entry.upload) {
    entry.activity = '准备专属上传媒体库'
    const target: { target: { id: string } } = await requestRetry(entry, state, '/uploads/targets', 'POST', { requestId: state.targetRequestId, contentType: entry.contentType }, signal)
    checkRun(state, signal)
    state.targetId = target.target.id
    const created: { upload: UploadRecord } = await requestRetry(entry, state, '/uploads', 'POST', { requestId: state.createRequestId, targetId: state.targetId, contentType: entry.contentType, fileCount: entry.fileCount, totalBytes: entry.totalBytes, title: entry.title }, signal)
    checkRun(state, signal)
    applyUpload(entry, created.upload)
  } else await readUpload(entry, state, signal)
  checkRun(state, signal)
  if (!entry.upload) throw new Error('上传会话尚未确认')
  if (entry.upload.state === 'manifesting') {
    if (!state.pages.length) throw new Error('文件清单尚未完成登记，请取消此草稿后重新上传')
    entry.activity = '登记并核对文件清单'
    for (let page: number = 0; page < state.pages.length; page++) {
      await requestRetry(entry, state, `/uploads/${entry.upload.id}/manifest/${page}`, 'PUT', { files: state.pages[page] }, signal)
      checkRun(state, signal)
    }
    const files: UploadFileRecord[] = await readFiles(entry, state, signal)
    checkRun(state, signal)
    const hash: string = await manifestHash(files, signal)
    checkRun(state, signal)
    const sealed: { upload: UploadRecord } = await requestRetry(entry, state, `/uploads/${entry.upload.id}/seal`, 'POST', { revision: entry.upload.revision, manifestHash: hash }, signal)
    checkRun(state, signal)
    applyUpload(entry, sealed.upload)
    return files
  }
  return readFiles(entry, state, signal)
}

/** 读取一个文件的确认账本，摘要集合只包含当前文件。 */
async function readParts(entry: UploadQueueEntry, file: UploadFileRecord, state: LocalUploadState, signal: AbortSignal): Promise<Map<number, UploadPart>> {
  const parts: Map<number, UploadPart> = new Map()
  let cursor: string = ''
  do {
    const result: UploadPage = await api(`/uploads/${entry.upload?.id}/files/${file.id}/parts?pageSize=256&cursor=${encodeURIComponent(cursor)}`, 'GET', undefined, signal)
    checkRun(state, signal)
    for (const part of result.parts || []) {
      if (!Number.isSafeInteger(part.index) || part.index < 0 || part.index >= file.partCount || parts.has(part.index)) throw new Error('服务器分片账本不一致，请刷新确认')
      parts.set(part.index, part)
    }
    if (result.nextCursor && result.nextCursor === cursor) throw new Error('服务器分片分页不一致')
    cursor = result.nextCursor
  } while (cursor)
  return parts
}

/** 对未知分片响应先查账，原内容确认后才继续下一片。 */
async function transferPart(entry: UploadQueueEntry, file: UploadFileRecord, index: number, blob: Blob, hash: string, state: LocalUploadState, signal: AbortSignal, progress: (bytes: number) => void): Promise<void> {
  for (let attempt: number = 0; ; attempt++) {
    try { await sendUploadPart(entry.upload!.id, file.id, index, blob, hash, signal, progress); checkRun(state, signal); return } catch (error: unknown) {
      checkRun(state, signal)
      if (!transient(error)) throw error
      // 响应丢失不代表失败；先查持久摘要，再决定是否重发相同分片。
      const confirmed: Map<number, UploadPart> = await readParts(entry, file, state, signal)
      checkRun(state, signal)
      const accepted: UploadPart | undefined = confirmed.get(index)
      if (accepted) { if (accepted.sha256 !== hash || accepted.sizeBytes !== blob.size) throw new Error('该分片已被不同内容占用，请重新创建上传'); return }
      if (attempt >= 3) throw error
      entry.activity = `分片暂未确认，等待第 ${attempt + 1}/3 次重试`
      await retryDelay(retryMilliseconds(error, attempt), signal)
      checkRun(state, signal)
    }
  }
}

/** 重选源文件后逐个复核所有已确认片，不能凭名称和大小沿用正文。 */
async function transferFile(entry: UploadQueueEntry, file: UploadFileRecord, state: LocalUploadState, signal: AbortSignal): Promise<void> {
  const selectedSource: File | undefined = state.sources.get(file.clientFileId)
  if (!selectedSource || selectedSource.size !== file.sizeBytes) throw new Error(`请重新选择完整源文件：${file.relativePath}`)
  const source: File = selectedSource
  const parts: Map<number, UploadPart> = await readParts(entry, file, state, signal)
  checkRun(state, signal)
  const chunkBytes: number = entry.upload!.chunkBytes
  if (!Number.isSafeInteger(chunkBytes) || chunkBytes < 1 || chunkBytes > 16 * 1024 ** 2) throw new Error('服务端分片预算无效')
  for (const part of parts.values()) {
    const release: () => void = await transferSlot(state, signal)
    try {
      checkRun(state, signal)
      entry.activity = `复核已确认分片：${file.relativePath}（${part.index + 1}/${file.partCount}）`
      const blob: Blob = source.slice(part.index * chunkBytes, Math.min(source.size, (part.index + 1) * chunkBytes))
      const hash: string = await hashUploadBlob(blob, signal)
      checkRun(state, signal)
      if (blob.size !== part.sizeBytes || hash !== part.sha256) throw new Error(`源文件与已上传内容不同，已停止续传：${file.relativePath}`)
    } finally { release() }
  }
  let nextIndex: number = 0
  let sentBytes: number = 0
  const started: number = performance.now()
  const activeProgress: Map<number, number> = new Map()
  /** 合计当前未确认分片的实际发送量，不计入持久确认进度。 */
  function updateProgress(): void {
    if (state.generation !== sessionGeneration() || signal.aborted) return
    entry.sendingBytes = [...activeProgress.values()].reduce((sum: number, bytes: number): number => sum + bytes, 0)
    entry.bytesPerSecond = (sentBytes + entry.sendingBytes) / Math.max(0.1, (performance.now() - started) / 1000)
  }
  /** 共享索引分配缺失片，许可仍由全页面统一 FIFO 管理。 */
  async function worker(): Promise<void> {
    while (nextIndex < file.partCount) {
      const index: number = nextIndex++
      if (parts.has(index)) continue
      const release: () => void = await transferSlot(state, signal)
      try {
        checkRun(state, signal)
        entry.activity = `发送：${file.relativePath}（${index + 1}/${file.partCount}）`
        const blob: Blob = source.slice(index * chunkBytes, Math.min(source.size, (index + 1) * chunkBytes))
        const hash: string = await hashUploadBlob(blob, signal)
        checkRun(state, signal)
        await transferPart(entry, file, index, blob, hash, state, signal, (bytes: number): void => { if (state.generation === sessionGeneration() && !signal.aborted) { activeProgress.set(index, bytes); updateProgress() } })
        checkRun(state, signal)
        sentBytes += blob.size
        if (entry.upload) entry.upload.confirmedBytes = Math.min(entry.upload.totalBytes, entry.upload.confirmedBytes + blob.size)
      } finally { release(); activeProgress.delete(index); updateProgress() }
    }
  }
  await Promise.all([worker(), worker()])
}

/** 继续本页任务；服务端处理、发布、实际入库分别显示。 */
export async function resumeUpload(entry: UploadQueueEntry): Promise<void> {
  const state: LocalUploadState | undefined = localStates.get(entry.key)
  if (!state || entry.running || state.generation !== sessionGeneration()) return
  const controller: AbortController = new AbortController()
  state.controller = controller
  entry.running = true
  entry.error = ''
  try {
    const files: UploadFileRecord[] = await prepareUpload(entry, state, controller.signal)
    checkRun(state, controller.signal)
    if (entry.upload?.state !== 'receiving') { entry.activity = ''; return }
    if (!state.sources.size && entry.upload.confirmedBytes !== entry.upload.totalBytes) throw new Error('请重新选择源文件后继续；已确认分片会逐片复核')
    const missing: string[] = []
    for (const file of files) {
      if (!state.sources.has(file.clientFileId)) { if (file.confirmedBytes < file.sizeBytes) missing.push(file.relativePath); continue }
      await transferFile(entry, file, state, controller.signal)
      checkRun(state, controller.signal)
    }
    await readUpload(entry, state, controller.signal)
    checkRun(state, controller.signal)
    if (entry.upload?.state === 'receiving' && entry.upload.confirmedBytes === entry.upload.totalBytes) {
      entry.activity = '分片已确认，提交后台校验'
      const completed: { upload: UploadRecord } = await requestRetry(entry, state, `/uploads/${entry.upload.id}/complete`, 'POST', { revision: entry.upload.revision, requestId: createRequestId() }, controller.signal)
      checkRun(state, controller.signal)
      applyUpload(entry, completed.upload)
    }
    entry.activity = missing.length ? `其余文件已发送，仍需重新选择 ${missing.length} 个源文件：${missing.slice(0, 3).join('、')}` : ''
  } catch (error: unknown) {
    if (state.generation !== sessionGeneration() || state.controller !== controller) return
    controller.abort()
    if (!isAbort(error)) { entry.error = errorMessage(error); entry.activity = ''; console.warn('本地上传已停止等待处理', { uploadId: entry.upload?.id, reason: entry.error }) }
  } finally {
    if (state.generation === sessionGeneration() && state.controller === controller) { state.controller = null; entry.running = false; entry.sendingBytes = 0; entry.bytesPerSecond = 0 }
  }
}

/** 暂停只停止本页发送，不取消服务端已确认分片或后台处理。 */
export function pauseUpload(entry: UploadQueueEntry): void {
  const state: LocalUploadState | undefined = localStates.get(entry.key)
  state?.controller?.abort()
  entry.activity = '已暂停，保留服务端已确认分片'
}

/** 恢复后的源文件按规范路径精确匹配；单层多选只允许唯一同名候选。 */
export async function attachUploadSources(entry: UploadQueueEntry, sources: File[]): Promise<void> {
  const state: LocalUploadState | undefined = localStates.get(entry.key)
  if (!state || entry.running) return
  const controller: AbortController = new AbortController()
  state.controller = controller
  entry.running = true
  entry.error = ''
  try {
    const files: UploadFileRecord[] = await readFiles(entry, state, controller.signal)
    checkRun(state, controller.signal)
    const matches: Map<string, File> = new Map(state.sources)
    const exactByPath: Map<string, File[]> = new Map()
    const looseByName: Map<string, File[]> = new Map()
    const assigned: Map<File, string> = new Map([...matches].map(([id, file]: [string, File]): [File, string] => [file, id]))
    for (const source of sources) {
      const exactKey: string = `${source.webkitRelativePath || source.name}\0${source.size}`
      exactByPath.set(exactKey, [...exactByPath.get(exactKey) || [], source])
      if (!source.webkitRelativePath) { const looseKey: string = `${source.name}\0${source.size}`; looseByName.set(looseKey, [...looseByName.get(looseKey) || [], source]) }
    }
    for (const file of files) {
      const exact: File[] = exactByPath.get(`${file.relativePath}\0${file.sizeBytes}`) || []
      const candidates: File[] = exact.length ? exact : looseByName.get(`${file.relativePath.split('/').pop()}\0${file.sizeBytes}`) || []
      if (!candidates.length) continue
      if (candidates.length !== 1 || assigned.has(candidates[0]) && assigned.get(candidates[0]) !== file.clientFileId) throw new Error(`源文件同名候选不唯一：${file.relativePath}`)
      matches.set(file.clientFileId, candidates[0])
      assigned.set(candidates[0], file.clientFileId)
    }
    if (files.length !== entry.fileCount) throw new Error('该草稿的文件清单尚未登记完整，请取消后重新上传')
    if (!matches.size) throw new Error('没有找到路径和大小匹配的源文件，请检查文件或选择完整目录')
    state.sources = matches
    entry.hasSources = true
    entry.activity = `已匹配 ${matches.size}/${files.length} 个源文件，继续时将逐片复核已确认内容`
  } catch (error: unknown) {
    if (state.generation === sessionGeneration() && !isAbort(error)) entry.error = errorMessage(error)
  } finally {
    if (state.generation === sessionGeneration() && state.controller === controller) { entry.running = false; state.controller = null }
  }
}

/** 执行取消、重试整理或仅重试入库，冲突后读取事实供用户再次决定。 */
export async function uploadAction(entry: UploadQueueEntry, action: 'cancel' | 'retry-processing' | 'retry-import'): Promise<void> {
  const state: LocalUploadState | undefined = localStates.get(entry.key)
  if (!state || entry.running) return
  if (!entry.upload && !state.targetId) { state.sources.clear(); localStates.delete(entry.key); uploadQueue.value = uploadQueue.value.filter((value: UploadQueueEntry): boolean => value.key !== entry.key); return }
  const controller: AbortController = new AbortController()
  state.controller?.abort()
  state.controller = controller
  entry.running = true
  entry.error = ''
  try {
    if (!entry.upload) {
      // 创建响应丢失时先用原幂等键查回会话，再取消，避免遗留不可见预约。
      const recovered: { upload: UploadRecord } = await requestRetry(entry, state, '/uploads', 'POST', { requestId: state.createRequestId, targetId: state.targetId, contentType: entry.contentType, fileCount: entry.fileCount, totalBytes: entry.totalBytes, title: entry.title }, controller.signal)
      checkRun(state, controller.signal)
      applyUpload(entry, recovered.upload)
    }
    if (!entry.upload) throw new Error('上传状态尚未确认，请刷新队列')
    const result: { upload: UploadRecord } = await requestRetry(entry, state, `/uploads/${entry.upload.id}/${action}`, 'POST', { revision: entry.upload.revision, requestId: createRequestId() }, controller.signal)
    checkRun(state, controller.signal)
    applyUpload(entry, result.upload)
    if (result.upload.state === 'cancelled' || result.upload.state === 'published') { state.sources.clear(); entry.hasSources = false }
  } catch (error: unknown) {
    if (state.generation !== sessionGeneration() || isAbort(error)) return
    entry.error = errorMessage(error)
    try { await readUpload(entry, state, controller.signal); checkRun(state, controller.signal) } catch (readError: unknown) { if (state.generation === sessionGeneration() && !isAbort(readError)) entry.error += `；状态读取失败：${errorMessage(readError)}` }
  } finally {
    if (state.generation === sessionGeneration() && state.controller === controller) { entry.running = false; state.controller = null }
  }
}

/** 当前账号分页恢复会话；关闭面板后仍可为后台处理轮询。 */
export async function refreshUploadQueue(more: boolean = false): Promise<void> {
  if (uploadQueueLoading.value) return
  const generation: number = sessionGeneration()
  const controller: AbortController = new AbortController()
  listController = controller
  uploadQueueLoading.value = true
  uploadQueueError.value = ''
  try {
    const cursor: string = more ? uploadQueueCursor.value : ''
    const result: UploadPage = await api(`/uploads?pageSize=50&cursor=${encodeURIComponent(cursor)}`, 'GET', undefined, controller.signal)
    assertCurrentSession(generation)
    // 历史每页有界替换；仍持有源文件或后台进行中的任务继续保留在队列。
    const pageIDs: Set<string> = new Set((result.uploads || []).map((upload: UploadRecord): string => upload.id))
    uploadQueue.value = uploadQueue.value.filter((entry: UploadQueueEntry): boolean => {
      const terminal: boolean = !!entry.upload && (['cancelled', 'expired'].includes(entry.upload.state) || entry.upload.state === 'published' && ['imported', 'failed'].includes(entry.upload.importState))
      if (!terminal || entry.running || entry.hasSources || pageIDs.has(entry.upload!.id)) return true
      localStates.get(entry.key)?.controller?.abort()
      localStates.delete(entry.key)
      return false
    })
    for (const upload of result.uploads || []) {
      const existing: UploadQueueEntry | undefined = uploadQueue.value.find((entry: UploadQueueEntry): boolean => entry.upload?.id === upload.id)
      if (existing) { applyUpload(existing, upload); continue }
      const entry: UploadQueueEntry = reactive({ key: upload.id, upload, title: upload.title, contentType: upload.contentType, fileCount: upload.fileCount, totalBytes: upload.totalBytes, running: false, activity: '', hasSources: false, sendingBytes: 0, bytesPerSecond: 0, error: '' })
      localStates.set(entry.key, { generation, controller: null, sources: new Map(), manifest: [], targetRequestId: '', createRequestId: '', targetId: upload.targetId, pages: [] })
      uploadQueue.value.push(entry)
    }
    if (more || !cursor) uploadQueueCursor.value = result.nextCursor
  } catch (error: unknown) { if (generation === sessionGeneration() && !isAbort(error)) uploadQueueError.value = errorMessage(error) } finally {
    if (generation === sessionGeneration() && listController === controller) { uploadQueueLoading.value = false; listController = null }
  }
}

/** 刷新已展示的后台任务，避免随机编号分页遗漏活跃任务。 */
export async function pollUploadQueue(): Promise<void> {
  for (const entry of uploadQueue.value) {
    const state: LocalUploadState | undefined = localStates.get(entry.key)
    if (!state || state.controller || !entry.upload || !['processing', 'publishing', 'cancelling', 'published'].includes(entry.upload.state) || entry.upload.state === 'published' && !['pending', 'queued', 'scanning'].includes(entry.upload.importState)) continue
    const controller: AbortController = new AbortController()
    state.controller = controller
    try { await readUpload(entry, state, controller.signal); checkRun(state, controller.signal); entry.error = ''; if (entry.upload.state === 'published') { state.sources.clear(); entry.hasSources = false } } catch (error: unknown) { if (state.generation === sessionGeneration() && !isAbort(error)) entry.error = `状态更新失败：${errorMessage(error)}` } finally { if (state.generation === sessionGeneration() && state.controller === controller) state.controller = null }
  }
}

/** 账号切换同步中止请求与 Worker，释放所有 File 引用和旧账号列表。 */
export function resetUploadQueue(): void {
  listController?.abort()
  listController = null
  for (const state of localStates.values()) { state.controller?.abort(); state.sources.clear() }
  localStates.clear()
  uploadQueue.value = []
  uploadQueueError.value = ''
  uploadQueueCursor.value = ''
  uploadQueueLoading.value = false
}

window.addEventListener('session-changing', resetUploadQueue)
window.addEventListener('pagehide', (): void => { for (const entry of uploadQueue.value) if (entry.running) pauseUpload(entry) })
