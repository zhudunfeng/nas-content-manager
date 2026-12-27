<script setup lang="ts">
import type { CollectionJMComicItem } from '../../../features/collection/jmcomic/types'
import CollectionJMComicCoverPanel from './CollectionJMComicCover.vue'
import Icon from '../../shared/Icon.vue'
import type { OpenCover } from '../../../features/collection/jmcomic/useJMComicCover'
import type { JMComicSearch } from '../../../features/collection/jmcomic/useJMComicSearch'

const props = defineProps<{
  /** 同一弹窗内的查询状态，切换模式时仍保留。 */ state: JMComicSearch
  /** 当前展开的封面。 */ cover: OpenCover | null
  /** 当前是否在进行预览或提交。 */ busy: boolean
  /** 是否已有必须保留原意图的提交。 */ locked: boolean
  /** 当前来源不可读取的原因。 */ unavailableReason: string
  /** 是否尚未设置入库目标。 */ targetMissing: boolean
  /** 是否正在加载入库偏好。 */ preferenceLoading: boolean
  /** 搜索允许的关键词长度。 */ keywordLimit: number
  /** 本批允许的漫画数量。 */ collectionBatchLimit: number
}>()
const emit = defineEmits<{
  'preview-selection': []
  'preview-album': [item: CollectionJMComicItem]
  'toggle-cover': [item: CollectionJMComicItem, panelId: string]
  'retry-cover': []
  'image-error': [panelId: string]
}>()
const {
  query, orderBy, time, result, searchSelection, searchError, searching, pendingPage, pageDraft, pageError, invalidPageDraft,
  selectedSearchIds, unselectedPageItems, pageSelectionOverLimit, knownPageCount, pageJumpLimit, paginationBlocked,
  canGoPrevious, canGoNext, clearPageFeedback, toggleSearchAlbum, removeSearchAlbum, clearSearchSelection,
  selectSearchPage, turnSearchPage, jumpSearchPage, search,
} = props.state
</script>

