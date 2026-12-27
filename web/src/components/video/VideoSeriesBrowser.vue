<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { api, ApiError, errorMessage, isAbort } from '../../utils/api'
import { sessionGeneration } from '../../stores/session'
import { uncertainSeriesWrite, validVideoTitle } from '../../features/video/video-series'
import type { VideoSeries, VideoSeriesDetail, VideoSeriesPage } from '../../features/video/types'
import type { Item } from '../../types/media'
import Icon from '../shared/Icon.vue'
import VideoEpisodeList from './VideoEpisodeList.vue'

/** 视频页共享剧集浏览，不增加手机底栏目的地。 */
interface Props {
  /** 当前搜索关键词。 */ query: string
  /** 已授权视频媒体库筛选。 */ libraryId: string
  /** 当前账号能否管理共享剧名。 */ admin: boolean
  /** 媒体或个人进度变化代次。 */ refreshKey: number
  /** 从视频详情进入的剧集编号。 */ initialSeriesId?: number | null
}
const props = defineProps<Props>()
const emit = defineEmits<{ openItem: [item: Item]; playItem: [item: Item] }>()
/** 剧集卡片每页24个，封面按需加载。 */
const pageSize: number = 24
const page = ref<number>(1)
const series = ref<VideoSeries[]>([])
const total = ref<number>(0)
const activeId = ref<number | null>(props.initialSeriesId || null)
const active = ref<VideoSeries | null>(null)
const loading = ref<boolean>(false)
const failure = ref<string>('')
const coverFailures = ref<Set<number>>(new Set<number>())
const editing = ref<boolean>(false)
const titleDraft = ref<string>('')
/** 表单打开时冻结原修订，后台列表刷新不能提升写入版本。 */
const titleRevision = ref<number>(0)
const saving = ref<boolean>(false)
const editError = ref<string>('')
const requiresRead = ref<boolean>(false)
const feedback = ref<string>('')
const detailRefresh = ref<number>(0)
const titleInput = ref<HTMLInputElement | null>(null)
const generation: number = sessionGeneration()
let listRequest: AbortController | null = null
let writeRequest: AbortController | null = null
let disposed: boolean = false
const pages = computed<number>((): number => Math.max(1, Math.ceil(total.value / pageSize)))

/** 当前组件只接受原账号、原请求且仍在挂载的响应。 */
function canApply(request: AbortController): boolean { return !disposed && !request.signal.aborted && generation === sessionGeneration() }

/** 按媒体库和关键词加载分页摘要，空数组与失败分别呈现。 */
async function load(): Promise<void> {
  listRequest?.abort()
  if (disposed || generation !== sessionGeneration()) return
  const request: AbortController = new AbortController()
  listRequest = request
  loading.value = true
  failure.value = ''
  const query: URLSearchParams = new URLSearchParams({ page: String(page.value), pageSize: String(pageSize) })
  if (props.query) query.set('q', props.query)
  if (props.libraryId) query.set('libraryId', props.libraryId)
  try {
    const result: VideoSeriesPage = await api<VideoSeriesPage>(`/video-series?${query}`, 'GET', undefined, request.signal)
    if (!canApply(request) || listRequest !== request) return
    if (result.total > 0 && (page.value - 1) * pageSize >= result.total) { page.value = Math.max(1, Math.ceil(result.total / pageSize)); return }
    series.value = result.series
    total.value = result.total
    coverFailures.value = new Set<number>()
  } catch (error: unknown) { if (!isAbort(error) && canApply(request) && listRequest === request) { series.value = []; failure.value = errorMessage(error) } }
  finally { if (canApply(request) && listRequest === request) loading.value = false }
}

/** 进入剧集，选集组件再读取当前可见季和分集。 */
function openSeries(entry: VideoSeries): void { active.value = entry; activeId.value = entry.id; editing.value = false; feedback.value = ''; editError.value = '' }

/** 返回当前筛选的剧集列表并核对最新名称与分集数。 */
function backToSeries(): void { activeId.value = null; active.value = null; editing.value = false; void load() }

/** 子列表加载后更新摘要与修订，改名表单保留原打开时修订。 */
function loaded(entry: VideoSeries): void { if (entry.id === activeId.value && !saving.value) active.value = entry }

/** 在详情内展开改名表单并将焦点交给带标签的输入框。 */
async function editTitle(): Promise<void> {
  if (!active.value || saving.value) return
  titleDraft.value = active.value.title
  titleRevision.value = active.value.revision
  editing.value = true
  editError.value = ''
  feedback.value = ''
  requiresRead.value = false
  await nextTick()
  titleInput.value?.focus()
}

