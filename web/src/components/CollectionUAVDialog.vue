<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { api, ApiError, createRequestId, isAbort } from '../api'
import { collectionTime } from '../collection'
import { downloadLimit, useDownloadLimits } from '../download-limits'
import { uavSiteDefinition, uavSites } from '../uav'
import type { UAVSiteDefinition } from '../uav'
import type { CollectionCapabilities, CollectionCapability, CollectionPreview, CollectionSource, CollectionTask, CollectionUAVAccessMode, CollectionUAVItem, CollectionUAVOptions, CollectionUAVPage, CollectionUAVResolution, CollectionUAVRoute, CollectionUAVSite, Library } from '../types'
import CollectionTargetFields from './CollectionTargetFields.vue'
import DialogShell from './DialogShell.vue'
import Icon from './Icon.vue'

/** 视频入口只接收已保存的来源与现有媒体库。 */
interface Props {
  /** 来源快照。 */ sources: CollectionSource[]
  /** 现有媒体库。 */ libraries: Library[]
  /** 实际执行端能力。 */ capabilities: CollectionCapabilities | null
  /** 优先选择的来源。 */ initialSourceId?: string
}
/** 首次提交后固定意图，网络结果不明时仍复用原始请求。 */
interface TaskInput {
  /** 持久幂等编号。 */ requestId: string
  /** 已确认的预览。 */ previewId: string
  /** 固定视频分类。 */ contentType: 'video'
  /** 是否创建独立媒体库。 */ createLibrary: boolean
  /** 现有目标库。 */ libraryId: number
}
/** 同一搜索意图内跨页保留的有界选择，展示标题不作为下载依据。 */
interface SearchSelection {
  /** 当前站点规范单视频编号。 */ videoId: string
  /** 仅供用户核对的搜索标题。 */ title: string
}
/** 每条视频独立保留预览、幂等请求和实际任务事实。 */
interface BatchRow {
  /** 当前站点规范单视频编号。 */ videoId: string
  /** 仅用于预览失败时的搜索摘要。 */ title: string
  /** 已由服务端确认的当前预览。 */ preview: CollectionPreview | null
  /** 独立预览与受理状态。 */ state: 'waiting' | 'previewing' | 'ready' | 'preview_failed' | 'submitting' | 'submitted' | 'submit_failed' | 'existing'
  /** 可安全展示的中文错误。 */ error: string
  /** 发送前冻结的完整任务请求。 */ input: TaskInput | null
  /** 已读取的实际持久任务。 */ task: CollectionTask | null
  /** 去重冲突明确指定的原任务编号。 */ existingTaskId: string
}
const props = defineProps<Props>()
/** 下载入口使用执行端当前批量与关键词预算。 */
const downloadLimits = useDownloadLimits((): CollectionCapabilities | null => props.capabilities)
const collectionBatchLimit = computed<number>((): number => downloadLimit(downloadLimits.value, 'batchItems'))
const keywordLimit = computed<number>((): number => downloadLimit(downloadLimits.value, 'keywordCharacters'))
const emit = defineEmits<{ close: []; created: [task: CollectionTask]; 'open-task': [task: CollectionTask] }>()
const sources = computed<CollectionSource[]>((): CollectionSource[] => props.sources.filter((source: CollectionSource): boolean => source.kind === 'uav' && source.enabled))
const sourceId = ref<string>(sources.value.find((source: CollectionSource): boolean => source.id === props.initialSourceId)?.id || sources.value[0]?.id || '')
const site = ref<CollectionUAVSite>('jable')
/** 黄果跳过页也消耗展开集数，因此页码同时受展开预算约束。 */
const searchPageLimit = computed<number>((): number => Math.min(downloadLimit(downloadLimits.value, 'searchPages'), site.value === 'huangguo' ? Math.ceil(downloadLimit(downloadLimits.value, 'hgEpisodes') / downloadLimit(downloadLimits.value, 'hgPageSize')) : Number.MAX_SAFE_INTEGER))
const definition = computed<UAVSiteDefinition>((): UAVSiteDefinition => uavSiteDefinition(site.value))
const source = computed<CollectionSource | undefined>((): CollectionSource | undefined => sources.value.find((entry: CollectionSource): boolean => entry.id === sourceId.value))
const mode = ref<'search' | 'url'>('search')
const query = ref<string>('')
const videoURL = ref<string>('')
const accessMode = ref<CollectionUAVAccessMode>('anonymous')
const mirror = ref<string>('')
const route = ref<CollectionUAVRoute>('auto')
const resolution = ref<CollectionUAVResolution>('highest')
const result = ref<CollectionUAVPage | null>(null)
/** 跨页选择只保存在本弹窗，不写入账号或设备缓存。 */
const searchSelection = ref<SearchSelection[]>([])
/** 批次展示与搜索/链接模式分开，保持原单条入口。 */
const batchActive = ref<boolean>(false)
const rows = ref<BatchRow[]>([])
const searchError = ref<string>('')
const searching = ref<boolean>(false)
const selected = ref<CollectionUAVItem | null>(null)
const preview = ref<CollectionPreview | null>(null)
const busy = ref<boolean>(false)
const previewing = ref<boolean>(false)
const error = ref<string>('')
const preferenceLoading = ref<boolean>(false)
const createLibrary = ref<boolean>(true)
const libraryId = ref<number>(0)
const input = ref<TaskInput | null>(null)
const existingTaskId = ref<string>('')
const now = ref<number>(Date.now())
const controller: AbortController = new AbortController()
let searchController: AbortController | null = null
let previewController: AbortController | null = null
/** 元数据代数独立于任务请求，来源刷新不能改变已发出的任务身份。 */
let previewGeneration: number = 0
const locked = computed<boolean>((): boolean => input.value !== null || rows.value.some((row: BatchRow): boolean => row.input !== null))
/** 每秒检查预览有效期，退出时释放计时器。 */
const expiryTimer: ReturnType<typeof setInterval> = setInterval((): void => { now.value = Date.now() }, 1000)
const expired = computed<boolean>((): boolean => !!preview.value && previewExpired(preview.value))
const targetMissing = computed<boolean>((): boolean => !createLibrary.value && !libraryId.value)
const selectedSearchIds = computed<Set<string>>((): Set<string> => new Set<string>(searchSelection.value.map((item: SearchSelection): string => item.videoId)))
/** 当前页未勾选项去重后整页加入，不静默截断超出上限的结果。 */
const unselectedPageItems = computed<CollectionUAVItem[]>((): CollectionUAVItem[] => [...new Map<string, CollectionUAVItem>((result.value?.items || []).filter((item: CollectionUAVItem): boolean => !selectedSearchIds.value.has(item.videoId)).map((item: CollectionUAVItem): [string, CollectionUAVItem] => [item.videoId, item])).values()])
const pageSelectionOverLimit = computed<boolean>((): boolean => searchSelection.value.length + unselectedPageItems.value.length > collectionBatchLimit.value)
const batchSubmittable = computed<BatchRow[]>((): BatchRow[] => rows.value.filter(canSubmitRow))
const batchSubmitted = computed<number>((): number => rows.value.filter((row: BatchRow): boolean => row.state === 'submitted').length)
const batchExisting = computed<number>((): number => rows.value.filter((row: BatchRow): boolean => row.state === 'existing').length)
const matchingAuthHosts = computed<string[]>((): string[] => (source.value?.uavAuthHosts || []).filter((host: string): boolean => definition.value.hosts.includes(host) && (!mirror.value || host === mirror.value)))
const unavailableReason = computed<string>((): string => {
  if (!sources.value.some((source: CollectionSource): boolean => source.id === sourceId.value)) return '还没有启用的 UAV 来源，请先添加或启用视频插件来源。'
  if (!props.capabilities) return '平台能力尚未读取成功，请关闭弹窗并刷新状态。'
  if (!props.capabilities.workerReady) return props.capabilities.workerReason || '获取执行端尚未连接。'
  const capability = props.capabilities.capabilities.find((entry: CollectionCapability): boolean => entry.kind === 'uav')
  if (!capability?.available) return capability?.reason || '执行端尚未启用或安装 UAV 视频插件，请按部署文档配置后重启执行端。'
  if (accessMode.value === 'authenticated' && !matchingAuthHosts.value.length) return '当前站点或镜像没有已保存会话，请在视频来源中配置对应域名的 Cookie 与 User-Agent。'
  return ''
})

