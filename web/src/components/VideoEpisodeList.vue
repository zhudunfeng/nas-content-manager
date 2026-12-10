<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { api, errorMessage, isAbort } from '../api'
import { formatDuration, progressPercent } from '../format'
import { sessionGeneration } from '../session'
import { episodeLabel, seasonLabel } from '../video-series'
import type { Item, VideoSeries, VideoSeriesDetail } from '../types'
import Icon from './Icon.vue'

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
const detail = ref<VideoSeriesDetail | null>(null)
const busy = ref<boolean>(false)
const failure = ref<string>('')
/** 当前组件绑定的账号代次，迟到请求不得跨账号显示。 */
const generation: number = sessionGeneration()
let request: AbortController | null = null
let disposed: boolean = false
const pages = computed<number>((): number => Math.max(1, Math.ceil((detail.value?.total || 0) / pageSize)))

/** 加载当前季的真实分集及个人进度，重试不伪造播放条目。 */
async function load(): Promise<void> {
  request?.abort()
  if (disposed || generation !== sessionGeneration()) return
  const current: AbortController = new AbortController()
  request = current
  busy.value = true
  failure.value = ''
  const query: URLSearchParams = new URLSearchParams({ page: String(page.value), pageSize: String(pageSize) })
  if (season.value !== '') query.set('seasonNumber', season.value)
  try {
    const result: VideoSeriesDetail = await api<VideoSeriesDetail>(`/video-series/${props.seriesId}?${query}`, 'GET', undefined, current.signal)
    if (disposed || current.signal.aborted || request !== current || generation !== sessionGeneration()) return
    if (result.total > 0 && (page.value - 1) * pageSize >= result.total) { page.value = Math.max(1, Math.ceil(result.total / pageSize)); return }
    detail.value = result
    emit('loaded', result.series)
  } catch (error: unknown) {
    if (!disposed && request === current && generation === sessionGeneration() && !isAbort(error)) { detail.value = null; failure.value = errorMessage(error) }
  } finally { if (!disposed && request === current) busy.value = false }
}

/** 切换季后从第一页加载，不沿用其他季的旧分页。 */
function changeSeason(): void { page.value = 1; void load() }

/** 在有界页码内翻页，保持当前季筛选。 */
function turnPage(delta: number): void { page.value = Math.max(1, Math.min(pages.value, page.value + delta)) }

watch((): number => props.seriesId, (): void => { detail.value = null; season.value = props.initialSeason === undefined ? '' : String(props.initialSeason); page.value = 1; void load() }, { immediate: true })
watch(page, (): void => { void load() })
watch((): number => props.refreshKey, (): void => { void load() })
onBeforeUnmount((): void => { disposed = true; request?.abort() })
</script>

<template>
  <section class="video-episode-list" aria-label="剧集分集列表" :aria-busy="busy">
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
  </section>
</template>

<style scoped>
.video-episode-list { min-width: 0; }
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