/** 未知写入结果只读取一次真实状态，确认后才允许新的用户操作。 */
async function reconcile(): Promise<void> {
  if (activeId.value === null || saving.value) return
  const request: AbortController = new AbortController()
  writeRequest = request
  saving.value = true
  try {
    const result: VideoSeriesDetail = await api<VideoSeriesDetail>(`/video-series/${activeId.value}?pageSize=1`, 'GET', undefined, request.signal)
    if (!canApply(request) || writeRequest !== request) return
    active.value = result.series
    titleDraft.value = result.series.title
    titleRevision.value = result.series.revision
    requiresRead.value = false
    editError.value = ''
    feedback.value = '已核对当前剧集名称。'
    detailRefresh.value++
  } catch (error: unknown) { if (!isAbort(error) && canApply(request)) editError.value = errorMessage(error) }
  finally { if (writeRequest === request && canApply(request)) saving.value = false }
}

/** 使用表单打开时的原修订更新共享剧名，冲突不自动覆盖。 */
async function rename(): Promise<void> {
  if (!active.value || saving.value || requiresRead.value || !props.admin) return
  if (!validVideoTitle(titleDraft.value, 160)) { editError.value = '剧集名称需要 1–160 个字符，不能包含控制字符。'; return }
  const target: VideoSeries = active.value
  const request: AbortController = new AbortController()
  writeRequest = request
  saving.value = true
  editError.value = ''
  try {
    const result = await api<{ series: VideoSeries }>(`/video-series/${target.id}`, 'PATCH', { title: titleDraft.value.trim(), revision: titleRevision.value }, request.signal)
    if (!canApply(request) || writeRequest !== request || activeId.value !== target.id) return
    active.value = result.series
    editing.value = false
    feedback.value = '剧集名称已保存。'
    detailRefresh.value++
    console.info('共享剧集名称已保存', { seriesId: target.id })
  } catch (error: unknown) {
    if (!isAbort(error) && canApply(request)) { requiresRead.value = uncertainSeriesWrite(error) || (error instanceof ApiError && error.status === 409); editError.value = `${errorMessage(error)}${requiresRead.value ? '，请先核对当前名称。' : ''}` }
  } finally { if (writeRequest === request && canApply(request)) saving.value = false }
}

/** 查询改变时离开旧剧集，避免显示不属于新库筛选的详情。 */
function resetFilter(): void { activeId.value = null; active.value = null; page.value = 1; editing.value = false; void load() }

watch([(): string => props.query, (): string => props.libraryId], resetFilter)
watch(page, (): void => { void load() })
watch((): number => props.refreshKey, (): void => { detailRefresh.value++; if (activeId.value === null) void load() })
watch((): number | null | undefined => props.initialSeriesId, (id: number | null | undefined): void => { if (id) { activeId.value = id; active.value = null; editing.value = false } }, { immediate: true })
void load()
onBeforeUnmount((): void => { disposed = true; listRequest?.abort(); writeRequest?.abort() })
</script>

<template>
  <section class="video-series-browser" aria-label="视频剧集">
    <template v-if="activeId !== null">
      <div class="series-detail-heading"><button type="button" class="secondary-button" :disabled="saving" @click="backToSeries"><Icon name="back" />返回剧集</button><div><span class="eyebrow">VIDEO SERIES</span><h2>{{ active?.title || '剧集详情' }}</h2><p v-if="active" class="muted">{{ active.seasonCount }} 季 · {{ active.episodeCount }} 个分集视频</p></div><button v-if="admin && active && !editing" class="secondary-button" type="button" @click="editTitle">修改剧名</button></div>
      <form v-if="editing" class="series-rename-form" @submit.prevent="rename"><label>剧集名称<input ref="titleInput" v-model="titleDraft" required maxlength="160" :disabled="saving || requiresRead" /></label><p class="field-hint">修改此媒体库内的共享剧名，不改变视频文件名称与个人播放进度。</p><p v-if="editError" class="error-box" role="alert">{{ editError }}</p><div class="series-form-actions"><button type="button" class="secondary-button" :disabled="saving || requiresRead" @click="editing = false">取消修改</button><button v-if="requiresRead" type="button" class="primary-button" :disabled="saving" @click="reconcile">核对当前名称</button><button v-else type="submit" class="primary-button" :disabled="saving">{{ saving ? '保存中…' : '保存剧名' }}</button></div></form>
      <p v-if="feedback" class="field-hint" role="status">{{ feedback }}</p>
      <VideoEpisodeList :key="activeId" :series-id="activeId" :refresh-key="detailRefresh" :disabled="saving" @loaded="loaded" @play="emit('playItem', $event)" @details="emit('openItem', $event)" />
    </template>
    <template v-else>
      <div class="series-list-heading"><div><h2>我的剧集</h2><p class="muted">按剧名、季与集整理，让故事接着播放。</p></div><button type="button" class="secondary-button" :disabled="loading" @click="load"><Icon name="refresh" />刷新剧集</button></div>
      <p v-if="failure" class="error-box" role="alert">{{ failure }}<button type="button" class="text-button" @click="load">重试</button></p>
      <p v-if="loading && !series.length" class="series-loading" role="status"><span class="loader" />正在整理剧集列表…</p>
      <div v-else-if="!series.length && !failure" class="series-empty-state"><Icon name="video" :size="42" /><h3>{{ query || libraryId ? '没有找到匹配的剧集' : '让故事按季归位' }}</h3><p>{{ query || libraryId ? '试试其他关键词或切换媒体库。' : '下载或扫描带有 S01E02 等明确集号的视频后，会在这里自动归组。' }}</p><p v-if="admin" class="field-hint">未识别的视频，可在“全部视频”的内容详情中设置剧名和季集号。</p></div>
      <div v-else-if="series.length" class="series-grid" :aria-busy="loading"><article v-for="entry in series" :key="entry.id" class="series-card"><button type="button" class="series-cover" :aria-label="`打开剧集：${entry.title}`" @click="openSeries(entry)"><img v-if="entry.coverUrl && !coverFailures.has(entry.id)" :src="entry.coverUrl" alt="" loading="lazy" decoding="async" @error="coverFailures.add(entry.id)" /><span v-else class="series-cover-fallback"><Icon name="video" :size="36" /></span><span class="series-cover-count">{{ entry.episodeCount }} 个视频</span><span class="series-cover-play"><Icon name="list" :size="24" /></span></button><button class="series-card-title" type="button" @click="openSeries(entry)">{{ entry.title }}</button><p>{{ entry.seasonCount }} 季 · {{ entry.episodeCount }} 个分集视频</p></article></div>
      <nav v-if="total > pageSize" class="pagination" aria-label="剧集分页"><button type="button" class="secondary-button" :disabled="page <= 1 || loading" @click="page--"><Icon name="back" />上一页</button><span>第 {{ page }} / {{ pages }} 页 · {{ total }} 部剧集</span><button type="button" class="secondary-button" :disabled="page >= pages || loading" @click="page++">下一页<Icon name="chevron" /></button></nav>
    </template>
  </section>
