<script setup lang="ts">
import type { CollectionUAVItem } from '../../../features/collection/uav/types'
import Icon from '../../shared/Icon.vue'
import type { UAVSearch } from '../../../features/collection/uav/useUAVSearch'

const props = defineProps<{
  /** 由对话框持有的查询与跨页选择。 */ state: UAVSearch
  /** 当前是否正在批量预览或提交。 */ busy: boolean
  /** 是否已有不可改写的任务输入。 */ locked: boolean
  /** 当前来源不可用的原因。 */ unavailableReason: string
  /** 动态批次容量。 */ collectionBatchLimit: number
  /** 当前站点最大搜索页码。 */ searchPageLimit: number
  /** 单条预览是否正在读取。 */ previewing: boolean
  /** 正在预览的结果。 */ selected: CollectionUAVItem | null
}>()
const emit = defineEmits<{ 'preview-selection': []; 'preview-video': [item: CollectionUAVItem] }>()
const {
  result, searchSelection, searching, selectedSearchIds, unselectedPageItems, pageSelectionOverLimit, search,
  toggleSearchItem, removeSearchItem, clearSearchSelection, selectSearchPage,
} = props.state
</script>

<template>
  <section v-if="result || searchSelection.length" class="uav-selection" aria-label="搜索多选下载">
    <div class="collection-section-heading"><h3>批量选择</h3><span class="field-hint" role="status">已选 {{ searchSelection.length }} / {{ collectionBatchLimit }} 条</span></div>
    <p id="uav-selection-hint" class="field-hint">同一搜索翻页保留选择，最多 {{ collectionBatchLimit }} 条；修改关键词、来源、站点或下载选项会清空。</p>
    <div class="collection-actions">
      <button class="secondary-button" type="button" :disabled="busy || locked || searching || !!unavailableReason || !unselectedPageItems.length || pageSelectionOverLimit" aria-describedby="uav-selection-hint uav-page-selection-hint" @click="selectSearchPage">全选本页</button>
      <button class="text-button" type="button" :disabled="busy || locked || searching || !!unavailableReason || !searchSelection.length" @click="clearSearchSelection">清空已选</button>
      <button class="primary-button" type="button" :disabled="busy || locked || searching || !!unavailableReason || !searchSelection.length || searchSelection.length > collectionBatchLimit" @click="emit('preview-selection')"><Icon name="download" />预览已选 {{ searchSelection.length }} 条</button>
    </div>
    <p id="uav-page-selection-hint" class="field-hint" :role="pageSelectionOverLimit ? 'status' : undefined">{{ pageSelectionOverLimit ? `本页未选视频超过剩余 ${Math.max(0, collectionBatchLimit - searchSelection.length)} 个名额，请逐条勾选或先取消已选。` : '勾选和预览不会开始下载，确认目标视频库后才提交任务。' }}</p>
    <details v-if="searchSelection.length" class="uav-selected-summary">
      <summary>查看已选视频（{{ searchSelection.length }} 条）</summary>
      <ul><li v-for="item in searchSelection" :key="item.videoId"><span><strong>{{ item.title }}</strong><span class="field-hint">编号 {{ item.videoId }}</span></span><button class="text-button" type="button" :disabled="busy || locked || searching || !!unavailableReason" :aria-label="`取消选择视频 ${item.videoId}`" @click="removeSearchItem(item.videoId)">取消选择</button></li></ul>
    </details>
  </section>
  <template v-if="result">
    <div class="collection-section-heading"><h3>搜索结果</h3><span class="field-hint">第 {{ result.page }} 页 · 当前页 {{ result.items.length }} 项</span></div>
    <p v-if="!result.items.length" class="section-note" role="status">没有找到匹配的视频，请更换关键词或站点。</p>
    <div v-else class="uav-results">
      <article v-for="item in result.items" :key="item.videoId" class="collection-preview-row" :data-search-video-id="item.videoId">
        <label class="collection-check uav-result-choice"><input type="checkbox" :value="item.videoId" :checked="selectedSearchIds.has(item.videoId)" :disabled="busy || locked || searching || !!unavailableReason || (!selectedSearchIds.has(item.videoId) && searchSelection.length >= collectionBatchLimit)" :aria-label="`选择视频 ${item.title}（编号 ${item.videoId}）`" aria-describedby="uav-selection-hint" @change="toggleSearchItem(item, $event)" /><span><strong>{{ item.title }}</strong><span class="field-hint">编号 {{ item.videoId }} · {{ item.duration || '时长未知' }}</span></span></label>
        <button class="text-button collection-self-start" type="button" :disabled="busy || locked" @click="emit('preview-video', item)">{{ previewing && selected?.videoId === item.videoId ? '正在预览…' : '选择并预览' }}<Icon name="arrow" :size="16" /></button>
      </article>
    </div>
    <div class="collection-pagination"><button class="secondary-button" type="button" :disabled="busy || locked || searching || result.page <= 1" @click="search(result.page - 1)">上一页</button><span>第 {{ result.page }} 页</span><button class="secondary-button" type="button" :disabled="busy || locked || searching || !result.hasNext || result.page >= searchPageLimit" @click="search(result.page + 1)">下一页</button></div>
  </template>
</template>

<style scoped>
.uav-results { display: flex; flex-direction: column; gap: 12px; max-height: 380px; overflow-y: auto; }
.uav-selection { display: flex; flex-direction: column; gap: 12px; min-width: 0; padding: 15px; border: 1px solid var(--border); border-radius: 9px; }
.uav-selection p { margin: 0; }
.uav-selection .collection-actions > button { min-height: 44px; }
.uav-result-choice { min-height: 44px; cursor: pointer; }
.uav-result-choice > span { min-width: 0; overflow-wrap: anywhere; }
.uav-result-choice .field-hint { display: block; }
.uav-result-choice:has(input:disabled) { cursor: default; }
.uav-result-choice:has(input:focus-visible) { outline: 2px solid var(--accent); outline-offset: 4px; border-radius: 4px; }
.uav-selected-summary { min-width: 0; }
.uav-selected-summary summary { display: flex; align-items: center; min-height: 44px; cursor: pointer; font-size: 13px; }
.uav-selected-summary ul { list-style: none; display: flex; flex-direction: column; gap: 8px; padding: 0; margin: 8px 0 0; max-height: 240px; overflow-y: auto; }
.uav-selected-summary li { display: flex; align-items: center; gap: 12px; min-width: 0; }
.uav-selected-summary li > span { flex: 1; min-width: 0; overflow-wrap: anywhere; }
.uav-selected-summary .field-hint { display: block; }
.uav-selected-summary button { flex-shrink: 0; min-height: 44px; }
</style>
