<script setup lang="ts">
import { computed } from 'vue'
import type { Item } from '../../types/media'
import type { Stats } from '../../features/library/types'
import Icon from '../shared/Icon.vue'
import ContinueMediaCard from './ContinueMediaCard.vue'

const props = defineProps<{
  /** 当前账号可继续阅读的漫画和小说。 */
  items: Item[]
  /** 当前账号可见的各类内容数量。 */
  stats: Stats
  /** 正在读取当前账号的续读记录。 */
  loading: boolean
  /** 读取续读记录失败时避免显示正常空态。 */
  error: string
}>()
const emit = defineEmits<{ browse: [type: 'comic' | 'novel']; read: [item: Item]; favorite: [item: Item] }>()
const comics = computed<Item[]>((): Item[] => props.items.filter((item: Item): boolean => item.type === 'comic'))
const novels = computed<Item[]>((): Item[] => props.items.filter((item: Item): boolean => item.type === 'novel'))
</script>

<template>
  <p v-if="loading && !items.length" class="field-hint reading-status" role="status">正在读取续读记录…</p>
  <div class="reading-shelves">
    <section class="reading-shelf" aria-labelledby="reading-comic-title">
      <header class="reading-shelf-header">
        <div>
          <h2 id="reading-comic-title">漫画</h2>
          <p>{{ stats.comic.toLocaleString() }} 部可浏览</p>
        </div>
        <button class="secondary-button" type="button" @click="emit('browse', 'comic')">
          浏览漫画<Icon name="chevron" :size="16" />
        </button>
      </header>
      <div v-if="comics.length" class="reading-items">
        <ContinueMediaCard v-for="item in comics" :key="item.id" :item="item" @open="emit('read', $event)" @favorite="emit('favorite', $event)" />
      </div>
      <p v-else-if="!loading && !error" class="reading-empty">阅读过的未完成漫画会出现在这里。</p>
    </section>
    <section class="reading-shelf" aria-labelledby="reading-novel-title">
      <header class="reading-shelf-header">
        <div>
          <h2 id="reading-novel-title">小说</h2>
          <p>{{ stats.novel.toLocaleString() }} 部可浏览</p>
        </div>
        <button class="secondary-button" type="button" @click="emit('browse', 'novel')">
          浏览小说<Icon name="chevron" :size="16" />
        </button>
      </header>
      <div v-if="novels.length" class="reading-items">
        <ContinueMediaCard v-for="item in novels" :key="item.id" :item="item" @open="emit('read', $event)" @favorite="emit('favorite', $event)" />
      </div>
      <p v-else-if="!loading && !error" class="reading-empty">阅读过的未完成小说会出现在这里。</p>
    </section>
  </div>
</template>

<style scoped>
.reading-status { margin-bottom: 14px; }
.reading-shelves { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); align-items: start; gap: 18px; }
.reading-shelf { min-width: 0; padding: 18px; border: 1px solid var(--line); border-radius: 12px; background: var(--surface-subtle); }
.reading-shelf-header { display: flex; justify-content: space-between; align-items: center; gap: 12px; margin-bottom: 14px; }
.reading-shelf-header p, .reading-empty { font-size: 12px; color: var(--muted); }
.reading-empty { padding: 14px 0 4px; }
.reading-items { display: grid; gap: 8px; }

@media (max-width: 700px) {
  .reading-shelves { grid-template-columns: minmax(0, 1fr); }
  .reading-shelf { padding: 14px; }
}
</style>
