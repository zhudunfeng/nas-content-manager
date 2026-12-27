<script setup lang="ts">
import Icon from '../../components/shared/Icon.vue'
import { formatDate, typeLabels } from '../../utils/format'
import { jobLabel } from '../../features/library/job-label'
import type { Library } from '../../features/library/types'

defineProps<{
  /** 当前用户可见的媒体库。 */
  libraries: Library[]
  /** 媒体库元数据读取错误。 */
  metadataError: string
}>()
const emit = defineEmits<{ add: []; scan: [library: Library]; remove: [library: Library] }>()
</script>

<template>
  <div class="section-note">
    <Icon name="info" />
    <p>媒体库连接部署时挂载的目录。移除媒体库只删除索引，不会删除你的原文件。</p>
    <button class="primary-button" @click="emit('add')"><Icon name="plus" />添加媒体库</button>
  </div>
  <div v-if="libraries.length" class="library-grid">
    <article v-for="library in libraries" :key="library.id" class="library-card">
      <div class="library-card-head">
        <span class="library-icon" :class="`shortcut-${library.type}`"><Icon :name="library.type" :size="28" /></span
        ><span class="status-pill" :class="{ warning: library.status === 'offline' || library.status === 'failed' }">{{
          jobLabel(library.status)
        }}</span>
      </div>
      <h2>{{ library.name }}</h2>
      <p class="library-path">{{ library.path }}</p>
      <div class="library-meta">
        <span>{{ typeLabels[library.type] }} · {{ library.itemCount }} 个内容</span
        ><span>扫描 {{ formatDate(library.lastScannedAt) }}</span>
      </div>
      <div class="library-actions">
        <button class="secondary-button" @click="emit('scan', library)">
          <Icon name="refresh" :size="16" />重新扫描</button
        ><button
          class="icon-button danger-text"
          :aria-label="`移除媒体库：${library.name}`"
          @click="emit('remove', library)"
        >
          <Icon name="trash" :size="18" />
        </button>
      </div>
    </article>
  </div>
  <div v-else-if="!metadataError" class="empty-state">
    <Icon name="folder" :size="52" />
    <h2>还没有连接媒体目录</h2>
    <p>添加已挂载目录，即可开始整理你的内容。</p>
    <button class="primary-button" @click="emit('add')"><Icon name="plus" />添加媒体库</button>
  </div>
</template>
