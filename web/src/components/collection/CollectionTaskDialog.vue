<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { ApiError, api, errorMessage, isAbort } from '../../utils/api'
import { collectionCanCancel, collectionCanDelete, collectionCanRetry, collectionCanRetryImport, collectionImportLabel, collectionStateLabel, collectionTime } from '../../features/collection/collection'
import { formatSize, typeLabels } from '../../utils/format'
import type { CollectionJMComicProgress } from '../../features/collection/jmcomic/types'
import type { CollectionEvent, CollectionTask } from '../../features/collection/types'
import type { CollectionUAVProgress, CollectionUAVProgressStage } from '../../features/collection/uav/types'
import type { Item } from '../../types/media'
import DialogShell from '../shared/DialogShell.vue'
import Icon from '../shared/Icon.vue'

/** 详情保留获取和入库的独立安全快照。 */
interface Props {
  /** 首次打开时的任务。 */ initialTask: CollectionTask
  /** 由已入库任务入口打开时定位可选媒体。 */ focusItems?: boolean
}
/** 服务端支持的固定任务操作。 */
type TaskAction = 'cancel' | 'retry' | 'retry_import'
const props = defineProps<Props>()
const emit = defineEmits<{ close: []; updated: [task: CollectionTask]; deleted: [id: string]; 'open-item': [item: Item]; 'open-download': [id: string]; 'open-comic-series': [id: number]; 're-preview': [task: CollectionTask] }>()
const task = ref<CollectionTask>(props.initialTask)
const events = ref<CollectionEvent[]>([])
const loading = ref<boolean>(true)
const queryingError = ref<string>('')
const eventsError = ref<string>('')
const actionError = ref<string>('')
const feedback = ref<string>('')
const busy = ref<boolean>(false)
const openingItem = ref<boolean>(false)
const importedHeading = ref<HTMLHeadingElement | null>(null)
/** 删除入口必须等待本次详情读取成功，不使用首次打开时的旧快照。 */
const detailLoaded = ref<boolean>(false)
/** 行内确认保留原任务修订号，未知删除结果沿用该版本重试。 */
const deleteRevision = ref<number | null>(null)
/** 当前是否展开二次删除确认。 */
const confirmingDelete = ref<boolean>(false)
/** 展开确认时将焦点放到保留任务按钮。 */
const keepTaskButton = ref<HTMLButtonElement | null>(null)
/** 收起确认时将焦点归还删除入口。 */
const deleteEntryButton = ref<HTMLButtonElement | null>(null)
const pendingRevisions: Map<TaskAction, number> = new Map<TaskAction, number>()
const actionControllers: Set<AbortController> = new Set<AbortController>()
let controller: AbortController | null = null
let pollTimer: ReturnType<typeof setTimeout> | undefined
let disposed: boolean = false
/** 已确认删除的详情不再启动轮询。 */
let removed: boolean = false
const active = computed<boolean>((): boolean => !['completed', 'failed', 'canceled', 'cancelled'].includes(task.value.state) || ['queued', 'importing', 'scanning', 'running'].includes(task.value.importState))
/** 当前读取成功且符合安全边界时才开放删除，执行端仍会再次核验。 */
const canDelete = computed<boolean>((): boolean => detailLoaded.value && !queryingError.value && collectionCanDelete(task.value))
/** 只展示合法图片计数，获取进度不代表发布或扫描入库已经完成。 */
const jmcomicProgress = computed<CollectionJMComicProgress | null>((): CollectionJMComicProgress | null => {
  const progress: CollectionJMComicProgress | undefined = task.value.jmcomicProgress
  if (task.value.kind !== 'jmcomic' || !progress) return null
  if (![progress.completedPages, progress.totalPages, progress.bytes, progress.reusedPages].every((value: number): boolean => Number.isSafeInteger(value) && value >= 0)) return null
  return progress.totalPages > 0 && progress.completedPages <= progress.totalPages && progress.reusedPages <= progress.completedPages ? progress : null
})
/** 视频进度只展示有限合法计数，未知总量保留零且不推算百分比。 */
const uavProgress = computed<CollectionUAVProgress | null>((): CollectionUAVProgress | null => {
  const progress: CollectionUAVProgress | undefined = task.value.uavProgress
  if (task.value.kind !== 'uav' || !progress || ['queued', 'dispatching', 'retrying'].includes(task.value.state)) return null
  if (!['resolving', 'downloading', 'remuxing', 'validating', 'ready'].includes(progress.stage)) return null
  if (![progress.attempt, progress.downloadedBytes, progress.totalBytes, progress.completedFragments, progress.totalFragments].every((value: number): boolean => Number.isSafeInteger(value) && value >= 0)) return null
  if (progress.attempt < 1 || progress.attempt > 7 || progress.totalFragments > 20000 || progress.completedFragments > progress.totalFragments) return null
  if (progress.totalBytes > 0 && progress.downloadedBytes > progress.totalBytes) return null
  if (typeof progress.updatedAt !== 'string' || !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,9})?Z$/.test(progress.updatedAt) || !Number.isFinite(Date.parse(progress.updatedAt))) return null
  return progress
})
/** 已知字节优先，其次使用分片数量；总量未知时没有确定进度值。 */
const uavProgressPercent = computed<number | null>((): number | null => {
  const progress: CollectionUAVProgress | null = uavProgress.value
  if (!progress) return null
  if (progress.totalBytes > 0) return Math.floor(progress.downloadedBytes / progress.totalBytes * 1000) / 10
  if (progress.totalFragments > 0) return Math.floor(progress.completedFragments / progress.totalFragments * 1000) / 10
  return null
})
/** 主任务事实优先于最后一次下载快照，失败、取消与入库不会继续显示为下载中。 */
const uavStageLabel = computed<string>((): string => {
  if (task.value.state !== 'acquiring') return collectionStateLabel(task.value.state)
  const labels: Record<CollectionUAVProgressStage, string> = { resolving: '正在解析视频', downloading: '正在下载视频', remuxing: '正在封装视频', validating: '正在完整性校验', ready: '校验完成，等待发布' }
  return uavProgress.value ? labels[uavProgress.value.stage] : '等待进度同步'
})
/** 只有成功读取的活动下载允许不确定进度条，终态和失联快照保持静止。 */
const uavIndeterminate = computed<boolean>((): boolean => task.value.state === 'acquiring' && uavProgress.value?.stage === 'downloading' && uavProgressPercent.value === null && !queryingError.value)
/** 未提供进度时明确区分排队与执行端暂未报告，不借用最终产物字节制造进度。 */
const uavUnavailableHint = computed<string>((): string => {
  if (loading.value) return '正在读取视频下载进度…'
  if (task.value.state === 'queued') return '任务排队中，开始下载后显示进度。'
  if (['dispatching', 'retrying'].includes(task.value.state)) return '正在核对获取任务，等待新的下载进度。'
  return '视频下载进度暂不可用，执行端可能离线或尚未报告；获取与入库状态以上方记录为准。'
})

