<script setup lang="ts">
import { defineAsyncComponent, ref, watch } from 'vue'
import { isAlbumType } from '../../features/albums/albums'
import {
  extension,
  formatDate,
  formatDuration,
  formatSize,
  isTimeMedia,
  progressPercent,
  typeLabels,
} from '../../utils/format'
import type { Item } from '../../types/media'
import DialogShell from '../shared/DialogShell.vue'
import Icon from '../shared/Icon.vue'
import OriginalDownloadButton from '../original-download/OriginalDownloadButton.vue'
import OriginalDownloadStatus from '../original-download/OriginalDownloadStatus.vue'

// 详情中的编辑器保持按类型延迟加载。
const ItemAlbumPicker = defineAsyncComponent(
  (): Promise<typeof import('../albums/ItemAlbumPicker.vue')> => import('../albums/ItemAlbumPicker.vue')
)
const ItemComicSeriesPicker = defineAsyncComponent(
  (): Promise<typeof import('../comics/ItemComicSeriesPicker.vue')> => import('../comics/ItemComicSeriesPicker.vue')
)
const ItemEpisodeEditor = defineAsyncComponent(
  (): Promise<typeof import('../video/ItemEpisodeEditor.vue')> => import('../video/ItemEpisodeEditor.vue')
)

const props = defineProps<{
  /** 当前媒体详情。 */
  selected: Item
  /** 当前账号，用于隔离编辑器。 */
  userId: number
  /** 是否允许管理媒体。 */
  isAdmin: boolean
  /** 标签保存中。 */
  tagsBusy: boolean
  /** 标签操作错误。 */
  detailError: string
  /** AVI转换请求是否正在提交。 */
  conversionBusy: boolean
  /** AVI转换任务提交结果。 */
  conversionMessage: string
  /** AVI转换请求错误。 */
  conversionError: string
  /** 是否进入回收站确认步骤。 */
  confirmingRecycle: boolean
  /** 正在提交移入回收站。 */
  recycleBusy: boolean
  /** 回收站操作错误。 */
  recycleError: string
  /** 操作结果需要从回收站核实。 */
  recycleUncertain: boolean
}>()
const tagsText = defineModel<string>('tagsText', { required: true })
const emit = defineEmits<{
  close: []
  read: [item: Item]
  favorite: [item: Item]
  'save-tags': []
  'convert-avi': []
  'confirm-recycle': []
  'cancel-recycle': []
  'inspect-recycle-bin': []
  recycle: []
  'comic-membership-changed': []
  'albums-changed': []
  'episode-updated': [item: Item]
  'open-comic-series': [id: number]
  'open-video-series': [id: number]
}>()

const failedDetailCover = ref<string>('')
const recycleTrigger = ref<HTMLButtonElement | null>(null)
const recycleCancel = ref<HTMLButtonElement | null>(null)

// 确认和取消共用原生对话框，等当前步骤渲染后再恢复焦点。
watch(
  (): boolean => props.confirmingRecycle,
  (confirming: boolean): void => {
    if (confirming) recycleCancel.value?.focus()
    else recycleTrigger.value?.focus()
  },
  { flush: 'post' }
)
watch(
  (): string => props.selected.coverUrl,
  (): void => {
    failedDetailCover.value = ''
  }
)

/** 保持忙碌状态和原生对话框的返回层级。 */
function closeDetails(): void {
  if (props.recycleBusy) return
  if (props.confirmingRecycle) emit('cancel-recycle')
  else emit('close')
}

/** 取消时交回焦点给原操作入口。 */
function cancelRecycleConfirmation(): void {
  if (!props.recycleBusy) emit('cancel-recycle')
}
</script>

