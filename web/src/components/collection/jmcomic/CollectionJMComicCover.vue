<script setup lang="ts">
import { ref } from 'vue'

/** 呈现搜索结果或下载预览的封面，读取与取消由弹窗统一控制。 */
interface Props {
  /** 用于关联展开按钮和内容区域的唯一编号。 */ panelId: string
  /** 用于说明封面对应的漫画。 */ title: string
  /** 当前条件下是否禁止发起读取。 */ disabled?: boolean
  /** 仅展开的面板携带加载和图片状态。 */
  state: {
    /** 是否正在读取。 */ loading: boolean
    /** 经过格式和字节数检查的本地图片地址。 */ imageSrc: string
    /** 封面区域内的可重试错误。 */ error: string
  } | null
}
defineProps<Props>()
const emit = defineEmits<{ toggle: []; retry: []; 'image-error': [] }>()
const toggleButton = ref<HTMLButtonElement | null>(null)

/** 重试时错误区域会收起，先把焦点移回仍存在的封面按钮。 */
function retry(): void {
  toggleButton.value?.focus()
  emit('retry')
}
</script>

<template>
  <div class="jmcomic-cover">
    <div class="jmcomic-cover-actions">
      <button ref="toggleButton" class="secondary-button collection-self-start" type="button" :disabled="disabled" :aria-expanded="!!state" :aria-controls="`jmcomic-cover-${panelId}`" @click="emit('toggle')">{{ state ? '收起封面' : '查看封面' }}</button>
      <slot />
    </div>
    <div v-show="state" :id="`jmcomic-cover-${panelId}`" class="jmcomic-cover-panel">
      <p role="status" :class="state?.loading ? 'field-hint' : 'sr-only'">{{ state?.loading ? '正在读取封面…' : state?.imageSrc ? '封面已加载。' : '' }}</p>
      <img v-if="state?.imageSrc" :src="state.imageSrc" :alt="`《${title}》封面`" @error="emit('image-error')" />
      <template v-if="state?.error">
        <p class="error-box" role="alert">{{ state.error }}</p>
        <button class="secondary-button collection-self-start" type="button" @click="retry">重试封面</button>
      </template>
    </div>
  </div>
</template>

<style scoped>
.jmcomic-cover, .jmcomic-cover-panel { display: flex; flex-direction: column; gap: 8px; min-width: 0; }
.jmcomic-cover-actions { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
.jmcomic-cover button, .jmcomic-cover-actions :slotted(button) { min-height: 44px; }
.jmcomic-cover p { margin: 0; }
.jmcomic-cover img { display: block; align-self: flex-start; width: auto; height: auto; max-width: min(100%, 220px); max-height: 300px; object-fit: contain; border-radius: 6px; }
</style>