<template>
  <form class="jmcomic-search" @submit.prevent="search()">
    <label for="jmcomic-query">关键词或漫画编号<input id="jmcomic-query" v-model="query" autofocus :maxlength="keywordLimit * 2" :disabled="busy || locked" placeholder="输入关键词或编号" autocomplete="off" /><span class="field-hint">最多 {{ keywordLimit }} 个 Unicode 字符。</span></label>
    <button class="secondary-button" type="submit" :disabled="busy || locked || !query.trim() || !!unavailableReason"><Icon name="search" />{{ searching ? '重新搜索' : '搜索漫画' }}</button>
  </form>
  <details class="collection-advanced">
    <summary>高级搜索筛选</summary>
    <div class="collection-advanced-fields">
      <div class="collection-field-grid">
        <label for="jmcomic-order">排序方式<select id="jmcomic-order" v-model="orderBy" :disabled="busy || locked"><option value="mr">最新更新</option><option value="mv">浏览最多</option><option value="mp">图片最多</option><option value="tf">喜欢最多</option></select></label>
        <label for="jmcomic-time">时间范围<select id="jmcomic-time" v-model="time" :disabled="busy || locked"><option value="a">全部时间</option><option value="t">今天</option><option value="w">本周</option><option value="m">本月</option></select></label>
      </div>
      <p class="field-hint">筛选由漫画来源执行，修改后请重新搜索。</p>
    </div>
  </details>
  <p v-if="searching && pendingPage === null" role="status" class="field-hint">正在搜索漫画…</p>
  <p v-if="searchError" class="error-box" role="alert">{{ searchError }}</p>
  <section v-if="result || searchSelection.length" class="jmcomic-selection" aria-label="搜索多选下载">
    <div class="collection-section-heading"><h3>批量选择</h3><span class="field-hint" role="status">已选 {{ searchSelection.length }} / {{ collectionBatchLimit }} 本</span></div>
    <p id="jmcomic-selection-hint" class="field-hint">同一搜索翻页保留最多 {{ collectionBatchLimit }} 本。需要手动选章时，请使用“选择并预览”。</p>
    <div class="collection-actions">
      <button class="secondary-button" type="button" :disabled="busy || locked || searching || !!unavailableReason || !unselectedPageItems.length || pageSelectionOverLimit" aria-describedby="jmcomic-selection-hint jmcomic-page-selection-hint" @click="selectSearchPage">全选本页</button>
      <button class="text-button" type="button" :disabled="busy || locked || searching || !!unavailableReason || !searchSelection.length" @click="clearSearchSelection">清空已选</button>
      <button class="primary-button" type="button" :disabled="busy || locked || searching || targetMissing || preferenceLoading || !!unavailableReason || !searchSelection.length || searchSelection.length > collectionBatchLimit" @click="emit('preview-selection')"><Icon name="download" />预览已选 {{ searchSelection.length }} 本</button>
    </div>
    <p id="jmcomic-page-selection-hint" class="field-hint" :role="pageSelectionOverLimit ? 'status' : undefined">{{ pageSelectionOverLimit ? `本页未选漫画超过剩余 ${Math.max(0, collectionBatchLimit - searchSelection.length)} 个名额，请逐本勾选或先取消已选。` : '勾选和预览不会开始下载，确认目标漫画库后才提交任务。' }}</p>
    <details v-if="searchSelection.length" class="jmcomic-selected-summary">
      <summary>查看已选漫画（{{ searchSelection.length }} 本）</summary>
      <ul>
        <li v-for="item in searchSelection" :key="item.albumId"><span><strong>{{ item.title }}</strong><span class="field-hint">编号 {{ item.albumId }}</span></span><button class="text-button" type="button" :disabled="busy || locked || searching || !!unavailableReason" :aria-label="`取消选择漫画 ${item.albumId}`" @click="removeSearchAlbum(item.albumId)">取消选择</button></li>
      </ul>
    </details>
  </section>
  <template v-if="result">
    <div class="collection-section-heading"><h3>搜索结果</h3><span class="field-hint">第 {{ result.page }} 页 · 共 {{ result.total }} 项</span></div>
    <p v-if="!result.items.length" class="section-note" role="status">没有找到匹配的漫画，请更换关键词。</p>
    <div v-else class="jmcomic-results">
      <article v-for="(item, index) in result.items" :key="`${item.albumId}-${index}`" class="collection-preview-row" :data-search-album-id="item.albumId">
        <label class="collection-check jmcomic-result-choice"><input type="checkbox" :value="item.albumId" :checked="selectedSearchIds.has(item.albumId)" :disabled="busy || locked || searching || !!unavailableReason || (!selectedSearchIds.has(item.albumId) && searchSelection.length >= collectionBatchLimit)" :aria-label="`选择漫画 ${item.title}（编号 ${item.albumId}）`" aria-describedby="jmcomic-selection-hint" @change="toggleSearchAlbum(item, $event)" /><span><strong>{{ item.title }}</strong><span class="field-hint">编号 {{ item.albumId }}<span v-if="item.tags.length"> · {{ item.tags.join('、') }}</span></span></span></label>
        <CollectionJMComicCoverPanel :panel-id="`result-${item.albumId}-${index}`" :title="item.title" :state="cover?.panelId === `result-${item.albumId}-${index}` ? cover : null" :disabled="searching || !!unavailableReason" @toggle="emit('toggle-cover', item, `result-${item.albumId}-${index}`)" @retry="emit('retry-cover')" @image-error="emit('image-error', `result-${item.albumId}-${index}`)">
          <button class="text-button" type="button" :disabled="busy || locked || targetMissing || preferenceLoading" @click="emit('preview-album', item)">选择并预览<Icon name="arrow" :size="16" /></button>
        </CollectionJMComicCoverPanel>
      </article>
    </div>
    <nav class="jmcomic-pagination" aria-label="漫画搜索分页">
      <div class="collection-pagination">
        <button class="secondary-button" type="button" :aria-disabled="!canGoPrevious" @click="turnSearchPage(-1)">上一页</button>
        <span role="status">第 {{ result.page }} 页<span v-if="knownPageCount"> / 共 {{ knownPageCount }} 页</span></span>
        <button class="secondary-button" type="button" :aria-disabled="!canGoNext" @click="turnSearchPage(1)">下一页</button>
      </div>
      <form class="jmcomic-page-form" @submit.prevent="jumpSearchPage">
        <label for="jmcomic-page-jump">跳转页码
          <input id="jmcomic-page-jump" v-model="pageDraft" type="text" inputmode="numeric" autocomplete="off" :readonly="paginationBlocked" :aria-invalid="invalidPageDraft || undefined" :aria-describedby="pageError ? 'jmcomic-page-hint jmcomic-page-error' : 'jmcomic-page-hint'" @input="clearPageFeedback" />
        </label>
        <button class="secondary-button" type="submit" :aria-disabled="paginationBlocked">跳转</button>
        <span id="jmcomic-page-hint" class="field-hint">可跳转至 1–{{ pageJumpLimit }} 页。</span>
      </form>
      <p role="status" :class="pendingPage === null ? 'sr-only' : 'field-hint'">{{ pendingPage === null ? '' : `正在读取第 ${pendingPage} 页…` }}</p>
      <p v-if="pageError" id="jmcomic-page-error" class="error-box" role="alert">{{ pageError }}</p>
    </nav>
  </template>
