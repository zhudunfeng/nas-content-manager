<script setup lang="ts">
import { collectionTime } from '../../../features/collection/collection'
import type { CollectionTask } from '../../../features/collection/types'
import Icon from '../../shared/Icon.vue'
import type { UAVBatchRow } from '../../../features/collection/uav/uav-task'

defineProps<{
  /** 批量预览和实际提交状态。 */ rows: UAVBatchRow[]
  /** 批次是否正在提交、读取原任务或预览。 */ busy: boolean
  /** 是否已有冻结的提交身份。 */ locked: boolean
  /** 当前来源不可用的原因。 */ unavailableReason: string
  /** 已确认受理数量。 */ batchSubmitted: number
  /** 确认有历史任务的数量。 */ batchExisting: number
  /** 当前可提交的条目数量。 */ submittableCount: number
  /** 按当前预览时钟解释一条视频的实际状态。 */ batchStateLabel: (row: UAVBatchRow) => string
}>()
const emit = defineEmits<{
  back: []
  'open-task': [task: CollectionTask]
  'retry-original': [row: UAVBatchRow]
  'retry-preview': [row: UAVBatchRow]
}>()
</script>

<template>
  <section class="uav-batch" aria-label="视频批量下载预览">
    <div class="collection-section-heading"><h3>批量下载预览</h3><button class="text-button" type="button" :disabled="busy || locked" @click="emit('back')">返回搜索选择</button></div>
    <p class="field-hint" role="status">本批 {{ rows.length }} 条 · 已受理 {{ batchSubmitted }} 条 · 已有任务 {{ batchExisting }} 条 · 当前可提交 {{ submittableCount }} 条</p>
    <p class="field-hint">本批沿用当前站点、访问方式、镜像、线路和画质。点击每条“查看任务”可查看下载进度；实际文件校验完成并发布后才会扫描入库。</p>
    <div class="uav-batch-list">
      <article v-for="row in rows" :key="row.videoId" class="collection-preview-row" :data-video-id="row.videoId">
        <strong>{{ row.preview?.title || row.title }}</strong><p class="field-hint">编号 {{ row.videoId }} · {{ batchStateLabel(row) }}</p>
        <p v-if="row.preview" class="field-hint">预览有效至 {{ collectionTime(row.preview.expiresAt) }}</p>
        <p v-for="(warning, index) in row.preview?.warnings || []" :key="index" class="collection-warning">{{ warning }}</p>
        <p v-if="row.error" class="error-box" role="alert">{{ row.error }}<span v-if="row.input && row.state !== 'existing'"> 重试只核对本条目的原请求，不会重发已受理条目。</span></p>
        <button v-if="row.task" class="text-button collection-self-start" type="button" :disabled="busy" @click="emit('open-task', row.task)">查看任务<Icon name="arrow" :size="16" /></button>
        <button v-else-if="row.existingTaskId" class="text-button collection-self-start" type="button" :disabled="busy" @click="emit('retry-original', row)">重新读取原任务</button>
        <button v-else-if="!row.input" class="text-button collection-self-start" type="button" :disabled="busy || !!unavailableReason" @click="emit('retry-preview', row)">重新预览此条</button>
      </article>
    </div>
    <p class="field-hint">创建独立媒体库时每条各建一个库；选择已有视频库时，本批使用同一目标库。</p>
  </section>
</template>

<style scoped>
.uav-batch, .uav-batch-list { display: flex; flex-direction: column; gap: 12px; min-width: 0; }
.uav-batch .collection-section-heading > button { min-height: 44px; }
</style>
