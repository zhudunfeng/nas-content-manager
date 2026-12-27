<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { api, ApiError, errorMessage, isAbort } from '../../utils/api'
import { formatSize } from '../../utils/format'
import { sessionGeneration } from '../../stores/session'
import type { RecycleClearResult, RecycleEntry, RecyclePage } from '../../features/recycle/types'
import DialogShell from '../../components/shared/DialogShell.vue'
import Icon from '../../components/shared/Icon.vue'
import RecycleSettings from '../../components/recycle/RecycleSettings.vue'

const emit = defineEmits<{ restored: [] }>()
const result = ref<RecyclePage | null>(null)
const loading = ref<boolean>(true)
const listError = ref<string>('')
const actionError = ref<string>('')
const feedback = ref<string>('')
const confirmClear = ref<boolean>(false)
const busy = ref<'clear' | number | null>(null)
const heading = ref<HTMLHeadingElement | null>(null)
const pageCount = computed<number>((): number => result.value ? Math.max(1, Math.ceil(result.value.total / result.value.pageSize)) : 1)
const generation: number = sessionGeneration()
let listRequest: AbortController | null = null
let actionRequest: AbortController | null = null
let disposed: boolean = false

/** 确认返回的数据仍属于打开该页面的会话。 */
function canApply(signal: AbortSignal): boolean {
  return !disposed && !signal.aborted && generation === sessionGeneration()
}

/** 显示本地年月日和时间，明确到期信息。 */
function dateAndTime(value: string): string {
  const date: Date = new Date(value)
  return Number.isNaN(date.getTime()) ? '—' : date.toLocaleString('zh-CN', { year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hour12: false })
}

/** 把服务端操作状态转换为回收站文案。 */
function stateLabel(state: RecycleEntry['state']): string {
  const labels: Record<RecycleEntry['state'], string> = { moving: '待核对移入', ready: '已移入', restoring: '待核对恢复', purging: '待完成清理' }
  return labels[state] ?? '待核对'
}

/** 读取一页回收站记录，空末页回到当前有效范围。 */
async function loadPage(page: number = result.value?.page ?? 1): Promise<void> {
  if (disposed || generation !== sessionGeneration()) return
  listRequest?.abort()
  const request: AbortController = new AbortController()
  listRequest = request
  loading.value = true
  listError.value = ''
  try {
    const data = await api<RecyclePage>(`/recycle-bin?page=${page}`, 'GET', undefined, request.signal)
    if (!canApply(request.signal) || listRequest !== request) return
    const last: number = Math.max(1, Math.ceil(data.total / data.pageSize))
    // 恢复、清空和自动到期都可能缩短列表；不要把已越界的页显示成整个回收站为空。
    if (page > last) { await loadPage(last); return }
    result.value = data
  } catch (error: unknown) {
    if (!isAbort(error) && canApply(request.signal) && listRequest === request) listError.value = errorMessage(error)
  } finally {
    if (listRequest === request && canApply(request.signal)) {
      listRequest = null
      loading.value = false
    }
  }
}

/** 结果未知时只刷新现场，避免在未核对前重复写入。 */
async function refreshAfterFailure(error: unknown, request: AbortController): Promise<void> {
  if (isAbort(error) || !canApply(request.signal)) return
  actionError.value = error instanceof ApiError && error.status < 500
    ? errorMessage(error)
    : `操作结果尚未确认。请核对刷新后的列表再决定是否重试。 ${errorMessage(error)}`
  confirmClear.value = false
  await loadPage()
}

/** 行被移除或确认入口被禁用后，为键盘用户保留页面焦点。 */
async function settleAction(request: AbortController): Promise<void> {
  if (!canApply(request.signal) || actionRequest !== request) return
  actionRequest = null
  busy.value = null
  await nextTick()
  if (canApply(request.signal) && document.activeElement === document.body) heading.value?.focus({ preventScroll: true })
}

/** 恢复单项到原路径；冲突、到期或文件失联由服务器解释。 */
async function restore(entry: RecycleEntry): Promise<void> {
  if (busy.value !== null || loading.value || listError.value || entry.state !== 'ready') return
  const request: AbortController = new AbortController()
  actionRequest = request
  busy.value = entry.id
  feedback.value = ''
  actionError.value = ''
  try {
    await api<{ ok: true }>(`/recycle-bin/${entry.id}/restore`, 'POST', undefined, request.signal)
    if (!canApply(request.signal)) return
    feedback.value = `“${entry.title}”已恢复到原位置。`
    emit('restored')
    await loadPage()
  } catch (error: unknown) {
    await refreshAfterFailure(error, request)
  } finally {
    await settleAction(request)
  }
}

/** 在管理员明确确认后清空所有页，并展示实际清理与失败数量。 */
async function clearRecycleBin(): Promise<void> {
  if (busy.value !== null || !confirmClear.value || !result.value?.total) return
  const request: AbortController = new AbortController()
  actionRequest = request
  busy.value = 'clear'
  feedback.value = ''
  actionError.value = ''
  try {
    const outcome = await api<RecycleClearResult>('/recycle-bin/clear', 'POST', { confirm: true }, request.signal)
    if (!canApply(request.signal)) return
    confirmClear.value = false
    if (outcome.failed > 0) actionError.value = `已永久删除 ${outcome.removed} 项，${outcome.failed} 项未清除。请查看剩余记录并在问题解决后重试。`
    else feedback.value = outcome.removed > 0 ? `已永久删除 ${outcome.removed} 项。` : '回收站已清空。'
    await loadPage(1)
  } catch (error: unknown) {
    await refreshAfterFailure(error, request)
  } finally {
    await settleAction(request)
  }
}