</template>

<style scoped>
/* 搜索与编号共用布局，沿用现有表单间距和语义主题。 */
.jmcomic-search { display: flex; align-items: flex-start; gap: 12px; min-width: 0; }
.jmcomic-search > label { flex: 1; min-width: 0; }
.jmcomic-search > button { margin-top: 24px; flex-shrink: 0; }
.jmcomic-pagination { display: flex; flex-direction: column; gap: 8px; min-width: 0; }
.jmcomic-pagination p { margin: 0; }
.jmcomic-pagination button, .jmcomic-page-form input { min-height: 44px; }
.jmcomic-pagination button[aria-disabled="true"] { opacity: .55; cursor: not-allowed; }
.jmcomic-page-form { display: flex; flex-wrap: wrap; justify-content: center; align-items: flex-end; gap: 8px; }
.jmcomic-page-form label { min-width: 0; width: 7rem; }
.jmcomic-page-form input { width: 100%; }
.jmcomic-page-form .field-hint { flex-basis: 100%; text-align: center; }
.jmcomic-results { display: flex; flex-direction: column; gap: 12px; max-height: 380px; overflow-y: auto; }
.jmcomic-selection { display: flex; flex-direction: column; gap: 12px; min-width: 0; padding: 15px; border: 1px solid var(--border); border-radius: 9px; }
.jmcomic-selection p { margin: 0; }
.jmcomic-selection .collection-actions > button { min-height: 44px; }
.jmcomic-result-choice { min-height: 44px; cursor: pointer; }
.jmcomic-result-choice:has(input:disabled) { cursor: default; }
.jmcomic-result-choice:has(input:focus-visible) { outline: 2px solid var(--accent); outline-offset: 4px; border-radius: 4px; }
.jmcomic-selected-summary { min-width: 0; }
.jmcomic-selected-summary summary { display: flex; align-items: center; min-height: 44px; cursor: pointer; font-size: 13px; }
.jmcomic-selected-summary ul { list-style: none; display: flex; flex-direction: column; gap: 8px; padding: 0; margin: 8px 0 0; max-height: 240px; overflow-y: auto; }
.jmcomic-selected-summary li { display: flex; align-items: center; gap: 12px; min-width: 0; }
.jmcomic-selected-summary li > span { flex: 1; min-width: 0; overflow-wrap: anywhere; }
.jmcomic-selected-summary .field-hint { display: block; }
.jmcomic-selected-summary button { flex-shrink: 0; min-height: 44px; }
@media (max-width: 600px) { .jmcomic-search { flex-direction: column; } .jmcomic-search > label { width: 100%; } .jmcomic-search > button { margin-top: 0; } }
</style>
