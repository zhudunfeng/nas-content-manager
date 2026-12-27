<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { api, errorMessage, isAbort } from '../../utils/api'
import type { AttentionAction, AttentionItem } from '../../features/automation/automation'
import { formatDate } from '../../utils/format'
import Icon from '../../components/shared/Icon.vue'
import '../../styles/collection.css'
import '../../styles/automation.css'

const emit = defineEmits<{ open: [action: AttentionAction] }>()
const items = ref<AttentionItem[]>([])
const total = ref<number>(0)
const page = ref<number>(1)
const state = ref<'open' | 'resolved' | 'all'>('open')
const loading = ref<boolean>(true)
const stale = ref<boolean>(false)
const lastRefreshedAt = ref<string>('')
const error = ref<string>('')
const actionError = ref<string>('')
const busyID = ref<string>('')
let controller: AbortController | null = null
let actionController: AbortController | null = null
let timer: ReturnType<typeof setTimeout> | undefined
let disposed: boolean = false

/** 读取持久投影快照，失败保留旧记录并显示事实时间。 */
async function refresh(): Promise<void> {
  if (disposed || document.hidden || controller) return
  const request: AbortController = new AbortController()
  controller = request
  clearTimeout(timer)
  try {
    const query: URLSearchParams = new URLSearchParams({ state: state.value, page: String(page.value), pageSize: '50' })
    const result = await api<{ items: AttentionItem[]; total: number; lastRefreshedAt: string; stale: boolean }>(`/automation/attention?${query}`, 'GET', undefined, request.signal)
    if (request.signal.aborted || controller !== request || disposed) return
    const currentItems: Map<string, AttentionItem> = new Map(items.value.map((item: AttentionItem): [string, AttentionItem] => [item.id, item]))
    // 知悉响应可能先于旧列表返回，保留较高修订避免把已知悉重新显示为未处理。
    items.value = result.items.map((item: AttentionItem): AttentionItem => {
      const current: AttentionItem | undefined = currentItems.get(item.id)
      return current && current.revision > item.revision ? current : item
    })
    total.value = result.total
    stale.value = result.stale
    lastRefreshedAt.value = result.lastRefreshedAt
    error.value = ''
  } catch (failure: unknown) { if (!isAbort(failure) && !disposed) { error.value = errorMessage(failure); stale.value = true } }
  finally { if (controller === request) { controller = null; loading.value = false; if (!disposed && !document.hidden) timer = setTimeout((): void => { void refresh() }, 6000) } }
}
/** 筛选与手动刷新取消上次查询，只接受当前页。 */
function restart(): void { clearTimeout(timer); controller?.abort(); controller = null; loading.value = true; void refresh() }
/** 知悉不代表修复；底层事实恢复后由后台更新为已恢复。 */
async function acknowledge(item: AttentionItem): Promise<void> {
  if (busyID.value) return
  const request: AbortController = new AbortController()
  actionController = request
  busyID.value = item.id
  actionError.value = ''
  try {
    const result = await api<{ item: AttentionItem }>(`/automation/attention/${encodeURIComponent(item.id)}/acknowledge`, 'POST', { revision: item.revision }, request.signal)
    if (disposed || request.signal.aborted) return
    items.value = items.value.map((current: AttentionItem): AttentionItem => current.id === result.item.id && current.revision <= result.item.revision ? result.item : current)
    console.info('需要处理记录已标记知悉，等待底层事实恢复')
  } catch (failure: unknown) { if (!isAbort(failure) && !disposed) { actionError.value = errorMessage(failure); restart() } }
  finally { if (actionController === request) { actionController = null; busyID.value = '' } }
}
/** 后台页面不持续发起查询，返回时读取新事实。 */
function visibilityChanged(): void { if (document.hidden) { clearTimeout(timer); controller?.abort(); controller = null } else restart() }
watch(state, (): void => { page.value = 1; restart() })
watch(page, restart)
onMounted((): void => { void refresh(); document.addEventListener('visibilitychange', visibilityChanged) })
onBeforeUnmount((): void => { disposed = true; clearTimeout(timer); controller?.abort(); actionController?.abort(); document.removeEventListener('visibilitychange', visibilityChanged) })
</script>

<template>
  <section class="automation-page" aria-label="需要处理中心">
    <div class="automation-heading"><div><h2>集中处理阻塞与确认事项</h2><p class="field-hint">同一问题按关联任务去重保存，刷新和重启后仍可追溯。标记知悉不会触发重试或结束问题。</p></div><div class="automation-actions"><label class="automation-filter">显示范围<select v-model="state"><option value="open">仍需处理</option><option value="resolved">已恢复</option><option value="all">全部记录</option></select></label><button class="secondary-button" :disabled="loading" @click="restart"><Icon name="refresh" />刷新处理事项</button></div></div>
    <p v-if="error" class="error-box" role="alert">{{ error }}。当前记录保留上次快照。</p>
    <p v-if="actionError" class="error-box" role="alert">{{ actionError }}</p>
    <p v-if="stale" class="automation-feedback" role="status">部分事实尚未刷新，旧问题不会据此标记恢复。</p>
    <p class="field-hint">最近事实刷新：{{ formatDate(lastRefreshedAt) }} · {{ total }} 条记录</p>
    <p v-if="loading && !items.length" role="status">正在读取需要处理事项…</p>
    <div v-else-if="!items.length && !error" class="collection-empty"><Icon name="check" :size="36" /><h3>{{ state === 'open' ? '当前没有需要处理的事项' : '当前范围没有记录' }}</h3><p>后续阻塞会自动出现在这里；问题修复后，后台会按实际状态标记恢复。</p></div>
    <div v-else class="automation-records"><article v-for="item in items" :key="item.id" class="automation-card" :class="{ 'automation-resolved': item.state === 'resolved' }" :data-attention-id="item.id"><h3><Icon :name="item.state === 'resolved' ? 'check' : 'warning'" /><span>{{ item.message }}</span><span class="status-pill">{{ item.state === 'resolved' ? '已恢复' : item.acknowledged ? '已知悉 · 仍需处理' : '需要处理' }}</span></h3><div class="automation-meta"><span>首次出现 {{ formatDate(item.firstSeenAt) }}</span><span>最近确认 {{ formatDate(item.lastSeenAt) }}</span><span v-if="item.resolvedAt">恢复 {{ formatDate(item.resolvedAt) }}</span></div><div class="automation-actions"><button v-for="action in item.actions" :key="`${action.kind}-${action.entityId}-${action.label}`" class="secondary-button" @click="emit('open', action)">{{ action.label }}<Icon name="chevron" :size="16" /></button><button v-if="item.state === 'open' && !item.acknowledged" class="text-button" :disabled="!!busyID" @click="acknowledge(item)">{{ busyID === item.id ? '正在标记…' : '标记已知悉' }}</button></div></article></div>
    <div v-if="total > 50" class="collection-pagination"><button class="secondary-button" :disabled="page <= 1 || loading" @click="page--">上一页</button><span>第 {{ page }} / {{ Math.ceil(total / 50) }} 页</span><button class="secondary-button" :disabled="page * 50 >= total || loading" @click="page++">下一页</button></div>
  </section>
</template>