/** 避免清空正在提交时通过 Escape 或遮罩离开确认步骤。 */
function closeClear(): void {
  if (busy.value === null) confirmClear.value = false
}

/** 页签重新可见时核对后台到期清理结果。 */
function refreshOnReturn(): void {
  if (!document.hidden && busy.value === null && !confirmClear.value) void loadPage()
}

/** 切换会话和卸载页面时停止两类请求，丢弃旧结果。 */
function abortRequests(): void {
  listRequest?.abort()
  actionRequest?.abort()
}

onMounted((): void => {
  void loadPage()
  document.addEventListener('visibilitychange', refreshOnReturn)
  window.addEventListener('session-changing', abortRequests)
})
onBeforeUnmount((): void => {
  disposed = true
  abortRequests()
  document.removeEventListener('visibilitychange', refreshOnReturn)
  window.removeEventListener('session-changing', abortRequests)
})
</script>

<template>
  <section class="automation-page" aria-label="回收站内容">
    <div class="automation-heading">
      <div>
        <h2 ref="heading" tabindex="-1">已删除的内容</h2>
        <p v-if="result" class="field-hint">共 {{ result.total }} 项 · 到期前可恢复到原目录；清空会永久删除文件。</p>
        <p v-else class="field-hint">到期前可恢复到原目录；清空会永久删除文件。</p>
      </div>
      <div class="automation-actions">
        <button type="button" class="secondary-button" :disabled="loading || busy !== null" @click="loadPage()"><Icon name="refresh" />刷新</button>
        <button type="button" class="danger-button" :disabled="loading || busy !== null || !!listError || !result?.total" @click="confirmClear = true"><Icon name="trash" />清空回收站</button>
      </div>
    </div>

    <RecycleSettings />
    <p v-if="listError" class="error-box" role="alert">无法刷新回收站：{{ listError }}。{{ result ? '当前显示上次读取的记录。' : '' }}</p>
    <p v-if="actionError" class="error-box" role="alert">{{ actionError }}</p>
    <p v-if="feedback" class="automation-feedback" role="status">{{ feedback }}</p>
    <p v-if="loading && !result" class="muted" role="status">正在读取回收站…</p>
    <div v-else-if="result && !result.total && !listError" class="empty-state">
      <Icon name="trash" :size="42" />
      <h2>回收站为空</h2>
      <p>从媒体库删除的文件会显示在这里。</p>
    </div>
    <ul v-if="result?.entries.length" class="automation-records recycle-records" :aria-busy="loading">
      <li v-for="entry in result.entries" :key="entry.id" class="automation-card">
        <div class="recycle-record">
          <div class="recycle-record-details">
            <h3>{{ entry.title }}<span class="status-pill" :class="{ warning: !!entry.error }">{{ stateLabel(entry.state) }}</span></h3>
            <p class="field-hint">{{ entry.libraryName }} · {{ entry.relativePath }} · {{ formatSize(entry.size) }}</p>
            <div class="automation-meta">
              <span>删除于 <time :datetime="entry.deletedAt">{{ dateAndTime(entry.deletedAt) }}</time></span>
              <span>到期于 <time :datetime="entry.expiresAt">{{ dateAndTime(entry.expiresAt) }}</time></span>
            </div>
          </div>
          <button v-if="entry.state === 'ready'" type="button" class="secondary-button" :aria-label="`恢复到原位置：${entry.title}`" :disabled="busy !== null || loading || !!listError" @click="restore(entry)"><Icon name="back" :size="16" />{{ busy === entry.id ? '正在恢复…' : '恢复到原位置' }}</button>
        </div>
        <p v-if="entry.error" class="error-box">{{ entry.error }}</p>
      </li>
    </ul>
    <nav v-if="result && pageCount > 1" class="pagination recycle-pagination" aria-label="回收站分页">
      <button type="button" class="secondary-button" :disabled="result.page <= 1 || loading || busy !== null" @click="loadPage(result.page - 1)">上一页</button>
      <span>第 {{ result.page }} / {{ pageCount }} 页</span>
      <button type="button" class="secondary-button" :disabled="result.page >= pageCount || loading || busy !== null" @click="loadPage(result.page + 1)">下一页</button>
    </nav>
  </section>
  <DialogShell v-if="confirmClear" title="清空回收站" @close="closeClear">
    <div class="confirm-body" :aria-busy="busy === 'clear'">
      <p>确定永久删除回收站中的全部文件吗？操作包括其他页面的文件。</p>
      <p class="muted">永久删除后将无法从回收站恢复。</p>
      <div class="dialog-actions recycle-clear-actions">
        <button type="button" class="secondary-button" :disabled="busy !== null" autofocus @click="closeClear">取消</button>
        <button type="button" class="danger-button" :disabled="busy !== null" @click="clearRecycleBin">{{ busy === 'clear' ? '正在清空…' : '确认永久删除' }}</button>
      </div>
    </div>
  </DialogShell>
</template>

<style scoped>
.recycle-records { margin: 0; padding: 0; list-style: none; }
.recycle-record { display: flex; justify-content: space-between; align-items: center; gap: 16px; }
.recycle-record-details { display: flex; flex-direction: column; min-width: 0; gap: 6px; }
.recycle-record .secondary-button { flex-shrink: 0; }
.recycle-pagination { margin-top: 8px; gap: 12px; }
.recycle-clear-actions { flex-wrap: wrap; }
@media (max-width: 767px) {
  .recycle-record { flex-direction: column; align-items: stretch; gap: 12px; }
  .recycle-record .secondary-button { align-self: flex-start; }
}
</style>
