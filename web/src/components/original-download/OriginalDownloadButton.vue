<script setup lang="ts">
import { computed } from 'vue'
import { canDownloadOriginal, originalDownload, originalDownloadBusy, startOriginalDownload, usesChunkDownload } from '../../features/original-download/original-download'
import type { Item } from '../../types/media'
import Icon from '../shared/Icon.vue'

/** 所有原文件下载入口共享相同传输与账号边界。 */
interface Props {
  /** 已鉴权的当前内容，不接受任意外部URL。 */ item: Item
}
const props = defineProps<Props>()
/** 当前按钮是否对应正在下载的内容。 */
const downloading = computed<boolean>((): boolean => originalDownload.itemID === props.item.id && originalDownloadBusy.value)
/** 点击前说明浏览器实际可用的下载方式。 */
const hint = computed<string>((): string => usesChunkDownload(props.item) ? '选择保存位置后分片下载到本机' : '由浏览器下载管理器保存原文件')

/** 同步进入下载函数，确保原生文件选择器仍在点击手势内调用。 */
function download(): void { void startOriginalDownload(props.item) }
</script>

<template>
  <button v-if="canDownloadOriginal(item)" type="button" class="text-button original-download-button" :disabled="originalDownloadBusy" :title="hint" @click="download"><Icon name="download" :size="17" />{{ downloading ? '正在下载…' : '下载原文件' }}</button>
</template>

<style scoped>
.original-download-button { min-height: 44px; display: inline-flex; align-items: center; gap: 7px; white-space: normal; }
</style>
