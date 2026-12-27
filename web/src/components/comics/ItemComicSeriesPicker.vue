<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { api, errorMessage, isAbort } from '../../utils/api'
import { comicChapterLabel } from '../../features/comics/comic-series'
import { sessionGeneration } from '../../stores/session'
import type { ComicChapterContext, ComicChapterNavigation } from '../../features/comics/types'
import type { Item } from '../../types/media'
import Icon from '../shared/Icon.vue'

/** 原漫画详情中的公共漫集归属。 */
interface Props {
  /** 当前漫画原条目。 */ item: Item
  /** 管理员可以追加章节。 */ admin: boolean
  /** 原条目正在执行其他操作。 */ disabled?: boolean
}
/** 同库现有漫集候选。 */
interface Candidate {
  /** 漫集编号。 */ id: number
  /** 漫集名称。 */ title: string
  /** 当前可读章数。 */ chapterCount: number
}
const props = defineProps<Props>()
const emit = defineEmits<{ changed: []; openSeries: [id: number] }>()
const chapter = ref<ComicChapterContext | null>(null)
const editing = ref<boolean>(false)
const loaded = ref<boolean>(false)
const busy = ref<boolean>(false)
const query = ref<string>('')
const searched = ref<string>('')
const page = ref<number>(1)
const total = ref<number>(0)
const pageSize: number = 24
const candidates = ref<Candidate[]>([])
const selected = ref<number>(0)
const error = ref<string>('')
const feedback = ref<string>('')
const searchField = ref<HTMLInputElement | null>(null)
const trigger = ref<HTMLButtonElement | null>(null)
const generation: number = sessionGeneration()
const current = new AbortController()
const pageCount = computed<number>((): number => Math.max(1, Math.ceil(total.value / pageSize)))

/** 会话切换和卸载后取消或忽略请求。 */
function canApply(): boolean { return !current.signal.aborted && sessionGeneration() === generation }

/** 根据真实归属更新详情，也用于核对未知的写入结果。 */
async function loadChapter(): Promise<ComicChapterContext | null> {
  const result: ComicChapterNavigation = await api<ComicChapterNavigation>(`/items/${props.item.id}/chapter`, 'GET', undefined, current.signal)
  if (canApply()) { chapter.value = result.chapter; loaded.value = true }
  return result.chapter
}

/** 在唯一详情弹窗内按名称查询同库漫集。 */
async function loadCandidates(nextPage: number): Promise<void> {
  if (busy.value || props.disabled) return
  busy.value = true
  error.value = ''
  candidates.value = []
  selected.value = 0
  try {
    const params: URLSearchParams = new URLSearchParams({ q: searched.value, page: String(nextPage), pageSize: String(pageSize) })
    const result = await api<{ current: Pick<Candidate, 'id' | 'title'> | null; series: Candidate[]; total: number }>(`/items/${props.item.id}/comic-series-targets?${params}`, 'GET', undefined, current.signal)
    if (!canApply()) return
    if (result.current) {
      loaded.value = false
      if (await loadChapter() && canApply()) { editing.value = false; emit('changed'); return }
    }
    candidates.value = result.series
    page.value = nextPage
    total.value = result.total
  } catch (failure: unknown) {
    if (canApply() && !isAbort(failure)) error.value = errorMessage(failure)
  } finally { if (canApply()) busy.value = false }
}

/** 打开行内选择并把焦点交给搜索栏。 */
async function openPicker(): Promise<void> {
  if (!loaded.value || busy.value || props.disabled) return
  editing.value = true
  await nextTick()
  searchField.value?.focus()
  await loadCandidates(1)
}

/** 查询新名称从第一页开始。 */
function search(): void { searched.value = query.value.trim(); void loadCandidates(1) }

/** 关闭行内选择并把焦点还给原入口。 */
async function closePicker(): Promise<void> {
  editing.value = false
  error.value = ''
  query.value = ''; searched.value = ''
  await nextTick()
  trigger.value?.focus()
}

/** 从原条目确认当前状态后才重新开放写入。 */
async function refresh(): Promise<void> {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try { await loadChapter() }
  catch (failure: unknown) { if (canApply() && !isAbort(failure)) error.value = errorMessage(failure) }
  finally { if (canApply()) busy.value = false }
}

