<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { api, errorMessage, isAbort } from '../../utils/api'
import { comicChapterLabel, comicReadLabel } from '../../features/comics/comic-series'
import { formatSize, progressPercent } from '../../utils/format'
import { sessionGeneration } from '../../stores/session'
import type { ItemPage } from '../../features/catalog/types'
import type { ComicChapter, ComicSeriesDetail, ComicSeriesSummary } from '../../features/comics/types'
import type { Item } from '../../types/media'
import Icon from '../shared/Icon.vue'

/** 作品页与阅读器复用的分页章节目录。 */
interface Props {
  /** 当前作品编号。 */ seriesId: number
  /** 当前正在阅读的内容。 */ currentItemId?: number
  /** 个人进度或发布事实变化时刷新。 */ refreshKey?: number
  /** 切章期间停用交互。 */ disabled?: boolean
  /** 阅读器内隐藏作品页封面、标题与开始按钮。 */ showHeading?: boolean
  /** 阅读器内隐藏会打开其他弹窗的原内容详情。 */ showDetails?: boolean
}
const props = withDefaults(defineProps<Props>(), { refreshKey: 0, disabled: false, showHeading: true, showDetails: true })
const emit = defineEmits<{ read: [item: Item, restart: boolean]; details: [item: Item]; loaded: [series: ComicSeriesSummary]; back: [] }>()
/** 章节和版本都使用有界分页，避免超长目录无限挂载。 */
const pageSize: number = 24
const page = ref<number>(1)
const query = ref<string>('')
const appliedQuery = ref<string>('')
const detail = ref<ComicSeriesDetail | null>(null)
const coverImage = ref<HTMLImageElement | null>(null)
const coverFailed = ref<boolean>(false)
const loading = ref<boolean>(false)
const opening = ref<boolean>(false)
const failure = ref<string>('')
const versionChapter = ref<ComicChapter | null>(null)
const versionPage = ref<number>(1)
const versions = ref<ItemPage | null>(null)
const versionLoading = ref<boolean>(false)
const versionFailure = ref<string>('')
const generation: number = sessionGeneration()
let disposed: boolean = false
let request: AbortController | null = null
let versionRequest: AbortController | null = null
let openRequest: AbortController | null = null
const pageCount = computed<number>((): number => Math.max(1, Math.ceil((detail.value?.total || 0) / pageSize)))
const versionPageCount = computed<number>((): number => Math.max(1, Math.ceil((versions.value?.total || 0) / pageSize)))

/** 账号变化、卸载和取消后均拒绝迟到结果。 */
function canApply(current: AbortController): boolean { return !disposed && !current.signal.aborted && generation === sessionGeneration() }

/** 读取当前页章节；服务端先授权和去重再分页。 */
async function load(): Promise<void> {
  request?.abort()
  if (disposed || generation !== sessionGeneration()) return
  const current: AbortController = new AbortController()
  request = current
  loading.value = true
  failure.value = ''
  const params: URLSearchParams = new URLSearchParams({ page: String(page.value), pageSize: String(pageSize) })
  if (appliedQuery.value) params.set('q', appliedQuery.value)
  try {
    const result: ComicSeriesDetail = await api<ComicSeriesDetail>(`/comic-series/${props.seriesId}?${params}`, 'GET', undefined, current.signal)
    if (!canApply(current) || request !== current) return
    if (result.total > 0 && (page.value - 1) * pageSize >= result.total) { page.value = Math.max(1, Math.ceil(result.total / pageSize)); return }
    detail.value = result
    emit('loaded', result.series)
  } catch (error: unknown) {
    if (canApply(current) && request === current && !isAbort(error)) { detail.value = null; failure.value = errorMessage(error) }
  } finally { if (canApply(current) && request === current) loading.value = false }
}

/** 章内查询保留作品归属，重新从第一页读取。 */
function searchChapters(): void {
  appliedQuery.value = query.value.trim()
  closeVersions()
  if (page.value !== 1) page.value = 1
  else void load()
}

/** 关闭旧章节的版本页及未完成读取。 */
function closeVersions(): void {
  versionRequest?.abort()
  versionChapter.value = null
  versions.value = null
  versionFailure.value = ''
  versionLoading.value = false
}