<template>
  <DialogShell :title="confirmingRecycle ? '移入回收站' : selected.title" @close="closeDetails">
    <div v-if="confirmingRecycle" class="confirm-body recycle-detail-confirm" :aria-busy="recycleBusy">
      <p>将“{{ selected.title }}”移入回收站？文件会从原目录移走，并从媒体库中隐藏。</p>
      <p class="muted">文件按当前回收站设置保留，可在回收站查看到期时间并恢复。到期或清空后将永久删除。</p>
      <p v-if="recycleError" class="error-box" role="alert">{{ recycleError }}</p>
      <div class="dialog-actions recycle-detail-actions">
        <button
          ref="recycleCancel"
          type="button"
          class="secondary-button"
          :disabled="recycleBusy"
          @click="cancelRecycleConfirmation"
        >
          取消
        </button>
        <button v-if="recycleUncertain" type="button" class="primary-button" @click="emit('inspect-recycle-bin')">
          查看回收站
        </button>
        <button v-else type="button" class="danger-button" :disabled="recycleBusy" @click="emit('recycle')">
          {{ recycleBusy ? '正在移入…' : '确认移入回收站' }}
        </button>
      </div>
    </div>
    <div v-else class="detail-layout">
      <div class="detail-cover" :class="{ 'music-detail-cover': selected.type === 'music' }">
        <img
          v-if="selected.type !== 'image' || failedDetailCover !== selected.coverUrl"
          :key="selected.coverUrl"
          :src="selected.coverUrl"
          :alt="selected.title"
          @error="failedDetailCover = selected.coverUrl"
        />
        <div v-else class="cover-fallback"><Icon name="image" :size="38" /><span>暂无法显示图片预览</span></div>
      </div>
      <div class="detail-copy">
        <span class="eyebrow">{{ typeLabels[selected.type] }} · {{ extension(selected.relativePath) }}</span>
        <h3>{{ selected.title }}</h3>
        <p class="muted">
          {{ formatSize(selected.size)
          }}<span v-if="isTimeMedia(selected)"> · {{ formatDuration(selected.duration) }}</span>
        </p>
        <p v-if="selected.progress" class="detail-progress">
          上次{{ selected.type === 'music' ? '听到' : '看到' }} {{ Math.round(progressPercent(selected)) }}% ·
          {{ formatDate(selected.progress.updatedAt) }}
        </p>
        <p class="detail-path">{{ selected.relativePath }}</p>
        <p v-if="selected.missing" class="error-box">原文件暂不可用，请检查挂载并重新扫描媒体库。</p>
        <div class="detail-actions">
          <button class="primary-button" :disabled="selected.missing" @click="emit('read', selected)">
            <Icon :name="isTimeMedia(selected) ? 'play' : selected.type === 'image' ? 'zoom' : 'novel'" />{{
              isTimeMedia(selected)
                ? selected.progress
                  ? '继续播放'
                  : '开始播放'
                : selected.type === 'image'
                  ? '查看大图'
                  : selected.progress
                    ? '继续阅读'
                    : '开始阅读'
            }}
          </button>
          <button
            class="icon-button"
            :class="{ selected: selected.favorite }"
            :aria-label="selected.favorite ? '取消收藏' : '收藏'"
            :aria-pressed="selected.favorite"
            @click="emit('favorite', selected)"
          >
            <Icon name="heart" />
          </button>
          <OriginalDownloadButton :item="selected" />
        </div>
        <div v-if="isAdmin && selected.type === 'video' && /\.avi$/i.test(selected.relativePath)" class="avi-conversion-actions">
          <button class="secondary-button" type="button" :disabled="conversionBusy || recycleBusy || tagsBusy" @click="emit('convert-avi')">
            {{ conversionBusy ? '正在提交转码任务…' : '转为 MP4' }}
          </button>
          <p v-if="conversionMessage" class="field-hint" role="status">{{ conversionMessage }}</p>
          <p v-if="conversionError" class="error-box" role="alert">{{ conversionError }}</p>
        </div>
        <OriginalDownloadStatus compact />
        <ItemComicSeriesPicker
          v-if="selected.type === 'comic' && !selected.missing"
          :key="`${userId}-${selected.id}`"
          :item="selected"
          :admin="isAdmin"
          :disabled="tagsBusy || recycleBusy"
          @changed="emit('comic-membership-changed')"
          @open-series="emit('open-comic-series', $event)"
        />
        <form class="tags-form" @submit.prevent="emit('save-tags')">
          <label>标签<input v-model="tagsText" maxlength="1000" placeholder="用逗号分隔，例如：旅行，想重看" /></label>
          <p v-if="detailError" class="error-box" role="alert">{{ detailError }}</p>
          <button class="secondary-button" type="submit" :disabled="tagsBusy">
            {{ tagsBusy ? '保存中…' : '保存标签' }}
          </button>
        </form>
        <ItemAlbumPicker
          v-if="isAlbumType(selected.type)"
          :key="`${userId}-${selected.id}`"
          :item="selected"
          :disabled="tagsBusy || recycleBusy"
          @changed="emit('albums-changed')"
        />
        <ItemEpisodeEditor
          v-if="selected.type === 'video'"
          :key="`${userId}-${selected.id}`"
          :item="selected"
          :admin="isAdmin"
          :disabled="tagsBusy || recycleBusy"
          @updated="emit('episode-updated', $event)"
          @open-series="emit('open-video-series', $event)"
        />
        <div v-if="isAdmin && !selected.missing" class="recycle-detail-entry">
          <button
            ref="recycleTrigger"
            type="button"
            class="secondary-button danger-text"
            :disabled="recycleBusy || tagsBusy"
            @click="emit('confirm-recycle')"
          >
            <Icon name="trash" :size="16" />移入回收站
          </button>
        </div>
      </div>
    </div>
  </DialogShell>
</template>

<style scoped>
.recycle-detail-entry {
  border-top: 1px solid var(--line);
  margin-top: 20px;
  padding-top: 16px;
}
.avi-conversion-actions {
  display: grid;
  gap: 8px;
  margin-top: 12px;
}
.avi-conversion-actions > button {
  justify-self: start;
  min-height: 44px;
}
.recycle-detail-actions {
  flex-wrap: wrap;
}
.recycle-detail-confirm {
  overflow-wrap: anywhere;
}
</style>