</template>

<style scoped>
.video-series-browser { min-width: 0; }
.series-list-heading, .series-detail-heading { display: flex; align-items: center; flex-wrap: wrap; gap: 18px; margin: 12px 0 24px; }
.series-list-heading > div, .series-detail-heading > div { flex: 1; min-width: 0; }
.series-list-heading h2, .series-detail-heading h2 { margin: 0 0 6px; font-size: 23px; overflow-wrap: anywhere; }
.series-list-heading p, .series-detail-heading p { margin: 0; font-size: 13px; }
.series-detail-heading .eyebrow { display: block; margin-bottom: 5px; }
.series-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); gap: 26px 20px; }
.series-card { min-width: 0; }
.series-cover { width: 100%; aspect-ratio: 16 / 10; border: 1px solid var(--line); border-radius: 14px; padding: 0; overflow: hidden; position: relative; background: var(--surface); display: block; }
.series-cover img { width: 100%; height: 100%; display: block; object-fit: cover; }
.series-cover-fallback { display: flex; justify-content: center; align-items: center; height: 100%; color: var(--accent); background: var(--surface-hover); }
.series-cover-count { position: absolute; bottom: 10px; left: 10px; background: rgba(0,0,0,.72); color: white; padding: 5px 9px; border-radius: 6px; font-size: 12px; }
.series-cover-play { position: absolute; right: 12px; bottom: 12px; width: 40px; height: 40px; display: grid; place-items: center; border-radius: 50%; background: rgba(0,0,0,.72); color: white; }
.series-card-title { display: block; text-align: left; padding: 10px 0 3px; width: 100%; border: 0; background: transparent; color: var(--text); font-size: 16px; font-weight: 600; min-height: 44px; overflow-wrap: anywhere; }
.series-card p { color: var(--muted); font-size: 12px; margin: 0; }
.series-loading { display: flex; align-items: center; gap: 12px; color: var(--muted); padding: 40px 0; }
.series-empty-state { text-align: center; margin: 30px auto; max-width: 520px; padding: 36px 15px; color: var(--muted); line-height: 1.8; }
.series-empty-state > svg { color: var(--accent); }
.series-empty-state h3 { color: var(--text); font-size: 22px; margin: 18px 0 8px; }
.series-rename-form { border: 1px solid var(--line); padding: 18px; border-radius: 14px; margin-bottom: 22px; background: var(--surface); }
.series-rename-form label { display: flex; flex-direction: column; gap: 8px; font-size: 13px; }
.series-form-actions { display: flex; gap: 10px; justify-content: end; flex-wrap: wrap; }
@media (max-width: 540px) { .series-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 20px 12px; } .series-card-title { font-size: 14px; } .series-cover-count { bottom: 7px; left: 7px; padding: 4px 6px; font-size: 11px; } .series-cover-play { display: none; } .series-list-heading, .series-detail-heading { gap: 12px; } .series-list-heading h2, .series-detail-heading h2 { font-size: 20px; } .series-detail-heading > div { flex-basis: calc(100% - 140px); } }
</style>