/** 只组装公开选择，省略默认字段以保留历史请求语义。 */
function options(): CollectionUAVOptions | undefined {
  const value: CollectionUAVOptions = {}
  if (accessMode.value !== 'anonymous') value.accessMode = accessMode.value
  if (mirror.value) value.mirror = mirror.value
  if (site.value === 'supjav' && route.value !== 'auto') value.route = route.value
  if (resolution.value !== 'highest') value.resolution = resolution.value
  return Object.keys(value).length ? value : undefined
}
/** 服务端错误沿用中文诊断，浏览器异常提供固定恢复提示。 */
function videoErrorMessage(failure: unknown): string {
  return failure instanceof ApiError ? failure.message : '网络连接中断或响应未能读取，请检查连接后重试。'
}
/** 新任务不能使用过期预览，未知提交仍可核对原请求。 */
function previewExpired(value: CollectionPreview): boolean { return !Number.isFinite(Date.parse(value.expiresAt)) || Date.parse(value.expiresAt) <= now.value }
/** 元数据响应同时受弹窗生命周期和当前选择代数约束。 */
function currentPreviewGeneration(generation: number): boolean { return !controller.signal.aborted && generation === previewGeneration }
/** 取消旧搜索并隔离迟到响应，错误不作为空结果展示。 */
function clearSearch(): void {
  searchController?.abort()
  searchController = null
  searching.value = false
  result.value = null
  searchError.value = ''
}
/** 输入变化使旧选择和预览失效，已提交意图保持锁定。 */
function clearSelection(): void {
  if (locked.value) return
  previewController?.abort()
  previewController = null
  previewing.value = false
  selected.value = null
  preview.value = null
  error.value = ''
}
/** 选择一条搜索视频，达到批次上限后仍允许取消。 */
function toggleSearchVideo(item: CollectionUAVItem, event: Event): void {
  if (busy.value || locked.value || searching.value || unavailableReason.value) return
  const checkbox: HTMLInputElement = event.target as HTMLInputElement
  if (!checkbox.checked) { removeSearchVideo(item.videoId); return }
  if (selectedSearchIds.value.has(item.videoId)) return
  if (searchSelection.value.length >= collectionBatchLimit.value) { checkbox.checked = false; return }
  searchSelection.value = [...searchSelection.value, { videoId: item.videoId, title: item.title }]
}
/** 跨页摘要可直接取消视频，不要求返回原页。 */
function removeSearchVideo(id: string): void {
  if (busy.value || locked.value || searching.value || unavailableReason.value) return
  searchSelection.value = searchSelection.value.filter((item: SearchSelection): boolean => item.videoId !== id)
}
/** 清空已选但保留当前搜索结果及关键词。 */
function clearSearchSelection(): void {
  if (busy.value || locked.value || searching.value || unavailableReason.value) return
  searchSelection.value = []
}
/** 全选本页必须能容纳所有剩余条目，容量不足时保持原选择。 */
function selectSearchPage(): void {
  if (busy.value || locked.value || searching.value || unavailableReason.value || pageSelectionOverLimit.value) return
  searchSelection.value = [...searchSelection.value, ...unselectedPageItems.value.map((item: CollectionUAVItem): SearchSelection => ({ videoId: item.videoId, title: item.title }))]
}
/** 返回搜索只丢弃未提交批次，已经发出的请求必须留在当前结果中核对。 */
function leaveBatch(): void {
  if (busy.value || locked.value) return
  batchActive.value = false
  rows.value = []
  error.value = ''
}
/** 查询固定站点的一页结果，不推测上游未知的总数量。 */
async function search(page: number = 1): Promise<void> {
  if (busy.value || locked.value || unavailableReason.value || !definition.value.searchable || mode.value !== 'search') return
  const value: string = query.value.trim()
  if (!value || Array.from(value).length > keywordLimit.value || /[\u0000-\u001f\u007f]/.test(value)) { searchError.value = `请输入 1–${keywordLimit.value} 个字符的视频关键词。`; return }
  if (!Number.isSafeInteger(page) || page < 1 || page > searchPageLimit.value) { searchError.value = `搜索页码必须为1–${searchPageLimit.value}的整数。`; return }
  clearSearch()
  clearSelection()
  batchActive.value = false
  rows.value = []
  const request: AbortController = new AbortController()
  searchController = request
  searching.value = true
  try {
    const response = await api<CollectionUAVPage>(`/collection/sources/${encodeURIComponent(sourceId.value)}/uav/search`, 'POST', { site: site.value, query: value, page, uavOptions: options() }, request.signal)
    if (request.signal.aborted || searchController !== request) return
    result.value = response
  } catch (failure: unknown) {
    if (!request.signal.aborted && searchController === request && !isAbort(failure)) searchError.value = videoErrorMessage(failure)
  } finally {
    if (searchController === request) { searchController = null; searching.value = false }
  }
}
/** 选择单个结果后先读取服务端预览，不直接触发下载。 */
async function selectVideo(item: CollectionUAVItem): Promise<void> {
  if (busy.value || locked.value || unavailableReason.value) return
  clearSelection()
  batchActive.value = false
  rows.value = []
  selected.value = item
  await loadPreview()
}
/** 只检查固定站点的单视频链接格式，服务端独立执行路径和编号白名单校验。 */
function validVideoURL(): boolean {
  try {
    const value: string = videoURL.value.trim()
    const parsed: URL = new URL(value)
    return value.length <= 2048 && !/[\u0000-\u0020\u007f]/.test(value) && parsed.protocol === 'https:' && !parsed.username && !parsed.password && !parsed.hash && !parsed.port && definition.value.hosts.includes(parsed.hostname)
  } catch {
    // 格式错误用于本地表单提示，真实来源校验仍由服务端负责。
    return false
  }
}
/** 预览只提交公开选择，旧请求被取消后也不能覆盖当前选择。 */
async function loadPreview(): Promise<void> {
  if (busy.value || locked.value || (mode.value === 'search' && !selected.value) || unavailableReason.value) return
  if (mode.value === 'url' && !validVideoURL()) { error.value = '请输入所选站点的 HTTPS 单视频链接，不包含账号、片段或额外端口。'; return }
  previewController?.abort()
  const request: AbortController = new AbortController()
  previewController = request
  previewing.value = true
  error.value = ''
  preview.value = null
  const body: { sourceId: string; uavSite: CollectionUAVSite; videoId?: string; uavUrl?: string; uavOptions?: CollectionUAVOptions } = { sourceId: sourceId.value, uavSite: site.value, uavOptions: options() }
  if (mode.value === 'url') body.uavUrl = videoURL.value.trim()
  else if (selected.value) body.videoId = selected.value.videoId
  try {
    const response = await api<{ preview: CollectionPreview }>('/collection/previews', 'POST', body, request.signal)
    if (!request.signal.aborted && previewController === request) preview.value = response.preview
  } catch (failure: unknown) {
    if (!request.signal.aborted && previewController === request && !isAbort(failure)) error.value = videoErrorMessage(failure)
  } finally {
    if (previewController === request) { previewController = null; previewing.value = false }
  }
}
/** 确认后沿用持久下载与视频扫描流程，未知结果重试保留原请求。 */
async function submit(): Promise<void> {
  if (busy.value || preferenceLoading.value || previewing.value || !preview.value || (!input.value && (expired.value || unavailableReason.value))) return
  if (!input.value && !createLibrary.value && !libraryId.value) { error.value = '请选择视频库或创建独立媒体库。'; return }
  if (!input.value) input.value = { requestId: createRequestId(), previewId: preview.value.id, contentType: 'video', createLibrary: createLibrary.value, libraryId: createLibrary.value ? 0 : libraryId.value }
  busy.value = true
  error.value = ''
  clearSearch()
  try {
    if (existingTaskId.value) { await openOriginalTask(); return }
    const response = await api<{ task: CollectionTask }>('/collection/tasks', 'POST', input.value, controller.signal)
    if (controller.signal.aborted) return
    console.info('视频插件收集任务已受理')
    emit('created', response.task)
    emit('open-task', response.task)
  } catch (failure: unknown) {
    if (controller.signal.aborted || isAbort(failure)) return
    if (failure instanceof ApiError && failure.existingTaskId) {
      existingTaskId.value = failure.existingTaskId
      try { await openOriginalTask() } catch (readFailure: unknown) { if (!controller.signal.aborted && !isAbort(readFailure)) error.value = videoErrorMessage(readFailure) }
    } else error.value = videoErrorMessage(failure)
  }
  finally { busy.value = false }
}
/** 只读取去重响应明确指定的原任务，不把新请求冒充为受理。 */
async function readOriginalTask(id: string): Promise<CollectionTask> {
  const response = await api<{ task: CollectionTask }>(`/collection/tasks/${encodeURIComponent(id)}`, 'GET', undefined, controller.signal)
  return response.task
}
/** 单条去重冲突通过原详情继续查看或恢复，不再发送新任务。 */
async function openOriginalTask(): Promise<void> {
  const task: CollectionTask = await readOriginalTask(existingTaskId.value)
  if (!controller.signal.aborted) { console.info('已定位原有视频收集任务'); emit('open-task', task) }
}
/** 读取一条视频预览，代数变化后成功和错误均不能写回旧批次。 */
async function readBatchPreview(row: BatchRow, generation: number = previewGeneration): Promise<void> {
  if (row.input || !currentPreviewGeneration(generation)) return
  const request: AbortController = new AbortController()
  previewController = request
  row.preview = null
  row.state = 'previewing'
  row.error = ''
  try {
    const response = await api<{ preview: CollectionPreview }>('/collection/previews', 'POST', { sourceId: sourceId.value, uavSite: site.value, videoId: row.videoId, uavOptions: options() }, request.signal)
    if (!request.signal.aborted && currentPreviewGeneration(generation)) { row.preview = response.preview; row.state = 'ready' }
  } catch (failure: unknown) {
    if (!request.signal.aborted && currentPreviewGeneration(generation) && !isAbort(failure)) { row.state = 'preview_failed'; row.error = videoErrorMessage(failure) }
  } finally { if (previewController === request) previewController = null }
}
/** 将有界搜索选择带入顺序预览，只有后续明确确认才创建下载任务。 */
async function previewSearchSelection(): Promise<void> {
  if (busy.value || locked.value || searching.value || unavailableReason.value || !searchSelection.value.length) return
  if (searchSelection.value.length > collectionBatchLimit.value) { searchError.value = `当前批次上限为${collectionBatchLimit.value}条，请先取消部分选择。`; return }
  clearSelection()
  batchActive.value = true
  rows.value = searchSelection.value.map((item: SearchSelection): BatchRow => ({ ...item, preview: null, state: 'waiting', error: '', input: null, task: null, existingTaskId: '' }))
  const generation: number = previewGeneration
  busy.value = true
  console.info('已将搜索选择带入视频批量预览', { count: rows.value.length })
  try {
    for (const row of rows.value) {
      if (!currentPreviewGeneration(generation)) break
      await readBatchPreview(row, generation)
    }
  } finally { busy.value = false }
}
/** 单条预览失败或过期时可独立重读，已经发送任务的条目不更换元数据。 */
async function retryBatchPreview(row: BatchRow): Promise<void> {
  if (busy.value || row.input || unavailableReason.value) return
  busy.value = true
  try { await readBatchPreview(row) } finally { busy.value = false }
}
/** 未知提交可在预览过期后核对原请求，明确受理或已有的任务不重发。 */
function canSubmitRow(row: BatchRow): boolean {
  return !!row.preview && ['ready', 'submit_failed'].includes(row.state) && (!!row.input || (!previewExpired(row.preview) && !unavailableReason.value))
}
/** 批次冲突只读原任务，失败仍保留原编号和不再提交的事实。 */
async function readBatchOriginal(row: BatchRow): Promise<void> {
  row.state = 'existing'
  row.error = ''
  try {
    const task: CollectionTask = await readOriginalTask(row.existingTaskId)
    if (!controller.signal.aborted) row.task = task
  } catch (failure: unknown) { if (!controller.signal.aborted && !isAbort(failure)) row.error = videoErrorMessage(failure) }
}
/** 原任务读取失败时只重读该任务，不重试任何创建请求。 */
async function retryBatchOriginal(row: BatchRow): Promise<void> {
  if (busy.value || !row.existingTaskId) return
  busy.value = true
  try { await readBatchOriginal(row) } finally { busy.value = false }
}
/** 逐条冻结完整请求后提交，单条失败不阻塞其他视频，已经受理的不再发送。 */
async function submitBatch(): Promise<void> {
  if (busy.value || preferenceLoading.value || !batchSubmittable.value.length) return
  if (targetMissing.value && batchSubmittable.value.some((row: BatchRow): boolean => !row.input)) { error.value = '请选择视频库或创建独立媒体库。'; return }
  busy.value = true
  error.value = ''
  clearSearch()
  try {
    for (const row of rows.value) {
      if (controller.signal.aborted) break
      const confirmedPreview: CollectionPreview | null = row.preview
      if (!confirmedPreview || !canSubmitRow(row)) continue
      // 发送前立即冻结完整意图，响应丢失后也不能换UUID、预览或目标。
      if (!row.input) row.input = { requestId: createRequestId(), previewId: confirmedPreview.id, contentType: 'video', createLibrary: createLibrary.value, libraryId: createLibrary.value ? 0 : libraryId.value }
      row.state = 'submitting'
      row.error = ''
      try {
        const response = await api<{ task: CollectionTask }>('/collection/tasks', 'POST', row.input, controller.signal)
        if (controller.signal.aborted) return
        row.task = response.task
        row.state = 'submitted'
        emit('created', response.task)
        console.info('批量视频收集条目已受理')
      } catch (failure: unknown) {
        if (controller.signal.aborted || isAbort(failure)) return
        if (failure instanceof ApiError && failure.existingTaskId) {
          row.existingTaskId = failure.existingTaskId
          await readBatchOriginal(row)
        } else { row.state = 'submit_failed'; row.error = videoErrorMessage(failure) }
      }
    }
  } finally { busy.value = false }
}
/** 每条只报告自己的实际状态，避免将部分受理误报为全部下载完成。 */
function batchStateLabel(row: BatchRow): string {
  if (row.state === 'ready' && row.preview && previewExpired(row.preview)) return '预览已过期，请重新预览此条'
  const labels: Record<BatchRow['state'], string> = { waiting: '等待预览', previewing: '正在预览…', ready: '预览就绪，待确认', preview_failed: '预览失败', submitting: '正在提交…', submitted: '任务已受理', submit_failed: '提交未确认，可重试原请求', existing: '已有收集任务，请查看原任务；获取失败时可在原任务中重试' }
  return labels[row.state]
}
/** 参数变化使未提交元数据失效，已发出的任务保持原请求与受理事实。 */
function invalidate(): void {
  previewGeneration += 1
  clearSearch()
  searchSelection.value = []
  previewController?.abort()
  previewController = null
  previewing.value = false
  if (locked.value) {
    // 来源轮询不能改写未知POST；尚未发送的行则必须重新预览。
    for (const row of rows.value) {
      if (row.input) continue
      row.preview = null; row.state = 'preview_failed'; row.error = '视频来源或下载选项已变更，请重新预览此条后再确认下载。'
    }
    return
  }
  clearSelection()
  rows.value = []
  batchActive.value = false
}
watch(site, (): void => {
  if (locked.value) return
  mirror.value = ''
  route.value = 'auto'
  videoURL.value = ''
  if (!definition.value.searchable) mode.value = 'url'
}, { flush: 'sync' })
watch([site, mode, query, videoURL, accessMode, mirror, route, resolution], invalidate, { flush: 'sync' })
watch((): string => `${sourceId.value}:${source.value?.revision ?? 'missing'}`, invalidate, { flush: 'sync' })
onBeforeUnmount((): void => { clearSearch(); previewController?.abort(); controller.abort(); clearInterval(expiryTimer) })
</script>

