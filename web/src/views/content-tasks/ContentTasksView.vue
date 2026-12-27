<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import Icon from '../../components/shared/Icon.vue'
import { contentTaskActionLabel, contentTaskStage } from '../../features/content-tasks/content-tasks'
import type { ContentTask, ContentTaskPage, ContentTaskPhase } from '../../features/content-tasks/content-tasks'
import type { ViewName } from '../../routers/types'
import { api, errorMessage, isAbort } from '../../utils/api'
import { formatDate, typeLabels } from '../../utils/format'

const props = defineProps<{
  /** 首页只展示当前分组前几项。 */
  compact?: boolean
}>()
const phase = defineModel<ContentTaskPhase>('phase', { required: true })
const emit = defineEmits<{
  navigate: [view: ViewName]
  open: [task: ContentTask, phase: ContentTaskPhase]
}>()

/** 只刷新当前可见分组的持久任务状态。 */
const refreshInterval: number = 12000
/** 首页保留最近三条任务，完整清单在内容任务页。 */
const homeLimit: number = 3
const phases: { /** 分组标识。 */ id: ContentTaskPhase; /** 分组名称。 */ label: string; /** 空状态提示。 */ empty: string }[] = [
  { id: 'active', label: '进行中', empty: '当前没有正在获取或入库的任务。' },
  { id: 'attention', label: '需要处理', empty: '当前没有待选择或需要恢复的内容任务。' },
  { id: 'ready', label: '已可打开', empty: '已入库且仍可访问的内容会出现在这里。' },
]
const page = ref<number>(1)
const snapshot = ref<ContentTaskPage | null>(null)
const loading = ref<boolean>(true)
const error = ref<string>('')
const visibleTasks = computed<ContentTask[]>((): ContentTask[] => {
  const tasks: ContentTask[] = snapshot.value?.tasks ?? []
  return props.compact ? tasks.slice(0, homeLimit) : tasks
})
const pageCount = computed<number>((): number =>
  snapshot.value ? Math.max(1, Math.ceil(snapshot.value.total / snapshot.value.pageSize)) : 1
)
const emptyMessage = computed<string>((): string => phases.find((entry): boolean => entry.id === phase.value)?.empty ?? '')
let controller: AbortController | null = null
let timer: ReturnType<typeof setTimeout> | undefined

/** 清掉当前读请求和轮询，避免切换分组后旧任务闪回。 */
function stopRefresh(): void {
  clearTimeout(timer)
  controller?.abort()
  controller = null
}

/** 由服务端按状态分页，故障时显示上次已确认的数据。 */
async function refresh(): Promise<void> {
  if (document.hidden || controller) return
  clearTimeout(timer)
  const request: AbortController = new AbortController()
  controller = request
  try {
    const query: URLSearchParams = new URLSearchParams({ phase: phase.value, page: String(page.value) })
    const result: ContentTaskPage = await api<ContentTaskPage>(`/content-tasks?${query}`, 'GET', undefined, request.signal)
    if (request.signal.aborted || controller !== request) return
    const lastPage: number = Math.max(1, Math.ceil(result.total / result.pageSize))
    // 任务可能在轮询期间进入下一阶段，清单缩短后回到最后一页。
    if (page.value > lastPage) {
      page.value = lastPage
      return
    }
    snapshot.value = result
    error.value = ''
  } catch (failure: unknown) {
    if (!request.signal.aborted && controller === request && !isAbort(failure)) error.value = errorMessage(failure)
  } finally {
    if (controller === request) {
      controller = null
      loading.value = false
      if (!document.hidden) timer = setTimeout((): void => { void refresh() }, refreshInterval)
    }
  }
}

/** 用户切页后重新读取对应范围。 */
function changePage(target: number): void {
  page.value = target
}

/** 页面隐藏后暂停，回来立即刷新所选范围。 */
function visibilityChanged(): void {
  if (document.hidden) stopRefresh()
  else void refresh()
}

watch(phase, (): void => { page.value = 1 }, { flush: 'sync' })
watch([phase, page], (): void => {
  stopRefresh()
  loading.value = true
  snapshot.value = null
  error.value = ''
  void refresh()
})
onMounted((): void => {
  document.addEventListener('visibilitychange', visibilityChanged)
  void refresh()
})
onBeforeUnmount((): void => {
  stopRefresh()
  document.removeEventListener('visibilitychange', visibilityChanged)
})
</script>