/** 详情只在前台、无请求时安排下一次同步。 */
function schedule(): void {
  clearTimeout(pollTimer)
  if (!disposed && !removed && !document.hidden) pollTimer = setTimeout((): void => { void refresh() }, active.value ? 3000 : 10000)
}
/** 快照和事件失败分别显示，旧快照不能覆盖较新的操作结果。 */
async function refresh(): Promise<void> {
  if (disposed || removed || document.hidden || controller || busy.value) return
  clearTimeout(pollTimer)
  const request: AbortController = new AbortController()
  controller = request
  try {
    const [taskResult, eventResult] = await Promise.allSettled([
      api<{ task: CollectionTask }>(`/collection/tasks/${encodeURIComponent(task.value.id)}`, 'GET', undefined, request.signal),
      api<{ events: CollectionEvent[] }>(`/collection/tasks/${encodeURIComponent(task.value.id)}/events`, 'GET', undefined, request.signal),
    ])
    if (request.signal.aborted || controller !== request || disposed) return
    if (taskResult.status === 'fulfilled') {
      if (taskResult.value.task.revision >= task.value.revision) {
        task.value = taskResult.value.task
        detailLoaded.value = true
        emit('updated', task.value)
        if (confirmingDelete.value && (task.value.revision !== deleteRevision.value || !collectionCanDelete(task.value))) cancelDelete()
      }
      queryingError.value = ''
    } else if (!isAbort(taskResult.reason)) {
      // 删除响应丢失后只读核对原任务，不把记录已不存在误报成删除失败。
      if (deleteRevision.value !== null && taskResult.reason instanceof ApiError && taskResult.reason.status === 404) { confirmRemoved(); return }
      queryingError.value = errorMessage(taskResult.reason)
    }
    if (eventResult.status === 'fulfilled') { events.value = eventResult.value.events; eventsError.value = '' }
    else if (!isAbort(eventResult.reason)) eventsError.value = errorMessage(eventResult.reason)
  } finally { if (controller === request) { controller = null; loading.value = false; schedule() } }
}
/** 停止过时查询，以服务端最新状态重新读取。 */
function restart(): void { controller?.abort(); controller = null; clearTimeout(pollTimer); void refresh() }
/** 隐藏页暂停查询，恢复时立即读取持久任务。 */
function visibilityChanged(): void { if (document.hidden) { controller?.abort(); controller = null; clearTimeout(pollTimer) } else restart() }
/** 按原修订号重试未知结果，获取与入库重试使用不同操作。 */
async function performAction(action: TaskAction): Promise<void> {
  if (busy.value) return
  cancelDelete()
  const revision: number = pendingRevisions.get(action) ?? task.value.revision
  pendingRevisions.set(action, revision)
  busy.value = true
  actionError.value = ''
  feedback.value = ''
  controller?.abort()
  controller = null
  clearTimeout(pollTimer)
  const request: AbortController = new AbortController()
  actionControllers.add(request)
  try {
    const result = await api<{ task: CollectionTask }>(`/collection/tasks/${encodeURIComponent(task.value.id)}/actions`, 'POST', { action, revision }, request.signal)
    if (request.signal.aborted || disposed) return
    task.value = result.task
    pendingRevisions.delete(action)
    emit('updated', result.task)
    feedback.value = action === 'cancel' ? '取消请求已受理，来源文件保留。' : action === 'retry_import' ? '已请求重新扫描，复用现有产物。' : '原任务已请求恢复，将先核对执行端状态。'
    console.info('资源收集任务操作已确认')
  } catch (failure: unknown) {
    if (!isAbort(failure)) {
      actionError.value = errorMessage(failure)
      if (failure instanceof ApiError && failure.status >= 400 && failure.status < 500) pendingRevisions.delete(action)
    }
  } finally { actionControllers.delete(request); busy.value = false; if (!disposed) restart() }
}
/** 展开二次确认并锁定当前修订号，默认焦点保留在非删除操作。 */
async function beginDelete(): Promise<void> {
  if (busy.value || !canDelete.value) return
  actionError.value = ''
  feedback.value = ''
  deleteRevision.value = task.value.revision
  confirmingDelete.value = true
  await nextTick()
  if (!disposed && confirmingDelete.value) keepTaskButton.value?.focus()
}
/** 收起删除确认，避免继续使用已经过时的任务版本。 */
function cancelDelete(): void {
  if (!confirmingDelete.value) return
  confirmingDelete.value = false
  deleteRevision.value = null
  void nextTick((): void => { if (!disposed) deleteEntryButton.value?.focus() })
}
/** 删除确认后通知父列表移除记录，关闭详情并停止所有后续查询。 */
function confirmRemoved(): void {
  if (disposed || removed) return
  removed = true
  clearTimeout(pollTimer)
  console.info('失败收集任务已删除，可重新发起相同资源')
  emit('deleted', task.value.id)
}
/** 以原修订号删除失败任务；执行端未确认清理时保留详情和明确错误。 */
async function deleteTask(): Promise<void> {
  if (busy.value || !confirmingDelete.value || deleteRevision.value === null || !canDelete.value) return
  const revision: number = deleteRevision.value
  busy.value = true
  actionError.value = ''
  controller?.abort()
  controller = null
  clearTimeout(pollTimer)
  const request: AbortController = new AbortController()
  actionControllers.add(request)
  try {
    await api<{ ok: true }>(`/collection/tasks/${encodeURIComponent(task.value.id)}`, 'DELETE', { revision }, request.signal)
    if (!request.signal.aborted && !disposed) confirmRemoved()
  } catch (failure: unknown) {
    if (!isAbort(failure) && !disposed) {
      if (failure instanceof ApiError && failure.status === 404) { confirmRemoved(); return }
      actionError.value = errorMessage(failure)
      if (failure instanceof ApiError && failure.status >= 400 && failure.status < 500) cancelDelete()
    }
  } finally { actionControllers.delete(request); busy.value = false; if (!disposed && !removed) restart() }
}
/** 读取真实媒体对象交回应用现有详情生命周期。 */
async function openItem(id: number): Promise<void> {
  if (openingItem.value) return
  openingItem.value = true
  actionError.value = ''
  const request: AbortController = new AbortController()
  actionControllers.add(request)
  try {
    const result = await api<{ item: Item }>(`/items/${id}`, 'GET', undefined, request.signal)
    if (!request.signal.aborted && !disposed) emit('open-item', result.item)
  } catch (failure: unknown) { if (!isAbort(failure)) actionError.value = errorMessage(failure) }
  finally { actionControllers.delete(request); openingItem.value = false }
}
onMounted((): void => {
  document.addEventListener('visibilitychange', visibilityChanged)
  void refresh()
  if (props.focusItems) void nextTick((): void => { importedHeading.value?.focus() })
})
onBeforeUnmount((): void => { disposed = true; clearTimeout(pollTimer); controller?.abort(); for (const request of actionControllers) request.abort(); document.removeEventListener('visibilitychange', visibilityChanged) })
</script>