/** 读取单章的全部可见版本，分页结果保留原个人进度。 */
async function loadVersions(): Promise<void> {
  versionRequest?.abort()
  if (!versionChapter.value || disposed || generation !== sessionGeneration()) return
  const chapterId: string = versionChapter.value.chapterId
  const current: AbortController = new AbortController()
  versionRequest = current
  versionLoading.value = true
  versionFailure.value = ''
  try {
    const result: ItemPage = await api<ItemPage>(`/comic-series/${props.seriesId}/chapters/${encodeURIComponent(chapterId)}/versions?page=${versionPage.value}&pageSize=${pageSize}`, 'GET', undefined, current.signal)
    if (!canApply(current) || versionRequest !== current || versionChapter.value?.chapterId !== chapterId) return
    if (result.total > 0 && (versionPage.value - 1) * pageSize >= result.total) { versionPage.value = Math.max(1, Math.ceil(result.total / pageSize)); return }
    versions.value = result
  } catch (error: unknown) { if (canApply(current) && versionRequest === current && !isAbort(error)) { versions.value = null; versionFailure.value = errorMessage(error) } }
  finally { if (canApply(current) && versionRequest === current) versionLoading.value = false }
}

/** 切换版本面板时废弃上一章的请求和页码。 */
function toggleVersions(chapter: ComicChapter): void {
  if (versionChapter.value?.chapterId === chapter.chapterId) { closeVersions(); return }
  closeVersions()
  versionChapter.value = chapter
  if (versionPage.value !== 1) versionPage.value = 1
  else void loadVersions()
}

/** 用当前作品摘要选择继续或重读的真实内容，并重新核对授权。 */
async function resumeReading(): Promise<void> {
  if (!detail.value || opening.value || props.disabled) return
  const series: ComicSeriesSummary = detail.value.series
  const seriesId: number = props.seriesId
  const id: number = series.allRead || series.resumeUnavailable ? series.firstItemId : series.resumeItemId ?? series.firstItemId
  openRequest?.abort()
  const current: AbortController = new AbortController()
  openRequest = current
  opening.value = true
  failure.value = ''
  try {
    const result = await api<{ item: Item }>(`/items/${id}`, 'GET', undefined, current.signal)
    if (!canApply(current) || openRequest !== current || props.seriesId !== seriesId) return
    if (result.item.type !== 'comic' || result.item.missing) throw new Error('章节暂不可读，请刷新目录。')
    emit('read', result.item, series.allRead)
  } catch (error: unknown) { if (canApply(current) && !isAbort(error)) failure.value = errorMessage(error) }
  finally { if (canApply(current) && openRequest === current) opening.value = false }
}

/** 章节或版本入口始终交回原内容与进度，不迁移其他版本的页码。 */
function readItem(item: Item): void { if (!props.disabled && !opening.value && item.id !== props.currentItemId) emit('read', item, false) }

/** 仅为当前封面节点显示加载失败占位图。 */
function handleCoverError(event: Event): void {
  if (event.currentTarget === coverImage.value) coverFailed.value = true
}

/** 首章代表版本变化后允许加载新的封面。 */
watch((): string | undefined => detail.value?.series.coverUrl, (): void => { coverFailed.value = false })
watch((): number => props.seriesId, (): void => {
  openRequest?.abort()
  openRequest = null
  opening.value = false
  failure.value = ''
  detail.value = null
  query.value = ''
  appliedQuery.value = ''
  closeVersions()
  if (page.value !== 1) page.value = 1
  else void load()
}, { immediate: true })
watch(page, (): void => { closeVersions(); void load() })
watch(versionPage, (): void => { void loadVersions() })
watch((): number => props.refreshKey, (): void => { void load(); if (versionChapter.value) void loadVersions() })
onBeforeUnmount((): void => { disposed = true; request?.abort(); versionRequest?.abort(); openRequest?.abort() })
</script>

