<script setup lang="ts">
import { computed, defineAsyncComponent, ref, watch } from 'vue'
import Icon from '../../components/shared/Icon.vue'
import MediaCard from '../../components/catalog/MediaCard.vue'
import ContinueMediaCard from '../../components/catalog/ContinueMediaCard.vue'
import ReadingShelves from '../../components/catalog/ReadingShelves.vue'
import ComicSeriesCard from '../../components/comics/ComicSeriesCard.vue'
import { typeLabels } from '../../utils/format'
import { catalogPageSize } from '../../features/catalog/useCatalog'
import type { ComicEntry } from '../../features/comics/types'
import type { Library, Stats } from '../../features/library/types'
import type { ViewName } from '../../routers/types'
import type { Item } from '../../types/media'

// 按需加载漫集和剧集页面自己的列表与请求逻辑。
const ComicSeriesPanel = defineAsyncComponent(
  (): Promise<typeof import('../../components/comics/ComicSeriesPanel.vue')> =>
    import('../../components/comics/ComicSeriesPanel.vue')
)
const VideoSeriesBrowser = defineAsyncComponent(
  (): Promise<typeof import('../../components/video/VideoSeriesBrowser.vue')> =>
    import('../../components/video/VideoSeriesBrowser.vue')
)

const props = defineProps<{
  /** 当前目录页。 */
  view: ViewName
  /** 当前会话账号，用于隔离目录组件。 */
  userId: number
  /** 是否允许管理媒体库。 */
  isAdmin: boolean
  /** 当前账号可见的媒体库。 */
  libraries: Library[]
  /** 允许筛选的媒体库。 */
  filteredLibraries: Library[]
  /** 首页内容统计。 */
  stats: Stats
  /** 当前是否有活跃索引任务。 */
  hasActiveJobs: boolean
  /** 已防抖的搜索词。 */
  debouncedSearch: string
  /** 是否展示首页书架。 */
  homeShelves: boolean
  /** 继续观看、收听与阅读记录。 */
  continuing: Item[]
  /** 当前页普通内容。 */
  items: Item[]
  /** 当前页漫画与漫集。 */
  comicEntries: ComicEntry[]
  /** 当前展开的漫集。 */
  activeComicSeriesId: number | null
  /** 漫集目录刷新版本。 */
  comicRefreshKey: number
  /** 剧集状态刷新版本。 */
  seriesRefreshKey: number
  /** 当前筛选的总记录数。 */
  total: number
  /** 当前列表正在加载。 */
  loading: boolean
  /** 当前列表读取错误。 */
  contentError: string
  /** 媒体库元数据读取错误。 */
  metadataError: string
}>()
const libraryFilter = defineModel<string>('libraryFilter', { required: true })
const sort = defineModel<string>('sort', { required: true })
const page = defineModel<number>('page', { required: true })
const videoMode = defineModel<'all' | 'series'>('videoMode', { required: true })
const requestedSeriesId = defineModel<number | null>('requestedSeriesId', { required: true })
const emit = defineEmits<{
  navigate: [view: ViewName]
  read: [item: Item, autoplay?: boolean, restart?: boolean]
  details: [item: Item]
  favorite: [item: Item]
  'open-comic-series': [id: number]
  'back-to-comics': []
  'add-library': []
  'clear-filters': []
  'change-page': [delta: number]
}>()

/** 漫画列表混合显示普通漫画和漫集，使用相同的空页面规则。 */
const hasContent = computed<boolean>((): boolean =>
  props.view === 'comic' ? props.comicEntries.length > 0 : props.items.length > 0
)
const showFullRecent = ref<boolean>(false)
/** 首页最近入库的默认显示数量。 */
const recentPreviewLimit: number = 6
/** 首页先显示六项最近内容，展开后继续使用原列表和分页。 */
const visibleItems = computed<Item[]>(
  (): Item[] => props.homeShelves && !showFullRecent.value ? props.items.slice(0, recentPreviewLimit) : props.items
)
watch((): ViewName => props.view, (): void => { showFullRecent.value = false })
/** 回到全部视频时清除上一次的剧集定位。 */
function showAllVideos(): void {
  videoMode.value = 'all'
  requestedSeriesId.value = null
}
</script>

