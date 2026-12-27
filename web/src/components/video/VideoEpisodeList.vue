<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, useId, watch } from 'vue'
import { api, errorMessage, isAbort } from '../../utils/api'
import { formatDuration, progressPercent } from '../../utils/format'
import { sessionGeneration } from '../../stores/session'
import { episodeLabel, seasonLabel } from '../../features/video/video-series'
import type { VideoSeries, VideoSeriesDetail } from '../../features/video/types'
import type { Item } from '../../types/media'
import Icon from '../shared/Icon.vue'

/** 同一剧集的分页分集列表，可嵌入媒体库或播放器选集面板。 */
interface Props {
  /** 当前剧集编号。 */ seriesId: number
  /** 初始筛选季号，省略表示全部季。 */ initialSeason?: number
  /** 播放器正在播放的原内容编号。 */ currentItemId?: number
  /** 归属或进度变化后刷新。 */ refreshKey?: number
  /** 外部切集期间停用操作。 */ disabled?: boolean
  /** 是否显示原内容详情入口。 */ showDetails?: boolean
}
const props = withDefaults(defineProps<Props>(), { showDetails: true, refreshKey: 0, disabled: false })
const emit = defineEmits<{ play: [item: Item]; details: [item: Item]; loaded: [series: VideoSeries] }>()
/** 分集列表每页24项，控制图片与按钮数量。 */
const pageSize: number = 24
const page = ref<number>(1)
const season = ref<string>(props.initialSeason === undefined ? '' : String(props.initialSeason))
/** 输入停顿后读取下拉结果，回车可立即提交；不影响浏览区分页。 */
const searchDelayMs: number = 240
const keyword = ref<string>('')
const searchRoot = ref<HTMLElement | null>(null)
const searchInput = ref<HTMLInputElement | null>(null)
const searchPanel = ref<HTMLElement | null>(null)
const searchID: string = `episode-search-${useId()}`
const searchOpen = ref<boolean>(false)
const searchBusy = ref<boolean>(false)
const searchFailure = ref<string>('')
const searchPage = ref<number>(1)
const searchDetail = ref<VideoSeriesDetail | null>(null)
const searchPages = computed<number>((): number => Math.max(1, Math.ceil((searchDetail.value?.total || 0) / pageSize)))
let searchTimer: number | undefined
let searchRequest: AbortController | null = null
const detail = ref<VideoSeriesDetail | null>(null)
const busy = ref<boolean>(false)
const failure = ref<string>('')
/** 当前组件绑定的账号代次，迟到请求不得跨账号显示。 */
const generation: number = sessionGeneration()
let request: AbortController | null = null
let disposed: boolean = false
const pages = computed<number>((): number => Math.max(1, Math.ceil((detail.value?.total || 0) / pageSize)))

/** 统一构造有界分集请求，跨季关键词与目录选季分别发送。 */
function fetchEpisodes(pageNumber: number, filter: { q: string } | { seasonNumber?: string }, signal: AbortSignal): Promise<VideoSeriesDetail> {
  const query: URLSearchParams = new URLSearchParams({ page: String(pageNumber), pageSize: String(pageSize) })
  if ('q' in filter) query.set('q', filter.q)
  else if (filter.seasonNumber) query.set('seasonNumber', filter.seasonNumber)
  return api<VideoSeriesDetail>(`/video-series/${props.seriesId}?${query}`, 'GET', undefined, signal)
}

/** 忽略已取消、已卸载或属于其他账号的异步响应。 */
function canApply(current: AbortController): boolean {
  return !disposed && !current.signal.aborted && generation === sessionGeneration()
}

