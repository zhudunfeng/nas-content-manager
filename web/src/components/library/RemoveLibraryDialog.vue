<script setup lang="ts">
import type { Library } from '../../features/library/types'
import DialogShell from '../shared/DialogShell.vue'

defineProps<{
  /** 等待移除索引的媒体库。 */
  library: Library
  /** 正在移除索引。 */
  busy: boolean
}>()
const emit = defineEmits<{ close: []; confirm: [] }>()
</script>

<template>
  <DialogShell title="移除媒体库" @close="emit('close')"
    ><div class="confirm-body">
      <p>确定移除“{{ library.name }}”的索引？关联的收藏、标签和进度也会移除。</p>
      <p class="muted">源目录和媒体原文件不会被删除。</p>
      <div class="dialog-actions">
        <button class="secondary-button" @click="emit('close')">保留媒体库</button
        ><button class="danger-button" :disabled="busy" @click="emit('confirm')">
          {{ busy ? '正在移除…' : '移除索引' }}
        </button>
      </div>
    </div></DialogShell
  >
</template>