<template>
  <DialogShell title="收集任务详情" @close="emit('close')">
    <div class="collection-form">
      <div class="collection-callout"><h3>{{ task.title }}</h3><p class="field-hint">任务 ID：<code>{{ task.id }}</code></p><p class="field-hint">{{ typeLabels[task.contentType] || task.contentType }} · {{ formatSize(task.bytes) }} · 创建于 {{ collectionTime(task.createdAt) }}</p><p v-if="task.kind === 'jmcomic' && task.albumId" class="field-hint">漫画编号 {{ task.albumId }}</p></div>
      <div class="collection-stage-grid"><div><span class="field-hint">获取阶段</span><strong>{{ collectionStateLabel(task.state) }}</strong></div><div><span class="field-hint">媒体入库</span><strong>{{ collectionImportLabel(task.importState) }}</strong></div></div>
      <div v-if="jmcomicProgress" class="collection-callout" aria-label="漫画图片获取进度">
        <strong>图片获取：{{ jmcomicProgress.completedPages }} / {{ jmcomicProgress.totalPages }} 页</strong>
        <progress class="download-progress" :max="jmcomicProgress.totalPages" :value="jmcomicProgress.completedPages" aria-label="漫画图片获取进度" />
        <p class="field-hint">已校验 {{ formatSize(jmcomicProgress.bytes) }} · 复用 {{ jmcomicProgress.reusedPages }} 页</p>
        <p class="field-hint">字节数包含已校验的复用页面；图片获取完成后仍需校验、发布和扫描入库。{{ queryingError ? '当前显示上次成功读取的进度快照。' : '' }}</p>
      </div>
      <div v-if="task.kind === 'uav'" class="collection-callout" aria-label="视频下载进度">
        <strong>视频下载：{{ uavStageLabel }}</strong>
        <template v-if="uavProgress">
          <p v-if="uavProgress.totalBytes > 0" class="field-hint">已下载 {{ formatSize(uavProgress.downloadedBytes) }} / {{ formatSize(uavProgress.totalBytes) }} · {{ uavProgressPercent }}%</p>
          <p v-else-if="uavProgress.totalFragments > 0" class="field-hint">已下载 {{ uavProgress.completedFragments }} / {{ uavProgress.totalFragments }} 个分片 · {{ uavProgressPercent }}% · {{ formatSize(uavProgress.downloadedBytes) }}</p>
          <p v-else class="field-hint">已下载 {{ formatSize(uavProgress.downloadedBytes) }} · 总量未知</p>
          <progress v-if="uavProgressPercent !== null" class="download-progress" :max="100" :value="uavProgressPercent" :aria-label="uavProgress.totalBytes > 0 ? '视频字节下载进度' : '视频分片下载进度'" />
          <progress v-else-if="uavIndeterminate" class="download-progress" aria-label="视频下载进行中，总量未知" />
          <p class="field-hint">{{ uavProgress.attempt > 1 ? `第 ${uavProgress.attempt} 次线路尝试 · ` : '' }}进度更新：{{ collectionTime(uavProgress.updatedAt) }}{{ queryingError ? '（上次成功读取的快照）' : task.state !== 'acquiring' ? '（最后一次下载统计）' : '' }}</p>
          <p class="field-hint">下载进度仅表示当前线路的传输情况，完成后仍需封装、完整性校验、发布和扫描入库。</p>
        </template>
        <p v-else class="field-hint">{{ uavUnavailableHint }}</p>
      </div>
      <p>{{ task.message || '任务已保存，等待后续处理。' }}</p>
      <p class="field-hint">最近更新：{{ collectionTime(task.updatedAt) }}{{ queryingError ? '（当前显示上次成功读取的快照）' : '' }}</p>
      <p v-if="queryingError" class="error-box" role="alert">任务状态暂未同步：{{ queryingError }} <button class="text-button" @click="restart">重新读取</button></p>
      <p v-if="feedback" class="collection-feedback" role="status">{{ feedback }}</p>
      <p v-if="actionError" class="error-box" role="alert">{{ actionError }} 结果不确定时，重试保留原修订号。<button class="text-button" :disabled="busy" @click="restart">重新读取任务</button></p>
      <div class="collection-actions">
        <button v-if="detailLoaded && task.comicSeriesId" type="button" class="primary-button" @click="emit('open-comic-series', task.comicSeriesId)"><Icon name="list" />查看漫集</button>
        <button v-if="task.downloadId" class="primary-button" @click="emit('open-download', task.downloadId)"><Icon name="download" />前往下载详情与选文件</button>
        <button v-if="collectionCanCancel(task)" class="secondary-button" :disabled="busy" @click="performAction('cancel')">{{ busy ? '提交中…' : '取消获取' }}</button>
        <button v-if="collectionCanRetry(task)" class="secondary-button" :disabled="busy" @click="performAction('retry')">重试获取</button>
        <button v-if="task.kind === 'jmcomic' && task.albumId && ['failed', 'canceled', 'cancelled'].includes(task.state)" class="secondary-button" :disabled="busy" @click="emit('re-preview', task)">重新预览漫画</button>
        <button v-if="collectionCanRetryImport(task)" class="secondary-button" :disabled="busy" @click="performAction('retry_import')">仅重试入库</button>
        <button v-if="canDelete && !confirmingDelete" ref="deleteEntryButton" class="danger-button" :disabled="busy" @click="beginDelete">删除收集任务</button>
      </div>
      <section v-if="task.itemIds.length || focusItems" class="collection-form" aria-labelledby="collection-imported-heading">
        <h3 id="collection-imported-heading" ref="importedHeading" tabindex="-1">入库内容</h3>
        <div v-if="task.itemIds.length" class="collection-actions">
          <button v-for="(id, index) in task.itemIds" :key="id" class="secondary-button" :disabled="openingItem" @click="openItem(id)"><Icon name="play" :size="16" />打开媒体 {{ index + 1 }}</button>
        </div>
        <p v-else class="field-hint">当前没有可打开的入库内容。</p>
      </section>
      <div v-if="confirmingDelete" class="collection-callout" role="group" aria-labelledby="collection-delete-title" aria-describedby="collection-delete-description">
        <h3 id="collection-delete-title">删除这个失败任务？</h3>
        <p id="collection-delete-description" class="field-hint">将删除此任务的记录、处理记录和失败暂存，保留来源原文件。删除后可重新预览并收集相同资源，已下载分片将无法继续复用。</p>
        <div class="collection-actions"><button ref="keepTaskButton" class="secondary-button" :disabled="busy" @click="cancelDelete">保留任务</button><button class="danger-button" :disabled="busy || !canDelete" @click="deleteTask">{{ busy ? '正在删除…' : '确认删除任务' }}</button></div>
      </div>
      <p v-if="task.kind === 'uav' && task.uavSite === 'huangguo' && collectionCanRetry(task)" class="field-hint">黄果原任务重试会优先复用已完成的分片；分片无法复用或续传校验失败时，会重新完整下载。</p>
      <p v-if="task.downloadId" class="section-note">BT 的传输、文件选择和入库恢复由原下载中心处理，做种数据继续保留。</p>
      <p v-else class="field-hint">取消只停止本次受管获取，不删除原文件。入库失败可单独重试扫描，不重新获取。</p>
      <div class="collection-section-heading"><h3>处理记录</h3><span v-if="loading" class="field-hint">读取中…</span></div>
      <p v-if="eventsError" class="error-box" role="alert">处理记录暂不可用：{{ eventsError }}</p>
      <ol v-if="events.length" class="collection-events"><li v-for="event in events" :key="event.id"><div><strong>{{ collectionStateLabel(event.stage) }}</strong><time>{{ collectionTime(event.createdAt) }}</time></div><p>{{ event.message }}</p></li></ol>
      <p v-else-if="!loading && !eventsError" class="field-hint">尚无处理记录。</p>
      <div class="dialog-actions"><button class="secondary-button" @click="emit('close')">关闭详情</button></div>
    </div>
  </DialogShell>
</template>