/** 加载当前季的真实分集及个人进度，重试不伪造播放条目。 */
async function load(): Promise<void> {
  request?.abort()
  if (disposed || generation !== sessionGeneration()) return
  const current: AbortController = new AbortController()
  request = current
  busy.value = true
  failure.value = ''
  try {
    const result: VideoSeriesDetail = await fetchEpisodes(page.value, { seasonNumber: season.value }, current.signal)
    if (!canApply(current) || request !== current) return
    if (result.total > 0 && (page.value - 1) * pageSize >= result.total) { page.value = Math.max(1, Math.ceil(result.total / pageSize)); return }
    detail.value = result
    emit('loaded', result.series)
  } catch (error: unknown) {
    if (canApply(current) && request === current && !isAbort(error)) { detail.value = null; failure.value = errorMessage(error) }
  } finally { if (canApply(current) && request === current) busy.value = false }
}

/** 取消待发及进行中的查询，防止已关闭面板被迟到结果重新填充。 */
function cancelSearch(): void {
  window.clearTimeout(searchTimer)
  searchTimer = undefined
  searchRequest?.abort()
  searchRequest = null
}

/** 关闭搜索下拉；保留目录页码与关键词草稿，需要时将焦点还给输入框。 */
function closeSearch(restoreFocus: boolean = false): void {
  cancelSearch()
  searchOpen.value = false
  searchBusy.value = false
  searchDetail.value = null
  searchFailure.value = ''
  if (restoreFocus) searchInput.value?.focus()
}

/** 读取全部季中的真实匹配项，仅更新当前还在打开的下拉面板。 */
async function loadSearch(): Promise<void> {
  cancelSearch()
  const q: string = keyword.value.trim()
  if (!searchOpen.value || !q || props.disabled || generation !== sessionGeneration()) return
  const current: AbortController = new AbortController()
  searchRequest = current
  searchBusy.value = true
  searchFailure.value = ''
  try {
    const result: VideoSeriesDetail = await fetchEpisodes(searchPage.value, { q }, current.signal)
    if (!canApply(current) || searchRequest !== current) return
    const lastPage: number = Math.max(1, Math.ceil(result.total / pageSize))
    if (searchPage.value > lastPage) {
      searchPage.value = lastPage
      void loadSearch()
      return
    }
    searchDetail.value = result
  } catch (error: unknown) {
    if (canApply(current) && searchRequest === current && !isAbort(error)) {
      searchDetail.value = null
      searchFailure.value = errorMessage(error)
    }
  } finally {
    if (canApply(current) && searchRequest === current) searchBusy.value = false
  }
}

/** 新关键词从第一页查找；防抖期间不显示或激活旧结果。 */
function startSearch(immediate: boolean = false): void {
  cancelSearch()
  if (props.disabled || !keyword.value.trim()) { closeSearch(); return }
  searchOpen.value = true
  searchBusy.value = true
  searchPage.value = 1
  searchDetail.value = null
  searchFailure.value = ''
  if (immediate) void loadSearch()
  else searchTimer = window.setTimeout(loadSearch, searchDelayMs)
}

/** 清除关键词并恢复原目录焦点，不改变正在播放的内容。 */
function clearSearch(): void { keyword.value = ''; closeSearch(true) }

/** 分页和重试将焦点移到结果区，避免原按钮禁用或移除后焦点掉到页面外。 */
function focusSearchPanel(): void { searchPanel.value?.focus({ preventScroll: true }) }

/** 重试当前分集关键词和页码，不恢复旧结果。 */
function retrySearch(): void { focusSearchPanel(); void loadSearch() }

/** 仅更改搜索结果页，不更改原目录页。 */
function turnSearchPage(delta: number): void {
  if (searchBusy.value || props.disabled) return
  focusSearchPanel()
  searchPage.value = Math.max(1, Math.min(searchPages.value, searchPage.value + delta))
  void loadSearch()
}

/** 主动激活可播放结果后，沿用详情页或播放器的原分集交接。 */
function selectEpisode(item: Item): void {
  if (props.disabled || searchBusy.value || item.missing || item.id === props.currentItemId || generation !== sessionGeneration()) return
  closeSearch(true)
  emit('play', item)
}