<template>
  <section class="content-tasks" :class="{ 'content-tasks-compact': compact }" aria-label="内容任务">
    <div class="task-section-heading">
      <h2>{{ compact ? '内容任务' : '获取与入库' }}</h2>
      <button v-if="compact" class="text-button" @click="emit('navigate', 'content-tasks')">
        全部任务<Icon name="chevron" :size="16" />
      </button>
      <div v-else class="task-links">
        <button class="text-button" @click="emit('navigate', 'collection')">资源收集</button>
        <button class="text-button" @click="emit('navigate', 'downloads')">下载中心</button>
      </div>
    </div>
    <div class="task-phase-bar">
      <div class="task-phases" role="group" aria-label="任务阶段">
        <button
          v-for="entry in phases"
          :key="entry.id"
          type="button"
          :aria-pressed="phase === entry.id"
          @click="phase = entry.id"
        >{{ entry.label }}</button>
      </div>
      <button
        v-if="!compact && phase === 'attention'"
        class="text-button"
        @click="emit('navigate', 'attention')"
      >查看其他异常<Icon name="chevron" :size="16" /></button>
    </div>
    <p v-if="error" class="error-box task-error" role="alert">
      任务暂未更新。{{ error }}{{ snapshot ? ' 正在显示上次结果。' : '' }}
      <button class="text-button" @click="refresh">重试</button>
    </p>
    <p v-if="loading" class="task-empty" role="status">正在读取内容任务…</p>
    <p v-else-if="!visibleTasks.length && !error" class="task-empty">{{ emptyMessage }}</p>
    <ul v-else-if="visibleTasks.length" class="task-rows">
      <li v-for="task in visibleTasks" :key="`${task.kind}:${task.id}`" class="task-row">
        <span class="task-icon"><Icon :name="task.contentType" :size="20" /></span>
        <div class="task-copy">
          <h3>{{ task.title || (task.kind === 'download' ? '等待下载名称' : '收集任务') }}</h3>
          <p v-if="!compact" class="task-origin">
            {{ task.kind === 'download' ? 'BT 下载' : '资源收集' }} · {{ typeLabels[task.contentType] }} · {{ formatDate(task.updatedAt) }}
          </p>
          <p class="task-stage" :class="{ 'task-stage-attention': phase === 'attention' }">{{ contentTaskStage(task) }}</p>
          <p v-if="task.message && (!compact || phase === 'attention')" class="task-message">{{ task.message }}</p>
        </div>
        <button
          type="button"
          class="task-action"
          :class="phase === 'ready' ? 'primary-button' : 'secondary-button'"
          :aria-label="`${contentTaskActionLabel(task, phase)}：${task.title || '内容任务'}`"
          @click="emit('open', task, phase)"
        >{{ contentTaskActionLabel(task, phase) }}<Icon name="chevron" :size="16" /></button>
      </li>
    </ul>
    <div v-if="!compact && pageCount > 1" class="task-page-controls" aria-label="内容任务分页">
      <button class="secondary-button" :disabled="page <= 1 || loading" @click="changePage(page - 1)">上一页</button>
      <span>第 {{ page }} / {{ pageCount }} 页</span>
      <button class="secondary-button" :disabled="page >= pageCount || loading" @click="changePage(page + 1)">下一页</button>
    </div>
  </section>
</template>

<style scoped>
.content-tasks { display: grid; gap: 16px; min-width: 0; }
.content-tasks-compact { margin-block: 26px; gap: 12px; }
.task-section-heading, .task-phase-bar, .task-links {
  display: flex; align-items: center; justify-content: space-between; gap: 8px 16px; flex-wrap: wrap;
}
.task-section-heading h2 { font-size: 17px; font-weight: 600; }
.task-links .text-button { min-height: 44px; }
.task-phases {
  display: flex; flex-wrap: wrap; gap: 4px; padding: 3px; border: 1px solid var(--line);
  border-radius: 9px; background: var(--surface-subtle);
}
.task-phases button {
  min-height: 42px; padding: 7px 15px; border: 0; border-radius: 6px; background: transparent; color: var(--muted);
  font-size: 13px; white-space: nowrap;
}
.task-phases button:hover { background: var(--surface-hover); }
.task-phases button[aria-pressed='true'] { background: var(--accent-soft); color: var(--accent); font-weight: 600; }
.task-empty, .task-rows { border: 1px solid var(--line); border-radius: 10px; background: var(--surface); }
.task-empty { color: var(--muted); font-size: 13px; padding: 17px; }
.task-error { align-items: center; flex-wrap: wrap; }
.task-rows { list-style: none; margin: 0; padding: 0; }
.task-row { display: grid; grid-template-columns: auto minmax(0, 1fr) auto; align-items: start; gap: 12px; padding: 15px; }
.task-row + .task-row { border-top: 1px solid var(--line); }
.task-icon {
  display: grid; place-items: center; width: 36px; height: 36px; border-radius: 8px;
  background: var(--accent-soft); color: var(--accent);
}
.task-copy { display: grid; gap: 4px; min-width: 0; overflow-wrap: anywhere; line-height: 1.55; }
.task-copy h3 { font-size: 14px; }
.task-origin, .task-message { color: var(--muted); font-size: 12px; }
.task-stage { color: var(--accent); font-size: 12px; font-weight: 600; }
.task-stage-attention { color: var(--warning); }
.task-action { align-self: center; min-height: 44px; padding-inline: 12px; font-size: 12px; white-space: nowrap; }
.task-page-controls { display: flex; justify-content: center; align-items: center; gap: 16px; color: var(--muted); }
@media (max-width: 700px) {
  .task-row { padding: 12px; gap: 10px; }
  .task-icon { width: 32px; height: 32px; }
  .task-action { padding-inline: 9px; }
  .task-action > svg { display: none; }
}
</style>