/** 将当前条目追加到现有作品，未知结果先读取归属。 */
async function add(): Promise<void> {
  const seriesId: number = selected.value
  if (!seriesId || busy.value || props.disabled || !loaded.value || chapter.value) return
  busy.value = true
  error.value = ''
  try {
    let writeError: string = ''
    try { await api(`/items/${props.item.id}/comic-series`, 'PUT', { seriesId }, current.signal) }
    catch (failure: unknown) { if (!canApply()) return; writeError = isAbort(failure) ? '' : errorMessage(failure) }
    if (!canApply()) return
    loaded.value = false
    const membership: ComicChapterContext | null = await loadChapter()
    if (!canApply()) return
    if (membership) {
      editing.value = false
      emit('changed')
      if (membership.seriesId === seriesId) feedback.value = '已加入漫集。'
    }
    if (!feedback.value) error.value = writeError || '漫集归属已变化，请刷新后重试。'
  } catch (failure: unknown) {
    if (canApply() && !isAbort(failure)) error.value = '操作结果待确认，请刷新漫集归属。'
  } finally { if (canApply()) busy.value = false }
}

onMounted((): void => { void refresh() })
onBeforeUnmount((): void => { current.abort() })
</script>

<template>
  <section v-if="admin || chapter" class="comic-series-picker" aria-label="漫集归属" :aria-busy="busy">
    <div class="comic-series-picker-heading">
      <h4><Icon name="list" :size="17" />漫集归属</h4>
      <button v-if="admin && loaded && !chapter && !editing" ref="trigger" type="button" class="secondary-button" :disabled="busy || disabled" @click="openPicker">加入已有漫集</button>
    </div>
    <template v-if="chapter">
      <button class="text-button series-link" type="button" @click="emit('openSeries', chapter.seriesId)">{{ chapter.seriesTitle }}<Icon name="chevron" :size="16" /></button>
      <p class="field-hint">第 {{ chapter.chapterOrder }} 章 · {{ comicChapterLabel(chapter) }}</p>
    </template>
    <template v-else-if="editing">
      <form class="series-picker-controls" @submit.prevent="search"><label>搜索漫集<input ref="searchField" v-model="query" type="search" maxlength="100" placeholder="输入漫集名称" /></label><button class="secondary-button" type="submit" :disabled="busy || disabled">搜索</button></form>
      <div v-if="candidates.length" class="series-picker-controls"><label>选择同库漫集<select v-model="selected" :disabled="busy || disabled"><option :value="0" disabled>请选择漫集</option><option v-for="entry in candidates" :key="entry.id" :value="entry.id">{{ entry.title }} · {{ entry.chapterCount }} 章</option></select></label><button class="primary-button" type="button" :disabled="busy || disabled || !selected || !loaded" @click="add">追加为新一章</button></div>
      <p v-else-if="!busy && !error" class="field-hint">{{ searched ? '没有匹配的漫集。' : '此媒体库暂时没有可加入的漫集。' }}</p>
      <nav v-if="pageCount > 1" class="pagination" aria-label="候选漫集分页"><button class="secondary-button" type="button" :disabled="busy || disabled || page <= 1" @click="loadCandidates(page - 1)">上一页</button><span>{{ page }} / {{ pageCount }}</span><button class="secondary-button" type="button" :disabled="busy || disabled || page >= pageCount" @click="loadCandidates(page + 1)">下一页</button></nav>
      <button class="text-button" type="button" :disabled="busy" @click="closePicker">取消</button>
    </template>
    <p v-if="error" class="error-box" role="alert">{{ error }}</p>
    <button v-if="!loaded && !busy" class="text-button" type="button" @click="refresh">刷新漫集归属</button>
    <p v-if="feedback" class="field-hint" role="status">{{ feedback }}</p>
  </section>
</template>

<style scoped>
.comic-series-picker { border-top: 1px solid var(--line); padding-top: 18px; margin-top: 20px; min-width: 0; }
.comic-series-picker-heading { display: flex; align-items: center; justify-content: space-between; gap: 10px; }
.comic-series-picker-heading h4 { display: flex; align-items: center; gap: 8px; margin: 0; font-size: 14px; }
.comic-series-picker button, .comic-series-picker input, .comic-series-picker select { min-height: 44px; }
.series-link { overflow-wrap: anywhere; text-align: start; }
.series-picker-controls { display: flex; gap: 10px; align-items: end; margin-block: 12px; }
.series-picker-controls label { display: flex; flex: 1; flex-direction: column; gap: 8px; min-width: 0; font-size: 12px; }
@media (max-width: 767px) { .series-picker-controls { flex-direction: column; align-items: stretch; } }
</style>