/** 向下键可将焦点送到首个可播放结果，聚焦绝不播放。 */
function focusFirstResult(event: KeyboardEvent): void {
  if (event.isComposing || searchBusy.value) return
  const first: HTMLButtonElement | null | undefined = searchPanel.value?.querySelector<HTMLButtonElement>('.episode-search-option:not(:disabled)')
  if (!searchOpen.value || !first) return
  event.preventDefault()
  first.focus()
}

/** Escape 优先关闭搜索下拉，避免同时关闭播放器对话框。 */
function dismissOnEscape(event: KeyboardEvent): void {
  if (!searchOpen.value || event.isComposing) return
  event.preventDefault()
  event.stopPropagation()
  closeSearch(true)
}

/** 点击或键盘移出搜索区时合上面板，不抢回外部焦点。 */
function dismissOutside(target: EventTarget | null): void {
  if (searchOpen.value && target instanceof Node && !searchRoot.value?.contains(target)) closeSearch()
}

/** 在焦点变化之前识别外部指针操作，覆盖非可聚焦的触屏区域。 */
function onOutsidePointer(event: PointerEvent): void { dismissOutside(event.target) }

/** 切换季后从第一页加载，不沿用其他季的旧分页。 */
function changeSeason(): void { if (page.value === 1) void load(); else page.value = 1 }

/** 在有界页码内翻页，保持当前季筛选。 */
function turnPage(delta: number): void { page.value = Math.max(1, Math.min(pages.value, page.value + delta)) }

watch((): number => props.seriesId, (): void => {
  closeSearch()
  keyword.value = ''
  detail.value = null
  season.value = props.initialSeason === undefined ? '' : String(props.initialSeason)
  changeSeason()
}, { immediate: true })
watch(keyword, (): void => { startSearch() })
watch(page, (): void => { void load() })
watch((): number => props.refreshKey, (): void => { void load(); if (searchOpen.value) void loadSearch() })
watch((): boolean => props.disabled, (disabled: boolean): void => { if (disabled) closeSearch() })
onMounted((): void => { document.addEventListener('pointerdown', onOutsidePointer, true) })
onBeforeUnmount((): void => {
  disposed = true
  request?.abort()
  cancelSearch()
  document.removeEventListener('pointerdown', onOutsidePointer, true)
})
</script>

