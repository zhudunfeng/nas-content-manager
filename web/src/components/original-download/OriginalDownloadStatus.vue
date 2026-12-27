<script setup lang="ts">
import { computed } from 'vue'
import { formatSize } from '../../utils/format'
import { cancelOriginalDownload, dismissOriginalDownload, fallbackOriginalDownload, originalDownload, originalDownloadBusy } from '../../features/original-download/original-download'

/** 主页面与原生阅读器共享当前下载的状态控件。 */
interface Props {
  /** 当前视图内嵌展示时使用紧凑间距。 */ compact?: boolean
}
defineProps<Props>()
/** 只有实际完整写入过的字节计入进度，提交前最多显示99%。 */
const percent = computed<number>((): number => originalDownload.stage === 'complete' ? 100 : originalDownload.total > 0 ? Math.min(99, Math.floor(originalDownload.downloaded / originalDownload.total * 100)) : 0)
/** 请求和写入期间允许取消，原生提交阶段不提供虚假的取消结果。 */
const cancellable = computed<boolean>((): boolean => originalDownloadBusy.value && !['saving', 'cancelling'].includes(originalDownload.stage))
</script>

<template>
  <section v-if="originalDownload.stage !== 'idle'" class="original-download-status" :class="{ 'original-download-error': originalDownload.stage === 'error', 'original-download-compact': compact }" aria-label="本机文件下载">
    <div class="original-download-copy"><strong>下载到本机 · {{ originalDownload.title }}</strong><p role="status">{{ originalDownload.message }}</p><div v-if="originalDownload.total > 0 && originalDownload.stage !== 'native'" class="original-download-progress"><progress :value="percent" max="100" :aria-label="`原文件下载进度 ${percent}%`" /><span>{{ percent }}% · {{ formatSize(originalDownload.downloaded) }} / {{ formatSize(originalDownload.total) }}</span></div></div>
    <button v-if="originalDownloadBusy" type="button" class="text-button" :disabled="!cancellable" @click="cancelOriginalDownload">{{ originalDownload.stage === 'saving' ? '保存中…' : originalDownload.stage === 'cancelling' ? '取消中…' : '取消下载' }}</button>
    <template v-else><button v-if="originalDownload.stage === 'error'" type="button" class="text-button" @click="fallbackOriginalDownload">浏览器直接下载</button><button type="button" class="text-button" @click="dismissOriginalDownload">收起</button></template>
  </section>
</template>

<style scoped>
.original-download-status { display: flex; align-items: center; gap: 12px; padding: 12px 16px; margin: 12px 0; min-width: 0; border: 1px solid var(--border); border-radius: 9px; background: var(--surface-subtle); color: var(--text); font-size: 12px; line-height: 1.7; }
.original-download-copy { flex: 1; min-width: 0; overflow-wrap: anywhere; }
.original-download-copy strong { display: block; font-size: 13px; }
.original-download-copy p { margin: 0; }
.original-download-status > button { min-height: 44px; flex-shrink: 0; }
.original-download-progress { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; font-variant-numeric: tabular-nums; color: var(--muted); }
.original-download-progress progress { flex: 1 1 120px; width: 100%; height: 6px; accent-color: var(--accent); }
.original-download-progress span { font-size: 12px; }
.original-download-error { border-color: var(--danger); }
.original-download-compact { margin: 0 16px; }
@media (max-width: 600px) { .original-download-status { flex-wrap: wrap; gap: 8px; padding: 10px 12px; }.original-download-copy { flex-basis: 100%; }.original-download-status > button { margin-left: auto; }.original-download-compact { margin: 0 10px; } }
</style>