<template>
  <DialogShell title="UAV 视频搜索与下载" @close="emit('close')">
    <div class="collection-form">
      <p class="muted">搜索后可多选视频批量下载，或粘贴单视频链接；预览后确认下载到视频库。</p>
      <div class="collection-field-grid">
        <label for="uav-source">视频插件来源<select id="uav-source" v-model="sourceId" :disabled="busy || locked"><option value="" disabled>选择已启用的视频来源</option><option v-for="source in sources" :key="source.id" :value="source.id">{{ source.name }}</option></select></label>
        <label for="uav-site">视频站点<select id="uav-site" v-model="site" :disabled="busy || locked"><optgroup label="支持搜索与单视频链接"><option v-for="entry in uavSites.filter((item: UAVSiteDefinition): boolean => item.searchable)" :key="entry.id" :value="entry.id">{{ entry.label }}</option></optgroup><optgroup label="仅链接 · 上游兼容适配器"><option v-for="entry in uavSites.filter((item: UAVSiteDefinition): boolean => !item.searchable)" :key="entry.id" :value="entry.id">{{ entry.label }}</option></optgroup></select></label>
      </div>
      <div v-if="definition.searchable" class="collection-tabs uav-entry-mode" role="group" aria-label="视频查找方式"><button type="button" :class="{ active: mode === 'search' }" :aria-pressed="mode === 'search'" :disabled="busy || locked" @click="mode = 'search'">关键词搜索</button><button type="button" :class="{ active: mode === 'url' }" :aria-pressed="mode === 'url'" :disabled="busy || locked" @click="mode = 'url'">单视频链接</button></div>
      <p v-else class="section-note">此站点仅提供上游兼容链接解析，没有关键词搜索；旧适配器不保证站点当前在线。每次只处理一个视频。</p>
      <details class="collection-advanced">
        <summary>访问方式、镜像、线路与画质</summary>
        <div class="collection-advanced-fields">
          <label>访问方式<select v-model="accessMode" :disabled="busy || locked"><option value="anonymous">匿名访问</option><option value="authenticated">使用已保存会话</option><option value="auto">自动：有匹配会话时使用</option></select><span class="field-hint">会话为对应域名的有效 Cookie 与 User-Agent，在视频来源中配置。会话失效会明确报错。</span></label>
          <p class="field-hint" role="status">{{ matchingAuthHosts.length ? `已配置会话：${matchingAuthHosts.join('、')}` : '当前站点或镜像未配置会话。' }}{{ site === 'huangguo' ? ' 黄果播放查询保持使用上游公开匿名接口。' : '' }}</p>
          <div class="collection-field-grid">
            <label>站点镜像<select v-model="mirror" :disabled="busy || locked"><option value="">自动切换可用镜像</option><option v-for="host in definition.hosts" :key="host" :value="host">{{ host }}</option></select><span class="field-hint">指定镜像后只使用该域名，不自动改用其他镜像。</span></label>
            <label>视频画质<select v-model="resolution" :disabled="busy || locked"><option value="highest">最高可用画质</option><option value="lowest">最低可用画质</option><option value="1080">优先 1080p</option><option value="720">优先 720p</option><option value="480">优先 480p</option><option value="360">优先 360p</option></select><span class="field-hint">优先选择不高于目标的可用画质；来源未提供目标时按上游规则选择。</span></label>
          </div>
          <label v-if="site === 'supjav'">播放线路<select v-model="route" :disabled="busy || locked"><option value="auto">自动：失败时尝试后续线路</option><option v-for="name in ['EVS', 'FST', 'VAS', 'LUC', 'VOE', 'TV', 'ST']" :key="name" :value="name">{{ name }}{{ name === 'ST' ? '（直连 MP4）' : '' }}</option></select><span class="field-hint">指定线路不可用时会报错，不会下载另一条线路；可更换后重新预览。</span></label>
        </div>
      </details>
      <p v-if="unavailableReason" class="error-box" role="alert">{{ unavailableReason }}</p>
      <form v-if="mode === 'search' && definition.searchable" class="uav-search" @submit.prevent="search()">
        <!-- HTML按UTF-16计长，提交仍按执行端配置的Unicode字符预算校验。 -->
        <label for="uav-query">视频关键词<input id="uav-query" v-model="query" autofocus :maxlength="keywordLimit * 2" :disabled="busy || locked" placeholder="输入视频关键词" autocomplete="off" /><span class="field-hint">最多 {{ keywordLimit }} 个 Unicode 字符。</span></label>
        <button class="secondary-button" type="submit" :disabled="busy || locked || !query.trim() || !!unavailableReason"><Icon name="search" />{{ searching ? '重新搜索' : '搜索视频' }}</button>
      </form>
      <form v-else class="uav-search" @submit.prevent="loadPreview()">
        <label for="uav-video-url">单视频链接<input id="uav-video-url" v-model="videoURL" type="url" maxlength="2048" :disabled="busy || locked" :placeholder="definition.example" autocomplete="off" spellcheck="false" /><span class="field-hint">只接受 {{ definition.hosts.join('、') }} 的单视频链接，服务端会校验路径。</span></label>
        <button class="secondary-button" type="submit" :disabled="busy || locked || !videoURL.trim() || !!unavailableReason">{{ previewing ? '重新预览' : '预览链接' }}</button>
      </form>
      <p v-if="searching" role="status" class="field-hint">正在搜索视频…</p>
      <p v-if="searchError" class="error-box" role="alert">{{ searchError }}</p>
      <section v-if="mode === 'search' && !batchActive && (result || searchSelection.length)" class="uav-selection" aria-label="搜索多选下载">
        <div class="collection-section-heading"><h3>批量选择</h3><span class="field-hint" role="status">已选 {{ searchSelection.length }} / {{ collectionBatchLimit }} 条</span></div>
        <p id="uav-selection-hint" class="field-hint">同一搜索翻页保留选择，最多 {{ collectionBatchLimit }} 条；修改关键词、来源、站点或下载选项会清空。</p>
        <div class="collection-actions">
          <button class="secondary-button" type="button" :disabled="busy || locked || searching || !!unavailableReason || !unselectedPageItems.length || pageSelectionOverLimit" aria-describedby="uav-selection-hint uav-page-selection-hint" @click="selectSearchPage">全选本页</button>
          <button class="text-button" type="button" :disabled="busy || locked || searching || !!unavailableReason || !searchSelection.length" @click="clearSearchSelection">清空已选</button>
          <button class="primary-button" type="button" :disabled="busy || locked || searching || !!unavailableReason || !searchSelection.length || searchSelection.length > collectionBatchLimit" @click="previewSearchSelection"><Icon name="download" />预览已选 {{ searchSelection.length }} 条</button>
        </div>
        <p id="uav-page-selection-hint" class="field-hint" :role="pageSelectionOverLimit ? 'status' : undefined">{{ pageSelectionOverLimit ? `本页未选视频超过剩余 ${Math.max(0, collectionBatchLimit - searchSelection.length)} 个名额，请逐条勾选或先取消已选。` : '勾选和预览不会开始下载，确认目标视频库后才提交任务。' }}</p>
        <details v-if="searchSelection.length" class="uav-selected-summary">
          <summary>查看已选视频（{{ searchSelection.length }} 条）</summary>
          <ul><li v-for="item in searchSelection" :key="item.videoId"><span><strong>{{ item.title }}</strong><span class="field-hint">编号 {{ item.videoId }}</span></span><button class="text-button" type="button" :disabled="busy || locked || searching || !!unavailableReason" :aria-label="`取消选择视频 ${item.videoId}`" @click="removeSearchVideo(item.videoId)">取消选择</button></li></ul>
        </details>
      </section>
      <template v-if="result && !batchActive">
        <div class="collection-section-heading"><h3>搜索结果</h3><span class="field-hint">第 {{ result.page }} 页 · 当前页 {{ result.items.length }} 项</span></div>
        <p v-if="!result.items.length" class="section-note" role="status">没有找到匹配的视频，请更换关键词或站点。</p>
        <div v-else class="uav-results">
          <article v-for="item in result.items" :key="item.videoId" class="collection-preview-row" :data-search-video-id="item.videoId">
            <label class="collection-check uav-result-choice"><input type="checkbox" :value="item.videoId" :checked="selectedSearchIds.has(item.videoId)" :disabled="busy || locked || searching || !!unavailableReason || (!selectedSearchIds.has(item.videoId) && searchSelection.length >= collectionBatchLimit)" :aria-label="`选择视频 ${item.title}（编号 ${item.videoId}）`" aria-describedby="uav-selection-hint" @change="toggleSearchVideo(item, $event)" /><span><strong>{{ item.title }}</strong><span class="field-hint">编号 {{ item.videoId }} · {{ item.duration || '时长未知' }}</span></span></label>
            <button class="text-button collection-self-start" type="button" :disabled="busy || locked" @click="selectVideo(item)">{{ previewing && selected?.videoId === item.videoId ? '正在预览…' : '选择并预览' }}<Icon name="arrow" :size="16" /></button>
          </article>
        </div>
        <div class="collection-pagination"><button class="secondary-button" type="button" :disabled="busy || locked || searching || result.page <= 1" @click="search(result.page - 1)">上一页</button><span>第 {{ result.page }} 页</span><button class="secondary-button" type="button" :disabled="busy || locked || searching || !result.hasNext || result.page >= searchPageLimit" @click="search(result.page + 1)">下一页</button></div>
      </template>
      <p v-if="previewing" class="field-hint" role="status">正在读取视频预览…</p>
      <button v-if="mode === 'search' && !batchActive && selected && !preview && !previewing" class="secondary-button collection-self-start" :disabled="busy || locked || !!unavailableReason" @click="loadPreview">重试视频预览</button>
      <template v-if="preview && !batchActive">
        <article class="collection-preview-row" aria-label="视频下载预览"><strong>{{ preview.title }}</strong><p class="field-hint">{{ selected ? `视频编号 ${selected.videoId} · ` : '' }}{{ expired && !input ? '预览已过期，请重新预览' : `有效至 ${collectionTime(preview.expiresAt)}` }}</p><p class="field-hint">{{ definition.label }} · {{ accessMode === 'anonymous' ? '匿名访问' : accessMode === 'authenticated' ? '已保存会话' : '自动会话' }} · {{ mirror || '自动镜像' }} · {{ site === 'supjav' ? `${route === 'auto' ? '自动线路' : route} · ` : '' }}{{ resolution === 'highest' ? '最高画质' : resolution === 'lowest' ? '最低画质' : `${resolution}p 优先` }}</p><p class="field-hint">文件大小与数量在获取后校验，完成发布后才会扫描入库。</p><p v-for="(warning, index) in preview.warnings" :key="index" class="collection-warning">{{ warning }}</p><button v-if="expired && !input" class="text-button collection-self-start" :disabled="busy || previewing || !!unavailableReason" @click="loadPreview">重新预览视频</button></article>
      </template>
      <section v-if="batchActive" class="uav-batch" aria-label="视频批量下载预览">
        <div class="collection-section-heading"><h3>批量下载预览</h3><button class="text-button" type="button" :disabled="busy || locked" @click="leaveBatch">返回搜索选择</button></div>
        <p class="field-hint" role="status">本批 {{ rows.length }} 条 · 已受理 {{ batchSubmitted }} 条 · 已有任务 {{ batchExisting }} 条 · 当前可提交 {{ batchSubmittable.length }} 条</p>
        <p class="field-hint">本批沿用当前站点、访问方式、镜像、线路和画质。点击每条“查看任务”可查看下载进度；实际文件校验完成并发布后才会扫描入库。</p>
        <div class="uav-batch-list">
          <article v-for="row in rows" :key="row.videoId" class="collection-preview-row" :data-video-id="row.videoId">
            <strong>{{ row.preview?.title || row.title }}</strong><p class="field-hint">编号 {{ row.videoId }} · {{ batchStateLabel(row) }}</p>
            <p v-if="row.preview" class="field-hint">预览有效至 {{ collectionTime(row.preview.expiresAt) }}</p>
            <p v-for="(warning, index) in row.preview?.warnings || []" :key="index" class="collection-warning">{{ warning }}</p>
            <p v-if="row.error" class="error-box" role="alert">{{ row.error }}<span v-if="row.input && row.state !== 'existing'"> 重试只核对本条目的原请求，不会重发已受理条目。</span></p>
            <button v-if="row.task" class="text-button collection-self-start" type="button" :disabled="busy" @click="emit('open-task', row.task)">查看任务<Icon name="arrow" :size="16" /></button>
            <button v-else-if="row.existingTaskId" class="text-button collection-self-start" type="button" :disabled="busy" @click="retryBatchOriginal(row)">重新读取原任务</button>
            <button v-else-if="!row.input" class="text-button collection-self-start" type="button" :disabled="busy || !!unavailableReason" @click="retryBatchPreview(row)">重新预览此条</button>
          </article>
        </div>
        <p class="field-hint">创建独立媒体库时每条各建一个库；选择已有视频库时，本批使用同一目标库。</p>
      </section>
      <CollectionTargetFields v-if="batchActive ? !!rows.length : !!preview" content-type="video" v-model:create-library="createLibrary" v-model:library-id="libraryId" :libraries="libraries" @preference-loading="preferenceLoading = $event" :preference-source-id="sourceId" preference-mode="acquire" :preference-preview-id="batchActive ? undefined : preview?.id" :disabled="busy || locked" fixed-type fixed-type-hint="视频插件固定导入视频库，入库后使用现有播放器。" />
      <p v-if="error" class="error-box" role="alert">{{ error }}<span v-if="existingTaskId"> 原任务暂未读取成功，请点击“查看原任务”重新读取。</span><span v-else-if="locked"> 重试会核对原请求；请保留此窗口，避免重复提交。</span></p>
      <p v-if="locked" class="field-hint">提交意图已锁定。关闭会停止本窗口后续提交，已受理任务仍会继续；关闭前请核对结果，也可在收集任务列表查看。</p>
      <div class="dialog-actions">
        <button class="secondary-button" type="button" @click="emit('close')">关闭</button>
        <button v-if="preview && !batchActive" class="primary-button" type="button" :disabled="busy || preferenceLoading || previewing || (!input && (expired || !!unavailableReason || targetMissing))" @click="submit"><Icon name="download" />{{ existingTaskId ? busy ? '正在读取原任务…' : '查看原任务' : busy && input ? '正在提交…' : input ? '重试原请求' : '确认下载并入库' }}</button>
        <button v-if="batchActive && batchSubmittable.length" class="primary-button" type="button" :disabled="busy || preferenceLoading || (targetMissing && batchSubmittable.some((row: BatchRow): boolean => !row.input))" @click="submitBatch"><Icon name="download" />{{ busy ? '正在逐条提交…' : locked ? `重试未受理条目 ${batchSubmittable.length} 条` : `确认下载 ${batchSubmittable.length} 条` }}</button>
      </div>
    </div>
  </DialogShell>
