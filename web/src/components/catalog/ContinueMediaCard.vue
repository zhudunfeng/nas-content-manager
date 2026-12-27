<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import type { Item } from '../../types/media'
import { progressPercent, typeLabels } from '../../utils/format'
import Icon from '../shared/Icon.vue'

const props = defineProps<{
  /** 当前账号可继续观看、阅读或收听的内容。 */
  item: Item
}>()
const emit = defineEmits<{ open: [item: Item]; favorite: [item: Item] }>()
const actions = { video: '继续观看', comic: '继续阅读', novel: '继续阅读', music: '继续收听', image: '打开图片' }
const percent = computed<number>((): number => Math.floor(progressPercent(props.item)))
const coverFailed = ref<boolean>(false)
watch((): string => props.item.coverUrl, (): void => { coverFailed.value = false })
</script>

<template>
  <article class="continue-card">
    <button class="continue-open" type="button" :aria-label="`${actions[item.type]}：${item.title}`" @click="emit('open', item)">
      <span class="continue-cover" :class="`cover-${item.type}`">
        <Icon :name="item.type" :size="24" />
        <img
          v-if="item.coverUrl && !coverFailed"
          :src="item.coverUrl"
          alt=""
          width="56"
          height="56"
          decoding="async"
          loading="lazy"
          @error="coverFailed = true"
        />
      </span>
      <span class="continue-copy">
        <strong :title="item.title">{{ item.title }}</strong>
        <span>{{ typeLabels[item.type] }} · {{ percent }}%</span>
        <span class="continue-action">{{ actions[item.type] }}<Icon name="chevron" :size="14" /></span>
      </span>
    </button>
    <button
      type="button"
      class="icon-button continue-favorite"
      :class="{ selected: item.favorite }"
      :aria-label="`${item.favorite ? '取消收藏' : '收藏'}：${item.title}`"
      :aria-pressed="item.favorite"
      @click="emit('favorite', item)"
    ><Icon name="heart" :size="18" /></button>
  </article>
</template>

<style scoped>
.continue-card {
  min-width: 0;
  display: flex;
  align-items: center;
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: 10px;
  padding-right: 4px;
}
.continue-card:hover { border-color: var(--border); }
.continue-open {
  min-width: 0;
  flex: 1;
  display: flex;
  align-items: center;
  gap: 12px;
  text-align: left;
  border: 0;
  border-radius: inherit;
  padding: 10px;
  background: transparent;
}
.continue-cover {
  width: 56px;
  height: 56px;
  display: grid;
  flex: 0 0 auto;
  place-items: center;
  position: relative;
  overflow: hidden;
  border-radius: 6px;
  background: var(--surface-subtle);
  color: var(--faint);
}
.continue-cover img { position: absolute; width: 100%; height: 100%; object-fit: cover; }
.cover-video { background: var(--video-tint); color: var(--video-ink); }
.cover-comic { background: var(--comic-tint); color: var(--comic-ink); }
.cover-novel { background: var(--novel-tint); color: var(--novel-ink); }
.cover-music { background: var(--music-tint); color: var(--music-ink); }
.continue-copy { display: grid; gap: 3px; min-width: 0; color: var(--muted); font-size: 12px; }
.continue-copy strong {
  color: var(--text);
  font-size: 14px;
  font-weight: 600;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.continue-action { display: inline-flex; align-items: center; gap: 4px; color: var(--accent); }
.continue-favorite { color: var(--muted); }
</style>