<template>
  <ReadingShelves
    v-if="view === 'reading'"
    :items="continuing"
    :stats="stats"
    :loading="loading"
    :error="contentError"
    @browse="emit('navigate', $event)"
    @read="emit('read', $event)"
    @favorite="emit('favorite', $event)"
  />
  <nav v-if="view === 'video'" class="video-view-switch" aria-label="视频浏览方式">
    <button
      type="button"
      :class="{ active: videoMode === 'all' }"
      :aria-pressed="videoMode === 'all'"
      @click="showAllVideos"
    >
      全部视频</button
    ><button
      type="button"
      :class="{ active: videoMode === 'series' }"
      :aria-pressed="videoMode === 'series'"
      @click="videoMode = 'series'"
    >
      <Icon name="list" :size="17" />剧集
    </button>
  </nav>
  <section v-if="homeShelves && continuing.length" class="continue-shelf" aria-labelledby="home-continue-title">
    <div class="section-heading">
      <h2 id="home-continue-title">继续观看、收听与阅读</h2>
      <button class="text-button home-shelf-link" type="button" @click="emit('navigate', 'reading')">
        我的阅读<Icon name="chevron" :size="16" />
      </button>
    </div>
    <div class="home-continue-items">
      <ContinueMediaCard
        v-for="item in continuing"
        :key="item.id"
        :item="item"
        @open="emit('read', $event)"
        @favorite="emit('favorite', $event)"
      />
    </div>
  </section>
  <div v-if="view !== 'reading' && libraries.length && !activeComicSeriesId" class="content-toolbar">
    <div>
      <h2 v-if="homeShelves">最近入库</h2>
      <span v-else-if="view !== 'video' || videoMode === 'all'" class="result-count"
        >{{ debouncedSearch ? `“${debouncedSearch}” · ` : '' }}{{ total }} 个结果</span
      ><span v-else class="result-count">{{ debouncedSearch ? `“${debouncedSearch}” · ` : '' }}按剧集浏览</span>
    </div>
    <div class="filter-controls">
      <select v-model="libraryFilter" aria-label="筛选媒体库" @change="page = 1">
        <option value="">全部媒体库</option>
        <option v-for="library in filteredLibraries" :key="library.id" :value="String(library.id)">
          {{ library.name }}
        </option></select
      ><select v-if="view !== 'video' || videoMode === 'all'" v-model="sort" aria-label="内容排序">
        <option value="recent">最近添加</option>
        <option value="title">标题顺序</option>
        <option value="progress">最近播放 / 阅读</option>
      </select>
    </div>
  </div>
  <ComicSeriesPanel
    v-if="view === 'comic' && activeComicSeriesId"
    :key="`${userId}-${activeComicSeriesId}`"
    :series-id="activeComicSeriesId"
    :refresh-key="comicRefreshKey"
    @back="emit('back-to-comics')"
    @read="(item, restart) => emit('read', item, false, restart)"
    @details="emit('details', $event)"
  />
  <VideoSeriesBrowser
    v-else-if="view === 'video' && videoMode === 'series'"
    :key="userId"
    :query="debouncedSearch"
    :library-id="libraryFilter"
    :admin="isAdmin"
    :refresh-key="seriesRefreshKey"
    :initial-series-id="requestedSeriesId"
    @open-item="emit('details', $event)"
    @play-item="emit('read', $event, true)"
  />
  <template v-else-if="view !== 'reading'">
    <div v-if="loading && !hasContent" class="media-grid" aria-label="正在加载内容" aria-busy="true">
      <div v-for="skeleton in 8" :key="skeleton" class="skeleton-card">
        <div />
        <span /><small />
      </div>
    </div>
    <div
      v-else-if="!hasContent && !contentError && !metadataError"
      class="empty-state"
      :class="{ 'welcome-empty': !libraries.length }"
    >
      <div class="empty-art" aria-hidden="true">
        <span />
        <div>
          <Icon
            :name="
              !libraries.length
                ? 'folder'
                : view === 'favorites'
                  ? 'heart'
                  : debouncedSearch
                    ? 'search'
                    : view === 'home'
                      ? 'book'
                      : view
            "
            :size="48"
          />
        </div>
        <span />
      </div>
      <span class="eyebrow">{{
        !libraries.length ? '一切从这里开始' : debouncedSearch ? 'SEARCH YOUR COLLECTION' : '留一点空间，给喜欢的内容'
      }}</span>
      <h2>
        {{
          !libraries.length
            ? isAdmin
              ? '让你的收藏，在这里相遇'
              : '尚未分配媒体库'
            : debouncedSearch
              ? '没有找到匹配的内容'
              : view === 'favorites'
                ? '把喜欢的内容，留在手边'
                : hasActiveJobs
                  ? '正在整理你的内容'
                  : '这里还没有内容'
        }}
      </h2>
      <p>
        {{
          !libraries.length
            ? isAdmin
              ? '添加 NAS 上的媒体目录，栖库会自动建立索引。\n原文件保持原样，浏览与阅读从此更简单。'
              : '请联系管理员，为你的账号分配媒体库。授权后重新登录即可浏览。'
            : debouncedSearch
              ? '试试其他关键词，或切换媒体库筛选。'
              : view === 'favorites'
                ? '点亮内容卡片上的爱心，喜欢的影像、音乐和文字会收集在这里。'
                : hasActiveJobs
                  ? '扫描在后台进行，发现的内容会陆续显示。你可以先去看看任务进度。'
                  : isAdmin
                    ? '请检查此目录的格式是否支持，或添加一个新的媒体库。'
                    : '这个媒体库暂时没有内容，请等待管理员完成整理。'
        }}
      </p>
      <button
        v-if="isAdmin && (!libraries.length || (!debouncedSearch && view !== 'favorites'))"
        class="primary-button"
        @click="!libraries.length || !hasActiveJobs ? emit('add-library') : emit('navigate', 'jobs')"
      >
        <Icon :name="hasActiveJobs ? 'jobs' : 'plus'" />{{
          hasActiveJobs ? '查看后台任务' : '添加第一个媒体库'
        }}</button
      ><button v-if="debouncedSearch" class="secondary-button" @click="emit('clear-filters')">清除筛选</button>
      <div v-if="!libraries.length" class="supported-types">
        <span><Icon name="video" />视频直放</span><span><Icon name="image" />图片浏览</span
        ><span><Icon name="comic" />漫画阅读</span><span><Icon name="novel" />TXT / EPUB</span
        ><span><Icon name="music" />音乐播放</span>
      </div>
    </div>
    <div v-else-if="view === 'comic' && comicEntries.length" class="media-grid book-grid" :aria-busy="loading">
      <template
        v-for="entry in comicEntries"
        :key="entry.kind === 'series' ? `series:${entry.series.id}` : `item:${entry.item.id}`"
        ><ComicSeriesCard
          v-if="entry.kind === 'series'"
          :series="entry.series"
          @open="emit('open-comic-series', $event)" /><MediaCard
          v-else
          :item="entry.item"
          @open="emit('details', $event)"
          @favorite="emit('favorite', $event)"
      /></template>
    </div>
    <div
      v-else-if="items.length"
      :id="homeShelves ? 'home-recent-items' : undefined"
      class="media-grid"
      :class="{
        'photo-grid': view === 'image',
        'music-grid': view === 'music',
        'book-grid': view === 'novel' || view === 'comic',
      }"
      :aria-busy="loading"
    >
      <MediaCard
        v-for="item in visibleItems"
        :key="item.id"
        :item="item"
        @open="emit('details', $event)"
        @favorite="emit('favorite', $event)"
      />
    </div>
    <div v-if="homeShelves && items.length > recentPreviewLimit" class="home-recent-toggle">
      <button
        class="secondary-button"
        type="button"
        aria-controls="home-recent-items"
        :aria-expanded="showFullRecent"
        @click="showFullRecent = !showFullRecent"
      >
        {{ showFullRecent ? '收起最近入库' : '查看全部最近入库' }}
      </button>
    </div>
    <div v-if="total > catalogPageSize && (!homeShelves || showFullRecent)" class="pagination">
      <button class="secondary-button" :disabled="page <= 1 || loading" @click="emit('change-page', -1)">
        <Icon name="back" />上一页</button
      ><span>第 {{ page }} / {{ Math.ceil(total / catalogPageSize) }} 页</span
      ><button
        class="secondary-button"
        :disabled="page * catalogPageSize >= total || loading"
        @click="emit('change-page', 1)"
      >
        下一页<Icon name="chevron" />
      </button>
    </div>
  </template>
  <div v-if="homeShelves && $slots['home-tasks']" class="home-tasks-slot">
    <slot name="home-tasks" />
  </div>
  <nav v-if="homeShelves && libraries.length" aria-label="内容分类" class="home-category-shelf">
    <div class="section-heading"><h2>浏览分类</h2></div>
    <div class="type-shortcuts">
      <button v-for="(label, key) in typeLabels" :key="key" :class="`shortcut-${key}`" @click="emit('navigate', key)">
        <span class="shortcut-icon"><Icon :name="key" :size="24" /></span>
        <span>{{ label }}<small>{{ stats[key].toLocaleString() }} 项内容</small></span>
        <Icon name="chevron" :size="16" />
      </button>
    </div>
  </nav>