</template>

<style scoped>
/* 沿用收集表单间距与主题，让长标题在小屏内自然换行。 */
.uav-search { display: flex; align-items: flex-start; gap: 12px; min-width: 0; }
.uav-search > label { flex: 1; min-width: 0; }
.uav-search > button { margin-top: 24px; flex-shrink: 0; }
.uav-results { display: flex; flex-direction: column; gap: 12px; max-height: 380px; overflow-y: auto; }
.uav-selection { display: flex; flex-direction: column; gap: 12px; min-width: 0; padding: 15px; border: 1px solid var(--border); border-radius: 9px; }
.uav-selection p { margin: 0; }
.uav-selection .collection-actions > button { min-height: 44px; }
.uav-result-choice { min-height: 44px; cursor: pointer; }
.uav-result-choice > span { min-width: 0; overflow-wrap: anywhere; }
.uav-result-choice .field-hint { display: block; }
.uav-result-choice:has(input:disabled) { cursor: default; }
.uav-result-choice:has(input:focus-visible) { outline: 2px solid var(--accent); outline-offset: 4px; border-radius: 4px; }
.uav-selected-summary { min-width: 0; }
.uav-selected-summary summary { display: flex; align-items: center; min-height: 44px; cursor: pointer; font-size: 13px; }
.uav-selected-summary ul { list-style: none; display: flex; flex-direction: column; gap: 8px; padding: 0; margin: 8px 0 0; max-height: 240px; overflow-y: auto; }
.uav-selected-summary li { display: flex; align-items: center; gap: 12px; min-width: 0; }
.uav-selected-summary li > span { flex: 1; min-width: 0; overflow-wrap: anywhere; }
.uav-selected-summary .field-hint { display: block; }
.uav-selected-summary button { flex-shrink: 0; min-height: 44px; }
.uav-batch, .uav-batch-list { display: flex; flex-direction: column; gap: 12px; min-width: 0; }
.uav-batch .collection-section-heading > button { min-height: 44px; }
.uav-entry-mode { width: fit-content; max-width: 100%; }
.uav-entry-mode button { white-space: normal; }
@media (max-width: 600px) { .uav-search { flex-direction: column; } .uav-search > label { width: 100%; } .uav-search > button { margin-top: 0; } .uav-entry-mode { width: 100%; } .uav-entry-mode button { flex: 1; } }
</style>
