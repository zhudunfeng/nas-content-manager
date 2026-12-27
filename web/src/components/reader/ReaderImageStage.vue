<script setup lang="ts">
import { ref } from 'vue'
import Icon from '../shared/Icon.vue'

interface Props {
  /** 当前打开的图片名称。 */
  title: string
  /** 与当前账号绑定的图片预览地址。 */
  previewUrl: string
  /** 重试时仅重建预览节点，保留当前缩放。 */
  previewAttempt: number
  /** 当前图片在所属列表中的位置。 */
  index: number
  /** 当前所属列表的图片数量。 */
  count: number
}

defineProps<Props>()
const emit = defineEmits<{ navigate: [delta: -1 | 1]; failed: [] }>()
const zoom = ref<number>(1)
</script>

<template>
  <div class="image-controls">
    <button class="secondary-button" :disabled="index <= 0" @click="emit('navigate', -1)"><Icon name="back" />上一张</button>
    <label>缩放<select v-model.number="zoom"><option :value="1">适应窗口</option><option :value="1.5">150%</option><option :value="2">200%</option><option :value="3">300%</option></select></label>
    <button class="secondary-button" :disabled="index < 0 || index >= count - 1" @click="emit('navigate', 1)">下一张<Icon name="chevron" /></button>
  </div>
  <div class="image-stage">
    <img :key="previewAttempt" :src="previewUrl" :alt="title" :style="{ maxWidth: zoom === 1 ? '100%' : 'none', maxHeight: zoom === 1 ? '100%' : 'none', width: zoom === 1 ? 'auto' : `${zoom * 100}%` }" @error="emit('failed')" />
  </div>
</template>