</template>

<style scoped>
.continue-shelf { margin-bottom: 24px; }
.continue-shelf .section-heading { margin-bottom: 12px; }
.home-shelf-link { min-height: 44px; white-space: nowrap; }
.home-continue-items { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 9px; }
.home-tasks-slot { margin-block: 24px; }
.home-recent-toggle { margin-top: 18px; display: flex; justify-content: center; }
.home-category-shelf { margin: 28px 0 0; }
.home-category-shelf .type-shortcuts { margin-bottom: 0; }
.content-toolbar > div { min-width: 0; }
.filter-controls { max-width: 100%; }
.filter-controls > select { min-width: 0; }

@media (max-width: 1100px) {
  .home-continue-items { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}

@media (max-width: 700px) {
  .content-toolbar .filter-controls { margin-left: 0; flex: 1 1 100%; flex-wrap: wrap; }
  .filter-controls > select { flex: 1 1 7rem; }
  .home-continue-items {
    grid-template-columns: none;
    grid-auto-flow: column;
    grid-auto-columns: min(85%, 280px);
    overflow-x: auto;
    padding: 4px;
    margin: -4px;
    scroll-padding: 4px;
    scroll-snap-type: x proximity;
  }
  .home-continue-items > * { scroll-snap-align: start; }
}

.video-view-switch {
  display: inline-flex;
  padding: 4px;
  gap: 4px;
  margin: 0 0 18px;
  border: 1px solid var(--line);
  border-radius: 12px;
  background: var(--surface);
}
.video-view-switch button {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  border: 0;
  border-radius: 8px;
  padding: 0 20px;
  min-height: 44px;
  color: var(--muted);
  background: transparent;
  font-weight: 600;
}
.video-view-switch button.active {
  color: var(--accent);
  background: var(--accent-soft);
}
</style>
