<script setup lang="ts">
import { ref, watch } from 'vue'
import type { ComicSeriesSummary } from '../../features/comics/types'
import Icon from '../shared/Icon.vue'

/** 作品卡片仅打开漫集，不将封面章节伪装成整部作品操作。 */
interface Props { /** 实时授权后的作品摘要。 */ series: ComicSeriesSummary }
const props = defineProps<Props>()
const emit = defineEmits<{ open: [id: number] }>()
const failed = ref<boolean>(false)
watch((): string => props.series.coverUrl, (): void => { failed.value = false })
</script>

<template>
  <article class="media-card media-comic comic-series-card">
    <button type="button" class="cover-button" :aria-label="`打开漫集：${series.title}，共 ${series.chapterCount} 章`" @click="emit('open', series.id)">
      <img v-if="series.coverUrl && !failed" :src="series.coverUrl" alt="" loading="lazy" decoding="async" @error="failed = true" />
      <div v-else class="cover-fallback"><Icon name="comic" :size="38" /><span>{{ series.title }}</span></div>
      <span class="media-kind">漫集</span><span class="comic-series-count">共 {{ series.chapterCount }} 章</span><span class="cover-action"><Icon name="list" :size="22" /></span>
    </button>
    <div class="card-bottom"><div class="card-copy"><button type="button" class="card-title" :title="series.title" @click="emit('open', series.id)">{{ series.title }}</button><p>{{ series.allRead ? '全部已读 · ' : series.resumeItemId !== null ? '可以继续阅读 · ' : '' }}{{ series.chapterCount }} 个章节<span v-if="series.matchingChapterCount < series.chapterCount"> · 匹配 {{ series.matchingChapterCount }} 章</span></p></div></div>
  </article>
</template>

<style scoped>
.comic-series-count { position: absolute; left: 10px; bottom: 10px; border-radius: 6px; background: rgba(0,0,0,.75); padding: 5px 8px; color: white; font-size: 12px; }
.comic-series-card .card-copy { width: 100%; }
</style>