<template>
  <section class="video-episode-list" aria-label="剧集分集列表">
    <div ref="searchRoot" class="series-episode-search" @keydown.esc="dismissOnEscape" @focusout="dismissOutside($event.relatedTarget)">
      <form class="episode-search-form" role="search" aria-label="跨季分集搜索" @submit.prevent="startSearch(true)">
        <label>搜索分集（全部季）<input ref="searchInput" v-model="keyword" type="search" aria-label="搜索分集" :aria-controls="searchID" placeholder="如 S02E03、分集标题或文件名" maxlength="300" :disabled="disabled" @keydown.down="focusFirstResult" /></label>
        <button class="secondary-button" type="submit" :disabled="disabled || !keyword.trim()" :aria-expanded="searchOpen" :aria-controls="searchID"><Icon name="search" :size="16" />搜索</button>
        <button class="text-button" type="button" :disabled="disabled || !keyword" @click="clearSearch">清除搜索</button>
      </form>
      <section v-show="searchOpen" :id="searchID" ref="searchPanel" class="episode-search-dropdown" aria-label="跨季分集搜索结果" tabindex="-1">
        <p class="episode-search-status muted" role="status">{{ searchBusy ? '正在搜索全部季…' : searchDetail ? (searchDetail.total ? `全部季找到 ${searchDetail.total} 个分集视频` : '全部季均未找到可播放的匹配分集。') : '' }}</p>
        <p v-if="searchFailure" class="error-box" role="alert">{{ searchFailure }}<button class="text-button" type="button" :disabled="disabled" @click="retrySearch">重试</button></p>
        <ul v-if="searchDetail?.items.length" class="episode-search-options" :aria-busy="searchBusy">
          <li v-for="item in searchDetail.items" :key="item.id">
            <button type="button" class="episode-search-option" :disabled="disabled || searchBusy || item.missing || item.id === currentItemId" :aria-label="`播放分集：${item.episode ? episodeLabel(item.episode) : item.title}`" :aria-describedby="`${searchID}-file-${item.id}`" @click="selectEpisode(item)">
              <span class="episode-search-copy"><span class="series-episode-number">{{ item.episode ? episodeLabel(item.episode) : '视频' }}<span v-if="item.id === currentItemId" class="status-pill">正在播放</span></span><span :id="`${searchID}-file-${item.id}`"><strong>{{ item.episode?.episodeTitle || item.title }}</strong><small v-if="item.episode?.episodeTitle && item.episode.episodeTitle !== item.title">{{ item.title }}</small><small>{{ item.relativePath }}</small></span></span>
              <Icon name="play" :size="16" />
            </button>
          </li>
        </ul>
        <nav v-if="searchPages > 1" class="pagination" aria-label="分集搜索分页"><button type="button" class="secondary-button" :disabled="searchPage <= 1 || searchBusy || disabled" @click="turnSearchPage(-1)">上一页</button><span>第 {{ searchPage }} / {{ searchPages }} 页</span><button type="button" class="secondary-button" :disabled="searchPage >= searchPages || searchBusy || disabled" @click="turnSearchPage(1)">下一页</button></nav>
      </section>
    </div>
    <div v-show="!searchOpen" :aria-busy="busy">
      <div class="series-episode-toolbar">
        <label>选择季<select v-model="season" aria-label="选择剧集季" :disabled="busy || disabled" @change="changeSeason"><option value="">全部季</option><option v-for="entry in detail?.seasons || []" :key="entry.seasonNumber" :value="String(entry.seasonNumber)">{{ seasonLabel(entry.seasonNumber) }} · {{ entry.episodeCount }} 个视频</option></select></label>
        <span v-if="detail" class="muted">{{ detail.total }} 个分集视频</span>
        <button class="secondary-button" type="button" :disabled="busy || disabled" aria-label="刷新分集列表" @click="load"><Icon name="refresh" :size="16" />刷新</button>
      </div>
      <p v-if="failure" class="error-box" role="alert">{{ failure }}<button class="text-button" type="button" @click="load">重试</button></p>
      <p v-if="busy && !detail" class="series-loading" role="status"><span class="loader" />正在读取分集…</p>
      <p v-else-if="detail && !detail.items.length" class="series-empty">这一季还没有可播放的分集，可能正在下载或整理中。</p>
      <ol v-if="detail?.items.length" class="series-episodes">
        <li v-for="item in detail.items" :key="item.id" :class="{ 'is-playing': item.id === currentItemId }">
          <div class="series-episode-copy"><span class="series-episode-number">{{ item.episode ? episodeLabel(item.episode) : '视频' }}<span v-if="item.id === currentItemId" class="status-pill">正在播放</span></span><strong>{{ item.episode?.episodeTitle || item.title }}</strong><small class="series-episode-path" :title="item.relativePath">{{ item.relativePath }}</small><span class="muted">{{ formatDuration(item.duration) }}<span v-if="item.progress"> · 已观看 {{ Math.round(progressPercent(item)) }}%</span></span></div>
          <div class="series-episode-actions"><button v-if="showDetails" type="button" class="secondary-button" :disabled="disabled || busy" :aria-label="`分集详情：${item.title}`" @click="emit('details', item)">详情</button><button type="button" class="primary-button" :disabled="disabled || busy || item.missing || item.id === currentItemId" :aria-label="`播放分集：${item.episode ? episodeLabel(item.episode) : item.title}`" @click="emit('play', item)"><Icon name="play" :size="16" />{{ item.id === currentItemId ? '播放中' : item.progress ? '继续' : '播放' }}</button></div>
        </li>
      </ol>
      <nav v-if="detail && detail.total > pageSize" class="pagination" aria-label="分集分页"><button type="button" class="secondary-button" :disabled="page <= 1 || busy || disabled" @click="turnPage(-1)"><Icon name="back" />上一页</button><span>第 {{ page }} / {{ pages }} 页</span><button type="button" class="secondary-button" :disabled="page >= pages || busy || disabled" @click="turnPage(1)">下一页<Icon name="chevron" /></button></nav>
    </div>
  </section>