<template>
  <section class="comic-series-panel" :aria-label="showHeading ? '漫集章节' : '阅读器章节目录'" :aria-busy="loading">
    <header v-if="showHeading" class="comic-series-heading">
      <button type="button" class="secondary-button" @click="emit('back')"><Icon name="back" :size="17" />返回漫画列表</button>
      <div class="comic-series-heading-summary">
        <div v-if="detail" class="comic-series-detail-cover" aria-hidden="true">
          <!-- 漫集摘要已按完整目录选定首章封面。 -->
          <img v-if="detail.series.coverUrl && !coverFailed" :key="detail.series.coverUrl" ref="coverImage" :src="detail.series.coverUrl" alt="" decoding="async" @error="handleCoverError" />
          <Icon v-else name="comic" :size="24" class="comic-series-detail-cover-fallback" />
        </div>
        <div class="comic-series-heading-copy">
          <span class="eyebrow">漫集</span>
          <h2>{{ detail?.series.title || '正在读取漫集' }}</h2>
          <p v-if="detail">共 {{ detail.series.chapterCount }} 章</p>
        </div>
      </div>
      <button v-if="detail" type="button" class="primary-button" :disabled="disabled || loading || opening" @click="resumeReading"><Icon name="comic" :size="17" />{{ opening ? '正在打开…' : comicReadLabel(detail.series) }}</button>
    </header>
    <p v-if="showHeading && detail?.series.resumeUnavailable" class="field-hint" role="status">最近阅读的章节暂不可用，将从第一章开始。原有阅读记录仍会保留。</p>
    <form class="comic-chapter-search" @submit.prevent="searchChapters"><label>搜索章节<input v-model="query" type="search" maxlength="300" placeholder="章节名或标签" :disabled="disabled" /></label><button type="submit" class="secondary-button" :disabled="disabled || loading">搜索</button><button type="button" class="secondary-button" :disabled="disabled || loading" aria-label="刷新漫画章节" @click="load"><Icon name="refresh" :size="16" /></button></form>
    <p v-if="failure" class="error-box" role="alert">{{ failure }}<button type="button" class="text-button" :disabled="loading" @click="load">重试</button></p>
    <p v-if="loading && !detail" class="comic-panel-note" role="status"><span class="loader" />正在读取章节…</p>
    <p v-else-if="detail && !detail.chapters.length" class="comic-panel-note">{{ appliedQuery ? '没有找到匹配的章节，请调整搜索条件。' : '暂时没有可读取的章节，请刷新目录。' }}</p>
    <ol v-if="detail?.chapters.length" class="comic-chapter-list">
      <li v-for="chapter in detail.chapters" :key="chapter.chapterId" :class="{ 'is-reading': chapter.item.id === currentItemId }"><div class="comic-chapter-row"><div class="comic-chapter-copy"><span>第 {{ chapter.chapterOrder }} 章<span v-if="chapter.item.id === currentItemId" class="status-pill">正在阅读</span></span><strong>{{ comicChapterLabel(chapter) }}</strong><small>{{ chapter.pageCount }} 页<span v-if="chapter.item.progress"> · 已阅读 {{ Math.round(progressPercent(chapter.item)) }}%</span></small></div><div class="comic-chapter-actions"><button v-if="showDetails" type="button" class="secondary-button" :disabled="disabled || opening" @click="emit('details', chapter.item)">详情</button><button v-if="chapter.versionCount > 1" type="button" class="secondary-button" :aria-expanded="versionChapter?.chapterId === chapter.chapterId" :disabled="disabled" @click="toggleVersions(chapter)">{{ chapter.versionCount }} 个版本</button><button type="button" class="primary-button" :disabled="disabled || opening || chapter.item.id === currentItemId" :aria-label="`阅读章节：${comicChapterLabel(chapter)}`" @click="readItem(chapter.item)">{{ chapter.item.id === currentItemId ? '阅读中' : chapter.item.progress ? '继续' : '阅读' }}</button></div></div>
        <div v-if="versionChapter?.chapterId === chapter.chapterId" class="comic-versions" :aria-busy="versionLoading"><p v-if="versionFailure" class="error-box" role="alert">{{ versionFailure }}<button class="text-button" type="button" @click="loadVersions">重试</button></p><p v-if="versionLoading" role="status" class="field-hint">正在读取版本…</p><ul v-if="versions"><li v-for="item in versions.items" :key="item.id"><div><strong>{{ item.relativePath }}</strong><small>{{ formatSize(item.size) }}<span v-if="item.progress"> · 已阅读 {{ Math.round(progressPercent(item)) }}%</span></small></div><button type="button" class="secondary-button" :disabled="disabled || opening || item.id === currentItemId" :aria-label="`阅读版本：${item.relativePath}`" @click="readItem(item)">{{ item.id === currentItemId ? '阅读中' : '阅读此版本' }}</button></li></ul><nav v-if="versions && versions.total > pageSize" class="pagination" aria-label="章节版本分页"><button type="button" class="secondary-button" :disabled="versionPage <= 1 || versionLoading || disabled" @click="versionPage--">上一页</button><span>{{ versionPage }} / {{ versionPageCount }}</span><button type="button" class="secondary-button" :disabled="versionPage >= versionPageCount || versionLoading || disabled" @click="versionPage++">下一页</button></nav></div>
      </li>
    </ol>
    <nav v-if="detail && detail.total > pageSize" class="pagination" aria-label="漫画章节分页"><button type="button" class="secondary-button" :disabled="page <= 1 || loading || disabled" @click="page--"><Icon name="back" :size="16" />上一页</button><span>第 {{ page }} / {{ pageCount }} 页 · {{ detail.total }} 章</span><button type="button" class="secondary-button" :disabled="page >= pageCount || loading || disabled" @click="page++">下一页<Icon name="chevron" :size="16" /></button></nav>
  </section>