</template>

<style scoped>
.video-episode-list { min-width: 0; }
.series-episode-search { margin-bottom: 12px; }
.episode-search-form { display: flex; align-items: end; flex-wrap: wrap; gap: 8px; }
.episode-search-form label { display: flex; flex: 1 1 180px; min-width: 0; flex-direction: column; gap: 7px; font-size: 13px; }
.episode-search-form input { width: 100%; }
.episode-search-form input, .episode-search-form button, .episode-search-dropdown button { min-height: 44px; }
.episode-search-dropdown { margin-top: 6px; border: 1px solid var(--border); border-radius: 10px; background: var(--surface); }
.episode-search-status { padding: 8px 12px; font-size: 13px; }
.episode-search-status:empty { display: none; }
.episode-search-options { list-style: none; margin: 0; padding: 4px; max-height: min(320px, 44dvh); overflow: auto; }
.episode-search-option { display: flex; align-items: center; justify-content: space-between; gap: 10px; width: 100%; padding: 8px; text-align: start; border: 0; border-radius: 6px; background: var(--surface); }
.episode-search-option:not(:disabled):is(:hover, :focus-visible) { background: var(--surface-subtle); }
.episode-search-option:focus-visible { outline-offset: -2px; }
.episode-search-option > svg { flex: 0 0 auto; }
.episode-search-copy { min-width: 0; overflow-wrap: anywhere; }
.episode-search-copy strong, .episode-search-copy small { display: block; margin-top: 3px; }
.episode-search-copy small { color: var(--muted); }
.episode-search-dropdown .pagination { margin: 0; padding: 4px 8px; }
.series-episode-toolbar { display: flex; align-items: end; flex-wrap: wrap; gap: 14px; margin: 0 0 18px; }
.series-episode-toolbar label { display: flex; flex-direction: column; gap: 7px; font-size: 13px; }
.series-episode-toolbar select { max-width: min(260px, 100%); min-height: 44px; }
.series-episode-toolbar > .muted { margin-bottom: 12px; margin-right: auto; font-size: 13px; }
.series-loading, .series-empty { display: flex; align-items: center; gap: 10px; padding: 26px 0; color: var(--muted); line-height: 1.7; }
.series-episodes { list-style: none; padding: 0; margin: 0; display: flex; flex-direction: column; gap: 10px; }
.series-episodes li { display: flex; align-items: center; gap: 18px; padding: 16px; border: 1px solid var(--line); border-radius: 14px; background: var(--surface); min-width: 0; }
.series-episodes li.is-playing { border-color: var(--accent); }
.series-episode-copy { display: flex; flex: 1; flex-direction: column; gap: 6px; min-width: 0; }
.series-episode-copy strong { font-size: 15px; overflow-wrap: anywhere; }
.series-episode-copy .muted { font-size: 12px; }
.series-episode-number { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; color: var(--accent); font-size: 12px; }
.series-episode-path { color: var(--muted); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 12px; }
.series-episode-actions { display: flex; flex: 0 0 auto; gap: 8px; }
.series-episode-actions button, .series-episode-toolbar button { min-height: 44px; }
@media (max-width: 540px) { .series-episodes li { align-items: stretch; flex-direction: column; gap: 12px; padding: 14px; } .series-episode-actions { justify-content: end; } .series-episode-toolbar { gap: 10px; } .series-episode-toolbar label { flex: 1; min-width: 0; } .series-episode-toolbar > .muted { display: none; } }
</style>