</template>

<style scoped>
.comic-series-panel { min-width: 0; }
.comic-series-heading { display: flex; align-items: center; flex-wrap: wrap; gap: 18px; margin: 8px 0 24px; }
.comic-series-heading-summary { display: flex; flex: 1; align-items: center; gap: 12px; min-width: 150px; }
.comic-series-heading-copy { min-width: 0; }
.comic-series-detail-cover { display: flex; flex: none; align-items: center; justify-content: center; width: 64px; aspect-ratio: 2 / 3; overflow: hidden; border-radius: 8px; background: var(--surface-subtle); color: var(--muted); }
.comic-series-detail-cover img { display: block; width: 100%; height: 100%; object-fit: contain; }
.comic-series-heading h2 { margin: 5px 0; font-size: 23px; overflow-wrap: anywhere; }
.comic-series-heading p { font-size: 13px; color: var(--muted); margin: 0; }
.comic-chapter-search { display: flex; align-items: end; gap: 10px; margin-bottom: 18px; }
.comic-chapter-search label { flex: 1; display: flex; flex-direction: column; gap: 7px; font-size: 13px; min-width: 0; }
.comic-chapter-search input { width: 100%; min-width: 0; }
.comic-chapter-search button, .comic-chapter-actions button { min-height: 44px; }
.comic-panel-note { display: flex; gap: 12px; color: var(--muted); padding: 26px 0; }
.comic-chapter-list, .comic-versions ul { list-style: none; padding: 0; margin: 0; }
.comic-chapter-list { display: flex; flex-direction: column; gap: 10px; }
.comic-chapter-list > li { border: 1px solid var(--line); border-radius: 14px; background: var(--surface); padding: 16px; min-width: 0; }
.comic-chapter-list > li.is-reading { border-color: var(--accent); }
.comic-chapter-row { display: flex; align-items: center; gap: 16px; }
.comic-chapter-copy { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 7px; }
.comic-chapter-copy > span { color: var(--accent); display: flex; align-items: center; gap: 8px; font-size: 12px; }
.comic-chapter-copy strong { overflow-wrap: anywhere; font-size: 15px; }
.comic-chapter-copy small, .comic-versions small { color: var(--muted); font-size: 12px; }
.comic-chapter-actions { display: flex; flex-wrap: wrap; justify-content: end; gap: 8px; }
.comic-versions { margin-top: 16px; padding-top: 12px; border-top: 1px solid var(--line); }
.comic-versions li { display: flex; align-items: center; gap: 14px; padding: 10px 0; }
.comic-versions li > div { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 6px; }
.comic-versions strong { font-size: 12px; overflow-wrap: anywhere; }
@media (max-width: 640px) { .comic-series-heading { gap: 12px; }.comic-series-heading-summary { flex-basis: calc(100% - 160px); }.comic-series-detail-cover { width: 52px; }.comic-series-heading h2 { font-size: 20px; }.comic-chapter-row { align-items: stretch; flex-direction: column; gap: 12px; }.comic-chapter-list > li { padding: 14px; }.comic-chapter-actions { gap: 6px; }.comic-chapter-actions button { padding: 8px 10px; }.comic-versions li { align-items: stretch; flex-direction: column; }.comic-chapter-search { gap: 6px; } }
</style>
